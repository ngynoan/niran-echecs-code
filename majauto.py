"""
Mises à jour de la copie partagée, comme Discord : au démarrage, l'application regarde si une nouvelle version est
publiée (GitHub, gratuit), la propose, et en un clic la télécharge, l'installe et se relance.

partage.json (écrit par partager.py, lu par config.PARTAGE) donne la version installée et le dépôt GitHub où sont
publiées les nouvelles versions. Chaque version publiée contient l'installateur et son empreinte SHA-256 (dans les
notes) : un fichier abîmé ou incomplet n'est jamais lancé. Les données (dossier data/) ne sont pas touchées.
Sur ce PC (dossier du projet, sans partage.json), rien de tout cela n'est actif.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from config import PARTAGE

VERSION = str(PARTAGE.get("version", ""))
DEPOT = str(PARTAGE.get("depot", ""))
ACTIVE = bool(VERSION) and bool(re.fullmatch(r"[\w.-]+/[\w.-]+", DEPOT))
API = "https://api.github.com"
ASSET = "Niran-Echecs-Installation.exe"     # nom fixe, sans espaces (partager.py publie sous ce nom)
DOSSIER = Path(tempfile.gettempdir()) / "niran-echecs-maj"
VERIFIER_TOUTES = 3600                      # s : la réponse de GitHub est gardée 1 h
TAILLE_MAX = 300 * 1024 * 1024
ENTETES = {"User-Agent": "niran-echecs", "Accept": "application/vnd.github+json"}
SHA_RE = re.compile(r"sha256:\s*([0-9a-f]{64})", re.I)
RESEAU_AUTORISE = True                      # les tests le coupent : jamais de réseau pendant les tests

_lock = threading.Lock()
_cache: dict = {"t": 0.0, "version": None}
_etat = {"etat": "rien", "progres": 0, "erreur": ""}


def _cle(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v))


def fiable(url: str) -> bool:
    """Seuls les serveurs de GitHub (en https) sont acceptés, pour la liste des versions comme pour l'installateur."""
    u = urlparse(url)
    hote = (u.hostname or "").lower()
    return u.scheme == "https" and (hote in ("github.com", "api.github.com") or hote.endswith(".githubusercontent.com"))


def _get(url: str, timeout: float = 10):
    if not RESEAU_AUTORISE:
        raise OSError("réseau coupé")
    if not fiable(url):
        raise ValueError(f"adresse refusée : {url}")
    resp = urllib.request.urlopen(urllib.request.Request(url, headers=ENTETES), timeout=timeout)
    if not fiable(resp.geturl()):  # après une redirection aussi
        resp.close()
        raise ValueError(f"adresse refusée : {resp.geturl()}")
    return resp


def _publiee(data: dict) -> dict | None:
    """La version décrite par GitHub, si elle a un installateur de taille raisonnable et son empreinte."""
    fichier = next((a for a in data.get("assets") or [] if a.get("name") == ASSET), None)
    sha = SHA_RE.search(data.get("body") or "")
    try:
        taille = int((fichier or {}).get("size", 0))
    except (TypeError, ValueError):
        taille = 0
    if not (fichier and sha and 0 < taille <= TAILLE_MAX and fiable(str(fichier.get("browser_download_url", "")))):
        return None
    notes = SHA_RE.sub("", data.get("body") or "").strip()
    return {"version": str(data.get("tag_name", "")).lstrip("vV"), "notes": notes[:2000],
            "url": fichier["browser_download_url"], "taille": taille, "sha256": sha.group(1).lower()}


def _derniere() -> dict | None:
    """Dernière version publiée (gardée 1 h en mémoire)."""
    with _lock:
        if time.time() - _cache["t"] < VERIFIER_TOUTES:
            return _cache["version"]
    version = None
    try:
        with _get(f"{API}/repos/{DEPOT}/releases/latest") as r:
            version = _publiee(json.load(r))
    except Exception as e:  # noqa: BLE001 — hors ligne, dépôt introuvable… : on réessaiera plus tard
        print("Mise à jour : vérification impossible :", e)
    with _lock:
        _cache.update(t=time.time(), version=version)
    return version


def _plus_recente(v: dict | None) -> bool:
    return bool(v) and _cle(v["version"]) > _cle(VERSION)


def verifier() -> dict:
    """Pour la page : une nouvelle version est-elle disponible ?"""
    if not ACTIVE:
        return {"disponible": False}
    v = _derniere()
    if not _plus_recente(v):
        return {"disponible": False, "version": VERSION}
    return {"disponible": True, "version": v["version"], "actuelle": VERSION, "notes": v["notes"]}


def etat() -> dict:
    with _lock:
        return dict(_etat)


def _regler(**kw) -> None:
    with _lock:
        _etat.update(kw)


def lancer(quitter) -> dict:
    """Télécharge et vérifie l'installateur, le lance en silence, puis ferme l'application (quitter) :
    l'installateur remplace les fichiers et la relance."""
    v = _derniere() if ACTIVE else None
    if not _plus_recente(v):
        return {"etat": "erreur", "progres": 0, "erreur": "Aucune mise à jour disponible."}
    with _lock:
        if _etat["etat"] in ("telechargement", "installation"):
            return dict(_etat)
        _etat.update(etat="telechargement", progres=0, erreur="")
    threading.Thread(target=_installer, args=(v, quitter), daemon=True, name="mise-a-jour").start()
    return etat()


def _telecharger(v: dict) -> Path:
    DOSSIER.mkdir(exist_ok=True)
    exe, part = DOSSIER / ASSET, DOSSIER / (ASSET + ".part")
    h, fait = hashlib.sha256(), 0
    with _get(v["url"], timeout=60) as r, open(part, "wb") as f:
        while bloc := r.read(1 << 20):
            fait += len(bloc)
            if fait > v["taille"]:
                break
            h.update(bloc)
            f.write(bloc)
            _regler(progres=min(99, fait * 100 // v["taille"]))
    if fait != v["taille"] or h.hexdigest() != v["sha256"]:
        part.unlink(missing_ok=True)
        raise ValueError("le fichier téléchargé est incomplet ou abîmé")
    part.replace(exe)
    return exe


def _installer(v: dict, quitter) -> None:
    try:
        exe = _telecharger(v)
        # Lancé à part : il attend que l'application soit fermée, installe, puis la relance (/RELANCER=1).
        subprocess.Popen([str(exe), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RELANCER=1"],
                         creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                         close_fds=True)
    except Exception as e:  # noqa: BLE001
        print("Mise à jour impossible :", e)
        _regler(etat="erreur", erreur=f"La mise à jour n'a pas pu être téléchargée ({e}). Réessaie plus tard.")
        return
    _regler(etat="installation", progres=100)
    time.sleep(1.5)  # la page a le temps d'afficher « l'application va se relancer »
    quitter()
