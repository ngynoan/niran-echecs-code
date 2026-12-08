"""Étape 5 : exercices tirés des fautes (répétition espacée), finales contre Stockfish, profil, plan de la semaine,
discussion avec Niran (SIMULÉE) et garde fair-play. Base temporaire, sans réseau."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import chess

import app as serveur
import niran_client
from coach import discussion
from moteur.stockfish import Engine
from progres import exercices as ex_mod
from progres import finales, plan
from progres.exercices import Exercices
from progres.profil import profil
from rag.base import Base
from serveur import niran as niran_srv
from serveur import services

# 1.e4 e5 2.Dh5 Cc6 3.Fc4 : les Noirs ont joué 3…Cf6?? (Dxf7#) ; il fallait 3…g6 (ou De7)
B = chess.Board()
for s in ["e4", "e5", "Qh5", "Nc6", "Bc4"]:
    B.push_san(s)
FEN = B.fen()
NIRAN_PRETE = {"installed": True, "running": True, "loading": False, "size_total": 0, "gpu": True}


def noter(base: Base, fen=FEN, uci="g8f6", verdict="gaffe", tags=("motif:mat_permis",), partie=None):
    base.noter_erreur("libre" if not partie else "chesscom", fen, uci, "Cf6", verdict, 60.0, "g6", "g7g6",
                      list(tags), partie_id=partie, date="2026-01-01T10:00:00")


class TestExercices(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="niran_ex_"))
        self.base = Base(self.dir / "e.db")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.addCleanup(self.base.fermer)
        self.ex = Exercices(self.base)

    def test_seules_les_erreurs_et_gaffes(self):
        noter(self.base)
        noter(self.base, fen=chess.STARTING_FEN, uci="a2a3", verdict="imprecision")
        self.assertEqual([x["fen"] for x in self.ex.a_faire()], [FEN])
        self.assertEqual(self.ex.a_faire()[0]["trait"], "noirs")
        self.assertNotIn("solution", self.ex.a_faire()[0])  # la liste ne donne pas la réponse
        self.assertEqual(self.ex.exercice(FEN)["solution_uci"], "g7g6")
        noter(self.base, uci="d7d6", verdict="erreur")  # même position, autre faute : un seul exercice
        self.assertEqual(self.ex.bilan()["total"], 1)

    def test_repetition_espacee(self):
        noter(self.base)
        auj = date.today()
        r = self.ex.reponse(FEN, True)
        self.assertEqual((r["boite"], r["prochaine"]), (1, (auj + timedelta(days=1)).isoformat()))
        self.assertEqual(self.ex.a_faire(), [])  # revient demain
        with mock.patch.object(ex_mod, "_aujourdhui", return_value=auj + timedelta(days=1)):
            self.assertEqual(len(self.ex.a_faire()), 1)
            self.assertEqual(self.ex.reponse(FEN, True)["jours"], 3)
            self.assertEqual(self.ex.reponse(FEN, False), {"boite": 0, "jours": 1, "prochaine":
                                                           (auj + timedelta(days=2)).isoformat()})
        b = self.ex.bilan()
        self.assertEqual((b["essais"], b["reussites"]), (3, 2))

    def test_filtre_par_motif_et_indice(self):
        noter(self.base)
        self.assertEqual(len(self.ex.a_faire(motif="motif:mat_permis")), 1)
        self.assertEqual(self.ex.a_faire(motif="motif:fourchette"), [])
        self.assertTrue(Exercices.indice(FEN, "g7g6"))
        self.assertNotIn("g6", Exercices.indice(FEN, "g7g6"))  # un indice, pas la réponse


class TestFinales(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine(threads=2)

    @classmethod
    def tearDownClass(cls):
        cls.engine.close()

    def test_positions_verifiees_par_stockfish(self):
        for f in finales.FINALES:
            b = chess.Board(f["fen"])
            self.assertTrue(b.is_valid(), f["id"])
            self.assertEqual(b.turn == chess.WHITE, f["camp"] == "blancs", f["id"])  # le joueur commence
            ln = self.engine.analyse(b, depth=20)[0]
            moi = 1 if f["camp"] == "blancs" else -1
            if f["objectif"] == "gagner":
                self.assertTrue((ln.mate or 0) * moi > 0 or (ln.cp or 0) * moi > 400, f["id"])
            else:
                self.assertTrue(ln.mate is None and abs(ln.cp) < 100, f["id"])

    def test_bilan(self):
        f = finales.PAR_ID["roi_dame"]
        mat = chess.Board("4k3/4Q3/4K3/8/8/8/8/8 b - - 0 1")
        self.assertTrue(mat.is_checkmate())
        self.assertTrue(finales.bilan(f, mat, None, None, 10, False)["reussi"])
        pat = chess.Board("k7/2Q5/1K6/8/8/8/8/8 b - - 0 1")
        r = finales.bilan(f, pat, None, None, 10, False)
        self.assertTrue(r["fini"] and not r["reussi"])
        self.assertFalse(finales.bilan(f, chess.Board(f["fen"]), None, 8, 1, False)["fini"])
        lucena = finales.PAR_ID["lucena"]
        b = chess.Board(lucena["fen"])
        self.assertTrue(finales.bilan(lucena, b, 20, None, 3, False)["fini"])          # le gain a filé
        self.assertTrue(finales.bilan(lucena, b, 700, None, 3, True)["reussi"])        # promu, toujours gagnant
        ph = finales.PAR_ID["philidor"]
        b = chess.Board(ph["fen"])
        self.assertFalse(finales.bilan(ph, b, 0, None, 5, False)["fini"])
        self.assertTrue(finales.bilan(ph, b, 0, None, finales.TENIR, False)["reussi"])
        self.assertFalse(finales.bilan(ph, b, None, 12, 5, False)["reussi"])           # mat trouvé par les Blancs


def partie(i, couleur, score, precision=80.0, phase_fautes="milieu", courbe=None, cadence="rapide", fin="mat"):
    analyse = []
    for k in range(30):
        c = "blancs" if k % 2 == 0 else "noirs"
        ph = "ouverture" if k < 10 else "milieu" if k < 24 else "finale"
        grave = c == couleur and ph == phase_fautes and k in (12, 13, 24, 25)
        analyse.append({"couleur": c, "phase": ph, "precision": 40.0 if grave else precision,
                        "verdict": "gaffe" if grave else "bon"})
    return {"id": f"p{i}", "date": f"2026-01-{i + 1:02d}", "couleur": couleur, "score": score, "cadence": cadence,
            "fin": fin, "analyse": analyse,
            "bilan": {"camps": {couleur: {"precision": precision}, ("noirs" if couleur == "blancs" else "blancs"):
                                {"precision": 70}}, "courbe": courbe or [50, 55, 60, 50]}}


class TestProfilEtPlan(unittest.TestCase):
    def test_profil(self):
        ps = [partie(i, "blancs" if i % 2 else "noirs", 1 if i < 4 else 0, precision=70 + i) for i in range(8)]
        ps.append(partie(8, "blancs", 0.5, courbe=[50, 90, 60, 50], fin="temps écoulé"))
        p = profil(ps, Counter({"motif:mat_permis": 3, "motif:clouage": 1, "trait:blancs": 9}),
                   {"total": 0, "a_faire": 0})
        self.assertEqual(p["parties"], 9)
        self.assertEqual(p["resultats"], {"gagnees": 4, "nulles": 1, "perdues": 4})
        self.assertEqual(p["phase_faible"], "milieu")
        self.assertEqual(p["motifs"][0]["motif"], "motif:mat_permis")
        self.assertEqual(len(p["motifs"]), 2)  # seulement les motifs de faute connus
        self.assertEqual([x["id"] for x in p["non_converties"]], ["p8"])
        self.assertIsNotNone(p["tendance"])
        self.assertTrue(any("milieu de partie" in t for t in p["a_travailler"]))

    def test_profil_vide(self):
        p = profil([], Counter(), {"total": 0, "a_faire": 0})
        self.assertEqual((p["parties"], p["score"], p["forces"], p["a_travailler"]), (0, None, [], []))

    def test_plan(self):
        ps = [partie(i, "blancs", 0) for i in range(4)]
        p = profil(ps, Counter({"motif:mat_permis": 3}), {"total": 5, "a_faire": 2})
        rep = {"blancs": [{"famille": "Partie italienne", "famille_en": "Italian Game", "etiquette": "x",
                           "parties": 3, "score": 20}], "noirs": []}
        fins = [{**f, "reussie": f["id"] == "roi_dame"} for f in finales.liste()]
        pl = plan.generer("2026-S10", p, rep, fins, {"id": "verification_avant_coup", "titre": "Vérifier"})
        self.assertEqual(len(pl["jours"]), 7)
        types = [t["action"]["type"] for j in pl["jours"] for t in j["taches"]]
        self.assertEqual(types.count("exercices"), 9)  # chaque jour + le motif du lundi + mardi (milieu faible)
        self.assertEqual(p["phase_faible"], "milieu")
        self.assertIn({"type": "fiche", "id": "verification_avant_coup"}, [t["action"] for t in pl["jours"][0]["taches"]])
        ouv = [t["action"] for j in pl["jours"] for t in j["taches"] if t["action"]["type"] == "ouverture"]
        self.assertIn({"type": "ouverture", "famille_en": "Italian Game", "couleur": "blancs"}, ouv)
        fin_ids = [t["action"]["id"] for j in pl["jours"] for t in j["taches"] if t["action"]["type"] == "finale"]
        self.assertNotIn("roi_dame", fin_ids)  # déjà réussie
        ids = [t["id"] for j in pl["jours"] for t in j["taches"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(plan.semaine(date(2026, 3, 4)), "2026-S10")


class TestDiscussion(unittest.TestCase):
    FICHES = [{"id": "petrov", "titre": "Petrov", "texte": "Après 3.Cxe5, 3…Cxe4 ? perd à cause de 4.De2."}]

    def test_nettoyer(self):
        t, n = discussion.nettoyer("Joue 4.De2 ! Ensuite Fb5 gagne. Pense à la case e5. Vous verrez.",
                                   "3.Cxe5 Cxe4 4.De2 e5")
        self.assertEqual((t, n), ("Joue 4.De2 ! Pense à la case e5.", 2))

    def test_repondre(self):
        demandes = []

        def ask(messages, schema, n):
            demandes.append(messages)
            return {"reponse": "Dans la Petrov, ne prends pas e4 trop tôt : 4.De2 punit. Puis Fg5 gagne tout."}

        r = discussion.repondre("La Petrov ?", [{"role": "user", "texte": "bonjour"}], self.FICHES,
                                {"parties": 0}, "", ask)
        self.assertEqual(r["reponse"], "Dans la Petrov, ne prends pas e4 trop tôt : 4.De2 punit.")
        self.assertEqual(r["retirees"], 1)
        consigne = demandes[0][-1]["content"]
        self.assertIn("Petrov", consigne)
        self.assertIn("Aucune partie importée", consigne)
        self.assertEqual(demandes[0][1], {"role": "user", "content": "bonjour"})


class TestAPIProgres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = serveur.app.test_client()

    @classmethod
    def tearDownClass(cls):
        serveur.fermer()

    def setUp(self):
        services.garde.mettre_a_jour("chesscom", [])
        self.addCleanup(services.garde.mettre_a_jour, "chesscom", [])
        noter(services.rag_service().base)

    def test_progres(self):
        r = self.c.get("/api/progres").get_json()
        self.assertIn("forces", r["profil"])
        self.assertEqual(len(r["plan"]["jours"]), 7)
        self.assertEqual(len(r["finales"]), len(finales.FINALES))
        t = r["plan"]["jours"][0]["taches"][0]
        p = self.c.post("/api/plan/cocher", json={"id": t["id"], "fait": True}).get_json()
        self.assertTrue(p["jours"][0]["taches"][0]["fait"])
        self.assertTrue(self.c.get("/api/progres").get_json()["plan"]["jours"][0]["taches"][0]["fait"])  # gardé

    def test_exercice(self):
        r = self.c.get("/api/exercices").get_json()
        self.assertIn(FEN, [x["fen"] for x in r["exercices"]])
        self.assertTrue(self.c.get(f"/api/exercices/indice?fen={FEN}").get_json()["indice"])
        mauvais = self.c.post("/api/exercices/repondre", json={"fen": FEN, "uci": "g8f6"}).get_json()
        self.assertFalse(mauvais["exercice"]["reussi"])
        self.assertEqual(mauvais["verdict"], "gaffe")
        bon = self.c.post("/api/exercices/repondre", json={"fen": FEN, "uci": "g7g6"}).get_json()
        self.assertTrue(bon["exercice"]["reussi"])
        self.assertEqual(bon["exercice"]["jours"], 1)

    def test_finale(self):
        f = finales.PAR_ID["roi_dame"]
        r = self.c.post("/api/finales/coup", json={"id": "roi_dame", "coups": ["e1e2"]}).get_json()
        self.assertFalse(r["fini"])
        b = chess.Board(f["fen"])
        b.push_uci("e1e2")
        self.assertIn(chess.Move.from_uci(r["uci"]), b.legal_moves)  # Stockfish répond
        r = self.c.post("/api/finales/coup", json={"id": "philidor", "coups": ["e8f8"]}).get_json()
        self.assertFalse(r["fini"])  # la défense tient ; Stockfish (Blancs) répond
        self.assertTrue(r["uci"])
        self.assertEqual(self.c.post("/api/finales/coup", json={"id": "rien"}).status_code, 400)

    def test_discussion(self):
        rep = {"reponse": "Développe tes pièces et roque tôt."}
        with mock.patch.object(niran_client, "start", side_effect=AssertionError("vraie Niran !")), \
             mock.patch.object(niran_client, "status", return_value=NIRAN_PRETE), \
             mock.patch.object(niran_client, "chat_json", return_value=rep) as cj:
            r = self.c.post("/api/discussion", json={"question": "Comment bien commencer une partie ?",
                                                    "fen": FEN}).get_json()
            self.assertEqual(r["reponse"], "Développe tes pièces et roque tôt.")
            consigne = cj.call_args[0][0][-1]["content"]
            self.assertIn("Meilleur coup selon Stockfish", consigne)  # faits de la position demandée
        with mock.patch.object(niran_client, "status", return_value={**NIRAN_PRETE, "running": False}), \
             mock.patch.object(niran_srv, "reveiller"):
            r = self.c.post("/api/discussion", json={"question": "Le clouage ?"}).get_json()
            self.assertEqual(r["source"], "fiches")
        self.assertEqual(self.c.post("/api/discussion", json={"question": " "}).status_code, 400)

    def test_fairplay(self):
        services.garde.mettre_a_jour("chesscom", [{"source": "chesscom", "id": "x", "temps_reel": True,
                                                 "fen": chess.STARTING_FEN, "adversaire": "Rival"}])
        for url in ("/api/progres", "/api/exercices", f"/api/exercices/indice?fen={FEN}",
                    "/api/fiche?id=controle_du_centre"):
            self.assertEqual(self.c.get(url).status_code, 423, url)
        for url, data in [("/api/exercices/repondre", {"fen": FEN, "uci": "g7g6"}),
                          ("/api/finales/coup", {"id": "roi_dame", "coups": []}),
                          ("/api/discussion", {"question": "Que jouer ?"}),
                          ("/api/plan/cocher", {"id": "0-0", "fait": True})]:
            self.assertEqual(self.c.post(url, json=data).status_code, 423, url)


if __name__ == "__main__":
    unittest.main()
