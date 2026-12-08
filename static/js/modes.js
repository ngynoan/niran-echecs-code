// Modes de jeu sur l'échiquier : exercices tirés de tes fautes, finales contre Stockfish, partie contre Maia.

import { locale, t } from '/static/i18n.js';
import { afficher } from './affichage.js';
import { charger, itemVu, jouerUci } from './echiquier.js';
import { coupsJusqua, etat, etatCourant, niveau } from './etat.js';
import { expliquer } from './niran.js';
import { $, api, toast } from './outils.js';
import { vue } from './parties.js';

// partie contre Maia, coaching à la fin : rien n'est montré (verdict, faits, éval, flèches, livre) avant la fin
export const masque = () => !!(etat.mode && etat.mode.type === 'maia' && etat.mode.coach === 'fin' && !etat.mode.fini);

export function afficherMode() {
  const box = $('mode');
  box.hidden = !etat.mode;
  if (!etat.mode) return;
  const act = $('mode-actions');
  act.innerHTML = '';
  const bouton = (txt, fn) => { const b = document.createElement('button'); b.textContent = txt; b.onclick = fn; act.appendChild(b); };
  if (etat.mode.type === 'exercice') {
    const x = etat.mode.x;
    $('mode-titre').textContent = `🧩 Exercice ${etat.mode.i + 1} / ${etat.mode.liste.length}`;
    const source = x.partie ? `ta partie du ${new Date(x.date).toLocaleDateString(locale)}` : 'l\'échiquier libre';
    let t = `Tiré de ${source} : tu avais joué ${x.coup_joue} (${x.verdict}). Trouve le meilleur coup pour les ${x.trait}.`;
    if (etat.mode.indice) t += ` 💡 ${etat.mode.indice}`;
    if (etat.mode.repondu && etat.mode.repondu.attente) t = 'Stockfish vérifie ta réponse…';
    else if (etat.mode.repondu) {
      const r = etat.mode.repondu;
      t = r.reussi ? `✅ Réussi ! ${r.solution_uci === etat.mode.coup ? '' : `(Stockfish proposait ${r.solution} ; le tien est presque aussi bon.) `}`
        + `Prochaine révision dans ${r.jours} jour(s).`
        : `❌ Pas tout à fait : la solution était ${r.solution}. Cet exercice reviendra demain.`;
    }
    $('mode-texte').textContent = t;
    if (!etat.mode.repondu && !etat.mode.indice) bouton('💡 Indice', montrerIndiceExercice);
    if (!etat.mode.repondu) bouton('Passer', exerciceSuivant);
    else if (!etat.mode.repondu.attente) bouton(etat.mode.i + 1 < etat.mode.liste.length ? 'Exercice suivant ▶' : 'Terminer', exerciceSuivant);
  } else if (etat.mode.type === 'maia') {
    $('mode-titre').textContent = `♟ Partie contre Maia ${etat.mode.niveau}`;
    $('mode-texte').textContent = etat.mode.fini ? `${etat.mode.message} ${bilanMaia()}`
      : `Tu as les ${etat.mode.couleur}. ${etat.mode.coach === 'fin' ? 'Sans aide pendant la partie : le coaching viendra à la fin.'
        : 'Chaque coup est jugé par Stockfish et expliqué par Niran.'}`;
    if (!etat.mode.fini) bouton('🏳 Abandonner', () => finMaia('Tu abandonnes : Maia gagne.'));
    bouton('↺ Nouvelle partie', () => commencerMaia(etat.mode.niveau, etat.mode.choixCouleur, etat.mode.coach));
  } else {
    $('mode-titre').textContent = `♚ Finale : ${etat.mode.f.titre}`;
    $('mode-texte').textContent = etat.mode.message || `Objectif : ${etat.mode.f.objectif === 'gagner' ? 'gagner' : 'faire nulle'} `
      + `avec les ${etat.mode.f.camp}. ${etat.mode.f.methode}`;
    bouton('↺ Recommencer', () => commencerFinale(etat.mode.f));
  }
}

export async function commencerExercices(motif) {
  let r;
  try { r = await api(`/api/exercices${motif ? `?motif=${encodeURIComponent(motif)}` : ''}`); } catch (e) { toast(e.message); return; }
  if (!r.exercices.length) { toast('Aucun exercice à revoir aujourd\'hui. Tes prochaines fautes en créeront.', true); return; }
  vue('libre');
  await ouvrirExercice(r.exercices, 0);
}

async function ouvrirExercice(liste, i) {
  const x = liste[i];
  etat.orientation = x.trait === 'noirs' ? 'black' : 'white';
  await charger(x.fen, `Exercice ${i + 1} / ${liste.length}`);
  etat.mode = { type: 'exercice', liste, i, x, repondu: null, indice: '', coup: null };
  afficher();
}

function exerciceSuivant() {
  if (!etat.mode || etat.mode.type !== 'exercice') return;
  if (etat.mode.i + 1 < etat.mode.liste.length) ouvrirExercice(etat.mode.liste, etat.mode.i + 1);
  else { toast('Exercices terminés !', true); etat.mode = null; vue('progres'); }
}

async function montrerIndiceExercice() {
  try { etat.mode.indice = (await api(`/api/exercices/indice?fen=${encodeURIComponent(etat.mode.x.fen)}`)).indice; } catch (e) { toast(e.message); }
  afficherMode();
}

export async function repondreExercice(item) {
  const m = etat.mode;
  m.coup = item.uci;
  m.repondu = { attente: true };
  try {
    item.verdict = await api('/api/exercices/repondre', { fen: item.fen_avant, uci: item.uci });
    if ((item.verdict.faits_sf || []).length) item.faits = item.verdict.faits_sf.concat(item.faits);
    m.repondu = item.verdict.exercice;
  } catch (e) {
    item.verdict = { erreur: e.message };
    m.repondu = null;
  }
  if (etat.historique.includes(item)) afficher();
  if (!item.verdict.erreur && $('auto-niran').checked && item === itemVu()) expliquer(item, 'coup');
}

export async function commencerFinale(f) {
  etat.orientation = f.camp === 'noirs' ? 'black' : 'white';
  vue('libre');
  await charger(f.fen, `Finale : ${f.titre}`);
  etat.mode = { type: 'finale', f, fini: false, message: '' };
  afficher();
}

export async function reponseFinale() {
  const m = etat.mode;
  let r;
  try { r = await api('/api/finales/coup', { id: m.f.id, coups: coupsJusqua(etat.cur) }); } catch (e) { toast(e.message); return; }
  if (etat.mode !== m) return;
  if (r.uci) {
    await new Promise((res) => setTimeout(res, 350));
    if (etat.mode !== m || etat.cur !== etat.historique.length) return;
    await jouerUci(r.uci, 'stockfish');
  }
  if (r.fini) {
    m.fini = true;
    m.message = (r.reussi ? '🏆 ' : '❌ ') + r.message;
    toast(r.message, true);
    afficher();
  }
}

// Maia joue comme un humain du niveau choisi ; Stockfish reste le juge de TES coups (les siens ne sont pas jugés).
export async function chargerMaia() {
  let r;
  try { r = await api('/api/maia'); } catch { return; }
  const sel = $('maia-niveau');
  const cc = r.chesscom;
  const max = r.niveaux[r.niveaux.length - 1];
  const auDessus = cc && cc.classement > max + 50;  // plus fort que le plus haut niveau de Maia
  sel.innerHTML = r.niveaux.map((n) => `<option value="${n}"${n === r.propose ? ' selected' : ''}>Maia ${n}`
    + `${cc && n === r.propose ? (auDessus ? ' (le plus fort)' : ' (ton niveau)') : ''}</option>`).join('');
  const qui = cc ? `Ton classement Chess.com${cc.cadence ? ` (${cc.cadence})` : ''} : ${cc.classement}. ` : '';
  $('maia-classement').textContent = !cc
    ? 'Importe tes parties Chess.com (onglet Mes parties) : le niveau de Maia sera réglé sur ton classement.'
    : auDessus
      ? `${qui}Maia va jusqu'à ${max} (échelle Lichess) : même à ce niveau, elle sera sans doute un peu en dessous de toi. `
        + 'Bon entraînement pour convertir un avantage et punir les fautes humaines.'
      : `${qui}D'où Maia ${r.propose}. Maia est calibrée sur l'échelle Lichess, souvent un peu plus haute que celle `
        + 'de Chess.com : si elle est trop forte, baisse d\'un cran.';
  if (!r.installee) {
    $('b-maia').disabled = true;
    $('maia-classement').textContent = 'Maia n\'est pas installée : installe-la dans Départ et réglages → Composants.';
  }
}

export async function commencerMaia(niveau, choixCouleur, coach) {
  const couleur = choixCouleur === 'hasard' ? (Math.random() < 0.5 ? 'blancs' : 'noirs') : choixCouleur;
  etat.orientation = couleur === 'noirs' ? 'black' : 'white';
  vue('libre');
  await charger(null, `Partie contre Maia ${niveau}`);
  etat.mode = { type: 'maia', niveau, couleur, choixCouleur, coach, fini: false, message: '' };
  afficher();
  toast(`Partie contre Maia ${niveau} : tu as les ${couleur}.`, true);
  reponseMaia();
}

// Après ton coup (ou au début si tu as les Noirs) : fin de partie ? sinon, Maia répond.
export async function reponseMaia() {
  const m = etat.mode;
  if (!m || m.type !== 'maia' || m.fini || etat.cur !== etat.historique.length) return;
  const e = etatCourant();
  if (e.fin) { finMaia(resultatMaia(e)); return; }
  if (e.trait === m.couleur) return;
  let r;
  try { r = await api('/api/maia/coup', { fen_depart: etat.fenDepart, coups: coupsJusqua(etat.cur), niveau: m.niveau }); }
  catch (err) { toast(err.message); return; }
  await new Promise((res) => setTimeout(res, 400));  // le temps de voir ton coup
  if (etat.mode !== m || m.fini || etat.cur !== etat.historique.length || !r.uci) return;  // revenu en arrière entre-temps
  await jouerUci(r.uci, 'maia');
  const e2 = etatCourant();
  if (etat.mode === m && e2.fin) finMaia(resultatMaia(e2));
}

function resultatMaia(e) {
  if (!e.fin.startsWith('Échec et mat')) return `${e.fin}`;
  return e.trait === etat.mode.couleur ? `Échec et mat : Maia gagne.` : `Échec et mat : tu gagnes ! 🏆`;
}

function finMaia(message) {
  if (!etat.mode || etat.mode.type !== 'maia') return;
  etat.mode.fini = true;
  etat.mode.message = message;
  toast(message, true);
  afficher();  // coaching à la fin : verdicts, symboles, flèches et évaluation apparaissent maintenant
}

// Tes fautes de la partie (verdicts de Stockfish déjà calculés pendant la partie)
function bilanMaia() {
  const miens = etat.historique.filter((h) => !h.adverse);
  if (miens.some((h) => h.verdict === 'attente')) return 'Stockfish termine de juger tes coups…';
  const n = (v) => miens.filter((h) => h.verdict && h.verdict.verdict === v).length;
  const parts = [[n('gaffe'), 'gaffe(s)'], [n('erreur'), 'erreur(s)'], [n('imprecision'), 'imprécision(s)']]
    .filter(([k]) => k).map(([k, t]) => `${k} ${t}`);
  return (parts.length ? `Tes coups : ${parts.join(', ')}.` : 'Aucune faute de ta part selon Stockfish !')
    + ' Clique sur un coup de la liste pour voir son verdict et l\'explication de Niran.';
}
