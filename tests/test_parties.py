"""Tests de l'étape 3 : import (format Chess.com), garde fair-play, analyse, débrief et API.
Aucun accès au réseau : les réponses des sites sont écrites à la main."""

from __future__ import annotations

import json
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import chess

import app as serveur
from parties import sources
from parties.analyse import analyser, bilan, precision_coup, precision_partie
from parties.fairplay import FairPlay, Garde
from parties.service import ServiceParties
from rag.base import Base
from moteur.stockfish import Engine
from serveur import services
from serveur import niran as niran_srv

PGN_BERGER = """[Event "Live Chess"]
[Site "Chess.com"]
[White "ChLiannn"]
[Black "Adversaire"]
[Result "1-0"]

1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0"""

PARTIE_CC = {
    "url": "https://www.chess.com/game/live/123456", "pgn": PGN_BERGER, "time_control": "600", "end_time": 1773941816,
    "rated": True, "time_class": "rapid", "rules": "chess",
    "initial_setup": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    "white": {"rating": 1500, "result": "win", "username": "ChLiannn"},
    "black": {"rating": 1480, "result": "checkmated", "username": "Adversaire"},
    "eco": "https://www.chess.com/openings/Kings-Pawn-Opening-Wayward-Queen-Attack",
}


def _en_direct(**autres) -> dict:
    """Une partie en direct contre un humain signalée en cours (le verrou est prêt pour toute source)."""
    return {"source": "chesscom", "id": "x", "temps_reel": True, "fen": chess.STARTING_FEN, **autres}


class TestSources(unittest.TestCase):
    def test_chesscom(self):
        p = sources._depuis_chesscom(PARTIE_CC, "chliannn")
        self.assertEqual((p.id, p.couleur, p.resultat, p.score, p.fin), ("chesscom:123456", "blancs", "1-0", 1.0, "mat"))
        self.assertEqual((p.cadence, p.controle, p.adversaire), ("rapide", "10+0", "Adversaire"))
        self.assertEqual(p.coups, ["e2e4", "e7e5", "d1h5", "b8c6", "f1c4", "g8f6", "h5f7"])
        self.assertIsNone(p.fen_depart)
        self.assertIn("Wayward Queen", p.ouverture)

    def test_chesscom_partie_pas_finie_ignoree(self):
        g = dict(PARTIE_CC, pgn=PGN_BERGER.replace("1-0", "*"))
        self.assertIsNone(sources._depuis_chesscom(g, "ChLiannn"))
        self.assertIsNone(sources._depuis_chesscom(dict(PARTIE_CC, rules="chess960"), "ChLiannn"))
        self.assertIsNone(sources._depuis_chesscom(PARTIE_CC, "quelquun_d_autre"))

    def test_chesscom_en_cours(self):
        g = {"games": [{"url": "https://www.chess.com/game/daily/9", "fen": chess.STARTING_FEN,
                        "white": "https://api.chess.com/pub/player/chliannn",
                        "black": "https://api.chess.com/pub/player/rival"}]}
        with mock.patch.object(sources, "_get", return_value=json.dumps(g).encode()):
            r = sources.chesscom_en_cours("ChLiannn")
        self.assertEqual(r, [{"source": "chesscom", "id": "https://www.chess.com/game/daily/9", "temps_reel": False,
                              "fen": chess.STARTING_FEN, "adversaire": "rival"}])

    def test_suivi_ne_relit_que_ce_qui_a_change(self):
        """Le suivi regarde Chess.com toutes les 20 s : une page inchangée (304) n'est ni relue ni réanalysée."""
        archives = json.dumps({"archives": ["https://api.chess.com/pub/player/chliannn/games/2026/11",
                                            "https://api.chess.com/pub/player/chliannn/games/2026/12"]}).encode()
        mois = json.dumps({"games": [PARTIE_CC]}).encode()
        envoyes = []

        def site(url, entetes):
            envoyes.append((url.rsplit("/", 2)[-2:], dict(entetes)))
            if url.endswith("/archives"):
                return 200, {}, archives
            if "If-None-Match" in entetes:
                return 304, {}, b""
            return 200, {"ETag": f'"{url[-2:]}"'}, mois

        sources._cache.clear()
        self.addCleanup(sources._cache.clear)
        with mock.patch.object(sources, "_http", side_effect=site), \
             mock.patch.object(sources, "_get", side_effect=lambda u, a="application/json": sources._get_frais(u, a)[0]):
            premiere = sources.chesscom_recentes("ChLiannn")
            ensuite = sources.chesscom_recentes("ChLiannn")
        self.assertEqual([p.id for p in premiere], ["chesscom:123456", "chesscom:123456"])  # les 2 derniers mois
        self.assertEqual(ensuite, [])  # rien de neuf
        self.assertEqual(envoyes[-1][1].get("If-None-Match"), '"12"')  # la question conditionnelle est posée

    def test_plus_de_lichess(self):
        self.assertFalse([n for n in dir(sources) if "lichess" in n.lower()])

    def test_pseudo_invalide(self):
        for p in ("", "a b", "../x", "x" * 50):
            with self.assertRaises(sources.SourceError):
                sources.pseudo_valide(p)


class TestGarde(unittest.TestCase):
    def test_partie_en_direct_coupe_tout(self):
        g = Garde()
        g.verifier(chess.Board())  # rien en cours : autorisé
        g.mettre_a_jour("chesscom", [_en_direct(adversaire="Rival")])
        with self.assertRaises(FairPlay) as e:
            g.verifier(chess.Board("8/8/8/8/8/8/k7/K7 w - - 0 1"))  # même une autre position
        self.assertIn("Rival", str(e.exception))
        self.assertIn("Chess.com", str(e.exception))
        with self.assertRaises(FairPlay):
            g.verifier()
        g.mettre_a_jour("chesscom", [])  # partie finie
        g.verifier(chess.Board())

    def test_contre_un_bot_autorise(self):
        g = Garde()
        g.mettre_a_jour("chesscom", [_en_direct(contre_ia=True)])
        g.verifier(chess.Board())
        self.assertIsNone(g.partie_en_direct())

    def test_correspondance_bloque_sa_position(self):
        g = Garde()
        b = chess.Board()
        b.push_san("e4")
        g.mettre_a_jour("chesscom", [{"source": "chesscom", "id": "u", "temps_reel": False, "fen": b.fen()}])
        self.assertIsNone(g.partie_en_direct())
        self.assertEqual(g.correspondances(), 1)
        g.verifier(chess.Board())  # autre position : autorisé
        autre = chess.Board(b.fen().replace(" 0 1", " 3 7"))  # mêmes pièces, compteurs différents : bloqué
        with self.assertRaises(FairPlay):
            g.verifier(autre)
        with self.assertRaises(FairPlay):
            g.verifier(b.fen())

    def test_direct_oublie_apres_longtemps(self):
        g = Garde()
        g.mettre_a_jour("chesscom", [_en_direct()])
        g._vu["chesscom"] = time.time() - 5 * 3600
        self.assertIsNone(g.partie_en_direct())


class TestAnalyse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine(threads=2)

    @classmethod
    def tearDownClass(cls):
        cls.engine.close()

    def test_precision(self):
        self.assertAlmostEqual(precision_coup(0), 100, delta=0.01)
        self.assertLess(precision_coup(40), 20)
        self.assertLess(precision_partie([100, 100, 10]), sum([100, 100, 10]) / 3)  # une grosse faute pèse lourd
        self.assertIsNone(precision_partie([]))

    def test_berger(self):
        p = sources._depuis_chesscom(dict(PARTIE_CC, white=dict(PARTIE_CC["white"], username="Rival"),
                                          black=dict(PARTIE_CC["black"], username="ChLiannn")), "ChLiannn")
        d = p.to_dict()
        coups = analyser(self.engine, d, depth=10)
        self.assertEqual(len(coups), 7)
        self.assertEqual(coups[5]["coup"], "Cf6")
        self.assertEqual(coups[5]["verdict"], "gaffe")
        self.assertIn("motif:mat_permis", coups[5]["motifs"])
        self.assertEqual(coups[5]["couleur"], "noirs")
        self.assertEqual(coups[5]["numero"], "3…")
        self.assertEqual(coups[6]["chances_blancs"], 100.0)
        b = bilan(d, coups)
        self.assertEqual(b["camps"]["noirs"]["gaffe"], 1)
        self.assertEqual(b["moments"][0]["ply"], 6)
        self.assertTrue(any("1 gaffe" in t for t in b["phrases"]), b["phrases"])
        self.assertTrue(any("Le tournant : 3… Cf6" in t for t in b["phrases"]), b["phrases"])
        self.assertEqual(len(b["courbe"]), 8)


class TestService(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="niran_parties_"))
        self.base = Base(self.dir / "p.db")
        self.svc = ServiceParties(self.base, Garde(), fabrique_moteur=lambda: Engine(threads=2))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.addCleanup(self.base.fermer)
        self.addCleanup(self.svc.arreter)

    def test_import_et_analyse(self):
        p = sources._depuis_chesscom(PARTIE_CC, "ChLiannn")
        with mock.patch.object(sources, "chesscom_parties", return_value=[p]), \
             mock.patch("parties.service.AUTO_ANALYSE", 0):
            self.assertEqual(self.svc.importer("chesscom", "ChLiannn"), {"trouvees": 1, "nouvelles": 1})
            self.assertEqual(self.svc.importer("chesscom", "ChLiannn")["nouvelles"], 0)  # pas de doublon
        self.assertEqual(self.svc.pseudos()["chesscom"], "ChLiannn")
        self.assertFalse(self.svc.liste()[0]["analysee"])
        with mock.patch("parties.analyse.DEPTH_PARTIE", 10):
            b = self.svc.analyser_maintenant(p.id)
        self.assertEqual(b["camps"]["blancs"]["gaffe"], 0)
        ligne = self.svc.liste()[0]
        self.assertTrue(ligne["analysee"])
        self.assertIsNotNone(ligne["precision"])
        # la gaffe était celle de l'adversaire (les Noirs) : rien n'est noté dans les erreurs du joueur
        self.assertEqual(self.base.c.execute("SELECT COUNT(*) FROM erreurs").fetchone()[0], 0)

    def test_fautes_du_joueur_notees(self):
        p = sources._depuis_chesscom(dict(PARTIE_CC, white=dict(PARTIE_CC["white"], username="Adversaire"),
                                          black=dict(PARTIE_CC["black"], username="ChLiannn")), "ChLiannn")
        self.svc.enregistrer([p])
        self.svc.analyser_maintenant(p.id)
        r = self.base.c.execute("SELECT * FROM erreurs").fetchone()
        self.assertEqual((r["san"], r["verdict"], r["origine"], r["partie_id"]), ("Cf6", "gaffe", "chesscom", p.id))
        self.assertIn("motif:mat_permis", r["etiquettes"])

    def test_partie_sans_resultat_jamais_stockee(self):
        p = sources._depuis_chesscom(PARTIE_CC, "ChLiannn")
        p.resultat = "*"
        self.assertEqual(self.svc.enregistrer([p]), [])

    def test_file_d_attente(self):
        p = sources._depuis_chesscom(PARTIE_CC, "ChLiannn")
        self.svc.enregistrer([p])
        self.svc.demander(p.id)
        for _ in range(200):
            if self.svc.liste()[0]["analysee"]:
                break
            time.sleep(0.1)
        self.assertTrue(self.svc.liste()[0]["analysee"])
        self.assertIsNone(self.svc.etat()["en_cours"])


class TestAPIParties(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = serveur.app.test_client()

    @classmethod
    def tearDownClass(cls):
        services.garde.mettre_a_jour("chesscom", [])
        serveur.fermer()

    def setUp(self):
        services.garde.mettre_a_jour("chesscom", [])
        svc = services.parties_service()
        self.p = sources._depuis_chesscom(PARTIE_CC, "ChLiannn")
        svc.enregistrer([self.p])

    def test_debrief(self):
        svc = services.parties_service()
        with mock.patch("parties.analyse.DEPTH_PARTIE", 10):
            svc.analyser_maintenant(self.p.id)
        r = self.c.get(f"/api/partie?id={self.p.id}").get_json()
        self.assertEqual(len(r["coups"]), 7)
        self.assertEqual(r["coups"][5]["verdict"]["verdict"], "gaffe")
        self.assertTrue(r["coups"][5]["faits"])
        self.assertTrue(r["etat_initial"]["dests"])
        self.assertIn("phrases", r["bilan"])
        self.assertEqual(r["partie"]["adversaire"], "Adversaire")
        liste = self.c.get("/api/parties").get_json()
        self.assertIn(self.p.id, [x["id"] for x in liste["parties"]])

    def test_explication_du_debrief_reprend_le_verdict_enregistre(self):
        import niran_client

        svc = services.parties_service()
        svc.analyser_maintenant(self.p.id)
        d = svc.partie(self.p.id)["analyse"][5]  # 3… Cf6??
        # on « falsifie » le meilleur coup enregistré : l'explication doit suivre l'analyse, pas une nouvelle recherche
        with svc.base.tx() as c:
            a = svc.partie(self.p.id)["analyse"]
            a[5]["meilleur"], a[5]["meilleur_uci"], a[5]["ligne"] = "De7", "d8e7", ["De7"]
            c.execute("UPDATE parties SET analyse = ? WHERE id = ?", (json.dumps(a), self.p.id))
        niran_srv._explications.clear()
        rep = {"resume": "Cf6 laisse Dxf7#.", "points": [], "conseil": "Regarde les menaces."}
        with mock.patch.object(niran_client, "start", side_effect=AssertionError("vraie Niran !")), \
             mock.patch.object(niran_client, "status", return_value={"installed": True, "running": True,
                                                                     "loading": False, "size_total": 0, "gpu": True}), \
             mock.patch.object(niran_client, "chat_json", return_value=rep) as cj:
            r = self.c.post("/api/expliquer", json={"fen": d["fen_avant"], "uci": d["coup_uci"], "partie": self.p.id,
                                                    "ply": 5}).get_json()
            self.assertIn("De7", cj.call_args[0][0][1]["content"])
            self.assertTrue(r["resume"].endswith("Le meilleur coup était De7."))
            # sans repère de partie : Stockfish juge lui-même (g6 ou une autre défense, jamais notre De7 falsifié)
            r2 = self.c.post("/api/expliquer", json={"fen": d["fen_avant"], "uci": d["coup_uci"]}).get_json()
            self.assertNotIn("De7", r2["resume"])

    def test_partie_inconnue(self):
        self.assertEqual(self.c.get("/api/partie?id=chesscom:rien").status_code, 400)

    def test_fairplay_coupe_le_coaching(self):
        services.garde.mettre_a_jour("chesscom", [_en_direct(adversaire="Rival")])
        fen = chess.STARTING_FEN
        for url, data in [("/api/juger", {"fen": fen, "uci": "e2e4"}), ("/api/analyse", {"fen": fen}),
                          ("/api/expliquer", {"fen": fen, "uci": "e2e4"}), ("/api/jouer", {"coups": [], "uci": "e2e4"}),
                          ("/api/etat", {"coups": []})]:
            r = self.c.post(url, json=data)
            self.assertEqual(r.status_code, 423, url)
            self.assertTrue(r.get_json()["fairplay"])
            self.assertIn("Rival", r.get_json()["erreur"])
        self.assertEqual(self.c.get(f"/api/partie?id={self.p.id}").status_code, 423)
        etat = self.c.get("/api/parties/etat").get_json()
        self.assertEqual(etat["direct"], {"site": "Chess.com", "adversaire": "Rival"})
        self.assertNotIn("fen", json.dumps(etat["direct"]))  # rien sur la position
        services.garde.mettre_a_jour("chesscom", [])  # partie finie : tout revient
        self.assertEqual(self.c.post("/api/juger", json={"fen": fen, "uci": "e2e4"}).status_code, 200)

    def test_fairplay_correspondance(self):
        b = chess.Board()
        b.push_san("e4")
        services.garde.mettre_a_jour("chesscom", [{"source": "chesscom", "id": "u", "temps_reel": False,
                                                  "fen": b.fen()}])
        r = self.c.post("/api/analyse", json={"fen": b.fen()})
        self.assertEqual(r.status_code, 423)
        self.assertEqual(self.c.post("/api/etat", json={"coups": ["e2e4"]}).status_code, 423)
        self.assertEqual(self.c.post("/api/analyse", json={"fen": chess.STARTING_FEN}).status_code, 200)

    def test_reglages(self):
        avant = self.c.get("/api/parties").get_json()["pseudos"]["chesscom"]
        self.addCleanup(self.c.post, "/api/reglages", json={"pseudo_chesscom": avant, "suivi": True})
        r = self.c.post("/api/reglages", json={"pseudo_chesscom": "Mon_Pseudo", "suivi": False}).get_json()
        self.assertEqual(r["pseudos"], {"chesscom": "Mon_Pseudo"})  # plus de Lichess
        self.assertFalse(r["suivi"])
        self.assertEqual(self.c.post("/api/reglages", json={"pseudo_chesscom": "a b"}).status_code, 400)

    def test_import_sans_reseau(self):
        r = self.c.post("/api/parties/importer", json={"source": "chesscom", "pseudo": "ChLiannn"})
        self.assertEqual(r.status_code, 400)  # les tests n'ont pas de réseau : message clair, pas de plantage
        r = self.c.post("/api/parties/importer", json={"source": "lichess", "pseudo": "ChLiannn"})
        self.assertEqual(r.get_json()["erreur"], "Site inconnu.")


if __name__ == "__main__":
    unittest.main()
