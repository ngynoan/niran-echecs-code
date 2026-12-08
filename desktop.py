"""Niran Échecs en application de bureau : sa propre fenêtre Windows (WebView2 via pywebview), sans navigateur.
Fermer la fenêtre arrête tout (serveur local, Stockfish, Niran)."""

from __future__ import annotations

import socket
import sys
import threading

from config import DATA_DIR

# Compilée en .exe (sans console), la sortie et les erreurs vont dans data/journal.txt
if getattr(sys, "frozen", False) and (sys.stdout is None or sys.stderr is None):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = open(DATA_DIR / "journal.txt", "a", encoding="utf-8", buffering=1)  # noqa: SIM115
    import logging
    logging.getLogger("werkzeug").setLevel(logging.WARNING)  # pas une ligne par requête : seulement les problèmes

import webview  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

import app as serveur  # noqa: E402
import niran_client  # noqa: E402
from rag import embeddings  # noqa: E402

TITRE = "Niran Échecs"


def _port_libre(prefere: int) -> int:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", prefere))
            return prefere
        except OSError:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]


class Fenetre:
    """Ce que la page peut demander à la fenêtre (window.pywebview.api) : seulement le plein écran."""

    def __init__(self) -> None:
        self._fenetre = None
        self._plein = False

    def plein_ecran(self, voulu=None) -> bool:
        """F11 : bascule (voulu=None) ou impose le plein écran ; renvoie l'état obtenu."""
        voulu = (not self._plein) if voulu is None else bool(voulu)
        if self._fenetre is not None and voulu != self._plein:
            self._fenetre.toggle_fullscreen()
            self._plein = voulu
        return self._plein


def main() -> None:
    port = _port_libre(serveur.PORT)
    srv = make_server("127.0.0.1", port, serveur.app, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        api = Fenetre()
        api._fenetre = webview.create_window(TITRE, f"http://127.0.0.1:{port}/", width=1400, height=900,
                                             min_size=(900, 600), background_color="#1d1f23", js_api=api)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        webview.start(gui="edgechromium", private_mode=False, storage_path=str(DATA_DIR / "fenetre"))
    finally:
        srv.shutdown()
        serveur.fermer()
        niran_client.stop()
        embeddings.stop()


if __name__ == "__main__":
    main()
