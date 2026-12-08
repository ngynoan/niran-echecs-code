// Progresser : statistiques, exercices, finales, plan de la semaine, fiches, discussion avec Niran.

import { t } from '/static/i18n.js';
import { etat, etatCourant } from './etat.js';
import { commencerExercices, commencerFinale } from './modes.js';
import { $, api, echapper, pl, toast } from './outils.js';
import { ouvrirFamille } from './ouvertures.js';
import { ouvrirPartie, vue } from './parties.js';

const PHASE_NOM = { ouverture: 'Ouverture', milieu: 'Milieu de partie', finale: 'Finale' };
let progres = null;

export async function chargerProgres() {
  try { progres = await api('/api/progres'); } catch (e) { toast(e.message); return; }
  afficherStats(progres);
  afficherPlan(progres.plan);
  afficherProfil(progres.profil);
  afficherExercices(progres.profil);
  afficherFinales(progres.finales);
}

// Rangée de chiffres clés, comme une page de statistiques
function afficherStats(pr) {
  const p = pr.profil, ex = p.exercices;
  const reussies = pr.finales.filter((f) => f.reussie).length;
  const tuiles = [
    [p.parties || '—', 'parties importées', p.parties ? `${p.analysees} analysée${pl(p.analysees)}` : 'onglet Mes parties'],
    [p.parties ? `${p.score} %` : '—', 'score', p.parties ? `${p.resultats.gagnees} V · ${p.resultats.nulles} N · ${p.resultats.perdues} D` : ''],
    [p.precision !== null && p.precision !== undefined ? `${Math.round(p.precision)} %` : '—', 'précision moyenne', 'd\'après Stockfish'],
    [ex.a_faire, `exercice${pl(ex.a_faire)} à revoir`, `${ex.maitrises} maîtrisé${pl(ex.maitrises)} sur ${ex.total}`],
    [`${reussies} / ${pr.finales.length}`, 'finales réussies', 'à connaître par cœur'],
  ];
  $('prog-stats').innerHTML = tuiles.map(([n, l, s]) => `<div class="prog-tuile"><b>${n}</b><span>${l}</span>
    ${s ? `<span class="petit">${s}</span>` : ''}</div>`).join('');
}

function afficherExercices(p) {
  const ex = p.exercices;
  $('exos-chiffre').innerHTML = ex.total ? `<b>${ex.a_faire}</b> à revoir aujourd'hui` : '';
  $('exercices-bilan').textContent = ex.total
    ? `Sur ${ex.total} exercice(s) tirés de tes erreurs · ${ex.maitrises} maîtrisé(s)`
      + (ex.essais ? ` · ${Math.round(100 * ex.reussites / ex.essais)} % de réussite` : '')
    : 'Pas encore d\'exercice : ils viennent de tes erreurs et gaffes (échiquier libre et parties analysées).';
  $('b-exercices').disabled = !ex.a_faire;
  // tes fautes qui reviennent : un clic, des exercices sur ce motif
  $('exos-motifs').innerHTML = p.motifs.length ? `<h3>Tes fautes qui reviennent</h3><div class="motifs">${p.motifs.map((m) =>
    `<button class="motif" data-motif="${echapper(m.motif)}" title="Exercices sur ce motif">${echapper(m.libelle)}
      <b>${m.fois}×</b></button>`).join('')}</div>` : '';
  $('exos-motifs').querySelectorAll('[data-motif]').forEach((b) => { b.onclick = () => commencerExercices(b.dataset.motif); });
}

function afficherFinales(finales) {
  $('finales-compte').textContent = `${finales.filter((f) => f.reussie).length} / ${finales.length} réussies`;
  $('finales').innerHTML = finales.map((f, i) => `<button class="finale-carte${f.reussie ? ' reussie' : ''}" data-finale="${i}"
      title="${f.objectif === 'gagner' ? 'Gagner' : 'Tenir la nulle'} contre Stockfish">
      <span class="finale-etoiles" title="Difficulté ${f.niveau} sur 3">${'★'.repeat(f.niveau)}<s>${'★'.repeat(Math.max(0, 3 - f.niveau))}</s></span>
      <b>${echapper(f.titre)}</b>
      <span class="petit">${f.reussie ? '✅ réussie' : f.objectif === 'gagner' ? '🎯 gagner' : '🛡️ tenir la nulle'}</span></button>`).join('');
  $('finales').querySelectorAll('[data-finale]').forEach((b) => { b.onclick = () => commencerFinale(finales[+b.dataset.finale]); });
}

let jourPlan = null;           // jour affiché dans le plan (0 = lundi) ; par défaut aujourd'hui

function afficherPlan(p) {
  progres.plan = p;
  $('plan-semaine').textContent = `Semaine ${p.semaine.split('-S')[1]}`;
  const auj = (new Date().getDay() + 6) % 7;  // lundi = 0
  if (jourPlan === null) jourPlan = auj;
  const j = p.jours[jourPlan];
  const toutes = p.jours.flatMap((x) => x.taches);
  const faites = toutes.filter((t) => t.fait).length;
  $('plan-titre').textContent = jourPlan === auj ? `Aujourd'hui · ${j.jour}` : j.jour;
  $('plan-avance').textContent = `Semaine : ${faites} / ${toutes.length} tâches`;
  $('plan-barre').style.width = `${toutes.length ? Math.round(100 * faites / toutes.length) : 0}%`;
  // frise des 7 jours : un point par tâche (plein = faite)
  $('plan-frise').innerHTML = p.jours.map((x, k) => `<button class="plan-jour${k === jourPlan ? ' choisi' : ''}${k === auj ? ' aujourdhui' : ''}"
      data-jour="${k}" title="${x.jour}"><span>${x.jour.slice(0, 3)}</span>
      <i>${x.taches.map((t) => `<em class="${t.fait ? 'faite' : ''}"></em>`).join('') || '–'}</i></button>`).join('');
  $('plan-frise').querySelectorAll('[data-jour]').forEach((b) => { b.onclick = () => { jourPlan = +b.dataset.jour; afficherPlan(progres.plan); }; });
  $('plan-jours').innerHTML = j.taches.map((t) => `<div class="tache${t.fait ? ' faite' : ''}">
      <input type="checkbox" data-tache="${t.id}" ${t.fait ? 'checked' : ''} title="Fait">
      <div><b>${echapper(t.titre)}</b><span class="petit">${echapper(t.detail)}</span></div>
      <span class="tache-min">${t.minutes} min</span>
      <button class="tache-go" data-action="${t.id}">Y aller →</button></div>`).join('')
    || '<p class="petit">Repos : pas de tâche ce jour-là.</p>';
  const taches = Object.fromEntries(p.jours.flatMap((x) => x.taches.map((t) => [t.id, t])));
  $('plan-jours').querySelectorAll('[data-tache]').forEach((c) => {
    c.onchange = async () => {
      try { afficherPlan(await api('/api/plan/cocher', { id: c.dataset.tache, fait: c.checked })); } catch (e) { toast(e.message); }
    };
  });
  $('plan-jours').querySelectorAll('[data-action]').forEach((b) => { b.onclick = () => faireTache(taches[b.dataset.action].action); });
}

async function faireTache(a) {
  if (a.type === 'exercices') commencerExercices(a.motif);
  else if (a.type === 'finale') { const f = progres.finales.find((x) => x.id === a.id); if (f) commencerFinale(f); }
  else if (a.type === 'ouverture') {
    if (a.famille_en) ouvrirFamille(a.famille_en, a.couleur);
    else { etat.filtreOuv = a.couleur === 'noirs' ? 'defense' : 'attaque'; vue('ouvertures'); toast('Choisis une ouverture à travailler.', true); }
  } else if (a.type === 'partie') ouvrirPartie(a.id);
  else if (a.type === 'parties') vue('parties');
  else if (a.type === 'fiche') lireFiche(a.id);
  else if (a.type === 'profil') document.querySelector('.profil').scrollIntoView({ behavior: 'smooth' });
  else if (a.type === 'jouer') toast('Joue sur Chess.com (coach fermé pendant la partie : fair-play), puis importe tes parties dans « Mes parties ».', true);
}

export async function lireFiche(id) {
  try {
    const f = await api(`/api/fiche?id=${encodeURIComponent(id)}`);
    $('fiche-titre').textContent = f.titre;
    $('fiche-texte').innerHTML = f.texte.split(/\n\s*\n/).map((p) => `<p>${echapper(p)}</p>`).join('');
    $('fiche-lue').hidden = false;
    $('fiche-lue').scrollIntoView({ behavior: 'smooth' });
  } catch (e) { toast(e.message); }
}

function afficherProfil(p) {
  const box = $('profil');
  if (!p.parties) { box.innerHTML = '<p class="vide">Importe tes parties (onglet Mes parties) : ton profil se construit à partir d\'elles.</p>'; return; }
  // (les chiffres d'ensemble sont dans la rangée du haut) : le détail par cadence, couleur et phase
  const r = p.resultats;
  const total = r.gagnees + r.nulles + r.perdues || 1;
  let h = `<div class="resultats-barre" title="${r.gagnees} victoires, ${r.nulles} nulles, ${r.perdues} défaites">
      <i class="v" style="flex:${r.gagnees / total}"></i><i class="n" style="flex:${r.nulles / total}"></i><i class="d" style="flex:${r.perdues / total}"></i></div>`;
  const blocs = Object.entries(p.par_cadence).map(([c, v]) => [c, `${v.score} %`, `${v.parties} partie${pl(v.parties)}`]);
  blocs.push(['avec les blancs', p.par_couleur.blancs.score !== null && p.par_couleur.blancs.score !== undefined ? `${p.par_couleur.blancs.score} %` : '—', '']);
  blocs.push(['avec les noirs', p.par_couleur.noirs.score !== null && p.par_couleur.noirs.score !== undefined ? `${p.par_couleur.noirs.score} %` : '—', '']);
  h += `<div class="profil-blocs">${blocs.map(([l, n, s]) => `<div><b>${n}</b><span>${echapper(l)}</span>${s ? `<span class="petit">${s}</span>` : ''}</div>`).join('')}</div>`;
  const ph = Object.keys(PHASE_NOM).map((k) => [k, p.phases[k]]).filter(([, v]) => v && v.coups);
  if (ph.length) {
    h += '<table class="phases"><tr><th>Phase</th><th>Tes coups</th><th>Précision</th><th>Erreurs + gaffes</th></tr>'
      + ph.map(([k, v]) => `<tr${k === p.phase_faible ? ' class="faible"' : ''}><td>${PHASE_NOM[k]}</td><td>${v.coups}</td>
        <td>${v.precision !== null ? `${Math.round(v.precision)} %` : '—'}</td><td>${v.graves}</td></tr>`).join('') + '</table>';
  }
  if (p.forces.length) h += `<ul class="forces">${p.forces.map((f) => `<li>💪 ${echapper(f)}</li>`).join('')}</ul>`;
  if (p.a_travailler.length) h += `<ul class="travail">${p.a_travailler.map((f) => `<li>🎯 ${echapper(f)}</li>`).join('')}</ul>`;
  box.innerHTML = h;
}

// Discussion avec Niran
const fil = [];  // {role: 'user'|'assistant', texte, fiches, note}

function afficherFil() {
  $('fil').innerHTML = fil.map((m) => `<div class="msg ${m.role}"${m.role === 'user' ? ' translate="no"' : ''}>${m.attente ? '<span class="chargement">Niran réfléchit…</span>'
    : echapper(m.texte)}${m.fiches && m.fiches.length ? `<div class="petit">📚 ${m.fiches.map((f) =>
      `<button class="lien" data-fiche="${echapper(f.id)}">${echapper(f.titre)}</button>`).join(' · ')}</div>` : ''}
    ${m.note ? `<div class="petit">${echapper(m.note)}</div>` : ''}</div>`).join('');
  $('fil').querySelectorAll('[data-fiche]').forEach((b) => { b.onclick = () => lireFiche(b.dataset.fiche); });
  $('fil').scrollTop = $('fil').scrollHeight;
}

export async function envoyerQuestion(ev) {
  ev.preventDefault();
  const q = $('question').value.trim();
  if (!q) return;
  $('question').value = '';
  const historiqueFil = fil.filter((m) => !m.attente).map((m) => ({ role: m.role, texte: m.texte }));
  fil.push({ role: 'user', texte: q });
  const rep = { role: 'assistant', attente: true, texte: '' };
  fil.push(rep);
  afficherFil();
  const corps = { question: q, historique: historiqueFil };
  if ($('question-position').checked && etat.etatInitial) corps.fen = etatCourant().fen;
  try {
    const r = await api('/api/discussion', corps);
    Object.assign(rep, { attente: false, texte: r.reponse, fiches: r.fiches, note: r.note || '' });
  } catch (e) {
    Object.assign(rep, { attente: false, texte: e.message });
  }
  afficherFil();
}
