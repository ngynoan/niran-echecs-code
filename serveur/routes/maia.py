"""Jouer contre Maia : un adversaire qui joue comme un humain d'un niveau donné. Sur NOTRE échiquier, le coaching
en direct est permis ; la garde fair-play est quand même vérifiée (rien pendant une partie contre un humain)."""

from __future__ import annotations

from flask import Blueprint, jsonify

from moteur import maia as maia_mod
from serveur import services
from serveur.plateau import fin
from serveur.requete import ErreurJoueur, donnees, rejouer

bp = Blueprint("maia", __name__)


@bp.get("/api/maia")
def api_maia():
    """Maia est-elle installée, ses niveaux, et celui qui est proposé d'après ton classement Chess.com."""
    services.garde.verifier()
    cc = services.parties_service().classement_chesscom()
    return jsonify(installee=maia_mod.installed(), niveaux=maia_mod.NIVEAUX, chesscom=cc,
                   propose=maia_mod.niveau_proche(cc["classement"] if cc else None))


@bp.post("/api/maia/coup")
def api_maia_coup():
    """Le coup de Maia dans la position (la partie entière est envoyée : Maia regarde aussi les derniers coups)."""
    data = donnees()
    b = rejouer(data)
    services.garde.verifier(b)
    try:
        niveau = int(data.get("niveau", 0))
    except (TypeError, ValueError):
        niveau = 0
    if niveau not in maia_mod.NIVEAUX:
        raise ErreurJoueur(f"Niveau de Maia inconnu : choisis de {maia_mod.NIVEAUX[0]} à {maia_mod.NIVEAUX[-1]}.")
    if fin(b):
        return jsonify(uci=None)
    return jsonify(uci=services.maia().coup(b, niveau))
