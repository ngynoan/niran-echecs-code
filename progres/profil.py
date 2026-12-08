"""
Profil du joueur, calculé uniquement à partir de faits : résultats des parties importées, analyses de Stockfish
(précision, fautes, courbe des chances) et fautes notées dans la base. Rien n'est inventé : sans données, le profil
le dit.
"""

from __future__ import annotations

from collections import Counter

from coach.explication import LIBELLE_MOTIF

PHASES = {"ouverture": "l'ouverture", "milieu": "le milieu de partie", "finale": "la finale"}
GAGNANT = 85.0      # chances (%) au-dessus desquelles une position est « gagnante »
PERDANT = 15.0
MIN_COUPS_PHASE = 10


def _moyenne(xs: list[float]) -> float | None:
    return round(sum(xs) / len(xs), 1) if xs else None


def profil(parties: list[dict], motifs_erreurs: Counter, exercices: dict) -> dict:
    """parties : {id, date, couleur, score, cadence, fin, analyse (liste ou None), bilan (dict ou None)}.
    motifs_erreurs : nombre de fautes par étiquette « motif:… » (toutes origines). exercices : Exercices.bilan()."""
    parties = sorted(parties, key=lambda p: p["date"])
    n = len(parties)
    res = Counter("gagnees" if p["score"] == 1 else "perdues" if p["score"] == 0 else "nulles" for p in parties)
    par_cadence: dict[str, dict] = {}
    for p in parties:
        c = par_cadence.setdefault(p["cadence"] or "?", {"parties": 0, "points": 0.0})
        c["parties"] += 1
        c["points"] += p["score"]
    par_couleur = {}
    for coul in ("blancs", "noirs"):
        siennes = [p for p in parties if p["couleur"] == coul]
        par_couleur[coul] = {"parties": len(siennes),
                             "score": round(100 * sum(p["score"] for p in siennes) / len(siennes)) if siennes else None}

    analysees = [p for p in parties if p.get("bilan") and p.get("analyse")]
    precisions = [p["bilan"]["camps"][p["couleur"]]["precision"] for p in analysees
                  if p["bilan"]["camps"][p["couleur"]]["precision"] is not None]
    tendance = None
    if len(precisions) >= 6:
        recentes, avant = precisions[-5:], precisions[:-5][-5:]
        tendance = round(sum(recentes) / len(recentes) - sum(avant) / len(avant), 1)

    phases = {ph: {"coups": 0, "_prec": [], "graves": 0} for ph in PHASES}
    non_converties, remontees, temps_perdues = [], [], 0
    for p in analysees:
        for d in p["analyse"]:
            if d["couleur"] != p["couleur"]:
                continue
            ph = phases[d["phase"]]
            ph["coups"] += 1
            ph["_prec"].append(d["precision"])
            ph["graves"] += d["verdict"] in ("erreur", "gaffe")
        mes_chances = [c if p["couleur"] == "blancs" else 100 - c for c in p["bilan"]["courbe"]]
        if max(mes_chances) >= GAGNANT and p["score"] < 1:
            non_converties.append({"id": p["id"], "date": p["date"], "score": p["score"]})
        if min(mes_chances) <= PERDANT and p["score"] > 0:
            remontees.append({"id": p["id"], "date": p["date"], "score": p["score"]})
    for p in parties:
        temps_perdues += p["score"] == 0 and "temps" in (p.get("fin") or "")
    for ph in phases.values():
        prec = ph.pop("_prec")
        ph["precision"] = _moyenne(prec)
        ph["graves_par_10"] = round(10 * ph["graves"] / ph["coups"], 1) if ph["coups"] else None

    motifs = [{"motif": m, "libelle": LIBELLE_MOTIF[m], "fois": k}
              for m, k in motifs_erreurs.most_common() if m in LIBELLE_MOTIF][:5]

    # forces et points à travailler : des phrases tirées des chiffres ci-dessus
    forces, travail = [], []
    mesurees = {k: v for k, v in phases.items() if v["coups"] >= MIN_COUPS_PHASE and v["precision"] is not None}
    faible = None
    if len(mesurees) >= 2:
        best = max(mesurees, key=lambda k: mesurees[k]["precision"])
        worst = min(mesurees, key=lambda k: mesurees[k]["precision"])
        if mesurees[best]["precision"] - mesurees[worst]["precision"] >= 3:  # sinon, pas de vraie différence
            faible = worst
            forces.append(f"Tu joues le mieux dans {PHASES[best]} (précision {mesurees[best]['precision']:.0f} %).")
            travail.append(f"C'est dans {PHASES[worst]} que tu perds le plus (précision "
                           f"{mesurees[worst]['precision']:.0f} %, {mesurees[worst]['graves']} erreur(s) ou "
                           "gaffe(s)).")
    if motifs:
        travail.append(f"Faute la plus fréquente : {motifs[0]['libelle']} ({motifs[0]['fois']} fois).")
    if non_converties:
        travail.append(f"{len(non_converties)} partie(s) gagnante(s) non gagnée(s) : apprends à convertir "
                       "un avantage (simplifier, finales).")
    if remontees:
        forces.append(f"Combativité : {len(remontees)} partie(s) sauvée(s) ou gagnée(s) depuis une position "
                      "perdante.")
    if tendance is not None:
        (forces if tendance > 0 else travail).append(
            f"Précision des 5 dernières parties : {'+' if tendance > 0 else ''}{tendance} points par rapport aux 5 "
            "précédentes.")
    if temps_perdues:
        travail.append(f"{temps_perdues} défaite(s) au temps : garde du temps pour la fin de partie.")
    for coul, c in par_couleur.items():
        if c["parties"] >= 3 and c["score"] is not None and c["score"] >= 60:
            forces.append(f"Bon score avec les {coul} : {c['score']} % sur {c['parties']} parties.")

    return {
        "parties": n, "analysees": len(analysees), "resultats": {k: res.get(k, 0) for k in ("gagnees", "nulles", "perdues")},
        "score": round(100 * sum(p["score"] for p in parties) / n) if n else None,
        "par_cadence": {k: {"parties": v["parties"], "score": round(100 * v["points"] / v["parties"])}
                        for k, v in par_cadence.items()},
        "par_couleur": par_couleur, "precision": _moyenne(precisions), "tendance": tendance,
        "precisions": precisions[-20:], "phases": phases, "motifs": motifs, "non_converties": non_converties[-5:],
        "remontees": remontees[-5:], "temps_perdues": temps_perdues, "exercices": exercices,
        "forces": forces, "a_travailler": travail,
        "phase_faible": faible,
    }
