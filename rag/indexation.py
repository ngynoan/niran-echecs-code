"""
Indexation de la bibliothèque : les fichiers Markdown de fiches/ deviennent des fiches découpées en morceaux,
cherchables par mots (FTS5) et par sens (vecteurs). Seules les fiches modifiées sont réindexées.

Format d'une fiche (plusieurs fiches par fichier) :

    ## Le clouage
    <!-- id: clouage | categorie: tactique | etiquettes: motif:clouage phase:milieu -->
    Texte de la fiche…
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from config import BASE_DIR
from rag.base import Base

FICHES_DIR = BASE_DIR / "fiches"
MORCEAU_MAX = 700  # caractères par morceau (une idée, quelques phrases)
_TETE = re.compile(r"^## (.+?)\s*\n<!--(.*?)-->\s*\n", re.M | re.S)


@dataclass
class Fiche:
    id: str
    titre: str
    categorie: str
    etiquettes: list[str]
    texte: str
    fichier: str

    @property
    def empreinte(self) -> str:
        return hashlib.sha256(f"{self.titre}|{self.categorie}|{' '.join(self.etiquettes)}|{self.texte}"
                              .encode()).hexdigest()


def lire_fiches(dossier: Path = FICHES_DIR) -> list[Fiche]:
    fiches, vus = [], set()
    for path in sorted(dossier.glob("*.md")):
        txt = path.read_text(encoding="utf-8")
        tetes = list(_TETE.finditer(txt))
        for i, m in enumerate(tetes):
            meta = dict((k.strip(), v.strip()) for k, v in
                        (p.split(":", 1) for p in m.group(2).split("|") if ":" in p))
            fin = tetes[i + 1].start() if i + 1 < len(tetes) else len(txt)
            corps = txt[m.end():fin].strip()
            fid = meta.get("id") or re.sub(r"\W+", "_", m.group(1).lower()).strip("_")
            if fid in vus:
                raise ValueError(f"Fiche en double : {fid} ({path.name})")
            vus.add(fid)
            fiches.append(Fiche(fid, m.group(1).strip(), meta.get("categorie", "divers"),
                                meta.get("etiquettes", "").split(), corps, path.name))
    return fiches


def decouper(texte: str, maxi: int = MORCEAU_MAX) -> list[str]:
    """Par paragraphes, regroupés jusqu'à ~maxi caractères (un paragraphe trop long est coupé aux phrases)."""
    paras = []
    for p in re.split(r"\n\s*\n", texte.strip()):
        p = " ".join(p.split())
        while len(p) > maxi:
            coupe = p.rfind(". ", 0, maxi)
            coupe = coupe + 1 if coupe > maxi // 3 else maxi
            paras.append(p[:coupe].strip())
            p = p[coupe:].strip()
        if p:
            paras.append(p)
    out, cur = [], ""
    for p in paras:
        if cur and len(cur) + len(p) + 1 > maxi:
            out.append(cur)
            cur = p
        else:
            cur = f"{cur}\n{p}" if cur else p
    if cur:
        out.append(cur)
    return out


Vectoriser = Callable[[list[tuple[str, str]]], list[list[float]]]


def indexer(base: Base, vectoriser: Vectoriser | None, dossier: Path = FICHES_DIR) -> dict:
    """Met la base à jour. vectoriser=None : sans vecteurs (recherche par mots et étiquettes seulement).
    Renvoie un bilan {ajoutees, modifiees, supprimees, inchangees, vecteurs}."""
    import sqlite_vec

    fiches = lire_fiches(dossier)
    bilan = {"ajoutees": 0, "modifiees": 0, "supprimees": 0, "inchangees": 0, "vecteurs": 0}
    with base.tx() as c:
        existantes = {r["id"]: r["empreinte"] for r in c.execute("SELECT id, empreinte FROM fiches")}
        for fid in set(existantes) - {f.id for f in fiches}:
            _supprimer(c, fid)
            bilan["supprimees"] += 1
        for f in fiches:
            if existantes.get(f.id) == f.empreinte:
                bilan["inchangees"] += 1
                continue
            bilan["modifiees" if f.id in existantes else "ajoutees"] += 1
            _supprimer(c, f.id)
            c.execute("INSERT INTO fiches (id, titre, categorie, etiquettes, texte, fichier, empreinte) "
                      "VALUES (?,?,?,?,?,?,?)", (f.id, f.titre, f.categorie, " ".join(f.etiquettes), f.texte,
                                                 f.fichier, f.empreinte))
            for i, m in enumerate(decouper(f.texte)):
                mid = c.execute("INSERT INTO morceaux (fiche_id, ordre, texte) VALUES (?,?,?)",
                                (f.id, i, m)).lastrowid
                c.execute("INSERT INTO morceaux_fts (rowid, titre, texte) VALUES (?,?,?)", (mid, f.titre, m))
    if vectoriser is not None:  # vecteurs manquants (nouvelles fiches, ou modèle installé après coup)
        manquants = base.c.execute("SELECT m.id, f.titre, m.texte FROM morceaux m JOIN fiches f "
                                   "ON f.id = m.fiche_id WHERE m.vecteur = 0").fetchall()
        if manquants:
            vecs = vectoriser([(r["titre"], r["texte"]) for r in manquants])
            with base.tx() as c:
                for r, v in zip(manquants, vecs):
                    c.execute("INSERT OR REPLACE INTO vec_morceaux (rowid, embedding) VALUES (?, ?)",
                              (r["id"], sqlite_vec.serialize_float32(v)))
                    c.execute("UPDATE morceaux SET vecteur = 1 WHERE id = ?", (r["id"],))
            bilan["vecteurs"] = len(manquants)
    return bilan


def _supprimer(c, fid: str) -> None:
    for (mid,) in c.execute("SELECT id FROM morceaux WHERE fiche_id = ?", (fid,)).fetchall():
        c.execute("DELETE FROM morceaux_fts WHERE rowid = ?", (mid,))
        c.execute("DELETE FROM vec_morceaux WHERE rowid = ?", (mid,))
    c.execute("DELETE FROM morceaux WHERE fiche_id = ?", (fid,))
    c.execute("DELETE FROM fiches WHERE id = ?", (fid,))
