"""
Étiquettes d'une position, calculées par python-chess : elles servent à retrouver les bonnes fiches (RAG) et à
classer les erreurs du joueur (profil, puzzles). Toutes de la forme « famille:valeur », par exemple
« phase:finale », « finale:tours », « structure:pion_isole:noirs », « motif:fourchette », « roi:expose:blancs ».

L'ouverture (étiquette « ouverture:<famille> ») vient du livre : coach.explication.requete_rag.
"""

from __future__ import annotations

import chess

from moteur.faits import Fait
from moteur.notation import clouees, en_prise

POINTS = {chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}  # pièces (hors pions et rois)
CAMP = {chess.WHITE: "blancs", chess.BLACK: "noirs"}


def materiel_pieces(b: chess.Board, color: bool | None = None) -> int:
    """Valeur des pièces (sans pions ni rois) d'un camp, ou des deux. Au départ : 31 par camp."""
    return sum(POINTS.get(p.piece_type, 0) for p in b.piece_map().values() if color is None or p.color == color)


def phase(b: chess.Board) -> str:
    total = materiel_pieces(b)
    sans_dames = not (b.pieces(chess.QUEEN, chess.WHITE) or b.pieces(chess.QUEEN, chess.BLACK))
    if total <= 26 or (sans_dames and total <= 36):
        return "finale"
    if b.fullmove_number <= 12 and total >= 52:
        return "ouverture"
    return "milieu"


def _case_claire(sq: int) -> bool:
    return bool(chess.BB_LIGHT_SQUARES & chess.BB_SQUARES[sq])


def _type_finale(b: chess.Board) -> str:
    types = {p.piece_type for p in b.piece_map().values()} - {chess.KING, chess.PAWN}
    if not types:
        return "pions"
    if types == {chess.ROOK}:
        return "tours"
    if chess.QUEEN in types:
        return "dames" if types == {chess.QUEEN} else "dame_et_pieces"
    if types <= {chess.KNIGHT, chess.BISHOP}:
        fb, nb = b.pieces(chess.BISHOP, chess.WHITE), b.pieces(chess.BISHOP, chess.BLACK)
        if (types == {chess.BISHOP} and len(fb) == 1 and len(nb) == 1
                and _case_claire(next(iter(fb))) != _case_claire(next(iter(nb)))):
            return "fous_de_couleurs_opposees"
        return "pieces_mineures"
    if chess.ROOK in types:
        return "tours_et_pieces_mineures"
    return "mixte"


def _structure(b: chess.Board, color: bool) -> set[str]:
    """Pions isolés, doublés, passés d'un camp."""
    out = set()
    miens = b.pieces(chess.PAWN, color)
    siens = b.pieces(chess.PAWN, not color)
    par_colonne = [0] * 8
    for sq in miens:
        par_colonne[chess.square_file(sq)] += 1
    if any(n >= 2 for n in par_colonne):
        out.add("pions_doubles")
    for sq in miens:
        f, r = chess.square_file(sq), chess.square_rank(sq)
        voisines = [c for c in (f - 1, f + 1) if 0 <= c < 8]
        if all(par_colonne[c] == 0 for c in voisines):
            out.add("pion_isole")
        devant = [s for s in siens if abs(chess.square_file(s) - f) <= 1
                  and (chess.square_rank(s) > r if color == chess.WHITE else chess.square_rank(s) < r)]
        if not devant:
            out.add("pion_passe")
    return out


def roi_expose(b: chess.Board, color: bool) -> bool:
    """Roi en danger : peu de pions devant lui, ou zone autour de lui très attaquée, alors que l'adversaire a
    encore sa dame (en finale, un roi actif n'est pas « exposé »)."""
    roi = b.king(color)
    if roi is None or not b.pieces(chess.QUEEN, not color) or phase(b) == "finale":
        return False
    zone = chess.SquareSet(chess.BB_KING_ATTACKS[roi]) | chess.SquareSet.from_square(roi)
    attaques = sum(len(b.attackers(not color, sq)) for sq in zone)
    sens = 1 if color == chess.WHITE else -1
    abri = 0
    for df in (-1, 0, 1):
        for dr in (1, 2):
            f, r = chess.square_file(roi) + df, chess.square_rank(roi) + sens * dr
            if 0 <= f < 8 and 0 <= r < 8 and b.piece_at(chess.square(f, r)) == chess.Piece(chess.PAWN, color):
                abri += 1
    au_centre = chess.square_file(roi) in (3, 4) and not b.has_castling_rights(color)
    sorti = chess.square_rank(roi) != (0 if color == chess.WHITE else 7)  # a quitté sa première rangée
    return (attaques >= 5 or sorti or (abri <= 1 and b.fullmove_number > 8)
            or (au_centre and b.fullmove_number > 12))


def etiquettes_position(b: chess.Board) -> list[str]:
    tags = {f"phase:{phase(b)}", f"trait:{CAMP[b.turn]}"}
    diff = materiel_pieces(b, chess.WHITE) - materiel_pieces(b, chess.BLACK) \
        + len(b.pieces(chess.PAWN, chess.WHITE)) - len(b.pieces(chess.PAWN, chess.BLACK))
    tags.add("materiel:egal" if diff == 0 else f"materiel:avantage_{CAMP[diff > 0]}")
    if abs(diff) >= 3:
        tags.add(f"materiel:avantage_decisif_{CAMP[diff > 0]}")
    if phase(b) == "finale":
        tags.add(f"finale:{_type_finale(b)}")
    for color in (chess.WHITE, chess.BLACK):
        for s in _structure(b, color):
            tags.add(f"structure:{s}:{CAMP[color]}")
        if roi_expose(b, color):
            tags.add(f"roi:expose:{CAMP[color]}")
        if clouees(b, color):
            tags.add("motif:clouage")
        if en_prise(b, color):
            tags.add("motif:piece_en_prise")
    if b.is_check():
        tags.add("motif:echec")
    if b.is_checkmate():
        tags.add("motif:mat")
    return sorted(tags)


MOTIFS_DES_FAITS = {"fourchette": "motif:fourchette", "clouage": "motif:clouage", "menace_mat": "motif:menace_mat",
                    "mat": "motif:mat", "mat_permis": "motif:mat_permis", "echec_decouverte": "motif:decouverte",
                    "prise_perdante": "motif:prise_perdante", "en_prise": "motif:piece_laissee_en_prise",
                    "promotion": "motif:promotion", "abri_roi": "motif:abri_du_roi_affaibli",
                    "roque": "motif:roque", "pat": "motif:pat", "prise": "motif:prise",
                    "developpement": "motif:developpement", "centre": "motif:centre",
                    "roque_perdu": "motif:roque_perdu", "menace": "motif:menace", "defense": "motif:defense",
                    "fuite": "motif:defense", "echec": "motif:echec", "cloue_soi": "motif:clouage",
                    "refutation": "motif:reponse_adverse", "occasion_manquee": "motif:occasion_manquee"}


def motifs_du_fait(f: Fait) -> set[str]:
    """Le motif du fait, plus celui du fait d'origine (une réfutation par fourchette : aussi motif:fourchette)."""
    return {MOTIFS_DES_FAITS[t] for t in (f.type, f.motif) if t in MOTIFS_DES_FAITS}


def etiquettes_coup(board: chess.Board, move: chess.Move, faits: list[Fait]) -> list[str]:
    """Étiquettes de la position obtenue + motifs du coup (d'après ses faits)."""
    after = board.copy(stack=False)
    after.push(move)
    tags = set(etiquettes_position(after))
    for f in faits:
        tags |= motifs_du_fait(f)
    return sorted(tags)
