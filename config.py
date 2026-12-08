"""Réglages et chemins du coach d'échecs. Application autonome : tout ce qu'elle utilise est dans son dossier data/."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _dossier_application() -> Path:
    """Le dossier du projet (data/, fiches/). Compilée en .exe (PyInstaller), l'application est dans un sous-dossier
    du projet (« Niran Echecs/ ») : on remonte jusqu'au dossier qui contient fiches/."""
    if not getattr(sys, "frozen", False):
        return Path(__file__).resolve().parent
    exe = Path(sys.executable).resolve().parent
    return next((d for d in (exe, *exe.parents) if (d / "fiches").is_dir()), exe)


def _partage(dossier: Path) -> dict:
    """Copie installée chez un ami (partager.py écrit partage.json) : sa version et le dépôt GitHub de ses mises
    à jour. Rien sur ce PC (le dossier du projet n'en a pas)."""
    try:
        d = json.loads((dossier / "partage.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) and d.get("partage") is True else {}


BASE_DIR = _dossier_application()
PARTAGE = _partage(BASE_DIR)
COPIE_PARTAGEE = bool(PARTAGE)
DATA_DIR = BASE_DIR / "data"
STOCKFISH_DIR = DATA_DIR / "stockfish"
NIRAN_DIR = DATA_DIR / "niran"         # moteur llama.cpp + modèle Gemma propres à cette application
MAIA_DIR = DATA_DIR / "maia"           # lc0 + réseaux Maia 1 (adversaire qui joue comme un humain)

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # programmes lancés sans fenêtre de console
