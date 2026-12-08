"""
Noms d'ouvertures en français. La base Lichess est en anglais : « Sicilian Defense: Najdorf Variation » devient
« Défense sicilienne : variante Najdorf ». Les grandes familles ont leur nom français consacré ; le reste est
traduit par règles (le nom principal d'abord, puis les noms propres, puis les adjectifs accordés).
Ce qui n'est pas connu (noms propres surtout) reste tel quel.
"""

from __future__ import annotations

import re

FAMILLES = {
    "Sicilian Defense": "Défense sicilienne", "French Defense": "Défense française",
    "Caro-Kann Defense": "Défense Caro-Kann", "Scandinavian Defense": "Défense scandinave",
    "Alekhine Defense": "Défense Alekhine", "Pirc Defense": "Défense Pirc", "Modern Defense": "Défense moderne",
    "Robatsch Defense": "Défense Robatsch", "Italian Game": "Partie italienne", "Ruy Lopez": "Partie espagnole",
    "Scotch Game": "Partie écossaise", "Four Knights Game": "Partie des quatre cavaliers",
    "Three Knights Opening": "Partie des trois cavaliers", "Petrov's Defense": "Défense Petrov",
    "Philidor Defense": "Défense Philidor", "King's Gambit": "Gambit du roi", "Vienna Game": "Partie viennoise",
    "Vienna Gambit, with Max Lange Defense": "Gambit viennois, avec la défense Max Lange",
    "Bishop's Opening": "Ouverture du fou", "Center Game": "Partie du centre", "Danish Gambit": "Gambit danois",
    "Ponziani Opening": "Partie Ponziani", "King's Pawn Game": "Partie du pion roi",
    "King's Pawn Opening": "Ouverture du pion roi", "King's Knight Opening": "Ouverture du cavalier roi",
    "Queen's Pawn Game": "Partie du pion dame", "Queen's Gambit": "Gambit dame", "Slav Defense": "Défense slave",
    "Semi-Slav Defense": "Défense semi-slave", "Nimzo-Indian Defense": "Défense nimzo-indienne",
    "Queen's Indian Defense": "Défense ouest-indienne", "Queen's Indian Accelerated": "Ouest-indienne accélérée",
    "Pseudo Queen's Indian Defense": "Pseudo-défense ouest-indienne", "King's Indian Defense": "Défense est-indienne",
    "King's Indian Attack": "Attaque est-indienne", "Grünfeld Defense": "Défense Grünfeld",
    "Neo-Grünfeld Defense": "Défense néo-Grünfeld", "Benoni Defense": "Défense Benoni", "Benko Gambit": "Gambit Benko",
    "Dutch Defense": "Défense hollandaise", "Catalan Opening": "Ouverture catalane",
    "Bogo-Indian Defense": "Défense bogo-indienne", "Old Indian Defense": "Défense vieille-indienne",
    "Indian Defense": "Défense indienne", "East Indian Defense": "Défense est-indienne (ordre de coups)",
    "Slav Indian": "Slave-indienne", "English Opening": "Ouverture anglaise", "English Defense": "Défense anglaise",
    "English Orangutan": "Orang-outan anglais", "Réti Opening": "Ouverture Réti", "Zukertort Opening": "Ouverture Zukertort",
    "Zukertort Defense": "Défense Zukertort", "London System": "Système de Londres", "Colle System": "Système Colle",
    "Torre Attack": "Attaque Torre", "Trompowsky Attack": "Attaque Trompowsky", "Bird Opening": "Ouverture Bird",
    "Nimzo-Larsen Attack": "Attaque Nimzo-Larsen", "Polish Opening": "Ouverture polonaise",
    "Polish Defense": "Défense polonaise", "Grob Opening": "Ouverture Grob", "Hungarian Opening": "Ouverture hongroise",
    "Blackmar-Diemer Gambit": "Gambit Blackmar-Diemer", "Englund Gambit": "Gambit Englund",
    "Latvian Gambit": "Gambit letton", "Elephant Gambit": "Gambit de l'éléphant", "Tarrasch Defense": "Défense Tarrasch",
    "Czech Defense": "Défense tchèque", "Owen Defense": "Défense Owen", "Nimzowitsch Defense": "Défense Nimzowitsch",
    "Hippopotamus Defense": "Défense hippopotame", "Richter-Veresov Attack": "Attaque Richter-Veressov",
    "Mexican Defense": "Défense mexicaine", "Australian Defense": "Défense australienne",
    "Portuguese Opening": "Ouverture portugaise", "Valencia Opening": "Ouverture de Valence",
    "Saragossa Opening": "Ouverture de Saragosse", "Dresden Opening": "Ouverture de Dresde",
    "Irish Gambit": "Gambit irlandais", "Basque Opening": "Ouverture basque", "Rat Defense": "Défense du rat",
    "Lion Defense": "Défense du lion", "Kangaroo Defense": "Défense kangourou",
    "St. George Defense": "Défense Saint-Georges", "Amsterdam Attack": "Attaque d'Amsterdam",
    "Vulture Defense": "Défense du vautour", "Blumenfeld Countergambit": "Contre-gambit Blumenfeld",
    "Rapport-Jobava System": "Système Rapport-Jobava", "Yusupov-Rubinstein System": "Système Youssoupov-Rubinstein",
    "Marienbad System": "Système de Marienbad", "Rubinstein Opening": "Ouverture Rubinstein",
    "Bongcloud Attack": "Attaque Bongcloud", "Queen's Pawn, Mengarini Attack": "Pion dame, attaque Mengarini",
    "Anderssen's Opening": "Ouverture Anderssen", "Formation": "Formation",
    "Pterodactyl Defense": "Défense ptérodactyle", "Lasker Simul Special": "Spéciale Lasker en simultanée",
    "Global Opening": "Ouverture globale", "Amazon Attack": "Attaque amazone", "Canard Opening": "Ouverture du canard",
    "Lemming Defense": "Défense lemming", "Fried Fox Defense": "Défense du renard frit",
    "Sodium Attack": "Attaque sodium", "Zaire Defense": "Défense zaïroise", "Paleface Attack": "Attaque Visage-Pâle",
    "Creepy Crawly Formation": "Formation rampante (Creepy Crawly)",
}

# un coup cité dans un nom (« with Bf5 », « Bb4+ Line ») : lettres des pièces en français
_PIECES = {"N": "C", "B": "F", "R": "T", "Q": "D", "K": "R"}
_COUP_SAN = re.compile(r"\b([NBRQK])([a-h]?[1-8]?x?[a-h][1-8][+#]?)")


def _coups_fr(t: str) -> str:
    return _COUP_SAN.sub(lambda m: _PIECES[m.group(1)] + m.group(2), t)

# nom principal anglais -> (nom français, genre)
NOMS = {"Variation": ("variante", "f"), "Attack": ("attaque", "f"), "Defense": ("défense", "f"),
        "Gambit": ("gambit", "m"), "Countergambit": ("contre-gambit", "m"), "System": ("système", "m"),
        "Line": ("ligne", "f"), "Opening": ("ouverture", "f"), "Game": ("partie", "f"),
        "Formation": ("formation", "f"), "Trap": ("piège", "m"), "Counterattack": ("contre-attaque", "f"),
        "Setup": ("dispositif", "m"), "Structure": ("structure", "f"), "Invitation": ("invitation", "f")}

# adjectif anglais -> (masculin, féminin) ; compléments (« d'échange ») : même forme
ADJECTIFS = {
    "Classical": ("classique", "classique"), "Modern": ("moderne", "moderne"), "Closed": ("fermé", "fermée"),
    "Open": ("ouvert", "ouverte"), "Old": ("ancien", "ancienne"), "Accelerated": ("accéléré", "accélérée"),
    "Delayed": ("différé", "différée"), "Deferred": ("différé", "différée"), "Reversed": ("inversé", "inversée"),
    "Symmetrical": ("symétrique", "symétrique"), "Normal": ("normal", "normale"), "Main": ("principal", "principale"),
    "Orthodox": ("orthodoxe", "orthodoxe"), "Quiet": ("calme", "calme"), "Positional": ("positionnel", "positionnelle"),
    "Central": ("central", "centrale"), "Traditional": ("traditionnel", "traditionnelle"),
    "Exchange": ("d'échange", "d'échange"), "Advance": ("d'avance", "d'avance"), "Fianchetto": ("du fianchetto",
                                                                                            "du fianchetto"),
    "Spanish": ("espagnol", "espagnole"), "English": ("anglais", "anglaise"), "Russian": ("russe", "russe"),
    "Austrian": ("autrichien", "autrichienne"), "Hungarian": ("hongrois", "hongroise"),
    "Yugoslav": ("yougoslave", "yougoslave"), "Double": ("double", "double"), "Wing": ("de l'aile", "de l'aile"),
    "Retreat": ("de retraite", "de retraite"), "Counter": ("contre", "contre"), "Declined": ("refusé", "refusée"),
    "Accepted": ("accepté", "acceptée"), "Improved": ("amélioré", "améliorée"), "Fork": ("de la fourchette",
                                                                                         "de la fourchette"),
    "Pawn": ("du pion", "du pion"), "Knight": ("du cavalier", "du cavalier"), "Bishop": ("du fou", "du fou"),
    "Queen": ("de la dame", "de la dame"), "King": ("du roi", "du roi"), "Rook": ("de la tour", "de la tour"),
    "Indian": ("indien", "indienne"), "Dragon": ("du dragon", "du dragon"), "Berlin": ("berlinois", "berlinoise"),
    "Hedgehog": ("hérisson", "hérisson"), "Stonewall": ("Stonewall", "Stonewall"), "Anti": ("anti", "anti"),
    "Sharp": ("tranchant", "tranchante"), "Early": ("précoce", "précoce"), "Rare": ("rare", "rare"),
    "Sicilian": ("sicilien", "sicilienne"), "Dutch": ("hollandais", "hollandaise"), "French": ("français", "française"),
    "Pin": ("du clouage", "du clouage"), "Center": ("du centre", "du centre"),
    "Anglo-Indian": ("anglo-indien", "anglo-indienne"), "Anglo-Slav": ("anglo-slave", "anglo-slave"),
    "Anglo-Dutch": ("anglo-hollandais", "anglo-hollandaise"),
    "Franco-Sicilian": ("franco-sicilien", "franco-sicilienne"),
}
GROUPES = {"King's Indian": "est-indienne", "Queen's Indian": "ouest-indienne", "Queen's Gambit": "du gambit dame",
           "King's Gambit": "du gambit du roi", "Big Center": "du grand centre", "Small Center": "du petit centre",
           "Four Pawns": "des quatre pions", "Three Pawns": "des trois pions", "Two Pawns": "des deux pions",
           "Two Knights": "des deux cavaliers", "Three Knights": "des trois cavaliers",
           "Four Knights": "des quatre cavaliers", "Main Line": "ligne principale", "Mainline": "ligne principale",
           "Bishop's": "du fou", "King's": "du roi", "Queen's": "de la dame", "Knight's": "du cavalier"}


def _majuscule(t: str) -> str:
    return t[0].upper() + t[1:] if t else t


def _phrase(p: str) -> str:
    """« Accelerated Panov Attack » -> « attaque Panov accélérée » ; « with e6 » -> « avec e6 »."""
    p = p.strip()
    if p.startswith("with "):
        return "avec " + p[5:]
    if p in GROUPES:
        return GROUPES[p]
    for en, fr in GROUPES.items():
        p = re.sub(rf"\b{re.escape(en)}\b", "§" + fr.replace(" ", "_"), p)
    mots = p.split()
    if not mots:
        return p
    if len(mots) >= 3 and mots[-1] in NOMS and mots[-2] in NOMS:
        # « Bradford Attack Variation » -> « variante de l'attaque Bradford »
        tete, interieur = NOMS[mots[-1]][0], _phrase(" ".join(mots[:-1]))
        genre = NOMS[mots[-2]][1]
        article = "de l'" if interieur[0] in "aeiouhéè" else "du " if genre == "m" else "de la "
        return f"{tete} {article}{interieur}"
    tete = None
    if mots[-1] in NOMS:
        tete = NOMS[mots.pop()]
    elif len(mots) >= 2 and mots[-1] in ADJECTIFS and mots[-2] in NOMS:  # « Morphy Defense Deferred »
        fin = mots.pop()
        tete = NOMS[mots.pop()]
        mots.append(fin)
    genre = tete[1] if tete else "f"
    propres, complements, adjectifs = [], [], []
    for m in mots:
        if m.startswith("§"):
            complements.append(m[1:].replace("_", " "))
        elif m in ADJECTIFS:
            mot = ADJECTIFS[m][0 if genre == "m" else 1]
            (complements if mot.startswith(("d'", "du ", "de ", "des ")) else adjectifs).append(mot)
        else:
            propres.append(m)
    # « variante d'échange différée », « attaque Panov accélérée », « ouverture du fou moderne »
    if tete is None:
        adjectifs.reverse()  # sans nom principal : « Reversed French » -> « française inversée »
    morceaux = ([tete[0]] if tete else []) + propres + complements + adjectifs
    return " ".join(morceaux)


def traduire_famille(famille: str) -> str:
    return _coups_fr(_traduire_famille(famille))


def _traduire_famille(famille: str) -> str:
    if famille in FAMILLES:
        return FAMILLES[famille]
    for suffixe, (m, f) in (("Accepted", ("accepté", "acceptée")), ("Declined", ("refusé", "refusée"))):
        if famille.endswith(" " + suffixe):
            base = _traduire_famille(famille[: -len(suffixe) - 1])
            feminin = base.split()[0].lower() in ("défense", "partie", "ouverture", "attaque")
            return f"{base} {f if feminin else m}"
    if ", " in famille:
        tete, reste = famille.split(", ", 1)
        return _traduire_famille(tete) + ", " + ", ".join(_phrase(x) for x in reste.split(", "))
    return _majuscule(_phrase(famille))


def traduire(nom: str) -> str:
    """Nom complet : « Famille: variante, sous-variante » -> « Famille : variante, sous-variante »."""
    if ": " not in nom:
        return traduire_famille(nom)
    famille, reste = nom.split(": ", 1)
    return traduire_famille(famille) + " : " + _coups_fr(", ".join(_phrase(x) for x in reste.split(", ")))
