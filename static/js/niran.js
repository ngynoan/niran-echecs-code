// Niran : explication d'un coup, « pourquoi le meilleur coup est meilleur », 👍/👎.

import { formes } from './affichage.js';
import { cg, classe, ICONE, itemVu } from './echiquier.js';
import { etat, niveau } from './etat.js';
import { masque } from './modes.js';
import { $, api, echapper, pl, toast } from './outils.js';
import { estDeLaPartie, reperePartie } from './parties.js';

// item.expl["coup:debutant"] = réponse, ou 'attente'. Réponse avec attente_niran : explication tirée des faits,
// remplacée dès que Niran est prête.
let sondage = null;

export async function expliquer(item, quoi) {
  const cle = `${quoi}:${niveau()}`;
  item.expl = item.expl || {};
  const deja = item.expl[cle];
  if (deja === 'attente' || (deja && !deja.attente_niran)) return;
  item.expl[cle] = 'attente';
  if (item === itemVu()) afficherNiran();
  const essai = (item.essais || {})[cle] || 0;
  try {
    item.expl[cle] = await api('/api/expliquer', { fen: item.fen_avant, uci: item.uci, niveau: niveau(), mode: quoi, essai,
      ...reperePartie(item) });
  } catch (e) {
    item.expl[cle] = { erreur: e.message };
  }
  if (item.expl[cle].attente_niran) surveillerNiran();
  if (item === itemVu()) afficherNiran();
}

function surveillerNiran() {
  if (sondage) return;
  $('niran-etat').textContent = '— se réveille…';
  sondage = setInterval(async () => {
    let st;
    try { st = await api('/api/niran'); } catch { return; }
    if (!st.prete && !st.erreur) return;
    clearInterval(sondage); sondage = null;
    $('niran-etat').textContent = '';
    const item = itemVu();  // Niran prête : on remplace l'explication provisoire du coup affiché
    if (item && item.expl) for (const [cle, r] of Object.entries(item.expl)) {
      if (r && r.attente_niran) { delete item.expl[cle]; expliquer(item, cle.split(':')[0]); }
    }
  }, 2500);
}

// 👍 / 👎 : le serveur note sa propre version de l'explication ; 👎 en redemande une autre, un peu plus variée.
async function noter(item, quoi, note) {
  const cle = `${quoi}:${niveau()}`;
  const r = item.expl[cle];
  try {
    await api('/api/retour', { fen: item.fen_avant, uci: item.uci, niveau: niveau(), mode: quoi, note, ...reperePartie(item) });
  } catch (e) { toast(e.message); return; }
  if (note > 0) { r.ma_note = 1; afficherNiran(); toast('Merci ! Niran s\'en inspirera.', true); return; }
  item.essais = item.essais || {};
  item.essais[cle] = (item.essais[cle] || 0) + 1;
  delete item.expl[cle];
  toast('Noté : Niran réessaie autrement…', true);
  expliquer(item, quoi);
}

const MOTIF_RAPPEL = {
  'motif:piece_laissee_en_prise': 'laisser une pièce en prise', 'motif:mat_permis': 'laisser un mat',
  'motif:prise_perdante': 'une prise qui perd du matériel', 'motif:abri_du_roi_affaibli': 'affaiblir l\'abri du roi',
  'motif:roque_perdu': 'perdre le roque', 'motif:clouage': 'se laisser clouer une pièce',
  'motif:reponse_adverse': 'oublier la réponse de l\'adversaire', 'motif:occasion_manquee': 'laisser passer un coup gagnant',
};

const detailOuvert = {};  // « En détail » déplié une fois : il le reste pour les coups suivants

function blocExplication(r, classe = '', quoi = 'coup') {
  if (r === 'attente') return '<p class="chargement">Niran réfléchit…</p>';
  if (r.erreur) return `<p class="note">${echapper(r.erreur)}</p>`;
  // visible : le résumé, le conseil et le rappel de tes fautes ; le détail point par point se déplie
  let h = `<div class="${classe}" data-mode="${quoi}"><p class="resume">${echapper(r.resume)}</p>`;
  if (r.conseil) h += `<p class="conseil">📌 ${echapper(r.conseil)}</p>`;
  const rappel = Object.entries(r.rappel || {});
  if (rappel.length) {
    h += `<p class="rappel">🔁 Déjà vu chez toi : ${rappel.map(([m, n]) =>
      `${echapper(MOTIF_RAPPEL[m] || m.split(':')[1])} (${n}×)`).join(', ')}</p>`;
  }
  let detail = '';
  const pts = r.points.filter((p) => p.explication || r.source === 'faits');
  if (pts.length) {
    detail += '<ul>' + pts.map((p, i) => `<li data-i="${i}">${r.source === 'niran' && p.explication
      ? `${echapper(p.explication)}<span class="fait">${ICONE[p.effet] || '•'} ${echapper(p.fait)}</span>`
      : `${ICONE[p.effet] || '•'} ${echapper(p.fait)}`}</li>`).join('') + '</ul>';
  }
  if ((r.fiches || []).length) {
    detail += `<p class="fiches">📚 ${r.fiches.map((f) => `<span class="fiche">${echapper(f.titre)}</span>`).join(' ')}</p>`;
  }
  if (detail) {
    const n = pts.length ? `${pts.length} point${pl(pts.length)}` : 'fiches';
    h += `<details class="detail" data-cle="${quoi}"${detailOuvert[quoi] ? ' open' : ''}><summary>En détail (${n})</summary>${detail}</details>`;
  }
  if (r.note) h += `<p class="note">${echapper(r.note)}</p>`;
  else if (r.source === 'faits') h += '<p class="note">Explication tirée des faits (sans Niran).</p>';
  if (r.source === 'niran') {
    h += r.ma_note ? '<p class="retour fait-merci">👍 Tu as trouvé cette explication utile.</p>'
      : '<p class="retour"><span>Utile ?</span><button class="b-note" data-note="1" title="Explication utile">👍</button>'
        + '<button class="b-note" data-note="-1" title="Pas claire : Niran réessaie">👎</button></p>';
  }
  return h + '</div>';
}

export function afficherNiran() {
  const box = $('niran');
  const item = itemVu();
  const v = item && item.verdict;
  $('carte-faits').hidden = !item || masque();  // rien à dire avant le premier coup
  if (!item || !v || v === 'attente' || v.erreur || v.adverse || masque()) { box.hidden = true; return; }
  box.hidden = false;
  const ex = (item.expl || {})[`coup:${niveau()}`];
  const po = (item.expl || {})[`pourquoi:${niveau()}`];
  $('niran-texte').innerHTML = ex ? blocExplication(ex) : '<button id="b-expliquer">💬 Expliquer ce coup</button>';
  if (!ex) $('b-expliquer').onclick = () => expliquer(item, 'coup');
  $('niran-pourquoi').innerHTML = po ? blocExplication(po, 'comparaison', 'pourquoi') : '';
  box.querySelectorAll('.b-note').forEach((b) => {
    b.onclick = () => noter(item, b.closest('[data-mode]').dataset.mode, +b.dataset.note);
  });
  box.querySelectorAll('details.detail').forEach((d) => {
    d.ontoggle = () => { detailOuvert[d.dataset.cle] = d.open; };
  });
  // la carte « apporte / coûte » redirait les mêmes faits que l'explication : on ne la montre que sans elle
  $('carte-faits').hidden = !!(ex && !ex.erreur);
  $('b-pourquoi').hidden = v.est_le_meilleur || !!po;
  $('b-pourquoi').textContent = `🤔 Pourquoi ${v.meilleur} est meilleur ?`;
  for (const [sel, r] of [['#niran-texte', ex], ['#niran-pourquoi', po]]) {
    if (!r || !r.points) continue;
    const pts = r.points.filter((p) => p.explication || r.source === 'faits');
    box.querySelectorAll(`${sel} li`).forEach((li) => {
      const p = pts[+li.dataset.i];
      li.onmouseenter = () => { etat.survol = p.cases; cg.setAutoShapes(formes()); };
      li.onmouseleave = () => { etat.survol = []; cg.setAutoShapes(formes()); };
    });
  }
  // en débrief, Niran n'explique d'elle-même que tes fautes (sinon : bouton « Expliquer ce coup »)
  const auto = $('auto-niran').checked && (!estDeLaPartie(item) || (item.verdict.couleur === etat.partie.infos.couleur
    && ['imprecision', 'erreur', 'gaffe'].includes(item.verdict.verdict)));
  if (!ex && auto) expliquer(item, 'coup');
}
