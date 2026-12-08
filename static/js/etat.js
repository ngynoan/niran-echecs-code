// État partagé de l'échiquier : la partie affichée (gardée ici ; le serveur la rejoue à chaque requête et ne garde rien),
// le mode en cours (exercice, finale, Maia), l'entraînement d'ouverture, le débrief ouvert.

import { $ } from './outils.js';

export const etat = {
  fenDepart: null,                    // null = position initiale
  etatInitial: null,
  evalInitiale: null,                 // {chances_blancs, lignes} de la position de départ
  historique: [],                     // {uci, san, fen_avant, faits, etiquettes, etat, verdict}
  cur: 0,                             // nombre de coups affichés (on peut revoir les coups passés)
  orientation: 'white',
  survol: [],                         // cases à entourer (survol d'un fait)
  partie: null,                       // débrief ouvert : {infos, bilan, items} (items = les coups de la partie)
  // Le livre (base Lichess) dit seulement quels coups sont « de théorie » ; le juge reste Stockfish.
  entrainement: null,                 // {couleur: 'blancs'|'noirs', ligne: [uci], nom, horsLigne}
  filtreOuv: 'tout',
  // mode = {type: 'exercice', liste, i, x, repondu, indice, coup} ou {type: 'finale', f, fini, message}
  // ou {type: 'maia', niveau, couleur, coach: 'direct'|'fin', fini, message}
  mode: null,
};

export const coupsJusqua = (n) => etat.historique.slice(0, n).map((h) => h.uci);
export const etatCourant = () => (etat.cur === 0 ? etat.etatInitial : etat.historique[etat.cur - 1].etat);
export const niveau = () => $('niveau').value;
