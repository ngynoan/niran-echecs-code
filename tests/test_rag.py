"""Tests du RAG : base, indexation des fiches, recherche hybride et branchement dans l'API.
Toujours sur une base temporaire, avec de faux vecteurs : ni data/coach.db, ni vrai modèle, ni vraie Niran."""

from __future__ import annotations

import hashlib
import math
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import chess

import app as serveur
import niran_client
from coach.explication import requete_rag
from rag.base import DIM, Base
from rag.indexation import indexer, lire_fiches
from rag.recherche import RAG, rechercher
from tests.test_explication import B, M, V_GAFFE
from serveur import services
from serveur import niran as niran_srv


def _vecteur(texte: str) -> list[float]:
    """Faux vecteur « sac de mots » : deux textes qui partagent des mots sont proches."""
    v = [0.0] * DIM
    for mot in re.findall(r"\w{4,}", texte.lower()):
        v[int(hashlib.md5(mot.encode()).hexdigest(), 16) % DIM] += 1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class FauxEmbeddings:
    def installed(self):
        return True

    def start(self, *a, **k):
        pass

    def documents(self, paires):
        return [_vecteur(t + " " + x) for t, x in paires]

    def requete(self, texte):
        return _vecteur(texte)


class BaseTemporaire(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="niran_rag_"))
        self.base = Base(self.dir / "t.db")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.addCleanup(self.base.fermer)


class TestIndexation(BaseTemporaire):
    def test_fiches_lisibles(self):
        fiches = lire_fiches()
        self.assertGreaterEqual(len(fiches), 34)
        self.assertEqual(len({f.id for f in fiches}), len(fiches), "identifiants de fiches en double")
        for f in fiches:
            self.assertTrue(f.titre and f.texte and f.etiquettes, f.id)

    def test_incremental_et_vecteurs(self):
        b1 = indexer(self.base, None)
        self.assertGreaterEqual(b1["ajoutees"], 34)
        self.assertEqual(self.base.c.execute("SELECT COUNT(*) FROM vec_morceaux").fetchone()[0], 0)
        b2 = indexer(self.base, FauxEmbeddings().documents)  # rien n'a changé, mais les vecteurs manquent
        self.assertEqual(b2["ajoutees"] + b2["modifiees"], 0)
        n = self.base.c.execute("SELECT COUNT(*) FROM morceaux").fetchone()[0]
        self.assertEqual(b2["vecteurs"], n)
        self.assertEqual(indexer(self.base, FauxEmbeddings().documents)["vecteurs"], 0)


class TestRecherche(BaseTemporaire):
    def setUp(self):
        super().setUp()
        self.rag = RAG(self.base, FauxEmbeddings())
        self.rag.indexer()

    def test_par_etiquettes(self):
        res = rechercher(self.base, "", {"motif:fourchette": 1.0})
        self.assertEqual(res[0].fiche_id, "fourchette")
        self.assertIn("etiquettes", res[0].raisons)

    def test_par_mots_sans_accents(self):
        res = rechercher(self.base, "piece clouee contre le roi", [])
        self.assertIn("clouage", [r.fiche_id for r in res])

    def test_hybride_avec_sens(self):
        self.assertTrue(self.rag.pret_vecteurs)
        res = self.rag.rechercher("le roi adverse est coincé sur sa dernière rangée", {}, k=5)
        self.assertTrue(any("sens" in r.raisons for r in res))

    def test_gaffe_cf6_trouve_les_bonnes_fiches(self):
        texte, poids = requete_rag(B, M, V_GAFFE)
        ids = [r.fiche_id for r in self.rag.rechercher(texte, poids, k=2)]
        self.assertTrue({"verification_avant_coup", "point_faible_f7", "echecs_prises_menaces"} & set(ids), ids)
        self.assertNotIn("controle_du_centre", ids)

    def test_notes_font_monter_une_fiche(self):
        avant = {r.fiche_id: r.score for r in rechercher(self.base, "", {"motif:fourchette": 1.0}, k=10)}
        self.base.noter_retour("f", "a1a2", "coup", "debutant", 1, {"resume": "x", "fiches": [{"id": "fourchette"}]},
                               [])
        apres = {r.fiche_id: r.score for r in rechercher(self.base, "", {"motif:fourchette": 1.0}, k=10)}
        self.assertGreater(apres["fourchette"], avant["fourchette"])


class TestBase(BaseTemporaire):
    def test_erreurs(self):
        for i in range(2):
            self.base.noter_erreur("libre", f"fen{i}", "e2e4", "e4", "gaffe", 40, "d4", "d2d4",
                                   ["motif:clouage", "phase:ouverture"])
        self.base.noter_erreur("libre", "fen0", "e2e4", "e4", "gaffe", 40, "d4", "d2d4", ["motif:clouage"])  # doublon
        self.assertEqual(self.base.erreurs_semblables(["motif:clouage", "phase:ouverture"]), {"motif:clouage": 2})
        self.assertEqual(self.base.erreurs_semblables(["motif:clouage"], exclure_fen="fen0"), {"motif:clouage": 1})
        self.assertEqual(self.base.erreurs_semblables(["motif:fourchette"]), {})
        # en débrief, une faute de la même partie (même plus loin) n'est pas « déjà vue »
        with self.base.tx() as c:  # une partie du compte lié (compte par défaut)
            c.execute("INSERT INTO parties (id, source, joueur, couleur, date, blancs, noirs, resultat, score, fin, "
                      "cadence, coups) VALUES ('chesscom:1', 'chesscom', 'ChLiannn', 'blancs', '2026-01-01', "
                      "'ChLiannn', 'X', '1-0', 1, 'mat', 'rapide', 'e2e4')")
        self.base.noter_erreur("chesscom", "fen9", "e2e4", "e4", "gaffe", 40, None, None, ["motif:clouage"],
                               partie_id="chesscom:1")
        self.assertEqual(self.base.erreurs_semblables(["motif:clouage"]), {"motif:clouage": 3})
        self.assertEqual(self.base.erreurs_semblables(["motif:clouage"], exclure_partie="chesscom:1"),
                         {"motif:clouage": 2})

    def test_bonnes_explications(self):
        expl = {"resume": "Bravo", "conseil": "Continue", "fiches": []}
        self.base.noter_retour("f1", "a1a2", "coup", "debutant", 1, expl, ["motif:fourchette", "phase:milieu"])
        self.base.noter_retour("f2", "a1a2", "coup", "debutant", -1, {"resume": "Bof"}, ["motif:fourchette"])
        self.assertEqual(self.base.bonnes_explications(["motif:fourchette"], "debutant"), [expl])
        self.assertEqual(self.base.bonnes_explications(["motif:fourchette"], "avance"), [])
        self.assertEqual(self.base.bonnes_explications(["phase:milieu"], "debutant"), [])  # la phase seule ne suffit pas
        self.assertEqual(self.base.bonnes_explications(["motif:fourchette"], "debutant", exclure=("f1", "a1a2")), [])
        # changer d'avis remplace la note
        self.base.noter_retour("f1", "a1a2", "coup", "debutant", -1, expl, ["motif:fourchette"])
        self.assertEqual(self.base.bonnes_explications(["motif:fourchette"], "debutant"), [])


class TestAPI(unittest.TestCase):
    """Le serveur avec une base temporaire indexée, sans vecteurs, et une fausse Niran."""

    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="niran_rag_api_"))
        cls.ancien = services._rag
        services._rag = RAG(Base(cls.dir / "api.db"), None)
        services._rag.indexer()
        cls.c = serveur.app.test_client()

    @classmethod
    def tearDownClass(cls):
        services._rag.base.fermer()
        services._rag = cls.ancien
        serveur.fermer()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        niran_srv._explications.clear()
        base = services._rag.base
        with base.tx() as c:
            c.execute("DELETE FROM erreurs")
            c.execute("DELETE FROM retours")
        p = mock.patch.object(niran_client, "start", side_effect=AssertionError("vraie Niran lancée !"))
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(niran_client, "status", return_value={
            "installed": True, "running": True, "loading": False, "size_total": 0, "gpu": True})
        p.start()
        self.addCleanup(p.stop)
        self.rep = {"resume": "Cf6 est une gaffe : Dxf7# arrive, g6 l'empêchait.", "points": [{"fait": "F1", "explication": "Mat."}],
                    "conseil": "Vérifie les menaces."}
        p = mock.patch.object(niran_client, "chat_json", return_value=self.rep)
        self.cj = p.start()
        self.addCleanup(p.stop)

    def post(self, url, data, code=200):
        r = self.c.post(url, json=data)
        self.assertEqual(r.status_code, code, r.get_json())
        return r.get_json()

    def test_gaffe_memorisee(self):
        self.post("/api/juger", {"fen": B.fen(), "uci": "g8f6"})
        self.post("/api/juger", {"fen": B.fen(), "uci": "g8f6"})  # pas de doublon
        lignes = services._rag.base.c.execute("SELECT * FROM erreurs").fetchall()
        self.assertEqual(len(lignes), 1)
        self.assertEqual(lignes[0]["verdict"], "gaffe")
        self.assertIn("motif:mat_permis", lignes[0]["etiquettes"])

    def test_bon_coup_pas_memorise(self):
        self.post("/api/juger", {"fen": chess.STARTING_FEN, "uci": "e2e4"})
        self.assertEqual(services._rag.base.c.execute("SELECT COUNT(*) FROM erreurs").fetchone()[0], 0)

    def test_fiches_et_rappel_dans_l_explication(self):
        # une erreur passée du même type, sur une autre position
        services._rag.base.noter_erreur("libre", "autre fen", "a1a2", "Ta2", "gaffe", 50, None, None,
                                       ["motif:mat_permis"])
        r = self.post("/api/expliquer", {"fen": B.fen(), "uci": "g8f6"})
        self.assertEqual(r["source"], "niran")
        self.assertTrue(r["fiches"])
        self.assertEqual(r["rappel"], {"motif:mat_permis": 1})
        consigne = self.cj.call_args[0][0][1]["content"]
        self.assertIn("bibliothèque de fiches", consigne)
        self.assertIn("laisser un mat à l'adversaire (1 fois déjà)", consigne)
        self.assertIn(r["fiches"][0]["titre"], consigne)

    def test_retours(self):
        d = {"fen": B.fen(), "uci": "g8f6", "niveau": "debutant", "mode": "coup"}
        self.post("/api/retour", {**d, "note": 1}, 400)  # pas encore d'explication en mémoire
        self.post("/api/expliquer", d)
        self.post("/api/retour", {**d, "note": 1})
        r = services._rag.base.c.execute("SELECT * FROM retours").fetchone()
        self.assertEqual((r["note"], r["resume"]), (1, self.rep["resume"]))
        self.assertTrue(r["fiches"])
        # 👎 : la note change, et la prochaine demande refait une explication
        self.post("/api/retour", {**d, "note": -1})
        self.assertEqual(services._rag.base.c.execute("SELECT note FROM retours").fetchone()[0], -1)
        self.post("/api/expliquer", {**d, "essai": 1})
        self.assertEqual(self.cj.call_count, 2)
        self.assertAlmostEqual(self.cj.call_args[0][3], 0.5)

    def test_bibliotheque(self):
        r = self.c.get("/api/bibliotheque?q=clouage&tags=motif:clouage").get_json()
        self.assertEqual(r["resultats"][0]["id"], "clouage")
        self.assertFalse(r["vecteurs"])


if __name__ == "__main__":
    unittest.main()
