"""
Base du coach (un seul fichier SQLite : data/coach.db).

  fiches / morceaux   la bibliothèque (fichiers Markdown de fiches/), découpée en morceaux
  morceaux_fts        recherche par mots (FTS5, sans accents)
  vec_morceaux        vecteurs de sens (sqlite-vec, 768 dimensions), si le modèle d'embeddings est installé
  erreurs             les imprécisions, erreurs et gaffes du joueur (pour le profil, les puzzles, les rappels)
  retours             les 👍 / 👎 donnés aux explications de Niran (et les fiches qu'elle avait utilisées)
"""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import sqlite_vec

from config import COPIE_PARTAGEE, DATA_DIR

DB_PATH = DATA_DIR / "coach.db"
DIM = 768

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS fiches (
    id TEXT PRIMARY KEY, titre TEXT NOT NULL, categorie TEXT NOT NULL, etiquettes TEXT NOT NULL DEFAULT '',
    texte TEXT NOT NULL, fichier TEXT NOT NULL, empreinte TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS morceaux (
    id INTEGER PRIMARY KEY, fiche_id TEXT NOT NULL REFERENCES fiches(id) ON DELETE CASCADE,
    ordre INTEGER NOT NULL, texte TEXT NOT NULL, vecteur INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS morceaux_fiche ON morceaux(fiche_id);
CREATE VIRTUAL TABLE IF NOT EXISTS morceaux_fts USING fts5(titre, texte, tokenize='unicode61 remove_diacritics 2');
CREATE VIRTUAL TABLE IF NOT EXISTS vec_morceaux USING vec0(embedding float[{DIM}]);
CREATE TABLE IF NOT EXISTS erreurs (
    id INTEGER PRIMARY KEY, date TEXT NOT NULL, origine TEXT NOT NULL, fen TEXT NOT NULL, uci TEXT NOT NULL,
    san TEXT NOT NULL, verdict TEXT NOT NULL, perte REAL NOT NULL, meilleur TEXT, meilleur_uci TEXT,
    etiquettes TEXT NOT NULL DEFAULT '', UNIQUE(fen, uci, origine));
CREATE TABLE IF NOT EXISTS retours (
    id INTEGER PRIMARY KEY, date TEXT NOT NULL, fen TEXT NOT NULL, uci TEXT NOT NULL, mode TEXT NOT NULL,
    niveau TEXT NOT NULL, note INTEGER NOT NULL, resume TEXT NOT NULL, explication TEXT NOT NULL,
    etiquettes TEXT NOT NULL DEFAULT '', fiches TEXT NOT NULL DEFAULT '',
    UNIQUE(fen, uci, mode, niveau));
CREATE TABLE IF NOT EXISTS parties (
    id TEXT PRIMARY KEY, source TEXT NOT NULL, joueur TEXT NOT NULL, couleur TEXT NOT NULL, date TEXT NOT NULL,
    blancs TEXT NOT NULL, noirs TEXT NOT NULL, elo_blancs INTEGER, elo_noirs INTEGER, resultat TEXT NOT NULL,
    score REAL NOT NULL, fin TEXT NOT NULL, cadence TEXT NOT NULL, controle TEXT NOT NULL DEFAULT '',
    ouverture TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '', fen_depart TEXT, coups TEXT NOT NULL,
    analyse TEXT, bilan TEXT, analysee_le TEXT);
CREATE INDEX IF NOT EXISTS parties_date ON parties(date DESC);
CREATE TABLE IF NOT EXISTS reglages (cle TEXT PRIMARY KEY, valeur TEXT NOT NULL);
"""

MIGRATIONS = [  # colonnes ajoutées après coup : (table, colonne, définition)
    ("erreurs", "partie_id", "TEXT"),
]

_lock = threading.RLock()

# Le compte Chess.com par défaut (réglage « pseudo_chesscom » vide). Une copie installée chez un ami n'en a aucun :
# elle ne suit personne tant que l'ami n'a pas lié son propre compte.
PSEUDO_DEFAUT = "" if COPIE_PARTAGEE else "ChLiannn"
# Tout ce qui vient des parties ne compte que pour le compte lié (changer de compte ne mélange pas les chiffres) :
PARTIE_DU_COMPTE = "lower(joueur) = lower(?)"
ERREUR_DU_COMPTE = "(partie_id IS NULL OR partie_id IN (SELECT id FROM parties WHERE lower(joueur) = lower(?)))"


def connecter(path: Path | None = None) -> sqlite3.Connection:
    path = path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(path, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.enable_load_extension(True)
    sqlite_vec.load(c)
    c.enable_load_extension(False)
    c.execute("PRAGMA foreign_keys = ON")
    c.execute("PRAGMA journal_mode = WAL")
    c.executescript(SCHEMA)
    for table, col, definition in MIGRATIONS:
        if col not in {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}:
            c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {definition}")
    c.commit()
    return c


class Base:
    """Accès à la base, sûr entre les fils d'exécution du serveur (un verrou, une connexion)."""

    def __init__(self, path: Path | None = None):
        self.c = connecter(path)

    @contextmanager
    def tx(self):
        with _lock:
            try:
                yield self.c
                self.c.commit()
            except Exception:
                self.c.rollback()
                raise

    def fermer(self) -> None:
        self.c.close()

    # ------------------------------------------------------------------ erreurs
    def noter_erreur(self, origine: str, fen: str, uci: str, san: str, verdict: str, perte: float,
                     meilleur: str | None, meilleur_uci: str | None, etiquettes: list[str],
                     partie_id: str | None = None, date: str | None = None) -> None:
        with self.tx() as c:
            c.execute("INSERT OR IGNORE INTO erreurs (date, origine, fen, uci, san, verdict, perte, meilleur, "
                      "meilleur_uci, etiquettes, partie_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (date or _maintenant(), origine, fen, uci, san, verdict, perte, meilleur, meilleur_uci,
                       " ".join(etiquettes), partie_id))

    def pseudo_actif(self) -> str:
        """Le compte Chess.com lié : ses parties (et leurs fautes) sont les seules comptées."""
        return self.reglage("pseudo_chesscom", "") or PSEUDO_DEFAUT

    def motifs_erreurs(self) -> dict[str, int]:
        """Nombre de fautes par étiquette « motif:… » : échiquier libre, Maia et parties du compte lié."""
        out: dict[str, int] = {}
        with _lock:
            for r in self.c.execute(f"SELECT etiquettes FROM erreurs WHERE {ERREUR_DU_COMPTE}",
                                    (self.pseudo_actif(),)):
                for t in r["etiquettes"].split():
                    if t.startswith("motif:"):
                        out[t] = out.get(t, 0) + 1
        return out

    # ------------------------------------------------------------------ réglages
    def reglage(self, cle: str, defaut: str = "") -> str:
        with _lock:
            r = self.c.execute("SELECT valeur FROM reglages WHERE cle = ?", (cle,)).fetchone()
        return r["valeur"] if r else defaut

    def regler(self, cle: str, valeur: str) -> None:
        with self.tx() as c:
            c.execute("INSERT INTO reglages (cle, valeur) VALUES (?, ?) ON CONFLICT(cle) DO UPDATE SET "
                      "valeur = excluded.valeur", (cle, valeur))

    def erreurs_semblables(self, etiquettes: list[str], exclure_fen: str = "",
                           exclure_partie: str | None = None) -> dict[str, int]:
        """Combien de fois le joueur a déjà fait une erreur avec chacun de ces motifs (hors cette position et,
        en débrief, hors la partie revue : une faute plus loin dans la même partie n'est pas « déjà vue »)."""
        motifs = [t for t in etiquettes if t.startswith("motif:")]
        out = {}
        pseudo = self.pseudo_actif()
        with _lock:
            for m in motifs:
                n = self.c.execute("SELECT COUNT(*) FROM erreurs WHERE (' ' || etiquettes || ' ') LIKE ? "
                                   f"AND fen != ? AND partie_id IS NOT ? AND {ERREUR_DU_COMPTE}",
                                   (f"% {m} %", exclure_fen, exclure_partie or "\x00", pseudo)).fetchone()[0]
                if n:
                    out[m] = n
        return out

    # ------------------------------------------------------------------ retours 👍 / 👎
    def noter_retour(self, fen: str, uci: str, mode: str, niveau: str, note: int, explication: dict,
                     etiquettes: list[str]) -> None:
        fiches = " ".join(f["id"] for f in explication.get("fiches", []))
        with self.tx() as c:
            c.execute("INSERT INTO retours (date, fen, uci, mode, niveau, note, resume, explication, etiquettes, "
                      "fiches) VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(fen, uci, mode, niveau) DO UPDATE SET "
                      "date=excluded.date, note=excluded.note, resume=excluded.resume, "
                      "explication=excluded.explication, fiches=excluded.fiches",
                      (_maintenant(), fen, uci, mode, niveau, 1 if note > 0 else -1,
                       explication.get("resume", ""), json.dumps(explication, ensure_ascii=False),
                       " ".join(etiquettes), fiches))

    def notes_des_fiches(self) -> dict[str, int]:
        """Somme des 👍 (+1) et 👎 (−1) reçus par les explications qui ont utilisé chaque fiche."""
        out: dict[str, int] = {}
        with _lock:
            for r in self.c.execute("SELECT fiches, note FROM retours WHERE fiches != ''"):
                for fid in r["fiches"].split():
                    out[fid] = out.get(fid, 0) + r["note"]
        return out

    def bonnes_explications(self, etiquettes: list[str], niveau: str, exclure: tuple[str, str] = ("", ""),
                            n: int = 1) -> list[dict]:
        """Explications notées 👍 sur des positions qui partagent le plus de motifs avec celle-ci."""
        motifs = {t for t in etiquettes if t.startswith(("motif:", "finale:", "phase:"))}
        if not motifs:
            return []
        cands = []
        with _lock:
            for r in self.c.execute("SELECT * FROM retours WHERE note > 0 AND niveau = ? AND mode = 'coup'",
                                    (niveau,)):
                if (r["fen"], r["uci"]) == exclure:
                    continue
                commun = motifs & set(r["etiquettes"].split())
                if len([t for t in commun if not t.startswith("phase:")]) >= 1:
                    cands.append((len(commun), r["date"], json.loads(r["explication"])))
        cands.sort(key=lambda x: (x[0], x[1]), reverse=True)  # le plus de motifs communs, puis la plus récente
        return [c[2] for c in cands[:n]]


def _maintenant() -> str:
    return datetime.now().isoformat(timespec="seconds")
