"""
Catalogue de l'onglet « Ouvertures » : les ouvertures d'attaque (avec les Blancs) et de défense (avec les Noirs,
contre 1.e4 ou 1.d4), chacune avec sa position (jaquette), ses coups en notation française, le nombre de lignes de
théorie de sa famille et, si tu l'as jouée, tes chiffres tirés de « Mon répertoire ».

Rien ici ne juge : les chiffres viennent de l'analyse Stockfish déjà enregistrée de tes parties terminées.
"""

from __future__ import annotations

import chess

from moteur.faits import faits_du_coup
from moteur.notation import san_fr
from moteur.ouvertures_base import ATTAQUE, CONTRE_AUTRES, CONTRE_D4, CONTRE_E4, OUVERTURES
from ouvertures.livre import Livre, etiquette
from ouvertures.repertoire import HORS_LIVRE


NB_VARIANTES = 6


def _san(ucis: list[str] | tuple[str, ...]) -> tuple[str, chess.Board]:
    """« 1. e4 e5 2. Cf3 » (notation française) et la position atteinte."""
    b, morceaux = chess.Board(), []
    for i, u in enumerate(ucis):
        m = chess.Move.from_uci(u)
        morceaux.append((f"{i // 2 + 1}. " if i % 2 == 0 else "") + san_fr(b, m))
        b.push(m)
    return " ".join(morceaux), b


_passages: dict[int, dict[str, list]] = {}


def _passent(lv: Livre) -> dict[str, list]:
    """Position (EPD) -> les lignes de théorie qui y passent, même par interversion de coups (calculé une fois)."""
    if id(lv) not in _passages:
        out: dict[str, list] = {}
        for e in lv.entrees:
            b = chess.Board()
            for u in e.uci:
                b.push(chess.Move.from_uci(u))
                out.setdefault(b.epd(), []).append(e)
        _passages.clear()
        _passages[id(lv)] = out
    return _passages[id(lv)]


def _carte(lv: Livre, groupe: str, nom: str, ucis: list[str], camp: str, nb_variantes: int | None = NB_VARIANTES
           ) -> dict:
    """La carte d'une ouverture. nb_variantes : combien de variantes nommées garder (None : toutes)."""
    san, b = _san(ucis)
    r = lv.reconnaitre(None, ucis)
    passent = _passent(lv)
    # la dernière position de la ligne qui est dans la base (une ligne peut la quitter au dernier coup)
    suites, base, n_base = [], chess.Board(), 0
    for i, u in enumerate(ucis):
        base.push(chess.Move.from_uci(u))
        if base.epd() in passent:
            suites, n_base = passent[base.epd()], i + 1
    # variantes : les lignes nommées qui prolongent l'ouverture, les plus fournies (le plus de lignes qui en
    # partent) d'abord, une par nom
    variantes, vus, total = [], {r["nom"] if r else "", nom}, 0
    for e in sorted(suites, key=lambda e: (-len(passent.get(e.epd, [])), len(e.uci), e.nom_en)):
        if len(e.uci) <= n_base or e.nom in vus:
            continue
        vus.add(e.nom)
        total += 1
        if nb_variantes is not None and len(variantes) >= nb_variantes:
            continue  # on compte toutes les variantes, on n'en détaille que quelques-unes
        v_san, v_b = _san(e.uci)
        variantes.append({"nom": e.nom, "eco": e.eco, "coups": list(e.uci), "san": v_san,
                          "position": v_b.board_fen(), "lignes": len(passent.get(e.epd, []))})
    return {
        "nom": nom, "groupe": groupe, "camp": camp,
        "categorie": "attaque" if camp == "blancs" else "defense",
        "eco": r["eco"] if r else "", "famille_en": r["famille_en"] if r else "",
        "famille": r["famille"] if r else "", "lignes": len(suites),
        "coups": ucis, "san": san, "position": b.board_fen(), "dernier": ucis[-1] if ucis else None,
        "variantes": variantes, "variantes_total": total, "moi": None,
    }


def variantes(lv: Livre, ucis: list[str], camp: str) -> list[dict]:
    """Toutes les variantes nommées qui prolongent cette ligne (« Voir toutes les variantes » de la fiche)."""
    b = chess.Board()
    for u in ucis:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            raise ValueError(f"Coup illégal : {u}")
        b.push(m)
    return _carte(lv, "", "", list(ucis), camp, nb_variantes=None)["variantes"]


def groupe_famille(premiers: list[str]) -> tuple[str, str]:
    """(groupe, camp) d'une famille du livre d'après sa ligne de base : le dernier coup est celui qui la nomme.
    Un coup des Blancs : une attaque ; un coup des Noirs : une défense, contre 1.e4, 1.d4 ou un autre coup."""
    if len(premiers) % 2 == 1:
        return ATTAQUE, "blancs"
    return {"e2e4": CONTRE_E4, "d2d4": CONTRE_D4}.get(premiers[0], CONTRE_AUTRES), "noirs"


def _moi(g: dict) -> dict:
    return {k: g[k] for k in ("parties", "score", "precision", "fautes_total", "sortie_mediane")}


FAITS_PAR_COUP = 2


def presentation(lv: Livre, ucis: list[str]) -> list[dict]:
    """La présentation d'une ligne, coup par coup : le coup (notation française), qui le joue, la position
    atteinte, le nom de l'ouverture quand la position en a un, et ce que le coup apporte (faits calculés par
    python-chess, les plus importants d'abord). Aucun jugement : c'est la théorie, déjà jouée par les maîtres."""
    b, out, nom_avant = chess.Board(), [], None
    for i, u in enumerate(ucis):
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            raise ValueError(f"Coup illégal : {u}")
        san = san_fr(b, m)
        faits = [f for f in faits_du_coup(b, m) if f.poids >= 2][:FAITS_PAR_COUP]
        joueur = "blancs" if b.turn == chess.WHITE else "noirs"
        b.push(m)
        e = lv.par_epd.get(b.epd())
        nom = e.nom if e and e.nom != nom_avant else None  # le nom seulement quand il change
        if e:
            nom_avant = e.nom
        out.append({"numero": f"{i // 2 + 1}." if i % 2 == 0 else f"{i // 2 + 1}…", "san": san, "uci": u,
                    "joueur": joueur, "position": b.board_fen(), "nom": nom, "eco": e.eco if nom else None,
                    "faits": [{"texte": f.texte, "effet": f.effet, "cases": f.cases} for f in faits]})
    return out


def idees(famille_en: str, fiches: list) -> dict | None:
    """L'introduction de la présentation : le 1er paragraphe de la fiche « les idées » de cette famille (fiches de
    la bibliothèque, catégorie ouverture), et son id pour la lire en entier."""
    tag = etiquette(famille_en) if famille_en else None
    f = next((f for f in fiches if f.categorie == "ouverture" and tag in f.etiquettes), None)
    if f is None:
        return None
    return {"id": f.id, "titre": f.titre, "texte": f.texte.split("\n\n", 1)[0].strip()}


def fiche(lv: Livre, rep: dict, famille_en: str, camp: str) -> dict | None:
    """Fiche d'une famille quelconque du livre (recherche, « S'entraîner » du répertoire, plan de la semaine) :
    sa ligne de base, ses variantes et tes chiffres. None si la famille n'existe pas."""
    f = next((f for f in lv.familles() if f["famille_en"] == famille_en), None)
    if f is None or camp not in ("blancs", "noirs"):
        return None
    c = _carte(lv, "Livre", f["famille"], f["lignes"][0]["coups"], camp)
    g = next((g for g in rep.get(camp, []) if g["famille_en"] == famille_en), None)
    c["moi"] = _moi(g) if g else None
    return c


_cartes: dict[int, list[dict]] = {}


def _cartes_du_livre(lv: Livre) -> list[dict]:
    """Les cartes du catalogue, calculées une fois (≈ 2 s) : d'abord les ouvertures choisies
    (moteur/ouvertures_base.py), puis TOUTES les autres familles du livre, les plus fournies d'abord."""
    if id(lv) not in _cartes:
        cartes = []
        for groupe, nom, coups in OUVERTURES:
            b = chess.Board()
            ucis = [b.push_san(s).uci() for s in coups.split()]
            cartes.append(_carte(lv, groupe, nom, ucis, "blancs" if groupe == ATTAQUE else "noirs"))
        deja = {(c["famille_en"], c["camp"]) for c in cartes}
        for f in lv.familles():
            base = f["lignes"][0]["coups"]
            groupe, camp = groupe_famille(base)
            if (f["famille_en"], camp) in deja:
                continue
            deja.add((f["famille_en"], camp))
            c = _carte(lv, groupe, f["famille"], base, camp)
            c["livre"] = True  # une famille du livre (pas une des ouvertures choisies)
            cartes.append(c)
        _cartes.clear()
        _cartes[id(lv)] = cartes
    return _cartes[id(lv)]


def catalogue(lv: Livre, rep: dict) -> dict:
    """rep : le résultat de repertoire() (tes parties terminées). Renvoie {ouvertures, miennes, priorite, familles}
    (familles : toutes celles du livre, pour la recherche)."""
    familles = {f["famille_en"]: f for f in lv.familles()}
    cartes = [dict(c) for c in _cartes_du_livre(lv)]  # des copies : tes chiffres (« moi ») ne restent pas en cache

    # tes ouvertures : celles de tes parties (familles du livre), les plus jouées d'abord
    miennes = []
    for camp in ("blancs", "noirs"):
        for g in rep.get(camp, []):
            f = familles.get(g["famille_en"])
            if g["famille_en"] == HORS_LIVRE or f is None:
                continue
            base = f["lignes"][0]
            c = _carte(lv, "Tes ouvertures", f["famille"], base["coups"], camp)
            c["moi"] = _moi(g)
            miennes.append(c)
            for o in cartes:  # le catalogue montre aussi tes chiffres
                if o["famille_en"] == g["famille_en"] and o["camp"] == camp and o["moi"] is None:
                    o["moi"] = _moi(g)
    miennes.sort(key=lambda c: -c["moi"]["parties"])

    # à travailler en priorité : tes fautes d'ouverture qui reviennent, puis le plus mauvais score
    priorite = None
    candidates = [c for c in miennes if c["moi"]["fautes_total"] or c["moi"]["score"] < 50]
    if candidates:
        priorite = max(candidates, key=lambda c: (c["moi"]["fautes_total"], -c["moi"]["score"], c["moi"]["parties"]))
    return {"ouvertures": cartes, "miennes": miennes, "priorite": priorite}
