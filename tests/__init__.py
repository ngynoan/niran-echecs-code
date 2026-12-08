"""Garde-fous communs à tous les tests :
- la base du coach est une base TEMPORAIRE (jamais data/coach.db, qui contient les erreurs et les 👍/👎 du joueur) ;
- le serveur d'embeddings n'est jamais lancé (les tests de recherche utilisent de faux vecteurs) ;
- aucun accès à Chess.com (les tests utilisent des parties écrites à la main)."""

import atexit
import shutil
import tempfile
from pathlib import Path

from rag import base as _base
from rag import embeddings as _embeddings

_TMP = Path(tempfile.mkdtemp(prefix="niran_echecs_tests_"))
_base.DB_PATH = _TMP / "coach_test.db"
_embeddings.installed = lambda: False


def _jamais(*_a, **_k):
    raise RuntimeError("Les tests ne lancent jamais le vrai serveur d'embeddings.")


_embeddings.start = _jamais

# jamais de réseau : ni import de parties, ni suivi de Chess.com
from parties import service as _service  # noqa: E402
from parties import sources as _sources  # noqa: E402


def _pas_de_reseau(*_a, **_k):
    raise _sources.SourceError("Les tests n'utilisent pas le réseau.")


_sources._get = _pas_de_reseau
_sources._http = _pas_de_reseau
_service.SUIVI_AUTORISE = False

# jamais de téléchargement (composants) ni de regard sur GitHub (mises à jour de la copie partagée)
import majauto as _majauto  # noqa: E402
import niran_client as _niran_client  # noqa: E402
from moteur import maia as _maia  # noqa: E402
from moteur import stockfish as _stockfish  # noqa: E402


def _pas_de_telechargement(*_a, **_k):
    raise RuntimeError("Les tests ne téléchargent jamais rien.")


for _m in (_stockfish, _maia, _niran_client, _embeddings):
    _m.download = _pas_de_telechargement
_majauto.RESEAU_AUTORISE = False
atexit.register(shutil.rmtree, _TMP, ignore_errors=True)
