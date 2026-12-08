"""
Stockfish, le juge : c'est toujours lui qui dit si un coup est bon ou mauvais.

Installation : le binaire officiel (github.com/official-stockfish/Stockfish, version épinglée) est téléchargé une
seule fois dans data/stockfish/, avec reprise, et vérifié par son empreinte SHA-256 officielle avant d'être utilisé.
La version « universal » choisit elle-même les instructions les plus rapides du processeur.
"""

from __future__ import annotations

import shutil
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

import chess
import chess.engine

from config import NO_WINDOW, STOCKFISH_DIR
from telechargement import DownloadError, download, extract

RELEASE = {
    "version": "sf_19",
    "name": "stockfish-windows-x86-64-universal.zip",
    "url": "https://github.com/official-stockfish/Stockfish/releases/download/sf_19/"
           "stockfish-windows-x86-64-universal.zip",
    "sha256": "3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7",
    "size": 81_431_614,
}
THREADS = 4      # le i7 a 8 cœurs : on en laisse pour l'interface et Niran
HASH_MB = 256
CACHE_MAX = 2000   # analyses gardées en mémoire (positions déjà vues)
MATE_CP = 100_000  # un mat compte comme une évaluation « infinie » (moins la distance au mat)
DEMARRAGE_MAX = 30  # s pour que le moteur réponde au premier « uci »


class StockfishError(Exception):
    """Erreur affichable telle quelle au joueur."""


# ==========================================================================
# Installation
# ==========================================================================
def find_exe(folder: Path = STOCKFISH_DIR) -> Path | None:
    """Le programme Stockfish (le plus gros .exe du dossier : la version universal y ajoute parfois un lanceur)."""
    exes = sorted(folder.rglob("stockfish*.exe"), key=lambda p: p.stat().st_size, reverse=True) if folder.exists() else []
    return exes[0] if exes else None


def installed() -> bool:
    return find_exe() is not None


def install(progress=None) -> Path:
    """Installe Stockfish s'il manque et renvoie le chemin du programme."""
    exe = find_exe()
    if exe:
        return exe
    zpath = STOCKFISH_DIR / RELEASE["name"]
    target = STOCKFISH_DIR / RELEASE["version"]
    try:
        download(RELEASE, zpath, progress)
        shutil.rmtree(target, ignore_errors=True)
        extract(zpath, target)
    except DownloadError as e:
        raise StockfishError(str(e)) from e
    zpath.unlink(missing_ok=True)
    exe = find_exe()
    if not exe:
        raise StockfishError("Stockfish est introuvable dans l'archive téléchargée.")
    return exe


# ==========================================================================
# Analyse
# ==========================================================================
@dataclass
class Line:
    """Une ligne d'analyse. Évaluation toujours du point de vue des BLANCS (centipions)."""
    cp: int | None          # None si mat
    mate: int | None        # mat en N coups (positif : les Blancs matent)
    pv: list[str] = field(default_factory=list)  # coups en notation UCI
    depth: int = 0

    @property
    def score(self) -> int:
        """Évaluation numérique comparable (mat = ±MATE_CP, plus proche = plus grand)."""
        if self.mate is not None:
            return (MATE_CP - abs(self.mate)) * (1 if self.mate > 0 else -1)
        return self.cp or 0

    @property
    def best(self) -> str | None:
        return self.pv[0] if self.pv else None


class Engine:
    """Un Stockfish partagé (verrou : une analyse à la fois). Utilisable avec « with »."""

    def __init__(self, exe: Path | None = None, threads: int = THREADS):
        """threads : cœurs utilisés (2 pour l'analyse des parties en arrière-plan, pour garder le PC fluide)."""
        exe = exe or find_exe()
        if not exe:
            raise StockfishError("Stockfish n'est pas installé : installe-le dans Départ et réglages → Composants.")
        self._lock = threading.Lock()
        self._cache: OrderedDict[tuple, list[Line]] = OrderedDict()
        # délai large : au lancement de l'application, Niran charge Gemma en même temps et le PC est très occupé
        self._engine = chess.engine.SimpleEngine.popen_uci(str(exe), creationflags=NO_WINDOW, timeout=DEMARRAGE_MAX)
        self._engine.configure({"Threads": threads, "Hash": HASH_MB})
        self.name = self._engine.id.get("name", "Stockfish")

    def analyse(self, board: chess.Board | str, depth: int | None = 18, seconds: float | None = None,
                multipv: int = 1) -> list[Line]:
        """Les meilleures lignes de la position (FEN ou Board), de la meilleure à la moins bonne."""
        try:
            board = chess.Board(board) if isinstance(board, str) else board
        except ValueError as e:
            raise StockfishError(f"FEN invalide : {e}") from e
        if not board.is_valid():  # Stockfish plante sur une position illégale (ex. roi en échec hors trait)
            raise StockfishError("Cette position est impossible aux échecs : vérifie la FEN.")
        if board.is_game_over():
            return []
        key = (board.fen(), depth, seconds, multipv)
        with self._lock:
            if key in self._cache:  # retour en arrière, position revue : réponse immédiate
                self._cache.move_to_end(key)
                return list(self._cache[key])
            infos = self._engine.analyse(board, chess.engine.Limit(depth=depth, time=seconds), multipv=multipv)
            lines = []
            for info in infos:
                pov = info["score"].white()
                lines.append(Line(cp=pov.score(), mate=pov.mate(), depth=info.get("depth", 0),
                                  pv=[m.uci() for m in info.get("pv", [])]))
            self._cache[key] = lines
            if len(self._cache) > CACHE_MAX:
                self._cache.popitem(last=False)
        return list(lines)

    def close(self) -> None:
        with self._lock:
            try:
                self._engine.quit()
            except chess.engine.EngineTerminatedError:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
