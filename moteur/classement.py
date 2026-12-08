"""
Classement d'un coup pour l'affichage, comme sur les sites d'échecs : Brillant, Super coup, Meilleur coup,
Excellent, Bon coup, Théorie, Imprécision, Erreur, Raté, Gaffe.

Le verdict de Stockfish (moteur/verdict.py : excellent / bon / imprecision / erreur / gaffe) reste la base de
tout le reste (précision, fautes notées, exercices, profil) ; le classement ne fait que le préciser à partir de
faits calculés :
- Théorie : coup du livre d'ouvertures, qui n'est pas une faute.
- Brillant : le meilleur coup (ou presque) qui SACRIFIE du matériel (au moins 2 pions de valeur offerts en plus de
  ce que le coup prend), sans être perdant après et sans une partie déjà gagnée d'avance.
- Super coup : le seul bon coup (le 2e choix de Stockfish perd au moins 20 % de chances de gain) ; pas une simple
  reprise, ni une parade à un échec, ni le seul coup légal.
- Meilleur coup : le coup que Stockfish recommande.
- Raté : une erreur ou une gaffe qui laisse filer une position gagnante (70 % de chances ou plus) sans pour autant
  perdre (35 % ou plus après) : l'occasion n'est pas saisie.
"""

from __future__ import annotations

import chess

BRILLANT, SUPER, MEILLEUR, THEORIE, RATE = "brillant", "super", "meilleur", "theorie", "rate"
LIBELLE_CLASSE = {BRILLANT: "Brillant", SUPER: "Super coup", MEILLEUR: "Meilleur coup", "excellent": "Excellent",
                  "bon": "Bon coup", THEORIE: "Théorie", "imprecision": "Imprécision", "erreur": "Erreur",
                  RATE: "Raté", "gaffe": "Gaffe"}
SYMBOLE = {BRILLANT: "!!", SUPER: "!", "imprecision": "?!", "erreur": "?", RATE: "?", "gaffe": "??"}
VALEUR = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
FAUTES = ("imprecision", "erreur", "gaffe")

SACRIFICE_MIN = 2      # pions de valeur offerts (net) pour parler de sacrifice
SEUL_COUP = 20.0       # % de chances perdues par le 2e choix : le coup joué était le seul bon
GAGNANT, PAS_PERDU = 70.0, 35.0


def _en_prise(b: chess.Board, camp: chess.Color) -> dict[int, int]:
    """Case -> ce que l'adversaire (au trait dans b) gagne au mieux en y prenant une pièce de « camp » : la valeur
    prise, moins celle de sa pièce si la case reste défendue après la prise."""
    gains: dict[int, int] = {}
    for m in b.legal_moves:
        cible = b.piece_at(m.to_square)
        if not b.is_capture(m) or cible is None or cible.color != camp:
            continue
        preneur = b.piece_at(m.from_square)
        apres = b.copy(stack=False)
        apres.push(m)
        perte = VALEUR[preneur.piece_type] if apres.is_attacked_by(camp, m.to_square) else 0
        gains[m.to_square] = max(gains.get(m.to_square, 0), VALEUR[cible.piece_type] - perte)
    return gains


def sacrifice(board: chess.Board, move: chess.Move) -> int:
    """Matériel offert par le coup (en pions, 0 si moins de SACRIFICE_MIN) : la pièce jouée laissée en prise (moins
    ce qu'elle vient de prendre), ou une autre pièce qui n'était pas en prise avant le coup."""
    if move.promotion:
        return 0
    moi = board.turn
    pris = board.piece_at(move.to_square)
    gain = VALEUR[pris.piece_type] if pris else (1 if board.is_en_passant(move) else 0)
    avant: dict[int, int] = {}
    if not board.is_check():  # ce qui était déjà en prise avant le coup (l'adversaire jouant à notre place)
        b0 = board.copy(stack=False)
        b0.push(chess.Move.null())
        avant = _en_prise(b0, moi)
    apres = board.copy(stack=False)
    apres.push(move)
    if apres.is_checkmate():
        return 0
    gains = _en_prise(apres, moi)
    piece_jouee = gains.get(move.to_square, 0) - gain
    autres = [g for case, g in gains.items() if case != move.to_square and g > avant.get(case, 0)]
    offert = max([piece_jouee, *autres])
    return offert if offert >= SACRIFICE_MIN else 0


def classer_coup(board: chess.Board, move: chess.Move, v: dict, theorie: bool = False,
                 precedent: chess.Move | None = None) -> str:
    """v : le verdict (dict de Verdict.to_dict() ou analyse enregistrée). board : la position AVANT le coup.
    precedent : le coup de l'adversaire juste avant (quand board vient d'une FEN, sans historique)."""
    verdict = v["verdict"]
    if verdict in FAUTES:
        if verdict != "imprecision" and v["chances_avant"] >= GAGNANT and v["chances_apres"] >= PAS_PERDU:
            return RATE
        return verdict
    if theorie:
        return THEORIE
    if v["perte"] <= 2 and v["chances_apres"] >= 40 and v["chances_avant"] < 95 and sacrifice(board, move):
        return BRILLANT
    if v.get("est_le_meilleur", v["coup_uci"] == v.get("meilleur_uci")):
        ecart = v.get("ecart_second")
        derniere = precedent or (board.move_stack[-1] if board.move_stack else None)
        reprise = derniere is not None and board.is_capture(move) and derniere.to_square == move.to_square
        if (ecart is not None and ecart >= SEUL_COUP and not reprise and not board.is_check()
                and board.legal_moves.count() > 1):
            return SUPER
        return MEILLEUR
    return verdict


def completer(board: chess.Board, move: chess.Move, v: dict, theorie: bool = False,
              precedent: chess.Move | None = None) -> dict:
    """Ajoute « classe » et met « libelle » à jour (analyses enregistrées avant le classement : sans « ecart_second »,
    pas de Super coup possible)."""
    classe = classer_coup(board, move, v, theorie, precedent)
    v["classe"], v["libelle"], v["symbole"] = classe, LIBELLE_CLASSE[classe], SYMBOLE.get(classe, "")
    return v
