"""
Vecteurs de sens (« embeddings ») pour le RAG : EmbeddingGemma 300M (Google, multilingue), servi par le même
moteur llama.cpp que Niran, mais dans un second processus sur le PROCESSEUR (port 11437) : la carte graphique
reste entière pour Niran. Fichier téléchargé une fois dans data/niran/ et vérifié par SHA-256.

EmbeddingGemma attend un préfixe selon l'usage : « task: search result | query: … » pour une question,
« title: … | text: … » pour un document. Les vecteurs sont normalisés (produit scalaire = similarité cosinus).
"""

from __future__ import annotations

import json
import math
import secrets
import subprocess
import threading
import time
import urllib.error
import urllib.request

import niran_client
from config import NIRAN_DIR, NO_WINDOW
from telechargement import DownloadError, download

PORT = 11437
URL = f"http://127.0.0.1:{PORT}"
API_KEY = secrets.token_urlsafe(24)
DIM = 768
MODEL = {"name": "embeddinggemma-300M-Q8_0.gguf",
         "url": "https://huggingface.co/ggml-org/embeddinggemma-300M-GGUF/resolve/main/embeddinggemma-300M-Q8_0.gguf",
         "sha256": "b5ce9d77a3fc4b3b39ccb5643c36777911cc4eb46a66962eadfa3f5f60490d63", "size": 333_590_944}
PID_FILE = NIRAN_DIR / "embeddings.pid"
LOG_FILE = NIRAN_DIR / "embeddings.log"
LOT = 16  # textes envoyés par requête


class EmbeddingError(Exception):
    """Erreur affichable telle quelle."""


def installed() -> bool:
    return niran_client.installed() and (NIRAN_DIR / MODEL["name"]).exists()


def install(progress=None) -> None:
    try:
        if not (NIRAN_DIR / MODEL["name"]).exists():
            download(MODEL, NIRAN_DIR / MODEL["name"], progress)
    except DownloadError as e:
        raise EmbeddingError(str(e)) from e


_proc: subprocess.Popen | None = None
_lock = threading.Lock()


def _health() -> str:
    try:
        with urllib.request.urlopen(URL + "/health", timeout=2) as r:
            return "ok" if r.status == 200 else "loading"
    except urllib.error.HTTPError as e:
        return "loading" if e.code == 503 else "off"
    except (urllib.error.URLError, TimeoutError, OSError):
        return "off"


def _kill_orphan() -> None:
    """Ancien processus d'embeddings de CETTE application uniquement (même nom d'exécutable, PID enregistré)."""
    try:
        pid = int(PID_FILE.read_text().strip())
    except (OSError, ValueError):
        return
    if niran_client._pid_is_ours(pid):
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, creationflags=NO_WINDOW)
        for _ in range(20):
            if _health() == "off":
                break
            time.sleep(0.25)
    PID_FILE.unlink(missing_ok=True)


def start(timeout: float = 120) -> None:
    """Démarre le serveur d'embeddings et attend qu'il soit prêt (quelques secondes)."""
    global _proc
    with _lock:
        if _proc and _proc.poll() is None and _health() == "ok":
            return
        if not installed():
            raise EmbeddingError("Le modèle d'embeddings n'est pas installé : installe-le dans Départ et réglages → Composants.")
        if _health() != "off":
            _kill_orphan()
            if _health() != "off":
                raise EmbeddingError(f"Le port {PORT} est occupé par un autre programme.")
        exe = niran_client._server_exe()
        args = [str(exe), "-m", str(NIRAN_DIR / MODEL["name"]), "--embedding", "--host", "127.0.0.1",
                "--port", str(PORT), "-ngl", "0", "-c", "2048", "-b", "2048", "-ub", "2048", "-np", "1",
                "--no-webui", "--api-key", API_KEY]
        with LOG_FILE.open("w", encoding="utf-8", errors="replace") as log:
            _proc = subprocess.Popen(args, cwd=exe.parent, stdout=log, stderr=subprocess.STDOUT,
                                     creationflags=NO_WINDOW)
        PID_FILE.write_text(str(_proc.pid))
        t0 = time.time()
        while _health() != "ok":
            if _proc.poll() is not None:
                raise EmbeddingError("Le moteur d'embeddings s'est arrêté (voir data/niran/embeddings.log).")
            if time.time() - t0 > timeout:
                raise EmbeddingError("Le moteur d'embeddings met trop de temps à démarrer.")
            time.sleep(0.3)


def stop() -> None:
    global _proc
    with _lock:
        if _proc and _proc.poll() is None:
            _proc.terminate()
            try:
                _proc.wait(10)
            except subprocess.TimeoutExpired:
                _proc.kill()
        if _proc:
            PID_FILE.unlink(missing_ok=True)
        _proc = None


def _normaliser(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def _embed(textes: list[str]) -> list[list[float]]:
    start()
    out = []
    for i in range(0, len(textes), LOT):
        body = json.dumps({"input": textes[i:i + LOT]}).encode()
        req = urllib.request.Request(URL + "/v1/embeddings", data=body, headers={
            "Content-Type": "application/json", "Authorization": f"Bearer {API_KEY}"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, OSError) as e:
            raise EmbeddingError(f"Le moteur d'embeddings ne répond pas ({e}).") from e
        for d in sorted(data["data"], key=lambda d: d["index"]):
            out.append(_normaliser(d["embedding"]))
    return out


def documents(items: list[tuple[str, str]]) -> list[list[float]]:
    """Vecteurs de documents : [(titre, texte), …]."""
    return _embed([f"title: {t or 'none'} | text: {x}" for t, x in items])


def requete(texte: str) -> list[float]:
    """Vecteur d'une question / d'une situation à rechercher."""
    return _embed([f"task: search result | query: {texte}"])[0]
