# Niran Échecs — fonctionnement détaillé

Application autonome : son IA Niran (moteur llama.cpp + modèle Gemma 4 E2B) et Stockfish 19 sont téléchargés une
seule fois dans `data/` et vérifiés par leur empreinte SHA-256 officielle. Rien n'est partagé avec une autre
application.

```powershell
python -m pip install -r requirements.txt
python -m outils.installer  # Stockfish (~81 Mo), Niran (~3,6 Go avec une carte NVIDIA), Maia (~36 Mo), EmbeddingGemma (~334 Mo)
                            # (ou dans l'application : Départ et réglages → 🧩 Composants)
python -m outils.verifier   # Stockfish évalue une position, Maia joue un coup, Niran répond
python -m unittest discover -s tests -t .
```

Niran tourne sur le port 11436 (programme `niran-echecs-server.exe`, clé aléatoire à chaque lancement).

## Application Windows (.exe)

```powershell
python -m pip install pyinstaller   # une seule fois
python -m outils.compiler           # compile « Niran Echecs\Niran Échecs.exe » + raccourcis Bureau et menu Démarrer
```

- L'application s'ouvre dans sa propre fenêtre (WebView2), sans console ni navigateur, et sans avoir besoin de Python.
  Fermer la fenêtre arrête tout (serveur local, Stockfish, Niran, recherche par vecteurs).
- Le programme et l'interface sont dans `Niran Echecs\` (environ 43 Mo). Les données restent dans le projet :
  `data/` (moteurs, base, avatar) et `fiches/`. L'application les retrouve en remontant depuis son dossier.
- **F11** : plein écran (F11 ou Échap pour en sortir).
- Les erreurs éventuelles vont dans `data/journal.txt`.
- **Après une modification du code ou de l'interface, relancer `python -m outils.compiler`** (le .exe contient sa propre
  copie de l'interface). `lancer.bat` ouvre toujours la version non compilée, avec Python.
- Icône : `static/niran.ico` (le cavalier du logo).
- **Composants** (Départ et réglages → 🧩 Composants) : ce qui manque (Stockfish, Niran, Maia, bibliothèque) s'installe
  depuis l'application, sur un clic, comme avec `outils/installer.py` (fichiers vérifiés par SHA-256). Au lancement, la
  fenêtre est proposée s'il manque quelque chose.

## Partager avec des amis (mises à jour automatiques, comme Discord)

Double-clic sur **`partager.bat`** : il crée **« Niran Echecs - Installation.exe »** (~19 Mo) dans le dossier
Téléchargements. C'est un vrai installateur Windows (français, anglais, allemand, néerlandais, espagnol, portugais,
russe, japonais ; en anglais sur un Windows chinois), sans droits
d'administrateur : icônes Bureau et menu Démarrer, désinstallation dans Paramètres → Applications. Il contient
**seulement l'application compilée et les fiches** : jamais `data/` (tes parties, ton compte, ta base, Niran déjà
téléchargée). Chez l'ami, l'application propose au premier lancement d'installer Stockfish, Niran et Maia (environ
4 Go avec une carte NVIDIA), et ne suit aucun compte Chess.com tant qu'il n'a pas lié le sien.

- **Mises à jour** : chaque `partager.bat` publie la nouvelle version, gratuitement, sur le dépôt GitHub public
  `<ton-compte>/niran-echecs` (il ne contient que l'installateur). Au démarrage suivant, la copie de l'ami affiche
  « Nouvelle version disponible » : **Mettre à jour** la télécharge, vérifie son empreinte SHA-256 (publiée avec la
  version, téléchargement depuis GitHub uniquement), l'installe et relance l'application. Ses parties, son compte,
  ses réglages et ses moteurs (`data/`) sont gardés. « Plus tard » la repropose au lancement suivant.
- Petit message dans la fenêtre de mise à jour : `python -m outils.partager "Nouveau menu de langue"`.
- Sans rien publier : `python -m outils.partager --sans-publier`.
- Un installateur par langue (pour les salons Discord de chaque langue) : `python -m outils.partager --langues` crée
  `Niran-Echecs-Installation-<langue>.exe` (version de `version.txt`, rien n'est publié) dans Téléchargements\Niran
  Echecs - installateurs par langue. Ses fenêtres sont dans cette langue sans rien demander (le chinois en
  anglais : Inno Setup n'a pas de traduction chinoise) et l'application s'ouvre dans cette langue au premier
  lancement (`langue.ini`, lu tant qu'aucune langue n'a été choisie dans l'application).
- À faire une seule fois : Inno Setup (gratuit, `winget install -e --id JRSoftware.InnoSetup --scope user`) et
  GitHub CLI connecté (`gh auth login` : GitHub.com → HTTPS → connexion par le navigateur). Seules les copies
  installées avec un installateur créé **avec** GitHub configuré reçoivent les mises à jour.
- L'installateur n'est pas signé (un certificat est payant) : Windows peut afficher « Windows a protégé votre
  ordinateur » → « Informations complémentaires » → « Exécuter quand même ». Envoie plutôt le lien
  `https://github.com/<ton-compte>/niran-echecs/releases/latest` que le fichier.
- Sur ce PC (dossier du projet, sans `partage.json`), rien de tout cela n'est actif : l'application se recompile
  avec `python -m outils.compiler`.

## Jouer contre Maia (« Départ et réglages »)

- Maia joue comme un humain d'un niveau donné (1100 à 1900, échelle Lichess) : réseaux Maia 1 de CSSLab
  (release v1.0) lancés par lc0 v0.32.1 (version processeur), dans `data/maia/`, vérifiés par SHA-256 (empreinte
  GitHub pour lc0 ; pour les réseaux, CSSLab n'en publie pas : relevées au premier téléchargement, dans
  `moteur/maia.py`). Licences GPL-3.0, programmes séparés lancés tels quels.
- Le coup vient du réseau sans calcul (« go nodes 1 », le réglage des auteurs), tiré au sort selon la probabilité
  de chaque coup chez les joueurs de ce niveau (coups à moins de 5 % écartés) : Maia ne rejoue pas toujours la même
  partie et fait les oublis typiques de son niveau.
- Niveau proposé : le plus proche de ton dernier classement Chess.com, dans la cadence où tu joues le plus.
- Coaching en direct (chaque coup jugé et expliqué) ou à la fin (rien pendant la partie, comme sur Chess.com, puis
  le verdict de chacun de tes coups et le bilan de tes fautes). « Annuler » retire la réponse de Maia et ton coup.
- Tes fautes contre Maia sont notées comme celles de l'échiquier libre (exercices). Les coups de Maia ne sont pas
  jugés.

## Mes parties (Chess.com)

L'application est centrée sur Chess.com (pseudo ChLiannn) : pas d'import Lichess.

- Onglet « Mes parties » : importer les parties TERMINÉES (API publique gratuite, sans compte). Les 5 plus
  récentes sont analysées par Stockfish en arrière-plan (2 cœurs) ; les autres avec le bouton « Analyser ».
- Débrief : précision (formule de Lichess), fautes, moments clés, courbe des chances (cliquable), et pour chaque
  faute la riposte de l'adversaire et l'occasion manquée. Niran explique exactement le verdict affiché.
- Classement des coups, comme sur les sites d'échecs (`moteur/classement.py`) : Brillant !! (le meilleur coup, ou
  presque, qui sacrifie du matériel), Super coup ! (le seul bon coup : le 2e choix de Stockfish perd 20 % de
  chances ou plus ; pas une simple reprise), Meilleur coup, Excellent, Bon coup, Théorie (coup du livre),
  Imprécision ?!, Erreur ?, Raté ? (une position gagnante laissée filer sans perdre), Gaffe ??. Le débrief
  compte chaque classement pour toi et pour l'adversaire (un clic : le coup suivant de ce classement). Les
  verdicts de Stockfish (précision, fautes notées, exercices) ne changent pas. Les parties analysées avant le
  classement l'ont aussi, sauf « Super coup » (il demande la 2e ligne de Stockfish).
- Tes fautes sont notées dans `data/coach.db` (rappels de Niran, futurs exercices).
- Suivi : pendant que l'application est ouverte, elle regarde Chess.com toutes les 20 s (requête légère : le site
  répond « rien de neuf » tant que rien ne change), et tout de suite quand tu reviens sur l'application. Une partie
  qui vient de finir est importée et analysée en priorité ; un message annonce que son débrief se prépare. La
  position de tes parties « daily » en cours est bloquée.
- **Fair-play** : jamais de conseil pendant une partie en cours contre un humain. L'API publique de Chess.com ne
  montre pas les parties en direct : ferme le coach avant de jouer une partie en direct. Le verrou du serveur
  (réponse 423, bandeau) reste prêt si une partie en direct est signalée ; une position d'une partie « daily » en
  cours est refusée automatiquement.

## Ouvertures

- Livre : la base Lichess chess-openings (CC0, 3 865 lignes nommées, dans `ouvertures/donnees/`, voir son
  `LISEZMOI.md`). Noms traduits en français par `ouvertures/traduction.py`. Reconnaissance par position (les
  interversions de coups sont reconnues).
- Échiquier : carte « 📖 » avec le nom de l'ouverture, « dans la théorie » ou « hors théorie depuis … », et les
  coups de théorie cliquables (explorateur). Chaque coup reçoit le badge « 📖 théorie » ou « ↪ sort de la théorie ».
  Le livre dit seulement ce qui est connu ; le juge reste Stockfish.
- Onglet « 📖 Ouvertures » (`ouvertures/catalogue.py`), en vitrine : bannière « À travailler » (ta famille aux
  fautes d'ouverture qui reviennent, sinon ton plus mauvais score ; sans parties, l'ouverture du jour), « Tes
  ouvertures » (les plus jouées dans tes parties Chess.com), puis les grilles « Attaque » (avec les Blancs) et
  « Défense contre 1.e4 / 1.d4 / les autres premiers coups » (avec les Noirs). Catalogue complet : d'abord les 90
  ouvertures choisies (41 attaques, 28 défenses contre 1.e4, 21 contre 1.d4, listées dans `moteur/ouvertures_base.py`
  et toutes vérifiées par les tests), puis TOUTES les autres familles du livre, rangées par camp et par premier coup :
  190 cartes, les 149 familles du livre. Chaque jaquette montre la position de l'ouverture, le nombre de lignes de
  théorie qui y passent (interversions comprises) et tes chiffres. Filtres Attaque / Défense et recherche (sans
  accents, en français ou dans la langue de l'application).
- Fiche d'une ouverture : une présentation qui rejoue l'ouverture coup par coup toute seule (⏮ ◀ ⏯ ▶ ⏭, ou
  ← → Début Fin Espace ; un clic sur un coup y saute). Sous l'échiquier : le coup, qui le joue, le nom de
  l'ouverture quand il change, et ce que le coup apporte (faits calculés par python-chess, cases entourées : aucun
  jugement, c'est la théorie). En tête, l'idée de l'ouverture (1er paragraphe de sa fiche dans `fiches/`, avec un
  lien vers la fiche entière). Puis tes chiffres (parties, score, précision, fautes d'ouverture), les 6 variantes
  les plus fournies (« ▶ Présenter », « ♟ Voir », « 🎯 S'entraîner ») et l'ouverture de l'autre côté (« ↔ »).
- Entraînement : l'adversaire répond avec la théorie (la ligne choisie tant que tu y restes), tes coups sont jugés et
  expliqués. Sortir de la théorie arrête l'entraînement (et Stockfish dit si le coup reste bon).
- Débrief : nom de l'ouverture et premier coup hors théorie (par toi ou par l'adversaire).
- « Mon répertoire » (onglet Mes parties) : par couleur et par famille, parties, score, précision sur tes 12 premiers
  coups, sortie de théorie, fautes d'ouverture (cliquables) et bouton « S'entraîner » (ouvre sa fiche).
- `fiches/ouvertures_idees.md` : les idées des grandes ouvertures ; Niran s'en sert quand la partie y est.
- Toutes ces routes passent par la garde fair-play.

## Progresser (onglet 🎯)

- En haut, les chiffres clés : parties, score, précision moyenne, exercices à revoir, finales réussies.
- Plan de la semaine : 20 à 30 min par jour, choisies d'après ton profil (faute la plus fréquente, phase la plus
  faible, ouvertures, finales pas encore réussies). On voit le jour choisi (aujourd'hui par défaut) avec une barre
  d'avancement de la semaine ; la frise des 7 jours (un point par tâche, vert = faite) change de jour. Cases à
  cocher, bouton « Y aller » ; refait chaque lundi.
- À côté, les exercices du jour et tes fautes qui reviennent (un clic : des exercices sur ce motif).
- Profil : barre victoires / nulles / défaites, score par cadence et par couleur, précision et fautes par phase,
  forces et points à travailler. Uniquement des chiffres calculés.
- Exercices : chaque erreur ou gaffe devient une position à résoudre (répétition espacée : 1, 3, 7, 14, 30 jours).
  Stockfish juge ta réponse (son coup, ou un autre presque aussi bon) ; indice sans donner le coup.
- Finales : 7 finales à connaître (mats de base, opposition, Lucena, Philidor), en petites cartes (difficulté en
  étoiles, objectif, ✅ une fois réussie), à jouer contre Stockfish avec la méthode ; objectif gagner ou tenir la
  nulle (25 coups).
- Discussion avec Niran : elle répond d'après tes fiches, ton profil et, si tu le coches, les faits de la position
  affichée ; les phrases qui citent un coup ou une case absents de ce contexte sont retirées.

## Profil (onglet 👤)

- Connexion par le **pseudo Chess.com, sans mot de passe** : Niran ne le demande et ne le garde jamais. Il lit tes
  données PUBLIQUES (les mêmes que tout le monde voit sur ton profil) par l'API publique de Chess.com. Un aperçu
  « Est-ce bien toi ? » s'affiche avant de lier le compte.
- Lier le compte : le pseudo sert à l'import, le suivi des nouvelles parties est activé et un premier import est lancé.
  La pastille en haut à droite montre le compte lié.
- Page du compte : bannière (avatar, pays, ancienneté, abonnés, ligue, suivi par Niran on/off), classement actuel et
  record par cadence avec bilan V/N/D, record en tactiques et Puzzle Rush.
- D'après tes parties importées : série en cours et plus longue série, adversaire moyen, longueur des parties,
  meilleure victoire (un clic : son débrief), courbe de classement par cadence (survol : classement, date,
  résultat), comment tu gagnes et perds, jours et heures de jeu, adversaires les plus affrontés.
- Données du site gardées dans la base (réglage `compte_chesscom`) et relues au plus toutes les 30 min : l'onglet
  s'ouvre même sans Internet. L'avatar est copié dans `data/compte/` (seulement depuis `*.chesscomfiles.com`, en
  https, image vérifiée). « Se déconnecter » oublie le compte ; tes parties importées restent.
- Changer de compte : partout (Profil, Mes parties, répertoire, Progresser, plan de la semaine, exercices, rappels de
  Niran, niveau de Maia), seules les parties du compte lié et leurs fautes comptent, plus celles de l'échiquier libre.
  Les parties de l'autre compte restent dans la base et reviennent si on le relie.
- Ce sont des chiffres de compte, pas des conseils : l'onglet reste ouvert pendant une partie en direct.

## Bibliothèque (RAG)

- `fiches/*.md` : les fiches de principes (format `## Titre` puis `<!-- id: x | categorie: y | etiquettes: a b -->`).
  Ajouter ou modifier une fiche suffit : elle est réindexée au prochain lancement. Penser à sa traduction dans
  `fiches/en/` (même id) : un test vérifie que les deux dossiers ont les mêmes fiches.
- `data/coach.db` : la base (SQLite + sqlite-vec + FTS5) avec les fiches, tes erreurs (imprécisions, erreurs,
  gaffes) et tes 👍/👎 sur les explications de Niran.
- Recherche hybride : étiquettes calculées par python-chess, mots, et sens (EmbeddingGemma, port 11437, sur le
  processeur). Sans le modèle, la recherche marche quand même par étiquettes et mots.
- 👍 : l'explication sert d'exemple de ton à Niran. 👎 : Niran réessaie autrement.

## Langue (français, anglais, allemand, néerlandais, espagnol, portugais, russe, chinois, japonais)

- Menu en haut à droite (bouton 🌐 + code de la langue) : chaque langue avec son nom dans sa propre langue, coche sur
  la langue active, utilisable au clavier (flèches, Entrée, Échap). Réglage `langue` gardé dans la base, la page se
  recharge. Portugais = portugais du Brésil ; chinois = chinois simplifié ; japonais au style familier (タメ口).
- Le programme calcule et écrit en français ; dans une autre langue, la page traduit ce qu'elle AFFICHE
  (`static/i18n.js` et les dictionnaires `static/i18n/<langue>.json`, qui ont exactement les mêmes clés) : textes,
  titres, champs, et les coups passent dans la notation de la langue (Cf3 → Nf3 / Sf3 / Pf3 / Cf3 / Кf3,
  Fb5 → Bb5 / Lb5 / Ab5 / Bb5 / Сb5, Rg1 → Kg1 / Крg1 ; le chinois et le japonais notent les coups comme l'anglais). Les données
  échangées avec le serveur ne sont jamais traduites. Pour ajouter un texte : une ligne dans chacun des huit
  dictionnaires (`{n}` = un nombre, `{a}` = un morceau traduit à son tour ; `~` devant la clé = modèle réservé à un
  morceau). `window.__i18n.manquants` (console) liste ce qui est resté en français.
- Noms d'ouvertures (route `/api/i18n/termes`) : les noms anglais d'origine du livre Lichess ; en allemand et en
  néerlandais, tirés de l'anglais par `ouvertures/noms_etrangers.py`, en espagnol, portugais, russe, chinois et japonais par
  `ouvertures/noms_monde.py` (noms consacrés des grandes familles, règles pour les variantes : « Najdorf-Variante »,
  « Variante Najdorf », « Вариант Найдорфа », « 纳道夫变例 » ; en japonais, katakana mot à mot par `ouvertures/noms_ja.py` :
  « ナイドルフ・バリエーション » ; un nom propre inconnu reste en lettres latines).
- Fiches : `fiches/<langue>/` (mêmes identifiants que `fiches/`, écrites dans la notation de leur langue). La
  recherche d'une question écrite dans ces langues passe aussi par elles (en chinois et en japonais, par paires de caractères).
- Niran répond dans la langue choisie, en tutoyant (« you », « du », « je », « tú », « você », « ты », « 你 », style familier en japonais) :
  elle lit les coups en notation anglaise ; sa réponse (et les questions du joueur, en notation anglaise ou de sa
  langue) est remise en notation française avant les garde-fous (coups autorisés, ton, vouvoiement), qui connaissent
  les neuf langues. En espagnol et en portugais, « R » est le roi pour le joueur et une tour (Rook) pour Niran :
  chacun est lu dans sa notation.

## Sécurité

- Le serveur n'écoute que sur 127.0.0.1 et ne répond qu'à sa propre page : une requête venue d'un autre site ou
  d'une autre application locale (en-têtes Origin / Sec-Fetch-Site) et un nom de domaine qui pointerait vers
  127.0.0.1 (DNS rebinding) sont refusés (403).
- En-têtes : Content-Security-Policy (scripts et requêtes seulement depuis l'application, pas de cadre), nosniff,
  pas de Referer. Requêtes limitées à 2 Mo, 1 000 coups, corps JSON vérifié.
- Tout ce qui vient de Chess.com ou de Niran est échappé avant affichage ; un lien n'est cliquable qu'en https.
- Aucun mot de passe : le compte est lié par le seul pseudo (données publiques).

## Interface

- Thème sombre inspiré des sites de statistiques (cartes translucides, titres lavande, boutons dorés).
- Police Plus Jakarta Sans (licence libre OFL), servie par l'application depuis `static/vendor/fonts/` : aucune
  requête extérieure. Provenance et empreintes dans `static/vendor/fonts/LISEZMOI.md`.
