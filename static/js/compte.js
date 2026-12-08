// Profil : le compte Chess.com lié (classement, statistiques, courbe).

import { langue, locale, t } from '/static/i18n.js';
import { classe } from './echiquier.js';
import { $, api, echapper, lienWeb, pl, toast } from './outils.js';
import { ouvrirPartie } from './parties.js';

// Le compte est lié par son pseudo (données publiques, jamais de mot de passe). La page : bannière du profil,
// classements par cadence, records, puis les détails tirés de tes parties importées.
let compteDonnees = null;      // {compte, details, pseudo, suivi}
let courbeCadence = null;
const CADENCE_ICONE = { rapide: '⏱️', blitz: '⚡', bullet: '🎯', correspondance: '📅', '960 (correspondance)': '🎲' };

const dateLongue = (ts) => (ts ? new Date(ts * 1000).toLocaleDateString(locale, { day: 'numeric', month: 'long', year: 'numeric' }) : '—');
const dateCourte = (iso) => new Date(iso).toLocaleDateString(locale, { day: 'numeric', month: 'short', year: 'numeric' });
function nomPays(code) {
  try { const n = new Intl.DisplayNames([langue], { type: 'region' }).of(code.toUpperCase()); return n === code.toUpperCase() ? '' : n; } catch { return ''; }
}
function ilYa(ts) {
  if (!ts) return '—';
  const s = Date.now() / 1000 - ts;
  if (s < 3600) return `il y a ${Math.max(1, Math.round(s / 60))} min`;
  if (s < 86400) return `il y a ${Math.round(s / 3600)} h`;
  if (s < 86400 * 30) return `il y a ${Math.round(s / 86400)} j`;
  return `le ${dateLongue(ts)}`;
}

export async function chargerCompte(url = '/api/compte', corps) {
  try { compteDonnees = await api(url, corps); } catch (e) { toast(e.message); return false; }
  afficherCompte();
  return true;
}

function avatarHtml(c, classe) {
  return c.profil.avatar ? `<img class="${classe}" src="/api/compte/avatar?v=${c.maj_le}" alt="">`
    : `<span class="${classe} avatar-lettre">${echapper(c.pseudo.charAt(0).toUpperCase())}</span>`;
}

function afficherPuce() {
  const c = compteDonnees && compteDonnees.compte;
  $('compte-puce').innerHTML = c ? `${avatarHtml(c, 'puce-avatar')}<span>${echapper(c.pseudo)}</span>` : '👤 Se connecter';
  $('compte-puce').classList.toggle('lie', !!c);
}

function afficherCompte() {
  const r = compteDonnees, c = r.compte;
  afficherPuce();
  $('compte-connexion').hidden = !!c;
  $('compte-page').hidden = !c;
  if (!c) {
    if (!$('compte-pseudo').value) $('compte-pseudo').value = r.pseudo || '';
    return;
  }
  const p = c.profil;
  const pays = p.pays ? echapper(nomPays(p.pays)) : '';
  const infos = [p.nom && echapper(p.nom), pays, p.lieu && `📍 ${echapper(p.lieu)}`].filter(Boolean).join(' · ');
  $('compte-banniere').innerHTML = `${avatarHtml(c, 'banniere-avatar')}
    <div class="banniere-texte">
      <div class="banniere-nom">${p.titre ? `<span class="titre-fide">${echapper(p.titre)}</span>` : ''}<h2>${echapper(c.pseudo)}</h2>
        ${p.verifie ? '<span class="verifie" title="Compte vérifié">✔</span>' : ''}${p.streamer ? '<span class="ouv-tag">STREAMER</span>' : ''}
        ${p.statut ? `<span class="ouv-tag">${echapper(p.statut.toUpperCase())}</span>` : ''}</div>
      ${infos ? `<p>${infos}</p>` : ''}
      <p class="petit">Membre depuis le ${dateLongue(p.inscrit)} · vu ${ilYa(p.derniere_connexion)} · ${p.abonnes} abonné${pl(p.abonnes)}${p.ligue ? ` · ligue ${echapper(p.ligue)}` : ''}</p>
      <button class="suivi-puce${r.suivi ? ' actif' : ''}" id="b-compte-suivi" title="Niran importe et analyse tes nouvelles parties terminées">
        ${r.suivi ? '🛰️ Suivi par Niran : actif' : '⏸ Suivi par Niran : en pause'}</button>
    </div>
    <div class="banniere-actions">
      <button id="b-compte-maj" title="Relire tes données sur Chess.com">⟳ Actualiser</button>
      ${lienWeb(p.url) ? `<a class="bouton" href="${lienWeb(p.url)}" target="_blank" rel="noopener noreferrer">↗ Voir sur Chess.com</a>` : ''}
      <button class="lien" id="b-compte-delier">Se déconnecter</button>
      <span class="petit">Mis à jour ${ilYa(c.maj_le)}</span>
    </div>`;
  $('compte-erreur').hidden = !c.erreur;
  $('compte-erreur').textContent = c.erreur ? `Données de Chess.com pas à jour : ${c.erreur}` : '';
  $('b-compte-maj').onclick = async (ev) => {
    ev.target.disabled = true;
    if (await chargerCompte('/api/compte/actualiser', {})) toast('Profil mis à jour depuis Chess.com.', true);
    ev.target.disabled = false;
  };
  $('b-compte-delier').onclick = () => {
    if (confirm(t('Déconnecter ton compte Chess.com ? Niran arrête de le suivre ; tes parties importées restent.'))) chargerCompte('/api/compte/delier', {});
  };
  $('b-compte-suivi').onclick = async () => {
    try { await api('/api/reglages', { suivi: !r.suivi }); } catch (e) { toast(e.message); return; }
    chargerCompte();
  };
  // classements par cadence
  const s = c.stats;
  $('compte-cadences').innerHTML = s.cadences.map((k) => {
    const n = k.victoires + k.nulles + k.defaites || 1;
    return `<div class="cadence-carte">
      <div class="cadence-tete"><span>${CADENCE_ICONE[k.cadence] || '♟'} ${echapper(k.cadence)}</span>
        <span class="petit">${k.victoires + k.nulles + k.defaites} parties</span></div>
      <b class="cadence-elo">${k.actuel ?? '—'}</b>
      <span class="petit">${k.meilleur ? `Record : <b>${k.meilleur}</b> le ${dateLongue(k.meilleur_date)}` : 'Pas encore de record'}</span>
      <div class="resultats-barre" title="${k.victoires} victoires, ${k.nulles} nulles, ${k.defaites} défaites">
        <i class="v" style="flex:${k.victoires / n}"></i><i class="n" style="flex:${k.nulles / n}"></i><i class="d" style="flex:${k.defaites / n}"></i></div>
      <span class="cadence-bilan"><span class="v">${k.victoires} V</span> · <span class="n">${k.nulles} N</span> ·
        <span class="d">${k.defaites} D</span> · ${Math.round(100 * k.victoires / n)} % de victoires</span>
    </div>`;
  }).join('') || '<p class="petit">Aucune partie classée sur Chess.com pour l\'instant.</p>';
  const extras = [];
  if (s.tactiques && s.tactiques.plus_haut) extras.push(['🧩', s.tactiques.plus_haut, 'record en tactiques', s.tactiques.plus_haut_date ? `le ${dateLongue(s.tactiques.plus_haut_date)}` : '']);
  if (s.puzzle_rush && s.puzzle_rush.score) extras.push(['🔥', s.puzzle_rush.score, 'record Puzzle Rush', `${s.puzzle_rush.essais} essai(s)`]);
  if (s.fide) extras.push(['🌍', s.fide, 'classement FIDE', 'déclaré sur Chess.com']);
  $('compte-extras').innerHTML = extras.map(([i, n, l, sub]) => `<div class="prog-tuile"><b>${i} ${n}</b><span>${l}</span>
    ${sub ? `<span class="petit">${sub}</span>` : ''}</div>`).join('');
  afficherDetailsCompte(r.details);
}

function afficherDetailsCompte(d) {
  const box = $('compte-local');
  if (!d || !d.parties) {
    $('compte-local-sous').textContent = '';
    box.innerHTML = '<p class="petit">Aucune partie importée : elles arrivent toutes seules avec le suivi, ou depuis l\'onglet Mes parties.</p>';
    return;
  }
  $('compte-local-sous').textContent = `${d.parties} partie${pl(d.parties)} du ${dateCourte(d.premiere)} au ${dateCourte(d.derniere)}`;
  const se = d.serie, mv = d.meilleure_victoire;
  // « 1 défaite », « 3 défaites d'affilée »
  const serieTexte = (n, type) => (n > 1 ? `${type} d'affilée` : type.slice(0, -1));
  const tuiles = [
    [se.en_cours, serieTexte(se.en_cours, se.type), 'série en cours'],
    [se.victoires_max, serieTexte(se.victoires_max, 'victoires'), 'ta plus longue série'],
    [d.adversaire_moyen ?? '—', 'adversaire moyen', 'classement'],
    [d.coups_moyen ?? '—', 'coups par partie', 'en moyenne'],
  ];
  let h = `<div class="prog-stats compte-tuiles">${tuiles.map(([n, l, s]) => `<div class="prog-tuile"><b>${n}</b><span>${l}</span>
      <span class="petit">${s}</span></div>`).join('')}
    ${mv ? `<button class="prog-tuile tuile-lien" id="b-meilleure" title="Revoir cette partie"><b>🏆 ${mv.elo}</b>
      <span>meilleure victoire</span><span class="petit">contre ${echapper(mv.adversaire)}, ${dateCourte(mv.date)}</span></button>` : ''}</div>`;
  // courbe de classement (une cadence à la fois)
  const cads = Object.keys(d.courbes);
  if (!cads.includes(courbeCadence)) courbeCadence = cads.sort((a, b) => d.courbes[b].length - d.courbes[a].length)[0];
  h += `<div class="carte compte-courbe"><div class="plan-tete"><h2>Ton classement dans le temps</h2>
      <div class="ouv-filtres">${cads.map((k) => `<button data-cadence="${echapper(k)}" class="${k === courbeCadence ? 'actif' : ''}">${echapper(k)}</button>`).join('')}</div></div>
      <div class="courbe-zone" id="courbe-zone"></div></div>`;
  // comment tu gagnes / tu perds ; quand tu joues ; adversaires
  const barres = (liste, classe) => {
    const max = Math.max(...liste.map(([, n]) => n), 1);
    return liste.map(([l, n]) => `<div class="barre-ligne" title="${echapper(l)} : ${n}"><span>${echapper(l)}</span>
      <i class="${classe}" style="width:${Math.max(4, 100 * n / max)}%"></i><b>${n}</b></div>`).join('') || '<p class="petit">—</p>';
  };
  const colonnes = (liste, cle) => {
    const max = Math.max(...liste.map((x) => x.parties), 1);
    return `<div class="colonnes-barres">${liste.map((x) => `<div title="${x[cle]} : ${x.parties} partie(s)${x.score !== null ? `, score ${x.score} %` : ''}">
      <b>${x.parties || ''}</b><i style="height:${x.parties ? Math.max(6, 100 * x.parties / max) : 0}%"></i>
      <span>${x[cle].slice(0, cle === 'jour' ? 3 : 20)}</span></div>`).join('')}</div>`;
  };
  h += `<div class="compte-grille">
      <div class="carte"><h2>Comment tu gagnes</h2>${barres(d.gains, 'v')}</div>
      <div class="carte"><h2>Comment tu perds</h2>${barres(d.pertes, 'd')}</div>
      <div class="carte"><h2>Tes jours de jeu</h2>${colonnes(d.jours, 'jour')}</div>
      <div class="carte"><h2>À quelle heure</h2>${colonnes(d.tranches, 'tranche')}</div>
    </div>
    <div class="carte"><h2>Adversaires les plus affrontés</h2><div class="adversaires">${d.adversaires.map((a) =>
      `<div><b>${echapper(a.pseudo)}</b><span class="petit">${a.parties} partie${pl(a.parties)} · score ${Math.round(100 * a.points / a.parties)} %</span></div>`).join('')}</div></div>
    <p class="petit">Le coaching (forces, fautes qui reviennent, exercices) est dans l'onglet 🎯 Progresser.</p>`;
  box.innerHTML = h;
  if (mv) $('b-meilleure').onclick = () => ouvrirPartie(mv.id);
  box.querySelectorAll('[data-cadence]').forEach((b) => { b.onclick = () => { courbeCadence = b.dataset.cadence; afficherDetailsCompte(d); }; });
  dessinerClassement(d.courbes[courbeCadence] || []);
}

// Courbe de classement : une série, ligne 2 px, points, grille discrète ; au survol, le point le plus proche
function dessinerClassement(pts) {
  const zone = $('courbe-zone');
  if (!pts.length) { zone.innerHTML = '<p class="petit">Pas de partie classée dans cette cadence.</p>'; return; }
  // à la largeur réelle de la zone : le texte du SVG garde sa vraie taille (pas d'agrandissement)
  const W = Math.max(320, Math.round(zone.clientWidth) || 720), H = 220, g = 48, dr = 14, ha = 14, ba = 28;
  const ts = pts.map((p) => new Date(p.date).getTime());
  let x0 = Math.min(...ts), x1 = Math.max(...ts);
  if (x0 === x1) { x0 -= 86400000; x1 += 86400000; }
  const elos = pts.map((p) => p.elo);
  const marge = Math.max(20, (Math.max(...elos) - Math.min(...elos)) * 0.15);
  const y0 = Math.min(...elos) - marge, y1 = Math.max(...elos) + marge;
  const X = (t) => g + (t - x0) / (x1 - x0) * (W - g - dr);
  const Y = (v) => ha + (1 - (v - y0) / (y1 - y0)) * (H - ha - ba);
  const pas = Math.max(10, Math.ceil((y1 - y0) / 4 / 10) * 10);
  let grille = '';
  for (let v = Math.ceil(y0 / pas) * pas; v <= y1; v += pas) {
    grille += `<line x1="${g}" x2="${W - dr}" y1="${Y(v)}" y2="${Y(v)}" class="courbe-grille"/><text x="${g - 8}" y="${Y(v) + 4}" text-anchor="end">${v}</text>`;
  }
  const chemin = pts.map((p, i) => `${i ? 'L' : 'M'}${X(ts[i]).toFixed(1)},${Y(p.elo).toFixed(1)}`).join(' ');
  const points = pts.map((p, i) => `<circle cx="${X(ts[i])}" cy="${Y(p.elo)}" r="4" class="courbe-point ${p.score === 1 ? 'v' : p.score === 0 ? 'd' : 'n'}"/>`).join('');
  zone.innerHTML = `<svg viewBox="0 0 ${W} ${H}" class="courbe-svg" role="img" aria-label="Classement ${echapper(courbeCadence)} dans le temps">
      ${grille}<text x="${g}" y="${H - 8}">${dateCourte(pts[0].date)}</text>
      <text x="${W - dr}" y="${H - 8}" text-anchor="end">${dateCourte(pts.at(-1).date)}</text>
      <line class="courbe-repere" id="courbe-repere" x1="0" x2="0" y1="${ha}" y2="${H - ba}" visibility="hidden"/>
      <path d="${chemin}" class="courbe-ligne"/>${points}</svg>
    <div class="courbe-bulle" id="courbe-bulle" hidden></div>`;
  const svg = zone.querySelector('svg');
  svg.onmousemove = (ev) => {
    const r = svg.getBoundingClientRect();
    const x = (ev.clientX - r.left) / r.width * W;
    let k = 0;
    ts.forEach((t, i) => { if (Math.abs(X(t) - x) < Math.abs(X(ts[k]) - x)) k = i; });
    const p = pts[k];
    $('courbe-repere').setAttribute('x1', X(ts[k])); $('courbe-repere').setAttribute('x2', X(ts[k]));
    $('courbe-repere').setAttribute('visibility', 'visible');
    const b = $('courbe-bulle');
    b.hidden = false;
    b.innerHTML = `<b>${p.elo}</b> ${dateCourte(p.date)}<br><span class="petit">${p.score === 1 ? 'victoire' : p.score === 0 ? 'défaite' : 'nulle'}</span>`;
    b.style.left = `${X(ts[k]) / W * 100}%`;
    b.style.top = `${Y(p.elo) / H * 100}%`;
  };
  svg.onmouseleave = () => { $('courbe-bulle').hidden = true; $('courbe-repere').setAttribute('visibility', 'hidden'); };
}

export async function chercherCompte(ev) {
  ev.preventDefault();
  const pseudo = $('compte-pseudo').value.trim();
  if (!pseudo) return;
  const box = $('compte-apercu');
  box.hidden = false;
  box.innerHTML = '<p class="petit chargement">Recherche sur Chess.com…</p>';
  let a;
  try { a = await api('/api/compte/apercu', { pseudo }); } catch (e) { box.innerHTML = `<p class="note">${echapper(e.message)}</p>`; return; }
  const meilleure = a.stats.cadences.slice().sort((x, y) => (y.victoires + y.nulles + y.defaites) - (x.victoires + x.nulles + x.defaites))[0];
  box.innerHTML = `<p class="petit">Est-ce bien toi ?</p>
    <div class="apercu-ligne">
      <div><b>${a.profil.titre ? `<span class="titre-fide">${echapper(a.profil.titre)}</span> ` : ''}${echapper(a.profil.pseudo)}</b>
        <span class="petit">${a.profil.pays ? `${echapper(nomPays(a.profil.pays))} · ` : ''}membre depuis le ${dateLongue(a.profil.inscrit)}${meilleure ? ` · ${meilleure.cadence} ${meilleure.actuel}` : ''}</span></div>
      <button class="ouv-go" id="b-compte-lier">Oui, c'est moi</button>
    </div>`;
  $('b-compte-lier').onclick = async () => {
    $('b-compte-lier').disabled = true;
    if (!await chargerCompte('/api/compte/lier', { pseudo })) { $('b-compte-lier').disabled = false; return; }
    box.hidden = true;
    toast('Compte connecté : Niran importe tes parties terminées…', true);
    try {
      const r = await api('/api/parties/importer', { source: 'chesscom', pseudo });
      toast(`${r.nouvelles} nouvelle(s) partie(s) importée(s) : leur analyse commence.`, true);
      chargerCompte();
    } catch (e) { toast(e.message); }
  };
}
