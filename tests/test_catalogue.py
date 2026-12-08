"""Onglet « Ouvertures » : catalogue (attaques, défenses, jaquettes, variantes, tes ouvertures, priorité), fiche
d'une famille du livre et routes avec la garde fair-play. Sans réseau, sans data/coach.db."""

from __future__ import annotations

import unittest

import chess

import app as serveur
from moteur.ouvertures_base import OUVERTURES
from ouvertures.catalogue import FAITS_PAR_COUP, NB_VARIANTES, catalogue, fiche, idees, presentation
from ouvertures.catalogue import variantes as toutes_variantes
from ouvertures.livre import livre
from rag.indexation import lire_fiches
from serveur import services


def groupe_rep(famille_en: str, **autres) -> dict:
    """Une famille de « Mon répertoire », comme repertoire() la rend."""
    g = {"famille_en": famille_en, "famille": famille_en, "parties": 3, "score": 67, "precision": 81.5,
         "fautes_total": 0, "sortie_mediane": 5}
    g.update(autres)
    return g


class TestCatalogue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lv = livre()
        cls.c = catalogue(cls.lv, {})

    def test_toutes_les_ouvertures(self):
        o = self.c["ouvertures"]
        self.assertGreater(len(o), len(OUVERTURES))  # les ouvertures choisies, puis le reste du livre
        attaques = [x for x in o if x["categorie"] == "attaque"]
        self.assertTrue(attaques and all(x["camp"] == "blancs" and x["groupe"] == "Avec les Blancs" for x in attaques))
        self.assertTrue(all(x["camp"] == "noirs" for x in o if x["categorie"] == "defense"))

    def test_beaucoup_d_ouvertures_toutes_dans_le_livre(self):
        o = [x for x in self.c["ouvertures"] if not x.get("livre")]  # les ouvertures choisies
        self.assertEqual(len(o), len(OUVERTURES))
        par_groupe = {g: sum(x["groupe"] == g for x in o) for g in ("Avec les Blancs", "Contre 1.e4", "Contre 1.d4")}
        self.assertEqual(sum(par_groupe.values()), len(o))
        groupes = {x["groupe"] for x in self.c["ouvertures"]}  # l'interface a une section pour chacun
        self.assertEqual(groupes, {"Avec les Blancs", "Contre 1.e4", "Contre 1.d4", "Contre les autres coups"})
        self.assertTrue(all(n >= 20 for n in par_groupe.values()), par_groupe)
        self.assertEqual(len({x["nom"] for x in o}), len(o))            # noms uniques
        self.assertEqual(len({x["position"] for x in o}), len(o))       # pas deux fois la même position
        for x in o:
            self.assertTrue(x["eco"] and x["lignes"] > 0, x["nom"])    # reconnue par le livre, avec de la théorie

    def test_jaquette_et_coups(self):
        it = next(x for x in self.c["ouvertures"] if x["nom"] == "Partie italienne")
        b = chess.Board()
        for u in it["coups"]:
            b.push_uci(u)
        self.assertEqual(it["position"], b.board_fen())
        self.assertEqual(it["dernier"], "f1c4")
        self.assertEqual(it["san"], "1. e4 e5 2. Cf3 Cc6 3. Fc4")  # notation française
        self.assertEqual(it["eco"], "C50")

    def test_lignes_et_variantes(self):
        for o in self.c["ouvertures"]:
            self.assertGreater(o["lignes"], 0, o["nom"])  # même le Système de Londres, qui quitte la base à e3
            self.assertLessEqual(len(o["variantes"]), NB_VARIANTES)
            noms = [v["nom"] for v in o["variantes"]]
            self.assertEqual(len(noms), len(set(noms)), o["nom"])
            self.assertNotIn(o["nom"], noms)
            for v in o["variantes"]:
                b = chess.Board()
                for u in v["coups"]:
                    b.push_uci(u)
                self.assertEqual(v["position"], b.board_fen())
        fr = next(x for x in self.c["ouvertures"] if x["nom"] == "Défense française")
        lignes = [v["lignes"] for v in fr["variantes"]]
        self.assertEqual(lignes, sorted(lignes, reverse=True))  # les plus fournies d'abord
        self.assertEqual(fr["variantes"][0]["nom"], "Défense française : variante Paulsen")

    def test_tout_le_livre_est_au_catalogue(self):
        o = self.c["ouvertures"]
        self.assertEqual({x["famille_en"] for x in o}, {f["famille_en"] for f in self.lv.familles()})
        self.assertEqual(len({(x["famille_en"], x["camp"], x["nom"]) for x in o}), len(o))  # pas de doublon
        par = {x["famille_en"]: x for x in o if x.get("livre")}
        self.assertEqual((par["Zukertort Defense"]["groupe"], par["Zukertort Defense"]["camp"]),
                         ("Contre les autres coups", "noirs"))  # 1.Cf3 Cc6 : ni contre 1.e4 ni contre 1.d4
        self.assertTrue(all(x["famille"] for x in o))  # le nom de la famille en clair (pour la recherche)
        self.assertNotIn("familles", self.c)

    def test_toutes_les_variantes(self):
        fr = next(x for x in self.c["ouvertures"] if x["nom"] == "Défense française")
        tout = toutes_variantes(self.lv, fr["coups"], "noirs")
        self.assertEqual(len(tout), fr["variantes_total"])
        self.assertGreater(len(tout), NB_VARIANTES)
        self.assertEqual([v["nom"] for v in tout[:NB_VARIANTES]], [v["nom"] for v in fr["variantes"]])
        with self.assertRaises(ValueError):
            toutes_variantes(self.lv, ["e2e5"], "noirs")

    def test_sans_parties(self):
        self.assertEqual(self.c["miennes"], [])
        self.assertIsNone(self.c["priorite"])
        self.assertTrue(all(o["moi"] is None for o in self.c["ouvertures"]))

    def test_tes_ouvertures_et_priorite(self):
        rep = {"blancs": [groupe_rep("Italian Game", parties=5, fautes_total=1),
                          groupe_rep("Hors du livre", parties=9)],
               "noirs": [groupe_rep("French Defense", parties=2, score=25, fautes_total=3)]}
        c = catalogue(self.lv, rep)
        self.assertEqual([m["nom"] for m in c["miennes"]], ["Partie italienne", "Défense française"])
        self.assertEqual([m["camp"] for m in c["miennes"]], ["blancs", "noirs"])
        self.assertEqual(c["priorite"]["nom"], "Défense française")  # le plus de fautes d'ouverture
        fr = next(x for x in c["ouvertures"] if x["nom"] == "Défense française")
        self.assertEqual(fr["moi"]["parties"], 2)
        it = next(x for x in c["ouvertures"] if x["nom"] == "Partie italienne")
        self.assertEqual(it["moi"]["fautes_total"], 1)

    def test_priorite_sans_faute(self):
        rep = {"blancs": [groupe_rep("Italian Game", score=80), groupe_rep("Ruy Lopez", score=30)]}
        self.assertEqual(catalogue(self.lv, rep)["priorite"]["famille_en"], "Ruy Lopez")
        rep = {"blancs": [groupe_rep("Italian Game", score=80)]}
        self.assertIsNone(catalogue(self.lv, rep)["priorite"])  # tout va bien : l'ouverture du jour à la place

    def test_fiche(self):
        f = fiche(self.lv, {"noirs": [groupe_rep("Sicilian Defense", parties=4)]}, "Sicilian Defense", "noirs")
        self.assertEqual(f["nom"], "Défense sicilienne")
        self.assertEqual(f["categorie"], "defense")
        self.assertEqual(f["moi"]["parties"], 4)
        self.assertIsNone(fiche(self.lv, {}, "Sicilian Defense", "blancs")["moi"])
        self.assertIsNone(fiche(self.lv, {}, "Rien", "blancs"))
        self.assertIsNone(fiche(self.lv, {}, "Sicilian Defense", "rouges"))


class TestPresentation(unittest.TestCase):
    def test_coup_par_coup(self):
        b = chess.Board()
        coups = [b.push_san(s).uci() for s in "e4 e6 d4 d5 Nc3 Bb4".split()]
        p = presentation(livre(), coups)
        self.assertEqual([e["san"] for e in p], ["e4", "e6", "d4", "d5", "Cc3", "Fb4"])
        self.assertEqual([e["numero"] for e in p], ["1.", "1…", "2.", "2…", "3.", "3…"])
        self.assertEqual([e["joueur"] for e in p], ["blancs", "noirs"] * 3)
        self.assertEqual(p[-1]["position"], b.board_fen())
        self.assertEqual(p[1]["nom"], "Défense française")
        self.assertEqual(p[-1]["nom"], "Défense française : variante Winawer")
        self.assertTrue(all(len(e["faits"]) <= FAITS_PAR_COUP for e in p))
        self.assertIn("Cloue", p[-1]["faits"][0]["texte"])  # le fait vient de python-chess
        self.assertIn("c3", p[-1]["faits"][0]["cases"])

    def test_nom_seulement_quand_il_change(self):
        b = chess.Board()
        coups = [b.push_san(s).uci() for s in "e4 e5 Nf3 Nc6 Bc4".split()]
        noms = [e["nom"] for e in presentation(livre(), coups)]
        self.assertEqual(len([n for n in noms if n]), len({n for n in noms if n}))

    def test_coup_illegal(self):
        with self.assertRaises(ValueError):
            presentation(livre(), ["e2e5"])

    def test_idees(self):
        fs = lire_fiches()
        i = idees("French Defense", fs)
        self.assertEqual(i["id"], "idees_francaise")
        self.assertNotIn("\n\n", i["texte"])  # le premier paragraphe seulement
        self.assertIsNone(idees("Rien", fs))
        self.assertIsNone(idees("", fs))


class TestAPICatalogue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = serveur.app.test_client()

    def setUp(self):
        services.garde.mettre_a_jour("chesscom", [])
        self.addCleanup(services.garde.mettre_a_jour, "chesscom", [])

    def test_routes(self):
        r = self.c.get("/api/ouvertures/catalogue").get_json()
        self.assertEqual(len([o for o in r["ouvertures"] if not o.get("livre")]), len(OUVERTURES))
        v = self.c.post("/api/ouvertures/variantes", json={"coups": ["e2e4", "e7e6"], "camp": "noirs"}).get_json()
        self.assertGreater(len(v["variantes"]), NB_VARIANTES)
        self.assertEqual(self.c.post("/api/ouvertures/variantes", json={"coups": ["e2e5"]}).status_code, 400)
        f = self.c.get("/api/ouvertures/fiche?famille=French Defense&camp=noirs").get_json()
        self.assertEqual(f["nom"], "Défense française")
        self.assertEqual(self.c.get("/api/ouvertures/fiche?famille=Rien&camp=noirs").status_code, 400)
        r = self.c.post("/api/ouvertures/presentation", json={"coups": f["coups"], "famille_en": "French Defense"})
        self.assertEqual(len(r.get_json()["coups"]), len(f["coups"]))
        self.assertEqual(r.get_json()["idees"]["id"], "idees_francaise")
        self.assertEqual(self.c.post("/api/ouvertures/presentation", json={"coups": ["e2e5"]}).status_code, 400)

    def test_page(self):
        page = self.c.get("/").get_data(as_text=True)
        for id_ in ("o-ouvertures", "vue-ouvertures", "ouv-recherche", "ouv-priorite", "ouv-fiche", "b-vers-ouvertures"):
            self.assertIn(f'id="{id_}"', page)

    def test_fairplay(self):
        services.garde.mettre_a_jour("chesscom", [{"source": "chesscom", "id": "x", "temps_reel": True,
                                                 "fen": chess.STARTING_FEN, "adversaire": "Rival"}])
        for url in ("/api/ouvertures/catalogue", "/api/ouvertures/fiche?famille=French Defense&camp=noirs"):
            self.assertEqual(self.c.get(url).status_code, 423, url)
        r = self.c.post("/api/ouvertures/presentation", json={"coups": ["e2e4"], "famille_en": "French Defense"})
        self.assertEqual(r.status_code, 423)
        r = self.c.post("/api/ouvertures/variantes", json={"coups": ["e2e4"], "camp": "noirs"})
        self.assertEqual(r.status_code, 423)


if __name__ == "__main__":
    unittest.main()
