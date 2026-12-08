"""Vocabulaire commun : valeurs des pièces, noms français, notation française (C, F, T, D, R) et échange statique.

L'échange statique (« SEE ») répond, sans moteur, à : « si on prend sur cette case et que chacun reprend avec sa
pièce la moins précieuse, qui gagne combien ? ». Il tient compte des clouages et des pièces cachées derrière
(rayons X), et chacun peut s'arrêter de reprendre quand ça ne lui rapporte plus.
"""

from __future__ import annotations

import re

import chess

VALEUR = {chess.PAWN: 100, chess.KNIGHT: 300, chess.BISHOP: 300, chess.ROOK: 500, chess.QUEEN: 900,
          chess.KING: 0}
NOM = {chess.PAWN: "pion", chess.KNIGHT: "cavalier", chess.BISHOP: "fou", chess.ROOK: "tour",
       chess.QUEEN: "dame", chess.KING: "roi"}
FEMININ = {chess.ROOK, chess.QUEEN}
COULEUR = {chess.WHITE: "Blancs", chess.BLACK: "Noirs"}
_SAN_FR = str.maketrans({"N": "C", "B": "F", "R": "T", "Q": "D", "K": "R"})


def le(piece_type: int) -> str:
    """« le cavalier », « la dame »."""
    return ("la " if piece_type in FEMININ else "le ") + NOM[piece_type]


def un(piece_type: int) -> str:
    return ("une " if piece_type in FEMININ else "un ") + NOM[piece_type]


def case(sq: int) -> str:
    return chess.square_name(sq)


def san_fr(board: chess.Board, move: chess.Move) -> str:
    """Notation algébrique française : Cf3, Fxc6+, O-O, e8=D."""
    return board.san(move).translate(_SAN_FR)


# Lettres des pièces dans chaque langue, dans l'ordre roi, dame, tour, fou, cavalier. Le chinois et le japonais
# écrivent les coups comme l'anglais (Nf3) ; le russe a deux lettres pour le roi (Кр).
LETTRES = {"fr": ("R", "D", "T", "F", "C"), "en": ("K", "Q", "R", "B", "N"), "de": ("K", "D", "T", "L", "S"),
           "nl": ("K", "D", "T", "L", "P"), "es": ("R", "D", "T", "A", "C"), "pt": ("R", "D", "T", "B", "C"),
           "ru": ("Кр", "Ф", "Л", "С", "К"), "zh": ("K", "Q", "R", "B", "N"), "ja": ("K", "Q", "R", "B", "N")}


# Chinois et japonais : pas d'espace entre les mots (« Nf3のあと ») ; ces caractères séparent donc les coups
_CJK = "　-ヿ㐀-鿿＀-￯"


def _motif(lettres: tuple[str, ...]) -> re.Pattern:
    def choix(ls) -> str:
        return "|".join(sorted(map(re.escape, ls), key=len, reverse=True))  # « Кр » avant « К »
    return re.compile(rf"(?<!(?![{_CJK}])[\w'’-])"
                      rf"(?:({choix(lettres)})(x?[a-h]?[1-8]?x?[a-h][1-8])|([a-h](?:x[a-h])?[18]))"
                      rf"(?:=({choix(lettres[1:])}))?(?=[+#!?]|[^\w=]|[{_CJK}]|$)")


_MOTIFS = {l: _motif(lettres) for l, lettres in LETTRES.items()}


def convertir_coups(texte: str, de: str, vers: str) -> str:
    """Les coups d'un texte d'une notation à l'autre : (« Cf3 et Fxc6+ », fr, en) -> « Nf3 et Bxc6+ ».
    Une case seule (« e8 ») n'est pas un coup : elle ne change pas."""
    if de == vers or de not in LETTRES or vers not in LETTRES:
        return texte or ""
    table = dict(zip(LETTRES[de], LETTRES[vers]))

    def un_coup(m: re.Match) -> str:
        piece, reste, pion, promo = m.groups()
        if pion and not promo:
            return m.group(0)
        debut = table[piece] + reste if piece else pion
        return debut + (f"={table[promo]}" if promo else "")
    return _MOTIFS[de].sub(un_coup, texte or "")


def coups_en_anglais(texte: str) -> str:
    """Les coups d'un texte, de la notation française à l'anglaise : « Cf3 et Fxc6+ » -> « Nf3 et Bxc6+ »."""
    return convertir_coups(texte, "fr", "en")


def coups_en_francais(texte: str) -> str:
    """L'inverse : « Nf3 and Rxe8# » -> « Cf3 and Txe8# » (réponses de Niran en anglais)."""
    return convertir_coups(texte, "en", "fr")


AMBIGUES = {"es", "pt"}  # le roi s'y écrit R, une tour en anglais : on lit la notation de celui qui écrit


def coups_lus(texte: str, langue: str, auteur: str = "niran") -> str:
    """Un texte écrit dans une langue de l'application (question du joueur, réponse de Niran), remis en notation
    française. Niran écrit en notation anglaise ; dans les autres langues, le joueur (et parfois Niran) écrit
    dans la notation de sa langue : les deux sont lues (Sf3, Кf3 et Nf3 -> Cf3).
    En espagnol et en portugais, « Rf3 » est un coup de roi pour le joueur et un coup de tour pour Niran : le
    texte du joueur (auteur « joueur ») est lu dans la notation de sa langue, celui de Niran en notation anglaise."""
    if langue == "fr":
        return texte or ""
    if langue in AMBIGUES:
        return convertir_coups(texte, langue if auteur == "joueur" else "en", "fr")
    texte = convertir_coups(texte, "en", "fr")
    return texte if langue == "en" else convertir_coups(texte, langue, "fr")


def pions(centipions: int) -> str:
    """300 -> « 3 pions », 100 -> « 1 pion »."""
    p = round(centipions / 100, 1)
    p = int(p) if p == int(p) else p
    return f"{p} pion" + ("s" if abs(p) >= 2 else "")


# ==========================================================================
# Échange statique
# ==========================================================================
def _attaquants(b: chess.Board, color: bool, sq: int) -> list[int]:
    """Pièces de « color » qui peuvent prendre en sq (clouages respectés), de la moins à la plus précieuse."""
    out = [a for a in b.attackers(color, sq) if not (b.is_pinned(color, a) and sq not in b.pin(color, a))]
    return sorted(out, key=lambda a: (b.piece_type_at(a) == chess.KING, VALEUR[b.piece_type_at(a)]))


def gain_prise(b: chess.Board, sq: int, color: bool) -> int:
    """Ce que « color » gagne au mieux (≥ 0) en commençant les prises sur sq. 0 = rien à gagner."""
    cible = b.piece_at(sq)
    if not cible or cible.color == color or cible.piece_type == chess.KING:
        return 0
    for a in _attaquants(b, color, sq):
        p = b.piece_at(a)
        promo = p.piece_type == chess.PAWN and chess.square_rank(sq) in (0, 7)
        b2 = b.copy(stack=False)
        b2.remove_piece_at(a)
        b2.set_piece_at(sq, chess.Piece(chess.QUEEN if promo else p.piece_type, color))
        if p.piece_type == chess.KING and b2.attackers(not color, sq):
            continue  # le roi ne peut pas prendre une pièce défendue
        gagne = VALEUR[cible.piece_type] + (VALEUR[chess.QUEEN] - VALEUR[chess.PAWN] if promo else 0)
        return max(0, gagne - gain_prise(b2, sq, not color))
    return 0


def bilan_coup(board: chess.Board, move: chess.Move) -> int:
    """Bilan matériel du coup (centipions, pour celui qui joue) une fois les reprises jouées au mieux.
    Négatif : le coup perd du matériel (pièce mise en prise ou prise perdante)."""
    mover = board.turn
    pris = VALEUR[chess.PAWN] if board.is_en_passant(move) else VALEUR.get(board.piece_type_at(move.to_square), 0)
    promo = VALEUR[move.promotion] - VALEUR[chess.PAWN] if move.promotion else 0
    after = board.copy(stack=False)
    after.push(move)
    return pris + promo - gain_prise(after, move.to_square, not mover)


def en_prise(b: chess.Board, color: bool) -> dict[int, int]:
    """Pièces de « color » que l'adversaire peut gagner : {case: perte en centipions}."""
    out = {}
    for sq, p in b.piece_map().items():
        if p.color == color and p.piece_type != chess.KING:
            perte = gain_prise(b, sq, not color)
            if perte > 0:
                out[sq] = perte
    return out


def clouees(b: chess.Board, color: bool) -> set[int]:
    """Pièces de « color » clouées sur leur roi (elles ne peuvent pas quitter la ligne)."""
    return {sq for sq, p in b.piece_map().items()
            if p.color == color and p.piece_type != chess.KING and b.is_pinned(color, sq)}


def mat_en_un(b: chess.Board) -> chess.Move | None:
    """Un coup qui mate immédiatement, pour le camp au trait."""
    for m in b.legal_moves:
        b.push(m)
        mat = b.is_checkmate()
        b.pop()
        if mat:
            return m
    return None


def materiel(b: chess.Board, color: bool) -> int:
    return sum(VALEUR[p.piece_type] for p in b.piece_map().values() if p.color == color)
