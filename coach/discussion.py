"""
Discussion avec Niran : questions sur les échecs (principes, plans, ouvertures, finales, ta progression).

Niran répond à partir de ce qu'on lui donne : les fiches trouvées par le RAG, ton profil (des chiffres calculés) et,
si tu le demandes, les faits de la position affichée (calculés par python-chess, et l'avis de Stockfish). Les
phrases qui citent une case ou un coup absents de ce contexte sont retirées (elle ne « lit » pas l'échiquier).
"""

from __future__ import annotations

from typing import Callable

from coach.explication import (CASE, CASE_MAJ, COUP, PHRASE, VOUVOIEMENT, _sans_signe, joindre,
                               messages_dans_la_langue, reponse_en_francais)
from moteur.notation import coups_lus

PERSONA_DISCUSSION = """Tu es Niran, une coach d'échecs bienveillante, claire et exigeante, qui tourne sur l'ordinateur du joueur.
Tu TUTOIES toujours le joueur (jamais « vous »). Tu réponds en français, sans bonjour ni présentation, en 2 à 6 phrases.

Règles absolues :
- Tu t'appuies sur les extraits de fiches, le profil du joueur et les faits de position fournis ci-dessous. Ce qui y est écrit est exact.
- Tu ne cites AUCUN coup ni AUCUNE case qui n'apparaît pas dans ces informations. Tu ne prétends jamais voir l'échiquier.
- Si la question porte sur une position précise sans faits fournis, dis au joueur de cocher « à propos de la position affichée » ou d'utiliser le bouton « Expliquer ce coup ».
- Tu n'inventes aucun chiffre sur le joueur : seulement ceux du profil.
- Hors sujet (rien à voir avec les échecs) : ramène gentiment la conversation aux échecs."""

CONTEXTE = """Extraits de ta bibliothèque de fiches :
{fiches}

Profil du joueur (chiffres calculés sur ses parties) :
{profil}
{position}
Question du joueur : {question}

Réponds en JSON : {{"reponse": "ta réponse"}}"""

SCHEMA = {"type": "object", "properties": {"reponse": {"type": "string"}}, "required": ["reponse"]}
Ask = Callable[[list[dict], dict, int], dict]


def resume_profil(p: dict) -> str:
    if not p or not p.get("parties"):
        return "Aucune partie importée pour l'instant."
    lignes = [f"{p['parties']} parties ({p['resultats']['gagnees']} gagnées, {p['resultats']['nulles']} nulles, "
              f"{p['resultats']['perdues']} perdues), dont {p['analysees']} analysées."]
    if p.get("precision") is not None:
        lignes.append(f"Précision moyenne : {p['precision']:.0f} %.")
    lignes += p.get("forces", []) + p.get("a_travailler", [])
    return "\n".join(f"- {x}" for x in lignes)


def nettoyer(texte: str, contexte: str) -> tuple[str, int]:
    """Retire les phrases qui citent une case ou un coup absents du contexte, ou qui vouvoient."""
    cases_ok = set(CASE.findall(contexte))
    coups_ok = {_sans_signe(c) for c in COUP.findall(contexte)}
    texte = CASE_MAJ.sub(lambda m: m.group(1).lower() + m.group(2), texte or "")
    gardees, retirees = [], 0
    for p in PHRASE.split(texte.strip()):
        if not p:
            continue
        if (set(CASE.findall(p)) - cases_ok or {_sans_signe(c) for c in COUP.findall(p)} - coups_ok
                or VOUVOIEMENT.search(p)):
            retirees += 1
        else:
            gardees.append(p)
    return joindre(gardees), retirees


def repondre(question: str, historique: list[dict], fiches: list[dict], profil: dict, position: str,
             ask: Ask, langue: str = "fr") -> dict:
    """fiches : [{id, titre, texte}] ; historique : [{role: user|assistant, texte}] ; position : faits ou ''.
    langue : en, de, nl, es, pt, ru, zh -> Niran répond dans cette langue (les coups du joueur, écrits dans la notation de sa langue
    ou en notation anglaise, sont aussi permis)."""
    if langue != "fr":  # les coups du joueur sont lus en notation française
        question = coups_lus(question, langue, "joueur")
        historique = [{**h, "texte": coups_lus(str(h.get("texte", "")), langue, "joueur")} if h.get("role") != "assistant"
                      else h for h in historique]
    bloc_fiches = "\n".join(f"[{f['titre']}] {f['texte'][:700]}" for f in fiches) or "(aucune fiche trouvée)"
    pos = f"\nFaits de la position affichée :\n{position}\n" if position else ""
    consigne = CONTEXTE.format(fiches=bloc_fiches, profil=resume_profil(profil), position=pos, question=question)
    messages = [{"role": "system", "content": PERSONA_DISCUSSION}]
    for h in historique[-6:]:
        messages.append({"role": "assistant" if h.get("role") == "assistant" else "user",
                         "content": str(h.get("texte", ""))[:600]})
    messages.append({"role": "user", "content": consigne})
    rep = ask(messages_dans_la_langue(messages, langue), SCHEMA, 600)
    # les coups et cases déjà dits dans la conversation (par le joueur) sont aussi permis
    contexte = consigne + " " + " ".join(str(h.get("texte", "")) for h in historique if h.get("role") != "assistant")
    texte, retirees = nettoyer(reponse_en_francais(rep.get("reponse", ""), langue), contexte)
    if not texte:
        texte = ("Je préfère ne pas répondre au hasard. Regarde les fiches ci-dessous, ou pose ta question "
                 "autrement.")
    return {"reponse": texte, "fiches": [{"id": f["id"], "titre": f["titre"]} for f in fiches], "retirees": retirees,
            "source": "niran"}


def repli(fiches: list[dict], note: str, langue: str = "fr") -> dict:
    """Sans Niran : les fiches qui parlent de la question (dans la langue de l'application)."""
    import i18n

    if fiches:
        _titre, texte = i18n.fiche(fiches[0]["id"], fiches[0]["titre"], fiches[0]["texte"], langue)
        texte = "En attendant Niran, voici ce que disent tes fiches : " + texte[:500]
    else:
        texte = "Je n'ai pas de fiche sur ce sujet."
    return {"reponse": texte, "fiches": [{"id": f["id"], "titre": f["titre"]} for f in fiches], "retirees": 0,
            "source": "fiches", "note": note}
