"""Mes parties (Chess.com) : import, analyse en arrière-plan, suivi, réglages, débrief d'une partie terminée.

Pendant une partie en direct contre un humain, ``/api/parties/etat`` dit seulement qu'une partie est en cours
(site, adversaire), jamais rien sur la position ; le débrief est refusé par la garde fair-play."""

from __future__ import annotations

import chess
from flask import Blueprint, jsonify, request

import i18n
from moteur.classement import completer
from moteur.etiquettes import etiquettes_coup
from moteur.faits import faits_du_coup
from moteur.notation import san_fr
from ouvertures.livre import livre
from parties import sources as sources_parties
from serveur import services
from serveur.plateau import etat
from serveur.requete import ErreurJoueur, donnees, plateau_depart

bp = Blueprint("parties", __name__)

INFOS_PARTIE = ("id", "source", "url", "couleur", "date", "blancs", "noirs", "elo_blancs", "elo_noirs", "resultat",
                "score", "fin", "cadence", "controle", "ouverture", "adversaire", "fen_depart")


@bp.get("/api/parties")
def api_parties():
    svc = services.parties_service()
    return jsonify(parties=svc.liste(), pseudos=svc.pseudos(), suivi=svc.suivi_voulu())


@bp.post("/api/parties/importer")
def api_parties_importer():
    data = donnees()
    return jsonify(services.parties_service().importer(data.get("source", ""), data.get("pseudo", "")))


@bp.post("/api/parties/analyser")
def api_parties_analyser():
    pid = donnees().get("id", "")
    svc = services.parties_service()
    if not svc.partie(pid):
        raise ErreurJoueur("Partie inconnue.")
    svc.demander(pid)
    return jsonify(ok=True)


@bp.get("/api/parties/etat")
def api_parties_etat():
    """Avancement des analyses et état du suivi."""
    svc = services.parties_service()
    svc.demarrer_suivi()
    garde = services.garde
    direct = garde.partie_en_direct()
    return jsonify(analyse=svc.etat(), suivi=svc.suivi, correspondances=garde.correspondances(),
                   direct={"site": "Chess.com", "adversaire": direct.get("adversaire", "")} if direct else None)


@bp.post("/api/parties/regarder")
def api_parties_regarder():
    """L'application revient au premier plan : le suivi regarde Chess.com tout de suite (partie finie ?)."""
    services.parties_service().regarder_maintenant()
    return jsonify(ok=True)


@bp.post("/api/reglages")
def api_reglages():
    data = donnees()
    svc = services.parties_service()
    if "pseudo_chesscom" in data:
        p = (data["pseudo_chesscom"] or "").strip()
        svc.base.regler("pseudo_chesscom", sources_parties.pseudo_valide(p) if p else "")
    if "suivi" in data:
        svc.base.regler("suivi", "1" if data["suivi"] else "0")
        if data["suivi"]:
            svc.demarrer_suivi()
    if "langue" in data:
        if data["langue"] not in i18n.LANGUES:
            raise ErreurJoueur("Langue inconnue.")
        services.rag_service().base.regler("langue", data["langue"])  # là où services.langue() la lit
    return jsonify(pseudos=svc.pseudos(), suivi=svc.suivi_voulu(), langue=services.langue())


@bp.get("/api/partie")
def api_partie():
    """Débrief d'une partie TERMINÉE : chaque coup avec ses faits, sa position et le verdict de Stockfish."""
    services.garde.verifier()  # partie en direct contre un humain : pas de débrief, même d'une ancienne partie
    p = services.parties_service().partie(request.args.get("id", ""))
    if p is None:
        raise ErreurJoueur("Partie inconnue.")
    b = plateau_depart(p["fen_depart"])
    depart = etat(b)
    items = []
    for i, u in enumerate(p["coups"]):
        m = chess.Move.from_uci(u)
        faits = faits_du_coup(b, m)
        analyse = p["analyse"][i] if p["analyse"] else None
        faits_sf = (analyse or {}).get("faits_sf", [])  # riposte de l'adversaire, occasion manquée : en tête
        theorie = livre().est_theorie(b, u)
        item = {"uci": u, "san": san_fr(b, m), "fen_avant": b.fen(),
                "faits": faits_sf + [f.to_dict() for f in faits], "etiquettes": etiquettes_coup(b, m, faits),
                "theorie": theorie}
        if analyse and "classe" not in analyse:  # analysée avant le classement (Brillant, Meilleur, Théorie…)
            completer(b, m, analyse, theorie)
        b.push(m)
        item["etat"] = etat(b)
        item["verdict"] = analyse
        items.append(item)
    infos = {k: p[k] for k in INFOS_PARTIE}
    ouv = livre().reconnaitre(p["fen_depart"], p["coups"])
    if ouv:  # nom du livre, et qui a quitté la théorie en premier
        infos["ouverture"] = ouv["nom"]
        if ouv["sortie"] is not None:
            apres = items[ouv["sortie"]]["etat"]["trait"]  # le trait APRÈS le coup : l'autre camp
            ouv["sortie_couleur"] = "blancs" if apres == "noirs" else "noirs"
            ouv["sortie_coup"] = items[ouv["sortie"]]["san"]
    return jsonify(partie=infos, etat_initial=depart, coups=items, bilan=p["bilan"], ouverture=ouv)
