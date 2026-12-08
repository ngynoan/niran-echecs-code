"""
Récupération des parties du joueur sur Chess.com (API publique, gratuite, sans compte). L'application est centrée
sur Chess.com (choix du joueur) : pas de Lichess.

Seules les parties TERMINÉES sont importées pour le débrief. Les parties « daily » en cours ne servent qu'à la garde
fair-play (parties/fairplay.py) : leur position est bloquée, on n'affiche rien. L'API publique de Chess.com ne
montre pas les parties en direct.
"""

from __future__ import annotations

import io
import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

import chess
import chess.pgn

UA = "NiranEchecs/1.0 (coach d'echecs local, usage personnel)"
TIMEOUT = 20

CADENCE = {"ultraBullet": "bullet", "bullet": "bullet", "blitz": "blitz", "rapid": "rapide", "classical": "classique",
           "correspondence": "correspondance", "daily": "correspondance"}

FIN_CHESSCOM = {
    "checkmated": "mat", "resigned": "abandon", "timeout": "temps écoulé", "abandoned": "partie abandonnée",
    "agreed": "nulle par accord", "repetition": "nulle par répétition", "stalemate": "pat",
    "insufficient": "nulle (matériel insuffisant)", "50move": "nulle (règle des 50 coups)",
    "timevsinsufficient": "nulle (temps écoulé, matériel insuffisant)", "kingofthehill": "roi au centre",
    "threecheck": "trois échecs", "bughousepartnerlose": "partenaire battu",
}


class SourceError(Exception):
    """Erreur affichable telle quelle."""


@dataclass
class Partie:
    id: str                    # « chesscom:166162239392 »
    source: str                # chesscom
    url: str
    joueur: str                # le pseudo du joueur (tel que sur le site)
    couleur: str               # blancs / noirs : la couleur du joueur
    blancs: str
    noirs: str
    elo_blancs: int | None
    elo_noirs: int | None
    resultat: str              # 1-0 / 0-1 / 1/2-1/2
    fin: str                   # comment la partie s'est terminée (en français)
    cadence: str               # bullet / blitz / rapide / classique / correspondance
    controle: str              # « 10+0 », « 3+2 », « 1 jour »…
    date: str                  # ISO, UTC
    ouverture: str
    fen_depart: str | None     # None = position initiale
    coups: list[str] = field(default_factory=list)  # UCI

    @property
    def score(self) -> float:
        """Points du joueur : 1, 0,5 ou 0."""
        if self.resultat == "1/2-1/2":
            return 0.5
        gagnant = "blancs" if self.resultat == "1-0" else "noirs"
        return 1.0 if gagnant == self.couleur else 0.0

    @property
    def adversaire(self) -> str:
        return self.noirs if self.couleur == "blancs" else self.blancs

    def to_dict(self) -> dict:
        d = asdict(self)
        d["score"] = self.score
        d["adversaire"] = self.adversaire
        return d


MAX_REPONSE = 50_000_000  # octets : une réponse plus grosse n'est pas lue (protection)


def _http(url: str, entetes: dict) -> tuple[int, dict, bytes]:
    """La seule fonction qui touche au réseau (les tests la remplacent) : (code, en-têtes, contenu). Un 304 (« rien
    de neuf ») est rendu tel quel ; les autres erreurs HTTP lèvent HTTPError."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, **entetes})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = r.read(MAX_REPONSE + 1)
            if len(data) > MAX_REPONSE:
                raise SourceError("Réponse du site trop lourde.")
            return r.status, dict(r.headers), data
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return 304, dict(e.headers or {}), b""
        raise


# Réponses déjà reçues (ETag / Last-Modified) : redemander une page qui n'a pas changé coûte une réponse vide (304).
# Le suivi regarde Chess.com toutes les 20 s sans tout retélécharger.
_cache: dict[str, tuple[str, str, bytes]] = {}
_cache_verrou = threading.Lock()
CACHE_MAX = 32


def _get(url: str, accept: str = "application/json") -> bytes:
    return _get_frais(url, accept)[0]


def _get_frais(url: str, accept: str = "application/json") -> tuple[bytes, bool]:
    """(contenu, nouveau ?) : nouveau=False si la page n'a pas changé depuis la dernière fois."""
    entetes = {"Accept": accept}
    with _cache_verrou:
        ancien = _cache.get(url)
    if ancien:
        if ancien[0]:
            entetes["If-None-Match"] = ancien[0]
        if ancien[1]:
            entetes["If-Modified-Since"] = ancien[1]
    try:
        code, h, data = _http(url, entetes)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise SourceError("Joueur ou partie introuvable : vérifie le pseudo.") from e
        if e.code == 429:
            raise SourceError("Le site demande de patienter (trop de demandes) : réessaie dans une minute.") from e
        raise SourceError(f"Le site a répondu une erreur ({e.code}).") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise SourceError("Pas de connexion au site (Internet coupé ?).") from e
    if code == 304 and ancien:
        return ancien[2], False
    if code == 304:  # impossible sans en-tête conditionnel : réponse anormale
        raise SourceError("Réponse inattendue du site.")
    h = {k.lower(): v for k, v in h.items()}
    etag, modif = h.get("etag", ""), h.get("last-modified", "")
    if etag or modif:
        with _cache_verrou:
            if url not in _cache and len(_cache) >= CACHE_MAX:
                _cache.pop(next(iter(_cache)))
            _cache[url] = (etag, modif, data)
    return data, True


def pseudo_valide(p: str) -> str:
    """Le pseudo Chess.com nettoyé, ou SourceError s'il ne peut pas en être un."""
    p = (p or "").strip()
    if not p or not all(c.isalnum() or c in "-_" for c in p) or len(p) > 40:
        raise SourceError("Pseudo invalide (lettres, chiffres, - et _ seulement).")
    return p


def _depart(fen: str | None) -> str | None:
    if not fen or fen.split()[:4] == chess.STARTING_FEN.split()[:4]:
        return None
    return fen


# ==========================================================================
# Chess.com
# ==========================================================================
CHESSCOM = "https://api.chess.com/pub/player/"


def _depuis_chesscom(g: dict, pseudo: str) -> Partie | None:
    if g.get("rules") != "chess" or not g.get("pgn"):
        return None
    w, k = g["white"], g["black"]
    if w["username"].lower() == pseudo.lower():
        couleur = "blancs"
    elif k["username"].lower() == pseudo.lower():
        couleur = "noirs"
    else:
        return None
    jeu = chess.pgn.read_game(io.StringIO(g["pgn"]))
    if jeu is None:
        return None
    resultat = jeu.headers.get("Result", "*")
    if resultat not in ("1-0", "0-1", "1/2-1/2"):
        return None  # partie pas terminée : jamais de débrief
    perdant = k if resultat == "1-0" else w if resultat == "0-1" else w
    fin = FIN_CHESSCOM.get(perdant["result"], perdant["result"])
    fen = _depart(g.get("initial_setup") or jeu.headers.get("FEN"))
    b = chess.Board(fen) if fen else chess.Board()
    coups = []
    for m in jeu.mainline_moves():
        if m not in b.legal_moves:
            return None
        coups.append(m.uci())
        b.push(m)
    tc = g.get("time_control", "")
    if "/" in tc:
        controle = f"{int(tc.split('/')[1]) // 86400} jour(s)"
    elif "+" in tc:
        base, inc = tc.split("+")
        controle = f"{int(base) // 60}+{inc}"
    else:
        controle = f"{int(tc) // 60}+0" if tc.isdigit() else tc
    eco = g.get("eco", "")
    ouverture = urllib.parse.unquote(eco.rsplit("/", 1)[-1]).replace("-", " ") if eco else ""
    return Partie(
        id="chesscom:" + g["url"].rstrip("/").rsplit("/", 1)[-1], source="chesscom", url=g["url"],
        joueur=(w if couleur == "blancs" else k)["username"], couleur=couleur, blancs=w["username"],
        noirs=k["username"], elo_blancs=w.get("rating"), elo_noirs=k.get("rating"), resultat=resultat, fin=fin,
        cadence=CADENCE.get(g.get("time_class", ""), g.get("time_class", "")), controle=controle,
        date=datetime.fromtimestamp(g.get("end_time", 0), timezone.utc).isoformat(timespec="seconds"),
        ouverture=ouverture, fen_depart=fen, coups=coups)


def chesscom_parties(pseudo: str, mois: int = 3) -> list[Partie]:
    """Les parties terminées des `mois` derniers mois d'activité."""
    pseudo = pseudo_valide(pseudo)
    archives = json.loads(_get(CHESSCOM + pseudo.lower() + "/games/archives"))["archives"]
    out = []
    for url in archives[-mois:]:
        for g in json.loads(_get(url)).get("games", []):
            p = _depuis_chesscom(g, pseudo)
            if p:
                out.append(p)
    return out


def chesscom_recentes(pseudo: str) -> list[Partie]:
    """Pour le suivi (toutes les 20 s) : les parties terminées des 2 derniers mois d'activité, mais seulement des
    pages qui ont changé depuis la dernière fois (sinon [] : rien à relire ni à analyser)."""
    pseudo = pseudo_valide(pseudo)
    archives = json.loads(_get(CHESSCOM + pseudo.lower() + "/games/archives"))["archives"]
    out = []
    for url in archives[-2:]:  # le mois d'avant aussi : une partie finie à minuit pile
        data, nouveau = _get_frais(url)
        if not nouveau:
            continue
        for g in json.loads(data).get("games", []):
            p = _depuis_chesscom(g, pseudo)
            if p:
                out.append(p)
    return out


def chesscom_joueur(pseudo: str) -> dict:
    """Le profil public du joueur (API publique, sans mot de passe) : pseudo, avatar, pays, inscription…"""
    return json.loads(_get(CHESSCOM + pseudo_valide(pseudo).lower()))


def chesscom_stats(pseudo: str) -> dict:
    """Ses statistiques publiques : classements par cadence (actuel, meilleur, bilan), tactiques, Puzzle Rush."""
    return json.loads(_get(CHESSCOM + pseudo_valide(pseudo).lower() + "/stats"))


AVATAR_MAX = 2_000_000


def chesscom_avatar(url: str) -> bytes:
    """L'image de profil, seulement depuis les serveurs d'images de Chess.com (https)."""
    p = urllib.parse.urlparse(url or "")
    if p.scheme != "https" or not (p.hostname or "").endswith(".chesscomfiles.com"):
        raise SourceError("Adresse d'avatar inattendue.")
    data = _get(url, accept="image/*")
    if len(data) > AVATAR_MAX:
        raise SourceError("Avatar trop lourd.")
    return data


def chesscom_en_cours(pseudo: str) -> list[dict]:
    """Parties « daily » (par correspondance) en cours : leur position actuelle, pour la garde fair-play."""
    pseudo = pseudo_valide(pseudo)
    out = []
    for g in json.loads(_get(CHESSCOM + pseudo.lower() + "/games")).get("games", []):
        blanc = g.get("white", "").rstrip("/").rsplit("/", 1)[-1]
        noir = g.get("black", "").rstrip("/").rsplit("/", 1)[-1]
        out.append({"source": "chesscom", "id": g.get("url", ""), "temps_reel": False, "fen": g.get("fen", ""),
                    "adversaire": noir if blanc.lower() == pseudo.lower() else blanc})
    return out
