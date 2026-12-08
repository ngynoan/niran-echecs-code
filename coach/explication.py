"""
Niran explique un coup : elle reçoit les FAITS (python-chess) et le VERDICT (Stockfish), jamais l'échiquier brut.

Garde-fous contre les inventions d'un petit modèle :
  1. sortie JSON contrainte par grammaire : elle ne peut citer que des numéros de faits qui existent ;
  2. chaque phrase qui mentionne une case absente des faits, du coup joué ou de la suite de Stockfish est retirée
     (pour un point : remplacée par le texte exact du fait) ;
  3. une phrase qui contredit le verdict (« excellent » pour une gaffe…) est retirée ;
  4. si Niran ne répond pas, l'explication est construite à partir des faits seuls (jamais d'écran vide).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

import chess

from coach.prompts import AIDE_EXEMPLE, AIDE_FICHES, AIDE_RAPPEL, EN_LANGUE, EXPLIQUER, NIVEAU, PERSONA, POURQUOI
from coach.prompts import LANGUES as LANGUES_NIRAN
from moteur.faits import Fait, faits_du_coup
from moteur.notation import COULEUR, coups_en_anglais, coups_lus, san_fr
from moteur.verdict import Verdict

MAX_FAITS = 6
CASE = re.compile(r"(?<![a-h0-9])([a-h][1-8])(?![0-9])")
CASE_MAJ = re.compile(r"(?<![A-Za-zÀ-ÿ0-9])([A-H])([1-8])(?![0-9])")
PHRASE = re.compile(r"(?<=[.!?…])\s+|(?<=[。！？])\s*")  # chinois, japonais : « 。 » sans espace


def joindre(phrases: list[str]) -> str:
    """Les phrases gardées, remises bout à bout (sans espace après une fin de phrase chinoise)."""
    out = ""
    for p in phrases:
        out += ("" if not out or out[-1] in "。！？" else " ") + p
    return out


# Vouvoiement : français, néerlandais (« u », « uw »), espagnol (« usted »), portugais (« o senhor »), russe
# (« вы »), chinois (« 您 ») et japonais (« あなた様 », « 貴方 », « 貴殿 ») ; « Sie » allemand est trop ambigu
# (« sie » = elle, ils), « você » est le tutoiement brésilien courant.
VOUVOIEMENT = re.compile(r"\b(vous|votre|vos)\b|\b\w+ez-vous\b|\b(u|uw)\b(?![-'’])|\b(usted|ustedes)\b"
                         r"|\b(o senhor|a senhora|os senhores|as senhoras)\b"
                         r"|\b(вы|вас|вам|вами|ваш|ваша|ваше|ваши|вашего|вашей|вашу|вашим|ваших)\b|您"
                         r"|あなた様|貴方|貴殿", re.I)
# (dans toutes les langues de l'application : Niran répond dans la langue choisie). Le chinois n'a pas d'espaces
# entre les mots : ses expressions sont cherchées telles quelles, sans limite de mot (\b).
NEGATIF = re.compile(r"\b(erreur|gaffe|imprécision|perd|perte|permet à l'adversaire|en prise|mater"
                     r"|mistakes?|blunders?|inaccurac(?:y|ies)|loses?|losing|hangs?|allows the opponent|mates?"
                     r"|fehlers?|patzers?|ungenauigkeit(?:en)?|verliert|verlust|einsteller|ungedeckt|matt"
                     r"|fout(?:en)?|blunders?|onnauwkeurigheid|verliest|verlies|hangt|staat (?:en )?prise|mat"
                     r"|error(?:es)?|imprecisi[oó]n|pierde|p[eé]rdida|permite al rival|colgad[ao]|mate"
                     r"|erros?|imprecis[aã]o|perde|perda|permite ao advers[aá]rio|pendurad[ao]"
                     r"|ошибк\w*|зев\w*|неточност\w*|теря\w*|потер\w*|мат(?:ом|а|у|ует|уют)?)\b"  # pas « материал »
                     r"|失误|错误|漏着|不精确|丢子|丢失|损失|将杀"
                     r"|悪手|疑問手|ミス|ブランダー|駒損|損失|チェックメイト|詰み", re.I)
MAUVAIS = {"imprecision", "erreur", "gaffe"}
CONTRADICTIONS = {  # mots interdits selon le verdict
    True: re.compile(r"\b(excellent|très bon coup|bon coup|parfait|brillant"                  # verdict mauvais
                     r"|great move|good move|perfect|brilliant|strong move|well played"
                     r"|ausgezeichnet|sehr guter zug|guter zug|perfekt|brillant|starker zug|gut gespielt"
                     r"|uitstekend|zeer goede zet|goede zet|perfect|briljant|sterke zet|goed gespeeld"
                     r"|excelente|muy buena jugada|buena jugada|perfect[oa]|brillante|jugada fuerte|bien jugado"
                     r"|lance muito bom|bom lance|perfeit[oa]|brilhante|lance forte|bem jogado"
                     r"|отличн\w*|очень хороший ход|хороший ход|идеальн\w*|блестящ\w*|сильный ход|хорошо сыграно)\b"
                     r"|好棋|妙着|妙棋|完美|精彩|出色"
                     r"|好手|妙手|素晴らしい手|完璧|見事", re.I),
    False: re.compile(r"\b(gaffe|grosse erreur|mauvais coup|erreur grave"                     # verdict bon
                      r"|blunder|big mistake|bad move|serious mistake|terrible move"
                      r"|patzer|grober fehler|schlechter zug|schwerer fehler|furchtbarer zug"
                      r"|blunder|grote fout|slechte zet|ernstige fout|vreselijke zet"
                      r"|error grave|gran error|mala jugada|jugada terrible"
                      r"|erro grave|grande erro|lance ruim|lance terr[ií]vel"
                      r"|зевок|грубая ошибка|плохой ход|серь[её]зная ошибка|ужасный ход)\b"
                      r"|大错|严重失误|坏棋|臭棋|败着"
                      r"|大悪手|悪手|ひどい手|重大なミス|ブランダー", re.I),
}

PRINCIPES = {
    "mat": "Cherche toujours les échecs en premier : ce sont eux qui mènent au mat.",
    "mat_permis": "Avant chaque coup, regarde tous les échecs, prises et menaces que ton adversaire aura ensuite.",
    "en_prise": "Avant de jouer, vérifie que la pièce que tu bouges, et celles que tu laisses, restent protégées.",
    "prise_perdante": "Avant de prendre, compte les attaquants et les défenseurs de la case.",
    "fourchette": "Cherche les attaques doubles : une seule pièce qui menace deux cibles gagne souvent du matériel.",
    "menace_mat": "Une menace de mat oblige l'adversaire à se défendre : garde l'initiative.",
    "clouage": "Une pièce clouée défend mal : attaque-la une fois de plus.",
    "cloue_soi": "Méfie-toi des clouages : une pièce clouée ne défend plus rien.",
    "prise": "Quand une pièce adverse n'est pas assez défendue, prends-la si rien de pire ne t'attend.",
    "promotion": "Un pion qui arrive au bout devient une dame : pousse tes pions passés.",
    "abri_roi": "Ne pousse pas sans raison les pions devant ton roi : ils sont son bouclier.",
    "roque": "Roque tôt : ton roi est à l'abri et ta tour entre en jeu.",
    "roque_perdu": "Garde ton droit de roquer tant que ton roi n'est pas à l'abri.",
    "menace": "Créer des menaces oblige l'adversaire à réagir au lieu de suivre ses plans.",
    "fuite": "Pièce attaquée : déplace-la, protège-la, ou contre-attaque plus fort.",
    "defense": "Pièce attaquée : déplace-la, protège-la, ou contre-attaque plus fort.",
    "developpement": "Dans l'ouverture : sors tes cavaliers et tes fous, contrôle le centre, roque.",
    "centre": "Contrôler le centre donne de l'espace et de la mobilité à tes pièces.",
    "refutation": "Avant de jouer, cherche la meilleure réponse de ton adversaire : ses échecs, ses prises, ses menaces.",
    "occasion_manquee": "Avant un coup tranquille, cherche d'abord les coups forts : échecs, prises, promotions.",
}

# Coups en notation française cités par Niran (Cf3, Txg2, exd5, gxh1=D, O-O) : tous doivent venir des faits
COUP = re.compile(r"(?<![\w-])(?:[RDTFC][a-h]?[1-8]?x?[a-h][1-8](?:=[DTFC])?|[a-h]x[a-h][1-8](?:=[DTFC])?"
                  r"|[a-h][18]=[DTFC]|O-O(?:-O)?)(?![\w=-])")
GAINS = {"mat", "menace_mat", "fourchette", "prise", "promotion", "clouage", "echec_decouverte"}

Ask = Callable[[list[dict], dict, int], dict]


def _num(board: chess.Board) -> str:
    return f"{board.fullmove_number}{'.' if board.turn == chess.WHITE else '…'}"


def ouverture_du_coup(board: chess.Board, move: chess.Move):
    """(ouverture, coup de théorie ?) quand la partie est encore dans l'ouverture et dans le livre ; sinon None.
    C'est le livre qui le dit (base Lichess), pas Niran."""
    from moteur.etiquettes import phase
    from ouvertures.livre import livre

    if phase(board) != "ouverture":
        return None
    lv = livre()
    after = board.copy(stack=False)
    after.push(move)
    e = lv.ouverture_position(after) or lv.ouverture_position(board)
    return (e, lv.est_theorie(board, move.uci())) if e else None


def _contexte(board: chess.Board, move: chess.Move, v: Verdict) -> str:
    joue = san_fr(board, move)
    c = f"Les {COULEUR[board.turn]} viennent de jouer {_num(board)}{joue}. Coup joué : {joue}.\n"
    ouv = ouverture_du_coup(board, move)
    if ouv:
        c += (f"Ouverture : {ouv[0].nom}. {joue} " + ("est un coup connu de la théorie." if ouv[1] else
                                                     "sort de la théorie (aucune ligne connue ne le joue).") + "\n")
    c += f"Verdict de Stockfish sur {joue} : {v.libelle}"
    if v.est_le_meilleur:
        c += " (c'est le meilleur coup)."
    else:
        c += (f" (perte de {v.perte:.0f} points de chances de gain).\nMeilleur coup, qui n'a PAS été joué : "
              f"{v.meilleur}")
        c += f", suite prévue : {' '.join(v.ligne)}." if len(v.ligne) > 1 else "."
        c += (f"\nLes faits ci-dessous concernent {joue}, pas {v.meilleur} (sauf « Occasion manquée », qui dit ce "
              f"que {v.meilleur} gagnait ; « Réponse de l'adversaire » décrit la riposte à {joue}).")
    c += {"brillant": "\nBrillant : ce coup sacrifie du matériel, et c'est quand même le meilleur choix.",
          "super": "\nSuper coup : c'était le seul bon coup, les autres perdaient beaucoup de chances de gain.",
          "rate": "\nRaté : la position était gagnante et ce coup laisse passer l'occasion."}.get(v.classe, "")
    return c


def _ordonner(faits: list[Fait], mauvais: bool) -> list[Fait]:
    """Pour un mauvais coup, ce qu'il coûte passe d'abord et on ne garde qu'un fait positif (sinon le petit modèle
    félicite une gaffe pour sa « fourchette ») ; pour un bon coup, ce qu'il apporte d'abord."""
    coute = sorted((f for f in faits if f.effet == "coute"), key=lambda f: -f.poids)
    autres = [f for f in faits if f.effet != "coute"]
    if not mauvais:
        return autres + coute
    if any(f.poids >= 9 or f.type in ("refutation", "occasion_manquee") for f in coute):
        return coute  # mat permis, pièce perdue, riposte gagnante de l'adversaire : rien d'autre ne compte
    return coute + autres[:1] if coute else faits


def _lister(faits: list[Fait], prefixe: str) -> tuple[str, dict[str, Fait]]:
    if not faits:
        faits = [Fait("calme", "neutre", "Coup calme : il ne gagne ni ne perd rien de concret dans l'immédiat.")]
    ids = {f"{prefixe}{i}": f for i, f in enumerate(faits[:MAX_FAITS], 1)}
    effet = {"apporte": "apporte", "coute": "coûte", "neutre": "neutre"}
    return "\n".join(f"{k} [{effet[f.effet]}] {f.texte}" for k, f in ids.items()), ids


def _schema(ids: list[str], n: int) -> dict:
    return {"type": "object", "required": ["resume", "points", "conseil"], "properties": {
        "resume": {"type": "string"},
        "points": {"type": "array", "maxItems": n, "items": {
            "type": "object", "required": ["fait", "explication"],
            "properties": {"fait": {"type": "string", "enum": ids}, "explication": {"type": "string"}}}},
        "conseil": {"type": "string"}}}


def _cases_autorisees(board: chess.Board, move: chess.Move, v: Verdict, faits: list[Fait]) -> set[str]:
    ok = {chess.square_name(move.from_square), chess.square_name(move.to_square)}
    for f in faits:
        ok |= set(f.cases) | set(CASE.findall(f.texte))
    for txt in [v.meilleur or "", *v.ligne]:
        ok |= set(CASE.findall(txt))
    if v.meilleur_uci:
        ok |= {v.meilleur_uci[:2], v.meilleur_uci[2:4]}
    return ok


def _sans_signe(coup: str) -> str:
    return coup.rstrip("+#!?")


def _coups_autorises(board: chess.Board, move: chess.Move, v: Verdict, faits: list[Fait]) -> set[str]:
    """Les seuls coups que Niran peut citer : le coup joué, le meilleur coup, la suite de Stockfish et ceux des
    faits (« Réponse de l'adversaire, Txg2 »)."""
    ok = {san_fr(board, move), v.meilleur or "", *v.ligne}
    for f in faits:
        ok |= set(COUP.findall(f.texte))
    return {_sans_signe(c) for c in ok if c}


def _confond(p: str, joue: str, meilleur: str | None) -> bool:
    """Phrase qui reproche au meilleur coup ce qu'a fait le coup joué (« ton coup g6 est une erreur »)."""
    return bool(meilleur and meilleur != joue and meilleur.lower() in p.lower() and joue.lower() not in p.lower()
                and NEGATIF.search(p))


ROI_ADVERSE = re.compile(r"\broi (adverse|ennemi|de l['’]adversaire|advers)"
                         r"|\b(opponent['’]s|enemy|opposing) king\b"
                         r"|\b(gegnerischen?|feindlichen?) könig|\bkönig des gegners\b"
                         r"|\b(vijandelijke|tegenstanders?['’]?s?) koning|\bkoning van de tegenstander\b"
                         r"|\brey (rival|enemigo|contrario|del rival|del oponente|adversario)\b"
                         r"|\brei (advers[aá]rio|inimigo|do advers[aá]rio|do oponente)\b"
                         r"|\b(вражеск|неприятельск|чуж)\w* корол|\bкорол\w* (соперника|противника)\b"
                         r"|对方的王|对方王|敌方的王|敌方王|对手的王"
                         r"|相手のキング|敵のキング|相手キング|敵キング", re.I)
DANGER_POUR_SOI = {"mat_permis", "abri_roi", "roque_perdu", "cloue_soi"}
ATTAQUE_DU_ROI = {"mat", "echec", "echec_decouverte", "menace_mat"}


def roi_en_danger_chez_soi(faits: list[Fait]) -> bool:
    """Le coup met en danger le roi du JOUEUR (et n'attaque pas le roi adverse) : parler du « roi adverse »
    serait une erreur de point de vue."""
    danger = any(f.effet == "coute" and (f.type in DANGER_POUR_SOI or (f.type == "refutation" and f.motif in
                                                                         ATTAQUE_DU_ROI)) for f in faits)
    return danger and not any(f.effet == "apporte" and f.type in ATTAQUE_DU_ROI for f in faits)


def _nettoyer(texte: str, ok: set[str], mauvais: bool, joue: str = "", meilleur: str | None = None,
              roi_chez_soi: bool = False, coups_ok: set[str] | None = None) -> tuple[str, int]:
    """Retire les phrases qui citent une case ou un coup inconnus, contredisent le verdict, confondent le coup
    joué et le meilleur coup, vouvoient le joueur, ou se trompent de roi. Renvoie (texte, nb retirées)."""
    texte = CASE_MAJ.sub(lambda m: m.group(1).lower() + m.group(2), texte or "")  # « G6 » en début de phrase -> g6
    gardees, retirees = [], 0
    for p in PHRASE.split(texte.strip()):
        if not p:
            continue
        if (set(CASE.findall(p)) - ok or CONTRADICTIONS[mauvais].search(p) or VOUVOIEMENT.search(p)
                or _confond(p, joue, meilleur) or (roi_chez_soi and ROI_ADVERSE.search(p))
                or (coups_ok is not None and {_sans_signe(c) for c in COUP.findall(p)} - coups_ok)):
            retirees += 1
        else:
            gardees.append(p)
    return joindre(gardees), retirees


def _point(fid: str, f: Fait, explication: str) -> dict:
    return {"id": fid, "type": f.type, "effet": f.effet, "fait": f.texte, "explication": explication,
            "cases": f.cases}


def repli(board: chess.Board, move: chess.Move, v: Verdict, mode: str = "coup", note: str = "") -> dict:
    """Explication sans IA, construite à partir des faits et du verdict."""
    faits = faits_du_coup(board, move)
    if v.est_le_meilleur:
        resume = f"{v.libelle} : c'est le coup que Stockfish recommande."
    elif v.perte < 2:
        resume = f"{v.libelle} : presque aussi bon que {v.meilleur}, le choix de Stockfish."
    else:
        resume = f"{v.libelle} : ce coup fait perdre {v.perte:.0f} % de chances de gain. Stockfish préférait {v.meilleur}."
    points = [_point(f"F{i}", f, "") for i, f in enumerate(faits[:3], 1)]
    if mode == "pourquoi" and v.meilleur_uci and not v.est_le_meilleur:
        best = chess.Move.from_uci(v.meilleur_uci)
        fb = faits_du_coup(board, best)
        if fb:
            resume += f" Avec {v.meilleur} : {fb[0].texte[0].lower()}{fb[0].texte[1:]}"
        points += [_point(f"G{i}", f, "") for i, f in enumerate(fb[:2], 1)]
    principal = next((f.type for f in faits if f.type in PRINCIPES), None)
    conseil = PRINCIPES.get(principal, "Avant chaque coup : quelles sont les menaces de l'adversaire, et les miennes ?")
    return {"resume": resume, "points": points, "conseil": conseil, "source": "faits", "note": note, "retirees": 0}


LIBELLE_MOTIF = {
    "motif:piece_laissee_en_prise": "laisser une pièce en prise", "motif:mat_permis": "laisser un mat à l'adversaire",
    "motif:prise_perdante": "faire une prise qui perd du matériel", "motif:abri_du_roi_affaibli": "affaiblir l'abri du roi",
    "motif:roque_perdu": "perdre le droit de roquer", "motif:clouage": "se laisser clouer une pièce",
    "motif:reponse_adverse": "oublier la meilleure réponse de l'adversaire",
    "motif:occasion_manquee": "laisser passer un coup gagnant",
}


@dataclass
class Aide:
    """Ce que le RAG apporte à Niran pour un coup."""
    fiches: list[dict] = field(default_factory=list)   # {id, titre, texte}
    rappel: dict[str, int] = field(default_factory=dict)  # motif -> nombre d'erreurs passées de ce type
    exemple: str = ""                                   # résumé d'une explication notée 👍


def _minuscule(t: str) -> str:
    return t[0].lower() + t[1:] if t else t


_TA_PIECE = re.compile(r"\b(le|la) (pion|cavalier|fou|tour|dame|roi)(?: adverse)?\b")


def _ta(m: re.Match) -> str:
    return ("ton " if m.group(1) == "le" else "ta ") + m.group(2)


def _vu_par_le_joueur(texte: str) -> str:
    """Un fait écrit pour celui qui riposte, réécrit pour le joueur : « l'adversaire », c'est lui ; les pièces
    prises, clouées ou attaquées sont les siennes, la pièce qui attaque reste celle de l'adversaire
    (« la tour en g2 attaque à la fois le pion en h2 et la dame en g5 » → « … ton pion en h2 et ta dame en g5 »)."""
    texte = texte.replace("l'adversaire ne pourra pas tout sauver", "tu ne pourras pas tout sauver")
    texte = texte.replace("sans exposer son roi", "sans exposer ton roi")
    texte = texte.replace("la partie est gagnée", "la partie est perdue pour toi")
    if "attaque à la fois " in texte:
        avant, cibles = texte.split("attaque à la fois ", 1)
        texte = avant + "attaque à la fois " + _TA_PIECE.sub(_ta, cibles)
    return re.sub(r"^(prend|cloue) (le|la) (pion|cavalier|fou|tour|dame|roi)(?: adverse)?",
                  lambda m: f"{m.group(1)} {'ton' if m.group(2) == 'le' else 'ta'} {m.group(3)}", texte)


def faits_stockfish(board: chess.Board, move: chess.Move, v: Verdict,
                    faits_joue: list[Fait] | None = None) -> list[Fait]:
    """Pour une faute, ce que les faits du coup seul ne voient pas — calculé sur les coups de Stockfish :
    - « Réponse de l'adversaire » : ce que gagne la meilleure riposte au coup joué (la réfutation) ;
    - « Occasion manquée » : ce que gagnait le meilleur coup."""
    if v.verdict not in MAUVAIS:
        return []
    if faits_joue is None:
        faits_joue = faits_du_coup(board, move)
    deja = {c for f in faits_joue if f.effet == "coute" for c in f.cases}
    mat_deja = any(f.type == "mat_permis" for f in faits_joue)
    out: list[Fait] = []
    after = board.copy(stack=False)
    after.push(move)
    pv = v.eval_apres.pv if v.eval_apres else []
    if pv and not after.is_game_over():
        rep = chess.Move.from_uci(pv[0])
        if rep in after.legal_moves:
            rsan = san_fr(after, rep)
            cases_rep = [chess.square_name(rep.from_square), chess.square_name(rep.to_square)]
            for f in sorted(faits_du_coup(after, rep), key=lambda f: -f.poids):
                if f.effet != "apporte" or f.type not in GAINS or f.poids < 6:
                    continue
                if (f.type == "mat" and mat_deja) or (f.type == "prise" and set(f.cases) & deja):
                    continue  # déjà dit par les faits du coup joué
                out.append(Fait("refutation", "coute",
                                f"Réponse de l'adversaire, {rsan} : {_vu_par_le_joueur(_minuscule(f.texte))}",
                                sorted(set(f.cases + cases_rep)), f.poids, motif=f.type))
                if len(out) == 2:
                    break
    if v.meilleur_uci and not v.est_le_meilleur:
        best = chess.Move.from_uci(v.meilleur_uci)
        if best in board.legal_moves:
            cases_b = [chess.square_name(best.from_square), chess.square_name(best.to_square)]
            for f in sorted(faits_du_coup(board, best), key=lambda f: -f.poids):
                if f.effet == "apporte" and f.type in GAINS and f.poids >= 7:
                    out.append(Fait("occasion_manquee", "coute", f"Occasion manquée, {v.meilleur} : "
                                    f"{_minuscule(f.texte)}", sorted(set(f.cases + cases_b)), f.poids, motif=f.type))
                    break
    return out


def faits_retenus(board: chess.Board, move: chess.Move, v: Verdict) -> list[Fait]:
    """Les faits vraiment transmis à Niran (pour une gaffe : seulement ce qu'elle coûte), avec, pour une faute,
    la riposte de l'adversaire et l'occasion manquée calculées par Stockfish."""
    faits = faits_du_coup(board, move)
    return _ordonner(faits + faits_stockfish(board, move, v, faits), v.verdict in MAUVAIS)


def requete_rag(board: chess.Board, move: chess.Move, v: Verdict) -> tuple[str, dict[str, float]]:
    """Texte et étiquettes pondérées pour chercher les fiches utiles à CE coup.
    Le poids d'une étiquette vient de l'importance du fait qui l'a produite (un mat permis avant le centre)."""
    from moteur.etiquettes import etiquettes_position, motifs_du_fait

    faits = faits_retenus(board, move, v)
    poids: dict[str, float] = {}
    for f in faits:
        for tag in motifs_du_fait(f):
            poids[tag] = max(poids.get(tag, 0.0), f.poids / 10)
    after = board.copy(stack=False)
    after.push(move)
    for t in etiquettes_position(after):
        if t.startswith("trait:"):
            continue
        poids.setdefault(t, 0.3 if t.startswith("motif:") else 0.4)
    from ouvertures.livre import etiquette
    ouv = ouverture_du_coup(board, move)
    if ouv:  # les idées de l'ouverture jouée (fiches « ouverture:… »)
        poids[etiquette(ouv[0].famille_en)] = 0.6
    texte = f"{v.libelle}. " + " ".join(f.texte for f in faits) + (f" {ouv[0].famille}." if ouv else "")
    return texte, poids


def _bloc_aide(aide: Aide | None) -> str:
    if not aide:
        return ""
    out = ""
    if aide.fiches:
        out += AIDE_FICHES.format(fiches="\n".join(f"[{f['titre']}] {f['texte'][:600]}" for f in aide.fiches))
    if aide.rappel:
        motifs = [f"{LIBELLE_MOTIF.get(m, m.split(':')[1])} ({n} fois déjà)" for m, n in aide.rappel.items()]
        out += AIDE_RAPPEL.format(rappel="il lui est déjà arrivé de " + ", ".join(motifs))
    if aide.exemple:
        out += AIDE_EXEMPLE.format(exemple=aide.exemple[:400])
    return out


def messages_dans_la_langue(messages: list[dict], langue: str) -> list[dict]:
    """Dans une autre langue : les coups de la consigne passent en notation anglaise (celle que Niran connaît le
    mieux, quelle que soit la langue) et Niran reçoit la consigne de langue."""
    if langue not in LANGUES_NIRAN:
        return messages
    nom, tu = LANGUES_NIRAN[langue]
    out = [{**m, "content": coups_en_anglais(m["content"])} for m in messages]
    out[0] = {**out[0], "content": out[0]["content"].replace("Tu réponds en français",
                                                                 f"Tu réponds en {nom.lower().replace('brésil', 'Brésil')}")
              + EN_LANGUE.format(langue=nom, tu=tu)}
    return out


def reponse_en_francais(texte, langue: str) -> str:
    """Les coups d'une réponse dans une autre langue, remis en notation française : les garde-fous (coups
    autorisés) et tout le reste du programme travaillent en notation française ; la page les affiche dans la
    langue choisie."""
    return coups_lus(str(texte or ""), langue)


def expliquer(board: chess.Board, move: chess.Move, v: Verdict, niveau: str, ask: Ask, mode: str = "coup",
              aide: Aide | None = None, langue: str = "fr") -> dict:
    """Explication de Niran (mode « coup ») ou comparaison avec le meilleur coup (mode « pourquoi »).
    aide : fiches, rappel des erreurs passées et exemple apprécié, trouvés par le RAG. langue : une des
    langues de l'application (la réponse de Niran ; les faits et le repli restent en français, traduits par la page)."""
    mauvais = v.verdict in MAUVAIS
    faits = faits_retenus(board, move, v)
    if mode == "pourquoi":  # le meilleur coup a ses propres faits (G…) : pas de doublon
        faits = [f for f in faits if f.type != "occasion_manquee"]
    liste, ids = _lister(faits, "F")
    contexte = _contexte(board, move, v)
    tous = list(faits)
    n = 3 if niveau == "debutant" else 4
    bloc = _bloc_aide(aide)
    if mode == "pourquoi" and v.meilleur_uci and not v.est_le_meilleur:
        best = chess.Move.from_uci(v.meilleur_uci)
        fb = _ordonner(faits_du_coup(board, best), False)
        tous += fb
        liste_b, ids_b = _lister(fb, "G")
        ids = {**ids, **ids_b}
        consigne = POURQUOI.format(contexte=contexte, faits=liste, faits_meilleur=liste_b, meilleur=v.meilleur,
                                   joue=san_fr(board, move), n=n, aide=bloc)
    else:
        consigne = EXPLIQUER.format(contexte=contexte, faits=liste, n=n, aide=bloc)
    messages = [{"role": "system", "content": PERSONA + "\n\n" + NIVEAU.get(niveau, NIVEAU["debutant"])},
                {"role": "user", "content": consigne}]
    rep = ask(messages_dans_la_langue(messages, langue), _schema(list(ids), n), 700)
    rep = {"resume": reponse_en_francais(rep.get("resume"), langue),
           "conseil": reponse_en_francais(rep.get("conseil"), langue),
           "points": [{**p, "explication": reponse_en_francais(p.get("explication"), langue)}
                      for p in (rep.get("points") or []) if isinstance(p, dict)]}

    ok = _cases_autorisees(board, move, v, tous)
    joue = san_fr(board, move)
    surveille = v.meilleur if mode == "coup" else None  # en comparaison, parler du meilleur coup est normal
    chez_soi = roi_en_danger_chez_soi(faits)
    coups_ok = _coups_autorises(board, move, v, tous)
    resume, r1 = _nettoyer(str(rep.get("resume", "")), ok, mauvais, joue, surveille, chez_soi, coups_ok)
    conseil, r2 = _nettoyer(str(rep.get("conseil", "")), ok, mauvais, joue, surveille, chez_soi, coups_ok)
    retirees = r1 + r2
    points, vus = [], set()
    for p in rep.get("points") or []:
        fid = p.get("fait")
        if fid not in ids or fid in vus:
            continue
        vus.add(fid)
        # un fait G, ou une « occasion manquée », parle justement du meilleur coup
        cible = None if fid.startswith("G") or ids[fid].type == "occasion_manquee" else surveille
        expl, r = _nettoyer(str(p.get("explication", "")), ok, mauvais, joue, cible,
                            chez_soi and fid.startswith("F"), coups_ok)
        retirees += r
        points.append(_point(fid, ids[fid], expl))
    if not resume or not conseil:  # tout a été retiré : on garde le texte sûr, tiré des faits
        sur = repli(board, move, v, mode)
        resume, conseil = resume or sur["resume"], conseil or sur["conseil"]
    if mode == "coup" and v.meilleur and not v.est_le_meilleur and v.meilleur not in resume:
        # le joueur doit toujours savoir quoi jouer à la place
        resume += (f" Le meilleur coup était {v.meilleur}." if mauvais
                   else f" Stockfish préférait de peu {v.meilleur}.")
    return {"resume": resume, "points": points, "conseil": conseil, "source": "niran", "note": "",
            "retirees": retirees,
            "fiches": [{"id": f["id"], "titre": f["titre"]} for f in (aide.fiches if aide else [])],
            "rappel": aide.rappel if aide else {}}
