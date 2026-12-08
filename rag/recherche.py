"""
Recherche hybride dans la bibliothèque : trois classements fusionnés (« Reciprocal Rank Fusion ») :

  1. ÉTIQUETTES : celles que python-chess a calculées sur la position et le coup (motif:clouage, finale:tours…),
     comparées aux étiquettes des fiches — le signal le plus fiable, car calculé et non deviné ;
  2. MOTS : recherche plein texte FTS5 (sans accents) sur les faits du coup ;
  3. SENS : similarité des vecteurs EmbeddingGemma (si le modèle est installé et prêt).

Les fiches utilisées dans des explications notées 👍 remontent un peu, celles notées 👎 descendent.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field

import sqlite_vec

from rag.base import Base

RRF_K = 60
POIDS = {"etiquettes": 1.5, "sens": 1.0, "mots": 0.8}
POIDS_ETIQUETTE = {"motif": 3.0, "finale": 2.0, "structure": 2.0, "roi": 2.0, "materiel": 1.0, "phase": 0.5}
BONUS_NOTE = 0.001  # par 👍/👎 (plafonné à ±5) : déplace une fiche de quelques rangs, sans écraser la pertinence
_MOT = re.compile(r"[a-zàâäçéèêëîïôöùûüÿœæ]{4,}", re.I)
_VIDES = set("""avec dans pour mais donc alors cette cela comme plus moins tout tous toute toutes entre
leur leurs sont être fait faire peut sans sous chez elle elles nous ensuite après avant encore aussi très
coup coups pièce pièces adversaire""".split())


def correspond(requete: str, etiquette_fiche: str) -> bool:
    """« structure:pion_isole » (fiche) couvre « structure:pion_isole:noirs » (position)."""
    return (requete == etiquette_fiche or requete.startswith(etiquette_fiche + ":")
            or requete.startswith(etiquette_fiche + "_"))


@dataclass
class Resultat:
    fiche_id: str
    titre: str
    categorie: str
    texte: str
    score: float
    raisons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"id": self.fiche_id, "titre": self.titre, "categorie": self.categorie, "texte": self.texte,
                "score": round(self.score, 4), "raisons": self.raisons}


def _par_etiquettes(base: Base, etiquettes: dict[str, float]) -> list[tuple[int, float]]:
    """Morceaux des fiches qui partagent des étiquettes avec la position, du plus au moins pertinent.
    etiquettes : {étiquette: importance de 0 à 1} (un mat permis pèse plus qu'un contrôle du centre)."""
    scores = {}
    for r in base.c.execute("SELECT id, etiquettes FROM fiches"):
        s, touchees = 0.0, 0
        tags = r["etiquettes"].split()
        for t in tags:
            imp = max((w for q, w in etiquettes.items() if correspond(q, t)), default=0.0)
            s += POIDS_ETIQUETTE.get(t.split(":")[0], 1.0) * imp
            touchees += imp > 0
        if s > 0.6:  # une simple phase de jeu commune ne suffit pas
            # spécificité : la fiche consacrée au motif passe devant la fiche générale qui le cite parmi d'autres
            scores[r["id"]] = s * (1 + 0.25 * touchees / len(tags))
    out = []
    for fid, s in sorted(scores.items(), key=lambda x: -x[1]):
        for m in base.c.execute("SELECT id FROM morceaux WHERE fiche_id = ? ORDER BY ordre", (fid,)):
            out.append((m["id"], s))
    return out


def _par_mots(base: Base, texte: str, n: int = 30) -> list[int]:
    mots = []
    for m in _MOT.findall(texte.lower()):
        if m not in _VIDES and m not in mots:
            mots.append(m)
    if not mots:
        return []
    req = " OR ".join(f'"{m}"' for m in mots[:24])
    return [r[0] for r in base.c.execute(
        "SELECT rowid FROM morceaux_fts WHERE morceaux_fts MATCH ? ORDER BY bm25(morceaux_fts) LIMIT ?", (req, n))]


def _par_sens(base: Base, vecteur: list[float], n: int = 30) -> list[int]:
    return [r[0] for r in base.c.execute(
        "SELECT rowid FROM vec_morceaux WHERE embedding MATCH ? AND k = ? ORDER BY distance",
        (sqlite_vec.serialize_float32(vecteur), n))]


def rechercher(base: Base, texte: str, etiquettes: list[str] | dict[str, float],
               vecteur: list[float] | None = None, k: int = 3) -> list[Resultat]:
    """Les k fiches les plus utiles (le meilleur morceau de chacune)."""
    from rag.base import _lock

    if not isinstance(etiquettes, dict):
        etiquettes = {t: 1.0 for t in etiquettes}
    with _lock:
        classements = {"etiquettes": [m for m, _ in _par_etiquettes(base, etiquettes)],
                       "mots": _par_mots(base, texte)}
        if vecteur is not None:
            classements["sens"] = _par_sens(base, vecteur)
        score: dict[int, float] = {}
        raisons: dict[int, set] = {}
        for nom, liste in classements.items():
            for rang, mid in enumerate(liste):
                score[mid] = score.get(mid, 0.0) + POIDS[nom] / (RRF_K + rang + 1)
                raisons.setdefault(mid, set()).add(nom)
        if not score:
            return []
        notes = base.notes_des_fiches()
        lignes = {r["id"]: r for r in base.c.execute(
            f"SELECT m.id, m.texte, f.id AS fid, f.titre, f.categorie FROM morceaux m JOIN fiches f "
            f"ON f.id = m.fiche_id WHERE m.id IN ({','.join('?' * len(score))})", list(score))}
    meilleurs: dict[str, Resultat] = {}
    for mid, s in score.items():
        r = lignes.get(mid)
        if not r:
            continue
        s += BONUS_NOTE * max(-5, min(5, notes.get(r["fid"], 0)))
        if r["fid"] not in meilleurs or s > meilleurs[r["fid"]].score:
            meilleurs[r["fid"]] = Resultat(r["fid"], r["titre"], r["categorie"], r["texte"], s,
                                           sorted(raisons[mid]))
    return sorted(meilleurs.values(), key=lambda x: -x.score)[:k]


# ==========================================================================
# Service : base ouverte, bibliothèque indexée, vecteurs quand le modèle est prêt
# ==========================================================================
class RAG:
    def __init__(self, base: Base, embeddings=None):
        """embeddings : le module rag.embeddings (ou un faux pour les tests), None = sans vecteurs."""
        self.base = base
        self.emb = embeddings
        self.pret_vecteurs = False
        self.bilan: dict = {}
        self._lock = threading.Lock()

    def indexer(self) -> dict:
        """Indexe la bibliothèque (avec vecteurs si possible). À lancer en arrière-plan au démarrage."""
        from rag.indexation import indexer

        with self._lock:
            vect = None
            if self.emb is not None and self.emb.installed():
                try:
                    self.emb.start()
                    vect = self.emb.documents
                except Exception:  # noqa: BLE001 - sans vecteurs, la recherche marche quand même
                    vect = None
            try:
                self.bilan = indexer(self.base, vect)
            except Exception:  # noqa: BLE001
                if vect is None:
                    raise
                self.bilan = indexer(self.base, None)  # le modèle a échoué en route : on indexe sans vecteurs
                vect = None
            self.pret_vecteurs = vect is not None
            return self.bilan

    def rechercher(self, texte: str, etiquettes: list[str] | dict[str, float], k: int = 3) -> list[Resultat]:
        vecteur = None
        if self.pret_vecteurs:
            try:
                vecteur = self.emb.requete(texte)
            except Exception:  # noqa: BLE001
                vecteur = None
        return rechercher(self.base, texte, etiquettes, vecteur, k)
