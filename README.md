# Niran Échecs

Coach d'échecs **local et gratuit** pour Windows. Chaque coup est jugé par Stockfish, expliqué par Niran (une IA qui
tourne sur le PC : llama.cpp + Gemma), et les fautes deviennent des exercices. Aucune donnée ne quitte l'ordinateur,
aucun service payant, aucun compte : le profil Chess.com est lié par son seul pseudo (données publiques).

- **Échiquier** : verdict de Stockfish, faits de la position calculés par python-chess, explication de Niran.
- **Mes parties** : import des parties Chess.com terminées, analyse, débrief (précision, moments clés, classement des
  coups).
- **Ouvertures** : livre Lichess (3 865 lignes), catalogue de 190 familles, présentation coup par coup, entraînement,
  répertoire.
- **Progresser** : exercices tirés de tes fautes (répétition espacée), finales contre Stockfish, plan de la semaine,
  discussion avec Niran sur des fiches de principes (RAG).
- **Maia** : jouer contre un adversaire « humain » de 1100 à 1900.
- 9 langues ; installateur Windows avec mises à jour automatiques.

**Fair-play** : jamais de conseil pendant une partie en cours contre un humain (verrou côté serveur, réponse 423).

## Démarrer (développement)

Windows, Python 3.11 ou plus récent (développé et testé avec Python 3.15).

```powershell
python -m pip install -r requirements.txt
python -m outils.installer     # Stockfish, Niran, Maia, EmbeddingGemma dans data/ (vérifiés par SHA-256)
python app.py                  # dans le navigateur : http://127.0.0.1:5050
python desktop.py              # dans sa propre fenêtre (pywebview)
```

Tests et analyse statique :

```powershell
python -m unittest discover -s tests -t .
python -m pyflakes (git ls-files '*.py')
```

Les tests ne lancent jamais Niran ni Stockfish réels, n'utilisent jamais le réseau et ne touchent pas `data/`.

## Organisation du code

```
app.py, desktop.py      points d'entrée (navigateur / fenêtre)
serveur/                application Flask
  application.py        création de l'app, sécurité (hôtes locaux, Origin, CSP), erreurs
  services.py           services partagés (moteur, Maia, base, parties, compte) et garde fair-play
  requete.py            lecture et validation des requêtes (FEN, coups, niveau)
  plateau.py            description d'une position (fin de partie, ouverture)
  niran.py              réveil de Niran et explications en attente
  routes/               un Blueprint par domaine : echiquier, coach, parties, ouvertures, progres, compte, maia, systeme
moteur/                 Stockfish, Maia, faits de position, verdicts, classement des coups, notation
coach/                  prompts et garde-fous des réponses de Niran
parties/                import Chess.com, analyse, compte lié, verrou fair-play
ouvertures/             livre Lichess, catalogue, répertoire, noms traduits
progres/                exercices, finales, profil, plan de la semaine
rag/                    base SQLite (sqlite-vec + FTS5), indexation et recherche hybride des fiches
fiches/                 fiches de principes (Markdown), une copie par langue
niran_client.py         lancement et dialogue avec le serveur llama.cpp de Niran (port 11436)
i18n.py, static/i18n/   langues ; static/i18n.js traduit l'affichage
static/js/              interface en modules ES :
  main.js               point d'entrée (branchements, démarrage)
  etat.js, outils.js    état partagé de l'échiquier, outils communs
  echiquier.js, affichage.js, niran.js, ouvertures.js, modes.js, parties.js, progres.js, compte.js, composants.js
templates/index.html    la page
outils/                 outils du développeur (python -m outils.<nom>) : installer, verifier, compiler, partager
tests/                  tests unitaires (unittest)
```

Principes :

- Le **juge est toujours Stockfish** ; Niran explique un verdict déjà calculé, elle ne l'invente pas.
- Le serveur ne garde pas la partie : la page envoie les coups, le serveur les rejoue et vérifie chaque requête.
- Le serveur n'écoute que sur 127.0.0.1 et refuse toute requête venue d'un autre site (403).
- Les routes passent par `serveur.services` et `serveur.niran`, que les tests remplacent par des doublures.

Le fonctionnement détaillé de chaque partie est dans [docs/FONCTIONNEMENT.md](docs/FONCTIONNEMENT.md).

## Application Windows

```powershell
python -m pip install pyinstaller
python -m outils.compiler      # « Niran Echecs\Niran Échecs.exe »
python -m outils.partager      # installateur Inno Setup + publication de la mise à jour
```

## Licence

Code du projet sous licence [MIT](LICENSE). Les fichiers tiers gardent leur licence (Chessground GPL-3.0, police
OFL, base d'ouvertures CC0) : voir la fin du fichier `LICENSE`.
