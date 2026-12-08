"""L'application Flask : protections du serveur local, réponses d'erreur, routes.

Le serveur n'écoute que sur 127.0.0.1, mais un site ouvert dans un navigateur peut quand même envoyer des requêtes
vers 127.0.0.1:5050 (CSRF) ou se faire passer pour lui par son nom de domaine (DNS rebinding). Seule la page de
l'application, servie par ce serveur, peut s'en servir."""

from __future__ import annotations

import sys
from pathlib import Path

from flask import Flask, abort, jsonify, request

from moteur import maia as maia_mod
from moteur import stockfish
from parties import sources as sources_parties
from parties.fairplay import FairPlay
from serveur.requete import ErreurJoueur
from serveur.routes import BLUEPRINTS

# Le dossier de templates/ et static/ : la racine du projet, ou celui du programme compilé (PyInstaller)
RACINE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
PORT = 5050
HOTES_LOCAUX = {"127.0.0.1", "localhost", "[::1]"}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


def hote(adresse: str) -> str:
    """« 127.0.0.1:5050 » -> « 127.0.0.1 » ; « [::1]:5050 » -> « [::1] »."""
    if adresse.startswith("["):  # IPv6
        return adresse.split("]", 1)[0] + "]"
    return adresse.split(":", 1)[0]


def _requete_locale():
    if hote(request.host.lower()) not in HOTES_LOCAUX:
        abort(403)  # nom de domaine qui pointe vers 127.0.0.1 : DNS rebinding
    if request.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site") and request.path.startswith("/api/"):
        abort(403)  # requête envoyée par un autre site (ou une autre application locale)
    origine = request.headers.get("Origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origine and origine != request.host_url.rstrip("/"):
        abort(403)


def _entetes(r):
    r.headers.setdefault("Content-Security-Policy", CSP)
    r.headers.setdefault("X-Content-Type-Options", "nosniff")
    r.headers.setdefault("X-Frame-Options", "DENY")
    r.headers.setdefault("Referrer-Policy", "no-referrer")
    r.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    return r


def _erreur(e):
    return jsonify(erreur=str(e)), 400


def _fairplay(e):
    return jsonify(erreur=str(e), fairplay=True), 423


def creer_app() -> Flask:
    app = Flask(__name__, root_path=str(RACINE))
    app.json.ensure_ascii = False
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024  # une requête de la page fait quelques Ko
    app.before_request(_requete_locale)
    app.after_request(_entetes)
    for erreur in (ErreurJoueur, stockfish.StockfishError, maia_mod.MaiaError, sources_parties.SourceError):
        app.register_error_handler(erreur, _erreur)
    app.register_error_handler(FairPlay, _fairplay)
    for bp in BLUEPRINTS:
        app.register_blueprint(bp)
    return app


app = creer_app()
