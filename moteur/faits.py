"""
Les FAITS d'un coup, calculés par python-chess (jamais par l'IA) : ce que le coup apporte et ce qu'il coûte.

Niran ne reçoit que ces faits et les explique avec ses mots : elle ne « lit » jamais l'échiquier elle-même.
Chaque fait a un texte français déjà juste, les cases concernées (pour les flèches et surbrillances) et un poids
(importance, pour trier et pour ne garder que l'essentiel en mode débutant).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import chess

from moteur.notation import (NOM, VALEUR, bilan_coup, case, clouees, en_prise, gain_prise, le, mat_en_un, pions,
                             san_fr)

APPORTE, COUTE, NEUTRE = "apporte", "coute", "neutre"
CENTRE = (chess.D4, chess.E4, chess.D5, chess.E5)
DEPART_PIECES_MINEURES = {chess.WHITE: {chess.B1, chess.G1, chess.C1, chess.F1},
                          chess.BLACK: {chess.B8, chess.G8, chess.C8, chess.F8}}


@dataclass
class Fait:
    type: str            # mat, echec, prise, fourchette, clouage, menace, menace_mat, en_prise, mat_permis…
    effet: str           # apporte / coute / neutre
    texte: str           # phrase française exacte, transmise telle quelle à Niran
    cases: list[str] = field(default_factory=list)
    poids: int = 1       # 1 (détail) à 10 (décisif)
    motif: str = ""      # pour « refutation » / « occasion_manquee » : le type du fait d'origine (fourchette…)

    def to_dict(self) -> dict:
        return asdict(self)


def _controle_centre(b: chess.Board, color: bool) -> set[int]:
    return {sq for sq in CENTRE if b.attackers(color, sq)
            or (b.color_at(sq) == color and b.piece_type_at(sq) == chess.PAWN)}


def _phase_ouverture(b: chess.Board) -> bool:
    return b.fullmove_number <= 12


def faits_du_coup(board: chess.Board, move: chess.Move) -> list[Fait]:
    """Ce que le coup « move » (joué depuis « board ») apporte et coûte, du plus au moins important."""
    if move not in board.legal_moves:
        raise ValueError(f"Coup illégal : {move.uci()}")
    me, opp = board.turn, not board.turn
    piece = board.piece_at(move.from_square)
    nom = san_fr(board, move)
    after = board.copy(stack=False)
    after.push(move)
    to, sto = move.to_square, case(move.to_square)
    f: list[Fait] = []

    # --- Fin de partie -----------------------------------------------------
    if after.is_checkmate():
        return [Fait("mat", APPORTE, f"{nom} fait échec et mat : la partie est gagnée.", [sto], 10)]
    if after.is_stalemate():
        f.append(Fait("pat", NEUTRE, f"{nom} donne pat : le roi adverse ne peut plus bouger sans être en échec, "
                                     "la partie est nulle.", [sto], 9))

    # --- Matériel ------------------------------------------------------------
    bilan = bilan_coup(board, move)
    if board.is_capture(move):
        pris = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(to)
        if bilan > 0:
            f.append(Fait("prise", APPORTE, f"Prend {le(pris)} en {sto} : gain net de {pions(bilan)} une fois "
                                            "les reprises jouées.", [sto], 8 if bilan >= 200 else 6))
        elif bilan == 0:
            f.append(Fait("echange", NEUTRE, f"Prend {le(pris)} en {sto} : c'est un échange, le matériel reste "
                                             "équilibré.", [sto], 3))
        else:
            f.append(Fait("prise_perdante", COUTE, f"La prise en {sto} perd {pions(-bilan)} : l'adversaire reprend "
                                                   "avec avantage.", [sto], 8))
    if move.promotion:
        f.append(Fait("promotion", APPORTE, f"Le pion se transforme en {NOM[move.promotion]} en {sto}.",
                      [sto], 8))

    # --- Échec, roque, développement, centre ----------------------------------
    if after.is_check():
        checkers = list(after.checkers())
        if any(c != to for c in checkers):
            f.append(Fait("echec_decouverte", APPORTE, "Donne un échec à la découverte : la pièce qui bouge "
                          "démasque une autre pièce qui attaque le roi.", [case(c) for c in checkers], 6))
        else:
            f.append(Fait("echec", APPORTE, f"Donne échec au roi depuis {sto}.", [sto], 3))
    if board.is_castling(move):
        f.append(Fait("roque", APPORTE, "Roque : le roi se met à l'abri et la tour entre en jeu.", [sto], 5))
    elif (piece.piece_type in (chess.KNIGHT, chess.BISHOP) and move.from_square in DEPART_PIECES_MINEURES[me]
          and _phase_ouverture(board)):
        f.append(Fait("developpement", APPORTE, f"Développe {le(piece.piece_type)} : une pièce de plus entre en "
                                                "jeu.", [sto], 3))
    if _phase_ouverture(board):
        gagnees = _controle_centre(after, me) - _controle_centre(board, me)
        if gagnees:
            cs = sorted(case(s) for s in gagnees)
            f.append(Fait("centre", APPORTE, f"Renforce le contrôle du centre ({', '.join(cs)}).", cs, 2))

    # --- Tactique : fourchette, clouages, menaces ------------------------------
    if piece.piece_type != chess.KING:
        cibles = []
        for t in after.attacks(to):
            tp = after.piece_at(t)
            if tp and tp.color == opp and (tp.piece_type == chess.KING or VALEUR[tp.piece_type] > VALEUR[piece.piece_type]
                                           or gain_prise(after, t, me) > 0):
                cibles.append(t)
        if len(cibles) >= 2:
            noms = [f"{le(after.piece_type_at(t))} en {case(t)}" for t in cibles]
            f.append(Fait("fourchette", APPORTE, f"Attaque double (fourchette) : {le(piece.piece_type)} en {sto} "
                          f"attaque à la fois {' et '.join(noms)} ; l'adversaire ne pourra pas tout sauver.",
                          [sto] + [case(t) for t in cibles], 8))
    for sq in clouees(after, opp) - clouees(board, opp):
        f.append(Fait("clouage", APPORTE, f"Cloue {le(after.piece_type_at(sq))} adverse en {case(sq)} : cette pièce "
                                          "ne peut plus bouger sans exposer son roi.", [case(sq)], 6))
    avant = en_prise(board, opp)
    for sq, gain in en_prise(after, opp).items():
        if sq not in avant and not any(x.type == "fourchette" and case(sq) in x.cases for x in f):
            f.append(Fait("menace", APPORTE, f"Menace {le(after.piece_type_at(sq))} en {case(sq)} (gain possible : "
                                             f"{pions(gain)}).", [case(sq)], 5))
    if not after.is_check():
        tour_blanc = after.copy(stack=False)
        tour_blanc.push(chess.Move.null())
        m = mat_en_un(tour_blanc)
        if m:
            f.append(Fait("menace_mat", APPORTE, f"Menace de mat en un coup ({san_fr(tour_blanc, m)}).",
                          [case(m.from_square), case(m.to_square)], 9))

    # --- Ce que le coup coûte ---------------------------------------------------
    m = mat_en_un(after)
    if m:
        f.append(Fait("mat_permis", COUTE, f"Permet à l'adversaire de mater immédiatement ({san_fr(after, m)}).",
                      [case(m.from_square), case(m.to_square)], 10))
    mes_avant, mes_apres = en_prise(board, me), en_prise(after, me)
    for sq, perte in mes_apres.items():
        p = after.piece_type_at(sq)
        if sq == to and board.is_capture(move) and bilan < 0:
            continue  # déjà dit (prise perdante)
        if sq == to:
            texte = f"La pièce jouée ({le(p)}) peut être capturée en {sto} : perte de {pions(perte)}."
        elif sq in mes_avant:
            texte = f"Ne règle pas le problème : {le(p)} en {case(sq)} reste en prise ({pions(perte)})."
        else:
            texte = f"Laisse {le(p)} en {case(sq)} sans protection suffisante : perte de {pions(perte)}."
        f.append(Fait("en_prise", COUTE, texte, [case(sq)], 9 if perte >= 300 else 6))
    for sq in mes_avant:
        if sq != move.from_square and sq not in mes_apres and after.color_at(sq) == me:
            f.append(Fait("defense", APPORTE, f"{le(after.piece_type_at(sq)).capitalize()} en {case(sq)} n'est "
                                              "plus en prise.", [case(sq)], 5))
    if move.from_square in mes_avant and to not in mes_apres and not board.is_capture(move):
        f.append(Fait("fuite", APPORTE, f"Met {le(piece.piece_type)} à l'abri : la pièce était en prise en "
                                        f"{case(move.from_square)}.", [sto], 5))
    for sq in clouees(after, me) - clouees(board, me):
        f.append(Fait("cloue_soi", COUTE, f"Ta pièce en {case(sq)} ({le(after.piece_type_at(sq))}) se retrouve "
                                          "clouée sur ton roi.", [case(sq)], 5))
    roi = board.king(me)
    if piece.piece_type == chess.PAWN and roi is not None:
        rang_devant = chess.square_rank(roi) + (1 if me == chess.WHITE else -1)
        fichier_roi, fichier = chess.square_file(roi), chess.square_file(move.from_square)
        roi_au_bord = chess.square_rank(roi) == (0 if me == chess.WHITE else 7)
        if roi_au_bord and chess.square_rank(move.from_square) == rang_devant and (
                (fichier_roi in (0, 1, 2, 6, 7) and abs(fichier - fichier_roi) <= 1)
                or (fichier_roi in (3, 4) and fichier == 5)):
            f.append(Fait("abri_roi", COUTE, "Avance un pion qui protégeait le roi : son abri s'affaiblit.",
                          [case(move.from_square)], 4))
    mien = chess.BB_RANK_1 if me == chess.WHITE else chess.BB_RANK_8
    droits_avant = board.clean_castling_rights() & mien
    if (not board.is_castling(move) and droits_avant
            and (after.clean_castling_rights() & mien) != droits_avant):
        f.append(Fait("roque_perdu", COUTE, "Perd le droit de roquer"
                      + (" (des deux côtés)." if piece.piece_type == chess.KING else " de ce côté."),
                      [case(move.from_square)], 3))
    return sorted(f, key=lambda x: -x.poids)
