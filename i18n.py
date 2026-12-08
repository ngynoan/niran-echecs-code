"""
Langue de l'application : français (par défaut), anglais, allemand, néerlandais, espagnol, portugais (Brésil),
russe, chinois (simplifié) ou japonais.

Le calcul reste en français (faits, verdicts, fiches de la bibliothèque, consignes de Niran) : la page traduit ce
qu'elle affiche (static/i18n.js + static/i18n/<langue>.json). Le serveur fournit seulement ce qu'un dictionnaire fixe
ne peut pas contenir :
- les noms des ouvertures (les 3 800 lignes du livre Lichess : anglais d'origine ; allemand et néerlandais tirés de
  l'anglais par ouvertures/noms_etrangers.py, espagnol, portugais, russe, chinois et japonais par
  ouvertures/noms_monde.py) ;
- les fiches de la bibliothèque traduites (fiches/<langue>/, mêmes identifiants que les fiches françaises) ;
- la langue des réponses de Niran (il répond dans la langue choisie, en citant les coups des faits).
"""

from __future__ import annotations

import re
import threading

from config import BASE_DIR

LANGUES = ("fr", "en", "de", "nl", "es", "pt", "ru", "zh", "ja")
DEFAUT = "fr"
NOMS = {"fr": "Français", "en": "English", "de": "Deutsch", "nl": "Nederlands", "es": "Español",  # chacune dans
        "pt": "Português", "ru": "Русский", "zh": "中文", "ja": "日本語"}                           # sa langue
DOSSIER_FICHES = BASE_DIR / "fiches"


def langue_valide(valeur) -> str:
    return valeur if valeur in LANGUES else DEFAUT


FICHIER_INSTALLATION = "langue.ini"  # écrit par l'installateur (installateur.iss, section [INI])


def langue_installation(dossier=BASE_DIR) -> str:
    """La langue de l'installateur (langue.ini, à côté de l'application) : celle de l'application au premier
    lancement, tant que le joueur n'en a pas choisi une. "" s'il n'y en a pas (ce PC) ou si elle est inconnue."""
    try:
        brut = (dossier / FICHIER_INSTALLATION).read_bytes()[:4096]
    except OSError:
        return ""
    texte = brut.decode("utf-16") if brut[:2] in (b"\xff\xfe", b"\xfe\xff") else brut.decode("latin-1")
    m = re.search(r"^\s*langue\s*=\s*([a-z]{2})\s*$", texte, re.M | re.I)
    return m.group(1).lower() if m and m.group(1).lower() in LANGUES else ""


# ---------------------------------------------------------------------------- fiches traduites
_fiches: dict[str, dict[str, dict]] = {}
_verrou = threading.Lock()


def fiches(langue: str) -> dict[str, dict]:
    """id -> {titre, texte} des fiches d'une langue étrangère (lues une fois, en notation de la langue)."""
    with _verrou:
        if langue not in _fiches:
            from rag.indexation import lire_fiches
            dossier = DOSSIER_FICHES / langue
            _fiches[langue] = ({f.id: {"titre": f.titre, "texte": f.texte} for f in lire_fiches(dossier)}
                               if langue in LANGUES and langue != "fr" and dossier.is_dir() else {})
        return _fiches[langue]


def fiche(fid: str, titre: str, texte: str, langue: str) -> tuple[str, str]:
    """(titre, texte) d'une fiche dans la langue voulue (le français si la traduction manque).
    Les fiches traduites sont écrites dans la notation de leur langue (Nf3, Sf3, Pf3) ; le texte part en notation
    française, comme tout ce que le serveur envoie, et la page le remet dans la notation de la langue (sinon
    « Re1 », une tour en anglais, deviendrait un roi à l'affichage)."""
    f = fiches(langue).get(fid) if langue != "fr" else None
    if f:
        from moteur.notation import convertir_coups
        return f["titre"], convertir_coups(f["texte"], langue, "fr")
    return titre, texte


_MOTS = re.compile(r"[a-zà-ÿß]{3,}|[а-яё]{3,}")
_HAN = re.compile(r"[一-鿿]+")  # chinois : pas d'espaces entre les mots, on compare des paires de caractères
_VIDES = {
    "en": {"the", "and", "how", "for", "you", "can", "why", "get", "not", "are", "was", "its", "who", "has", "did",
           "what", "when", "where", "which", "with", "that", "this", "there", "their", "they", "have", "does",
           "should", "would", "could", "about", "into", "from", "your", "mine", "after", "before", "play", "playing",
           "move", "moves", "game", "games", "chess", "good", "best", "better", "much", "more", "some", "than",
           "then", "them"},
    "de": {"der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "einem", "einer", "und", "oder", "wie",
           "was", "wer", "wann", "warum", "wo", "wieso", "ich", "du", "mich", "mir", "dich", "dir", "mein", "meine",
           "dein", "deine", "ist", "sind", "bin", "bist", "hat", "habe", "hast", "kann", "kannst", "soll", "sollte",
           "muss", "gegen", "mit", "von", "für", "auf", "aus", "bei", "nach", "über", "unter", "nicht", "kein",
           "keine", "auch", "noch", "schon", "sehr", "mehr", "gut", "besser", "beste", "spielen", "spiele", "spielt",
           "zug", "züge", "partie", "partien", "schach", "diese", "dieser", "dieses", "eines", "man", "wenn",
           "dann", "denn", "aber", "welche", "welcher", "welches", "etwas", "einmal", "immer"},
    "nl": {"het", "een", "van", "voor", "met", "tegen", "hoe", "wat", "wie", "wanneer", "waarom", "waar", "welke",
           "ik", "jij", "je", "mij", "mijn", "jouw", "jou", "is", "zijn", "ben", "bent", "heb", "hebt", "heeft",
           "kan", "kun", "kunt", "moet", "moeten", "zal", "zou", "niet", "geen", "ook", "nog", "al", "heel", "meer",
           "goed", "beter", "beste", "spelen", "speel", "speelt", "zet", "zetten", "partij", "partijen", "schaken",
           "schaak", "dit", "deze", "dat", "die", "der", "dan", "maar", "als", "naar", "bij", "uit", "aan", "om",
           "over", "onder", "iets", "altijd", "wel", "eens", "men"},
    "es": {"el", "la", "los", "las", "un", "una", "unos", "unas", "del", "que", "qué", "cómo", "como", "cuál",
           "cuándo", "por", "para", "con", "contra", "sin", "sobre", "porque", "yo", "mi", "mis", "tu", "tus",
           "es", "son", "soy", "eres", "hay", "puedo", "puede", "debo", "debería", "tengo", "tiene", "más", "muy",
           "bien", "mejor", "jugar", "juego", "juega", "jugada", "jugadas", "partida", "partidas", "ajedrez",
           "esta", "este", "esto", "esa", "ese", "pero", "cuando", "donde", "dónde", "algo", "siempre", "también",
           "todavía", "aún", "contra"},
    "pt": {"o", "a", "os", "as", "um", "uma", "uns", "umas", "do", "da", "dos", "das", "que", "como", "qual",
           "quando", "por", "para", "com", "contra", "sem", "sobre", "porque", "por que", "eu", "meu", "minha",
           "você", "seu", "sua", "é", "são", "sou", "tem", "posso", "pode", "devo", "deveria", "tenho", "mais",
           "muito", "bem", "melhor", "jogar", "jogo", "joga", "lance", "lances", "partida", "partidas", "xadrez",
           "esta", "este", "isto", "essa", "esse", "mas", "onde", "algo", "sempre", "também", "ainda", "nas",
           "nos", "num", "numa"},
    "ru": {"как", "что", "это", "эта", "этот", "эти", "почему", "когда", "где", "какой", "какая", "какие", "кто",
           "мне", "меня", "мой", "моя", "мои", "тебе", "тебя", "твой", "для", "против", "или", "при", "над",
           "под", "после", "перед", "можно", "нужно", "надо", "могу", "может", "лучше", "очень", "ещё", "еще",
           "уже", "всегда", "играть", "играю", "играет", "ход", "ходы", "хода", "партия", "партии", "шахматы",
           "шахматах", "если", "чтобы", "есть", "был", "была", "было", "будет", "так", "там", "тут", "здесь",
           "сейчас", "тогда", "чем", "без"},
}


def _paires_han(texte: str) -> set[str]:
    """Les paires de caractères chinois d'un texte (« 西西里防御 » -> 西西, 西里, 里防, 防御)."""
    return {s[i:i + 2] for s in _HAN.findall(texte) for i in range(len(s) - 1)}


_HAN_VIDES = {"怎么", "什么", "为什么", "如何", "可以", "应该", "我的", "你的", "这个", "那个", "一个", "下棋", "国际",
              "际象", "象棋", "走法", "一步", "这步", "是不", "不是"}
# japonais : les hiragana sont surtout la grammaire (« とは », « ですか ») ; les mots sont en kanji et katakana
_JA = re.compile(r"[一-鿿々ァ-ヿー]+")
_JA_VIDES = {"何故", "場合", "相手", "自分", "一手", "対局", "勝負"}


def _paires_ja(texte: str) -> set[str]:
    """Les paires de caractères des mots japonais (kanji, katakana) : « ピンとは何 » -> ピン."""
    return {s[i:i + 2] for s in _JA.findall(texte) for i in range(len(s) - 1)}


def rechercher(question: str, langue: str, k: int = 3) -> list[str]:
    """Identifiants des fiches d'une langue étrangère qui parlent d'une question écrite dans cette langue (la
    recherche de la bibliothèque lit les fiches françaises : « Sicilian » n'y trouverait rien). Mots du titre
    comptés triple."""
    if langue in ("zh", "ja"):
        paires_de = _paires_han if langue == "zh" else _paires_ja
        paires = paires_de(question) - (_HAN_VIDES if langue == "zh" else _JA_VIDES)
        if not paires:
            return []
        scores = []
        for fid, f in fiches(langue).items():
            s = 3 * len(paires & paires_de(f["titre"])) + len(paires & paires_de(f["texte"]))
            if s:
                scores.append((s, fid))
        return [fid for _s, fid in sorted(scores, key=lambda x: (-x[0], x[1]))[:k]]
    vides = _VIDES.get(langue, set())
    mots = [re.compile(rf"\b{re.escape(m)}") for m in set(_MOTS.findall(question.lower())) - vides]  # « pin » : pinned
    if not mots:
        return []
    scores = []
    for fid, f in fiches(langue).items():
        titre, texte = f["titre"].lower(), f["texte"].lower()
        s = sum(3 * bool(m.search(titre)) + bool(m.search(texte)) for m in mots)
        if s:
            scores.append((s, fid))
    return [fid for _s, fid in sorted(scores, key=lambda x: (-x[0], x[1]))[:k]]


# ---------------------------------------------------------------------------- termes pour la page
def _paires_de_noms(fr: str, autre: str, out: dict[str, str]) -> None:
    """« Défense sicilienne : variante Najdorf » / « Sicilian Defense: Najdorf Variation » : le nom entier, la
    famille et la suite (la page affiche parfois la variante seule, avec une majuscule)."""
    if not fr or not autre:
        return
    out.setdefault(fr, autre)
    parties_fr, parties = fr.split(" : ", 1), re.split(r": |：", autre, maxsplit=1)  # (chinois : « ： »)
    if len(parties_fr) == len(parties) == 2:
        out.setdefault(parties_fr[0], parties[0])
        suite_fr, suite = parties_fr[1], parties[1]
        out.setdefault(suite_fr, suite)
        out.setdefault(suite_fr[:1].upper() + suite_fr[1:], suite[:1].upper() + suite[1:])


_termes: dict[str, dict[str, str]] = {}


def termes(langue: str) -> dict[str, str]:
    """Français -> langue pour tout ce qui vient du livre et de la bibliothèque : noms d'ouvertures (lignes,
    familles, variantes, les ouvertures choisies du catalogue) et titres des fiches. Vide en français."""
    if langue not in LANGUES or langue == "fr":
        return {}
    with _verrou:
        if langue in _termes:
            return _termes[langue]
    from moteur.ouvertures_base import OUVERTURES
    from ouvertures.livre import livre
    from ouvertures import noms_etrangers, noms_monde
    from rag.indexation import lire_fiches

    import chess

    regles = noms_monde if langue in noms_monde.LANGUES else noms_etrangers

    def dans(nom_en: str) -> str:
        return nom_en if langue == "en" else regles.nom(nom_en, langue)

    def famille_dans(nom_en: str) -> str:
        return nom_en if langue == "en" else regles.famille(nom_en, langue)

    lv = livre()
    out: dict[str, str] = {}
    for e in sorted(lv.entrees, key=lambda e: (len(e.uci), e.nom_en)):  # le nom le plus court d'abord
        _paires_de_noms(e.nom, dans(e.nom_en), out)
        out.setdefault(e.famille, famille_dans(e.famille_en))
    for _groupe, nom_fr, coups in OUVERTURES:  # noms choisis en français : le nom Lichess de leur position
        b = chess.Board()
        ucis = [b.push_san(s).uci() for s in coups.split()]
        r = lv.reconnaitre(None, ucis)
        if r:
            out.setdefault(nom_fr, dans(r["nom_en"]))
    traduites = fiches(langue)
    for f in lire_fiches():
        if f.id in traduites:
            out.setdefault(f.titre, traduites[f.id]["titre"])
    with _verrou:
        _termes[langue] = out
    return out
