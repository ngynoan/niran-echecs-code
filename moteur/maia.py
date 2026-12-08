"""
Maia, l'adversaire « humain » : un réseau entraîné à jouer le coup qu'un joueur d'un niveau donné jouerait (et non
le meilleur coup). Elle sert d'adversaire sur l'échiquier de l'application ; le juge reste Stockfish.

- Moteur : lc0 (github.com/LeelaChessZero/lc0, version épinglée, build processeur « dnnl »), vérifié par l'empreinte
  SHA-256 publiée par GitHub pour la release.
- Réseaux : Maia 1 (github.com/CSSLab/maia-chess, release v1.0), un par niveau de 1100 à 1900 (échelle de
  classement Lichess). CSSLab ne publie pas d'empreinte : celles-ci ont été relevées au premier téléchargement
  depuis la release officielle (2026-12-07) et sont vérifiées à chaque installation.
- Réglage recommandé par les auteurs de Maia : une seule position examinée (« go nodes 1 ») : le coup vient du réseau,
  sans calcul, comme un humain de ce niveau. Le réseau donne la probabilité de chaque coup chez les joueurs de ce
  niveau ; on tire le coup au sort selon ces probabilités (coups à moins de 5 % écartés), pour que Maia ne joue pas
  toujours la même partie, comme un vrai adversaire.

Licences : lc0 et Maia 1 sont sous GPL-3.0 ; ce sont des programmes séparés, lancés tels quels.
"""

from __future__ import annotations

import random
import re
import shutil
import subprocess
import threading
from pathlib import Path

import chess
import chess.engine

from config import MAIA_DIR, NO_WINDOW
from telechargement import DownloadError, download, extract

LC0 = {
    "version": "v0.32.1",
    "name": "lc0-v0.32.1-windows-cpu-dnnl.zip",
    "url": "https://github.com/LeelaChessZero/lc0/releases/download/v0.32.1/lc0-v0.32.1-windows-cpu-dnnl.zip",
    "sha256": "b9cfcfbd3dabffbfd452f6e8e087c22273721bef48eba19640b6d92006c142f5",
    "size": 24_001_097,
}
_URL_MAIA = "https://github.com/CSSLab/maia-chess/releases/download/v1.0/maia-{n}.pb.gz"
_MAIA = {  # niveau : (taille, SHA-256)
    1100: (1_313_193, "e1cf1cd0c96b8a4fa6a275f4b9fd54ed1ffebf9fe44641b9fceded310e9619c4"),
    1200: (1_249_692, "ead4ba953f233ae732999ebc1e2b675378148527ebcfad2f0acbc5e4c224d98e"),
    1300: (1_244_431, "36195f87bf4761834baa0bf87472b18509a7261a9d7d6f1a8443261369a733f2"),
    1400: (1_328_977, "d5353ea6766356dad2d28920c6692f37a5f30963767f1a3105d33b4d0af011e8"),
    1500: (1_258_199, "35ab6f20421d59e1df3b17c5a5016947af4c6761368ef84044a9a9c7619a9a00"),
    1600: (1_313_870, "d2c9e5948581acf4b9fc0b1e720c5dc0fe64ce80cfc4a239d3f8a42e1176c876"),
    1700: (1_313_415, "d277eacd792d340a30abb464dc65127254e65cac57abca17facc469889b96478"),
    1800: (1_289_431, "0031ad7c4256b1fd09fbebd28418d644d68b26cd2a45df4967ccf5c7ec9c4965"),
    1900: (1_262_607, "e2f565f42d7cd9f122557e6dc4eb84e5bbaedceda1d404dc485d3611c7c97a12"),
}
NIVEAUX = sorted(_MAIA)
PROBA_MIN = 5.0     # % : un coup plus rare que ça chez les joueurs de ce niveau n'est jamais tiré
_LIGNE_P = re.compile(r"^(\S+)\s.*?\(P:\s*([\d.]+)%\)")
RESEAUX = {n: {"name": f"maia-{n}.pb.gz", "url": _URL_MAIA.format(n=n), "size": t, "sha256": h}
           for n, (t, h) in _MAIA.items()}
LC0_DIR = MAIA_DIR / LC0["version"]


class MaiaError(Exception):
    """Erreur affichable telle quelle au joueur."""


# ==========================================================================
# Installation
# ==========================================================================
def find_exe(folder: Path = LC0_DIR) -> Path | None:
    exe = folder / "lc0.exe"
    return exe if exe.exists() else None


def reseau(niveau: int) -> Path:
    return MAIA_DIR / RESEAUX[niveau]["name"]


def installed() -> bool:
    return find_exe() is not None and all(reseau(n).exists() for n in NIVEAUX)


def install_size() -> int:
    manque = [] if find_exe() else [LC0["size"]]
    return sum(manque) + sum(f["size"] for n, f in RESEAUX.items() if not reseau(n).exists())


def install(progress=None) -> None:
    """Installe lc0 et les 9 réseaux Maia qui manquent (téléchargements vérifiés par SHA-256).
    progress(libellé) renvoie la fonction de progression d'un fichier (comme pour Niran)."""
    try:
        if not find_exe():
            zpath = MAIA_DIR / LC0["name"]
            download(LC0, zpath, progress(LC0["name"]) if progress else None)
            shutil.rmtree(LC0_DIR, ignore_errors=True)
            extract(zpath, LC0_DIR)
            zpath.unlink(missing_ok=True)
            if not find_exe():
                raise MaiaError("lc0.exe est introuvable dans l'archive téléchargée.")
        for n, f in RESEAUX.items():
            if not reseau(n).exists():
                download(f, reseau(n), progress(f["name"]) if progress else None)
    except DownloadError as e:
        raise MaiaError(str(e)) from e


def niveau_proche(classement: int | None) -> int:
    """Le niveau de Maia le plus proche d'un classement (bornes 1100 et 1900)."""
    if not classement:
        return 1500
    return min(NIVEAUX, key=lambda n: (abs(n - classement), n))


# ==========================================================================
# Jeu
# ==========================================================================
class Maia:
    """Un lc0 partagé (verrou : un coup à la fois) ; le réseau change avec le niveau demandé."""

    def __init__(self, exe: Path | None = None, rng: random.Random | None = None):
        exe = exe or find_exe()
        if not exe or not installed():
            raise MaiaError("Maia n'est pas installée : installe-la dans Départ et réglages → Composants.")
        self._lock = threading.Lock()
        self._rng = rng or random.Random()
        self._niveau = NIVEAUX[0]
        self._engine = chess.engine.SimpleEngine.popen_uci(  # (lc0 bavarde beaucoup sur stderr : ignoré)
            [str(exe), f"--weights={reseau(self._niveau)}"], creationflags=NO_WINDOW, stderr=subprocess.DEVNULL,
            timeout=30)  # délai large : Niran peut charger Gemma au même moment
        # probabilités brutes du réseau (température 1), détaillées coup par coup
        self._engine.configure({"VerboseMoveStats": True, "PolicyTemperature": 1.0})

    def probabilites(self, board: chess.Board, niveau: int) -> dict[str, float]:
        """Probabilité (%) de chaque coup légal chez les joueurs de ce niveau, d'après Maia."""
        if niveau not in RESEAUX:
            raise MaiaError(f"Niveau de Maia inconnu : {niveau} (de {NIVEAUX[0]} à {NIVEAUX[-1]}).")
        probas: dict[str, float] = {}
        with self._lock:
            if niveau != self._niveau:
                self._engine.configure({"WeightsFile": str(reseau(niveau))})
                self._niveau = niveau
            try:
                with self._engine.analysis(board, chess.engine.Limit(nodes=1)) as an:
                    for info in an:
                        m = _LIGNE_P.match(info.get("string", ""))
                        if not m:
                            continue
                        try:  # lc0 écrit le roque « roi prend tour » (e1h1) : python-chess le remet en e1g1
                            probas[board.parse_uci(m.group(1)).uci()] = float(m.group(2))
                        except ValueError:
                            pass
            except chess.engine.EngineError as e:
                raise MaiaError(f"Maia n'a pas pu jouer ({e}).") from e
        return probas

    def coup(self, board: chess.Board, niveau: int) -> str | None:
        """Le coup que jouerait un joueur de ce niveau (UCI), tiré au sort selon les probabilités de Maia, ou None si
        la partie est finie. Le plateau doit garder son historique : Maia regarde aussi les derniers coups joués."""
        if board.is_game_over():
            return None
        return choisir(self.probabilites(board, niveau), self._rng) or next(iter(board.legal_moves)).uci()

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


def choisir(probas: dict[str, float], rng: random.Random) -> str | None:
    """Tirage selon les probabilités, parmi les coups d'au moins PROBA_MIN % (le plus probable s'il est seul)."""
    if not probas:
        return None
    retenus = {u: p for u, p in probas.items() if p >= PROBA_MIN} or {max(probas, key=probas.get): 1.0}
    coups = sorted(retenus)  # ordre fixe : même tirage pour la même graine
    return rng.choices(coups, weights=[retenus[u] for u in coups])[0]
