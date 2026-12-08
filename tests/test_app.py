"""API de l'échiquier libre (client de test Flask). Stockfish réel ; Niran n'est jamais lancée."""

from __future__ import annotations

import unittest
from unittest import mock

import app as serveur
import niran_client
from moteur import stockfish


class TestAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = serveur.app.test_client()

    @classmethod
    def tearDownClass(cls):
        serveur.fermer()

    def post(self, url, data, code=200):
        r = self.c.post(url, json=data)
        self.assertEqual(r.status_code, code, r.get_json())
        return r.get_json()

    def test_page(self):
        r = self.c.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("chessground", r.get_data(as_text=True))
        with self.c.get("/static/vendor/chessground/chessground.min.js") as js:
            self.assertEqual(js.status_code, 200)

    def test_etat_initial(self):
        e = self.post("/api/etat", {"fen_depart": None, "coups": []})
        self.assertEqual(sum(len(v) for v in e["dests"].values()), 20)
        self.assertEqual(e["trait"], "blancs")
        self.assertIsNone(e["fin"])

    def test_jouer_renvoie_faits_et_etat(self):
        r = self.post("/api/jouer", {"fen_depart": None, "coups": ["e2e4", "e7e5"], "uci": "g1f3"})
        self.assertEqual(r["coup"]["san"], "Cf3")
        self.assertIn("developpement", {f["type"] for f in r["coup"]["faits"]})
        self.assertEqual(r["etat"]["trait"], "noirs")
        self.assertEqual(r["etat"]["dernier"], "g1f3")

    def test_coup_illegal_refuse(self):
        r = self.post("/api/jouer", {"fen_depart": None, "coups": [], "uci": "e2e5"}, 400)
        self.assertIn("illégal", r["erreur"])
        self.post("/api/jouer", {"fen_depart": None, "coups": ["e2e5"], "uci": "e7e5"}, 400)
        self.post("/api/jouer", {"fen_depart": None, "coups": [], "uci": "zzz"}, 400)

    def test_fen_invalide(self):
        r = self.post("/api/etat", {"fen_depart": "n'importe quoi", "coups": []}, 400)
        self.assertIn("FEN", r["erreur"])
        self.post("/api/etat", {"fen_depart": "4k3/8/8/8/8/8/3q4/4K3 b - - 0 1", "coups": []}, 400)

    def test_promotion(self):
        r = self.post("/api/jouer", {"fen_depart": "8/P6k/8/8/8/8/8/4K3 w - - 0 1", "coups": [], "uci": "a7a8n"})
        self.assertEqual(r["coup"]["san"], "a8=C")

    def test_mat_et_fin(self):
        r = self.post("/api/jouer", {"fen_depart": None, "coups": ["f2f3", "e7e5", "g2g4"], "uci": "d8h4"})
        self.assertIn("mat", r["etat"]["fin"])
        self.assertIn("Noirs gagnent", r["etat"]["fin"])
        self.assertEqual(r["etat"]["dests"], {})

    def test_triple_repetition(self):
        aller_retour = ["g1f3", "g8f6", "f3g1", "f6g8"] * 2
        e = self.post("/api/etat", {"fen_depart": None, "coups": aller_retour})
        self.assertIn("répétée", e["fin"])

    def test_ouvertures_toutes_valides(self):
        liste = self.c.get("/api/ouvertures").get_json()
        self.assertGreaterEqual(len(liste), 20)
        for o in liste:
            self.post("/api/etat", {"fen_depart": None, "coups": o["coups"]})

    def test_niran_jamais_lancee(self):
        with mock.patch.object(niran_client, "start", side_effect=AssertionError("Niran lancée !")):
            self.post("/api/jouer", {"fen_depart": None, "coups": [], "uci": "e2e4"})

    @unittest.skipUnless(stockfish.installed(), "Stockfish pas installé")
    def test_juger_gaffe(self):
        v = self.post("/api/juger", {"fen": "4k3/8/4p3/8/8/8/8/3QK3 w - - 0 1", "uci": "d1d5"})
        self.assertEqual(v["verdict"], "gaffe")
        self.assertGreater(v["chances_avant"], 95)  # dame contre pion : gagné…
        self.assertLess(v["chances_blancs"], 60)    # …roi contre roi et pion après exd5 : plus du tout
        self.assertFalse(v["est_le_meilleur"])

    @unittest.skipUnless(stockfish.installed(), "Stockfish pas installé")
    def test_analyse(self):
        a = self.post("/api/analyse", {"fen": "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"})
        self.assertEqual(a["lignes"][0]["uci"], "a1a8")
        self.assertEqual(a["lignes"][0]["coups"][0], "Ta8#")
        self.assertEqual(a["chances_blancs"], 100.0)


if __name__ == "__main__":
    unittest.main()
