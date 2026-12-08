"""Lecture des requêtes de la page. L'état de la partie est gardé par la page : chaque requête envoie la position
de départ et la liste des coups, le serveur reconstruit la partie (règles complètes) et ne garde rien."""

from __future__ import annotations

import chess
from flask import request

MAX_COUPS = 1000  # coups rejoués par requête (la plus longue partie possible en compte bien moins)


class ErreurJoueur(Exception):
    """Erreur affichée telle quelle dans la page (réponse 400)."""


def donnees() -> dict:
    """Le corps JSON d'une requête de la page : toujours un objet."""
    data = request.get_json(force=True, silent=True)
    if not isinstance(data, dict):
        raise ErreurJoueur("Requête invalide.")
    return data


def plateau_depart(fen: str | None) -> chess.Board:
    """La position de départ (FEN), vérifiée ; la position initiale si aucune n'est donnée."""
    if not fen:
        return chess.Board()
    if not isinstance(fen, str) or len(fen) > 100:
        raise ErreurJoueur("FEN invalide.")
    try:
        b = chess.Board(fen.strip())
    except ValueError as e:
        raise ErreurJoueur(f"FEN invalide : {e}") from e
    if not b.is_valid():
        raise ErreurJoueur("Cette position est impossible aux échecs : vérifie la FEN (rois, pions sur la 1re ou "
                           "8e rangée, camp au trait en échec…).")
    return b


def coup(board: chess.Board, uci: str) -> chess.Move:
    """Un coup légal dans la position, sinon une erreur lisible."""
    try:
        m = chess.Move.from_uci(uci)
    except (ValueError, TypeError) as e:
        raise ErreurJoueur(f"Coup illisible : {uci}") from e
    if m not in board.legal_moves:
        raise ErreurJoueur(f"Coup illégal dans cette position : {uci}")
    return m


def coup_precedent(uci) -> chess.Move | None:
    """Le coup de l'adversaire juste avant (envoyé par la page) : il sert seulement à reconnaître une reprise."""
    try:
        return chess.Move.from_uci(uci) if isinstance(uci, str) and len(uci) <= 5 else None
    except ValueError:
        return None


def rejouer(data: dict) -> chess.Board:
    """La partie envoyée par la page (``fen_depart`` + ``coups``), rejouée coup par coup."""
    b = plateau_depart(data.get("fen_depart"))
    coups = data.get("coups") or []
    if not isinstance(coups, list) or len(coups) > MAX_COUPS:
        raise ErreurJoueur("Liste de coups invalide.")
    for u in coups:
        b.push(coup(b, u))
    return b


def niveau(data: dict) -> str:
    """Niveau d'explication demandé : « avance » ou « debutant »."""
    return "avance" if data.get("niveau") == "avance" else "debutant"


def mode_explication(data: dict) -> str:
    """« pourquoi » (le meilleur coup est-il meilleur ?) ou « coup » (le coup joué)."""
    return "pourquoi" if data.get("mode") == "pourquoi" else "coup"
