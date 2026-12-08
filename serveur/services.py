"""Services partagés par les routes, créés au premier usage puis gardés : Stockfish, Maia, la base et la
bibliothèque (RAG), les parties importées, le compte Chess.com, les exercices. Plus la garde fair-play.

Les routes y accèdent toujours par le module (``services.engine()``, ``services.garde``) : un test peut ainsi
remplacer un service (``services._rag = …``, ``mock.patch.object(services, "maia")``)."""

from __future__ import annotations

import logging
import threading
from collections import Counter

import i18n
from moteur import maia as maia_mod
from moteur import stockfish
from parties.compte import Compte
from parties.fairplay import Garde
from parties.service import ServiceParties
from progres.exercices import Exercices
from progres.profil import profil as calculer_profil
from rag import embeddings
from rag.base import Base
from rag.recherche import RAG

journal = logging.getLogger(__name__)

# Profondeurs de calcul de Stockfish
PROFONDEUR_VERDICT = 16   # jugement d'un coup (échiquier, exercices, discussion)
PROFONDEUR_ANALYSE = 18   # barre d'évaluation
PROFONDEUR_FINALE = 18    # finales contre Stockfish

# Garde fair-play : AUCUN conseil (faits, verdict, évaluation, explication, débrief) pendant une partie en cours
# contre un humain. Chaque route qui conseille appelle garde.verifier().
garde = Garde()

_engine: stockfish.Engine | None = None
_engine_lock = threading.Lock()
_maia: maia_mod.Maia | None = None
_maia_lock = threading.Lock()
_rag: RAG | None = None
_rag_lock = threading.Lock()
_parties: ServiceParties | None = None
_parties_lock = threading.Lock()
_compte: Compte | None = None
_exercices: Exercices | None = None
_exercices_lock = threading.Lock()


def engine() -> stockfish.Engine:
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = stockfish.Engine()
        return _engine


def maia() -> maia_mod.Maia:
    global _maia
    with _maia_lock:
        if _maia is None:
            _maia = maia_mod.Maia()
        return _maia


def rag_service() -> RAG:
    """Base data/coach.db + bibliothèque, indexée en arrière-plan (vecteurs quand le modèle est prêt)."""
    global _rag
    with _rag_lock:
        if _rag is None:
            _rag = RAG(Base(), embeddings)
            threading.Thread(target=indexer_en_fond, daemon=True).start()
        return _rag


def indexer_en_fond() -> None:
    try:
        rag_service().indexer()
    except Exception as e:  # noqa: BLE001 - l'application marche sans bibliothèque
        journal.warning("Indexation de la bibliothèque impossible : %s", e)


def parties_service() -> ServiceParties:
    global _parties
    with _parties_lock:
        if _parties is None:
            _parties = ServiceParties(rag_service().base, garde)
            _parties.relancer_anciennes()
        return _parties


def compte() -> Compte:
    global _compte
    base = rag_service().base
    if _compte is None or _compte.base is not base:
        _compte = Compte(base)
    return _compte


def exercices() -> Exercices:
    global _exercices
    base = rag_service().base  # hors du verrou : rag_service prend le sien
    with _exercices_lock:
        if _exercices is None or _exercices.base is not base:
            _exercices = Exercices(base)
        return _exercices


def profil_joueur() -> dict:
    """Le profil du joueur (motifs d'erreurs, ouvertures, exercices) : page « Progresser » et discussion."""
    svc = parties_service()
    return calculer_profil(svc.pour_repertoire(), Counter(svc.base.motifs_erreurs()), exercices().bilan())


def langue() -> str:
    """Langue choisie dans l'application (réglage « langue », une de i18n.LANGUES). Au premier lancement d'une copie
    installée, c'est celle de son installateur (langue.ini), gardée ensuite comme si le joueur l'avait choisie."""
    base = rag_service().base
    choisie = base.reglage("langue", "")
    if not choisie:
        choisie = i18n.langue_installation()
        if choisie:
            base.regler("langue", choisie)
    return i18n.langue_valide(choisie)


def fermer() -> None:
    """Arrête Stockfish, Maia et l'analyse des parties (fermeture de l'application, fin des tests)."""
    global _engine, _maia, _parties
    with _engine_lock:
        if _engine:
            _engine.close()
            _engine = None
    with _maia_lock:
        if _maia:
            _maia.close()
            _maia = None
    with _parties_lock:
        if _parties:
            _parties.arreter()
            _parties = None
