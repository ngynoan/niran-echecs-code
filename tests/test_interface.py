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
        js = (RACINE / "static" / "app.js").read_text(encoding="utf-8")
        ids = set(re.findall(r"\$\('([\w-]+)'\)", js))
        self.assertGreater(len(ids), 50)
        manquants = sorted(i for i in ids if f'id="{i}"' not in page and f'id="{i}"' not in js)
        self.assertEqual(manquants, [])

    def test_pas_de_nom_declare_deux_fois(self):
        """Deux « function x » (ou let/const) de même nom au premier niveau : le navigateur refuse TOUT le script."""
        js = (RACINE / "static" / "app.js").read_text(encoding="utf-8")
        noms = re.findall(r"^(?:async\s+)?function\s+(\w+)|^(?:let|const|var)\s+(\w+)", js, re.M)
        noms = [a or b for a, b in noms]
        self.assertGreater(len(noms), 50)
        self.assertEqual(sorted({n for n in noms if noms.count(n) > 1}), [])

    def test_pas_de_bouton_indice_sur_l_echiquier(self):
        """Retiré (dans toutes les langues) : ni bouton « 💡 Indice » dans la barre de l'échiquier, ni touche I,
        ni flèche du meilleur coup à la demande. L'indice des exercices (sans donner le coup) reste."""
        page = serveur.app.test_client().get("/").get_data(as_text=True)
        js = (RACINE / "static" / "app.js").read_text(encoding="utf-8")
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
