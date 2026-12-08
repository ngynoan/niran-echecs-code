"""Profil : le compte Chess.com lié par son pseudo (données publiques, jamais de mot de passe). Ce sont les
chiffres du compte, pas un conseil sur une position : pas de garde fair-play ici."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify

from parties.compte import details as compte_details
from parties.compte import type_image
from serveur import services
from serveur.requete import donnees

bp = Blueprint("compte", __name__)


def _compte_json(d: dict | None) -> dict:
    svc = services.parties_service()
    return {"compte": d, "details": compte_details(svc.pour_compte()) if d else None,
            "pseudo": svc.pseudos()["chesscom"], "suivi": svc.suivi_voulu()}


@bp.get("/api/compte")
def api_compte():
    return jsonify(_compte_json(services.compte().actualiser()))


@bp.post("/api/compte/apercu")
def api_compte_apercu():
    """« Est-ce bien toi ? » : le profil public, sans rien enregistrer."""
    return jsonify(services.compte().apercu(donnees().get("pseudo", "")))


@bp.post("/api/compte/lier")
def api_compte_lier():
    d = services.compte().lier(donnees().get("pseudo", ""))
    services.parties_service().demarrer_suivi()
    return jsonify(_compte_json(d))


@bp.post("/api/compte/actualiser")
def api_compte_actualiser():
    return jsonify(_compte_json(services.compte().actualiser(forcer=True)))


@bp.post("/api/compte/delier")
def api_compte_delier():
    services.compte().delier()
    return jsonify(_compte_json(None))


@bp.get("/api/compte/avatar")
def api_compte_avatar():
    c = services.compte()
    data = c.avatar.read_bytes() if c.lu() and c.avatar.exists() else b""
    typ = type_image(data)
    if not typ:
        return jsonify(erreur="Pas d'avatar."), 404
    return current_app.response_class(data, mimetype=typ, headers={"Cache-Control": "no-cache"})
