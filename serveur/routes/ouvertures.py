"""Bibliothèque d'ouvertures : explorateur, entraînement, répertoire, onglet « Ouvertures ».
Tout ici conseille : chaque route appelle la garde fair-play."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

import i18n
from ouvertures.catalogue import catalogue, fiche, idees, presentation
from ouvertures.catalogue import variantes as toutes_variantes
from ouvertures.livre import livre
from ouvertures.repertoire import repertoire
from rag.indexation import lire_fiches
from serveur import services
from serveur.plateau import ouverture
from serveur.requete import ErreurJoueur, donnees, rejouer

bp = Blueprint("ouvertures", __name__)


def _mon_repertoire() -> dict:
    """Mon répertoire, d'après les parties TERMINÉES importées."""
    return repertoire(services.parties_service().pour_repertoire(), livre())


@bp.post("/api/livre")
def api_livre():
    """Explorateur : l'ouverture de la position et les coups de théorie qui la suivent."""
    b = rejouer(donnees())
    services.garde.verifier(b)
    return jsonify(ouverture=ouverture(b), coups=livre().coups_du_livre(b))


@bp.post("/api/livre/coup")
def api_livre_coup():
    """Entraînement : le coup de l'adversaire, pris dans la théorie (la ligne choisie tant qu'on y est)."""
    data = donnees()
    b = rejouer(data)
    services.garde.verifier(b)
    ligne = [u for u in (data.get("ligne") or []) if isinstance(u, str)]
    return jsonify(uci=livre().coup_adverse(b, ligne))


@bp.get("/api/livre/familles")
def api_livre_familles():
    services.garde.verifier()
    return jsonify([{k: f[k] for k in ("famille", "famille_en", "eco")} | {"lignes": len(f["lignes"])}
                    for f in livre().familles()])


@bp.get("/api/livre/lignes")
def api_livre_lignes():
    services.garde.verifier()
    nom = request.args.get("famille", "")
    f = next((f for f in livre().familles() if f["famille_en"] == nom), None)
    if f is None:
        raise ErreurJoueur("Ouverture inconnue.")
    return jsonify(f)


@bp.get("/api/repertoire")
def api_repertoire():
    services.garde.verifier()
    return jsonify(_mon_repertoire())


@bp.get("/api/ouvertures/catalogue")
def api_ouvertures_catalogue():
    """Onglet « Ouvertures » : attaques, défenses, tes ouvertures et celle à travailler en priorité."""
    services.garde.verifier()
    return jsonify(catalogue(livre(), _mon_repertoire()))


@bp.post("/api/ouvertures/presentation")
def api_ouvertures_presentation():
    """Présentation d'une ligne coup par coup (faits de python-chess, noms du livre) et l'idée de l'ouverture."""
    data = donnees()
    b = rejouer({"coups": data.get("coups")})
    services.garde.verifier(b)
    ucis = [m.uci() for m in b.move_stack]
    idee = idees(str(data.get("famille_en") or ""), lire_fiches())
    langue = services.langue()
    if idee and langue != "fr":
        titre, texte = i18n.fiche(idee["id"], idee["titre"], "", langue)
        if texte:
            idee = {**idee, "titre": titre, "texte": texte.split("\n\n", 1)[0].strip()}
    return jsonify(coups=presentation(livre(), ucis), idees=idee)


@bp.post("/api/ouvertures/variantes")
def api_ouvertures_variantes():
    """Toutes les variantes nommées qui prolongent une ligne (la fiche n'en montre d'abord que quelques-unes)."""
    data = donnees()
    b = rejouer({"coups": data.get("coups")})
    services.garde.verifier(b)
    camp = data.get("camp") if data.get("camp") in ("blancs", "noirs") else "blancs"
    return jsonify(variantes=toutes_variantes(livre(), [m.uci() for m in b.move_stack], camp))


@bp.get("/api/ouvertures/fiche")
def api_ouvertures_fiche():
    """Fiche d'une famille du livre, jouée avec les blancs ou les noirs."""
    services.garde.verifier()
    f = fiche(livre(), _mon_repertoire(), request.args.get("famille", ""), request.args.get("camp", "blancs"))
    if f is None:
        raise ErreurJoueur("Ouverture inconnue.")
    return jsonify(f)
