"""Composants (Stockfish, Niran, Maia, bibliothèque), mises à jour de la copie installée et traductions.
Rien ici ne conseille sur une position."""

from __future__ import annotations

import os
import threading

from flask import Blueprint, jsonify

import composants
import i18n
import majauto
import niran_client
from rag import embeddings
from serveur import services
from serveur.requete import ErreurJoueur

bp = Blueprint("systeme", __name__)


@bp.get("/api/composants")
def api_composants():
    return jsonify(composants.liste())


@bp.post("/api/composants")
def api_composants_installer():
    """Installe ce qui manque (clic du joueur) ; la bibliothèque est réindexée ensuite (vecteurs de sens)."""
    composants.lancer(apres=lambda: threading.Thread(target=services.indexer_en_fond, daemon=True).start())
    return jsonify(composants.liste())


@bp.get("/api/maj")
def api_maj():
    """Copie installée : nouvelle version publiée ? (proposée, jamais imposée)."""
    return jsonify(majauto.verifier())


@bp.get("/api/maj/etat")
def api_maj_etat():
    return jsonify(majauto.etat())


def _quitter_pour_maj() -> None:
    """L'installateur attend la fermeture, remplace les fichiers puis relance l'application."""
    services.fermer()
    niran_client.stop()
    embeddings.stop()
    os._exit(0)


@bp.post("/api/maj")
def api_maj_lancer():
    if not majauto.ACTIVE:
        raise ErreurJoueur("Les mises à jour automatiques concernent la copie installée avec l'installateur.")
    st = majauto.lancer(_quitter_pour_maj)
    if st["etat"] == "erreur":
        raise ErreurJoueur(st["erreur"])
    return jsonify(st)


@bp.get("/api/i18n/termes")
def api_i18n_termes():
    """Noms des ouvertures et titres des fiches dans la langue choisie (la page traduit ce qu'elle affiche)."""
    return jsonify(i18n.termes(services.langue()))
