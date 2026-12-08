"""Niran Échecs dans le navigateur (développement) : ``python app.py`` puis http://127.0.0.1:5050.
L'application de bureau, elle, se lance avec desktop.py. Le serveur est dans le paquet serveur/."""

from __future__ import annotations

import threading
import webbrowser

import niran_client
from rag import embeddings
from serveur import PORT, app, fermer

__all__ = ["PORT", "app", "fermer"]

if __name__ == "__main__":
    threading.Timer(1.0, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}")).start()
    try:
        app.run(host="127.0.0.1", port=PORT, debug=False, threaded=True)
    finally:
        fermer()
        niran_client.stop()
        embeddings.stop()
