"""Onglet Profil : compte Chess.com lié par le pseudo (sans mot de passe), données publiques, détails des parties.
 Aucun réseau (les réponses de Chess.com sont simulées) ; base et dossier d'avatar temporaires."""

import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import app as serveur
from parties import compte as compte_mod
from parties import sources
from parties.compte import Compte, details, type_image
from rag.base import Base
from serveur import services

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20

JOUEUR = {"username": "chliannn", "url": "https://www.chess.com/member/ChLiannn",
          "avatar": "https://images.chesscomfiles.com/uploads/v1/user/1.png",
          "country": "https://api.chess.com/pub/country/BE", "joined": 1754956800, "last_online": 1765000000,
          "followers": 4, "status": "basic", "league": "Stone", "verified": False, "is_streamer": False}
STATS = {"chess_rapid": {"last": {"rating": 2052, "date": 1773940000},
                         "best": {"rating": 2063, "date": 1754990000, "game": "https://www.chess.com/game/live/1"},
                         "record": {"win": 6, "loss": 1, "draw": 0}},
         "chess_blitz": {"record": {"win": 0, "loss": 0, "draw": 0}},  # jamais joué : pas de « last », ignorée
         "tactics": {"highest": {"rating": 1492, "date": 1756600000}},
         "puzzle_rush": {}}


class _AvecSite:
    def site(self, avatar=PNG):
        """Simule l'API publique de Chess.com."""
        for p in (mock.patch.object(sources, "chesscom_joueur", return_value=JOUEUR),
                  mock.patch.object(sources, "chesscom_stats", return_value=STATS),
                  mock.patch.object(sources, "chesscom_avatar", return_value=avatar)):
            p.start()
            self.addCleanup(p.stop)


def _partie(date, score, elo_moi, elo_adv, adv="Rival", couleur="blancs", fin="mat", cadence="rapide"):
    moi, lui = ("ChLiannn", adv) if couleur == "blancs" else (adv, "ChLiannn")
    eb, en = (elo_moi, elo_adv) if couleur == "blancs" else (elo_adv, elo_moi)
    return {"id": f"cc:{date}", "source": "chesscom", "url": f"https://www.chess.com/game/{date}", "date": date,
            "couleur": couleur, "blancs": moi, "noirs": lui, "elo_blancs": eb, "elo_noirs": en, "score": score,
            "fin": fin, "cadence": cadence, "coups": "e2e4 e7e5 g1f3"}


class TestCompte(_AvecSite, unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="niran_compte_"))
        self.base = Base(self.dir / "c.db")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.addCleanup(self.base.fermer)
        self.c = Compte(self.base, self.dir / "compte")

    def test_apercu_n_enregistre_rien(self):
        self.site()
        a = self.c.apercu("chliannn")
        self.assertEqual(a["profil"]["pseudo"], "ChLiannn")  # la casse de l'adresse du profil
        self.assertEqual(a["profil"]["pays"], "BE")
        self.assertEqual(a["profil"]["statut"], "Basic")
        self.assertEqual([x["cadence"] for x in a["stats"]["cadences"]], ["rapide"])
        r = a["stats"]["cadences"][0]
        self.assertEqual((r["actuel"], r["meilleur"], r["victoires"], r["defaites"]), (2052, 2063, 6, 1))
        self.assertEqual(a["stats"]["tactiques"]["plus_haut"], 1492)
        self.assertIsNone(a["stats"]["puzzle_rush"])
        self.assertIsNone(self.c.lu())
        self.assertEqual(self.base.reglage("pseudo_chesscom", ""), "")
        self.assertFalse(self.c.avatar.exists())

    def test_lier_puis_delier(self):
        self.site()
        d = self.c.lier("chliannn")
        self.assertEqual(self.c.lu()["pseudo"], "ChLiannn")
        self.assertEqual(self.base.reglage("pseudo_chesscom", ""), "ChLiannn")
        self.assertEqual(self.base.reglage("suivi", ""), "1")
        self.assertTrue(d["profil"]["avatar"])
        self.assertEqual(self.c.avatar.read_bytes(), PNG)
        self.c.delier()
        self.assertIsNone(self.c.lu())
        self.assertFalse(self.c.avatar.exists())
        self.assertEqual(self.base.reglage("pseudo_chesscom", ""), "ChLiannn")  # l'import garde le pseudo

    def test_aucun_mot_de_passe_garde(self):
        self.site()
        self.c.lier("chliannn")
        txt = self.base.reglage(compte_mod.CLE, "").lower()
        for mot in ("password", "mot_de_passe"):
            self.assertNotIn(mot, txt)

    def test_actualiser_seulement_si_ancien(self):
        self.site()
        self.c.lier("chliannn")
        with mock.patch.object(sources, "chesscom_stats", side_effect=AssertionError("relu trop tôt")):
            self.assertEqual(self.c.actualiser()["pseudo"], "ChLiannn")
        d = self.c.lu()
        d["maj_le"] = int(time.time()) - compte_mod.RAFRAICHIR - 1
        self.c._ecrire(d)
        nouveau = dict(STATS, chess_rapid=dict(STATS["chess_rapid"], last={"rating": 2100, "date": 1}))
        with mock.patch.object(sources, "chesscom_stats", return_value=nouveau):
            self.assertEqual(self.c.actualiser()["stats"]["cadences"][0]["actuel"], 2100)
        self.assertEqual(self.c.lu()["stats"]["cadences"][0]["actuel"], 2100)

    def test_sans_internet_on_garde_les_anciennes(self):
        self.site()
        self.c.lier("chliannn")
        d = self.c.lu()
        d["maj_le"] = 0
        self.c._ecrire(d)
        with mock.patch.object(sources, "chesscom_joueur", side_effect=sources.SourceError("hors ligne")):
            r = self.c.actualiser()
            self.assertEqual(r["erreur"], "hors ligne")
            self.assertEqual(r["stats"]["cadences"][0]["actuel"], 2052)
            with self.assertRaises(sources.SourceError):
                self.c.actualiser(forcer=True)

    def test_avatar_indisponible(self):
        self.site()
        with mock.patch.object(sources, "chesscom_avatar", side_effect=sources.SourceError("x")):
            self.assertFalse(self.c.lier("chliannn")["profil"]["avatar"])

    def test_avatar_seulement_chez_chesscom(self):
        for url in ("http://images.chesscomfiles.com/a.png", "https://evil.example.com/a.png",
                    "https://chesscomfiles.com.evil.com/a.png", "", "file:///C:/a.png"):
            with self.assertRaises(sources.SourceError, msg=url):
                sources.chesscom_avatar(url)

    def test_type_image(self):
        self.assertEqual(type_image(PNG), "image/png")
        self.assertEqual(type_image(b"\xff\xd8\xff\xe0"), "image/jpeg")
        self.assertEqual(type_image(b"GIF89a..."), "image/gif")
        self.assertEqual(type_image(b"RIFF\0\0\0\0WEBPVP8 "), "image/webp")
        self.assertIsNone(type_image(b"<svg onload=alert(1)>"))


class TestDetails(unittest.TestCase):
    def test_vide(self):
        self.assertEqual(details([]), {"parties": 0})

    def test_details(self):
        ps = [_partie("2025-09-05T18:45:00+00:00", 1, 2063, 144, adv="Klin"),
              _partie("2025-09-05T19:03:52+00:00", 1, 2063, 144, adv="klin"),
              _partie("2025-12-05T17:43:15+00:00", 1, 2063, 836, adv="Kou", couleur="noirs"),
              _partie("2026-03-19T17:36:56+00:00", 0, 2052, 1920, adv="Yuma", couleur="noirs", fin="abandon"),
              _partie("2026-03-20T17:00:00+00:00", 0, 2040, 1900, adv="Yuma", fin="temps", cadence="blitz")]
        d = details(list(reversed(ps)))  # l'ordre d'entrée n'importe pas
        self.assertEqual(d["parties"], 5)
        self.assertEqual(d["premiere"], ps[0]["date"])
        self.assertEqual([p["elo"] for p in d["courbes"]["rapide"]], [2063, 2063, 2063, 2052])
        self.assertEqual(len(d["courbes"]["blitz"]), 1)
        self.assertEqual(d["serie"], {"victoires_max": 3, "en_cours": 2, "type": "défaites"})
        self.assertEqual(d["meilleure_victoire"]["adversaire"], "Kou")
        self.assertEqual(d["meilleure_victoire"]["elo"], 836)
        self.assertEqual(d["adversaire_moyen"], round((144 + 144 + 836 + 1920 + 1900) / 5))
        self.assertEqual(d["gains"], [("mat", 3)])
        self.assertEqual(sorted(d["pertes"]), [("abandon", 1), ("temps", 1)])
        self.assertEqual(sum(j["parties"] for j in d["jours"]), 5)
        self.assertEqual(sum(t["parties"] for t in d["tranches"]), 5)
        for x in d["jours"] + d["tranches"]:
            self.assertNotIn("points", x)
            self.assertEqual(x["score"] is None, x["parties"] == 0)
        # même adversaire, casse différente : une seule ligne ; trié par nombre de parties
        self.assertEqual([(a["pseudo"], a["parties"]) for a in d["adversaires"]][:2], [("Klin", 2), ("Yuma", 2)])
        self.assertEqual(d["coups_moyen"], 2)


class TestChangerDeCompte(unittest.TestCase):
    """Deux comptes dans la base : chaque vue ne montre que les parties (et les fautes) du compte lié."""

    def setUp(self):
        from parties.service import ServiceParties
        from progres.exercices import Exercices
        self.dir = Path(tempfile.mkdtemp(prefix="niran_comptes_"))
        self.base = Base(self.dir / "c.db")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.addCleanup(self.base.fermer)
        self.svc = ServiceParties(self.base, mock.Mock())
        self.ex = Exercices(self.base)
        with self.base.tx() as c:
            for pid, joueur, elo in (("cc:1", "ChLiannn", 2052), ("cc:2", "ChLiannn", 2060), ("cc:3", "Autre", 900)):
                c.execute("INSERT INTO parties (id, source, joueur, couleur, date, blancs, noirs, elo_blancs, "
                          "elo_noirs, resultat, score, fin, cadence, coups) VALUES (?, 'chesscom', ?, 'blancs', ?, "
                          "?, 'X', ?, 1500, '1-0', 1, 'mat', 'rapide', 'e2e4')",
                          (pid, joueur, f"2026-01-0{pid[-1]}T10:00:00+00:00", joueur, elo))
        fens = ["4k3/8/8/8/8/8/8/R3K3 w - - 0 1", "4k3/8/8/8/8/8/8/2R1K3 w - - 0 1", "4k3/8/8/8/8/8/8/1R2K3 w - - 0 1"]
        for fen, pid in zip(fens, ("cc:1", "cc:3", None)):  # une faute de chaque compte, une de l'échiquier libre
            self.base.noter_erreur("chesscom" if pid else "libre", fen, "e1e2", "Re2", "gaffe", 30, "Ta8", "a1a8",
                                   ["motif:pendue"], partie_id=pid)

    def _vues(self):
        return {"liste": sorted(p["id"] for p in self.svc.liste()),
                "profil": sorted(p["id"] for p in self.svc.pour_compte()),
                "repertoire": sorted(p["id"] for p in self.svc.pour_repertoire()),
                "classement": (self.svc.classement_chesscom() or {}).get("classement"),
                "motifs": self.base.motifs_erreurs().get("motif:pendue"),
                "exercices": self.ex.bilan()["total"], "a_faire": len(self.ex.a_faire())}

    def test_seul_le_compte_lie_compte(self):
        self.base.regler("pseudo_chesscom", "chliannn")  # la casse n'importe pas
        self.assertEqual(self._vues(), {"liste": ["cc:1", "cc:2"], "profil": ["cc:1", "cc:2"],
                                        "repertoire": ["cc:1", "cc:2"], "classement": 2060, "motifs": 2,
                                        "exercices": 2, "a_faire": 2})
        self.base.regler("pseudo_chesscom", "Autre")
        self.assertEqual(self._vues(), {"liste": ["cc:3"], "profil": ["cc:3"], "repertoire": ["cc:3"],
                                        "classement": 900, "motifs": 2, "exercices": 2, "a_faire": 2})
        self.base.regler("pseudo_chesscom", "Inconnu")  # nouveau compte sans partie : seulement l'échiquier libre
        self.assertEqual(self._vues(), {"liste": [], "profil": [], "repertoire": [], "classement": None,
                                        "motifs": 1, "exercices": 1, "a_faire": 1})
        self.assertEqual(self.base.c.execute("SELECT COUNT(*) FROM parties").fetchone()[0], 3)  # rien d'effacé

    def test_rappels_seulement_du_compte_lie(self):
        self.base.regler("pseudo_chesscom", "Autre")
        self.assertEqual(self.base.erreurs_semblables(["motif:pendue"]), {"motif:pendue": 2})
        self.base.regler("pseudo_chesscom", "Inconnu")
        self.assertEqual(self.base.erreurs_semblables(["motif:pendue"]), {"motif:pendue": 1})


class TestAPICompte(_AvecSite, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = serveur.app.test_client()

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="niran_compte_api_"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        # le compte de l'application, sur la base de test et un dossier d'avatar temporaire
        services._compte = Compte(services.rag_service().base, self.dir / "compte")
        self.addCleanup(setattr, serveur, "_compte", None)
        self.addCleanup(services._compte.delier)
        services.garde.mettre_a_jour("chesscom", [])
        self.addCleanup(services.garde.mettre_a_jour, "chesscom", [])

    def test_parcours(self):
        self.assertIsNone(self.c.get("/api/compte").get_json()["compte"])
        self.assertEqual(self.c.get("/api/compte/avatar").status_code, 404)
        self.site()
        a = self.c.post("/api/compte/apercu", json={"pseudo": "chliannn"}).get_json()
        self.assertEqual(a["profil"]["pseudo"], "ChLiannn")
        self.assertIsNone(self.c.get("/api/compte").get_json()["compte"])  # l'aperçu ne lie rien
        r = self.c.post("/api/compte/lier", json={"pseudo": "chliannn"}).get_json()
        self.assertEqual(r["compte"]["pseudo"], "ChLiannn")
        self.assertEqual(r["pseudo"], "ChLiannn")
        self.assertIn("parties", r["details"])
        av = self.c.get("/api/compte/avatar")
        self.assertEqual((av.status_code, av.mimetype, av.data), (200, "image/png", PNG))
        self.assertEqual(self.c.post("/api/compte/actualiser").status_code, 200)
        self.assertIsNone(self.c.post("/api/compte/delier").get_json()["compte"])
        self.assertEqual(self.c.get("/api/compte/avatar").status_code, 404)

    def test_pseudo_inconnu(self):
        with mock.patch.object(sources, "chesscom_joueur", side_effect=sources.SourceError("Joueur introuvable.")):
            r = self.c.post("/api/compte/apercu", json={"pseudo": "personne"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("introuvable", r.get_json()["erreur"])
        self.assertIsNone(self.c.get("/api/compte").get_json()["compte"])

    def test_avatar_pas_une_image(self):
        self.site(avatar=b"<html>pas une image</html>")
        self.assertEqual(self.c.post("/api/compte/lier", json={"pseudo": "chliannn"}).status_code, 200)
        self.assertEqual(self.c.get("/api/compte/avatar").status_code, 404)

    def test_visible_pendant_une_partie(self):
        """Le profil n'est pas un conseil : il reste ouvert pendant une partie en direct."""
        services.garde.mettre_a_jour("chesscom", [{"source": "chesscom", "id": "x", "temps_reel": True,
                                                 "fen": "8/8/8/8/8/8/8/K6k w - - 0 1", "adversaire": "Rival"}])
        self.assertEqual(self.c.get("/api/compte").status_code, 200)

    def test_page(self):
        page = self.c.get("/").get_data(as_text=True)
        for id_ in ("o-profil", "vue-profil", "compte-puce", "f-connexion", "compte-pseudo", "compte-page"):
            self.assertIn(f'id="{id_}"', page)
        self.assertNotIn('type="password"', page)


if __name__ == "__main__":
    unittest.main()
