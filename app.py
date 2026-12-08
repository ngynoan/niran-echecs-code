"""
Serveur local du coach d'échecs (Flask). L'état de la partie est gardé par la page : chaque requête envoie la
position de départ et la liste des coups, le serveur reconstruit la partie (règles complètes, y compris
répétition et règle des 50 coups) et ne garde rien.

Version navigateur : python app.py puis http://127.0.0.1:5050. Application de bureau : desktop.py.
"""

from __future__ import annotations

import json
import os
import threading
from collections import Counter

import chess
from flask import Flask, abort, jsonify, render_template, request

import composants
import i18n
import majauto
import niran_client
from coach.explication import (LIBELLE_MOTIF, MAUVAIS, Aide, expliquer, faits_retenus, faits_stockfish, repli,
                               requete_rag)
from moteur import maia as maia_mod
from moteur import stockfish
from rag import embeddings
from rag.base import PSEUDO_DEFAUT, Base
from rag.indexation import lire_fiches
from rag.recherche import RAG
from moteur.classement import completer
from moteur.etiquettes import etiquettes_coup, etiquettes_position
from moteur.faits import faits_du_coup
from moteur.notation import COULEUR, san_fr
from moteur.ouvertures_base import OUVERTURES
from moteur.verdict import chances_blancs, juger, verdict_depuis_dict
from ouvertures.catalogue import catalogue, fiche, idees, presentation
from ouvertures.catalogue import variantes as toutes_variantes
from ouvertures.livre import livre
from ouvertures.repertoire import repertoire
from coach import discussion
from progres import finales as finales_mod
from progres import plan as plan_mod
from progres.exercices import TOLERANCE, Exercices
from progres.profil import profil as calculer_profil
from parties import sources as sources_parties
from parties.compte import Compte, type_image
from parties.compte import details as compte_details
from parties.fairplay import FairPlay, Garde
from parties.service import ServiceParties

app = Flask(__name__)
app.json.ensure_ascii = False
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024  # une requête de la page fait quelques Ko
PORT = 5050
HOTES_LOCAUX = {"127.0.0.1", "localhost", "[::1]"}
MAX_COUPS = 1000  # coups rejoués par requête (la plus longue partie possible en compte bien moins)

# ==========================================================================
# Sécurité. Le serveur n'écoute que sur 127.0.0.1, mais un site ouvert dans un navigateur peut quand même
# envoyer des requêtes vers 127.0.0.1:5050 (CSRF) ou se faire passer pour lui par son nom de domaine (DNS
# rebinding). Seule la page de l'application, servie par ce serveur, peut s'en servir.
# ==========================================================================
_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
        "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


def _hote(adresse: str) -> str:
    """« 127.0.0.1:5050 » -> « 127.0.0.1 » ; « [::1]:5050 » -> « [::1] »."""
    if adresse.startswith("["):  # IPv6
        return adresse.split("]", 1)[0] + "]"
    return adresse.split(":", 1)[0]


@app.before_request
def _requete_locale():
    if _hote(request.host.lower()) not in HOTES_LOCAUX:
        abort(403)  # nom de domaine qui pointe vers 127.0.0.1 : DNS rebinding
    if request.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site") and request.path.startswith("/api/"):
        abort(403)  # requête envoyée par un autre site (ou une autre application locale)
    origine = request.headers.get("Origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origine and origine != request.host_url.rstrip("/"):
        abort(403)


@app.after_request
def _entetes(r):
    r.headers.setdefault("Content-Security-Policy", _CSP)
    r.headers.setdefault("X-Content-Type-Options", "nosniff")
    r.headers.setdefault("X-Frame-Options", "DENY")
    r.headers.setdefault("Referrer-Policy", "no-referrer")
    r.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    return r
DEPTH_VERDICT = 16
DEPTH_ANALYSE = 18

_engine: stockfish.Engine | None = None
_engine_lock = threading.Lock()


class ErreurJoueur(Exception):
    """Erreur affichée telle quelle dans la page (400)."""


@app.errorhandler(ErreurJoueur)
@app.errorhandler(stockfish.StockfishError)
@app.errorhandler(maia_mod.MaiaError)
@app.errorhandler(sources_parties.SourceError)
def _erreur(e):
    return jsonify(erreur=str(e)), 400


# Garde fair-play : AUCUN conseil (faits, verdict, évaluation, indice, explication, débrief) pendant une partie
# en cours contre un humain. Vérifiée ici, côté serveur, pour chaque route qui conseille.
garde = Garde()


@app.errorhandler(FairPlay)
def _fairplay(e):
    return jsonify(erreur=str(e), fairplay=True), 423


def engine() -> stockfish.Engine:
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = stockfish.Engine()
        return _engine


_maia: maia_mod.Maia | None = None
_maia_lock = threading.Lock()


def maia() -> maia_mod.Maia:
    global _maia
    with _maia_lock:
        if _maia is None:
            _maia = maia_mod.Maia()
        return _maia


def fermer() -> None:
    global _engine, _maia, _parties
    with _engine_lock:
        if _engine:
            _engine.close()
            _engine = None
    with _maia_lock:
        if _maia:
            _maia.close()
            _maia = None
    with _parties_lock:
        if _parties:
            _parties.arreter()
            _parties = None


# ==========================================================================
# Partie
# ==========================================================================
def _donnees() -> dict:
    """Le corps JSON d'une requête de la page : toujours un objet."""
    data = request.get_json(force=True, silent=True)
    if not isinstance(data, dict):
        raise ErreurJoueur("Requête invalide.")
    return data


def _plateau_depart(fen: str | None) -> chess.Board:
    if not fen:
        return chess.Board()
    if not isinstance(fen, str) or len(fen) > 100:
        raise ErreurJoueur("FEN invalide.")
    try:
        b = chess.Board(fen.strip())
    except ValueError as e:
        raise ErreurJoueur(f"FEN invalide : {e}") from e
    if not b.is_valid():
        raise ErreurJoueur("Cette position est impossible aux échecs : vérifie la FEN (rois, pions sur la 1re ou "
                           "8e rangée, camp au trait en échec…).")
    return b


def _coup(board: chess.Board, uci: str) -> chess.Move:
    try:
        m = chess.Move.from_uci(uci)
    except (ValueError, TypeError) as e:
        raise ErreurJoueur(f"Coup illisible : {uci}") from e
    if m not in board.legal_moves:
        raise ErreurJoueur(f"Coup illégal dans cette position : {uci}")
    return m


def _coup_precedent(uci) -> chess.Move | None:
    """Le coup de l'adversaire juste avant (envoyé par la page) : il sert seulement à reconnaître une reprise."""
    try:
        return chess.Move.from_uci(uci) if isinstance(uci, str) and len(uci) <= 5 else None
    except ValueError:
        return None


def _rejouer(data: dict) -> chess.Board:
    b = _plateau_depart(data.get("fen_depart"))
    coups = data.get("coups") or []
    if not isinstance(coups, list) or len(coups) > MAX_COUPS:
        raise ErreurJoueur("Liste de coups invalide.")
    for u in coups:
        b.push(_coup(b, u))
    return b


def _fin(b: chess.Board) -> str | None:
    if b.is_checkmate():
        return f"Échec et mat : les {COULEUR[not b.turn]} gagnent."
    if b.is_stalemate():
        return "Pat : partie nulle."
    if b.is_insufficient_material():
        return "Nulle : plus assez de matériel pour mater."
    if b.can_claim_threefold_repetition():
        return "Nulle : la même position s'est répétée trois fois."
    if b.can_claim_fifty_moves():
        return "Nulle : 50 coups sans prise ni mouvement de pion."
    return None


def etat(b: chess.Board) -> dict:
    """Tout ce dont l'échiquier a besoin pour afficher la position et n'autoriser que les coups légaux."""
    fin = _fin(b)
    dests: dict[str, list[str]] = {}
    if not fin:
        for m in b.legal_moves:
            dests.setdefault(chess.square_name(m.from_square), []).append(chess.square_name(m.to_square))
    return {"fen": b.fen(), "trait": "blancs" if b.turn == chess.WHITE else "noirs", "dests": dests,
            "echec": b.is_check(), "fin": fin, "etiquettes": etiquettes_position(b),
            "dernier": b.peek().uci() if b.move_stack else None, "ouverture": _ouverture(b)}


def _ouverture(b: chess.Board) -> dict | None:
    """Nom de l'ouverture jouée jusqu'ici (livre Lichess) et si la position est encore dans la théorie."""
    r = livre().reconnaitre_plateau(b)
    if not r:
        return None
    return {"nom": r["nom"], "eco": r["eco"], "famille": r["famille"], "theorie": r["sortie"] is None,
            "sortie": r["sortie"]}


# ==========================================================================
# Routes
# ==========================================================================
@app.get("/")
def index():
    threading.Thread(target=livre, daemon=True).start()  # le livre d'ouvertures se charge pendant l'affichage
    return render_template("index.html", langue=_langue(), langues=i18n.NOMS, partage=majauto.ACTIVE,
                           version=majauto.VERSION)


def _langue() -> str:
    """Langue choisie dans l'application (réglage « langue », une de i18n.LANGUES). Au premier lancement d'une copie
    installée, c'est celle de son installateur (langue.ini), gardée ensuite comme si le joueur l'avait choisie."""
    base = rag_service().base
    langue = base.reglage("langue", "")
    if not langue:
        langue = i18n.langue_installation()
        if langue:
            base.regler("langue", langue)
    return i18n.langue_valide(langue)


# ==========================================================================
# Composants (Stockfish, Niran, Maia, bibliothèque) et mises à jour de la copie partagée. Rien ici ne conseille.
# ==========================================================================
@app.get("/api/composants")
def api_composants():
    return jsonify(composants.liste())


@app.post("/api/composants")
def api_composants_installer():
    """Installe ce qui manque (clic du joueur) ; la bibliothèque est réindexée ensuite (vecteurs de sens)."""
    composants.lancer(apres=lambda: threading.Thread(target=_indexer_en_fond, daemon=True).start())
    return jsonify(composants.liste())


@app.get("/api/maj")
def api_maj():
    """Copie installée chez un ami : nouvelle version publiée ? (proposée, jamais imposée)."""
    return jsonify(majauto.verifier())


@app.get("/api/maj/etat")
def api_maj_etat():
    return jsonify(majauto.etat())


def _quitter_pour_maj() -> None:
    """L'installateur attend la fermeture, remplace les fichiers puis relance l'application."""
    fermer()
    niran_client.stop()
    embeddings.stop()
    os._exit(0)


@app.post("/api/maj")
def api_maj_lancer():
    if not majauto.ACTIVE:
        raise ErreurJoueur("Les mises à jour automatiques concernent la copie installée avec l'installateur.")
    st = majauto.lancer(_quitter_pour_maj)
    if st["etat"] == "erreur":
        raise ErreurJoueur(st["erreur"])
    return jsonify(st)


@app.get("/api/i18n/termes")
def api_i18n_termes():
    """Noms des ouvertures et titres des fiches dans la langue choisie (la page traduit ce qu'elle affiche)."""
    return jsonify(i18n.termes(_langue()))


@app.post("/api/etat")
def api_etat():
    b = _rejouer(_donnees())
    garde.verifier(b)
    return jsonify(etat(b))


@app.post("/api/jouer")
def api_jouer():
    """Joue un coup : renvoie tout de suite les faits (calcul instantané). Le verdict vient avec /api/juger."""
    data = _donnees()
    b = _rejouer(data)
    garde.verifier(b)
    m = _coup(b, data.get("uci", ""))
    fen_avant, san = b.fen(), san_fr(b, m)
    faits = faits_du_coup(b, m)
    tags = etiquettes_coup(b, m, faits)
    theorie = livre().est_theorie(b, m.uci())
    b.push(m)
    return jsonify(coup={"uci": m.uci(), "san": san, "fen_avant": fen_avant, "faits": [f.to_dict() for f in faits],
                         "etiquettes": tags, "theorie": theorie}, etat=etat(b))


@app.post("/api/juger")
def api_juger():
    """Verdict de Stockfish sur un coup joué depuis une position."""
    data = _donnees()
    b = _plateau_depart(data.get("fen"))
    garde.verifier(b)
    m = _coup(b, data.get("uci", ""))
    v = juger(engine(), b, m, depth=DEPTH_VERDICT, theorie=livre().est_theorie(b, m.uci()),
              precedent=_coup_precedent(data.get("precedent")))
    after = b.copy(stack=False)
    after.push(m)
    d = v.to_dict()
    d["chances_blancs"] = round(chances_blancs(v.eval_apres, after), 1)
    d["faits_sf"] = [f.to_dict() for f in faits_stockfish(b, m, v)]  # riposte, occasion manquée (fautes)
    if v.verdict in MAUVAIS:  # mémorisée pour le profil, les puzzles et les rappels de Niran
        tags = etiquettes_coup(b, m, faits_retenus(b, m, v))
        rag_service().base.noter_erreur("libre", b.fen(), m.uci(), v.coup, v.verdict, v.perte, v.meilleur,
                                        v.meilleur_uci, tags)
    return jsonify(d)


@app.post("/api/analyse")
def api_analyse():
    """Évaluation d'une position (barre d'évaluation) et meilleurs coups (indice)."""
    data = _donnees()
    b = _plateau_depart(data.get("fen"))
    garde.verifier(b)
    lignes = engine().analyse(b, depth=DEPTH_ANALYSE, multipv=max(1, min(3, int(data.get("multipv", 1)))))
    out = []
    for ln in lignes:
        coups, bb = [], b.copy(stack=False)
        for u in ln.pv[:6]:
            mv = chess.Move.from_uci(u)
            coups.append(san_fr(bb, mv))
            bb.push(mv)
        out.append({"cp": ln.cp, "mat": ln.mate, "uci": ln.best, "coups": coups})
    return jsonify(lignes=out, chances_blancs=round(chances_blancs(lignes[0] if lignes else None, b), 1))


# ==========================================================================
# Niran : explications
# ==========================================================================
_niran_lock = threading.Lock()   # une seule question à la fois (le moteur n'a qu'une place)
_reveil = {"en_cours": False, "erreur": ""}
_explications: dict[tuple, dict] = {}


def _reveiller() -> None:
    """Charge Niran en mémoire en arrière-plan (30 s à 2 min la première fois)."""
    if _reveil["en_cours"] or not niran_client.installed():
        return
    _reveil.update(en_cours=True, erreur="")

    def run():
        try:
            for _ in niran_client.wait_ready():
                pass
        except niran_client.NiranError as e:
            _reveil["erreur"] = str(e)
        finally:
            _reveil["en_cours"] = False

    threading.Thread(target=run, daemon=True).start()


def _etat_niran() -> dict:
    st = niran_client.status()
    return {"installee": st["installed"], "prete": st["running"],
            "reveil": _reveil["en_cours"] or st["loading"], "erreur": _reveil["erreur"]}


@app.get("/api/niran")
def api_niran():
    return jsonify(_etat_niran())


@app.post("/api/niran/reveiller")
def api_niran_reveiller():
    _reveiller()
    return jsonify(_etat_niran())


@app.post("/api/expliquer")
def api_expliquer():
    """Explication d'un coup (mode « coup ») ou « Pourquoi le meilleur coup est meilleur ? » (mode « pourquoi »).
    Si Niran n'est pas prête, on répond tout de suite avec l'explication tirée des faits (attente_niran = vrai)."""
    data = _donnees()
    b = _plateau_depart(data.get("fen"))
    garde.verifier(b)
    m = _coup(b, data.get("uci", ""))
    niveau = "avance" if data.get("niveau") == "avance" else "debutant"
    mode = "pourquoi" if data.get("mode") == "pourquoi" else "coup"
    essai = max(0, min(3, int(data.get("essai", 0))))  # 👎 puis « réessayer » : un peu plus de variété
    v = _verdict(b, m, data)
    langue = _langue()
    cle = (b.fen(), m.uci(), niveau, mode, v.verdict, v.meilleur_uci, langue)  # même coup, même jugement
    if cle in _explications and not essai:
        return jsonify(_explications[cle])
    aide = _aide(b, m, v, niveau, data.get("partie") or None)
    etat_n = _etat_niran()
    if not etat_n["installee"]:
        return jsonify(_avec_fiches(repli(b, m, v, mode, "Niran n'est pas installée (Départ et réglages → Composants) : "
                                                         "explication tirée des faits."), aide))
    if not etat_n["prete"]:
        _reveiller()
        r = _avec_fiches(repli(b, m, v, mode, etat_n["erreur"] or "Niran se réveille (30 s à 2 min la première "
                                                                  "fois)…"), aide)
        r["attente_niran"] = not etat_n["erreur"]
        return jsonify(r)
    temperature = 0.2 + 0.3 * essai

    def ask(messages, schema, n):
        return niran_client.chat_json(messages, schema, n, temperature)

    try:
        with _niran_lock:
            r = expliquer(b, m, v, niveau, ask, mode, aide, langue)
    except niran_client.NiranError as e:
        return jsonify(_avec_fiches(repli(b, m, v, mode, f"Niran n'a pas pu répondre ({e}) : explication tirée "
                                                         "des faits."), aide))
    _explications[cle] = r
    return jsonify(r)


def _verdict(b: chess.Board, m: chess.Move, data: dict):
    """Le verdict du coup : celui enregistré dans l'analyse de la partie (débrief), sinon Stockfish (déjà en cache
    après /api/juger : instantané). Ainsi Niran explique exactement le jugement affiché."""
    pid, ply = data.get("partie"), data.get("ply")
    if pid and isinstance(ply, int):
        p = parties_service().partie(pid)
        if p and p["analyse"] and 0 <= ply < len(p["analyse"]):
            d = p["analyse"][ply]
            if d.get("fen_avant") == b.fen() and d.get("coup_uci") == m.uci():
                return verdict_depuis_dict(d)
    return juger(engine(), b, m, depth=DEPTH_VERDICT, theorie=livre().est_theorie(b, m.uci()))


def _aide(b: chess.Board, m: chess.Move, v, niveau: str, partie_id: str | None = None) -> Aide:
    """Ce que le RAG apporte : fiches utiles, rappel des erreurs passées du même type, exemple apprécié."""
    svc = rag_service()
    texte, poids = requete_rag(b, m, v)
    fiches = [r.to_dict() for r in svc.rechercher(texte, poids, k=2)]
    rappel = {}
    if v.verdict in MAUVAIS:
        motifs = [t for t, w in poids.items() if t in LIBELLE_MOTIF and w >= 0.5]
        rappel = svc.base.erreurs_semblables(motifs, exclure_fen=b.fen(), exclure_partie=partie_id)
    ex = svc.base.bonnes_explications(list(poids), niveau, exclure=(b.fen(), m.uci()))
    exemple = f"{ex[0]['resume']} {ex[0].get('conseil', '')}".strip() if ex else ""
    return Aide(fiches=fiches, rappel=rappel, exemple=exemple)


def _avec_fiches(r: dict, aide: Aide) -> dict:
    r["fiches"] = [{"id": f["id"], "titre": f["titre"]} for f in aide.fiches]
    r["rappel"] = aide.rappel
    return r


@app.post("/api/retour")
def api_retour():
    """👍 / 👎 sur une explication de Niran. Le serveur note SA version de l'explication (pas celle de la page)."""
    data = _donnees()
    b = _plateau_depart(data.get("fen"))
    m = _coup(b, data.get("uci", ""))
    niveau = "avance" if data.get("niveau") == "avance" else "debutant"
    mode = "pourquoi" if data.get("mode") == "pourquoi" else "coup"
    note = 1 if int(data.get("note", 0)) > 0 else -1
    v = _verdict(b, m, data)
    cle = (b.fen(), m.uci(), niveau, mode, v.verdict, v.meilleur_uci, _langue())
    r = _explications.get(cle)
    if r is None:
        raise ErreurJoueur("Cette explication n'est plus en mémoire : redemande-la à Niran.")
    tags = etiquettes_coup(b, m, faits_retenus(b, m, v))
    rag_service().base.noter_retour(b.fen(), m.uci(), mode, niveau, note, r, tags)
    if note < 0:
        _explications.pop(cle, None)  # la prochaine demande sera une nouvelle explication
    return jsonify(ok=True, note=note)


# ==========================================================================
# RAG : base et bibliothèque (ouvertes au premier usage)
# ==========================================================================
_rag: RAG | None = None
_rag_lock = threading.Lock()


def rag_service() -> RAG:
    """Base data/coach.db + bibliothèque, indexée en arrière-plan (vecteurs quand le modèle est prêt)."""
    global _rag
    with _rag_lock:
        if _rag is None:
            _rag = RAG(Base(), embeddings)
            threading.Thread(target=_indexer_en_fond, daemon=True).start()
        return _rag


def _indexer_en_fond() -> None:
    try:
        _rag.indexer()
    except Exception as e:  # noqa: BLE001 - l'application marche sans bibliothèque
        app.logger.warning("Indexation de la bibliothèque impossible : %s", e)


@app.get("/api/bibliotheque")
def api_bibliotheque():
    """Recherche dans la bibliothèque (?q=texte&tags=motif:clouage,phase:finale)."""
    svc = rag_service()
    tags = [t for t in request.args.get("tags", "").split(",") if t]
    res = svc.rechercher(request.args.get("q", ""), tags, k=int(request.args.get("k", 5)))
    return jsonify(resultats=[r.to_dict() for r in res], bilan=svc.bilan, vecteurs=svc.pret_vecteurs)


# ==========================================================================
# Mes parties (Chess.com) : import, analyse en arrière-plan, débrief
# ==========================================================================
_parties: ServiceParties | None = None
_parties_lock = threading.Lock()


def parties_service() -> ServiceParties:
    global _parties
    with _parties_lock:
        if _parties is None:
            _parties = ServiceParties(rag_service().base, garde)
            _parties.relancer_anciennes()
        return _parties


@app.get("/api/parties")
def api_parties():
    svc = parties_service()
    return jsonify(parties=svc.liste(), pseudos=svc.pseudos(), suivi=svc.suivi_voulu())


@app.post("/api/parties/importer")
def api_parties_importer():
    data = _donnees()
    return jsonify(parties_service().importer(data.get("source", ""), data.get("pseudo", "")))


@app.post("/api/parties/analyser")
def api_parties_analyser():
    pid = _donnees().get("id", "")
    svc = parties_service()
    if not svc.partie(pid):
        raise ErreurJoueur("Partie inconnue.")
    svc.demander(pid)
    return jsonify(ok=True)


@app.get("/api/parties/etat")
def api_parties_etat():
    """Avancement des analyses et état du suivi. Pendant une partie en direct : seulement « une partie est en
    cours » (site, adversaire), jamais rien sur la position."""
    svc = parties_service()
    svc.demarrer_suivi()
    direct = garde.partie_en_direct()
    return jsonify(analyse=svc.etat(), suivi=svc.suivi, correspondances=garde.correspondances(),
                   direct={"site": "Chess.com", "adversaire": direct.get("adversaire", "")} if direct else None)


@app.post("/api/parties/regarder")
def api_parties_regarder():
    """L'application revient au premier plan : le suivi regarde Chess.com tout de suite (partie finie ?)."""
    parties_service().regarder_maintenant()
    return jsonify(ok=True)


@app.post("/api/reglages")
def api_reglages():
    data = _donnees()
    svc = parties_service()
    if "pseudo_chesscom" in data:
        p = (data["pseudo_chesscom"] or "").strip()
        svc.base.regler("pseudo_chesscom", sources_parties._pseudo(p) if p else "")
    if "suivi" in data:
        svc.base.regler("suivi", "1" if data["suivi"] else "0")
        if data["suivi"]:
            svc.demarrer_suivi()
    if "langue" in data:
        if data["langue"] not in i18n.LANGUES:
            raise ErreurJoueur("Langue inconnue.")
        rag_service().base.regler("langue", data["langue"])  # là où _langue() la lit
    return jsonify(pseudos=svc.pseudos(), suivi=svc.suivi_voulu(), langue=_langue())


# ==========================================================================
# Profil : le compte Chess.com lié par son pseudo (données publiques, jamais de mot de passe). Rien ici ne
# conseille sur une position : ce sont tes chiffres de compte (pas de garde fair-play).
# ==========================================================================
_compte: Compte | None = None


def compte() -> Compte:
    global _compte
    base = rag_service().base
    if _compte is None or _compte.base is not base:
        _compte = Compte(base)
    return _compte


def _compte_json(d: dict | None) -> dict:
    svc = parties_service()
    return {"compte": d, "details": compte_details(svc.pour_compte()) if d else None,
            "pseudo": svc.pseudos()["chesscom"], "suivi": svc.suivi_voulu()}


@app.get("/api/compte")
def api_compte():
    return jsonify(_compte_json(compte().actualiser()))


@app.post("/api/compte/apercu")
def api_compte_apercu():
    """« Est-ce bien toi ? » : le profil public, sans rien enregistrer."""
    return jsonify(compte().apercu(_donnees().get("pseudo", "")))


@app.post("/api/compte/lier")
def api_compte_lier():
    d = compte().lier(_donnees().get("pseudo", ""))
    parties_service().demarrer_suivi()
    return jsonify(_compte_json(d))

@app.post("/api/compte/actualiser")
def api_compte_actualiser():
    return jsonify(_compte_json(compte().actualiser(forcer=True)))


@app.post("/api/compte/delier")
def api_compte_delier():
    compte().delier()
    return jsonify(_compte_json(None))


@app.get("/api/compte/avatar")
def api_compte_avatar():
    f = compte().avatar
    data = f.read_bytes() if compte().lu() and f.exists() else b""
    typ = type_image(data)
    if not typ:
        return jsonify(erreur="Pas d'avatar."), 404
    return app.response_class(data, mimetype=typ, headers={"Cache-Control": "no-cache"})


@app.get("/api/partie")
def api_partie():
    """Débrief d'une partie TERMINÉE : chaque coup avec ses faits, sa position et le verdict de Stockfish."""
    garde.verifier()  # partie en direct contre un humain : pas de débrief, même d'une ancienne partie
    p = parties_service().partie(request.args.get("id", ""))
    if p is None:
        raise ErreurJoueur("Partie inconnue.")
    b = _plateau_depart(p["fen_depart"])
    depart = etat(b)
    items = []
    for i, u in enumerate(p["coups"]):
        m = chess.Move.from_uci(u)
        faits = faits_du_coup(b, m)
        analyse = p["analyse"][i] if p["analyse"] else None
        faits_sf = (analyse or {}).get("faits_sf", [])  # riposte de l'adversaire, occasion manquée : en tête
        theorie = livre().est_theorie(b, u)
        item = {"uci": u, "san": san_fr(b, m), "fen_avant": b.fen(),
                "faits": faits_sf + [f.to_dict() for f in faits], "etiquettes": etiquettes_coup(b, m, faits),
                "theorie": theorie}
        if analyse and "classe" not in analyse:  # analysée avant le classement (Brillant, Meilleur, Théorie…)
            completer(b, m, analyse, theorie)
        b.push(m)
        item["etat"] = etat(b)
        item["verdict"] = analyse
        items.append(item)
    infos = {k: p[k] for k in ("id", "source", "url", "couleur", "date", "blancs", "noirs", "elo_blancs",
                               "elo_noirs", "resultat", "score", "fin", "cadence", "controle", "ouverture",
                               "adversaire", "fen_depart")}
    ouv = livre().reconnaitre(p["fen_depart"], p["coups"])
    if ouv:  # nom du livre, et qui a quitté la théorie en premier
        infos["ouverture"] = ouv["nom"]
        if ouv["sortie"] is not None:
            apres = items[ouv["sortie"]]["etat"]["trait"]  # le trait APRÈS le coup : l'autre camp
            ouv["sortie_couleur"] = "blancs" if apres == "noirs" else "noirs"
            ouv["sortie_coup"] = items[ouv["sortie"]]["san"]
    return jsonify(partie=infos, etat_initial=depart, coups=items, bilan=p["bilan"], ouverture=ouv)


@app.get("/api/ouvertures")
def api_ouvertures():
    out = []
    for groupe, nom, coups in OUVERTURES:
        b = chess.Board()
        ucis = [b.push_san(s).uci() for s in coups.split()]
        out.append({"groupe": groupe, "nom": nom, "coups": ucis})
    return jsonify(out)


# ==========================================================================
# Bibliothèque d'ouvertures : explorateur, entraînement, répertoire. Toutes conseillent : garde fair-play.
# ==========================================================================
@app.post("/api/livre")
def api_livre():
    """Explorateur : l'ouverture de la position et les coups de théorie qui la suivent."""
    b = _rejouer(_donnees())
    garde.verifier(b)
    return jsonify(ouverture=_ouverture(b), coups=livre().coups_du_livre(b))


@app.post("/api/livre/coup")
def api_livre_coup():
    """Entraînement : le coup de l'adversaire, pris dans la théorie (la ligne choisie tant qu'on y est)."""
    data = _donnees()
    b = _rejouer(data)
    garde.verifier(b)
    ligne = [u for u in (data.get("ligne") or []) if isinstance(u, str)]
    return jsonify(uci=livre().coup_adverse(b, ligne))


@app.get("/api/livre/familles")
def api_livre_familles():
    garde.verifier()
    return jsonify([{k: f[k] for k in ("famille", "famille_en", "eco")} | {"lignes": len(f["lignes"])}
                    for f in livre().familles()])


@app.get("/api/livre/lignes")
def api_livre_lignes():
    garde.verifier()
    nom = request.args.get("famille", "")
    f = next((f for f in livre().familles() if f["famille_en"] == nom), None)
    if f is None:
        raise ErreurJoueur("Ouverture inconnue.")
    return jsonify(f)


@app.get("/api/repertoire")
def api_repertoire():
    """Mon répertoire, d'après les parties TERMINÉES importées."""
    garde.verifier()
    return jsonify(repertoire(parties_service().pour_repertoire(), livre()))


@app.get("/api/ouvertures/catalogue")
def api_ouvertures_catalogue():
    """Onglet « Ouvertures » : attaques, défenses, tes ouvertures et celle à travailler en priorité."""
    garde.verifier()
    lv = livre()
    return jsonify(catalogue(lv, repertoire(parties_service().pour_repertoire(), lv)))


@app.post("/api/ouvertures/presentation")
def api_ouvertures_presentation():
    """Présentation d'une ligne coup par coup (faits de python-chess, noms du livre) et l'idée de l'ouverture."""
    data = _donnees()
    b = _rejouer({"coups": data.get("coups")})
    garde.verifier(b)
    ucis = [m.uci() for m in b.move_stack]
    idee = idees(str(data.get("famille_en") or ""), lire_fiches())
    if idee and _langue() != "fr":
        titre, texte = i18n.fiche(idee["id"], idee["titre"], "", _langue())
        if texte:
            idee = {**idee, "titre": titre, "texte": texte.split("\n\n", 1)[0].strip()}
    return jsonify(coups=presentation(livre(), ucis), idees=idee)


@app.post("/api/ouvertures/variantes")
def api_ouvertures_variantes():
    """Toutes les variantes nommées qui prolongent une ligne (la fiche n'en montre d'abord que quelques-unes)."""
    data = _donnees()
    b = _rejouer({"coups": data.get("coups")})
    garde.verifier(b)
    camp = data.get("camp") if data.get("camp") in ("blancs", "noirs") else "blancs"
    return jsonify(variantes=toutes_variantes(livre(), [m.uci() for m in b.move_stack], camp))


@app.get("/api/ouvertures/fiche")
def api_ouvertures_fiche():
    """Fiche d'une famille du livre, jouée avec les blancs ou les noirs."""
    garde.verifier()
    lv = livre()
    f = fiche(lv, repertoire(parties_service().pour_repertoire(), lv), request.args.get("famille", ""),
              request.args.get("camp", "blancs"))
    if f is None:
        raise ErreurJoueur("Ouverture inconnue.")
    return jsonify(f)


# ==========================================================================
# Progresser : exercices, finales, profil, plan de la semaine, discussion. Tout conseille : garde fair-play.
# ==========================================================================
_exercices: Exercices | None = None
DEPTH_FINALE = 18


_exercices_lock = threading.Lock()


def exercices() -> Exercices:
    global _exercices
    base = rag_service().base  # (hors du verrou : rag_service prend le sien)
    with _exercices_lock:
        if _exercices is None or _exercices.base is not base:
            _exercices = Exercices(base)
        return _exercices


def _finales_avec_resultats() -> list[dict]:
    base = rag_service().base
    out = []
    for f in finales_mod.liste():
        r = json.loads(base.reglage(f"finale:{f['id']}", "{}"))
        out.append({**f, "essais": r.get("essais", 0), "reussie": bool(r.get("reussites"))})
    return out


def _profil() -> dict:
    svc = parties_service()
    return calculer_profil(svc.pour_repertoire(), Counter(svc.base.motifs_erreurs()), exercices().bilan())


def _cle_plan(base, sem: str) -> str:
    """Un plan par semaine ET par compte : changer de compte ne montre pas le plan d'un autre."""
    return f"plan:{sem}:{base.pseudo_actif().lower()}"


def _plan(prof: dict) -> dict:
    base = rag_service().base
    sem = plan_mod.semaine()
    texte = base.reglage(_cle_plan(base, sem))
    if not texte and base.pseudo_actif().lower() == PSEUDO_DEFAUT.lower():
        texte = base.reglage(f"plan:{sem}")  # plan fait avant les plans par compte (compte par défaut)
    if texte:
        return json.loads(texte)
    fiche = None
    if prof["motifs"]:
        res = rag_service().rechercher(prof["motifs"][0]["libelle"], {prof["motifs"][0]["motif"]: 1.0}, k=1)
        fiche = {"id": res[0].fiche_id, "titre": res[0].titre} if res else None
    p = plan_mod.generer(sem, prof, repertoire(parties_service().pour_repertoire(), livre()),
                         _finales_avec_resultats(), fiche)
    base.regler(_cle_plan(base, sem), json.dumps(p, ensure_ascii=False))
    return p


@app.get("/api/progres")
def api_progres():
    garde.verifier()
    prof = _profil()
    return jsonify(profil=prof, plan=_plan(prof), finales=_finales_avec_resultats())


@app.post("/api/plan/cocher")
def api_plan_cocher():
    garde.verifier()
    data = _donnees()
    base = rag_service().base
    p = _plan(_profil())
    for j in p["jours"]:
        for t in j["taches"]:
            if t["id"] == data.get("id"):
                t["fait"] = bool(data.get("fait"))
    base.regler(_cle_plan(base, p["semaine"]), json.dumps(p, ensure_ascii=False))
    return jsonify(p)


@app.get("/api/fiche")
def api_fiche():
    garde.verifier()
    base = rag_service().base
    with base.tx() as c:
        r = c.execute("SELECT id, titre, texte FROM fiches WHERE id = ?", (request.args.get("id", ""),)).fetchone()
    if not r:
        raise ErreurJoueur("Fiche inconnue.")
    titre, texte = i18n.fiche(r["id"], r["titre"], r["texte"], _langue())
    return jsonify(id=r["id"], titre=titre, texte=texte)


@app.get("/api/exercices")
def api_exercices():
    garde.verifier()
    ex = exercices()
    return jsonify(exercices=ex.a_faire(motif=request.args.get("motif") or None), bilan=ex.bilan())


@app.get("/api/exercices/indice")
def api_exercices_indice():
    fen = request.args.get("fen", "")
    garde.verifier(_plateau_depart(fen))
    x = exercices().exercice(fen)
    if not x:
        raise ErreurJoueur("Exercice inconnu.")
    return jsonify(indice=Exercices.indice(fen, x["solution_uci"]))


@app.post("/api/exercices/repondre")
def api_exercices_repondre():
    """Ta réponse à un exercice : Stockfish la juge (le coup recommandé, ou un autre presque aussi bon)."""
    data = _donnees()
    b = _plateau_depart(data.get("fen"))
    garde.verifier(b)
    x = exercices().exercice(b.fen())
    if not x:
        raise ErreurJoueur("Exercice inconnu.")
    m = _coup(b, data.get("uci", ""))
    v = juger(engine(), b, m, depth=DEPTH_VERDICT)
    reussi = m.uci() == x["solution_uci"] or v.est_le_meilleur or v.perte < TOLERANCE
    after = b.copy(stack=False)
    after.push(m)
    d = v.to_dict()
    d["chances_blancs"] = round(chances_blancs(v.eval_apres, after), 1)
    d["faits_sf"] = [f.to_dict() for f in faits_stockfish(b, m, v)]
    d["exercice"] = {"reussi": reussi, "solution": x["solution"], "solution_uci": x["solution_uci"],
                     **exercices().reponse(b.fen(), reussi)}
    return jsonify(d)


@app.post("/api/finales/coup")
def api_finales_coup():
    """Finale contre Stockfish : où en est-on après ton coup, et la réponse de Stockfish."""
    data = _donnees()
    f = finales_mod.PAR_ID.get(data.get("id", ""))
    if not f:
        raise ErreurJoueur("Finale inconnue.")
    b = _rejouer({"fen_depart": f["fen"], "coups": data.get("coups") or []})
    garde.verifier(b)
    moi = chess.WHITE if f["camp"] == "blancs" else chess.BLACK
    j_commence = chess.Board(f["fen"]).turn == moi
    mes_coups = [m for i, m in enumerate(b.move_stack) if (i % 2 == 0) == j_commence]
    promu, coups_joueur = any(m.promotion for m in mes_coups), len(mes_coups)

    def etat_finale():
        lignes = engine().analyse(b, depth=DEPTH_FINALE) if not b.is_game_over() else []
        ln = lignes[0] if lignes else None
        return finales_mod.bilan(f, b, ln.cp if ln else None, ln.mate if ln else None, coups_joueur, promu), ln

    st, ln = etat_finale()
    uci = None
    if not st["fini"] and b.turn != moi and ln and ln.best:
        uci = ln.best
        b.push(chess.Move.from_uci(uci))
        st, _ = etat_finale()
    if st["fini"]:
        base = rag_service().base
        r = json.loads(base.reglage(f"finale:{f['id']}", "{}"))
        r["essais"] = r.get("essais", 0) + 1
        r["reussites"] = r.get("reussites", 0) + int(st["reussi"])
        base.regler(f"finale:{f['id']}", json.dumps(r))
    return jsonify(uci=uci, **st)


# ==========================================================================
# Jouer contre Maia : un adversaire qui joue comme un humain d'un niveau donné. Sur NOTRE échiquier : le coaching
# en direct y est permis ; la garde fair-play est quand même vérifiée (rien pendant une partie contre un humain).
# ==========================================================================
@app.get("/api/maia")
def api_maia():
    """Maia est-elle installée, ses niveaux, et celui qui est proposé d'après ton classement Chess.com."""
    garde.verifier()
    cc = parties_service().classement_chesscom()
    return jsonify(installee=maia_mod.installed(), niveaux=maia_mod.NIVEAUX, chesscom=cc,
                   propose=maia_mod.niveau_proche(cc["classement"] if cc else None))


@app.post("/api/maia/coup")
def api_maia_coup():
    """Le coup de Maia dans la position (la partie entière est envoyée : Maia regarde aussi les derniers coups)."""
    data = _donnees()
    b = _rejouer(data)
    garde.verifier(b)
    try:
        niveau = int(data.get("niveau", 0))
    except (TypeError, ValueError):
        niveau = 0
    if niveau not in maia_mod.NIVEAUX:
        raise ErreurJoueur(f"Niveau de Maia inconnu : choisis de {maia_mod.NIVEAUX[0]} à {maia_mod.NIVEAUX[-1]}.")
    if _fin(b):
        return jsonify(uci=None)
    return jsonify(uci=maia().coup(b, niveau))


@app.post("/api/discussion")
def api_discussion():
    """Une question à Niran. Avec « fen » : les faits de cette position (et l'avis de Stockfish) sont fournis."""
    data = _donnees()
    question = str(data.get("question") or "").strip()[:1000]
    if not question:
        raise ErreurJoueur("Écris ta question.")
    historique = data.get("historique")
    historique = [h for h in historique[-6:] if isinstance(h, dict)] if isinstance(historique, list) else []
    fen = data.get("fen")
    b = _plateau_depart(fen) if fen else None
    garde.verifier(*([b] if b else []))
    svc = rag_service()
    langue = _langue()
    fiches = [r.to_dict() for r in svc.rechercher(question, {}, k=3)]
    if langue != "fr":  # question dans une autre langue : les fiches traduites qui en parlent passent devant
        ids = i18n.rechercher(question, langue)
        par_id = {f.id: f for f in lire_fiches()}
        en_tete = [{"id": i, "titre": par_id[i].titre, "categorie": par_id[i].categorie, "texte": par_id[i].texte}
                   for i in ids if i in par_id]
        fiches = (en_tete + [f for f in fiches if f["id"] not in ids])[:3]
    position = _faits_position(b) if b else ""
    etat_n = _etat_niran()
    if not etat_n["installee"]:
        return jsonify(discussion.repli(fiches, "Niran n'est pas installée (Départ et réglages → Composants).", langue))
    if not etat_n["prete"]:
        _reveiller()
        r = discussion.repli(fiches, etat_n["erreur"] or "Niran se réveille (30 s à 2 min la première fois)…",
                             langue)
        r["attente_niran"] = not etat_n["erreur"]
        return jsonify(r)

    def ask(messages, schema, n):
        return niran_client.chat_json(messages, schema, n, 0.4)

    try:
        with _niran_lock:
            r = discussion.repondre(question, historique, fiches, _profil(), position, ask,
                                    langue)
    except niran_client.NiranError as e:
        return jsonify(discussion.repli(fiches, f"Niran n'a pas pu répondre ({e}).", langue))
    return jsonify(r)


def _faits_position(b: chess.Board) -> str:
    """Faits d'une position pour la discussion : trait, ouverture, phase, matériel, avis de Stockfish."""
    lignes = [f"Trait : les {COULEUR[b.turn]}."]
    e = livre().ouverture_position(b)
    if e:
        lignes.append(f"Ouverture : {e.nom}.")
    tags = etiquettes_position(b)
    lignes.append("Étiquettes : " + ", ".join(t for t in tags if not t.startswith("trait:")) + ".")
    if not b.is_game_over():
        ln = engine().analyse(b, depth=DEPTH_VERDICT)
        if ln and ln[0].best:
            best = chess.Move.from_uci(ln[0].best)
            c = chances_blancs(ln[0], b)
            lignes.append(f"Meilleur coup selon Stockfish : {san_fr(b, best)}. Chances de gain des Blancs : "
                          f"{c:.0f} %.")
    return "\n".join(lignes)


if __name__ == "__main__":
    import webbrowser

    threading.Timer(1.0, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}")).start()
    try:
        app.run(host="127.0.0.1", port=PORT, debug=False, threaded=True)
    finally:
        fermer()
        niran_client.stop()
        embeddings.stop()
