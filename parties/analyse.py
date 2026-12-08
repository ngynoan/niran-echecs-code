"""
Analyse complète d'une partie terminée : verdict de Stockfish sur chaque coup (le même que sur l'échiquier
libre), précision de chaque camp, moments clés et bilan en français — calculé, pas inventé.
"""

from __future__ import annotations

import math
import threading
from collections import Counter
from typing import Callable

import chess

from coach.explication import LIBELLE_MOTIF, MAUVAIS, faits_retenus, faits_stockfish
from moteur.etiquettes import etiquettes_coup, phase
from moteur.stockfish import Engine
from moteur.verdict import chances_blancs, juger
from ouvertures.livre import livre

DEPTH_PARTIE = 16  # comme le verdict de l'échiquier libre : mêmes seuils, mêmes jugements
VERSION_ANALYSE = 3 # à augmenter quand le contenu de l'analyse change : les anciennes sont refaites
PHASE_FR = {"ouverture": "en ouverture", "milieu": "en milieu de partie", "finale": "en finale"}
NOMS = {"gaffe": ("gaffe", "gaffes"), "erreur": ("erreur", "erreurs"), "imprecision": ("imprécision", "imprécisions")}


class AnalyseInterrompue(Exception):
    pass


def precision_coup(perte: float) -> float:
    """Précision d'un coup (0 à 100) selon la perte de chances de gain (formule de Lichess)."""
    return max(0.0, min(100.0, 103.1668100711649 * math.exp(-0.04354415386753951 * perte) - 3.166924740191411))


def precision_partie(precisions: list[float]) -> float | None:
    """Moyenne de la moyenne simple et de la moyenne harmonique (punit les grosses fautes, comme Lichess)."""
    if not precisions:
        return None
    moy = sum(precisions) / len(precisions)
    harm = len(precisions) / sum(1 / max(p, 1.0) for p in precisions)
    return round((moy + harm) / 2, 1)


def numero(b: chess.Board) -> str:
    return f"{b.fullmove_number}." if b.turn == chess.WHITE else f"{b.fullmove_number}…"


def _sans_pv(d: dict | None) -> dict | None:
    """Ligne raccourcie (8 coups de suite principale suffisent à retrouver la riposte de l'adversaire)."""
    return {"cp": d["cp"], "mate": d["mate"], "pv": d["pv"][:8], "depth": d["depth"]} if d else None


def analyser(engine: Engine, partie: dict, progres: Callable[[int, int], None] | None = None,
             arret: threading.Event | None = None, depth: int = DEPTH_PARTIE) -> list[dict]:
    """Un dictionnaire par coup : le verdict (comme /api/juger) + couleur, numéro, phase, motifs."""
    b = chess.Board(partie["fen_depart"]) if partie.get("fen_depart") else chess.Board()
    coups = partie["coups"]
    out = []
    for i, u in enumerate(coups):
        if arret is not None and arret.is_set():
            raise AnalyseInterrompue()
        if progres:
            progres(i, len(coups))
        m = chess.Move.from_uci(u)
        v = juger(engine, b, m, depth=depth, theorie=livre().est_theorie(b, u))  # b garde l'historique : reprises
        apres = b.copy(stack=False)
        apres.push(m)
        d = v.to_dict()
        d["eval_avant"], d["eval_apres"] = _sans_pv(d["eval_avant"]), _sans_pv(d["eval_apres"])
        d["chances_blancs"] = round(chances_blancs(v.eval_apres, apres), 1)
        d["fen_avant"] = b.fen()
        d["couleur"] = "blancs" if b.turn == chess.WHITE else "noirs"
        d["numero"] = numero(b)
        d["phase"] = phase(b)
        d["precision"] = round(precision_coup(v.perte), 1)
        d["motifs"] = ([t for t in etiquettes_coup(b, m, faits_retenus(b, m, v)) if t.startswith("motif:")]
                       if v.verdict in MAUVAIS else [])
        d["faits_sf"] = [f.to_dict() for f in faits_stockfish(b, m, v)]  # riposte, occasion manquée
        out.append(d)
        b.push(m)
    if progres:
        progres(len(coups), len(coups))
    return out


def _compte(n: int, verdict: str) -> str:
    un, plusieurs = NOMS[verdict]
    return f"{n} {un if n == 1 else plusieurs}"


def bilan(partie: dict, coups: list[dict]) -> dict:
    """Résumé de la partie pour le joueur : chiffres, moments clés et phrases simples."""
    moi = partie["couleur"]
    camps = {}
    for c in ("blancs", "noirs"):
        siens = [d for d in coups if d["couleur"] == c]
        camps[c] = {"precision": precision_partie([d["precision"] for d in siens]),
                    **{v: sum(d["verdict"] == v for d in siens) for v in ("gaffe", "erreur", "imprecision")}}
    mes_fautes = [(i, d) for i, d in enumerate(coups) if d["couleur"] == moi and d["verdict"] in MAUVAIS]
    graves = sorted(mes_fautes, key=lambda x: -x[1]["perte"])
    moments = [{"ply": i + 1, "coup": f"{d['numero']} {d['coup']}", "verdict": d["verdict"], "libelle": d["libelle"],
                "perte": d["perte"], "meilleur": d["meilleur"], "phase": d["phase"]} for i, d in graves[:3]]
    moments.sort(key=lambda m: m["ply"])
    motifs = Counter(t for _, d in mes_fautes for t in d["motifs"] if t in LIBELLE_MOTIF)
    phases = Counter(d["phase"] for _, d in mes_fautes if d["verdict"] in ("gaffe", "erreur"))

    phrases = []
    p, pa = camps[moi]["precision"], camps["noirs" if moi == "blancs" else "blancs"]["precision"]
    if p is not None:
        phrases.append(f"Ta précision : {p:.0f} %" + (f" (ton adversaire : {pa:.0f} %)." if pa is not None else "."))
    nb = {v: camps[moi][v] for v in ("gaffe", "erreur", "imprecision")}
    if not nb["gaffe"] and not nb["erreur"]:
        phrases.append("Aucune gaffe ni erreur : partie solide."
                       + (f" Seulement {_compte(nb['imprecision'], 'imprecision')}." if nb["imprecision"] else ""))
    else:
        parts = [_compte(n, v) for v, n in nb.items() if n]
        t = ", ".join(parts[:-1]) + (" et " if len(parts) > 1 else "") + parts[-1]
        if phases:
            ph, n = phases.most_common(1)[0]
            t += f", surtout {PHASE_FR[ph]}" if n > 1 or len(phases) == 1 else ""
        phrases.append(t[0].upper() + t[1:] + ".")
    for motif, n in motifs.most_common(2):
        if n >= 2:
            phrases.append(f"Motif qui revient : {LIBELLE_MOTIF[motif]} ({n} fois).")
    if graves:
        i, d = graves[0]
        if d["perte"] >= 20:
            phrases.append(f"Le tournant : {d['numero']} {d['coup']} (−{d['perte']:.0f} % de chances de gain)"
                           + (f" ; il fallait {d['meilleur']}." if d["meilleur"] else "."))
    if partie["score"] == 1 and (nb["gaffe"] or nb["erreur"]):
        phrases.append("Tu as gagné, mais un adversaire plus attentif aurait pu en profiter : revois les "
                       "moments clés.")
    elif partie["score"] == 0 and not nb["gaffe"] and not nb["erreur"]:
        phrases.append("Défaite sans faute grave de ta part : ton adversaire a très bien joué, ou la partie s'est "
                       "jouée à la pendule.")
    depart = 50.0
    if coups:  # chances des Blancs dans la position de départ (vues par le premier à jouer)
        c0 = coups[0]
        depart = c0["chances_avant"] if c0["couleur"] == "blancs" else round(100 - c0["chances_avant"], 1)
    courbe = [depart] + [d["chances_blancs"] for d in coups]
    return {"camps": camps, "moments": moments, "motifs": dict(motifs), "phrases": phrases, "courbe": courbe,
            "version": VERSION_ANALYSE}
