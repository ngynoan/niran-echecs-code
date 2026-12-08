"""
Compte Chess.com lié : l'onglet « Profil ».

Connexion par le pseudo, sans mot de passe : Niran ne le demande et ne le garde jamais. Après un aperçu « Est-ce bien
toi ? », Niran lit tes données PUBLIQUES (profil, classements, records) par l'API publique de Chess.com, et suit ton
compte (import des parties terminées, analyse, profil).

Les données du site sont gardées dans la base (réglage « compte_chesscom ») et rafraîchies au plus toutes les
30 min : l'onglet s'ouvre tout de suite, même sans Internet. L'avatar est copié dans data/compte/ (aucune image
chargée depuis Internet par la page).

Le reste vient de tes parties importées : courbe de classement, séries, meilleure victoire, comment tu gagnes et
perds, quand tu joues, adversaires fréquents. Rien ici ne conseille sur une position : pas de garde fair-play.
"""

from __future__ import annotations

import json
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from config import DATA_DIR
from parties import sources

CLE = "compte_chesscom"
RAFRAICHIR = 1800            # s : âge maximal des données du site avant de les relire
DOSSIER = DATA_DIR / "compte"

CADENCES_SITE = {"chess_rapid": "rapide", "chess_blitz": "blitz", "chess_bullet": "bullet",
                 "chess_daily": "correspondance", "chess960_daily": "960 (correspondance)"}
STATUT = {"basic": "Basic", "premium": "Premium", "gold": "Gold", "platinum": "Platinum", "diamond": "Diamond",
          "staff": "Équipe Chess.com", "mod": "Modérateur", "closed": "Compte fermé",
          "closed:fair_play_violations": "Compte fermé (fair-play)"}
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
TRANCHES = [("nuit", 0, 6), ("matin", 6, 12), ("après-midi", 12, 18), ("soir", 18, 24)]


def _profil(j: dict) -> dict:
    """Le profil du site, en clair. Le pseudo garde sa casse (celle de l'adresse du profil)."""
    url = j.get("url", "")
    pays = (j.get("country") or "").rstrip("/").rsplit("/", 1)[-1]
    return {
        "pseudo": url.rstrip("/").rsplit("/", 1)[-1] if url else j.get("username", ""),
        "nom": j.get("name") or "", "titre": j.get("title") or "", "pays": pays if len(pays) == 2 else "",
        "lieu": j.get("location") or "", "inscrit": j.get("joined"), "derniere_connexion": j.get("last_online"),
        "abonnes": j.get("followers", 0), "statut": STATUT.get(j.get("status", ""), j.get("status", "")),
        "ligue": j.get("league") or "", "streamer": bool(j.get("is_streamer")), "verifie": bool(j.get("verified")),
        "url": url, "avatar_url": j.get("avatar") or "",
    }


def _stats(s: dict) -> dict:
    cadences = []
    for cle, nom in CADENCES_SITE.items():
        c = s.get(cle)
        if not c or "last" not in c:
            continue
        rec = c.get("record", {})
        best = c.get("best") or {}
        cadences.append({
            "cadence": nom, "actuel": c["last"].get("rating"), "actuel_date": c["last"].get("date"),
            "meilleur": best.get("rating"), "meilleur_date": best.get("date"), "meilleur_partie": best.get("game"),
            "victoires": rec.get("win", 0), "defaites": rec.get("loss", 0), "nulles": rec.get("draw", 0),
        })
    t = s.get("tactics") or {}
    pr = (s.get("puzzle_rush") or {}).get("best") or {}
    return {
        "cadences": cadences,
        "tactiques": {"plus_haut": (t.get("highest") or {}).get("rating"),
                      "plus_haut_date": (t.get("highest") or {}).get("date")} if t else None,
        "puzzle_rush": {"score": pr.get("score"), "essais": pr.get("total_attempts")} if pr else None,
        "fide": s.get("fide") or None,
    }


class Compte:
    def __init__(self, base, dossier: Path = DOSSIER):
        self.base = base
        self.dossier = dossier

    # ------------------------------------------------------------------ état enregistré
    def lu(self) -> dict | None:
        txt = self.base.reglage(CLE, "")
        try:
            return json.loads(txt) if txt else None
        except ValueError:
            return None

    def _ecrire(self, d: dict | None) -> None:
        self.base.regler(CLE, json.dumps(d, ensure_ascii=False) if d else "")

    @property
    def avatar(self) -> Path:
        return self.dossier / "avatar"

    # ------------------------------------------------------------------ liaison
    def apercu(self, pseudo: str) -> dict:
        """« Est-ce bien toi ? » : le profil et les classements, sans rien enregistrer."""
        return {"profil": _profil(sources.chesscom_joueur(pseudo)), "stats": _stats(sources.chesscom_stats(pseudo))}

    def lier(self, pseudo: str) -> dict:
        """Lie le compte : données du site, pseudo pour l'import, suivi des nouvelles parties."""
        a = self.apercu(pseudo)
        d = {"pseudo": a["profil"]["pseudo"], "lie_le": int(time.time()), "maj_le": int(time.time()), **a}
        self._copier_avatar(d)
        self._ecrire(d)
        self.base.regler("pseudo_chesscom", d["pseudo"])
        self.base.regler("suivi", "1")
        return d

    def delier(self) -> None:
        """Oublie le compte (tes parties importées restent)."""
        self._ecrire(None)
        if self.avatar.exists():
            self.avatar.unlink()

    def actualiser(self, forcer: bool = False) -> dict | None:
        """Relit le site si les données ont plus de 30 min (ou si on le demande). Sans Internet : on garde les
        anciennes, avec l'erreur pour le dire."""
        d = self.lu()
        if not d or (not forcer and time.time() - d.get("maj_le", 0) < RAFRAICHIR):
            return d
        try:
            a = self.apercu(d["pseudo"])
        except sources.SourceError as e:
            if forcer:
                raise
            return {**d, "erreur": str(e)}
        d.update(a, maj_le=int(time.time()))
        self._copier_avatar(d)
        self._ecrire(d)
        return d

    def _copier_avatar(self, d: dict) -> None:
        url = d["profil"].get("avatar_url")
        d["profil"]["avatar"] = False
        if not url:
            return
        try:
            data = sources.chesscom_avatar(url)
        except sources.SourceError:
            d["profil"]["avatar"] = self.avatar.exists()  # l'ancienne copie, s'il y en a une
            return
        self.dossier.mkdir(parents=True, exist_ok=True)
        self.avatar.write_bytes(data)
        d["profil"]["avatar"] = True


def type_image(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data.startswith(b"\xff\xd8"):
        return "image/jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


# ---------------------------------------------------------------------- d'après tes parties importées
def _elo(r: dict) -> int | None:
    return r["elo_blancs"] if r["couleur"] == "blancs" else r["elo_noirs"]


def _elo_adv(r: dict) -> int | None:
    return r["elo_noirs"] if r["couleur"] == "blancs" else r["elo_blancs"]


def details(parties: list[dict]) -> dict:
    """parties : lignes de la table (source, url, id, date ISO UTC, couleur, blancs, noirs, elo_blancs, elo_noirs,
    score, fin, cadence, coups), dans n'importe quel ordre."""
    ps = sorted(parties, key=lambda r: r["date"])
    if not ps:
        return {"parties": 0}
    # courbe de classement par cadence (chaque partie classée : ton classement à ce moment-là)
    courbes: dict[str, list] = {}
    for r in ps:
        if _elo(r):
            courbes.setdefault(r["cadence"] or "?", []).append({"date": r["date"], "elo": _elo(r), "score": r["score"]})
    # séries
    plus_longue = actuelle = 0
    for r in ps:
        actuelle = actuelle + 1 if r["score"] == 1 else 0
        plus_longue = max(plus_longue, actuelle)
    serie = {"victoires_max": plus_longue, "en_cours": 0, "type": None}
    dernier = ps[-1]["score"]
    for r in reversed(ps):
        if r["score"] != dernier:
            break
        serie["en_cours"] += 1
    serie["type"] = {1: "victoires", 0: "défaites", 0.5: "nulles"}[dernier]
    # meilleure victoire : l'adversaire le mieux classé battu
    gagnees = [r for r in ps if r["score"] == 1 and _elo_adv(r)]
    meilleure = max(gagnees, key=_elo_adv, default=None)
    adv = [_elo_adv(r) for r in ps if _elo_adv(r)]
    # comment tu gagnes / tu perds
    gains = Counter(r["fin"] for r in ps if r["score"] == 1)
    pertes = Counter(r["fin"] for r in ps if r["score"] == 0)
    # quand tu joues (heure de cet ordinateur) et ton score à ces moments-là
    jours = [{"jour": j, "parties": 0, "points": 0.0} for j in JOURS]
    tranches = [{"tranche": t, "parties": 0, "points": 0.0} for t, _, _ in TRANCHES]
    for r in ps:
        try:
            dt = datetime.fromisoformat(r["date"]).astimezone()
        except ValueError:
            continue
        jours[dt.weekday()]["parties"] += 1
        jours[dt.weekday()]["points"] += r["score"]
        k = next(i for i, (_, a, b) in enumerate(TRANCHES) if a <= dt.hour < b)
        tranches[k]["parties"] += 1
        tranches[k]["points"] += r["score"]
    for x in jours + tranches:
        points = x.pop("points")
        x["score"] = round(100 * points / x["parties"]) if x["parties"] else None
    # adversaires les plus affrontés
    face: dict[str, dict] = {}
    for r in ps:
        a = r["noirs"] if r["couleur"] == "blancs" else r["blancs"]
        f = face.setdefault(a.lower(), {"pseudo": a, "parties": 0, "points": 0.0})
        f["parties"] += 1
        f["points"] += r["score"]
    adversaires = sorted(face.values(), key=lambda f: (-f["parties"], f["pseudo"].lower()))[:5]
    longueurs = [len(r["coups"].split()) // 2 + len(r["coups"].split()) % 2 for r in ps if r.get("coups")]
    return {
        "parties": len(ps), "premiere": ps[0]["date"], "derniere": ps[-1]["date"],
        "courbes": courbes, "serie": serie,
        "meilleure_victoire": {"adversaire": meilleure["noirs"] if meilleure["couleur"] == "blancs" else meilleure["blancs"],
                               "elo": _elo_adv(meilleure), "date": meilleure["date"], "id": meilleure["id"],
                               "url": meilleure["url"]} if meilleure else None,
        "adversaire_moyen": round(sum(adv) / len(adv)) if adv else None,
        "gains": gains.most_common(), "pertes": pertes.most_common(),
        "jours": jours, "tranches": tranches, "adversaires": adversaires,
        "coups_moyen": round(sum(longueurs) / len(longueurs)) if longueurs else None,
    }
