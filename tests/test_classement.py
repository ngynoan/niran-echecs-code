"""Classement des coups pour l'affichage (Brillant, Super coup, Meilleur coup, Théorie, Raté…)."""

from __future__ import annotations

import unittest

import chess

from moteur.classement import classer_coup, completer, sacrifice
from moteur.verdict import juger, verdict_depuis_dict


def plateau(*sans: str) -> chess.Board:
    b = chess.Board()
    for s in sans:
        b.push_san(s)
    return b


def verdict(**k) -> dict:
    d = {"verdict": "excellent", "perte": 0.0, "chances_avant": 55.0, "chances_apres": 55.0, "coup_uci": "a1a1",
         "meilleur_uci": "a1a1", "ecart_second": None}
    d.update(k)
    return d


FRIED_LIVER = ("e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "Ng5", "d5", "exd5", "Nxd5")


class TestSacrifice(unittest.TestCase):
    def test_cavalier_sacrifie(self):
        b = plateau(*FRIED_LIVER)  # 6.Cxf7 : le cavalier prend un pion et reste en prise du roi
        self.assertEqual(sacrifice(b, b.parse_san("Nxf7")), 2)

    def test_echange_normal(self):
        b = plateau("e4", "d5")
        self.assertEqual(sacrifice(b, b.parse_san("exd5")), 0)
        b = plateau("e4", "e5", "Nf3", "Nc6", "Bb5", "a6")
        self.assertEqual(sacrifice(b, b.parse_san("Bxc6")), 0)  # fou contre cavalier : rien d'offert

    def test_piece_deja_en_prise(self):
        b = plateau("e4", "e5", "Qh5", "Nf6")  # la dame attaquée se met à l'abri : rien d'offert
        self.assertEqual(sacrifice(b, b.parse_san("Qh3")), 0)
        self.assertEqual(sacrifice(b, b.parse_san("Qxf7+")), 8)  # la dame contre un pion (verdict : gaffe)

    def test_autre_piece_laissee(self):
        b = plateau("e4", "e5", "Nf3", "d6", "Bc4", "Bg4", "Nc3", "g6")  # Cxe5 : laisse la dame d1 au fou g4
        self.assertEqual(sacrifice(b, b.parse_san("Nxe5")), 6)  # Fxd1 Rxd1 : dame (9) contre fou (3)


class TestClasser(unittest.TestCase):
    def test_brillant(self):
        b = plateau(*FRIED_LIVER)
        m = b.parse_san("Nxf7")
        v = verdict(coup_uci=m.uci(), meilleur_uci=m.uci(), chances_avant=60, chances_apres=62)
        self.assertEqual(classer_coup(b, m, v), "brillant")
        # partie déjà gagnée d'avance, ou coup qui perd des chances : pas brillant
        self.assertEqual(classer_coup(b, m, {**v, "chances_avant": 98}), "meilleur")
        self.assertEqual(classer_coup(b, m, {**v, "verdict": "bon", "perte": 6, "meilleur_uci": "d2d4"}), "bon")

    def test_theorie_et_fautes(self):
        b = chess.Board()
        m = b.parse_san("e4")
        self.assertEqual(classer_coup(b, m, verdict(coup_uci="e2e4", meilleur_uci="e2e4"), theorie=True), "theorie")
        # une faute reste une faute, même dans le livre
        self.assertEqual(classer_coup(b, m, verdict(verdict="erreur", perte=22), theorie=True), "erreur")

    def test_rate(self):
        b, m = chess.Board(), chess.Move.from_uci("e2e4")
        gagnant = verdict(verdict="gaffe", perte=35, chances_avant=85, chances_apres=50)
        self.assertEqual(classer_coup(b, m, gagnant), "rate")
        self.assertEqual(classer_coup(b, m, {**gagnant, "chances_apres": 20}), "gaffe")      # là, on perd
        self.assertEqual(classer_coup(b, m, {**gagnant, "chances_avant": 60}), "gaffe")      # pas gagnant avant
        self.assertEqual(classer_coup(b, m, {**gagnant, "verdict": "imprecision"}), "imprecision")

    def test_super_coup(self):
        b = plateau("e4", "e5", "Nf3", "Nc6")
        m = b.parse_san("Bb5")
        seul = verdict(coup_uci=m.uci(), meilleur_uci=m.uci(), ecart_second=25)
        self.assertEqual(classer_coup(b, m, seul), "super")
        self.assertEqual(classer_coup(b, m, {**seul, "ecart_second": 5}), "meilleur")
        self.assertEqual(classer_coup(b, m, {**seul, "ecart_second": None}), "meilleur")  # ancienne analyse

    def test_reprise_pas_super(self):
        b = plateau("e4", "d5", "exd5")
        m = b.parse_san("Qxd5")
        v = verdict(coup_uci=m.uci(), meilleur_uci=m.uci(), ecart_second=30)
        self.assertEqual(classer_coup(b, m, v), "meilleur")
        # même chose quand la position vient d'une FEN (sans historique) : le coup d'avant est fourni
        b2 = chess.Board(b.fen())
        self.assertEqual(classer_coup(b2, m, v), "super")
        self.assertEqual(classer_coup(b2, m, v, precedent=chess.Move.from_uci("e4d5")), "meilleur")

    def test_completer(self):
        b = chess.Board()
        d = completer(b, chess.Move.from_uci("e2e4"), verdict(coup_uci="e2e4", meilleur_uci="e2e4", libelle="X"),
                      theorie=True)
        self.assertEqual((d["classe"], d["libelle"], d["symbole"]), ("theorie", "Théorie", ""))


class TestAvecStockfish(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from moteur.stockfish import Engine

        cls.e = Engine()

    @classmethod
    def tearDownClass(cls):
        cls.e.close()

    def test_juger_classe(self):
        b = chess.Board()
        v = juger(self.e, b, chess.Move.from_uci("e2e4"), depth=12, theorie=True)
        self.assertEqual((v.classe, v.libelle), ("theorie", "Théorie"))
        self.assertIsNotNone(v.ecart_second)
        self.assertEqual(verdict_depuis_dict(v.to_dict()).classe, "theorie")

    def test_gaffe(self):
        b = plateau("e4", "e5", "Bc4", "Nc6", "Qh5")
        v = juger(self.e, b, b.parse_san("Nf6"), depth=12)  # laisse Dxf7#
        self.assertEqual((v.verdict, v.classe, v.symbole), ("gaffe", "gaffe", "??"))


if __name__ == "__main__":
    unittest.main()
