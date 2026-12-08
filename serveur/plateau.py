"""Description d'une position pour l'échiquier de la page : coups légaux, fin de partie, ouverture."""

from __future__ import annotations

import chess

from moteur.etiquettes import etiquettes_position
from moteur.notation import COULEUR
from ouvertures.livre import livre


def fin(b: chess.Board) -> str | None:
    """La phrase de fin de partie, ou None si la partie continue."""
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


def ouverture(b: chess.Board) -> dict | None:
    """Nom de l'ouverture jouée jusqu'ici (livre Lichess) et si la position est encore dans la théorie."""
    r = livre().reconnaitre_plateau(b)
    if not r:
        return None
    return {"nom": r["nom"], "eco": r["eco"], "famille": r["famille"], "theorie": r["sortie"] is None,
            "sortie": r["sortie"]}


def etat(b: chess.Board) -> dict:
    """Tout ce dont l'échiquier a besoin pour afficher la position et n'autoriser que les coups légaux."""
    phrase_fin = fin(b)
    dests: dict[str, list[str]] = {}
    if not phrase_fin:
        for m in b.legal_moves:
            dests.setdefault(chess.square_name(m.from_square), []).append(chess.square_name(m.to_square))
    return {"fen": b.fen(), "trait": "blancs" if b.turn == chess.WHITE else "noirs", "dests": dests,
            "echec": b.is_check(), "fin": phrase_fin, "etiquettes": etiquettes_position(b),
            "dernier": b.peek().uci() if b.move_stack else None, "ouverture": ouverture(b)}
