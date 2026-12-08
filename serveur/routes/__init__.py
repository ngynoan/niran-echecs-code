"""Les routes de l'API, une par domaine (Blueprint Flask)."""

from serveur.routes import coach, compte, echiquier, maia, ouvertures, parties, progres, systeme

BLUEPRINTS = (echiquier.bp, systeme.bp, coach.bp, parties.bp, compte.bp, ouvertures.bp, progres.bp, maia.bp)
