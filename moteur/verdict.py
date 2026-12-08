"""
Verdict d'un coup, rendu par Stockfish (le seul juge).

On compare les chances de gain (en %) de celui qui joue AVANT et APRÈS son coup, avec la formule de Lichess
(calibrée sur des millions de parties) : perdre 10 points de chances de gain est une imprécision, 20 une erreur,
30 une gaffe. Raisonner en % plutôt qu'en pions évite de crier à la gaffe quand on passe de +9 à +6 dans une
partie déjà gagnée, et rend sévère une perte de 1 pion dans une position équilibrée.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import chess

from moteur.classement import completer
from moteur.notation import san_fr
from moteur.stockfish import Engine, Line

EXCELLENT, BON, IMPRECISION, ERREUR, GAFFE = "excellent", "bon", "imprecision", "erreur", "gaffe"
LIBELLE = {EXCELLENT: "Excellent", BON: "Bon coup", IMPRECISION: "Imprécision", ERREUR: "Erreur", GAFFE: "Gaffe"}
SEUILS = ((2, EXCELLENT), (10, BON), (20, IMPRECISION), (30, ERREUR))  # perte en points de % de gain


def chances_blancs(line: Line | None, board_fin: chess.Board | None = None) -> float:
    """Chances de gain des Blancs (0 à 100) selon une ligne de Stockfish, ou selon la fin de partie."""
    if board_fin is not None and board_fin.is_game_over():
        if board_fin.is_checkmate():
            return 0.0 if board_fin.turn == chess.WHITE else 100.0  # le camp au trait est maté
        return 50.0
    if line is None:
        return 50.0
    if line.mate is not None:
        return 100.0 if line.mate > 0 else 0.0
    cp = max(-1000, min(1000, line.cp or 0))
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)


def classer(perte: float, meilleur: bool) -> str:
    if meilleur:
        return EXCELLENT
    for seuil, nom in SEUILS:
        if perte < seuil:
            return nom
    return GAFFE


@dataclass
class Verdict:
    coup: str                 # en notation française (Cf3)
    coup_uci: str
    verdict: str              # excellent / bon / imprecision / erreur / gaffe
    libelle: str
    perte: float              # points de % de gain perdus (≥ 0)
    chances_avant: float      # % de gain de celui qui joue
    chances_apres: float
    eval_avant: Line | None   # vue des Blancs
    eval_apres: Line | None
    meilleur: str | None      # meilleur coup selon Stockfish (notation française)
    meilleur_uci: str | None
    ligne: list[str]          # suite principale après le meilleur coup (notation française)
    ecart_second: float | None = None  # % de chances perdus par le 2e choix de Stockfish (seul bon coup ?)
    classe: str = ""          # pour l'affichage : brillant, super, meilleur, theorie, rate… (moteur/classement.py)
    symbole: str = ""         # !!, !, ?!, ?, ??

    @property
    def est_le_meilleur(self) -> bool:
        return self.coup_uci == self.meilleur_uci

    def to_dict(self) -> dict:
        d = asdict(self)
        d["est_le_meilleur"] = self.est_le_meilleur
        return d


def verdict_depuis_dict(d: dict) -> Verdict:
    """Reconstruit un verdict enregistré (analyse d'une partie) : le débrief et ses explications utilisent
    exactement le jugement affiché, sans relancer une recherche qui pourrait préférer un autre coup."""
    def ligne(x):
        return Line(cp=x.get("cp"), mate=x.get("mate"), pv=list(x.get("pv") or []), depth=x.get("depth") or 0) if x else None

    return Verdict(coup=d["coup"], coup_uci=d["coup_uci"], verdict=d["verdict"], libelle=d["libelle"],
                   perte=d["perte"], chances_avant=d["chances_avant"], chances_apres=d["chances_apres"],
                   eval_avant=ligne(d.get("eval_avant")), eval_apres=ligne(d.get("eval_apres")),
                   meilleur=d.get("meilleur"), meilleur_uci=d.get("meilleur_uci"), ligne=list(d.get("ligne") or []),
                   ecart_second=d.get("ecart_second"), classe=d.get("classe") or d["verdict"],
                   symbole=d.get("symbole") or "")


def _san_ligne(board: chess.Board, uci: list[str], n: int = 6) -> list[str]:
    b, out = board.copy(stack=False), []
    for u in uci[:n]:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        out.append(san_fr(b, m))
        b.push(m)
    return out


def juger(engine: Engine, board: chess.Board, move: chess.Move, depth: int = 16, theorie: bool = False,
          precedent: chess.Move | None = None) -> Verdict:
    """Analyse la position avant le coup (ses 2 meilleurs coups), puis après, et rend le verdict et son classement
    (theorie : le coup est dans le livre ; precedent : le coup d'avant, pour reconnaître une simple reprise)."""
    if move not in board.legal_moves:
        raise ValueError(f"Coup illégal : {move.uci()}")
    me = board.turn
    avant = engine.analyse(board, depth=depth, multipv=2)
    best = avant[0] if avant else None
    after = board.copy(stack=False)
    after.push(move)
    apres_lignes = engine.analyse(after, depth=depth)
    apres = apres_lignes[0] if apres_lignes else None
    meilleur_uci = best.best if best else None

    w_avant = chances_blancs(best)
    w_apres = chances_blancs(apres, after)
    if move.uci() == meilleur_uci:  # même coup : la même évaluation (évite le bruit entre deux recherches)
        w_apres = max(w_apres, w_avant) if me == chess.WHITE else min(w_apres, w_avant)
    c_avant = w_avant if me == chess.WHITE else 100 - w_avant
    c_apres = w_apres if me == chess.WHITE else 100 - w_apres
    perte = max(0.0, round(c_avant - c_apres, 1))
    v = classer(perte, move.uci() == meilleur_uci)
    ecart = None
    if len(avant) > 1:  # le 2e choix : combien de chances il aurait coûté
        w2 = chances_blancs(avant[1])
        ecart = round(max(0.0, c_avant - (w2 if me == chess.WHITE else 100 - w2)), 1)
    best_move = chess.Move.from_uci(meilleur_uci) if meilleur_uci else None
    verdict = Verdict(
        coup=san_fr(board, move), coup_uci=move.uci(), verdict=v, libelle=LIBELLE[v], perte=perte,
        chances_avant=round(c_avant, 1), chances_apres=round(c_apres, 1), eval_avant=best, eval_apres=apres,
        meilleur=san_fr(board, best_move) if best_move else None, meilleur_uci=meilleur_uci,
        ligne=_san_ligne(board, best.pv if best else []), ecart_second=ecart)
    d = completer(board, move, verdict.to_dict(), theorie, precedent)
    verdict.classe, verdict.libelle, verdict.symbole = d["classe"], d["libelle"], d["symbole"]
    return verdict
