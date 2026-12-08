"""Interface : la police est celle qui a été vérifiée au téléchargement, servie localement (aucune ressource
extérieure chargée par la page)."""

from __future__ import annotations

import hashlib
import re
import unittest
from pathlib import Path

import app as serveur

RACINE = Path(__file__).resolve().parent.parent
POLICES = RACINE / "static" / "vendor" / "fonts"
MODULES = RACINE / "static" / "js"


def script() -> str:
    """Tout le script de la page (les modules de static/js) mis bout à bout."""
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(MODULES.glob("*.js")))


def importes(js: str) -> list[tuple[str, str]]:
    """Les noms importés par un module : [(nom, chemin du module)]."""
    return [(n.strip(), source) for liste, source in re.findall(r"^import\s*\{([^}]*)\}\s*from\s*'([^']+)';", js, re.M)
            for n in liste.split(",") if n.strip()]
EMPREINTES = {
    "PlusJakartaSans-wght.ttf": "89b3fb38aa0d275d7a731d0d817a4f1622b316b4d7fbdedcf02ee9099ff68bc8",
    "OFL.txt": "995c7199cab65954f545996326755daee7b63cc6b42b06c13da1f9502ab08a99",
}


class TestInterface(unittest.TestCase):
    def test_police_verifiee(self):
        for nom, sha in EMPREINTES.items():
            self.assertEqual(hashlib.sha256((POLICES / nom).read_bytes()).hexdigest(), sha, nom)

    def test_police_servie_et_declaree(self):
        c = serveur.app.test_client()
        r = c.get("/static/vendor/fonts/PlusJakartaSans-wght.ttf")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data), 176_288)
        r.close()
        css = (RACINE / "static" / "style.css").read_text(encoding="utf-8")
        self.assertIn('url("/static/vendor/fonts/PlusJakartaSans-wght.ttf")', css)

    def test_elements_du_script_presents(self):
        """Chaque $('id') du script existe dans la page (ou est créé par le script lui-même) : un élément retiré
        de la page sans retoucher le script ferait planter un bouton."""
        page = serveur.app.test_client().get("/").get_data(as_text=True)
        js = script()
        ids = set(re.findall(r"\$\('([\w-]+)'\)", js))
        self.assertGreater(len(ids), 50)
        manquants = sorted(i for i in ids if f'id="{i}"' not in page and f'id="{i}"' not in js)
        self.assertEqual(manquants, [])

    def test_pas_de_nom_declare_deux_fois(self):
        """Deux « function x » (ou let/const, ou un nom importé) de même nom au premier niveau d'un module : le
        navigateur refuse TOUT le script."""
        total = 0
        for p in MODULES.glob("*.js"):
            js = p.read_text(encoding="utf-8")
            noms = re.findall(r"^(?:export\s+)?(?:async\s+)?function\s+([\w$]+)|^(?:export\s+)?(?:let|const|var)\s+([\w$]+)",
                              js, re.M)
            noms = [a or b for a, b in noms] + [n for n, _ in importes(js)]
            total += len(noms)
            self.assertEqual(sorted({n for n in noms if noms.count(n) > 1}), [], p.name)
        self.assertGreater(total, 150)

    def test_modules_relies(self):
        """La page charge le module d'entrée ; chaque nom importé d'un module est bien exporté par lui (sinon le
        navigateur refuse toute la page, sans autre message qu'une erreur dans la console)."""
        page = serveur.app.test_client().get("/").get_data(as_text=True)
        self.assertIn('<script type="module" src="/static/js/main.js"></script>', page)
        exports = {}
        for p in MODULES.glob("*.js"):
            exports[p.name] = set(re.findall(r"^export\s+(?:async\s+)?(?:function|const|let)\s+([\w$]+)",
                                             p.read_text(encoding="utf-8"), re.M))
        for p in MODULES.glob("*.js"):
            for nom, source in importes(p.read_text(encoding="utf-8")):
                if source.startswith("./"):
                    self.assertIn(nom, exports.get(source[2:], set()), f"{p.name} importe {nom} de {source}")
                else:
                    self.assertTrue((RACINE / source.lstrip("/")).is_file(), source)

    def test_pas_de_bouton_indice_sur_l_echiquier(self):
        """Retiré (dans toutes les langues) : ni bouton « 💡 Indice » dans la barre de l'échiquier, ni touche I,
        ni flèche du meilleur coup à la demande. L'indice des exercices (sans donner le coup) reste."""
        page = serveur.app.test_client().get("/").get_data(as_text=True)
        js = script()
        barre = page.split('class="barre-outils"')[1].split("</div>")[0]
        self.assertNotIn("Indice", barre)
        self.assertNotIn("b-indice", page + js)
        self.assertNotIn("montrerIndice(", js)
        self.assertNotIn("ev.key === 'i'", js)
        self.assertIn("montrerIndiceExercice", js)

    def test_rien_d_exterieur(self):
        page = serveur.app.test_client().get("/").get_data(as_text=True)
        css = (RACINE / "static" / "style.css").read_text(encoding="utf-8")
        for texte in (page, css):
            self.assertFalse(re.findall(r"(?:src|href|url)\(?=?[\"']?https?://", texte))


if __name__ == "__main__":
    unittest.main()
