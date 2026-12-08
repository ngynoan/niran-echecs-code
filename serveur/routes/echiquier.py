"""La page et l'échiquier : jouer un coup, le verdict de Stockfish, l'évaluation de la position."""

from __future__ import annotations

import threading

import chess
from flask import Blueprint, jsonify, render_template

import i18n
import majauto
from coach.explication import MAUVAIS, faits_retenus, faits_stockfish
from moteur.etiquettes import etiquettes_coup
from moteur.faits import faits_du_coup
from moteur.notation import san_fr
from moteur.ouvertures_base import OUVERTURES
from moteur.verdict import chances_blancs, juger
from ouvertures.livre import livre
from serveur import services
from serveur.plateau import etat
from serveur.requete import coup, coup_precedent, donnees, plateau_depart, rejouer

bp = Blueprint("echiquier", __name__)


@bp.get("/")
def index():
    threading.Thread(target=livre, daemon=True).start()  # le livre d'ouvertures se charge pendant l'affichage
    return render_template("index.html", langue=services.langue(), langues=i18n.NOMS, partage=majauto.ACTIVE,
                           version=majauto.VERSION)


@bp.post("/api/etat")
def api_etat():
    b = rejouer(donnees())
    services.garde.verifier(b)
    return jsonify(etat(b))


@bp.post("/api/jouer")
def api_jouer():
    """Joue un coup : renvoie tout de suite les faits (calcul instantané). Le verdict vient avec /api/juger."""
    data = donnees()
    b = rejouer(data)
    services.garde.verifier(b)
    m = coup(b, data.get("uci", ""))
    fen_avant, san = b.fen(), san_fr(b, m)
    faits = faits_du_coup(b, m)
    tags = etiquettes_coup(b, m, faits)
    theorie = livre().est_theorie(b, m.uci())
    b.push(m)
    return jsonify(coup={"uci": m.uci(), "san": san, "fen_avant": fen_avant, "faits": [f.to_dict() for f in faits],
                         "etiquettes": tags, "theorie": theorie}, etat=etat(b))


@bp.post("/api/juger")
def api_juger():
    """Verdict de Stockfish sur un coup joué depuis une position."""
    data = donnees()
    b = plateau_depart(data.get("fen"))
    services.garde.verifier(b)
    m = coup(b, data.get("uci", ""))
    v = juger(services.engine(), b, m, depth=services.PROFONDEUR_VERDICT, theorie=livre().est_theorie(b, m.uci()),
              precedent=coup_precedent(data.get("precedent")))
    apres = b.copy(stack=False)
    apres.push(m)
    d = v.to_dict()
    d["chances_blancs"] = round(chances_blancs(v.eval_apres, apres), 1)
    d["faits_sf"] = [f.to_dict() for f in faits_stockfish(b, m, v)]  # riposte, occasion manquée (fautes)
    if v.verdict in MAUVAIS:  # mémorisée pour le profil, les exercices et les rappels de Niran
        tags = etiquettes_coup(b, m, faits_retenus(b, m, v))
        services.rag_service().base.noter_erreur("libre", b.fen(), m.uci(), v.coup, v.verdict, v.perte, v.meilleur,
                                                 v.meilleur_uci, tags)
    return jsonify(d)


@bp.post("/api/analyse")
def api_analyse():
    """Évaluation d'une position (barre d'évaluation) et ses meilleures lignes."""
    data = donnees()
    b = plateau_depart(data.get("fen"))
    services.garde.verifier(b)
    lignes = services.engine().analyse(b, depth=services.PROFONDEUR_ANALYSE,
                                       multipv=max(1, min(3, int(data.get("multipv", 1)))))
    out = []
    for ln in lignes:
        coups, bb = [], b.copy(stack=False)
        for u in ln.pv[:6]:
            mv = chess.Move.from_uci(u)
            coups.append(san_fr(bb, mv))
            bb.push(mv)
        out.append({"cp": ln.cp, "mat": ln.mate, "uci": ln.best, "coups": coups})
    return jsonify(lignes=out, chances_blancs=round(chances_blancs(lignes[0] if lignes else None, b), 1))


@bp.get("/api/ouvertures")
def api_ouvertures():
    """Les ouvertures proposées au départ (« Commencer avec… »)."""
    out = []
    for groupe, nom, coups in OUVERTURES:
        b = chess.Board()
        ucis = [b.push_san(s).uci() for s in coups.split()]
        out.append({"groupe": groupe, "nom": nom, "coups": ucis})
    return jsonify(out)
