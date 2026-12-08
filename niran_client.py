"""
Niran, l'IA du coach d'échecs : 100 % gratuite et hors ligne, propre à cette application.

Installation (une seule fois, ~3,6 Go avec une carte NVIDIA) dans data/niran/ :
  - le moteur officiel llama.cpp (github.com/ggml-org/llama.cpp), version adaptée à la carte graphique ;
  - le modèle ouvert Gemma 4 (E2B) de Google et son accélérateur MTP (huggingface.co/ggml-org).
Chaque fichier est vérifié par son empreinte SHA-256 officielle avant d'être utilisé.

Le moteur est renommé « niran-echecs-server.exe » et écoute sur le port 11436, avec une clé tirée au hasard à
chaque lancement : aucun autre programme ne peut lui parler, ni l'arrêter en visant « llama-server.exe ».
On n'arrête jamais que le processus lancé par cette application.
"""

from __future__ import annotations

import atexit
import json
import os
import secrets
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Iterator

from config import NIRAN_DIR, NO_WINDOW
from telechargement import DownloadError, download, extract

PORT = 11436
URL = f"http://127.0.0.1:{PORT}"
API_KEY = secrets.token_urlsafe(24)
CTX = 16384          # position + faits + fiches : largement assez, et peu de mémoire graphique
THINK_BUDGET = 2048
SPEED_ARGS = ["-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0", "-b", "2048", "-ub", "1024"]
ENGINE_DIR = NIRAN_DIR / "moteur"
EXE_NAME = "niran-echecs-server.exe"
PID_FILE = NIRAN_DIR / "moteur.pid"
LOG_FILE = NIRAN_DIR / "moteur.log"

# Fichiers épinglés : version précise et empreinte officielle (GitHub / Hugging Face).
_GH = "https://github.com/ggml-org/llama.cpp/releases/download/b12995/"


def _zip(name: str, sha256: str, size: int) -> dict:
    return {"name": name, "url": _GH + name, "sha256": sha256, "size": size}


ENGINES = {  # CUDA pour les cartes NVIDIA, Vulkan pour les autres, sinon processeur seul
    "cuda": [_zip("llama-b12995-bin-win-cuda-13.5-x64.zip",
                  "787a712780188d128f081c7f57d41798adcd33a300475056a83e362fe13e5af9", 234_787_799),
             _zip("cudart-llama-bin-win-cuda-13.5-x64.zip",
                  "c2bf4cc202bfbaaa7a0b75f5082457c3811326947bb216059b72839d844e9cba", 426_314_199)],
    "vulkan": [_zip("llama-b12995-bin-win-vulkan-x64.zip",
                    "98ae0d5574493576b7c74ce49c0aca0764f0808d7bd0071941310e5c67b2c515", 38_597_620)],
    "cpu": [_zip("llama-b12995-bin-win-cpu-x64.zip",
                 "878a48af26550d071d6a6fa3bda76bbe40e289796f86f727196ef410b1ff8a0a", 25_599_314)],
}
_HF = "https://huggingface.co/ggml-org/gemma-4-E2B-it-GGUF/resolve/main/"
MODEL = {"name": "gemma-4-E2B-it-Q4_0.gguf", "url": _HF + "gemma-4-E2B-it-Q4_0.gguf",
         "sha256": "8e30dff3ac4c8434c49a7036fa15564bdbb6044e42bf04550bf1a096ad7e6a52", "size": 2_841_481_184}
DRAFT = {"name": "mtp-gemma-4-E2B-it-Q4_0.gguf", "url": _HF + "mtp-gemma-4-E2B-it-Q4_0.gguf",
         "sha256": "718d3a44057924d5840c65a0aeedf7929366adeeda92a2006955ccabaf645ef4", "size": 59_235_872}
FILES = (MODEL, DRAFT)


class NiranError(Exception):
    """Erreur affichable telle quelle au joueur."""


# ==========================================================================
# Installation
# ==========================================================================
def variant() -> str:
    """CUDA si une carte NVIDIA est là (pilote installé), sinon Vulkan, sinon processeur seul."""
    sys32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    if (sys32 / "nvcuda.dll").exists():
        return "cuda"
    return "vulkan" if (sys32 / "vulkan-1.dll").exists() else "cpu"


def install_size() -> int:
    return sum(f["size"] for f in FILES) + sum(z["size"] for z in ENGINES[variant()])


def _server_exe() -> Path | None:
    exe = ENGINE_DIR / EXE_NAME
    return exe if exe.exists() else None


def installed() -> bool:
    return bool(_server_exe()) and all((NIRAN_DIR / f["name"]).exists() for f in FILES)


def _engine_works(exe: Path, var: str) -> bool:
    """Le moteur voit-il la carte graphique ? (ex. pilote NVIDIA trop ancien pour CUDA -> non)"""
    if var == "cpu":
        return True
    try:
        out = subprocess.run([str(exe), "--list-devices"], capture_output=True, text=True, timeout=60,
                             encoding="utf-8", errors="replace", creationflags=NO_WINDOW).stdout or ""
    except (OSError, subprocess.TimeoutExpired):
        return False
    return ("CUDA0" if var == "cuda" else "Vulkan0") in out


def _install_engine(progress) -> None:
    """Installe la meilleure version du moteur ; si elle ne voit pas la carte graphique, essaie la suivante."""
    order = ["cuda", "vulkan", "cpu"]
    for var in order[order.index(variant()):]:
        shutil.rmtree(ENGINE_DIR, ignore_errors=True)
        for z in ENGINES[var]:
            zpath = NIRAN_DIR / z["name"]
            download(z, zpath, progress(f"Moteur ({var.upper()}) : {z['name']}"))
            extract(zpath, ENGINE_DIR)
            zpath.unlink(missing_ok=True)
        found = next(ENGINE_DIR.rglob("llama-server.exe"), None)
        if found:
            exe = found.with_name(EXE_NAME)  # renommé, à côté de ses bibliothèques
            found.replace(exe)
            if _engine_works(exe, var):
                return
            exe.unlink()
    raise NiranError("Le moteur de Niran ne démarre pas sur ce PC.")


def install(progress: Callable[[str], Callable[[int, int], None]] | None = None) -> None:
    """Télécharge et vérifie ce qui manque. progress(étiquette) renvoie une fonction (fait, total)."""
    progress = progress or (lambda label: None)
    NIRAN_DIR.mkdir(parents=True, exist_ok=True)
    try:
        if not _server_exe():
            _install_engine(progress)
        for f in FILES:
            if not (NIRAN_DIR / f["name"]).exists():
                download(f, NIRAN_DIR / f["name"], progress(f["name"]))
    except DownloadError as e:
        raise NiranError(str(e)) from e


# ==========================================================================
# Moteur
# ==========================================================================
def _health() -> str:
    """'ok', 'loading' (modèle en cours de chargement) ou 'off'."""
    try:
        with urllib.request.urlopen(URL + "/health", timeout=2) as r:
            return "ok" if r.status == 200 else "loading"
    except urllib.error.HTTPError as e:
        return "loading" if e.code == 503 else "off"
    except (urllib.error.URLError, TimeoutError, OSError):
        return "off"


_proc: subprocess.Popen | None = None
_full_gpu = [True]
_lock = threading.Lock()


def _pid_is_ours(pid: int) -> bool:
    # tasklist écrit dans l'encodage de la console (OEM, pas UTF-8 sur un Windows français) : lecture en octets
    out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True,
                         creationflags=NO_WINDOW).stdout or b""
    return EXE_NAME.encode() in out.lower()


def _kill_orphan() -> None:
    """Moteur resté d'une ancienne session de CETTE application (autre clé) : on arrête ce processus-là seulement."""
    try:
        pid = int(PID_FILE.read_text().strip())
    except (OSError, ValueError):
        return
    if _pid_is_ours(pid):
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, creationflags=NO_WINDOW)
        for _ in range(20):
            if _health() == "off":
                break
            time.sleep(0.25)
    PID_FILE.unlink(missing_ok=True)


def _launch() -> None:
    global _proc
    exe = _server_exe()
    if not installed():
        raise NiranError("Niran n'est pas encore installée : installe-la dans Départ et réglages → Composants (gratuit, une fois).")
    args = [str(exe), "-m", str(NIRAN_DIR / MODEL["name"]),
            "--host", "127.0.0.1", "--port", str(PORT), "-c", str(CTX), "-np", "1",
            "--no-webui", "--jinja", "--no-slots", "--api-key", API_KEY,
            "--reasoning", "auto", "--reasoning-budget", str(THINK_BUDGET),
            "--reasoning-budget-message", " Je dois maintenant donner ma réponse finale.",
            "--spec-type", "draft-mtp", "-md", str(NIRAN_DIR / DRAFT["name"]),
            *SPEED_ARGS]
    if _full_gpu[0]:  # tout sur la carte graphique ; si la mémoire manque, on revient au réglage automatique
        args += ["-ngl", "99"]
    with LOG_FILE.open("w", encoding="utf-8", errors="replace") as log:
        _proc = subprocess.Popen(args, cwd=exe.parent, stdout=log, stderr=subprocess.STDOUT,
                                 creationflags=NO_WINDOW)
    PID_FILE.write_text(str(_proc.pid))


def start() -> None:
    """Démarre le moteur s'il ne tourne pas déjà (ne bloque pas pendant le chargement du modèle)."""
    with _lock:
        if _proc and _proc.poll() is None:
            return
        if _health() != "off":
            _kill_orphan()
            if _health() != "off":
                raise NiranError(f"Le port {PORT} est occupé par un autre programme.")
        _launch()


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


atexit.register(stop)


def _crash_log() -> str:
    if _proc and _proc.poll() is not None:
        try:
            return "\n".join(LOG_FILE.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-6:])
        except OSError:
            return "(journal illisible)"
    return ""


def wait_ready(timeout: float = 600) -> Iterator[str]:
    """Démarre le moteur si besoin et attend qu'il soit prêt ; produit des messages de progression."""
    start()
    t0, said = time.time(), False
    while True:
        if _health() == "ok":
            return
        crash = _crash_log()
        if crash and _full_gpu[0]:  # pas assez de mémoire graphique pour tout le modèle : réglage automatique
            _full_gpu[0] = False
            start()
            continue
        if crash:
            raise NiranError(f"Le moteur de Niran s'est arrêté. Ferme d'autres applications (mémoire) puis "
                             f"réessaie.\n\nDétail : {crash[-400:]}")
        if not said:
            said = True
            yield "Niran se réveille : chargement en mémoire (30 s à 2 min)…"
        if time.time() - t0 > timeout:
            raise NiranError("Niran met trop de temps à démarrer.")
        time.sleep(1)


def status() -> dict:
    """« running » seulement pour le moteur lancé par CE processus : un moteur resté d'une session précédente
    (application fermée brutalement) a une autre clé ; le réveil l'arrêtera et en relancera un."""
    ours = _proc is not None and _proc.poll() is None
    h = _health() if installed() and ours else "off"
    return {"installed": installed(), "running": h == "ok", "loading": h == "loading",
            "size_total": install_size(), "gpu": variant() != "cpu"}


# ==========================================================================
# Dialogue (API compatible OpenAI de llama-server)
# ==========================================================================
def _post(body: dict, stream: bool):
    req = urllib.request.Request(URL + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {API_KEY}"})
    try:
        return urllib.request.urlopen(req, timeout=None if stream else 900)
    except urllib.error.HTTPError as e:
        raise NiranError(f"Niran n'a pas pu répondre ({e.code}) : {e.read().decode(errors='replace')[:300]}") from e
    except (urllib.error.URLError, OSError) as e:
        raise NiranError("Le moteur de Niran ne répond pas.") from e


def chat_stream(messages: list[dict], max_tokens: int = 1024, temperature: float = 0.4,
                think: bool = False) -> Iterator[tuple]:
    """Produit ('thinking', morceau), ('text', morceau), puis ('length', coupé ?)."""
    body = {"messages": messages, "stream": True, "temperature": temperature, "cache_prompt": True,
            "max_tokens": max_tokens + (THINK_BUDGET if think else 0),
            "chat_template_kwargs": {"enable_thinking": think}}
    cut = False
    with _post(body, stream=True) as resp:
        for raw in resp:
            line = raw.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                ev = json.loads(data)
            except json.JSONDecodeError:
                continue
            if "error" in ev:
                raise NiranError(f"Erreur de Niran : {ev['error'].get('message', ev['error'])}")
            for ch in ev.get("choices", []):
                delta = ch.get("delta") or {}
                if delta.get("reasoning_content"):
                    yield ("thinking", delta["reasoning_content"])
                if delta.get("content"):
                    yield ("text", delta["content"])
                if ch.get("finish_reason") == "length":
                    cut = True
    yield ("length", cut)


def chat(messages: list[dict], max_tokens: int = 1024, temperature: float = 0.4, think: bool = False) -> str:
    """Réponse complète (sans la réflexion)."""
    return "".join(v for k, v in chat_stream(messages, max_tokens, temperature, think) if k == "text")


def chat_json(messages: list[dict], schema: dict, max_tokens: int = 1024, temperature: float = 0.2) -> dict:
    """Réponse JSON qui respecte le schéma (sortie contrainte par grammaire), déjà décodée."""
    body = {"messages": messages, "stream": False, "max_tokens": max_tokens, "temperature": temperature,
            "cache_prompt": True, "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {"type": "json_schema", "json_schema": {"name": "reponse", "schema": schema}}}
    with _post(body, stream=False) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    try:
        return json.loads(data["choices"][0]["message"]["content"] or "{}")
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        raise NiranError("Niran a renvoyé une réponse illisible.") from e
