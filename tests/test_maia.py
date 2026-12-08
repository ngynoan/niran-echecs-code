"""Maia (adversaire qui joue comme un humain) : tirage du coup, niveau proposé d'après Chess.com, routes du serveur
(garde fair-play comprise). Le vrai lc0 n'est lancé que s'il est installé, pour un seul coup."""

from __future__ import annotations

import random
import shutil
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

import chess

import app as serveur
from moteur import maia
from parties.fairplay import Garde
from parties.service import ServiceParties
from parties.sources import Partie
from rag.base import Base
from serveur import services


class TestChoix(unittest.TestCase):
    def test_tirage_selon_les_probabilites(self):
        rng = random.Random(1)
        probas = {"e7e5": 50.0, "c7c5": 30.0, "e7e6": 20.0, "a7a5": 0.3}
        n = Counter(maia.choisir(probas, rng) for _ in range(3000))
        self.assertNotIn("a7a5", n)  # moins de PROBA_MIN % : jamais
        self.assertGreater(n["e7e5"], n["c7c5"])
        self.assertGreater(n["c7c5"], n["e7e6"])
        self.assertAlmostEqual(n["e7e5"] / 3000, 0.5, delta=0.05)

    def test_cas_limites(self):
        rng = random.Random(0)
        self.assertIsNone(maia.choisir({}, rng))
        self.assertEqual(maia.choisir({"g1f3": 3.0, "b1c3": 1.0}, rng), "g1f3")  # tous rares : le plus probable
        a, b = random.Random(7), random.Random(7)
        p = {"e2e4": 40.0, "d2d4": 35.0, "c2c4": 25.0}
        self.assertEqual([maia.choisir(p, a) for _ in range(20)], [maia.choisir(dict(reversed(p.items())), b)
                                                                   for _ in range(20)])  # même graine, même tirage

    def test_niveau_proche(self):
        self.assertEqual(maia.niveau_proche(None), 1500)
        self.assertEqual(maia.niveau_proche(600), 1100)
        self.assertEqual(maia.niveau_proche(1234), 1200)
        self.assertEqual(maia.niveau_proche(1250), 1200)  # à égale distance : le niveau le plus bas
        self.assertEqual(maia.niveau_proche(2400), 1900)

    def test_telechargements_epingles(self):
        self.assertEqual(maia.NIVEAUX, list(range(1100, 2000, 100)))
        for f in [maia.LC0, *maia.RESEAUX.values()]:
            self.assertRegex(f["sha256"], r"^[0-9a-f]{64}$", f["name"])
            self.assertTrue(f["url"].startswith("https://github.com/"), f["name"])
            self.assertTrue(f["url"].endswith(f["name"]), f["name"])
            self.assertGreater(f["size"], 1_000_000, f["name"])

    def test_lecture_des_probabilites(self):
        ligne = "e1h1  (322 ) N:       0 (+ 0) (P: 20.72%) (WL:  -.-----) (D: -.---)"
        m = maia._LIGNE_P.match(ligne)
        self.assertEqual((m.group(1), m.group(2)), ("e1h1", "20.72"))
        b = chess.Board("r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4")
        self.assertEqual(b.parse_uci("e1h1").uci(), "e1g1")  # le roque de lc0 devient e1g1
        with self.assertRaises(ValueError):  # la ligne « node » (total) est lue puis écartée : ce n'est pas un coup
            b.parse_uci(maia._LIGNE_P.match("node  (  20) N:       1 (+ 0) (P:  0.00%)").group(1))


@unittest.skipUnless(maia.installed(), "Maia n'est pas installée")
class TestVraieMaia(unittest.TestCase):
    def test_un_coup_legal_et_des_probabilites(self):
        with maia.Maia(rng=random.Random(3)) as m:
            b = chess.Board()
            b.push_uci("e2e4")
            p = m.probabilites(b, 1500)
            self.assertEqual(set(p), {mv.uci() for mv in b.legal_moves})  # tous les coups légaux, rien d'autre
            self.assertAlmostEqual(sum(p.values()), 100, delta=1)
            self.assertIn(m.coup(b, 1900), p)
            self.assertIsNone(m.coup(chess.Board("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1"), 1100))  # mat : rien à jouer
            with self.assertRaises(maia.MaiaError):
                m.probabilites(b, 1234)


def _partie(i: int, cadence: str, date: str, elo: int, couleur: str = "blancs") -> Partie:
    return Partie(id=f"chesscom:{i}", source="chesscom", url="", joueur="ChLiannn", couleur=couleur,
                  blancs="ChLiannn" if couleur == "blancs" else "X", noirs="X" if couleur == "blancs" else "ChLiannn",
                  elo_blancs=elo if couleur == "blancs" else 1500, elo_noirs=elo if couleur == "noirs" else 1500,
                  resultat="1-0", fin="mat", cadence=cadence, controle="10+0", date=date, ouverture="",
                  fen_depart=None, coups=["e2e4"])


class TestClassementChesscom(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="niran_maia_"))
        self.base = Base(self.tmp / "c.db")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.addCleanup(self.base.c.close)
        self.svc = ServiceParties(self.base, Garde())

    def test_cadence_la_plus_jouee_et_dernier_classement(self):
        self.assertIsNone(self.svc.classement_chesscom())
        self.svc.enregistrer([_partie(1, "rapide", "2026-11-01T10:00:00", 1180),
                              _partie(2, "rapide", "2026-12-01T10:00:00", 1234, "noirs"),
                              _partie(3, "blitz", "2026-12-05T10:00:00", 950)])
        cc = self.svc.classement_chesscom()
        self.assertEqual((cc["classement"], cc["cadence"], cc["parties"]), (1234, "rapide", 2))


class FausseMaia:
    def __init__(self):
        self.vus = []

    def coup(self, board, niveau):
        self.vus.append((board.copy(), niveau))
        return next(iter(board.legal_moves)).uci()


class TestAPIMaia(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = serveur.app.test_client()

    def setUp(self):
        services.garde.mettre_a_jour("chesscom", [])
        self.addCleanup(services.garde.mettre_a_jour, "chesscom", [])
        self.fausse = FausseMaia()
        p = mock.patch.object(services, "maia", return_value=self.fausse)
        p.start()
        self.addCleanup(p.stop)

    def test_coup(self):
        r = self.c.post("/api/maia/coup", json={"coups": ["e2e4"], "niveau": 1500})
        self.assertEqual(r.status_code, 200)
        b, niveau = self.fausse.vus[-1]
        self.assertEqual((niveau, [m.uci() for m in b.move_stack]), (1500, ["e2e4"]))  # historique transmis
        self.assertIn(chess.Move.from_uci(r.get_json()["uci"]), b.legal_moves)

    def test_niveau_invalide_et_partie_finie(self):
        for n in (1234, "abc", None):
            self.assertEqual(self.c.post("/api/maia/coup", json={"coups": [], "niveau": n}).status_code, 400)
        mat = ["f2f3", "e7e5", "g2g4", "d8h4"]
        r = self.c.post("/api/maia/coup", json={"coups": mat, "niveau": 1100}).get_json()
        self.assertIsNone(r["uci"])
        self.assertEqual(self.fausse.vus, [])

    def test_infos(self):
        r = self.c.get("/api/maia").get_json()
        self.assertEqual(r["niveaux"], maia.NIVEAUX)
        self.assertIn(r["propose"], maia.NIVEAUX)
        self.assertEqual(r["installee"], maia.installed())

    def test_fairplay(self):
        services.garde.mettre_a_jour("chesscom", [{"source": "chesscom", "id": "x", "temps_reel": True,
                                                  "fen": chess.STARTING_FEN, "adversaire": "Rival"}])
        self.assertEqual(self.c.get("/api/maia").status_code, 423)
        self.assertEqual(self.c.post("/api/maia/coup", json={"coups": [], "niveau": 1500}).status_code, 423)
        self.assertEqual(self.fausse.vus, [])


if __name__ == "__main__":
    unittest.main()
