"""
Garde fair-play — RÈGLE ABSOLUE :
l'application n'affiche JAMAIS de conseil, d'évaluation ni de coup pendant une partie en cours contre un humain
(Chess.com). Elle ne montre rien d'une partie avant sa fin.

Deux protections, vérifiées par le SERVEUR avant toute réponse qui conseille (faits, verdict, évaluation, indice,
explication de Niran) :
  1. partie EN DIRECT (cadence rapide) contre un humain signalée en cours : tout le coaching est coupé jusqu'à la
     fin. (L'API publique de Chess.com ne montre pas les parties en direct : le joueur ferme le coach pendant ses
     parties en direct ; le verrou reste prêt si une source le signale.)
  2. partie PAR CORRESPONDANCE (« daily ») en cours : toute position identique à la position actuelle de cette
     partie est refusée (on ne peut pas recopier la partie dans l'échiquier libre pour se faire aider).

Une partie contre un ordinateur (contre_ia) n'est pas concernée : le coaching y est autorisé.
"""

from __future__ import annotations

import threading
import time

import chess

DUREE_MAX_DIRECT = 4 * 3600  # sans nouvelles du site pendant 4 h, on considère la partie finie


class FairPlay(Exception):
    """Refus de coaching : une partie contre un humain est en cours. Message affichable tel quel."""


def _position(fen: str) -> str:
    """Placement des pièces + trait : deux positions identiques au jeu, quels que soient les compteurs."""
    parts = fen.split()
    return " ".join(parts[:2]) if len(parts) >= 2 else fen


class Garde:
    def __init__(self):
        self._lock = threading.Lock()
        self._en_cours: dict[str, list[dict]] = {}   # source -> parties en cours (contre des humains)
        self._vu: dict[str, float] = {}               # source -> dernière mise à jour

    def mettre_a_jour(self, source: str, parties: list[dict]) -> None:
        """Remplace la liste des parties en cours d'une source (appelé par le suivi après chaque lecture)."""
        humaines = [p for p in parties if p and not p.get("contre_ia")]
        with self._lock:
            self._en_cours[source] = humaines
            self._vu[source] = time.time()

    def partie_en_direct(self) -> dict | None:
        """La partie en direct (pas par correspondance) contre un humain en cours, s'il y en a une."""
        with self._lock:
            for source, parties in self._en_cours.items():
                if time.time() - self._vu.get(source, 0) > DUREE_MAX_DIRECT:
                    continue
                for p in parties:
                    if p.get("temps_reel"):
                        return dict(p)
        return None

    def correspondances(self) -> int:
        with self._lock:
            return sum(1 for ps in self._en_cours.values() for p in ps if not p.get("temps_reel"))

    def verifier(self, *positions: chess.Board | str | None) -> None:
        """Lève FairPlay si un conseil sur ces positions serait de l'aide pendant une partie en cours."""
        direct = self.partie_en_direct()
        if direct:
            raise FairPlay(f"Partie en cours sur Chess.com contre {direct.get('adversaire') or 'un adversaire'} : "
                           "le coach se tait jusqu'à la fin (fair-play). Ton débrief sera prêt juste après.")
        with self._lock:
            interdites = {_position(p["fen"]) for ps in self._en_cours.values() for p in ps
                          if not p.get("temps_reel") and p.get("fen")}
        if not interdites:
            return
        for pos in positions:
            if pos is None:
                continue
            fen = pos.fen() if isinstance(pos, chess.Board) else pos
            if _position(fen) in interdites:
                raise FairPlay("Cette position est celle d'une de tes parties par correspondance en cours : "
                               "pas de conseil avant la fin de la partie (fair-play).")
