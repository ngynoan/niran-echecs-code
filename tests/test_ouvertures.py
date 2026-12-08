"""Bibliothèque d'ouvertures : données (empreintes), noms français, reconnaissance, explorateur, entraînement,
répertoire, fiches et routes (avec la garde fair-play). Sans réseau, sans data/coach.db."""

from __future__ import annotations

import hashlib
import random
import re
import unittest

import chess

import app as serveur
from coach.explication import _contexte, requete_rag
from moteur.stockfish import Line
from moteur.verdict import Verdict
from ouvertures.livre import DONNEES, etiquette, livre
from ouvertures.repertoire import repertoire
from ouvertures.traduction import traduire
from parties import sources
from rag.indexation import FICHES_DIR
from tests.test_parties import PARTIE_CC
from serveur import services

EMPREINTES = {  # SHA-256 des fichiers de la base Lichess (commit 48a8c0e, CC0)
    "a.tsv": "3282e4c9155289a29224f9a85fba0decb46efa35c2fa5e39662d2ac48fb0f793",
    "b.tsv": "2744a3890879bd9dce79093147fe5b6c3a9d9d42a3388af698e67b6829be1c48",
    "c.tsv": "447bbd4b15d68067b150faf12bf66aa14b18582cf80d736aaa7c0081131806ef",
    "d.tsv": "1cf4057a8aece94f27bb3f278ad410ee2844831a642364eeceaafa091dbcceda",
    "e.tsv": "48c6f6645b031a5937c8386839debab0e2e48837251687ba1afb6369677f8546",
    "COPYING.txt": "a2010f343487d3f7618affe54f789f5487602331c0a8d03f49e9a7c547cf0499",
}


def ucis(*sans: str, fen: str | None = None) -> list[str]:
    b = chess.Board(fen) if fen else chess.Board()
    return [b.push_san(s).uci() for s in sans]


def plateau(*sans: str) -> chess.Board:
    b = chess.Board()
    for s in sans:
        b.push_san(s)
    return b


def verdict(coup: str, uci: str) -> Verdict:
    return Verdict(coup=coup, coup_uci=uci, verdict="excellent", libelle="Excellent", perte=0, chances_avant=52,
                   chances_apres=52, eval_avant=Line(cp=30, mate=None), eval_apres=Line(cp=30, mate=None),
                   meilleur=coup, meilleur_uci=uci, ligne=[])


class TestDonnees(unittest.TestCase):
    def test_empreintes(self):
        for nom, sha in EMPREINTES.items():
            self.assertEqual(hashlib.sha256((DONNEES / nom).read_bytes()).hexdigest(), sha, nom)

    def test_toutes_les_lignes_chargees(self):
        self.assertEqual(len(livre().entrees), 3865)


class TestTraduction(unittest.TestCase):
    def test_noms(self):
        cas = {
            "Sicilian Defense: Najdorf Variation": "Défense sicilienne : variante Najdorf",
            "Caro-Kann Defense: Accelerated Panov Attack": "Défense Caro-Kann : attaque Panov accélérée",
            "Ruy Lopez: Berlin Defense": "Partie espagnole : défense berlinoise",
            "Queen's Gambit Declined: Exchange Variation": "Gambit dame refusé : variante d'échange",
            "Italian Game: Two Knights Defense": "Partie italienne : défense des deux cavaliers",
            "French Defense: Advance Variation, Main Line": "Défense française : variante d'avance, ligne principale",
            "King's Gambit Accepted: Kieseritzky Gambit": "Gambit du roi accepté : gambit Kieseritzky",
            "Neo-Grünfeld Defense: Delayed Exchange Variation": "Défense néo-Grünfeld : variante d'échange différée",
            "London System, with Bd3": "Système de Londres, avec Fd3",
            "French Defense: Steinitz Variation, Bradford Attack Variation":
                "Défense française : variante Steinitz, variante de l'attaque Bradford",
            "English Opening: Anglo-Indian Defense, King's Indian Formation":
                "Ouverture anglaise : défense anglo-indienne, formation est-indienne",
            "Benoni Defense: Four Pawns Attack": "Défense Benoni : attaque des quatre pions",
            "Englund Gambit Declined: Reversed French": "Gambit Englund refusé : française inversée",
            "Sicilian Defense: Smith-Morra Gambit Accepted, Morphy Defense Deferred":
                "Défense sicilienne : gambit Smith-Morra accepté, défense Morphy différée",
        }
        for en, fr in cas.items():
            self.assertEqual(traduire(en), fr)

    def test_aucun_mot_anglais_courant_ne_reste(self):
        restes = {n: traduire(e.nom_en) for e in livre().entrees for n in [e.nom_en]}
        for en, fr in restes.items():
            self.assertIsNone(re.search(r"\b(Variation|Defense|Attack|Opening|Game|Accepted|Declined)\b", fr), en)

    def test_etiquette(self):
        self.assertEqual(etiquette("King's Indian Defense"), "ouverture:king_s_indian_defense")
        self.assertEqual(etiquette("Grünfeld Defense"), "ouverture:grunfeld_defense")


class TestLivre(unittest.TestCase):
    def test_reconnaissance_et_sortie(self):
        r = livre().reconnaitre(None, ucis("e4", "c5", "Nf3", "d6", "d4", "cxd4", "Nxd4", "Nf6", "Nc3", "a6", "Qd3",
                                           "Qa5"))
        self.assertTrue(r["nom"].startswith("Défense sicilienne : variante Najdorf"))
        self.assertEqual(r["famille"], "Défense sicilienne")
        self.assertEqual(r["sortie"], 10)  # 6.Dd3 : aucune ligne du livre
        r = livre().reconnaitre(None, ucis("e4", "c5", "Nf3", "d6"))
        self.assertIsNone(r["sortie"])  # encore dans la théorie

    def test_interversion_de_coups(self):
        a = livre().reconnaitre(None, ucis("d4", "Nf6", "c4", "e6", "Nc3", "Bb4"))
        b = livre().reconnaitre(None, ucis("c4", "e6", "Nc3", "Nf6", "d4", "Bb4"))
        self.assertEqual(a["nom"], "Défense nimzo-indienne")
        self.assertEqual(b["nom"], a["nom"])

    def test_hors_livre(self):
        fen = "8/8/4k3/8/8/4K3/4P3/8 w - - 0 1"
        self.assertIsNone(livre().reconnaitre(fen, ucis("Kd3", fen=fen)))
        self.assertIsNone(livre().reconnaitre(None, []))  # position de départ : pas encore d'ouverture

    def test_explorateur(self):
        coups = livre().coups_du_livre(chess.Board())
        self.assertEqual([c["san"] for c in coups[:2]], ["e4", "d4"])  # notation française, les plus étudiés d'abord
        self.assertEqual(coups[0]["nom"], "Partie du pion roi")
        cf3 = next(c for c in coups if c["uci"] == "g1f3")
        self.assertEqual(cf3["san"], "Cf3")
        b = plateau("e4", "e5", "Nf3")
        self.assertIn("b8c6", [c["uci"] for c in livre().coups_du_livre(b)])
        self.assertTrue(livre().est_theorie(b, "b8c6"))
        self.assertFalse(livre().est_theorie(b, "a7a5"))

    def test_coup_adverse(self):
        lv = livre()
        ligne = ucis("e4", "c6", "d4", "d5", "e5")
        b = plateau("e4")
        self.assertEqual(lv.coup_adverse(b, ligne), "c7c6")  # la ligne choisie
        b = plateau("e4", "c6", "d4", "d5")
        self.assertEqual(lv.coup_adverse(b, ligne), "e4e5")
        b = plateau("e4", "e5")  # hors de la ligne choisie : un coup de théorie quelconque
        u = lv.coup_adverse(b, ligne, random.Random(1))
        self.assertTrue(lv.est_theorie(b, u))
        b = plateau("a3", "h6", "h3", "a6", "Ra2")
        self.assertIsNone(lv.coup_adverse(b, ligne))  # hors du livre

    def test_ouverture_d_une_position_seule(self):
        b = chess.Board(plateau("e4", "c5", "Nf3", "d6", "d4").fen())  # sans l'historique
        self.assertEqual(livre().ouverture_position(b).famille, "Défense sicilienne")

    def test_familles(self):
        fams = livre().familles()
        sic = next(f for f in fams if f["famille_en"] == "Sicilian Defense")
        self.assertEqual(sic["famille"], "Défense sicilienne")
        self.assertEqual(sic["lignes"][0]["coups"], ucis("e4", "c5"))  # la ligne de base d'abord


class TestRepertoire(unittest.TestCase):
    def test_repertoire(self):
        coups = ucis("e4", "e5", "Qh5", "Nc6", "Bc4", "Nf6", "Qxf7#")
        b = chess.Board()
        analyse = []
        for i, u in enumerate(coups):
            m = chess.Move.from_uci(u)
            analyse.append({"couleur": "blancs" if i % 2 == 0 else "noirs", "precision": 90.0 if i % 2 == 0 else 40,
                            "verdict": "gaffe" if i == 5 else "excellent", "fen_avant": b.fen(), "coup_uci": u,
                            "numero": f"{b.fullmove_number}{'.' if b.turn else '…'}", "coup": u, "libelle": "Gaffe",
                            "meilleur": "g6", "perte": 50.0})
            b.push(m)
        parties = [
            {"id": "a", "date": "2026-01-01", "couleur": "blancs", "score": 1.0, "fen_depart": None, "coups": coups,
             "analyse": analyse},
            {"id": "b", "date": "2026-01-02", "couleur": "noirs", "score": 0.0, "fen_depart": None, "coups": coups,
             "analyse": analyse},
            {"id": "c", "date": "2026-01-03", "couleur": "noirs", "score": 0.5, "fen_depart": None,
             "coups": ucis("e4", "c5"), "analyse": None},
        ]
        r = repertoire(parties, livre())
        blanc = r["blancs"][0]
        self.assertEqual((blanc["famille"], blanc["parties"], blanc["score"], blanc["precision"]),
                         ("Partie du pion roi", 1, 100, 90.0))
        self.assertEqual(blanc["fautes"], [])  # la gaffe était celle de l'adversaire
        noirs = {g["famille"]: g for g in r["noirs"]}
        pr = noirs["Partie du pion roi"]
        self.assertEqual((pr["score"], pr["precision"], pr["fautes_total"]), (0, 40.0, 1))
        self.assertEqual((pr["fautes"][0]["partie"], pr["fautes"][0]["ply"]), ("b", 6))
        self.assertEqual(pr["sorties"], 1)
        self.assertEqual(pr["sorties_moi"], 1 if livre().reconnaitre(None, coups)["sortie"] % 2 == 1 else 0)
        sic = noirs["Défense sicilienne"]
        self.assertEqual((sic["parties"], sic["score"], sic["precision"], sic["analysees"]), (1, 50, None, 0))


class TestFichesEtNiran(unittest.TestCase):
    def test_etiquettes_des_fiches_existent(self):
        familles = {f["etiquette"] for f in livre().familles()}
        tags = set()
        for p in FICHES_DIR.glob("*.md"):
            tags |= set(re.findall(r"ouverture:[a-z0-9_]+", p.read_text(encoding="utf-8")))
        self.assertGreaterEqual(len(tags), 15)
        self.assertEqual(tags - familles, set())

    def test_niran_connait_l_ouverture(self):
        b = plateau("e4", "c5", "Nf3", "d6", "d4")
        m = b.parse_san("cxd4")
        c = _contexte(b, m, verdict("cxd4", m.uci()))
        self.assertIn("Ouverture : Défense sicilienne", c)
        self.assertIn("coup connu de la théorie", c)
        _, poids = requete_rag(b, m, verdict("cxd4", m.uci()))
        self.assertIn("ouverture:sicilian_defense", poids)
        m = b.parse_san("a5")
        self.assertIn("sort de la théorie", _contexte(b, m, verdict("a5", m.uci())))

    def test_la_fiche_de_l_ouverture_est_trouvee(self):
        from rag.base import Base
        from rag.recherche import RAG
        import shutil
        import tempfile
        from pathlib import Path

        d = Path(tempfile.mkdtemp(prefix="niran_ouv_"))
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        rag = RAG(Base(d / "f.db"), None)
        self.addCleanup(rag.base.fermer)
        rag.indexer()
        b = plateau("e4", "c5", "Nf3", "d6", "d4")
        m = b.parse_san("cxd4")
        texte, poids = requete_rag(b, m, verdict("cxd4", m.uci()))
        ids = [r.fiche_id if hasattr(r, "fiche_id") else r.to_dict()["id"] for r in rag.rechercher(texte, poids, k=3)]
        self.assertIn("idees_sicilienne", ids)


class TestAPIOuvertures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = serveur.app.test_client()

    def setUp(self):
        services.garde.mettre_a_jour("chesscom", [])
        self.addCleanup(services.garde.mettre_a_jour, "chesscom", [])

    def test_etat_et_jouer(self):
        e = self.c.post("/api/etat", json={"coups": ucis("e4", "e6")}).get_json()
        self.assertEqual(e["ouverture"]["nom"], "Défense française")
        self.assertTrue(e["ouverture"]["theorie"])
        r = self.c.post("/api/jouer", json={"coups": ucis("e4", "e6"), "uci": "d2d4"}).get_json()
        self.assertTrue(r["coup"]["theorie"])
        r = self.c.post("/api/jouer", json={"coups": ucis("e4", "e6"), "uci": "h2h4"}).get_json()
        self.assertFalse(r["coup"]["theorie"])
        self.assertFalse(r["etat"]["ouverture"]["theorie"])
        self.assertEqual(r["etat"]["ouverture"]["sortie"], 2)

    def test_explorateur_et_entrainement(self):
        r = self.c.post("/api/livre", json={"coups": ucis("e4")}).get_json()
        self.assertIn("c7c5", [c["uci"] for c in r["coups"]])
        r = self.c.post("/api/livre/coup", json={"coups": ucis("e4"), "ligne": ucis("e4", "c6")}).get_json()
        self.assertEqual(r["uci"], "c7c6")
        fams = self.c.get("/api/livre/familles").get_json()
        self.assertIn("Sicilian Defense", [f["famille_en"] for f in fams])
        lignes = self.c.get("/api/livre/lignes?famille=Sicilian Defense").get_json()
        self.assertEqual(lignes["famille"], "Défense sicilienne")
        self.assertEqual(self.c.get("/api/livre/lignes?famille=Rien").status_code, 400)

    def test_debrief_et_repertoire(self):
        svc = services.parties_service()
        p = sources._depuis_chesscom(PARTIE_CC, "ChLiannn")
        svc.enregistrer([p])
        r = self.c.get(f"/api/partie?id={p.id}").get_json()
        self.assertTrue(r["ouverture"]["nom"].startswith("Partie du pion roi"))
        self.assertEqual(r["partie"]["ouverture"], r["ouverture"]["nom"])  # le nom français remplace celui du site
        self.assertIn("theorie", r["coups"][0])
        liste = self.c.get("/api/parties").get_json()["parties"]
        self.assertTrue(next(x for x in liste if x["id"] == p.id)["ouverture"].startswith("Partie du pion roi"))
        rep = self.c.get("/api/repertoire").get_json()
        self.assertIn("Partie du pion roi", [g["famille"] for g in rep["blancs"]])

    def test_fairplay(self):
        services.garde.mettre_a_jour("chesscom", [{"source": "chesscom", "id": "x", "temps_reel": True,
                                                 "fen": chess.STARTING_FEN, "adversaire": "Rival"}])
        for url, data in [("/api/livre", {"coups": []}), ("/api/livre/coup", {"coups": ucis("e4")})]:
            self.assertEqual(self.c.post(url, json=data).status_code, 423, url)
        for url in ("/api/livre/familles", "/api/livre/lignes?famille=Sicilian Defense", "/api/repertoire"):
            self.assertEqual(self.c.get(url).status_code, 423, url)


if __name__ == "__main__":
    unittest.main()
