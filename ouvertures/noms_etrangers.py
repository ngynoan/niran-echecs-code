"""
Noms d'ouvertures en allemand et en néerlandais, tirés des noms anglais du livre Lichess (« Sicilian Defense: Najdorf
Variation » -> « Sizilianische Verteidigung: Najdorf-Variante » / « Siciliaanse verdediging: Najdorf-variant »).

Les grandes familles ont leur nom consacré ; le reste suit les règles de chaque langue :
- le nom principal (Defense, Gambit, Variation…) avec son genre ;
- les adjectifs (Classical, Closed…) accordés devant lui ;
- les mots qui forment un nom composé (Exchange Variation -> Abtauschvariante / ruilvariant) ;
- les noms propres reliés par un trait d'union (Najdorf-Variante) ;
- les coups cités (« with Bd3 ») dans la notation de la langue.
Ce qui n'est pas connu (noms propres surtout) reste tel quel.
"""

from __future__ import annotations

import re

from moteur.notation import convertir_coups

LANGUES = ("de", "nl")

# Familles au nom consacré : anglais -> (allemand, néerlandais)
FAMILLES = {
    "Ruy Lopez": ("Spanische Partie", "Spaanse partij"),
    "Petrov's Defense": ("Russische Verteidigung", "Russische verdediging"),
    "Center Game": ("Mittelgambit", "Middengambiet"),
    "Center Game Accepted": ("Angenommenes Mittelgambit", "Aangenomen middengambiet"),
    "Bishop's Opening": ("Läuferspiel", "Loperspel"),
    "King's Pawn Game": ("Königsbauernspiel", "Koningspionspel"),
    "King's Pawn Opening": ("Königsbauernspiel", "Koningspionopening"),
    "Queen's Pawn Game": ("Damenbauernspiel", "Damepionspel"),
    "Queen's Pawn": ("Damenbauer", "Damepion"),
    "King's Knight Opening": ("Königsspringerspiel", "Koningspaardopening"),
    "Vienna Game": ("Wiener Partie", "Weense partij"),
    "Vienna Gambit, with Max Lange Defense": ("Wiener Gambit, mit Max-Lange-Verteidigung",
                                              "Weens gambiet, met Max-Lange-verdediging"),
    "London System": ("Londoner System", "Londen-systeem"),
    "Danish Gambit": ("Nordisches Gambit", "Deens gambiet"),
    "Danish Gambit Accepted": ("Angenommenes Nordisches Gambit", "Aangenomen Deens gambiet"),
    "Danish Gambit Declined": ("Abgelehntes Nordisches Gambit", "Geweigerd Deens gambiet"),
    "Elephant Gambit": ("Elefantengambit", "Olifantsgambiet"),
    "Four Knights Game": ("Vierspringerspiel", "Vierpaardenspel"),
    "Three Knights Opening": ("Dreispringerspiel", "Driepaardenspel"),
    "Hippopotamus Defense": ("Hippopotamus-Verteidigung", "Nijlpaardverdediging"),
    "Kangaroo Defense": ("Känguru-Verteidigung", "Kangoeroeverdediging"),
    "Rat Defense": ("Ratten-Verteidigung", "Rattenverdediging"),
    "Lion Defense": ("Löwen-Verteidigung", "Leeuwenverdediging"),
    "Vulture Defense": ("Geier-Verteidigung", "Gierverdediging"),
    "St. George Defense": ("St.-Georgs-Verteidigung", "Sint-Jorisverdediging"),
    "Amazon Attack": ("Amazonen-Angriff", "Amazone-aanval"),
    "Fried Fox Defense": ("Gebratener-Fuchs-Verteidigung", "Gebakken-vosverdediging"),
    "Creepy Crawly Formation": ("Creepy-Crawly-Aufstellung", "Creepy-Crawly-opstelling"),
    "Lasker Simul Special": ("Lasker-Simultan-Spezial", "Lasker-simultaanspecial"),
    "Formation": ("Aufstellung", "Opstelling"),
    "English Orangutan": ("Orang-Utan-Eröffnung", "Orang-oetanopening"),
}

# Noms principaux : anglais -> (allemand, genre), (néerlandais, genre)
NOMS = {
    "Defense": (("Verteidigung", "f"), ("verdediging", "de")),
    "Opening": (("Eröffnung", "f"), ("opening", "de")),
    "Game": (("Partie", "f"), ("partij", "de")),
    "Gambit": (("Gambit", "n"), ("gambiet", "het")),
    "Countergambit": (("Gegengambit", "n"), ("tegengambiet", "het")),
    "Attack": (("Angriff", "m"), ("aanval", "de")),
    "System": (("System", "n"), ("systeem", "het")),
    "Variation": (("Variante", "f"), ("variant", "de")),
    "Line": (("Linie", "f"), ("lijn", "de")),
    "Formation": (("Aufstellung", "f"), ("opstelling", "de")),
    "Setup": (("Aufbau", "m"), ("opstelling", "de")),
    "Trap": (("Falle", "f"), ("val", "de")),
    "Counterattack": (("Gegenangriff", "m"), ("tegenaanval", "de")),
    "Sacrifice": (("Opfer", "n"), ("offer", "het")),
    "Refutation": (("Widerlegung", "f"), ("weerlegging", "de")),
    "Structure": (("Struktur", "f"), ("structuur", "de")),
    "Plan": (("Plan", "m"), ("plan", "het")),
    "Approach": (("Aufbau", "m"), ("opzet", "de")),
}

# Adjectifs : anglais -> (radical allemand, néerlandais devant un mot « de », devant un mot « het »)
ADJECTIFS = {
    "Sicilian": ("Sizilianisch", "Siciliaanse", "Siciliaans"), "French": ("Französisch", "Franse", "Frans"),
    "Scandinavian": ("Skandinavisch", "Scandinavische", "Scandinavisch"),
    "Italian": ("Italienisch", "Italiaanse", "Italiaans"), "Spanish": ("Spanisch", "Spaanse", "Spaans"),
    "Scotch": ("Schottisch", "Schotse", "Schots"), "Dutch": ("Holländisch", "Hollandse", "Hollands"),
    "English": ("Englisch", "Engelse", "Engels"), "Catalan": ("Katalanisch", "Catalaanse", "Catalaans"),
    "Polish": ("Polnisch", "Poolse", "Pools"), "Hungarian": ("Ungarisch", "Hongaarse", "Hongaars"),
    "Portuguese": ("Portugiesisch", "Portugese", "Portugees"), "Czech": ("Tschechisch", "Tsjechische", "Tsjechisch"),
    "Mexican": ("Mexikanisch", "Mexicaanse", "Mexicaans"), "Australian": ("Australisch", "Australische", "Australisch"),
    "Latvian": ("Lettisch", "Letse", "Lets"), "Irish": ("Irisch", "Ierse", "Iers"), "Basque": ("Baskisch", "Baskische", "Baskisch"),
    "Russian": ("Russisch", "Russische", "Russisch"), "Indian": ("Indisch", "Indische", "Indisch"),
    "Slav": ("Slawisch", "Slavische", "Slavisch"), "Semi-Slav": ("Halbslawisch", "Half-Slavische", "Half-Slavisch"),
    "Austrian": ("Österreichisch", "Oostenrijkse", "Oostenrijks"), "Yugoslav": ("Jugoslawisch", "Joegoslavische", "Joegoslavisch"),
    "Swedish": ("Schwedisch", "Zweedse", "Zweeds"), "Norwegian": ("Norwegisch", "Noorse", "Noors"),
    "Greek": ("Griechisch", "Griekse", "Grieks"),
    "Moscow": ("Moskauer", "Moskouse", "Moskous"), "Berlin": ("Berliner", "Berlijnse", "Berlijns"),
    "Vienna": ("Wiener", "Weense", "Weens"), "Paris": ("Pariser", "Parijse", "Parijs"),
    "Modern": ("Modern", "moderne", "modern"), "Classical": ("Klassisch", "klassieke", "klassiek"),
    "Closed": ("Geschlossen", "gesloten", "gesloten"), "Open": ("Offen", "open", "open"),
    "Normal": ("Normal", "normale", "normaal"), "Symmetrical": ("Symmetrisch", "symmetrische", "symmetrisch"),
    "Orthodox": ("Orthodox", "orthodoxe", "orthodox"), "Accelerated": ("Beschleunigt", "versnelde", "versneld"),
    "Old": ("Alt", "oude", "oud"), "Delayed": ("Verzögert", "uitgestelde", "uitgesteld"),
    "Improved": ("Verbessert", "verbeterde", "verbeterd"), "Reversed": ("Umgekehrt", "omgekeerde", "omgekeerd"),
    "Accepted": ("Angenommen", "aangenomen", "aangenomen"), "Declined": ("Abgelehnt", "geweigerde", "geweigerd"),
    "Refused": ("Abgelehnt", "geweigerde", "geweigerd"), "Quiet": ("Ruhig", "rustige", "rustig"),
    "Hyperaccelerated": ("Hyperbeschleunigt", "hyperversnelde", "hyperversneld"),
    "Little": ("Klein", "kleine", "klein"), "Great": ("Groß", "grote", "groot"), "Small": ("Klein", "kleine", "klein"),
    "London": ("Londoner", "Londense", "Londens"), "Neo": ("Neo", "neo", "neo"), "Pseudo": ("Pseudo", "pseudo", "pseudo"),
    "East": ("Ost", "Oost", "Oost"), "West": ("West", "West", "West"),
    "Eastern": ("Östlich", "oostelijke", "oostelijk"), "Western": ("Westlich", "westelijke", "westelijk"),
    "Traditional": ("Traditionell", "traditionele", "traditioneel"),
    "Compromised": ("Kompromittiert", "gecompromitteerde", "gecompromitteerd"),
    "Original": ("Original", "originele", "origineel"), "Fianchettoed": ("Fianchettiert", "gefianchetteerde",
                                                                          "gefianchetteerd"),
    "Wild": ("Wild", "wilde", "wild"), "Short": ("Kurz", "korte", "kort"), "Long": ("Lang", "lange", "lang"),
}
POSTPOSES = {"Accepted", "Declined", "Refused", "Reversed"}  # « Queen's Gambit Accepted » : l'adjectif passe devant

# Mots qui forment un nom composé avec le mot suivant (anglais -> allemand, néerlandais)
COMPOSES = {
    "Exchange": ("Abtausch", "ruil"), "Advance": ("Vorstoß", "opmars"), "Main": ("Haupt", "hoofd"),
    "Two Knights": ("Zweispringer", "tweepaarden"), "Four Knights": ("Vierspringer", "vierpaarden"),
    "Three Knights": ("Dreispringer", "driepaarden"), "King's": ("Königs", "konings"), "Queen's": ("Damen", "dame"),
    "Dragon": ("Drachen", "draken"), "Fianchetto": ("Fianchetto", "fianchetto"), "Rook": ("Turm", "toren"),
    "Bishop's": ("Läufer", "loper"), "Knight's": ("Springer", "paard"), "Pawn": ("Bauern", "pion"),
    "Center": ("Zentrums", "centrum"), "Counter": ("Gegen", "tegen"),
    "Wing": ("Flügel", "vleugel"), "Queenside": ("Damenflügel", "damevleugel"), "Kingside": ("Königsflügel", "koningsvleugel"),
    "Minority": ("Minoritäts", "minderheids"), "Stonewall": ("Stonewall", "stonewall"), "Hedgehog": ("Igel", "egel"),
    "Double": ("Doppel", "dubbel"), "Development": ("Entwicklungs", "ontwikkelings"),
    "Correspondence": ("Fernschach", "correspondentie"), "Knight": ("Springer", "paard"), "Bishop": ("Läufer", "loper"),
    "Queen": ("Damen", "dame"), "King": ("Königs", "konings"), "Pawns": ("Bauern", "pionnen"),
}
MOTS = {"with": ("mit", "met"), "and": ("und", "en"), "Anti": ("Anti", "Anti"), "Gambit": ("Gambit", "gambiet")}

_MOT = re.compile(r"[A-Za-zÀ-ÿ0-9.+#=]+(?:[-'’][A-Za-zÀ-ÿ0-9]+)*")


def _accorder(adj: str, genre: str, langue: str) -> str:
    de, nl_de, nl_het = ADJECTIFS[adj]
    if langue == "de":
        if de.endswith("er") and de[0].isupper() and adj in ("Moscow", "Berlin", "Vienna", "Paris", "London"):
            return de  # « Berliner » : invariable
        return de + {"f": "e", "m": "er", "n": "es"}[genre]
    return nl_de if genre == "de" else nl_het


def _segment(texte: str, langue: str) -> str:
    """Un morceau de nom (« Najdorf Variation », « Classical Variation », « with Bd3 »)."""
    i = 0 if langue == "de" else 1
    indien = _indien(texte, langue)
    if indien:
        return indien
    mots = _MOT.findall(texte)
    if not mots:
        return texte
    # mots composés de deux mots (Two Knights, Hanging Pawns) : regroupés
    groupes, k = [], 0
    while k < len(mots):
        deux = " ".join(mots[k:k + 2])
        if deux in COMPOSES:
            groupes.append(deux)
            k += 2
        else:
            groupes.append(mots[k])
            k += 1
    # « Gambit Accepted » : l'adjectif postposé passe devant
    if len(groupes) >= 2 and groupes[-1] in POSTPOSES:
        groupes = [groupes[-1]] + groupes[:-1]
    tete = next((g for g in reversed(groupes) if g in NOMS), None)
    if tete is None:  # pas de nom principal (« Closed », « with Bd3 ») : mot à mot
        out = []
        for g in groupes:
            if g in MOTS:
                out.append(MOTS[g][i])
            elif g in ADJECTIFS:
                out.append(ADJECTIFS[g][0].lower() if langue == "de" else ADJECTIFS[g][2])
            elif g in COMPOSES:
                out.append(COMPOSES[g][i])
            else:
                out.append(convertir_coups(g, "en", langue))
        out = " ".join(out)
        return out if groupes[0] in MOTS else out[:1].upper() + out[1:]  # « mit Ld3 », « Geschlossen »
    pos = len(groupes) - 1 - groupes[::-1].index(tete)
    nom, genre = NOMS[tete][i]
    avant, apres = groupes[:pos], groupes[pos + 1:]
    adjectifs, compose, propres = [], "", []
    for g in avant:
        if g in ADJECTIFS:
            adjectifs.append(_accorder(g, genre, langue))
        elif g in COMPOSES:
            compose += COMPOSES[g][i]
        elif g in MOTS:
            propres.append(MOTS[g][i])
        else:
            propres.append(convertir_coups(g.replace("'s", "").replace("’s", ""), "en", langue))
    tete_txt = nom
    if compose:  # « Abtausch » + « Variante » -> « Abtauschvariante »
        tete_txt = compose + (nom.lower() if langue == "de" else nom)
    if propres:  # noms propres : « Najdorf-Variante », « Max-Lange-Angriff »
        tete_txt = "-".join(propres) + "-" + tete_txt
    out = " ".join([*adjectifs, tete_txt] + [convertir_coups(g, "en", langue) for g in apres])
    return out[:1].upper() + out[1:]


# « X Indian » : préfixe anglais -> (allemand, néerlandais)
_INDIENS = {"King's": ("Königs", "Konings"), "Queen's": ("Damen", "Dame-"), "Nimzo": ("Nimzo", "Nimzo-"),
            "Bogo": ("Bogo", "Bogo-"), "Anglo": ("Anglo", "Anglo-"), "Old": ("Alt", "Oud-"), "East": ("Ost", "Oost-"),
            "Slav": ("Slawisch-", "Slavisch-"), "Pseudo Queen's": ("Pseudo-Damen", "Pseudo-Dame-"),
            "Neo": ("Neo", "Neo-")}
_INDIEN = re.compile(rf"({'|'.join(sorted(_INDIENS, key=len, reverse=True))})[- ]Indian(?: ({'|'.join(NOMS)}|Accelerated))?")


def _indien(nom: str, langue: str) -> str | None:
    """« King's Indian Defense » -> « Königsindische Verteidigung » / « Koningsindische verdediging » ;
    « Nimzo-Indian » -> « Nimzoindisch » / « Nimzo-Indisch » ; « Queen's Indian Formation » -> « Damenindische
    Aufstellung »."""
    m = _INDIEN.fullmatch(nom)
    if not m:
        return None
    de, nl = _INDIENS[m.group(1)]
    suite = m.group(2)
    nl = nl + ("Indisch" if nl.endswith("-") else "indisch")
    if suite == "Accelerated":
        return f"Beschleunigte {de}indische" if langue == "de" else f"Versnelde {nl[:1].lower() + nl[1:]}e"
    if not suite:
        return f"{de}indisch" if langue == "de" else nl
    if langue == "de":
        nom_de, genre = NOMS[suite][0]
        return f"{de}indisch{ {'f': 'e', 'm': 'er', 'n': 'es'}[genre]} {nom_de}"
    nom_nl, genre = NOMS[suite][1]
    return f"{nl}{'e' if genre == 'de' else ''} {nom_nl}"


def famille(nom_en: str, langue: str) -> str:
    """Le nom d'une famille (avant « : »)."""
    i = 0 if langue == "de" else 1
    if nom_en in FAMILLES:
        return FAMILLES[nom_en][i]
    base, _, suite = nom_en.partition(", ")
    if base in FAMILLES:
        t = FAMILLES[base][i]
    else:
        indien = _indien(base, langue)
        if indien:
            t = indien
        else:
            mots = base.split(" ")
            # « Queen's Indian Defense, with e3 » ; « Benko Gambit Accepted » ; « Queen's Gambit Declined »
            t = _segment(base, langue)
            if mots[-1] in POSTPOSES and " ".join(mots[:-1]) in FAMILLES:
                t = _segment(mots[-1], langue) + " " + FAMILLES[" ".join(mots[:-1])][i]
    if suite:
        t += ", " + ", ".join(_segment(s, langue) for s in suite.split(", "))
    return t


def nom(nom_en: str, langue: str) -> str:
    """Le nom complet d'une ligne du livre dans la langue voulue (en : tel quel)."""
    if langue not in LANGUES:
        return nom_en
    fam, sep, reste = nom_en.partition(": ")
    t = famille(fam, langue)
    if sep:
        t += ": " + ", ".join(_segment(s, langue) for s in reste.split(", "))
    return t
