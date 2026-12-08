// Affichage de la position : verdict, faits, liste des coups, barre d'évaluation, flèches.

import { t } from '/static/i18n.js';
import { cg, classe, FLECHE, ICONE, itemVu, SYMBOLE } from './echiquier.js';
import { etat, etatCourant, niveau } from './etat.js';
import { afficherMode, masque } from './modes.js';
import { afficherNiran } from './niran.js';
import { $, echapper } from './outils.js';
import { afficherLivre } from './ouvertures.js';
import { afficherDebrief } from './parties.js';

function evalTexte(ligne) {
  if (!ligne) return '';
  if (ligne.mate !== null && ligne.mate !== undefined) return (ligne.mate > 0 ? '#' : '-#') + Math.abs(ligne.mate);
  if (ligne.mat !== null && ligne.mat !== undefined) return (ligne.mat > 0 ? '#' : '-#') + Math.abs(ligne.mat);
  const p = (ligne.cp || 0) / 100;
  return (p > 0 ? '+' : '') + p.toFixed(1);
}

function avantageMots(chances) {
  const qui = chances >= 50 ? 'les Blancs' : 'les Noirs';
  const c = Math.max(chances, 100 - chances);
  if (c < 56) return 'Position équilibrée.';
  if (c < 70) return `Léger avantage pour ${qui}.`;
  if (c < 90) return `Net avantage pour ${qui}.`;
  return `Position gagnante pour ${qui}.`;
}

export function formes() {
  const s = [];
  const item = etat.cur > 0 ? etat.historique[etat.cur - 1] : null;
  const v = item && item.verdict;
  if (masque()) return s;  // partie contre Maia, coaching à la fin : aucune flèche pendant la partie
  if (v && v.coup_uci && !v.est_le_meilleur && v.meilleur_uci) {
    s.push({ orig: v.meilleur_uci.slice(0, 2), dest: v.meilleur_uci.slice(2, 4), brush: 'green' });
    if (FLECHE[v.verdict]) s.push({ orig: v.coup_uci.slice(0, 2), dest: v.coup_uci.slice(2, 4), brush: FLECHE[v.verdict] });
  }
  for (const c of etat.survol) s.push({ orig: c, brush: 'yellow' });
  return s;
}

export function afficher() {
  const e = etatCourant();
  const trait = e.trait === 'blancs' ? 'white' : 'black';
  const dests = new Map(Object.entries(e.dests));
  // entraînement, finale, partie contre Maia : seules tes pièces bougent (l'adversaire répond tout seul)
  const camp = etat.entrainement ? etat.entrainement.couleur
    : (etat.mode && etat.mode.type === 'finale' && !etat.mode.fini) ? etat.mode.f.camp
      : (etat.mode && etat.mode.type === 'maia' && !etat.mode.fini) ? etat.mode.couleur : null;
  const aMoi = !camp || e.trait === camp;
  cg.set({
    fen: e.fen, orientation: etat.orientation, turnColor: trait, check: e.echec ? trait : false,
    lastMove: e.dernier ? [e.dernier.slice(0, 2), e.dernier.slice(2, 4)] : undefined,
    movable: { color: e.fin || !aMoi ? undefined : trait, dests },
  });
  cg.setAutoShapes(formes());
  afficherStatut(e);
  afficherVerdict();
  afficherNiran();
  afficherFaits();
  afficherCoups();
  afficherEval();
  afficherDebrief();
  afficherLivre();
  afficherMode();
  $('b-debut').disabled = $('b-prec').disabled = etat.cur === 0;
  $('b-suiv').disabled = $('b-fin').disabled = etat.cur === etat.historique.length;
  $('b-annuler').disabled = etat.historique.length === 0;
  // exercice pas encore résolu : pas d'évaluation (l'exercice a son propre indice)
  // partie contre Maia, coaching à la fin : pas d'évaluation non plus
  const cache = (etat.mode && etat.mode.type === 'exercice' && !etat.mode.repondu) || masque();
  $('evalbar').classList.toggle('masquee', cache);
}

function afficherStatut(e) {
  const st = $('statut');
  st.classList.toggle('fin', !!e.fin);
  let t = e.fin || `${e.trait === 'blancs' ? 'Les Blancs' : 'Les Noirs'} jouent${e.echec ? ' — échec !' : '.'}`;
  if (etat.cur < etat.historique.length) t += ` (tu revois un coup passé : jouer ici efface la suite)`;
  st.textContent = t;
}

function afficherVerdict() {
  const box = $('verdict');
  const item = itemVu();
  if (masque()) {
    box.innerHTML = '<p class="vide">Coaching à la fin de la partie : joue comme sur Chess.com, sans aide. '
      + 'Le verdict de chacun de tes coups t\'attend à la fin.</p>';
    return;
  }
  if (!item) {
    box.innerHTML = '<p class="vide">Joue un coup : Stockfish le juge, et chaque coup est expliqué (ce qu\'il apporte, ce qu\'il coûte).</p>';
    return;
  }
  const v = item.verdict;
  if (v === 'attente') {
    box.innerHTML = `<div class="entete"><span class="badge attente">Stockfish réfléchit…</span><span class="coup">${item.san}</span></div>`;
    return;
  }
  if (v.adverse) {
    box.innerHTML = `<div class="entete"><span class="coup">${item.san}</span>${v.adverse === 'livre' ? badgeTheorie(item) : ''}</div>
      <p class="details">${{ livre: 'L\'adversaire joue un coup de la théorie.', maia: 'Maia répond.' }[v.adverse] || 'Stockfish répond.'} À toi !</p>`;
    return;
  }
  if (v.erreur) {
    box.innerHTML = `<div class="entete"><span class="coup">${item.san}</span></div><p class="details">Verdict impossible : ${echapper(v.erreur)}</p>`;
    return;
  }
  const av = niveau() === 'avance';
  const cl = classe(v);
  let d;
  if (cl === 'brillant') d = 'Un sacrifice, et pourtant le meilleur choix selon Stockfish.';
  else if (cl === 'super') d = 'Le seul bon coup : les autres faisaient perdre beaucoup de chances de gain.';
  else if (v.est_le_meilleur) d = 'C\'est le meilleur coup selon Stockfish.';
  else {
    d = `Meilleur coup : <b>${v.meilleur}</b>`;
    if (av && v.ligne.length > 1) d += ` <span>(suite : ${v.ligne.slice(1).join(' ')})</span>`;
    d += '.';
  }
  if (av) d += `<br>Chances de gain : ${v.chances_avant} % → ${v.chances_apres} %` + (v.perte > 0 ? ` (−${v.perte})` : '');
  else if (v.perte >= 2) d += `<br>Ce coup fait perdre ${Math.round(v.perte)} % de chances de gagner.`;
  if (cl === 'rate') d += '<br>Ta position était gagnante : ce coup laisse passer l\'occasion.';
  d += `<br>${avantageMots(v.chances_blancs)}`;
  const sym = SYMBOLE[cl] ? `<b>${SYMBOLE[cl]}</b> ` : '';
  box.innerHTML = `<div class="entete"><span class="badge ${cl}">${sym}${echapper(v.libelle)}</span><span class="coup">${item.san}</span>
    ${cl === 'theorie' ? '' : badgeTheorie(item)}</div><p class="details">${d}</p>`;
}

// 📖 coup de la théorie / sortie de la théorie (le livre le dit ; le verdict reste celui de Stockfish)
function badgeTheorie(item) {
  const i = etat.historique.indexOf(item);
  const avant = i <= 0 ? etat.etatInitial : etat.historique[i - 1].etat;
  const dansLeLivre = avant && (avant.ouverture ? avant.ouverture.theorie : (i === 0 && !etat.fenDepart));
  if (item.theorie) return '<span class="theorie" title="Coup connu de la théorie des ouvertures">📖 théorie</span>';
  if (dansLeLivre) return '<span class="theorie sortie" title="Aucune ligne de théorie ne joue ce coup">↪ sort de la théorie</span>';
  return '';
}

function afficherFaits() {
  const ul = $('faits');
  const item = itemVu();
  ul.innerHTML = '';
  if (!item || masque()) { ul.innerHTML = '<li class="vide">—</li>'; return; }
  let faits = item.faits;
  if (niveau() === 'debutant') faits = faits.filter((f) => f.poids >= 2).slice(0, 4);  // l'essentiel
  if (!faits.length) { ul.innerHTML = '<li class="vide">Coup calme : rien de particulier n\'est gagné ni perdu.</li>'; return; }
  for (const f of faits) {
    const li = document.createElement('li');
    li.className = f.effet;
    li.innerHTML = `<span class="ic">${ICONE[f.effet] || '•'}</span><span></span>`;
    li.lastChild.textContent = f.texte;
    li.onmouseenter = () => { etat.survol = f.cases; cg.setAutoShapes(formes()); };
    li.onmouseleave = () => { etat.survol = []; cg.setAutoShapes(formes()); };
    ul.appendChild(li);
  }
}

let reglagesReplies = false;

function afficherCoups() {
  const ol = $('coups');
  ol.innerHTML = '';
  $('carte-coups').hidden = !etat.historique.length;
  // « Départ et réglages » se replie au premier coup (la partie prend la place) ; on peut le rouvrir
  if (etat.historique.length && !reglagesReplies) { document.querySelector('.reglages').open = false; reglagesReplies = true; }
  if (!etat.historique.length) reglagesReplies = false;
  const debutNoir = etat.etatInitial.trait === 'noirs';
  const num0 = parseInt(etat.etatInitial.fen.split(' ')[5], 10) || 1;
  const cell = (cls, txt) => { const s = document.createElement('span'); s.className = cls; s.textContent = txt; ol.appendChild(s); return s; };
  if (debutNoir && etat.historique.length) { cell('num', `${num0}.`); cell('c', '…'); }
  etat.historique.forEach((h, i) => {
    const blanc = debutNoir ? i % 2 === 1 : i % 2 === 0;
    if (blanc) cell('num', `${num0 + Math.floor((i + (debutNoir ? 1 : 0)) / 2)}.`);
    const s = cell('c' + (i === etat.cur - 1 ? ' actuel' : ''), h.san);
    const sym = !masque() && SYMBOLE[classe(h.verdict)];
    if (sym) { const b = document.createElement('span'); b.className = `sym ${classe(h.verdict)}`; b.textContent = sym; s.appendChild(b); }
    s.onclick = () => { etat.cur = i + 1; afficher(); };
  });
  // le coup actuel reste visible DANS la liste, sans faire défiler le panneau ni la page (scrollIntoView le ferait)
  const actuel = ol.querySelector('.actuel');
  if (actuel) {
    const a = actuel.getBoundingClientRect(), o = ol.getBoundingClientRect();
    if (a.top < o.top) ol.scrollTop += a.top - o.top;
    else if (a.bottom > o.bottom) ol.scrollTop += a.bottom - o.bottom;
  }
}

function afficherEval() {
  let chances = 50, ligne = null;
  if (etat.cur === 0) {
    if (etat.evalInitiale) { chances = etat.evalInitiale.chances_blancs; ligne = etat.evalInitiale.lignes[0]; }
  } else {
    const v = etat.historique[etat.cur - 1].verdict;
    if (v && v.chances_blancs !== undefined) { chances = v.chances_blancs; ligne = v.eval_apres; }
    else if (etat.cur > 1 && etat.historique[etat.cur - 2].verdict && etat.historique[etat.cur - 2].verdict.chances_blancs !== undefined) {
      chances = etat.historique[etat.cur - 2].verdict.chances_blancs;  // en attendant le verdict : l'éval précédente
    }
  }
  const e = etatCourant();
  if (e.fin && e.fin.startsWith('Échec et mat')) chances = e.trait === 'blancs' ? 0 : 100;
  else if (e.fin) chances = 50;
  $('evalbar-blanc').style.height = `${chances}%`;
  $('evalbar').classList.toggle('retournee', etat.orientation === 'black');
  $('evalbar-texte').textContent = niveau() === 'avance' ? evalTexte(ligne) : '';
  $('evalbar').title = `Chances de gain des Blancs : ${Math.round(chances)} %`;
}
