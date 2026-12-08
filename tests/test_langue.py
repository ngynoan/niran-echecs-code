"""Langue de l'application (français, anglais, allemand, néerlandais, espagnol, portugais, russe, chinois) :
notation, fiches traduites, noms
d'ouvertures, Niran dans une autre langue, réglage, menu des langues, dictionnaires de la page. Niran est SIMULÉE (aucun moteur lancé), la base est la base temporaire des tests."""

from __future__ import annotations

import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import app as serveur
import i18n
import niran_client
from coach import discussion
from coach.explication import expliquer
from config import BASE_DIR
from moteur.notation import convertir_coups, coups_en_anglais, coups_en_francais, coups_lus
from ouvertures import noms_etrangers
from rag.base import Base
from rag.indexation import lire_fiches
from rag.recherche import RAG
from tests.test_explication import B, M, V_GAFFE, FausseNiran
from serveur import services

DICO = BASE_DIR / "static" / "i18n" / "en.json"


class TestNotation(unittest.TestCase):
    def test_vers_l_anglais(self):
        self.assertEqual(coups_en_anglais("Cf3 et Fxc6+, puis Txe8# ou e8=D et Rg1"),
                         "Nf3 et Bxc6+, puis Rxe8# ou e8=Q et Kg1")
        self.assertEqual(coups_en_anglais("la case e4, le pion d5"), "la case e4, le pion d5")  # cases : intactes

    def test_aller_retour(self):
        for fr in ["Cf3", "Fxc6+", "Txe8#", "e8=D", "Rg1", "Dxf7#", "exd5", "Cbd2"]:
            self.assertEqual(coups_en_francais(coups_en_anglais(fr)), fr)

    def test_mots_anglais_intacts(self):
        texte = "Before every move, Black and White Reply; the Queen's Gambit is Rare."
        self.assertEqual(coups_en_francais(texte), texte)


class TestFichesAnglaises(unittest.TestCase):
    def test_memes_fiches(self):
        fr = {f.id: f for f in lire_fiches()}
        en = i18n.fiches("en")
        self.assertEqual(set(fr), set(en), "chaque fiche française a sa traduction, et rien de plus")
        for fid, f in en.items():
            self.assertTrue(f["titre"] and f["texte"], fid)
            self.assertFalse(re.search(r"[àâçéèêù]", f["texte"].replace("Grünfeld", "")), fid)

    def test_fiche_dans_la_langue(self):
        titre, texte = i18n.fiche("idees_petrov", "Défense Petrov : les idées", "Après…", "en")
        self.assertEqual(titre, "Petrov's Defense: the ideas")
        # écrite en notation anglaise, envoyée en notation française (la page la convertit à l'affichage)
        self.assertIn("2.Cf3 Cf6", texte)
        self.assertNotIn("Nf3", texte)
        self.assertEqual(i18n.fiche("idees_petrov", "T", "X", "fr"), ("T", "X"))
        self.assertEqual(i18n.fiche("inconnue", "T", "X", "en"), ("T", "X"))  # sans traduction : le français

    def test_recherche_anglaise(self):
        self.assertEqual(i18n.rechercher("How do I play against the Sicilian?", "en")[0], "idees_sicilienne")
        self.assertEqual(i18n.rechercher("what is a pin", "en")[0], "clouage")
        self.assertEqual(i18n.rechercher("how do I", "en"), [])

    def test_termes(self):
        t = i18n.termes("en")
        self.assertEqual(t["Défense sicilienne"], "Sicilian Defense")
        self.assertEqual(t["Défense Petrov : les idées"], "Petrov's Defense: the ideas")

    def test_langue_valide(self):
        self.assertEqual(i18n.langue_valide("en"), "en")
        self.assertEqual(i18n.langue_valide("de"), "de")
        self.assertEqual(i18n.langue_valide("zh"), "zh")
        self.assertEqual(i18n.langue_valide("xx"), "fr")
        self.assertEqual(i18n.langue_valide(None), "fr")


class TestNiranEnAnglais(unittest.TestCase):
    def test_explication(self):
        n = FausseNiran({"resume": "This move allows Qxf7#. Nf3 would have been better.", "points": [],
                         "conseil": "Check your opponent's threats."})
        r = expliquer(B, M, V_GAFFE, "debutant", n, langue="en")
        systeme = n.messages[0]["content"]
        self.assertIn("anglais", systeme)
        self.assertIn("Dxf7#", r["resume"])     # coup des faits : gardé (rendu en notation française)
        self.assertNotIn("Cf3", r["resume"])    # coup inventé : phrase retirée
        self.assertNotIn("Nf3", r["resume"])
        self.assertTrue(any("Qxf7#" in m["content"] for m in n.messages))  # Niran lit les coups en anglais

    def test_explication_en_francais_inchangee(self):
        n = FausseNiran({"resume": "Ce coup laisse Dxf7#.", "points": [], "conseil": "Regarde les menaces."})
        expliquer(B, M, V_GAFFE, "debutant", n)
        self.assertFalse(any("Qxf7#" in m["content"] for m in n.messages))

    def test_discussion(self):
        n = FausseNiran({"reponse": "Against the Sicilian, Nf3 and d4 are the main ideas. Try Bb5."})
        fiches = [{"id": "idees_sicilienne", "titre": "Défense sicilienne : les idées",
                   "texte": "Les Blancs jouent Cf3 puis d4."}]
        r = discussion.repondre("How do I meet 1...c5 after Nf3?", [], fiches, {}, "", n, "en")
        self.assertIn("Cf3", r["reponse"])          # cité par la fiche et par le joueur
        self.assertNotIn("Fb5", r["reponse"])       # inventé : retiré
        self.assertIn("anglais", n.messages[0]["content"])

    def test_repli(self):
        fiches = [{"id": "clouage", "titre": "Le clouage", "texte": "Un clouage se produit…"}]
        self.assertIn("A pin happens", discussion.repli(fiches, "", "en")["reponse"])
        self.assertIn("Un clouage", discussion.repli(fiches, "", "fr")["reponse"])


class TestAPILangue(unittest.TestCase):
    """Le serveur avec une base temporaire indexée (sans vecteurs)."""

    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="niran_langue_api_"))
        cls.ancien = services._rag
        services._rag = RAG(Base(cls.dir / "api.db"), None)
        services._rag.indexer()
        cls.c = serveur.app.test_client()

    @classmethod
    def tearDownClass(cls):
        serveur.fermer()  # le service des parties tient la base temporaire : il repart de zéro
        services._rag.base.fermer()
        services._rag = cls.ancien
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        p = mock.patch.object(niran_client, "start", side_effect=AssertionError("vraie Niran lancée !"))
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(lambda: self.c.post("/api/reglages", json={"langue": "fr"}))

    def test_reglage_et_page(self):
        self.assertIn('lang="fr"', self.c.get("/").get_data(as_text=True))
        r = self.c.post("/api/reglages", json={"langue": "en"})
        self.assertEqual(r.get_json()["langue"], "en")
        self.assertIn('<html lang="en">', self.c.get("/").get_data(as_text=True))
        self.assertEqual(self.c.post("/api/reglages", json={"langue": "xx"}).status_code, 400)
        self.assertEqual(self.c.post("/api/reglages", json={"langue": "en"}).get_json()["langue"], "en")
        self.c.post("/api/reglages", json={"langue": "nl"})
        page = self.c.get("/").get_data(as_text=True)
        self.assertIn('<html lang="nl">', page)
        for code, nom in i18n.NOMS.items():  # le menu des langues : les quatre, chacune dans sa langue
            self.assertIn(f'data-langue="{code}"', page)
            self.assertIn(nom, page)
        self.assertRegex(page, r'data-langue="nl"[^>]*aria-selected="true"')
        self.assertRegex(page, r'data-langue="fr"[^>]*aria-selected="false"')

    def test_langue_de_l_installateur(self):
        """Premier lancement d'une copie installée : la langue de son installateur (langue.ini), gardée ensuite ;
        un choix du joueur l'emporte toujours."""
        with services._rag.base.tx() as c:
            c.execute("DELETE FROM reglages WHERE cle = 'langue'")
        with mock.patch.object(i18n, "langue_installation", return_value="ja"):
            self.assertIn('<html lang="ja">', self.c.get("/").get_data(as_text=True))
        self.assertEqual(services._rag.base.reglage("langue"), "ja")  # gardée : langue.ini n'est plus lu
        with mock.patch.object(i18n, "langue_installation", return_value="de") as ini:
            self.c.post("/api/reglages", json={"langue": "en"})
            self.assertIn('<html lang="en">', self.c.get("/").get_data(as_text=True))
            ini.assert_not_called()
        with services._rag.base.tx() as c:
            c.execute("DELETE FROM reglages WHERE cle = 'langue'")
        with mock.patch.object(i18n, "langue_installation", return_value=""):  # ce PC : pas d'installateur
            self.assertIn('<html lang="fr">', self.c.get("/").get_data(as_text=True))
        self.assertEqual(services._rag.base.reglage("langue", "rien"), "rien")

    def test_termes_allemands(self):
        self.c.post("/api/reglages", json={"langue": "de"})
        j = self.c.get("/api/i18n/termes").get_json()
        self.assertEqual(j["Défense sicilienne"], "Sizilianische Verteidigung")
        self.assertEqual(self.c.get("/api/fiche?id=clouage").get_json()["titre"], "Die Fesselung")

    def test_fiche_en_anglais(self):
        self.c.post("/api/reglages", json={"langue": "en"})
        j = self.c.get("/api/fiche?id=clouage").get_json()
        self.assertEqual(j["titre"], "The pin")
        self.c.post("/api/reglages", json={"langue": "fr"})
        self.assertEqual(self.c.get("/api/fiche?id=clouage").get_json()["titre"], "Le clouage")

    def test_termes(self):
        self.assertEqual(self.c.get("/api/i18n/termes").get_json(), {})  # en français : rien à traduire
        self.c.post("/api/reglages", json={"langue": "en"})
        j = self.c.get("/api/i18n/termes").get_json()
        self.assertEqual(j["Défense sicilienne"], "Sicilian Defense")


class TestLangueInstallation(unittest.TestCase):
    """langue.ini écrit par l'installateur (Inno Setup : ANSI ou UTF-16)."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="niran_ini_"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def ecrire(self, texte, encodage="latin-1"):
        (self.dir / i18n.FICHIER_INSTALLATION).write_bytes(texte.encode(encodage))
        return i18n.langue_installation(self.dir)

    def test_lecture(self):
        self.assertEqual(i18n.langue_installation(self.dir), "")  # pas de fichier (ce PC)
        self.assertEqual(self.ecrire("[niran]\r\nlangue=ja\r\n"), "ja")
        self.assertEqual(self.ecrire("[niran]\r\nlangue = ZH\r\n"), "zh")
        self.assertEqual(self.ecrire("[niran]\r\nlangue=nl\r\n", "utf-16"), "nl")
        self.assertEqual(self.ecrire("[niran]\r\nlangue=xx\r\n"), "")  # inconnue : rien
        self.assertEqual(self.ecrire("[niran]\r\nlangue={language}\r\n"), "")
        self.assertEqual(self.ecrire("n'importe quoi"), "")


class TestDictionnaire(unittest.TestCase):
    """static/i18n/<langue>.json : la page s'en sert pour tout ce qu'elle affiche dans une autre langue."""

    @classmethod
    def setUpClass(cls):
        cls.paires = {l: json.loads((DICO.parent / f"{l}.json").read_text(encoding="utf-8"),
                                    object_pairs_hook=lambda p: p) for l in i18n.LANGUES if l != "fr"}

    def test_pas_de_doublon_contradictoire(self):
        for langue, paires in self.paires.items():
            vus = {}
            for cle, val in paires:
                self.assertEqual(vus.setdefault(cle, val), val, f"{langue} : « {cle} » traduit deux fois différemment")

    def test_memes_morceaux_variables(self):
        for langue, paires in self.paires.items():
            for cle, val in paires:
                self.assertEqual(sorted(re.findall(r"\{\w+\}", cle)), sorted(re.findall(r"\{\w+\}", val)),
                                 f"{langue} : {cle}")

    def test_traductions_non_vides(self):
        for langue, paires in self.paires.items():
            for cle, val in paires:
                self.assertTrue(isinstance(val, str) and val.strip(), f"{langue} : {cle}")

    def test_memes_cles_partout(self):
        cles = {langue: [c for c, _v in paires] for langue, paires in self.paires.items()}
        self.assertEqual(set(cles), set(i18n.LANGUES) - {"fr"})
        for langue in cles:
            self.assertEqual(cles[langue], cles["en"], f"{langue}.json n'a pas les mêmes clés qu'en.json")


class TestAllemandNeerlandais(unittest.TestCase):
    def test_notation(self):
        self.assertEqual(convertir_coups("Cf3 et Fxc6+, puis Txe8# ou e8=D et Rg1", "fr", "de"),
                         "Sf3 et Lxc6+, puis Txe8# ou e8=D et Kg1")
        self.assertEqual(convertir_coups("Cf3, Fb5, Rg1, e8=C", "fr", "nl"), "Pf3, Lb5, Kg1, e8=P")
        # le joueur (ou Niran) écrit dans la notation de sa langue ou en anglais : tout est lu
        self.assertEqual(coups_lus("Sf3 oder Nf3, dann Lb5 und Kg1", "de"), "Cf3 oder Cf3, dann Fb5 und Rg1")
        self.assertEqual(coups_lus("Pf3 en Bb5", "nl"), "Cf3 en Fb5")
        self.assertEqual(coups_lus("Die Dame und das Läuferpaar", "de"), "Die Dame und das Läuferpaar")

    def test_fiches(self):
        fr = {f.id for f in lire_fiches()}
        for langue in ("de", "nl"):
            self.assertEqual(set(i18n.fiches(langue)), fr, langue)
        titre, texte = i18n.fiche("idees_petrov", "T", "X", "de")
        self.assertIn("Petrow", titre)
        self.assertIn("2.Cf3 Cf6", texte)  # écrite en notation allemande (Sf3), envoyée en notation française
        self.assertIn("2.Cf3 Cf6", i18n.fiche("idees_petrov", "T", "X", "nl")[1])
        self.assertEqual(i18n.rechercher("Was ist eine Fesselung?", "de")[0], "clouage")
        self.assertEqual(i18n.rechercher("Hoe speel ik tegen de Siciliaanse?", "nl")[0], "idees_sicilienne")

    def test_noms_d_ouvertures(self):
        self.assertEqual(noms_etrangers.nom("Sicilian Defense: Najdorf Variation", "de"),
                         "Sizilianische Verteidigung: Najdorf-Variante")
        self.assertEqual(noms_etrangers.nom("Queen's Gambit Declined: Exchange Variation", "nl"),
                         "Geweigerd damegambiet: Ruilvariant")
        self.assertEqual(noms_etrangers.nom("King's Indian Attack", "de"), "Königsindischer Angriff")
        self.assertEqual(noms_etrangers.nom("London System, with Bd3", "de"), "Londoner System, mit Ld3")
        self.assertEqual(i18n.termes("de")["Défense sicilienne"], "Sizilianische Verteidigung")
        self.assertEqual(i18n.termes("nl")["Défense sicilienne"], "Siciliaanse verdediging")

    def test_niran_en_allemand(self):
        n = FausseNiran({"resume": "Dieser Zug erlaubt Qxf7#. Sf3 wäre besser gewesen.", "points": [],
                         "conseil": "Prüfe die Drohungen deines Gegners."})
        r = expliquer(B, M, V_GAFFE, "debutant", n, langue="de")
        systeme = n.messages[0]["content"]
        self.assertIn("ALLEMAND", systeme)
        self.assertIn("« du »", systeme)
        self.assertIn("Dxf7#", r["resume"])     # coup des faits : gardé
        self.assertNotIn("Cf3", r["resume"])    # coup inventé (en notation allemande) : phrase retirée

    def test_vouvoiement_neerlandais(self):
        n = FausseNiran({"reponse": "U moet eerst ontwikkelen. Je speelt het best rustig."})
        r = discussion.repondre("Hoe begin ik?", [], [], {}, "", n, "nl")
        self.assertNotIn("U moet", r["reponse"])
        self.assertIn("rustig", r["reponse"])
        self.assertIn("NÉERLANDAIS", n.messages[0]["content"])


class TestQuatreLangues(unittest.TestCase):
    """Espagnol, portugais (Brésil), russe et chinois (simplifié)."""

    def test_notation(self):
        coups = "Cf3 et Fxc6+, puis Txe8# ou e8=D et Rg1"
        self.assertEqual(convertir_coups(coups, "fr", "es"), "Cf3 et Axc6+, puis Txe8# ou e8=D et Rg1")
        self.assertEqual(convertir_coups(coups, "fr", "pt"), "Cf3 et Bxc6+, puis Txe8# ou e8=D et Rg1")
        self.assertEqual(convertir_coups(coups, "fr", "ru"), "Кf3 et Сxc6+, puis Лxe8# ou e8=Ф et Крg1")
        self.assertEqual(convertir_coups(coups, "fr", "zh"), coups_en_anglais(coups))
        for langue in ("es", "pt", "ru", "zh"):
            self.assertEqual(convertir_coups(convertir_coups(coups, "fr", langue), langue, "fr"), coups)

    def test_roi_espagnol_ou_tour_anglaise(self):
        # « Rg1 » : un roi pour le joueur hispanophone, une tour pour Niran (qui écrit en notation anglaise)
        self.assertEqual(coups_lus("Rg1 y Tf1", "es", "joueur"), "Rg1 y Tf1")
        self.assertEqual(coups_lus("Rg1 and Kf1", "es"), "Tg1 and Rf1")
        self.assertEqual(coups_lus("Bb5 e Cf3", "pt", "joueur"), "Fb5 e Cf3")
        self.assertEqual(coups_lus("Кf3 или Nf3, Крg1", "ru", "joueur"), "Cf3 или Cf3, Rg1")
        self.assertEqual(coups_lus("Nf3 然后 Bb5", "zh", "joueur"), "Cf3 然后 Fb5")

    def test_fiches(self):
        fr = {f.id for f in lire_fiches()}
        for langue in ("es", "pt", "ru", "zh"):
            self.assertEqual(set(i18n.fiches(langue)), fr, langue)
            self.assertIn("2.Cf3 Cf6", i18n.fiche("idees_petrov", "T", "X", langue)[1], langue)
        self.assertEqual(i18n.fiche("clouage", "T", "X", "es")[0], "La clavada")
        self.assertEqual(i18n.rechercher("¿Qué es una clavada?", "es")[0], "clouage")
        self.assertEqual(i18n.rechercher("Como jogar contra a Defesa Siciliana?", "pt")[0], "idees_sicilienne")
        self.assertEqual(i18n.rechercher("Как ставить мат ферзём?", "ru")[0], "mat_dame_roi")
        self.assertEqual(i18n.rechercher("什么是牵制？", "zh")[0], "clouage")
        self.assertEqual(i18n.rechercher("怎么下？", "zh"), [])

    def test_noms_d_ouvertures(self):
        from ouvertures import noms_monde
        self.assertEqual(noms_monde.nom("Sicilian Defense: Najdorf Variation", "es"),
                         "Defensa siciliana: Variante Najdorf")
        self.assertEqual(noms_monde.nom("Sicilian Defense: Najdorf Variation", "ru"),
                         "Сицилианская защита: Вариант Найдорфа")
        self.assertEqual(noms_monde.nom("Queen's Gambit Declined: Exchange Variation", "zh"), "后翼弃兵拒绝：交换变例")
        self.assertEqual(noms_monde.nom("London System, with Bd3", "es"), "Sistema Londres, con Ad3")
        self.assertEqual(i18n.termes("pt")["Défense sicilienne"], "Defesa Siciliana")
        self.assertEqual(i18n.termes("zh")["Défense sicilienne"], "西西里防御")

    def test_niran_en_espagnol(self):
        n = FausseNiran({"resume": "Esta jugada permite Qxf7#. Cf3 habría sido mejor.", "points": [],
                         "conseil": "Mira las amenazas de tu rival."})
        r = expliquer(B, M, V_GAFFE, "debutant", n, langue="es")
        self.assertIn("ESPAGNOL", n.messages[0]["content"])
        self.assertIn("Dxf7#", r["resume"])

    def test_tutoiement(self):
        for langue, texte, reste in (("es", "Usted debe desarrollar primero. Juega tranquilo.", "Juega tranquilo."),
                                     ("pt", "O senhor deve desenvolver. Jogue com calma.", "Jogue com calma."),
                                     ("ru", "Вам нужно развиться. Играй спокойно.", "Играй спокойно."),
                                     ("zh", "您应该先出子。慢慢下。先出马。", "慢慢下。先出马。")):
            n = FausseNiran({"reponse": texte})
            r = discussion.repondre("?", [], [], {}, "", n, langue)
            self.assertEqual(r["reponse"], reste, langue)


class TestJaponais(unittest.TestCase):
    """Japonais : notation anglaise, noms d'ouvertures en katakana, style familier (タメ口)."""

    def test_notation(self):
        coups = "Cf3 et Fxc6+, puis Txe8# ou e8=D et Rg1"
        self.assertEqual(convertir_coups(coups, "fr", "ja"), coups_en_anglais(coups))
        self.assertEqual(coups_lus("Nf3のあとBb5", "ja", "joueur"), "Cf3のあとFb5")

    def test_fiches(self):
        self.assertEqual(set(i18n.fiches("ja")), {f.id for f in lire_fiches()})
        texte = i18n.fiche("idees_petrov", "T", "X", "ja")[1]
        self.assertIn("2.Cf3 Cf6のあと", texte)  # coups collés au japonais : lus quand même
        self.assertIn("5.Cc6+がディスカバードチェック", texte)
        self.assertEqual(i18n.rechercher("ピンって何？", "ja")[0], "clouage")
        self.assertEqual(i18n.rechercher("シシリアン・ディフェンスにはどう対処する？", "ja")[0], "idees_sicilienne")
        self.assertEqual(i18n.rechercher("どうする？", "ja"), [])

    def test_noms_d_ouvertures(self):
        from ouvertures import noms_monde
        self.assertEqual(noms_monde.nom("Sicilian Defense: Najdorf Variation", "ja"),
                         "シシリアン・ディフェンス：ナイドルフ・バリエーション")
        self.assertEqual(noms_monde.nom("Queen's Gambit Declined: Exchange Variation", "ja"),
                         "クイーンズ・ギャンビット・ディクラインド：エクスチェンジ・バリエーション")
        self.assertEqual(noms_monde.nom("London System, with Bd3", "ja"), "ロンドン・システム、Bd3付き")
        self.assertEqual(noms_monde.nom("Caro-Kann Defense: Advance Variation", "ja"),
                         "カロ・カン・ディフェンス：アドバンス・バリエーション")
        self.assertEqual(i18n.termes("ja")["Défense sicilienne"], "シシリアン・ディフェンス")

    def test_niran_en_japonais(self):
        n = FausseNiran({"resume": "この手はQxf7#を許す。Nf3のほうがよかった。", "points": [],
                         "conseil": "相手の狙いを見よう。"})
        r = expliquer(B, M, V_GAFFE, "debutant", n, langue="ja")
        self.assertIn("JAPONAIS", n.messages[0]["content"])
        self.assertIn("Dxf7#", r["resume"])

    def test_tutoiement(self):
        n = FausseNiran({"reponse": "あなた様はまず展開すべきです。落ち着いて指そう。まず駒を出そう。"})
        r = discussion.repondre("?", [], [], {}, "", n, "ja")
        self.assertEqual(r["reponse"], "落ち着いて指そう。まず駒を出そう。")


if __name__ == "__main__":
    unittest.main()
