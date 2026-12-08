"""Faits, échanges, étiquettes et verdicts sur des positions connues. Aucune IA ici : tout doit être exact."""

from __future__ import annotations

import unittest

import chess

from moteur import stockfish
from moteur.etiquettes import etiquettes_coup, etiquettes_position, phase
from moteur.faits import APPORTE, COUTE, faits_du_coup
from moteur.notation import bilan_coup, en_prise, gain_prise, san_fr


def apres(*san: str, fen: str | None = None) -> chess.Board:
    b = chess.Board(fen) if fen else chess.Board()
    for s in san:
        b.push_san(s)
    return b


def faits(board: chess.Board, san: str):
    fs = faits_du_coup(board, board.parse_san(san))
    return fs, {f.type for f in fs}


class TestNotation(unittest.TestCase):
    def test_san_francais(self):
        b = chess.Board()
        self.assertEqual(san_fr(b, b.parse_san("Nf3")), "Cf3")
        b = apres("e4", "e5", "Nf3", "Nc6", "Bb5", "a6")
        self.assertEqual(san_fr(b, b.parse_san("Bxc6")), "Fxc6")
        b = chess.Board("4k3/P7/8/8/8/8/8/4K2R w K - 0 1")
        self.assertEqual(san_fr(b, b.parse_san("a8=Q+")), "a8=D+")
        self.assertEqual(san_fr(b, b.parse_san("Kd2")), "Rd2")
        self.assertEqual(san_fr(b, b.parse_san("O-O")), "O-O")

    def test_echange_simple(self):
        b = chess.Board("4k3/8/8/3q4/8/8/8/3RK3 w - - 0 1")  # Txd5 gagne la dame, rien ne reprend
        self.assertEqual(bilan_coup(b, b.parse_san("Rxd5")), 900)

    def test_prise_defendue(self):
        b = chess.Board("4k3/2p5/3n4/8/8/8/8/3RK3 w - - 0 1")  # Txd6 cxd6 : 300 - 500
        self.assertEqual(bilan_coup(b, b.parse_san("Rxd6")), -200)

    def test_rayons_x(self):
        # Deux tours doublées contre une tour défendue une fois : Txd5 Txd5 Txd5 gagne le pion
        b = chess.Board("3rk3/8/8/3p4/8/8/3R4/3RK3 w - - 0 1")
        self.assertEqual(bilan_coup(b, b.parse_san("Rxd5")), 100)

    def test_piece_clouee_ne_defend_pas(self):
        # Le cavalier c6, cloué sur le roi e8 par le fou b5, ne peut pas reprendre en d4 : Txd4 gagne un pion
        b = chess.Board("4k3/8/2n5/1B6/3p4/8/8/3RK3 w - - 0 1")
        self.assertTrue(b.is_pinned(chess.BLACK, chess.C6))
        self.assertEqual(bilan_coup(b, b.parse_san("Rxd4")), 100)
        b.remove_piece_at(chess.B5)  # sans le clouage, Cxd4 reprend : la tour est perdue
        self.assertEqual(bilan_coup(b, b.parse_san("Rxd4")), -400)
        self.assertEqual(gain_prise(b, chess.D4, chess.WHITE), 0)

    def test_en_prise(self):
        b = chess.Board("4k3/8/4p3/3Q4/8/8/8/4K3 b - - 0 1")  # dame d5 attaquée par le pion e6
        self.assertEqual(en_prise(b, chess.WHITE), {chess.D5: 900})


class TestFaits(unittest.TestCase):
    def test_gaffe_dame_en_prise(self):
        b = chess.Board("4k3/8/4p3/8/8/8/8/3QK3 w - - 0 1")
        fs, types = faits(b, "Qd5")
        self.assertIn("en_prise", types)
        f = next(x for x in fs if x.type == "en_prise")
        self.assertEqual((f.effet, f.cases), (COUTE, ["d5"]))
        self.assertIn("dame", f.texte)
        self.assertEqual(fs[0].type, "en_prise")  # le plus important en premier

    def test_prise_gagnante(self):
        fs, types = faits(chess.Board("4k3/8/8/3q4/8/8/8/3RK3 w - - 0 1"), "Rxd5")
        self.assertIn("prise", types)
        self.assertIn("9 pions", next(x for x in fs if x.type == "prise").texte)

    def test_prise_perdante(self):
        fs, types = faits(chess.Board("4k3/2p5/3n4/8/8/8/8/3RK3 w - - 0 1"), "Rxd6")
        self.assertIn("prise_perdante", types)
        self.assertNotIn("en_prise", types)  # pas dit deux fois

    def test_fourchette_royale(self):
        fs, types = faits(chess.Board("r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1"), "Nc7+")
        self.assertIn("fourchette", types)
        self.assertIn("echec", types)
        f = next(x for x in fs if x.type == "fourchette")
        self.assertEqual(set(f.cases), {"c7", "a8", "e8"})

    def test_clouage_absolu(self):
        b = apres("d4", "Nf6", "c4", "e6", "Nc3")
        fs, types = faits(b, "Bb4")
        self.assertIn("clouage", types)
        self.assertEqual(next(x for x in fs if x.type == "clouage").cases, ["c3"])
        self.assertIn("developpement", types)

    def test_menace_de_mat(self):
        b = apres("e4", "e5", "Qh5", "Nc6")
        fs, types = faits(b, "Bc4")
        self.assertIn("menace_mat", types)
        self.assertIn("Dxf7#", next(x for x in fs if x.type == "menace_mat").texte)

    def test_permet_le_mat(self):
        b = apres("f3", "e5")
        fs, types = faits(b, "g4")
        self.assertIn("mat_permis", types)
        self.assertIn("Dh4#", next(x for x in fs if x.type == "mat_permis").texte)

    def test_abri_du_roi(self):
        _, types = faits(chess.Board(), "f3")  # ouvre la diagonale e1-h4
        self.assertIn("abri_roi", types)
        b = apres("e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "O-O", "Nf6")
        _, types = faits(b, "h3")  # roi roqué en g1
        self.assertIn("abri_roi", types)
        _, types = faits(b, "c3")  # loin du roi
        self.assertNotIn("abri_roi", types)

    def test_mat(self):
        fs, types = faits(apres("f3", "e5", "g4"), "Qh4#")
        self.assertEqual(types, {"mat"})

    def test_ouverture_centre_et_developpement(self):
        fs, types = faits(chess.Board(), "e4")
        self.assertIn("centre", types)
        self.assertNotIn("abri_roi", types)  # 1.e4 n'affaiblit pas le roi
        fs, types = faits(apres("e4", "e5"), "Nf3")
        self.assertIn("developpement", types)
        self.assertIn("menace", types)  # le pion e5 n'est pas défendu
        self.assertTrue(all(f.effet == APPORTE for f in fs))

    def test_roque_et_droit_perdu(self):
        b = apres("e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5")
        _, types = faits(b, "O-O")
        self.assertIn("roque", types)
        _, types = faits(b, "Ke2")
        self.assertIn("roque_perdu", types)

    def test_fuite_d_une_piece_attaquee(self):
        b = apres("e4", "e5", "Nf3", "Nc6", "Bb5", "a6")
        _, types = faits(b, "Ba4")
        self.assertIn("fuite", types)

    def test_piece_en_prise_laissee(self):
        b = apres("e4", "e5", "Nf3", "Nc6", "Bb5", "a6")
        fs, types = faits(b, "d3")
        self.assertIn("en_prise", types)
        self.assertIn("reste en prise", next(x for x in fs if x.type == "en_prise").texte)

    def test_coup_illegal(self):
        with self.assertRaises(ValueError):
            faits_du_coup(chess.Board(), chess.Move.from_uci("e2e5"))


class TestEtiquettes(unittest.TestCase):
    def test_phases(self):
        self.assertEqual(phase(chess.Board()), "ouverture")
        self.assertEqual(phase(chess.Board("4k3/8/8/8/8/8/4P3/R3K3 w - - 0 1")), "finale")

    def test_finales(self):
        self.assertIn("finale:tours", etiquettes_position(chess.Board("4k3/8/8/8/8/8/4P3/R3K2r w - - 0 1")))
        self.assertIn("finale:pions", etiquettes_position(chess.Board("4k3/4p3/8/8/8/8/4P3/4K3 w - - 0 1")))
        self.assertIn("finale:fous_de_couleurs_opposees",
                      etiquettes_position(chess.Board("4k3/8/2b5/8/8/8/8/2B1K3 w - - 0 1")))

    def test_structure(self):
        t = etiquettes_position(chess.Board("4k3/8/8/8/8/2P5/2P1P3/4K3 w - - 0 1"))
        self.assertIn("structure:pions_doubles:blancs", t)
        self.assertIn("structure:pion_isole:blancs", t)
        self.assertIn("structure:pion_passe:blancs", t)

    def test_materiel(self):
        t = etiquettes_position(chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 0 1"))
        self.assertIn("materiel:avantage_decisif_blancs", t)
        self.assertIn("materiel:egal", etiquettes_position(chess.Board()))

    def test_motifs_du_coup(self):
        b = chess.Board("r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1")
        m = b.parse_san("Nc7+")
        t = etiquettes_coup(b, m, faits_du_coup(b, m))
        self.assertIn("motif:fourchette", t)
        self.assertIn("motif:echec", t)

    def test_roi_expose(self):
        b = apres("e4", "e5", "Qh5", "Ke7")  # roi noir sorti au centre, dame blanche active
        self.assertIn("roi:expose:noirs", etiquettes_position(b))
        self.assertNotIn("roi:expose:blancs", etiquettes_position(b))


@unittest.skipUnless(stockfish.installed(), "Stockfish pas installé (python -m outils.installer)")
class TestVerdict(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from moteur import verdict
        cls.v = verdict
        cls.eng = stockfish.Engine()

    @classmethod
    def tearDownClass(cls):
        cls.eng.close()

    def juge(self, board, san):
        return self.v.juger(self.eng, board, board.parse_san(san), depth=14)

    def test_chances(self):
        self.assertAlmostEqual(self.v.chances_blancs(stockfish.Line(cp=0, mate=None)), 50)
        self.assertGreater(self.v.chances_blancs(stockfish.Line(cp=300, mate=None)), 75)
        self.assertEqual(self.v.chances_blancs(stockfish.Line(cp=None, mate=-2)), 0)

    def test_gaffe(self):
        r = self.juge(chess.Board("4k3/8/4p3/8/8/8/8/3QK3 w - - 0 1"), "Qd5")
        self.assertEqual(r.verdict, "gaffe")
        self.assertGreater(r.perte, 30)

    def test_meilleur_coup_excellent(self):
        # avec un pion blanc (h2), gagner la tour est décisif ; sans lui, C contre R seul serait nulle
        r = self.juge(chess.Board("r3k3/8/8/3N4/8/8/7P/4K3 w - - 0 1"), "Nc7+")
        self.assertEqual(r.verdict, "excellent")
        self.assertEqual(r.meilleur, "Cc7+")
        self.assertEqual(r.perte, 0)

    def test_mat_rate_pour_les_noirs(self):
        b = apres("f3", "e5", "g4")
        r = self.juge(b, "Nc6")  # rate Dh4#
        self.assertEqual(r.meilleur, "Dh4#")
        self.assertIn(r.verdict, ("imprecision", "erreur", "gaffe", "bon"))
        self.assertGreater(r.perte, 0)

    def test_ouverture_normale(self):
        r = self.juge(chess.Board(), "e4")
        self.assertIn(r.verdict, ("excellent", "bon"))

    def test_mat_donne(self):
        r = self.juge(apres("f3", "e5", "g4"), "Qh4#")
        self.assertEqual((r.verdict, r.chances_apres), ("excellent", 100.0))


if __name__ == "__main__":
    unittest.main()
