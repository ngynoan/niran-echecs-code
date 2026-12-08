"""
Livre d'ouvertures : la base Lichess chess-openings (CC0, voir donnees/LISEZMOI.md), 3 865 lignes nommées.

Les positions sont rangées par EPD (position + trait + roques + prise en passant possible) : une ouverture est
reconnue même par interversion de coups. On sait aussi quels coups « de livre » suivent chaque position, ce qui sert
à l'explorateur et à l'entraînement.

Le livre dit seulement « ce coup est joué dans la théorie » : il ne juge pas. Le juge reste Stockfish.
"""

from __future__ import annotations

import csv
import random
import re
import threading
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import chess

from moteur.notation import san_fr
from ouvertures.traduction import traduire, traduire_famille

DONNEES = Path(__file__).resolve().parent / "donnees"
FICHIERS = ("a.tsv", "b.tsv", "c.tsv", "d.tsv", "e.tsv")


@dataclass(frozen=True)
class Entree:
    eco: str
    nom_en: str
    uci: tuple[str, ...]
    san: tuple[str, ...]       # notation anglaise, comme dans la base
    epd: str

    @property
    def famille_en(self) -> str:
        return self.nom_en.split(": ", 1)[0]

    @property
    def nom(self) -> str:
        return traduire(self.nom_en)

    @property
    def famille(self) -> str:
        return traduire_famille(self.famille_en)

    def to_dict(self) -> dict:
        return {"eco": self.eco, "nom": self.nom, "nom_en": self.nom_en, "famille": self.famille,
                "famille_en": self.famille_en, "etiquette": etiquette(self.famille_en), "coups": list(self.uci)}


def _cle(b: chess.Board) -> str:
    return b.epd()


def etiquette(famille_en: str) -> str:
    """« Sicilian Defense » -> « ouverture:sicilian_defense » (étiquette des fiches de la bibliothèque)."""
    t = unicodedata.normalize("NFKD", famille_en).encode("ascii", "ignore").decode().lower()
    return "ouverture:" + re.sub(r"[^a-z0-9]+", "_", t).strip("_")


class Livre:
    def __init__(self, dossier: Path = DONNEES):
        self.entrees: list[Entree] = []
        self.par_epd: dict[str, Entree] = {}            # position nommée -> son nom (la ligne la plus courte)
        self.suites: dict[str, dict[str, int]] = {}     # position -> coup de livre -> nb de lignes qui le jouent
        self.enfants_nommes: dict[tuple[str, str], Entree] = {}
        depart = _cle(chess.Board())
        self.suites[depart] = {}
        for nom in FICHIERS:
            with open(dossier / nom, encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f, delimiter="\t"):
                    self._ajouter(row["eco"], row["name"], row["pgn"])
        # chaque position de théorie reçoit le nom de la dernière position nommée qui y mène (lignes courtes
        # d'abord) : utile quand on n'a que la position, sans les coups (fiches de Niran)
        self.nom_position: dict[str, Entree] = {}
        for e in sorted(self.entrees, key=lambda e: len(e.uci)):
            b, dernier = chess.Board(), None
            for u in e.uci:
                b.push(chess.Move.from_uci(u))
                cle = _cle(b)
                dernier = self.par_epd.get(cle, dernier)
                if dernier is not None:
                    self.nom_position.setdefault(cle, dernier)

    def _ajouter(self, eco: str, nom: str, pgn: str) -> None:
        b = chess.Board()
        ucis, sans = [], []
        for tok in pgn.split():
            if tok[0].isdigit():
                continue  # « 1. »
            avant = _cle(b)
            m = b.parse_san(tok)
            ucis.append(m.uci())
            sans.append(tok)
            b.push(m)
            self.suites.setdefault(avant, {})
            self.suites[avant][m.uci()] = self.suites[avant].get(m.uci(), 0) + 1
            self.suites.setdefault(_cle(b), {})
        e = Entree(eco, nom, tuple(ucis), tuple(sans), _cle(b))
        self.entrees.append(e)
        ancien = self.par_epd.get(e.epd)
        if ancien is None or len(e.uci) < len(ancien.uci):
            self.par_epd[e.epd] = e

    # ------------------------------------------------------------------ reconnaissance
    def dans_le_livre(self, b: chess.Board) -> bool:
        return _cle(b) in self.suites

    def reconnaitre(self, fen_depart: str | None, coups: list[str]) -> dict | None:
        """Nom de l'ouverture jouée et coup de sortie de la théorie.
        ply : nombre de demi-coups qui mènent à la position nommée ; sortie : indice (0 = 1er coup) du premier coup
        hors du livre, None si la partie y est encore. None si la partie n'a jamais été dans le livre."""
        b = chess.Board(fen_depart) if fen_depart else chess.Board()
        if not self.dans_le_livre(b):
            return None
        trouve, ply, sortie = self.par_epd.get(_cle(b)), 0, None
        for i, u in enumerate(coups):
            b.push(chess.Move.from_uci(u))
            cle = _cle(b)
            if cle not in self.suites:
                sortie = i
                break
            if cle in self.par_epd:
                trouve, ply = self.par_epd[cle], i + 1
        if trouve is None:
            return None
        return {**trouve.to_dict(), "ply": ply, "sortie": sortie}

    def ouverture_position(self, b: chess.Board) -> Entree | None:
        """L'ouverture d'une position seule (sans l'historique des coups), si elle est dans la théorie."""
        return self.nom_position.get(_cle(b))

    def est_theorie(self, b: chess.Board, uci: str) -> bool:
        """Ce coup, joué dans cette position, fait-il partie de la théorie ?"""
        return uci in self.suites.get(_cle(b), {})

    def reconnaitre_plateau(self, b: chess.Board) -> dict | None:
        racine = b.root()
        fen = None if racine.fen() == chess.STARTING_FEN else racine.fen()
        return self.reconnaitre(fen, [m.uci() for m in b.move_stack])

    # ------------------------------------------------------------------ explorateur
    def coups_du_livre(self, b: chess.Board) -> list[dict]:
        """Les coups de théorie depuis cette position, les plus joués dans la base d'abord, avec le nom de
        l'ouverture où ils mènent (s'il y en a un)."""
        out = []
        for u, n in self.suites.get(_cle(b), {}).items():
            m = chess.Move.from_uci(u)
            if m not in b.legal_moves:
                continue
            apres = b.copy(stack=False)
            apres.push(m)
            e = self.par_epd.get(_cle(apres))
            out.append({"uci": u, "san": san_fr(b, m), "lignes": n, "nom": e.nom if e else "",
                        "eco": e.eco if e else ""})
        out.sort(key=lambda d: (-d["lignes"], d["san"]))
        return out

    def coup_adverse(self, b: chess.Board, ligne: list[str] | None = None, rng: random.Random | None = None
                     ) -> str | None:
        """Coup de livre pour l'entraînement : celui de la ligne choisie si on y est encore, sinon un coup de
        théorie au hasard (pondéré par le nombre de lignes). None hors du livre."""
        if ligne:
            joues = [m.uci() for m in b.move_stack]
            if joues == ligne[:len(joues)] and len(joues) < len(ligne):
                return ligne[len(joues)]
        coups = self.coups_du_livre(b)
        if not coups:
            return None
        rng = rng or random
        return rng.choices([c["uci"] for c in coups], weights=[c["lignes"] for c in coups])[0]

    # ------------------------------------------------------------------ choix d'une ouverture
    def familles(self) -> list[dict]:
        """Les familles et leurs lignes nommées (pour choisir quoi travailler), les plus fournies d'abord."""
        if getattr(self, "_familles", None) is None:
            self._familles = self._calculer_familles()
        return self._familles

    def _calculer_familles(self) -> list[dict]:
        par_famille: dict[str, list[Entree]] = {}
        for e in self.entrees:
            par_famille.setdefault(e.famille_en, []).append(e)
        out = []
        for fam, es in par_famille.items():
            es = sorted(es, key=lambda e: (len(e.uci), e.nom_en))
            out.append({"famille": traduire_famille(fam), "famille_en": fam, "eco": es[0].eco,
                        "etiquette": etiquette(fam),
                        "lignes": [{"nom": e.nom, "eco": e.eco, "coups": list(e.uci),
                                    "san": " ".join(e.san)} for e in es]})
        out.sort(key=lambda f: -len(f["lignes"]))
        return out


_livre: Livre | None = None
_verrou = threading.Lock()


def livre() -> Livre:
    """Le livre, chargé une seule fois (≈ 1 s)."""
    global _livre
    with _verrou:
        if _livre is None:
            _livre = Livre()
        return _livre
