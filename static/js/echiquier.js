// Échiquier libre : le joueur joue les deux couleurs ; chaque coup reçoit ses faits (tout de suite) puis le
// verdict de Stockfish. La partie est gardée ici ; le serveur la rejoue à chaque requête et ne garde rien.

import { Chessground } from '/static/vendor/chessground/chessground.min.js';
import { afficher } from './affichage.js';
import { coupsJusqua, etat, etatCourant } from './etat.js';
import { masque, repondreExercice, reponseFinale, reponseMaia } from './modes.js';
import { expliquer } from './niran.js';
import { $, api, toast } from './outils.js';
import { suiteEntrainement } from './ouvertures.js';

export const SYMBOLE = { brillant: '!!', super: '!', imprecision: '?!', erreur: '?', rate: '?', gaffe: '??' };
export const FLECHE = { imprecision: 'yellow', erreur: 'red', gaffe: 'red' };

// classement d'un coup (moteur/classement.py), du meilleur au pire ; le verdict seul pour un ancien enregistrement
export const CLASSES = [['brillant', 'Brillant'], ['super', 'Super coup'], ['meilleur', 'Meilleur coup'],
  ['excellent', 'Excellent'], ['bon', 'Bon coup'], ['theorie', 'Théorie'], ['imprecision', 'Imprécision'],
  ['erreur', 'Erreur'], ['rate', 'Raté'], ['gaffe', 'Gaffe']];
export const classe = (v) => (v && typeof v === 'object' && (v.classe || v.verdict)) || '';
export const ICONE = { apporte: '✅', coute: '⚠️', neutre: '➖' };
const PIECES_PROMO = [['q', 'queen', 'Dame'], ['r', 'rook', 'Tour'], ['b', 'bishop', 'Fou'], ['n', 'knight', 'Cavalier']];

export const cg = Chessground($('board'), {
  coordinates: true,
  animation: { duration: 180 },
  movable: { free: false, showDests: true, events: { after: (o, d) => surCoup(o, d) } },
  premovable: { enabled: false },
  drawable: { enabled: true },
  highlight: { lastMove: true, check: true },
});

async function surCoup(orig, dest) {
  const p = cg.state.pieces.get(dest);
  let promo = '';
  if (p && p.role === 'pawn' && (dest[1] === '8' || dest[1] === '1')) {
    promo = await choisirPromotion(p.color);
    if (!promo) { afficher(); return; }
  }
  await jouerUci(orig + dest + promo);
}

// Joue un coup (échiquier, explorateur) ou la réponse automatique de l'adversaire : adverse = 'livre'
// (entraînement d'ouverture) ou 'stockfish' (finale).
export async function jouerUci(uci, adverse = null) {
  const avant = etat.cur;
  if (etat.historique[avant] && etat.historique[avant].uci === uci) { aller(avant + 1); return; }  // le coup suivant, déjà joué
  const etatAvant = etatCourant();
  try {
    const r = await api('/api/jouer', { fen_depart: etat.fenDepart, coups: coupsJusqua(avant), uci });
    const variante = etat.partie && etat.historique.length > avant;
    etat.historique = etat.historique.slice(0, avant);  // jouer depuis un coup passé efface la suite
    // la réponse automatique de l'adversaire n'est pas jugée : c'est TON coup qu'on regarde (itemVu)
    const item = { ...r.coup, etat: r.etat, verdict: adverse ? { adverse } : 'attente', adverse };
    etat.historique.push(item);
    etat.cur = etat.historique.length;
    if (variante) toast('Variante : la suite de la partie est mise de côté (« ↩ La partie » pour la retrouver).', true);
    afficher();
    if (adverse) return;
    if (etat.mode && etat.mode.type === 'exercice' && !etat.mode.repondu) { repondreExercice(item); return; }
    juger(item);
    if (etat.entrainement) suiteEntrainement(item, etatAvant);
    if (etat.mode && etat.mode.type === 'finale' && !etat.mode.fini) reponseFinale();
    if (etat.mode && etat.mode.type === 'maia' && !etat.mode.fini) reponseMaia();
  } catch (e) {
    toast(e.message);
    afficher();
  }
}

// Le coup dont on montre le verdict, les faits et l'explication : en entraînement, la réponse de théorie de
// l'adversaire laisse voir TON dernier coup.
export function itemVu() {
  if (etat.cur === 0) return null;
  const it = etat.historique[etat.cur - 1];
  return it.adverse && etat.cur >= 2 ? etat.historique[etat.cur - 2] : it;
}

async function juger(item) {
  try {
    const i = etat.historique.indexOf(item);  // le coup d'avant : une simple reprise n'est pas un « super coup »
    item.verdict = await api('/api/juger', { fen: item.fen_avant, uci: item.uci,
      precedent: i > 0 ? etat.historique[i - 1].uci : undefined });
    // faute : la riposte de l'adversaire et l'occasion manquée (calculées avec Stockfish) passent en tête
    if ((item.verdict.faits_sf || []).length) item.faits = item.verdict.faits_sf.concat(item.faits);
  } catch (e) {
    item.verdict = { erreur: e.message };
  }
  if (etat.historique.includes(item)) afficher();
  if (!item.verdict.erreur && $('auto-niran').checked && item === itemVu() && !masque()) expliquer(item, 'coup');
}

function choisirPromotion(couleur) {
  return new Promise((resolve) => {
    const box = $('promotion-choix');
    box.innerHTML = '';
    for (const [lettre, role, nom] of PIECES_PROMO) {
      const b = document.createElement('button');
      b.title = nom;
      b.innerHTML = `<span class="cg-wrap" style="display:block;width:100%;height:100%">
        <piece class="${role} ${couleur}"></piece></span>`;
      b.onclick = () => { $('promotion').hidden = true; resolve(lettre); };
      box.appendChild(b);
    }
    $('promotion').hidden = false;
    $('promotion').onclick = (ev) => { if (ev.target === $('promotion')) { $('promotion').hidden = true; resolve(''); } };
  });
}

export async function charger(fen, libelle, coupsOuverture) {
  etat.partie = null;
  etat.entrainement = null;
  etat.mode = null;
  try {
    const e = await api('/api/etat', { fen_depart: fen, coups: coupsOuverture || [] });
    etat.fenDepart = coupsOuverture ? e.fen : fen;
    etat.etatInitial = coupsOuverture ? await api('/api/etat', { fen_depart: etat.fenDepart, coups: [] }) : e;
    etat.historique = []; etat.cur = 0; etat.evalInitiale = null;
    $('depart').textContent = libelle;
    afficher();
    etat.evalInitiale = await api('/api/analyse', { fen: etat.etatInitial.fen });
    if (etat.cur === 0) afficher();
  } catch (err) {
    toast(err.message);
  }
}

export function aller(n) { etat.cur = Math.max(0, Math.min(etat.historique.length, n)); afficher(); }

// Plein écran : F11 (et Échap pour en sortir). Dans l'application de bureau, c'est la fenêtre Windows qui bascule ;
// dans un navigateur, l'API plein écran de la page.
export let pleinEcran = false;
export async function basculerPleinEcran(voulu) {
  const api = window.pywebview && window.pywebview.api;
  if (api && api.plein_ecran) { pleinEcran = await api.plein_ecran(voulu === undefined ? null : voulu); return; }
  if (voulu === false || (voulu === undefined && document.fullscreenElement)) {
    if (document.fullscreenElement) await document.exitFullscreen();
  } else if (!document.fullscreenElement) await document.documentElement.requestFullscreen();
}
