"""Téléchargement sûr : reprise après coupure (fichier .part) et vérification de l'empreinte SHA-256 officielle.
Un fichier abîmé est supprimé, jamais utilisé."""

from __future__ import annotations

import hashlib
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

USER_AGENT = "niran-echecs"


class DownloadError(Exception):
    """Erreur affichable telle quelle au joueur."""


def download(f: dict, dest: Path, progress: Callable[[int, int], None] | None = None) -> None:
    """f = {"name", "url", "sha256", "size"}."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    h, done = hashlib.sha256(), 0
    if part.exists():  # reprise d'un téléchargement interrompu
        with part.open("rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
                done += len(block)
        if done > f["size"]:
            part.unlink()
            h, done = hashlib.sha256(), 0
    if done < f["size"]:
        req = urllib.request.Request(f["url"], headers={"User-Agent": USER_AGENT})
        if done:
            req.add_header("Range", f"bytes={done}-")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp, part.open("ab" if done else "wb") as out:
                if done and resp.status != 206:  # le serveur ne reprend pas : on recommence
                    out.truncate(0)
                    h, done = hashlib.sha256(), 0
                for block in iter(lambda: resp.read(1 << 20), b""):
                    out.write(block)
                    h.update(block)
                    done += len(block)
                    if progress:
                        progress(done, f["size"])
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise DownloadError(f"Téléchargement de {f['name']} interrompu ({e}). Relance : il reprendra là où "
                                "il s'est arrêté.") from e
    if h.hexdigest() != f["sha256"]:
        part.unlink(missing_ok=True)
        raise DownloadError(f"Le fichier {f['name']} est abîmé (empreinte incorrecte). Il a été supprimé : réessaie.")
    part.replace(dest)


def extract(zpath: Path, target: Path) -> None:
    """Décompresse en refusant tout chemin qui sortirait du dossier cible."""
    target.mkdir(parents=True, exist_ok=True)
    root = target.resolve()
    with zipfile.ZipFile(zpath) as zf:
        for member in zf.namelist():
            if not (target / member).resolve().is_relative_to(root):
                raise DownloadError(f"Archive {zpath.name} invalide.")
        zf.extractall(target)
