"""Explications de Niran : consignes envoyées, garde-fous, repli. Niran est SIMULÉE (aucun moteur lancé)."""

from __future__ import annotations

import unittest
from unittest import mock

import chess

import app as serveur
import niran_client
from coach.explication import expliquer, repli
from moteur.stockfish import Line
from moteur.verdict import Verdict
from serveur import niran as niran_srv

# 1.e4 e5 2.Dh5 Cc6 3.Fc4 Cf6?? (permet Dxf7#)
B = chess.Board()
for s in ["e4", "e5", "Qh5", "Nc6", "Bc4"]:
    B.push_san(s)
M = B.parse_san("Nf6")
V_GAFFE = Verdict(coup="Cf6", coup_uci="g8f6", verdict="gaffe", libelle="Gaffe", perte=54.0, chances_avant=45.0,
                  chances_apres=0.0, eval_avant=Line(cp=50, mate=None), eval_apres=Line(cp=None, mate=1),
                  meilleur="g6", meilleur_uci="g7g6", ligne=["g6", "Df3", "Cf6"])


class FausseNiran:
    """Enregistre la demande et renvoie la réponse prévue."""

    def __init__(self, rep: dict):
        self.rep, self.messages, self.schema = rep, None, None

    def __call__(self, messages, schema, max_tokens):
        self.messages, self.schema = messages, schema
        return self.rep


class TestExplication(unittest.TestCase):
    def test_consigne_sans_echiquier_brut(self):
        n = FausseNiran({"resume": "Ce coup laisse le mat.", "points": [], "conseil": "Regarde les menaces."})
        expliquer(B, M, V_GAFFE, "debutant", n)
        texte = n.messages[0]["content"] + n.messages[1]["content"]
        self.assertNotIn(B.fen().split()[0], texte)            # jamais la position brute
        self.assertIn("Dxf7#", texte)                           # les faits, eux, y sont
        self.assertIn("Gaffe", texte)
        self.assertIn("DÉBUTANT", texte)
        self.assertEqual(n.schema["properties"]["points"]["items"]["properties"]["fait"]["enum"][0], "F1")

    def test_reponse_propre_conservee(self):
        n = FausseNiran({"resume": "Cf6 développe, mais oublie la menace sur f7.",
                         "points": [{"fait": "F1", "explication": "Après Dxf7, le roi n'a plus de case : c'est mat."}],
                         "conseil": "Avant de jouer, regarde les échecs de l'adversaire."})
        r = expliquer(B, M, V_GAFFE, "debutant", n)
        self.assertEqual(r["source"], "niran")
        self.assertEqual(r["retirees"], 0)
        self.assertEqual(r["points"][0]["type"], "mat_permis")
        self.assertIn("f7", r["resume"])

    def test_case_inventee_retiree(self):
        n = FausseNiran({"resume": "Cf6 est une gaffe. Le fou en b7 est aussi menacé.",
                         "points": [{"fait": "F1", "explication": "La dame va en a5."}], "conseil": ""})
        r = expliquer(B, M, V_GAFFE, "debutant", n)
        self.assertNotIn("b7", r["resume"])
        self.assertIn("gaffe", r["resume"])
        self.assertEqual(r["points"][0]["explication"], "")      # retirée : la page montre le fait exact
        self.assertEqual(r["retirees"], 2)

    def test_contradiction_avec_stockfish_retiree(self):
        n = FausseNiran({"resume": "Excellent coup, bravo !", "points": [], "conseil": ""})
        r = expliquer(B, M, V_GAFFE, "debutant", n)
        self.assertNotIn("Excellent", r["resume"])
        self.assertTrue(r["resume"])  # résumé sûr à la place

    def test_vouvoiement_retire_et_conseil_sur(self):
        n = FausseNiran({"resume": "Cf6 laisse Dxf7#. Concentrez-vous sur vos menaces.", "points": [],
                         "conseil": "Vérifiez votre roi."})
        r = expliquer(B, M, V_GAFFE, "debutant", n)
        self.assertEqual(r["resume"], "Cf6 laisse Dxf7#. Le meilleur coup était g6.")
        self.assertIn("échecs, prises et menaces", r["conseil"])  # principe sûr à la place

    def test_meilleur_coup_toujours_cite(self):
        n = FausseNiran({"resume": "Cf6 laisse le mat.", "points": [], "conseil": "Regarde les menaces."})
        self.assertTrue(expliquer(B, M, V_GAFFE, "debutant", n)["resume"].endswith("Le meilleur coup était g6."))
        n = FausseNiran({"resume": "Cf6 laisse le mat, g6 l'empêchait.", "points": [], "conseil": "Regarde."})
        self.assertNotIn("Le meilleur coup était", expliquer(B, M, V_GAFFE, "debutant", n)["resume"])  # déjà cité

    def test_erreur_de_roi_retiree(self):
        # Cf6 met en danger le roi du joueur : parler du « roi adverse » est une erreur de point de vue
        n = FausseNiran({"resume": "Cf6 laisse Dxf7#. Cette position met en péril le roi adverse.", "points": [
            {"fait": "F1", "explication": "Le roi de l'adversaire est exposé."}], "conseil": "Protège ton roi."})
        r = expliquer(B, M, V_GAFFE, "debutant", n)
        self.assertNotIn("adverse", r["resume"])
        self.assertEqual(r["points"][0]["explication"], "")
        # mais quand le coup attaque le roi adverse, l'expression est juste
        b = chess.Board("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1")
        m = b.parse_san("Ra8")
        v = Verdict(coup="Ta8#", coup_uci="a1a8", verdict="excellent", libelle="Excellent", perte=0,
                    chances_avant=99, chances_apres=100, eval_avant=Line(cp=None, mate=1),
                    eval_apres=Line(cp=None, mate=0), meilleur="Ta8#", meilleur_uci="a1a8", ligne=[])
        n = FausseNiran({"resume": "Ta8# met le roi adverse mat.", "points": [], "conseil": "Cherche les échecs."})
        self.assertIn("roi adverse", expliquer(b, m, v, "debutant", n)["resume"])

    def test_case_en_majuscule_normalisee(self):
        n = FausseNiran({"resume": "G6 ferme la diagonale.", "points": [], "conseil": "Regarde f7."})
        r = expliquer(B, M, V_GAFFE, "debutant", n)
        self.assertEqual(r["resume"], "g6 ferme la diagonale.")

    def test_mauvais_coup_ce_qu_il_coute_d_abord(self):
        n = FausseNiran({"resume": "Gaffe.", "points": [], "conseil": "Regarde."})
        expliquer(B, M, V_GAFFE, "debutant", n)
        lignes = [l for l in n.messages[1]["content"].splitlines() if l[:1] == "F" and l[1:2].isdigit()]
        self.assertTrue(all("[coûte]" in l for l in lignes))  # mat permis : seul ce qui coûte compte

    def test_confusion_coup_joue_meilleur_coup(self):
        n = FausseNiran({"resume": "Ton coup g6 est une erreur car il permet de mater. Cf6 permet Dxf7#.",
                         "points": [], "conseil": "Regarde."})
        r = expliquer(B, M, V_GAFFE, "debutant", n)
        self.assertEqual(r["resume"], "Cf6 permet Dxf7#. Le meilleur coup était g6.")
        # en mode « pourquoi », parler de g6 et du mat dans la même phrase est normal
        n = FausseNiran({"resume": "g6 ferme la diagonale et empêche de mater.", "points": [], "conseil": "Regarde."})
        r = expliquer(B, M, V_GAFFE, "debutant", n, mode="pourquoi")
        self.assertEqual(r["resume"], "g6 ferme la diagonale et empêche de mater.")

    def test_gaffe_aucun_point_positif(self):
        n = FausseNiran({"resume": "Gaffe.", "points": [], "conseil": "Regarde."})
        expliquer(B, M, V_GAFFE, "debutant", n)
        self.assertNotIn("[apporte]", n.messages[1]["content"])
        self.assertIn("PAS été joué : g6", n.messages[1]["content"])

    def test_numero_de_fait_inconnu_ignore(self):
        n = FausseNiran({"resume": "Gaffe.", "points": [{"fait": "F9", "explication": "?"},
                                                         {"fait": "F1", "explication": "Mat."},
                                                         {"fait": "F1", "explication": "Doublon."}], "conseil": ""})
        r = expliquer(B, M, V_GAFFE, "debutant", n)
        self.assertEqual([p["id"] for p in r["points"]], ["F1"])

    def test_pourquoi_compare_les_deux_coups(self):
        n = FausseNiran({"resume": "g6 ferme la diagonale.", "points": [], "conseil": ""})
        expliquer(B, M, V_GAFFE, "avance", n, mode="pourquoi")
        consigne = n.messages[1]["content"]
        self.assertIn("Pourquoi g6", consigne)
        self.assertIn("G1", consigne)
        self.assertIn("AVANCÉ", n.messages[0]["content"])

    def test_repli_sans_niran(self):
        r = repli(B, M, V_GAFFE)
        self.assertEqual(r["source"], "faits")
        self.assertIn("g6", r["resume"])
        self.assertIn("échecs, prises et menaces", r["conseil"])
        self.assertEqual(r["points"][0]["type"], "mat_permis")


class TestFaitsStockfish(unittest.TestCase):
    """26… Dg5?? (partie réelle) : le pion g2 pouvait prendre la tour h1 en devenant dame ; après Dg5, Txg2
    élimine ce pion avec une fourchette sur la dame et le pion h2. Les faits du coup seul ne le disaient pas."""

    FEN = "r1b1k3/p3n2p/1p4q1/n1ppb3/5N2/1PP1BB2/P2R2pp/2K1Q2R b q - 1 26"

    @classmethod
    def setUpClass(cls):
        from moteur.stockfish import Engine
        from moteur.verdict import juger

        cls.b = chess.Board(cls.FEN)
        cls.m = chess.Move.from_uci("g6g5")
        with Engine() as e:
            cls.v = juger(e, cls.b, cls.m, depth=16)

    def test_riposte_et_occasion(self):
        from coach.explication import faits_retenus, faits_stockfish

        self.assertEqual(self.v.verdict, "gaffe")
        sf = faits_stockfish(self.b, self.m, self.v)
        refut = [f for f in sf if f.type == "refutation"]
        occas = [f for f in sf if f.type == "occasion_manquee"]
        self.assertTrue(refut and refut[0].texte.startswith("Réponse de l'adversaire, Txg2 : "), sf)
        self.assertEqual(refut[0].motif, "fourchette")
        # du point de vue du joueur : la tour est à l'adversaire, les cibles sont à lui
        self.assertIn("la tour en g2 attaque à la fois ton pion en h2 et ta dame en g5", refut[0].texte)
        self.assertIn("tu ne pourras pas tout sauver", refut[0].texte)
        # gxh1=D ou gxh1=T : Stockfish hésite entre les deux (prendre la tour en promouvant)
        self.assertTrue(occas and occas[0].texte.startswith(f"Occasion manquée, {self.v.meilleur} : "), sf)
        self.assertTrue(self.v.meilleur.startswith("gxh1="))
        # en tête des faits transmis à Niran, avant les « pion reste en prise »
        self.assertEqual({f.type for f in faits_retenus(self.b, self.m, self.v)[:2]}, {"refutation", "occasion_manquee"})

    def test_point_de_vue(self):
        from coach.explication import _vu_par_le_joueur

        self.assertEqual(_vu_par_le_joueur("prend la dame en e3 : gain net de 9 pions."),
                         "prend ta dame en e3 : gain net de 9 pions.")
        self.assertEqual(_vu_par_le_joueur("cloue le cavalier adverse en f6 : cette pièce ne peut plus bouger sans "
                                           "exposer son roi."),
                         "cloue ton cavalier en f6 : cette pièce ne peut plus bouger sans exposer ton roi.")

    def test_coup_deforme_retire(self):
        juste = self.v.meilleur
        faux = juste[:-1] + ("C" if juste.endswith(("D", "T")) else "D")  # promotion déformée
        n = FausseNiran({"resume": f"Dg5 laisse Txg2. Il fallait jouer {faux} pour gagner la tour.", "points": [],
                         "conseil": "Cherche la réponse de l'adversaire."})
        r = expliquer(self.b, self.m, self.v, "debutant", n)
        self.assertNotIn(faux, r["resume"])   # coup inventé : phrase retirée
        self.assertIn("Txg2", r["resume"])     # la riposte vient des faits : gardée
        self.assertIn(juste, r["resume"])      # meilleur coup rajouté, exact

    def test_bon_coup_sans_faits_stockfish(self):
        from coach.explication import faits_stockfish

        b = chess.Board()
        m = chess.Move.from_uci("e2e4")
        v = Verdict(coup="e4", coup_uci="e2e4", verdict="excellent", libelle="Excellent", perte=0, chances_avant=52,
                    chances_apres=52, eval_avant=Line(cp=30, mate=None), eval_apres=Line(cp=30, mate=None),
                    meilleur="e4", meilleur_uci="e2e4", ligne=[])
        self.assertEqual(faits_stockfish(b, m, v), [])


class TestAPIExplication(unittest.TestCase):
    """L'API ne lance jamais la vraie Niran : status, wait_ready et chat_json sont simulés."""

    @classmethod
    def setUpClass(cls):
        cls.c = serveur.app.test_client()

    @classmethod
    def tearDownClass(cls):
        serveur.fermer()

    def setUp(self):
        niran_srv._explications.clear()
        niran_srv._reveil.update(en_cours=False, erreur="")
        p = mock.patch.object(niran_client, "start", side_effect=AssertionError("vraie Niran lancée !"))
        p.start()
        self.addCleanup(p.stop)

    def _status(self, installed, running):
        return mock.patch.object(niran_client, "status", return_value={
            "installed": installed, "running": running, "loading": False, "size_total": 0, "gpu": True})

    def post(self, data):
        r = self.c.post("/api/expliquer", json=data)
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()

    def test_pas_installee(self):
        with self._status(False, False), mock.patch.object(niran_client, "installed", return_value=False):
            r = self.post({"fen": B.fen(), "uci": "g8f6"})
        self.assertEqual(r["source"], "faits")
        self.assertIn("pas installée", r["note"])

    def test_pas_prete_reveil_et_repli(self):
        with self._status(True, False), mock.patch.object(niran_client, "installed", return_value=True), \
             mock.patch.object(niran_srv, "reveiller") as rev:
            r = self.post({"fen": B.fen(), "uci": "g8f6"})
        rev.assert_called_once()
        self.assertTrue(r["attente_niran"])
        self.assertEqual(r["source"], "faits")

    def test_prete(self):
        rep = {"resume": "Gaffe : Dxf7# arrive.", "points": [{"fait": "F1", "explication": "Mat."}], "conseil": "Vigilance."}
        with self._status(True, True), mock.patch.object(niran_client, "chat_json", return_value=rep) as cj:
            r = self.post({"fen": B.fen(), "uci": "g8f6", "niveau": "avance"})
            r2 = self.post({"fen": B.fen(), "uci": "g8f6", "niveau": "avance"})
        self.assertEqual(r["source"], "niran")
        self.assertEqual(r, r2)
        cj.assert_called_once()  # 2e fois : depuis le cache

    def test_niran_en_erreur(self):
        with self._status(True, True), mock.patch.object(niran_client, "chat_json",
                                                          side_effect=niran_client.NiranError("boum")):
            r = self.post({"fen": B.fen(), "uci": "g8f6"})
        self.assertEqual(r["source"], "faits")
        self.assertIn("boum", r["note"])


if __name__ == "__main__":
    unittest.main()
