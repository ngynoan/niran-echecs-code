"""Progresser : profil, plan de la semaine, fiches, exercices tirés de tes fautes, finales contre Stockfish.
Tout ici conseille : chaque route appelle la garde fair-play."""

from __future__ import annotations

import json

import chess
from flask import Blueprint, jsonify, request

import i18n
from coach.explication import faits_stockfish
from moteur.verdict import chances_blancs, juger
from ouvertures.livre import livre
from ouvertures.repertoire import repertoire
from progres import finales as finales_mod
from progres import plan as plan_mod
from progres.exercices import TOLERANCE, Exercices
from rag.base import PSEUDO_DEFAUT
from serveur import services
from serveur.requete import ErreurJoueur, coup, donnees, plateau_depart, rejouer

bp = Blueprint("progres", __name__)


def _resultats_finale(base, fid: str) -> dict:
    return json.loads(base.reglage(f"finale:{fid}", "{}"))


def _finales_avec_resultats() -> list[dict]:
    base = services.rag_service().base
    out = []
    for f in finales_mod.liste():
        r = _resultats_finale(base, f["id"])
        out.append({**f, "essais": r.get("essais", 0), "reussie": bool(r.get("reussites"))})
    return out


def _cle_plan(base, sem: str) -> str:
    """Un plan par semaine ET par compte : changer de compte ne montre pas le plan d'un autre."""
    return f"plan:{sem}:{base.pseudo_actif().lower()}"


def _plan(prof: dict) -> dict:
    """Le plan de la semaine : celui déjà fait, sinon un nouveau tiré du profil."""
    base = services.rag_service().base
    sem = plan_mod.semaine()
    texte = base.reglage(_cle_plan(base, sem))
    if not texte and base.pseudo_actif().lower() == PSEUDO_DEFAUT.lower():
        texte = base.reglage(f"plan:{sem}")  # plan fait avant les plans par compte (compte par défaut)
    if texte:
        return json.loads(texte)
    fiche = None
    if prof["motifs"]:
        motif = prof["motifs"][0]
        res = services.rag_service().rechercher(motif["libelle"], {motif["motif"]: 1.0}, k=1)
        fiche = {"id": res[0].fiche_id, "titre": res[0].titre} if res else None
    p = plan_mod.generer(sem, prof, repertoire(services.parties_service().pour_repertoire(), livre()),
                         _finales_avec_resultats(), fiche)
    base.regler(_cle_plan(base, sem), json.dumps(p, ensure_ascii=False))
    return p


@bp.get("/api/progres")
def api_progres():
    services.garde.verifier()
    prof = services.profil_joueur()
    return jsonify(profil=prof, plan=_plan(prof), finales=_finales_avec_resultats())


@bp.post("/api/plan/cocher")
def api_plan_cocher():
    services.garde.verifier()
    data = donnees()
    base = services.rag_service().base
    p = _plan(services.profil_joueur())
    for jour in p["jours"]:
        for tache in jour["taches"]:
            if tache["id"] == data.get("id"):
                tache["fait"] = bool(data.get("fait"))
    base.regler(_cle_plan(base, p["semaine"]), json.dumps(p, ensure_ascii=False))
    return jsonify(p)


@bp.get("/api/fiche")
def api_fiche():
    services.garde.verifier()
    base = services.rag_service().base
    with base.tx() as c:
        r = c.execute("SELECT id, titre, texte FROM fiches WHERE id = ?", (request.args.get("id", ""),)).fetchone()
    if not r:
        raise ErreurJoueur("Fiche inconnue.")
    titre, texte = i18n.fiche(r["id"], r["titre"], r["texte"], services.langue())
    return jsonify(id=r["id"], titre=titre, texte=texte)


@bp.get("/api/exercices")
def api_exercices():
    services.garde.verifier()
    ex = services.exercices()
    return jsonify(exercices=ex.a_faire(motif=request.args.get("motif") or None), bilan=ex.bilan())


@bp.get("/api/exercices/indice")
def api_exercices_indice():
    """Indice d'un exercice : une piste, sans donner le coup."""
    fen = request.args.get("fen", "")
    services.garde.verifier(plateau_depart(fen))
    x = services.exercices().exercice(fen)
    if not x:
        raise ErreurJoueur("Exercice inconnu.")
    return jsonify(indice=Exercices.indice(fen, x["solution_uci"]))


@bp.post("/api/exercices/repondre")
def api_exercices_repondre():
    """Ta réponse à un exercice : Stockfish la juge (le coup recommandé, ou un autre presque aussi bon)."""
    data = donnees()
    b = plateau_depart(data.get("fen"))
    services.garde.verifier(b)
    ex = services.exercices()
    x = ex.exercice(b.fen())
    if not x:
        raise ErreurJoueur("Exercice inconnu.")
    m = coup(b, data.get("uci", ""))
    v = juger(services.engine(), b, m, depth=services.PROFONDEUR_VERDICT)
    reussi = m.uci() == x["solution_uci"] or v.est_le_meilleur or v.perte < TOLERANCE
    apres = b.copy(stack=False)
    apres.push(m)
    d = v.to_dict()
    d["chances_blancs"] = round(chances_blancs(v.eval_apres, apres), 1)
    d["faits_sf"] = [f.to_dict() for f in faits_stockfish(b, m, v)]
    d["exercice"] = {"reussi": reussi, "solution": x["solution"], "solution_uci": x["solution_uci"],
                     **ex.reponse(b.fen(), reussi)}
    return jsonify(d)


@bp.post("/api/finales/coup")
def api_finales_coup():
    """Finale contre Stockfish : où en est-on après ton coup, et la réponse de Stockfish."""
    data = donnees()
    f = finales_mod.PAR_ID.get(data.get("id", ""))
    if not f:
        raise ErreurJoueur("Finale inconnue.")
    b = rejouer({"fen_depart": f["fen"], "coups": data.get("coups") or []})
    services.garde.verifier(b)
    moi = chess.WHITE if f["camp"] == "blancs" else chess.BLACK
    je_commence = chess.Board(f["fen"]).turn == moi
    mes_coups = [m for i, m in enumerate(b.move_stack) if (i % 2 == 0) == je_commence]
    promu, coups_joueur = any(m.promotion for m in mes_coups), len(mes_coups)

    def etat_finale():
        lignes = services.engine().analyse(b, depth=services.PROFONDEUR_FINALE) if not b.is_game_over() else []
        ln = lignes[0] if lignes else None
        return finales_mod.bilan(f, b, ln.cp if ln else None, ln.mate if ln else None, coups_joueur, promu), ln

    st, ln = etat_finale()
    uci = None
    if not st["fini"] and b.turn != moi and ln and ln.best:
        uci = ln.best
        b.push(chess.Move.from_uci(uci))
        st, _ = etat_finale()
    if st["fini"]:
        base = services.rag_service().base
        r = _resultats_finale(base, f["id"])
        r["essais"] = r.get("essais", 0) + 1
        r["reussites"] = r.get("reussites", 0) + int(st["reussi"])
        base.regler(f"finale:{f['id']}", json.dumps(r))
    return jsonify(uci=uci, **st)
