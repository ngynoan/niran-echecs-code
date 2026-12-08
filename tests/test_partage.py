"""Copie partagée : partage.json, mises à jour automatiques (GitHub), composants installés depuis l'application,
préparation de l'installateur. Jamais de réseau, jamais de vrai téléchargement, jamais de vrai installateur lancé."""

from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import app as serveur
import composants
import config
import i18n
import majauto
from outils import partager
from rag import base as base_mod

RACINE = Path(__file__).resolve().parent.parent


class FausseReponse(io.BytesIO):
    def __init__(self, data: bytes, url: str = "https://objects.githubusercontent.com/x"):
        super().__init__(data)
        self._url = url

    def geturl(self):
        return self._url


def publiee(version="2026.12.09.1000", data=b"installateur", sha=None, url=None, taille=None):
    return {"tag_name": f"v{version}", "body": f"Nouveautés\n\nsha256: {sha or hashlib.sha256(data).hexdigest()}",
            "assets": [{"name": majauto.ASSET, "size": len(data) if taille is None else taille,
                        "browser_download_url": url or f"https://github.com/u/niran-echecs/releases/download/v{version}/x"}]}


class TestPartageJson(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def test_absent_ou_invalide(self):
        self.assertEqual(config._partage(self.dir), {})
        (self.dir / "partage.json").write_text("pas du json", encoding="utf-8")
        self.assertEqual(config._partage(self.dir), {})
        (self.dir / "partage.json").write_text(json.dumps({"partage": "oui", "version": "1"}), encoding="utf-8")
        self.assertEqual(config._partage(self.dir), {})
        (self.dir / "partage.json").write_text("[1, 2]", encoding="utf-8")
        self.assertEqual(config._partage(self.dir), {})

    def test_valide(self):
        d = {"partage": True, "version": "2026.12.08.1200", "depot": "ami/niran-echecs"}
        (self.dir / "partage.json").write_text(json.dumps(d), encoding="utf-8")
        self.assertEqual(config._partage(self.dir), d)

    def test_ce_pc_n_est_pas_une_copie_partagee(self):
        self.assertFalse(config.COPIE_PARTAGEE)
        self.assertFalse(majauto.ACTIVE)
        self.assertEqual(base_mod.PSEUDO_DEFAUT, "ChLiannn")


class TestMajauto(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        for nom, val in {"ACTIVE": True, "VERSION": "2026.12.08.1200", "DEPOT": "ami/niran-echecs",
                         "DOSSIER": self.dir, "RESEAU_AUTORISE": True}.items():
            mock.patch.object(majauto, nom, val).start()
        majauto._cache.update(t=0.0, version=None)
        majauto._etat.update(etat="rien", progres=0, erreur="")
        self.addCleanup(majauto._cache.update, t=0.0, version=None)
        self.addCleanup(majauto._etat.update, etat="rien", progres=0, erreur="")
        self.popen = mock.patch.object(majauto.subprocess, "Popen").start()
        mock.patch.object(majauto.time, "sleep").start()
        self.addCleanup(mock.patch.stopall)

    def _github(self, release: dict, fichier: bytes = b"installateur"):
        def get(url, timeout=10):
            if url.startswith(majauto.API):
                return FausseReponse(json.dumps(release).encode(), url)
            return FausseReponse(fichier)
        return mock.patch.object(majauto, "_get", side_effect=get)

    def test_seul_github_en_https(self):
        self.assertTrue(majauto.fiable("https://api.github.com/repos/a/b"))
        self.assertTrue(majauto.fiable("https://objects.githubusercontent.com/f"))
        for url in ("http://github.com/a", "https://github.com.evil.example/a", "https://example.com/x",
                    "file:///C:/x.exe", "https://githubusercontent.com.evil.example/x"):
            self.assertFalse(majauto.fiable(url), url)
        with self.assertRaises(ValueError):
            majauto._get("https://example.com/installateur.exe")

    def test_redirection_hors_de_github_refusee(self):
        rep = FausseReponse(b"x", "https://example.com/ailleurs")
        with mock.patch.object(majauto.urllib.request, "urlopen", return_value=rep):
            with self.assertRaises(ValueError):
                majauto._get("https://github.com/u/d/releases/download/v1/x")

    def test_reseau_coupe_pendant_les_tests(self):
        with mock.patch.object(majauto, "RESEAU_AUTORISE", False), \
             mock.patch.object(majauto.urllib.request, "urlopen") as urlopen:
            with self.assertRaises(OSError):
                majauto._get("https://api.github.com/repos/a/b/releases/latest")
        urlopen.assert_not_called()

    def test_version_publiee_incomplete_ignoree(self):
        self.assertIsNotNone(majauto._publiee(publiee()))
        sans_sha = publiee()
        sans_sha["body"] = "Nouveautés"
        self.assertIsNone(majauto._publiee(sans_sha))
        self.assertIsNone(majauto._publiee({**publiee(), "assets": []}))
        self.assertIsNone(majauto._publiee(publiee(taille=majauto.TAILLE_MAX + 1)))
        self.assertIsNone(majauto._publiee(publiee(url="https://example.com/x.exe")))

    def test_nouvelle_version_proposee(self):
        with self._github(publiee("2026.12.09.1000")):
            m = majauto.verifier()
        self.assertEqual(m, {"disponible": True, "version": "2026.12.09.1000", "actuelle": "2026.12.08.1200",
                             "notes": "Nouveautés"})

    def test_meme_version_ou_plus_ancienne(self):
        for v in ("2026.12.08.1200", "2026.12.07.2359"):
            majauto._cache.update(t=0.0)
            with self._github(publiee(v)):
                self.assertFalse(majauto.verifier()["disponible"], v)

    def test_hors_ligne(self):
        with mock.patch.object(majauto, "_get", side_effect=OSError("hors ligne")):
            self.assertFalse(majauto.verifier()["disponible"])

    def test_inactive_sur_ce_pc(self):
        with mock.patch.object(majauto, "ACTIVE", False), mock.patch.object(majauto, "_get") as get:
            self.assertEqual(majauto.verifier(), {"disponible": False})
            self.assertEqual(majauto.lancer(lambda: None)["etat"], "erreur")
        get.assert_not_called()

    def _lancer(self, release, fichier):
        fini = threading.Event()
        quitter = mock.Mock(side_effect=fini.set)
        with self._github(release, fichier):
            majauto.lancer(quitter)
            for t in threading.enumerate():
                if t.name == "mise-a-jour":
                    t.join(5)
        return quitter

    def test_mise_a_jour_verifiee_puis_installee_et_relancee(self):
        data = b"installateur de la nouvelle version"
        quitter = self._lancer(publiee(data=data), data)
        self.assertEqual(majauto.etat()["etat"], "installation")
        quitter.assert_called_once()
        args = self.popen.call_args[0][0]
        self.assertEqual(Path(args[0]), self.dir / majauto.ASSET)
        self.assertIn("/VERYSILENT", args)
        self.assertIn("/RELANCER=1", args)
        self.assertEqual((self.dir / majauto.ASSET).read_bytes(), data)

    def test_fichier_abime_jamais_lance(self):
        quitter = self._lancer(publiee(data=b"le bon fichier"), b"un fichier modifie")
        self.assertEqual(majauto.etat()["etat"], "erreur")
        self.assertIn("abîmé", majauto.etat()["erreur"])
        self.popen.assert_not_called()
        quitter.assert_not_called()
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_fichier_trop_long_jamais_lance(self):
        quitter = self._lancer(publiee(data=b"court"), b"court mais suivi d'autre chose")
        self.assertEqual(majauto.etat()["etat"], "erreur")
        self.popen.assert_not_called()
        quitter.assert_not_called()


class TestComposants(unittest.TestCase):
    def setUp(self):
        self.installes = {"stockfish": True, "niran": False, "maia": False, "bibliotheque": True}
        self.ordre = []

        def module(cid, taille):
            def installer(progres):
                self.ordre.append(cid)
                progres(f"{cid}.bin")(taille // 2, taille)
                if cid == getattr(self, "panne", None):
                    raise composants.maia.MaiaError("Téléchargement interrompu.")
                self.installes[cid] = True
            return (lambda: self.installes[cid], lambda: taille, installer)

        faux = {c: module(c, t) for c, t in
                {"stockfish": 80, "niran": 4000, "maia": 300, "bibliotheque": 330}.items()}
        mock.patch.object(composants, "_modules", return_value=faux).start()
        self.addCleanup(mock.patch.stopall)
        composants._etat.update(etat="rien", composant="", fichier="", fait=0, total=0, erreur="")
        self.addCleanup(composants._etat.update, etat="rien", erreur="")

    def _attendre(self):
        for t in threading.enumerate():
            if t.name == "composants":
                t.join(5)

    def test_liste(self):
        d = composants.liste()
        self.assertEqual([c["id"] for c in d["composants"]], ["stockfish", "niran", "maia", "bibliotheque"])
        self.assertEqual(d["manque"], 4300)
        self.assertFalse(d["tout"])
        self.assertEqual(d["composants"][0]["taille"], 0)

    def test_installe_ce_qui_manque_dans_l_ordre(self):
        apres = mock.Mock()
        composants.lancer(apres)
        self._attendre()
        self.assertEqual(self.ordre, ["niran", "maia"])
        self.assertEqual(composants.liste()["installation"]["etat"], "fini")
        self.assertTrue(composants.liste()["tout"])
        apres.assert_called_once()

    def test_panne_arrete_et_explique(self):
        self.panne = "niran"
        apres = mock.Mock()
        composants.lancer(apres)
        self._attendre()
        self.assertEqual(self.ordre, ["niran"])
        inst = composants.liste()["installation"]
        self.assertEqual(inst["etat"], "erreur")
        self.assertIn("interrompu", inst["erreur"])
        apres.assert_not_called()

    def test_vrais_composants_jamais_telecharges_pendant_les_tests(self):
        mock.patch.stopall()  # les vrais modules, avec leur téléchargement coupé (tests/__init__.py)
        from moteur import stockfish
        with self.assertRaises(RuntimeError):
            stockfish.download({}, Path("x"))


class TestAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = serveur.app.test_client()

    def test_page_sans_mise_a_jour_sur_ce_pc(self):
        html = self.c.get("/").get_data(as_text=True)
        self.assertNotIn("data-partage", html)
        self.assertIn('id="fenetre-maj"', html)
        self.assertIn('id="fenetre-composants"', html)

    def test_page_copie_partagee(self):
        with mock.patch.object(majauto, "ACTIVE", True), mock.patch.object(majauto, "VERSION", "2026.12.08.1200"):
            html = self.c.get("/").get_data(as_text=True)
        self.assertIn("<body data-partage>", html)
        self.assertIn("v2026.12.08.1200", html)

    def test_maj_sur_ce_pc(self):
        self.assertEqual(self.c.get("/api/maj").get_json(), {"disponible": False})
        r = self.c.post("/api/maj", json={})
        self.assertEqual(r.status_code, 400)
        self.assertIn("copie installée", r.get_json()["erreur"])

    def test_composants(self):
        d = self.c.get("/api/composants").get_json()
        self.assertEqual(len(d["composants"]), 4)
        self.assertIn(d["installation"]["etat"], ("rien", "fini", "erreur"))
        with mock.patch.object(composants, "lancer") as lancer:
            self.assertEqual(self.c.post("/api/composants", json={}).status_code, 200)
        lancer.assert_called_once()


class TestInstallateur(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        mock.patch.object(partager, "STAGE", self.dir / "installation").start()
        self.addCleanup(mock.patch.stopall)

    def _compiler(self, avec_data=False):
        def compiler(dossier):
            (dossier / "programme").mkdir(parents=True)
            (dossier / "Niran Échecs.exe").write_bytes(b"MZ")
            if avec_data:
                (dossier / "programme" / "data").mkdir()
        return mock.patch.object(partager.compiler, "compiler", side_effect=compiler)

    def test_preparer(self):
        with self._compiler():
            partager.preparer("2026.12.08.1200", "ami/niran-echecs")
        stage = self.dir / "installation"
        self.assertEqual(json.loads((stage / "partage.json").read_text(encoding="utf-8")),
                         {"partage": True, "version": "2026.12.08.1200", "depot": "ami/niran-echecs"})
        self.assertEqual(len(list((stage / "fiches").rglob("*.md"))), len(list((RACINE / "fiches").rglob("*.md"))))
        self.assertFalse((stage / "data").exists())

    def test_jamais_de_dossier_data(self):
        with self._compiler(avec_data=True), self.assertRaises(RuntimeError):
            partager.preparer("1", "")

    def test_numeros_de_version(self):
        self.assertEqual(partager.suivante("1.0"), "1.1")
        self.assertEqual(partager.suivante("1.9"), "1.10")
        self.assertEqual(partager.suivante("2"), "2.1")
        self.assertGreater(majauto._cle("1.10"), majauto._cle("1.9"))
        fichier = self.dir / "version.txt"
        with mock.patch.object(partager, "VERSION_FICHIER", fichier), \
             mock.patch.object(partager, "derniere_publiee", return_value="") as publiee:
            self.assertEqual(partager.prochaine_version("ami/niran-echecs"), "1.0")  # la première
            fichier.write_text("1.0\n", encoding="utf-8")
            self.assertEqual(partager.prochaine_version("ami/niran-echecs"), "1.1")
            publiee.return_value = "1.4"  # GitHub plus loin que ce PC : on suit GitHub
            self.assertEqual(partager.prochaine_version("ami/niran-echecs"), "1.5")
            fichier.write_text("2026.12.08.1300\n", encoding="utf-8")  # ancien numéro daté, jamais distribué
            publiee.return_value = ""
            self.assertEqual(partager.prochaine_version(""), "1.0")

    def test_script_inno(self):
        brut = (RACINE / "outils" / "installateur.iss").read_bytes()
        self.assertTrue(brut.startswith(b"\xef\xbb\xbf"), "Inno Setup lit l'UTF-8 avec BOM")
        iss = brut.decode("utf-8-sig")
        self.assertIn("PrivilegesRequired=lowest", iss)
        self.assertIn("{param:relancer|0}", iss)
        suppressions = [ligne for ligne in iss.split("[InstallDelete]")[1].split("[Icons]")[0].splitlines()
                        if ligne.startswith("Type:")]
        self.assertEqual(len(suppressions), 2)
        self.assertFalse([s for s in suppressions if "data" in s])  # une mise à jour ne touche jamais aux données
        self.assertIn("OutputBaseFilename=" + partager.NOM_INSTALLATEUR.removesuffix(".exe"), iss)
        langues = re.findall(r'^Name: "(\w+)"; MessagesFile:', iss, re.M)
        self.assertEqual(langues, ["fr", "en", "de", "nl", "es", "pt", "ru", "ja"])  # (pas de chinois dans Inno Setup)
        for langue in langues:
            for message in ("Bureau", "Raccourcis", "Ouvrir", "Commentaire", "SupprimerDonnees"):
                self.assertIn(f"\n{langue}.{message}=", iss)
        # langue de l'application au premier lancement : écrite seulement à la première installation
        ini = iss.split("[INI]")[1].split("[InstallDelete]")[0]
        self.assertIn('Filename: "{app}\\' + i18n.FICHIER_INSTALLATION + '"', ini)
        self.assertIn('Key: "langue"', ini)
        self.assertIn("Check: PremiereInstallation", ini)
        self.assertIn("not DirExists(ExpandConstant('{app}\\data'))", iss)

    def test_installateurs_par_langue(self):
        self.assertEqual(partager.LANGUES_INSTALLATEUR, i18n.LANGUES)
        appels = []
        sortie = self.dir / "sortie"
        with self._compiler(), mock.patch.object(partager, "iscc", return_value=Path("ISCC.exe")), \
             mock.patch.object(partager, "PARTAGE_DIR", self.dir / "partage"), \
             mock.patch.object(partager.subprocess, "run", side_effect=lambda cmd, **k: appels.append(cmd)):
            chemins = partager.construire_langues("1.2", "ami/niran-echecs", sortie)
        self.assertEqual([c.name for c in chemins], [f"Niran-Echecs-Installation-{l}.exe" for l in i18n.LANGUES])
        self.assertEqual(len(appels), len(i18n.LANGUES))  # le programme est compilé une fois, l'installateur 9 fois
        for langue, cmd in zip(i18n.LANGUES, appels):
            self.assertIn(f"/DLANGUE_APP={langue}", cmd)
            self.assertIn(f"/DLANGUE_SETUP={'en' if langue == 'zh' else langue}", cmd)  # pas de chinois dans Inno
            self.assertIn(f"/FNiran-Echecs-Installation-{langue}", cmd)
            self.assertIn("/DVERSION=1.2", cmd)


if __name__ == "__main__":
    unittest.main()
