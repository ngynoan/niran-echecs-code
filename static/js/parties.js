// Mes parties : liste, import, suivi de Chess.com, verrou fair-play, débrief d'une partie terminée.

import { locale, t } from '/static/i18n.js';
import { chargerCompte } from './compte.js';
import { aller, charger, classe, CLASSES, SYMBOLE } from './echiquier.js';
import { etat } from './etat.js';
import { $, api, echapper, lienWeb, toast } from './outils.js';
import { chargerCatalogue, chargerRepertoire } from './ouvertures.js';
import { chargerProgres } from './progres.js';

const SITE = { chesscom: 'Chess.com' };
let listeParties = [];
let etatParties = null;
let dernierTermine = null;

export function vue(nom) {
  for (const v of ['libre', 'ouvertures', 'parties', 'progres', 'profil']) {
    $(`vue-${v}`).hidden = nom !== v;
    $(`o-${v}`).classList.toggle('actif', nom === v);
  }
  if (nom === 'ouvertures') {
    document.querySelectorAll('#ouv-filtres button').forEach((b) => b.classList.toggle('actif', b.dataset.filtre === etat.filtreOuv));
    chargerCatalogue();
  }
  if (nom === 'parties') chargerListe();
  if (nom === 'progres') chargerProgres();
  if (nom === 'profil') chargerCompte();
}

async function chargerListe() {
  try {
    const r = await api('/api/parties');
    listeParties = r.parties;
    if (document.activeElement !== $('pseudo-chesscom')) $('pseudo-chesscom').value = r.pseudos.chesscom;
    $('suivi').checked = r.suivi;
    afficherListe();
    chargerRepertoire();
  } catch (e) { toast(e.message); }
}

function resultatJoueur(p) {
  if (p.score === 1) return ['gagne', 'Gagné'];
  if (p.score === 0) return ['perdu', 'Perdu'];
  return ['nul', 'Nulle'];
}

function afficherListe() {
  const t = $('liste-parties');
  $('liste-vide').hidden = listeParties.length > 0;
  if (!listeParties.length) { t.innerHTML = ''; afficherListe.html = ''; return; }
  const ec = etatParties && etatParties.analyse;
  let h = '<tr><th>Date</th><th>Cadence</th><th>Adversaire</th><th>Résultat</th><th class="col-ouverture">Ouverture</th>'
    + '<th>Précision</th><th>Fautes</th><th></th></tr>';
  for (const p of listeParties) {
    const [cls, mot] = resultatJoueur(p);
    const eloAdv = p.couleur === 'blancs' ? p.elo_noirs : p.elo_blancs;
    let action;
    if (p.analysee) action = `<button data-ouvrir="${echapper(p.id)}">Débrief</button>`;
    else if (ec && ec.en_cours && ec.en_cours.id === p.id) action = `<span class="petit">⏳ ${ec.en_cours.fait}/${ec.en_cours.total}</span>`;
    else if (ec && ec.file.includes(p.id)) action = '<span class="petit">en file…</span>';
    else action = `<button data-analyser="${echapper(p.id)}">Analyser</button>`;
    const f = p.fautes;
    const fautes = f ? ['gaffe', 'erreur', 'imprecision'].filter((v) => f[v]).map((v) =>
      `<span class="sym ${v}">${f[v]}${SYMBOLE[v]}</span>`).join('') || '—' : '';
    h += `<tr><td>${new Date(p.date).toLocaleDateString(locale)}<br><span class="petit">${SITE[p.source]}</span></td>
      <td>${echapper(p.cadence)}<br><span class="petit">${echapper(p.controle)}</span></td>
      <td><span class="pion ${p.couleur}" title="Tu avais les ${p.couleur}"></span>${echapper(p.adversaire)}
        ${eloAdv ? `<span class="petit">(${eloAdv})</span>` : ''}</td>
      <td><span class="res ${cls}">${mot}</span><br><span class="petit">${echapper(p.fin)}</span></td>
      <td class="petit col-ouverture">${echapper(p.ouverture)}</td>
      <td>${p.precision != null ? `${Math.round(p.precision)} %` : ''}</td>
      <td class="fautes">${fautes}</td><td>${action}</td></tr>`;
  }
  if (afficherListe.html === h) return;  // rien n'a changé : on ne touche pas aux boutons (clic en cours)
  afficherListe.html = h;
  t.innerHTML = h;
  t.querySelectorAll('[data-ouvrir]').forEach((b) => { b.onclick = () => ouvrirPartie(b.dataset.ouvrir); });
  t.querySelectorAll('[data-analyser]').forEach((b) => {
    b.onclick = async () => {
      try { await api('/api/parties/analyser', { id: b.dataset.analyser }); suivreParties(); } catch (e) { toast(e.message); }
    };
  });
}

export async function importer(source) {
  const pseudo = $(`pseudo-${source}`).value.trim();
  if (!pseudo) { toast('Écris ton pseudo d\'abord.'); return; }
  const b = $(`b-import-${source}`);
  b.disabled = true; b.textContent = 'Import…';
  try {
    const r = await api('/api/parties/importer', { source, pseudo });
    toast(r.nouvelles ? `${r.nouvelles} nouvelle(s) partie(s) importée(s). Les plus récentes s'analysent en arrière-plan.`
      : `Aucune nouvelle partie (${r.trouvees} déjà là).`, true);
    await chargerListe();
    suivreParties();
  } catch (e) { toast(e.message); }
  b.disabled = false; b.textContent = 'Importer';
}

// Avancement des analyses, suivi des parties en cours et verrou fair-play (toutes les 4 s)
export async function suivreParties() {
  try {
    etatParties = await api('/api/parties/etat');
  } catch { return; }
  const d = etatParties.direct;
  if (d) verrouiller(`🔒 Partie en cours sur ${d.site} contre ${d.adversaire || 'un adversaire'} : le coach se tait `
    + 'jusqu\'à la fin (fair-play). Ton débrief sera prêt juste après.');
  else deverrouiller();
  const ec = etatParties.analyse;
  let t = '';
  if (ec.en_cours) t = `Analyse par Stockfish : coup ${ec.en_cours.fait}/${ec.en_cours.total}`
    + (ec.file.length ? ` — ${ec.file.length} partie(s) en attente` : '');
  if (etatParties.suivi.erreur) t += (t ? ' · ' : '') + `Suivi : ${etatParties.suivi.erreur}`;
  $('avancement').textContent = t;
  const fini = etatParties.suivi.termine;
  if (fini && fini !== dernierTermine) {
    if (dernierTermine !== null) toast('Ta partie est terminée : le débrief se prépare (onglet Mes parties).', true);
    dernierTermine = fini;
  } else if (dernierTermine === null) dernierTermine = fini || '';
  // parties en attente d'analyse : quand l'une sort de la file, son analyse est finie
  const enCours = new Set([...(ec.en_cours ? [ec.en_cours.id] : []), ...ec.file]);
  const finies = [...(suivreParties.avant || [])].filter((id) => !enCours.has(id));
  suivreParties.avant = enCours;
  if (dernierTermine && finies.includes(dernierTermine)) toast('Ton débrief est prêt (onglet Mes parties).', true);
  if (!$('vue-parties').hidden) {
    if (finies.length || (fini && !listeParties.some((p) => p.id === fini))) await chargerListe();
    else afficherListe();
  }
  // débrief ouvert sur une partie pas encore analysée : on le recharge dès que l'analyse est finie
  if (etat.partie && !etat.partie.bilan && finies.includes(etat.partie.infos.id) && etat.historique.every((h) => h.dePartie)) {
    ouvrirPartie(etat.partie.infos.id, etat.cur);
  }
}

// Retour sur l'application (après une partie sur Chess.com) : le suivi regarde tout de suite, pas dans 20 s
let dernierRegard = 0;
export function regarderMaintenant() {
  if (document.hidden || Date.now() - dernierRegard < 10000) return;
  dernierRegard = Date.now();
  api('/api/parties/regarder', {}).then(() => setTimeout(suivreParties, 3000)).catch(() => {});
}

export function verrouiller(message) {
  document.body.classList.add('verrou');
  $('fairplay').textContent = message.startsWith('🔒') ? message : `🔒 ${message}`;
  $('fairplay').hidden = false;
}

function deverrouiller() {
  if (!document.body.classList.contains('verrou')) return;
  document.body.classList.remove('verrou');
  $('fairplay').hidden = true;
  if (!etat.etatInitial) charger(null, 'Position de départ');
}

export async function ouvrirPartie(id, ply) {
  let r;
  try { r = await api(`/api/partie?id=${encodeURIComponent(id)}`); } catch (e) { toast(e.message); return; }
  const items = r.coups.map((c) => ({ ...c, verdict: c.verdict || 'attente', dePartie: true }));
  etat.partie = { infos: r.partie, bilan: r.bilan, items, ouverture: r.ouverture };
  etat.entrainement = null;
  etat.mode = null;
  etat.fenDepart = r.partie.fen_depart;
  etat.etatInitial = r.etat_initial;
  etat.evalInitiale = r.bilan ? { chances_blancs: r.bilan.courbe[0], lignes: [null] } : null;
  etat.historique = items.slice();
  etat.orientation = r.partie.couleur === 'noirs' ? 'black' : 'white';
  const [, mot] = resultatJoueur(r.partie);
  $('depart').textContent = `Débrief : contre ${r.partie.adversaire} (${mot.toLowerCase()})`;
  if (!r.bilan) {
    try { await api('/api/parties/analyser', { id }); } catch { /* déjà en file */ }
  }
  vue('libre');
  aller(ply !== undefined ? ply : (r.bilan && r.bilan.moments.length ? r.bilan.moments[0].ply : 0));
}

export const estDeLaPartie = (item) => !!(etat.partie && item && item.dePartie);

// Coup du débrief : le serveur reprend le verdict de l'analyse enregistrée (Niran explique ce qui est affiché)
export function reperePartie(item) {
  if (!estDeLaPartie(item)) return {};
  return { partie: etat.partie.infos.id, ply: etat.partie.items.indexOf(item) };
}

// Le classement des coups de chaque camp (Brillant, Meilleur coup…, Gaffe) : un clic sur un nombre va au coup
// suivant de ce classement.
function afficherClasses(p, diverge) {
  const box = $('debrief-classes');
  const moi = p.couleur, lui = moi === 'blancs' ? 'noirs' : 'blancs';
  const coups = etat.partie.items.map((it, i) => ({ ply: i + 1, couleur: it.verdict && it.verdict.couleur, cl: classe(it.verdict) }));
  const n = (cl, c) => coups.filter((x) => x.cl === cl && x.couleur === c);
  const cellule = (cl, c) => {
    const liste = n(cl, c);
    return liste.length ? `<button class="lien" data-cl="${cl}" data-c="${c}">${liste.length}</button>` : '<span>–</span>';
  };
  box.innerHTML = `<div class="classes-tete"><span>Toi</span><span></span><span>${echapper(p.adversaire)}</span></div>`
    + CLASSES.map(([cl, nom]) => `<div class="classe-ligne ${cl}">${cellule(cl, moi)}
      <span class="classe-nom"><i class="sym ${cl}">${SYMBOLE[cl] || '•'}</i>${nom}</span>${cellule(cl, lui)}</div>`).join('');
  box.querySelectorAll('button[data-cl]').forEach((btn) => {
    btn.onclick = () => {
      const liste = n(btn.dataset.cl, btn.dataset.c);
      const suivant = liste.find((x) => x.ply > etat.cur) || liste[0];
      if (diverge) revenirPartie();
      aller(suivant.ply);
    };
  });
}

export function afficherDebrief() {
  const box = $('debrief');
  if (!etat.partie) { box.hidden = true; return; }
  box.hidden = false;
  const p = etat.partie.infos;
  const [cls, mot] = resultatJoueur(p);
  $('debrief-titre').textContent = `Débrief — ${mot}`;
  $('debrief-titre').className = `res ${cls}`;
  const elo = (n, e) => `${echapper(n)}${e ? ` (${e})` : ''}`;
  $('debrief-infos').innerHTML = `${elo(p.blancs, p.elo_blancs)} – ${elo(p.noirs, p.elo_noirs)} · ${echapper(p.cadence)}
    ${echapper(p.controle)} · ${echapper(p.fin)} · ${new Date(p.date).toLocaleDateString(locale)}
    ${lienWeb(p.url) ? ` · <a href="${lienWeb(p.url)}" target="_blank" rel="noopener noreferrer">voir sur ${SITE[p.source]}</a>` : ''}`;
  const diverge = etat.historique.length !== etat.partie.items.length || etat.historique.some((h, i) => h !== etat.partie.items[i]);
  $('b-partie-retour').hidden = !diverge;
  const o = etat.partie.ouverture;
  const bo = $('debrief-ouverture');
  bo.innerHTML = '';
  if (o) {
    bo.innerHTML = `📖 <b>${echapper(o.nom)}</b> <span class="petit">(${echapper(o.eco)})</span>`;
    if (o.sortie !== null && o.sortie !== undefined) {
      const qui = o.sortie_couleur === p.couleur ? 'toi' : 'ton adversaire';
      const btn = document.createElement('button');
      btn.className = 'lien';
      btn.textContent = `sortie de la théorie : ${o.sortie_coup} (${qui})`;
      btn.title = 'Voir le premier coup hors théorie';
      btn.onclick = () => { revenirPartie(false); aller(o.sortie + 1); };
      bo.append(' · ', btn);
    }
  }
  const b = etat.partie.bilan;
  if (!b) {
    $('debrief-phrases').innerHTML = '<li class="chargement">Stockfish analyse la partie en arrière-plan…</li>';
    $('debrief-moments').innerHTML = '';
    $('debrief-classes').innerHTML = '';
    $('courbe').innerHTML = '';
    return;
  }
  $('debrief-phrases').innerHTML = b.phrases.map((t) => `<li>${echapper(t)}</li>`).join('');
  afficherClasses(p, diverge);
  const m = $('debrief-moments');
  m.innerHTML = b.moments.length ? '<span class="petit">Moments clés :</span>' : '';
  for (const mo of b.moments) {
    const btn = document.createElement('button');
    btn.className = classe(mo);
    btn.textContent = `${mo.coup}${SYMBOLE[classe(mo)] || ''}`;
    btn.title = `${mo.libelle} : −${Math.round(mo.perte)} % de chances de gain`;
    btn.onclick = () => { if (diverge) revenirPartie(); aller(mo.ply); };
    m.appendChild(btn);
  }
  dessinerCourbe(b.courbe, diverge ? null : etat.cur);
}

function dessinerCourbe(courbe, position) {
  const W = 400, H = 70, n = Math.max(1, courbe.length - 1);
  const x = (i) => (i / n) * W, y = (c) => H - (c / 100) * H;
  const pts = courbe.map((c, i) => `${x(i).toFixed(1)},${y(c).toFixed(1)}`).join(' ');
  let s = `<polygon points="0,${H} ${pts} ${W},${H}" fill="#f2f2f2" opacity=".9"/>`
    + `<line x1="0" y1="${H / 2}" x2="${W}" y2="${H / 2}" stroke="#888" stroke-dasharray="3 3" stroke-width=".6"/>`;
  const items = etat.partie.items;
  items.forEach((it, i) => {
    const v = it.verdict;
    if (v && v.couleur === etat.partie.infos.couleur && ['erreur', 'gaffe'].includes(v.verdict)) {
      s += `<circle cx="${x(i + 1)}" cy="${y(courbe[i + 1])}" r="3.2" fill="${v.verdict === 'gaffe' ? '#d9534f' : '#e8833a'}"/>`;
    }
  });
  if (position !== null) s += `<line x1="${x(position)}" y1="0" x2="${x(position)}" y2="${H}" stroke="#4a90d9" stroke-width="2"/>`;
  const svg = $('courbe');
  svg.innerHTML = s;
  svg.onclick = (ev) => {
    const r = svg.getBoundingClientRect();
    const ply = Math.round(((ev.clientX - r.left) / r.width) * n);
    revenirPartie(false);
    aller(ply);
  };
}

export function revenirPartie(afficherAussi = true) {
  if (!etat.partie) return;
  etat.historique = etat.partie.items.slice();
  etat.fenDepart = etat.partie.infos.fen_depart;
  if (afficherAussi) aller(Math.min(etat.cur, etat.historique.length));
}
