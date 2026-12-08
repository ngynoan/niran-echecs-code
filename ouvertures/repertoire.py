"""
« Mon répertoire » : ce que tu joues dans l'ouverture d'après tes parties importées, par couleur et par famille.
Pour chaque famille : nombre de parties, score, précision sur tes 12 premiers coups (d'après l'analyse
enregistrée de Stockfish), où la partie sort de la théorie et qui en sort, et tes fautes d'ouverture (les
positions où tu t'es trompé, en tête celles qui reviennent d'une partie à l'autre).
"""

from __future__ import annotations

from collections import Counter
from statistics import median

import chess

from ouvertures.livre import Livre, etiquette
from ouvertures.traduction import traduire_famille

COUPS_OUVERTURE = 24      # demi-coups regardés pour la précision et les fautes d'ouverture (12 coups chacun)
MAUVAIS = ("imprecision", "erreur", "gaffe")
GRAVES = ("erreur", "gaffe")
HORS_LIVRE = "Hors du livre"


def _couleur_du_coup(fen_depart: str | None, i: int) -> str:
    blancs_d_abord = chess.Board(fen_depart).turn == chess.WHITE if fen_depart else True
    return "blancs" if (i % 2 == 0) == blancs_d_abord else "noirs"


def repertoire(parties: list[dict], lv: Livre) -> dict:
    """parties : {id, date, couleur, score, fen_depart, coups (UCI), analyse (liste ou None)}."""
    groupes: dict[tuple[str, str], dict] = {}
    for p in parties:
        r = lv.reconnaitre(p["fen_depart"], p["coups"])
        fam_en = r["famille_en"] if r else HORS_LIVRE
        g = groupes.setdefault((p["couleur"], fam_en), {
            "famille": traduire_famille(fam_en) if r else HORS_LIVRE, "famille_en": fam_en,
            "etiquette": etiquette(fam_en) if r else "", "parties": 0, "points": 0.0,
            "gagnees": 0, "nulles": 0, "perdues": 0, "_lignes": Counter(), "_precisions": [], "_sorties": [],
            "_sorties_moi": 0, "_analysees": 0, "_fautes": {}, "exemple": None})
        g["parties"] += 1
        g["points"] += p["score"]
        g["gagnees" if p["score"] == 1 else "perdues" if p["score"] == 0 else "nulles"] += 1
        if r:
            g["_lignes"][r["nom"]] += 1
            if r["sortie"] is not None:
                g["_sorties"].append(r["sortie"])
                g["_sorties_moi"] += _couleur_du_coup(p["fen_depart"], r["sortie"]) == p["couleur"]
        if g["exemple"] is None or p["date"] > g["exemple"]["date"]:
            g["exemple"] = {"id": p["id"], "date": p["date"]}
        analyse = p.get("analyse")
        if not analyse:
            continue
        g["_analysees"] += 1
        for i, d in enumerate(analyse[:COUPS_OUVERTURE]):
            if d["couleur"] != p["couleur"]:
                continue
            g["_precisions"].append(d["precision"])
            if d["verdict"] in MAUVAIS:
                f = g["_fautes"].setdefault((d["fen_avant"], d["coup_uci"]), {
                    "coup": f"{d['numero']} {d['coup']}", "verdict": d["verdict"], "libelle": d["libelle"],
                    "meilleur": d["meilleur"], "perte": d["perte"], "fois": 0, "partie": p["id"], "ply": i + 1,
                    "theorie": lv.est_theorie(chess.Board(d["fen_avant"]), d["coup_uci"])})
                f["fois"] += 1

    out = {"blancs": [], "noirs": []}
    for (couleur, _), g in groupes.items():
        precisions, sorties = g.pop("_precisions"), g.pop("_sorties")
        fautes = sorted(g.pop("_fautes").values(), key=lambda f: (-f["fois"], -(f["verdict"] in GRAVES), -f["perte"]))
        g["score"] = round(100 * g["points"] / g["parties"])
        g["precision"] = round(sum(precisions) / len(precisions), 1) if precisions else None
        g["analysees"] = g.pop("_analysees")
        g["lignes"] = [{"nom": n, "parties": k} for n, k in g.pop("_lignes").most_common(3)]
        g["sortie_mediane"] = None
        if sorties:  # numéro du coup (1, 2, 3…) où la partie quitte la théorie, en général
            g["sortie_mediane"] = int(median(sorties)) // 2 + 1
        g["sorties"] = len(sorties)
        g["sorties_moi"] = g.pop("_sorties_moi")
        g["fautes"] = fautes[:3]
        g["fautes_total"] = sum(f["fois"] for f in fautes)
        out[couleur].append(g)
    for couleur in out:
        out[couleur].sort(key=lambda g: (g["famille_en"] == HORS_LIVRE, -g["parties"], g["famille"]))
    return out
