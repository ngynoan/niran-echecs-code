"""Niran, le coach : explication d'un coup, 👍/👎, discussion, recherche dans la bibliothèque.

Niran n'invente rien : elle explique les faits calculés par python-chess et le verdict de Stockfish. Si elle n'est
pas prête, la réponse est tirée des faits (repli) et la page redemande quand elle l'est (``attente_niran``)."""

from __future__ import annotations

import chess
from flask import Blueprint, jsonify, request

import i18n
import niran_client
from coach import discussion
from coach.explication import LIBELLE_MOTIF, MAUVAIS, Aide, expliquer, faits_retenus, repli, requete_rag
from moteur.etiquettes import etiquettes_coup, etiquettes_position
from moteur.notation import COULEUR, san_fr
from moteur.verdict import Verdict, chances_blancs, juger, verdict_depuis_dict
from ouvertures.livre import livre
from rag.indexation import lire_fiches
from serveur import niran, services
from serveur.requete import ErreurJoueur, coup, donnees, mode_explication, niveau, plateau_depart

bp = Blueprint("coach", __name__)

PAS_INSTALLEE = "Niran n'est pas installée (Départ et réglages → Composants)"


@bp.get("/api/niran")
def api_niran():
    return jsonify(niran.etat())


@bp.post("/api/niran/reveiller")
def api_niran_reveiller():
    niran.reveiller()
    return jsonify(niran.etat())


def _cle(b: chess.Board, m: chess.Move, v: Verdict, niv: str, mode: str) -> tuple:
    """Même coup, même jugement, même langue : même explication."""
    return b.fen(), m.uci(), niv, mode, v.verdict, v.meilleur_uci, services.langue()


def _verdict(b: chess.Board, m: chess.Move, data: dict) -> Verdict:
    """Le verdict du coup : celui enregistré dans l'analyse de la partie (débrief), sinon Stockfish (déjà en cache
    après /api/juger : instantané). Ainsi Niran explique exactement le jugement affiché."""
    pid, ply = data.get("partie"), data.get("ply")
    if pid and isinstance(ply, int):
        p = services.parties_service().partie(pid)
        if p and p["analyse"] and 0 <= ply < len(p["analyse"]):
            d = p["analyse"][ply]
            if d.get("fen_avant") == b.fen() and d.get("coup_uci") == m.uci():
                return verdict_depuis_dict(d)
    return juger(services.engine(), b, m, depth=services.PROFONDEUR_VERDICT, theorie=livre().est_theorie(b, m.uci()))


def _aide(b: chess.Board, m: chess.Move, v: Verdict, niv: str, partie_id: str | None = None) -> Aide:
    """Ce que le RAG apporte : fiches utiles, rappel des erreurs passées du même type, exemple apprécié."""
    svc = services.rag_service()
    texte, poids = requete_rag(b, m, v)
    fiches = [r.to_dict() for r in svc.rechercher(texte, poids, k=2)]
    rappel = {}
    if v.verdict in MAUVAIS:
        motifs = [t for t, w in poids.items() if t in LIBELLE_MOTIF and w >= 0.5]
        rappel = svc.base.erreurs_semblables(motifs, exclure_fen=b.fen(), exclure_partie=partie_id)
    ex = svc.base.bonnes_explications(list(poids), niv, exclure=(b.fen(), m.uci()))
    exemple = f"{ex[0]['resume']} {ex[0].get('conseil', '')}".strip() if ex else ""
    return Aide(fiches=fiches, rappel=rappel, exemple=exemple)


def _avec_fiches(r: dict, aide: Aide) -> dict:
    r["fiches"] = [{"id": f["id"], "titre": f["titre"]} for f in aide.fiches]
    r["rappel"] = aide.rappel
    return r


@bp.post("/api/expliquer")
def api_expliquer():
    """Explication d'un coup (mode « coup ») ou « Pourquoi le meilleur coup est meilleur ? » (mode « pourquoi »)."""
    data = donnees()
    b = plateau_depart(data.get("fen"))
    services.garde.verifier(b)
    m = coup(b, data.get("uci", ""))
    niv, mode = niveau(data), mode_explication(data)
    essai = max(0, min(3, int(data.get("essai", 0))))  # 👎 puis « réessayer » : un peu plus de variété
    v = _verdict(b, m, data)
    cle = _cle(b, m, v, niv, mode)
    deja = niran.explication(cle)
    if deja is not None and not essai:
        return jsonify(deja)
    aide = _aide(b, m, v, niv, data.get("partie") or None)
    etat_n = niran.etat()
    if not etat_n["installee"]:
        return jsonify(_avec_fiches(repli(b, m, v, mode, f"{PAS_INSTALLEE} : explication tirée des faits."), aide))
    if not etat_n["prete"]:
        niran.reveiller()
        r = _avec_fiches(repli(b, m, v, mode, etat_n["erreur"] or niran.ATTENTE), aide)
        r["attente_niran"] = not etat_n["erreur"]
        return jsonify(r)
    temperature = 0.2 + 0.3 * essai

    def demander(messages, schema, n):
        return niran_client.chat_json(messages, schema, n, temperature)

    try:
        with niran.verrou:
            r = expliquer(b, m, v, niv, demander, mode, aide, services.langue())
    except niran_client.NiranError as e:
        return jsonify(_avec_fiches(repli(b, m, v, mode, f"Niran n'a pas pu répondre ({e}) : explication tirée "
                                                         "des faits."), aide))
    niran.garder(cle, r)
    return jsonify(r)


@bp.post("/api/retour")
def api_retour():
    """👍 / 👎 sur une explication de Niran. Le serveur note SA version de l'explication (pas celle de la page)."""
    data = donnees()
    b = plateau_depart(data.get("fen"))
    m = coup(b, data.get("uci", ""))
    niv, mode = niveau(data), mode_explication(data)
    note = 1 if int(data.get("note", 0)) > 0 else -1
    v = _verdict(b, m, data)
    cle = _cle(b, m, v, niv, mode)
    r = niran.explication(cle)
    if r is None:
        raise ErreurJoueur("Cette explication n'est plus en mémoire : redemande-la à Niran.")
    tags = etiquettes_coup(b, m, faits_retenus(b, m, v))
    services.rag_service().base.noter_retour(b.fen(), m.uci(), mode, niv, note, r, tags)
    if note < 0:
        niran.oublier(cle)  # la prochaine demande sera une nouvelle explication
    return jsonify(ok=True, note=note)


@bp.get("/api/bibliotheque")
def api_bibliotheque():
    """Recherche dans la bibliothèque (?q=texte&tags=motif:clouage,phase:finale)."""
    svc = services.rag_service()
    tags = [t for t in request.args.get("tags", "").split(",") if t]
    res = svc.rechercher(request.args.get("q", ""), tags, k=int(request.args.get("k", 5)))
    return jsonify(resultats=[r.to_dict() for r in res], bilan=svc.bilan, vecteurs=svc.pret_vecteurs)


def _fiches_pour(question: str, langue: str) -> list[dict]:
    """Les 3 fiches qui parlent le mieux de la question ; dans une autre langue que le français, les fiches
    traduites qui en parlent passent devant."""
    fiches = [r.to_dict() for r in services.rag_service().rechercher(question, {}, k=3)]
    if langue == "fr":
        return fiches
    ids = i18n.rechercher(question, langue)
    par_id = {f.id: f for f in lire_fiches()}
    en_tete = [{"id": i, "titre": par_id[i].titre, "categorie": par_id[i].categorie, "texte": par_id[i].texte}
               for i in ids if i in par_id]
    return (en_tete + [f for f in fiches if f["id"] not in ids])[:3]


def _faits_position(b: chess.Board) -> str:
    """Faits d'une position pour la discussion : trait, ouverture, phase, matériel, avis de Stockfish."""
    lignes = [f"Trait : les {COULEUR[b.turn]}."]
    e = livre().ouverture_position(b)
    if e:
        lignes.append(f"Ouverture : {e.nom}.")
    tags = etiquettes_position(b)
    lignes.append("Étiquettes : " + ", ".join(t for t in tags if not t.startswith("trait:")) + ".")
    if not b.is_game_over():
        ln = services.engine().analyse(b, depth=services.PROFONDEUR_VERDICT)
        if ln and ln[0].best:
            best = chess.Move.from_uci(ln[0].best)
            c = chances_blancs(ln[0], b)
            lignes.append(f"Meilleur coup selon Stockfish : {san_fr(b, best)}. Chances de gain des Blancs : "
                          f"{c:.0f} %.")
    return "\n".join(lignes)


@bp.post("/api/discussion")
def api_discussion():
    """Une question à Niran. Avec « fen » : les faits de cette position (et l'avis de Stockfish) sont fournis."""
    data = donnees()
    question = str(data.get("question") or "").strip()[:1000]
    if not question:
        raise ErreurJoueur("Écris ta question.")
    historique = data.get("historique")
    historique = [h for h in historique[-6:] if isinstance(h, dict)] if isinstance(historique, list) else []
    fen = data.get("fen")
    b = plateau_depart(fen) if fen else None
    services.garde.verifier(*([b] if b else []))
    langue = services.langue()
    fiches = _fiches_pour(question, langue)
    position = _faits_position(b) if b else ""
    etat_n = niran.etat()
    if not etat_n["installee"]:
        return jsonify(discussion.repli(fiches, f"{PAS_INSTALLEE}.", langue))
    if not etat_n["prete"]:
        niran.reveiller()
        r = discussion.repli(fiches, etat_n["erreur"] or niran.ATTENTE, langue)
        r["attente_niran"] = not etat_n["erreur"]
        return jsonify(r)

    def demander(messages, schema, n):
        return niran_client.chat_json(messages, schema, n, 0.4)

    try:
        with niran.verrou:
            r = discussion.repondre(question, historique, fiches, services.profil_joueur(), position, demander, langue)
    except niran_client.NiranError as e:
        return jsonify(discussion.repli(fiches, f"Niran n'a pas pu répondre ({e}).", langue))
    return jsonify(r)
