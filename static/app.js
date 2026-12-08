// Échiquier libre : le joueur joue les deux couleurs ; chaque coup reçoit ses faits (tout de suite) puis le
// verdict de Stockfish. La partie est gardée ici ; le serveur la rejoue à chaque requête et ne garde rien.
import { Chessground } from '/static/vendor/chessground/chessground.min.js';
import { langue, locale, t, tr } from '/static/i18n.js';

const $ = (id) => document.getElementById(id);
const SYMBOLE = { brillant: '!!', super: '!', imprecision: '?!', erreur: '?', rate: '?', gaffe: '??' };
const FLECHE = { imprecision: 'yellow', erreur: 'red', gaffe: 'red' };
// classement d'un coup (moteur/classement.py), du meilleur au pire ; le verdict seul pour un ancien enregistrement
const CLASSES = [['brillant', 'Brillant'], ['super', 'Super coup'], ['meilleur', 'Meilleur coup'],
  ['excellent', 'Excellent'], ['bon', 'Bon coup'], ['theorie', 'Théorie'], ['imprecision', 'Imprécision'],
  ['erreur', 'Erreur'], ['rate', 'Raté'], ['gaffe', 'Gaffe']];
const classe = (v) => (v && typeof v === 'object' && (v.classe || v.verdict)) || '';
const ICONE = { apporte: '✅', coute: '⚠️', neutre: '➖' };
const PIECES_PROMO = [['q', 'queen', 'Dame'], ['r', 'rook', 'Tour'], ['b', 'bishop', 'Fou'], ['n', 'knight', 'Cavalier']];

let fenDepart = null;          // null = position initiale
let etatInitial = null;
let evalInitiale = null;       // {chances_blancs, lignes} de la position de départ
let historique = [];           // {uci, san, fen_avant, faits, etiquettes, etat, verdict}
let cur = 0;                   // nombre de coups affichés (on peut revoir les coups passés)
let orientation = 'white';
let survol = [];               // cases à entourer (survol d'un fait)
let partie = null;             // débrief ouvert : {infos, bilan, items} (items = les coups de la partie)

const cg = Chessground($('board'), {
  coordinates: true,
  animation: { duration: 180 },
  movable: { free: false, showDests: true, events: { after: (o, d) => surCoup(o, d) } },
  premovable: { enabled: false },
  drawable: { enabled: true },
  highlight: { lastMove: true, check: true },
});

// ---------------------------------------------------------------------------- Serveur
async function api(chemin, corps) {
  const r = await fetch(chemin, corps === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corps),
  });
  const data = await r.json().catch(() => ({ erreur: `Erreur du serveur (${r.status})` }));
  if (!r.ok || data.erreur) {
    const e = new Error(data.erreur || `Erreur ${r.status}`);
    e.fairplay = !!data.fairplay;
    if (e.fairplay) verrouiller(data.erreur);
    throw e;
  }
  return data;
}

function toast(msg, info = false) {
  const t = $('toast');
  t.textContent = msg;
  t.className = 'toast' + (info ? ' info' : '');
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { t.hidden = true; }, info ? 6000 : 5000);
}

const coupsJusqua = (n) => historique.slice(0, n).map((h) => h.uci);
const etatCourant = () => (cur === 0 ? etatInitial : historique[cur - 1].etat);
const niveau = () => $('niveau').value;

// ---------------------------------------------------------------------------- Jouer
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
async function jouerUci(uci, adverse = null) {
  const avant = cur;
  if (historique[avant] && historique[avant].uci === uci) { aller(avant + 1); return; }  // le coup suivant, déjà joué
  const etatAvant = etatCourant();
  try {
    const r = await api('/api/jouer', { fen_depart: fenDepart, coups: coupsJusqua(avant), uci });
    const variante = partie && historique.length > avant;
    historique = historique.slice(0, avant);  // jouer depuis un coup passé efface la suite
    // la réponse automatique de l'adversaire n'est pas jugée : c'est TON coup qu'on regarde (itemVu)
    const item = { ...r.coup, etat: r.etat, verdict: adverse ? { adverse } : 'attente', adverse };
    historique.push(item);
    cur = historique.length;
    if (variante) toast('Variante : la suite de la partie est mise de côté (« ↩ La partie » pour la retrouver).', true);
    afficher();
    if (adverse) return;
    if (mode && mode.type === 'exercice' && !mode.repondu) { repondreExercice(item); return; }
    juger(item);
    if (entrainement) suiteEntrainement(item, etatAvant);
    if (mode && mode.type === 'finale' && !mode.fini) reponseFinale();
    if (mode && mode.type === 'maia' && !mode.fini) reponseMaia();
  } catch (e) {
    toast(e.message);
    afficher();
  }
}

// Le coup dont on montre le verdict, les faits et l'explication : en entraînement, la réponse de théorie de
// l'adversaire laisse voir TON dernier coup.
function itemVu() {
  if (cur === 0) return null;
  const it = historique[cur - 1];
  return it.adverse && cur >= 2 ? historique[cur - 2] : it;
}

async function juger(item) {
  try {
    const i = historique.indexOf(item);  // le coup d'avant : une simple reprise n'est pas un « super coup »
    item.verdict = await api('/api/juger', { fen: item.fen_avant, uci: item.uci,
      precedent: i > 0 ? historique[i - 1].uci : undefined });
    // faute : la riposte de l'adversaire et l'occasion manquée (calculées avec Stockfish) passent en tête
    if ((item.verdict.faits_sf || []).length) item.faits = item.verdict.faits_sf.concat(item.faits);
  } catch (e) {
    item.verdict = { erreur: e.message };
  }
  if (historique.includes(item)) afficher();
  if (!item.verdict.erreur && $('auto-niran').checked && item === itemVu() && !masque()) expliquer(item, 'coup');
}

// ---------------------------------------------------------------------------- Niran
// item.expl["coup:debutant"] = réponse, ou 'attente'. Réponse avec attente_niran : explication tirée des faits,
// remplacée dès que Niran est prête.
let sondage = null;

async function expliquer(item, mode) {
  const cle = `${mode}:${niveau()}`;
  item.expl = item.expl || {};
  const deja = item.expl[cle];
  if (deja === 'attente' || (deja && !deja.attente_niran)) return;
  item.expl[cle] = 'attente';
  if (item === itemVu()) afficherNiran();
  const essai = (item.essais || {})[cle] || 0;
  try {
    item.expl[cle] = await api('/api/expliquer', { fen: item.fen_avant, uci: item.uci, niveau: niveau(), mode, essai,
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
async function noter(item, mode, note) {
  const cle = `${mode}:${niveau()}`;
  const r = item.expl[cle];
  try {
    await api('/api/retour', { fen: item.fen_avant, uci: item.uci, niveau: niveau(), mode, note, ...reperePartie(item) });
  } catch (e) { toast(e.message); return; }
  if (note > 0) { r.ma_note = 1; afficherNiran(); toast('Merci ! Niran s\'en inspirera.', true); return; }
  item.essais = item.essais || {};
  item.essais[cle] = (item.essais[cle] || 0) + 1;
  delete item.expl[cle];
  toast('Noté : Niran réessaie autrement…', true);
  expliquer(item, mode);
}

const MOTIF_RAPPEL = {
  'motif:piece_laissee_en_prise': 'laisser une pièce en prise', 'motif:mat_permis': 'laisser un mat',
  'motif:prise_perdante': 'une prise qui perd du matériel', 'motif:abri_du_roi_affaibli': 'affaiblir l\'abri du roi',
  'motif:roque_perdu': 'perdre le roque', 'motif:clouage': 'se laisser clouer une pièce',
  'motif:reponse_adverse': 'oublier la réponse de l\'adversaire', 'motif:occasion_manquee': 'laisser passer un coup gagnant',
};

const detailOuvert = {};  // « En détail » déplié une fois : il le reste pour les coups suivants

function blocExplication(r, classe = '', mode = 'coup') {
  if (r === 'attente') return '<p class="chargement">Niran réfléchit…</p>';
  if (r.erreur) return `<p class="note">${echapper(r.erreur)}</p>`;
  // visible : le résumé, le conseil et le rappel de tes fautes ; le détail point par point se déplie
  let h = `<div class="${classe}" data-mode="${mode}"><p class="resume">${echapper(r.resume)}</p>`;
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
    h += `<details class="detail" data-cle="${mode}"${detailOuvert[mode] ? ' open' : ''}><summary>En détail (${n})</summary>${detail}</details>`;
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

function afficherNiran() {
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
      li.onmouseenter = () => { survol = p.cases; cg.setAutoShapes(formes()); };
      li.onmouseleave = () => { survol = []; cg.setAutoShapes(formes()); };
    });
  }
  // en débrief, Niran n'explique d'elle-même que tes fautes (sinon : bouton « Expliquer ce coup »)
  const auto = $('auto-niran').checked && (!estDeLaPartie(item) || (item.verdict.couleur === partie.infos.couleur
    && ['imprecision', 'erreur', 'gaffe'].includes(item.verdict.verdict)));
  if (!ex && auto) expliquer(item, 'coup');
}

// Adresse d'un lien vers un site (Chess.com, Lichess) : seulement https, sinon rien (« javascript:… » venu des
// données importées ne doit jamais devenir un lien cliquable).
function lienWeb(url) {
  return /^https:\/\/[^\s"<>]+$/i.test(String(url ?? '')) ? echapper(url) : '';
}

// « s » du pluriel : `partie${pl(n)}`
const pl = (n) => (n > 1 ? 's' : '');

function echapper(t) {
  return String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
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

// ---------------------------------------------------------------------------- Affichage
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

function formes() {
  const s = [];
  const item = cur > 0 ? historique[cur - 1] : null;
  const v = item && item.verdict;
  if (masque()) return s;  // partie contre Maia, coaching à la fin : aucune flèche pendant la partie
  if (v && v.coup_uci && !v.est_le_meilleur && v.meilleur_uci) {
    s.push({ orig: v.meilleur_uci.slice(0, 2), dest: v.meilleur_uci.slice(2, 4), brush: 'green' });
    if (FLECHE[v.verdict]) s.push({ orig: v.coup_uci.slice(0, 2), dest: v.coup_uci.slice(2, 4), brush: FLECHE[v.verdict] });
  }
  for (const c of survol) s.push({ orig: c, brush: 'yellow' });
  return s;
}

function afficher() {
  const e = etatCourant();
  const trait = e.trait === 'blancs' ? 'white' : 'black';
  const dests = new Map(Object.entries(e.dests));
  // entraînement, finale, partie contre Maia : seules tes pièces bougent (l'adversaire répond tout seul)
  const camp = entrainement ? entrainement.couleur
    : (mode && mode.type === 'finale' && !mode.fini) ? mode.f.camp
      : (mode && mode.type === 'maia' && !mode.fini) ? mode.couleur : null;
  const aMoi = !camp || e.trait === camp;
  cg.set({
    fen: e.fen, orientation, turnColor: trait, check: e.echec ? trait : false,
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
  $('b-debut').disabled = $('b-prec').disabled = cur === 0;
  $('b-suiv').disabled = $('b-fin').disabled = cur === historique.length;
  $('b-annuler').disabled = historique.length === 0;
  // exercice pas encore résolu : pas d'évaluation (l'exercice a son propre indice)
  // partie contre Maia, coaching à la fin : pas d'évaluation non plus
  const cache = (mode && mode.type === 'exercice' && !mode.repondu) || masque();
  $('evalbar').classList.toggle('masquee', cache);
}

function afficherStatut(e) {
  const st = $('statut');
  st.classList.toggle('fin', !!e.fin);
  let t = e.fin || `${e.trait === 'blancs' ? 'Les Blancs' : 'Les Noirs'} jouent${e.echec ? ' — échec !' : '.'}`;
  if (cur < historique.length) t += ` (tu revois un coup passé : jouer ici efface la suite)`;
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
  const i = historique.indexOf(item);
  const avant = i <= 0 ? etatInitial : historique[i - 1].etat;
  const dansLeLivre = avant && (avant.ouverture ? avant.ouverture.theorie : (i === 0 && !fenDepart));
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
    li.onmouseenter = () => { survol = f.cases; cg.setAutoShapes(formes()); };
    li.onmouseleave = () => { survol = []; cg.setAutoShapes(formes()); };
    ul.appendChild(li);
  }
}

let reglagesReplies = false;

function afficherCoups() {
  const ol = $('coups');
  ol.innerHTML = '';
  $('carte-coups').hidden = !historique.length;
  // « Départ et réglages » se replie au premier coup (la partie prend la place) ; on peut le rouvrir
  if (historique.length && !reglagesReplies) { document.querySelector('.reglages').open = false; reglagesReplies = true; }
  if (!historique.length) reglagesReplies = false;
  const debutNoir = etatInitial.trait === 'noirs';
  const num0 = parseInt(etatInitial.fen.split(' ')[5], 10) || 1;
  const cell = (cls, txt) => { const s = document.createElement('span'); s.className = cls; s.textContent = txt; ol.appendChild(s); return s; };
  if (debutNoir && historique.length) { cell('num', `${num0}.`); cell('c', '…'); }
  historique.forEach((h, i) => {
    const blanc = debutNoir ? i % 2 === 1 : i % 2 === 0;
    if (blanc) cell('num', `${num0 + Math.floor((i + (debutNoir ? 1 : 0)) / 2)}.`);
    const s = cell('c' + (i === cur - 1 ? ' actuel' : ''), h.san);
    const sym = !masque() && SYMBOLE[classe(h.verdict)];
    if (sym) { const b = document.createElement('span'); b.className = `sym ${classe(h.verdict)}`; b.textContent = sym; s.appendChild(b); }
    s.onclick = () => { cur = i + 1; afficher(); };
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
  if (cur === 0) {
    if (evalInitiale) { chances = evalInitiale.chances_blancs; ligne = evalInitiale.lignes[0]; }
  } else {
    const v = historique[cur - 1].verdict;
    if (v && v.chances_blancs !== undefined) { chances = v.chances_blancs; ligne = v.eval_apres; }
    else if (cur > 1 && historique[cur - 2].verdict && historique[cur - 2].verdict.chances_blancs !== undefined) {
      chances = historique[cur - 2].verdict.chances_blancs;  // en attendant le verdict : l'éval précédente
    }
  }
  const e = etatCourant();
  if (e.fin && e.fin.startsWith('Échec et mat')) chances = e.trait === 'blancs' ? 0 : 100;
  else if (e.fin) chances = 50;
  $('evalbar-blanc').style.height = `${chances}%`;
  $('evalbar').classList.toggle('retournee', orientation === 'black');
  $('evalbar-texte').textContent = niveau() === 'avance' ? evalTexte(ligne) : '';
  $('evalbar').title = `Chances de gain des Blancs : ${Math.round(chances)} %`;
}

// ---------------------------------------------------------------------------- Départ
async function charger(fen, libelle, coupsOuverture) {
  partie = null;
  entrainement = null;
  mode = null;
  try {
    const e = await api('/api/etat', { fen_depart: fen, coups: coupsOuverture || [] });
    fenDepart = coupsOuverture ? e.fen : fen;
    etatInitial = coupsOuverture ? await api('/api/etat', { fen_depart: fenDepart, coups: [] }) : e;
    historique = []; cur = 0; evalInitiale = null;
    $('depart').textContent = libelle;
    afficher();
    evalInitiale = await api('/api/analyse', { fen: etatInitial.fen });
    if (cur === 0) afficher();
  } catch (err) {
    toast(err.message);
  }
}


// ---------------------------------------------------------------------------- Ouvertures : livre et entraînement
// Le livre (base Lichess) dit seulement quels coups sont « de théorie » ; le juge reste Stockfish.
let entrainement = null;       // {couleur: 'blancs'|'noirs', ligne: [uci], nom, horsLigne}
let livreVoir = false;         // entraînement : coups de théorie cachés tant qu'on ne demande pas à les voir
let livreTout = false;         // « +n » cliqué : tous les coups de théorie, pour la suite de la séance
const livreCache = new Map();

const cleLivre = () => `${fenDepart || ''}|${coupsJusqua(cur).join(' ')}`;

async function afficherLivre() {
  const e = etatCourant();
  const o = e.ouverture;
  const depart = cur === 0 && !fenDepart;
  // milieu de partie, finale, position FEN, partie contre Maia sans aide : pas de livre
  $('livre').hidden = (!o && !depart && !entrainement) || masque();
  if ($('livre').hidden) return;
  $('livre-nom').textContent = o ? o.nom : depart ? 'Position de départ' : 'Ouverture';
  let etatTxt = '';
  if (o) {
    const s = o.sortie !== null && historique[o.sortie];
    etatTxt = `${o.eco} · ` + (o.theorie ? 'dans la théorie' : `hors théorie depuis ${s ? s.san : 'un coup'}`);
  }
  $('livre-etat').textContent = etatTxt;
  const ent = $('entrainement-actif');
  ent.hidden = !entrainement;
  if (entrainement) $('entrainement-texte').textContent = `🎯 Entraînement : ${entrainement.nom} (avec les ${entrainement.couleur})`;
  const box = $('livre-coups');
  const dansLeLivre = o ? o.theorie : depart;
  if (!dansLeLivre || e.fin) {
    box.innerHTML = o || !depart ? '<p class="petit">Hors de la théorie connue : à toi de réfléchir (principes et calcul).</p>' : '';
    return;
  }
  if (entrainement && !livreVoir && e.trait === entrainement.couleur) {
    box.innerHTML = '<button class="lien" id="b-livre-voir">👁 Voir les coups de théorie</button>';
    $('b-livre-voir').onclick = () => { livreVoir = true; afficherLivre(); };
    return;
  }
  const cle = cleLivre();
  if (!livreCache.has(cle)) {
    box.innerHTML = '<p class="petit chargement">…</p>';
    try { livreCache.set(cle, await api('/api/livre', { fen_depart: fenDepart, coups: coupsJusqua(cur) })); } catch { return; }
    if (cle !== cleLivre()) return;  // on a changé de position entre-temps
  }
  const coups = livreCache.get(cle).coups;
  if (!coups.length) { box.innerHTML = '<p class="petit">Fin de la théorie connue pour cette ligne.</p>'; return; }
  // les 3 plus étudiés ; les autres (jusqu'à 8) derrière « +n »
  const vus = livreTout ? coups.slice(0, 8) : coups.slice(0, 3);
  const reste = Math.min(coups.length, 8) - vus.length;
  box.innerHTML = vus.map((c, i) =>
    `<button class="coup-livre" data-i="${i}" title="Coup de théorie : ${echapper(c.lignes)} ligne(s)">
      <b>${echapper(c.san)}</b>${c.nom ? ` <span class="petit">${echapper(c.nom)}</span>` : ''}</button>`).join('')
    + (reste > 0 ? `<button class="lien" id="b-livre-tout" title="Voir les autres coups de théorie">+${reste}</button>` : '');
  if (reste > 0) $('b-livre-tout').onclick = () => { livreTout = true; afficherLivre(); };
  box.querySelectorAll('.coup-livre').forEach((b) => {
    b.onclick = () => {
      if (entrainement && etatCourant().trait !== entrainement.couleur) return;
      jouerUci(coups[+b.dataset.i].uci);
    };
  });
}

// « Défense sicilienne : variante Najdorf » -> « Variante Najdorf » (le nom de la famille est déjà affiché)
function sousNom(nom) {
  const s = nom.split(' : ').slice(1).join(' : ') || nom;
  return s.charAt(0).toUpperCase() + s.slice(1);
}

// Entraînement sur une ligne : l'adversaire joue la théorie (la ligne choisie tant qu'on y est).
async function entrainerLigne(nom, coups, couleur) {
  orientation = couleur === 'noirs' ? 'black' : 'white';
  await charger(null, `Entraînement : ${nom}`);
  entrainement = { couleur, ligne: coups, nom, horsLigne: false };
  livreVoir = false;
  vue('libre');
  afficher();
  toast(`À toi : joue la ${nom} avec les ${couleur}. L'adversaire répond avec la théorie.`, true);
  reponseAdverse();
}

// Poser l'ouverture sur l'échiquier (sans adversaire) : on part de sa position, du côté de qui la joue.
function voirLigne(nom, coups, couleur) {
  orientation = couleur === 'noirs' ? 'black' : 'white';
  vue('libre');
  charger(null, `Ouverture : ${nom}`, coups);
}

// ---------------------------------------------------------------------------- Onglet Ouvertures
// Catalogue façon vitrine : bannière « à travailler », tes ouvertures, puis attaques et défenses en jaquettes
// (la position de l'ouverture). Une carte ouvre sa fiche : coups, variantes, tes chiffres, entraînement.
let catalogueOuv = null;
let ficheOuv = null;           // la fiche ouverte (carte du serveur)
let filtreOuv = 'tout';
const PIECE_NOM = { p: 'pawn', n: 'knight', b: 'bishop', r: 'rook', q: 'queen', k: 'king' };

function miniPlateau(position, couleur, dernier, cases = []) {
  const noir = couleur === 'noirs';
  const place = (col, rang) => {  // col 0 = a, rang 0 = 8e rangée
    const x = noir ? 7 - col : col, y = noir ? 7 - rang : rang;
    return `transform:translate(${x * 100}%,${y * 100}%)`;
  };
  const surCase = (c) => place(c.charCodeAt(0) - 97, 8 - +c[1]);
  let h = '';
  if (dernier) {
    for (const c of [dernier.slice(0, 2), dernier.slice(2, 4)]) h += `<i class="mini-dernier" style="${surCase(c)}"></i>`;
  }
  // cases dont parle le fait affiché (présentation d'une ouverture)
  for (const c of cases) h += `<i class="mini-fait" style="${surCase(c)}"></i>`;
  position.split('/').forEach((r, rang) => {
    let col = 0;
    for (const ch of r) {
      if (/\d/.test(ch)) { col += +ch; continue; }
      h += `<piece class="${PIECE_NOM[ch.toLowerCase()]} ${ch === ch.toUpperCase() ? 'white' : 'black'}" style="${place(col, rang)}"></piece>`;
      col += 1;
    }
  });
  return `<div class="cg-wrap mini-plateau">${h}</div>`;
}

const sansAccents = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const campMots = (c) => (c === 'noirs' ? 'avec les Noirs' : 'avec les Blancs');

function carteOuv(o, i, liste) {
  // tes ouvertures : le camp que tu avais (tu peux avoir eu les Blancs contre une « défense »)
  const tag = liste === 'miennes'
    ? `<span class="ouv-tag ${o.camp === 'blancs' ? 'blancs' : 'noirs'}">AVEC LES ${o.camp === 'blancs' ? 'BLANCS' : 'NOIRS'}</span>`
    : o.categorie === 'attaque' ? '<span class="ouv-tag attaque">ATTAQUE</span>' : '<span class="ouv-tag defense">DÉFENSE</span>';
  const moi = o.moi ? `<span class="ouv-moi" title="Tes parties importées">👤 ${o.moi.parties} partie${pl(o.moi.parties)} · ${o.moi.score} %</span>` : '';
  return `<button class="ouv-carte" data-liste="${liste}" data-i="${i}" data-nom="${echapper(sansAccents(`${o.nom} ${o.famille} ${o.famille_en} ${tr(o.nom)}`))}">
    ${miniPlateau(o.position, o.camp, o.dernier)}<span class="ouv-voile"></span>${tag}${moi}
    <span class="ouv-pied"><b>${echapper(o.nom)}</b><span>${o.lignes} ligne${pl(o.lignes)} de théorie${o.eco ? ` · ${o.eco}` : ''}</span></span>
  </button>`;
}

async function chargerCatalogue() {
  try {
    catalogueOuv = await api('/api/ouvertures/catalogue');
  } catch (e) {
    $('ouv-message').hidden = false;
    $('ouv-message').textContent = e.message;
    $('ouv-catalogue').hidden = true;
    return;
  }
  $('ouv-message').hidden = true;
  $('ouv-catalogue').hidden = !!ficheOuv;
  const c = catalogueOuv;
  const listes = {
    miennes: c.miennes,
    attaque: c.ouvertures.filter((o) => o.categorie === 'attaque'),
    e4: c.ouvertures.filter((o) => o.groupe === 'Contre 1.e4'),
    d4: c.ouvertures.filter((o) => o.groupe === 'Contre 1.d4'),
    autres: c.ouvertures.filter((o) => o.groupe === 'Contre les autres coups'),
  };
  c.listes = listes;
  $('ouv-bloc-miennes').hidden = !listes.miennes.length;
  $('ouv-miennes').innerHTML = listes.miennes.slice(0, 4).map((o, i) => carteOuv(o, i, 'miennes')).join('');
  $('ouv-attaque').innerHTML = listes.attaque.map((o, i) => carteOuv(o, i, 'attaque')).join('');
  $('ouv-defense-e4').innerHTML = listes.e4.map((o, i) => carteOuv(o, i, 'e4')).join('');
  $('ouv-defense-d4').innerHTML = listes.d4.map((o, i) => carteOuv(o, i, 'd4')).join('');
  $('ouv-defense-autres').innerHTML = listes.autres.map((o, i) => carteOuv(o, i, 'autres')).join('');
  document.querySelectorAll('#ouv-catalogue .ouv-carte').forEach((b) => {
    b.onclick = () => ouvrirFiche(listes[b.dataset.liste][+b.dataset.i]);
  });
  afficherBanniere();
  filtrerCatalogue();
  if (!ficheOuv) afficherAriane();
}

function afficherBanniere() {
  const c = catalogueOuv;
  const box = $('ouv-priorite');
  // ta priorité (fautes d'ouverture qui reviennent, sinon ton plus mauvais score) ; sans parties : l'ouverture du jour
  let o = c.priorite, titre, sous, pastille;
  if (o) {
    pastille = 'PRIORITÉ';
    titre = `À travailler : ${o.nom}`;
    sous = `${campMots(o.camp)} · ${o.moi.fautes_total ? `${o.moi.fautes_total} faute(s) d'ouverture dans tes parties · ` : ''}score ${o.moi.score} %`;
  } else {
    const jour = Math.floor(Date.now() / 86400000);
    o = c.ouvertures[jour % c.ouvertures.length];
    pastille = 'DU JOUR';
    titre = `Ouverture du jour : ${o.nom}`;
    sous = `${campMots(o.camp)} · ${o.san}`;
  }
  box.hidden = false;
  box.innerHTML = `${miniPlateau(o.position, o.camp, o.dernier)}
    <div class="ouv-banniere-texte"><b>${echapper(titre)}</b><span class="ouv-pastille">${pastille}</span>
      <span class="petit">${echapper(sous)}</span></div>
    <button class="ouv-go">🎯 S'entraîner →</button>`;
  box.querySelector('.ouv-go').onclick = (ev) => { ev.stopPropagation(); entrainerLigne(o.nom, o.coups, o.camp); };
  box.onclick = () => ouvrirFiche(o);
}

function filtrerCatalogue() {
  if (!catalogueOuv) return;
  const q = sansAccents($('ouv-recherche').value.trim());
  let n = 0;
  document.querySelectorAll('#ouv-catalogue .ouv-bloc[data-bloc]').forEach((bloc) => {
    const garde = filtreOuv === 'tout' || bloc.dataset.bloc === filtreOuv;
    let vus = 0;
    bloc.querySelectorAll('.ouv-carte').forEach((b) => {
      const ok = garde && (!q || b.dataset.nom.includes(q));
      b.hidden = !ok;
      vus += ok;
    });
    bloc.hidden = !vus;
    n += vus;
  });
  // en cherchant : les tiennes et la bannière s'effacent (tout le livre est déjà dans les cartes)
  $('ouv-priorite').hidden = !!q || filtreOuv !== 'tout';
  $('ouv-bloc-miennes').hidden = !!q || filtreOuv !== 'tout' || !catalogueOuv.miennes.length;
  $('ouv-compte').textContent = q ? `${n} ouverture${pl(n)} trouvée${pl(n)}`
    : `${n} ouvertures disponibles`;
}

function afficherAriane() {
  const a = $('ouv-ariane');
  a.innerHTML = ficheOuv
    ? `<button class="lien" id="ouv-retour">Ouvertures</button> › <span>${echapper(ficheOuv.nom)}</span>`
    : '<span>Niran Échecs</span> › <span>Ouvertures</span>';
  if (ficheOuv) $('ouv-retour').onclick = fermerFiche;
  $('ouv-titre').textContent = ficheOuv ? ficheOuv.nom : 'Ouvertures';
  $('ouv-compte').hidden = !!ficheOuv;
  $('ouv-filtres').hidden = !!ficheOuv;
  $('ouv-recherche').hidden = !!ficheOuv;
}

async function ouvrirFamille(famille_en, camp) {
  vue('ouvertures');
  try {
    ouvrirFiche(await api(`/api/ouvertures/fiche?famille=${encodeURIComponent(famille_en)}&camp=${camp}`));
  } catch (e) { toast(e.message); }
}

function ouvrirFiche(o) {
  ficheOuv = o;
  $('ouv-catalogue').hidden = true;
  const box = $('ouv-fiche');
  box.hidden = false;
  const autre = o.camp === 'noirs' ? 'blancs' : 'noirs';
  const moi = o.moi ? `<div class="ouv-stats">
      <div><b>${o.moi.parties}</b><span>partie${pl(o.moi.parties)}</span></div>
      <div><b>${o.moi.score} %</b><span>score</span></div>
      <div><b>${o.moi.precision !== null ? `${Math.round(o.moi.precision)} %` : '—'}</b><span>précision (12 coups)</span></div>
      <div><b>${o.moi.fautes_total}</b><span>faute${pl(o.moi.fautes_total)} d'ouverture</span></div>
    </div>` : '<p class="petit">Tu ne l\'as pas encore jouée dans tes parties importées.</p>';
  box.innerHTML = `<div class="ouv-lecteur">
      <div class="ouv-fiche-plateau" id="ouv-fiche-plateau">${miniPlateau(o.position, o.camp, o.dernier)}</div>
      <div class="ouv-commandes">
        <button data-pas="debut" title="Position de départ (Début)">⏮</button>
        <button data-pas="prec" title="Coup précédent (←)">◀</button>
        <button data-pas="lecture" id="ouv-lecture" title="Lecture / pause (Espace)">⏸</button>
        <button data-pas="suiv" title="Coup suivant (→)">▶</button>
        <button data-pas="fin" title="Dernier coup (Fin)">⏭</button>
        <span class="ouv-avance" id="ouv-avance"></span>
      </div>
      <div class="ouv-legende" id="ouv-legende"><p class="petit chargement">Préparation de la présentation…</p></div>
    </div>
    <div class="ouv-fiche-infos">
      <div class="ouv-badges"><span class="ouv-tag ${o.camp}">AVEC LES ${o.camp === 'blancs' ? 'BLANCS' : 'NOIRS'}</span>
        ${o.eco ? `<span class="ouv-tag">${o.eco}</span>` : ''}<span class="ouv-tag">${o.lignes} lignes de théorie</span></div>
      <p class="ouv-presente" id="ouv-presente"></p>
      <div class="ouv-coups" id="ouv-coups">${echapper(o.san)}</div>
      <div class="ouv-idee" id="ouv-idee" hidden></div>
      <div class="ouv-actions">
        <button class="ouv-go" id="ouv-entr">🎯 S'entraîner ${campMots(o.camp)}</button>
        <button id="ouv-voir">♟ Voir sur l'échiquier</button>
        <button class="lien" id="ouv-autre" title="La même ouverture, de l'autre côté">↔ ${campMots(autre)}</button>
      </div>
      <p class="petit">L'adversaire joue la théorie ; Stockfish juge tes coups et Niran les explique. Tu sais tout de
        suite quand tu sors de la théorie.</p>
      <h3>👤 Toi dans cette ouverture</h3>${moi}
      <div id="ouv-bloc-variantes"></div>
    </div>`;
  remplirVariantes(o);
  $('ouv-entr').onclick = () => entrainerLigne(o.nom, o.coups, o.camp);
  $('ouv-voir').onclick = () => voirLigne(o.nom, o.coups, o.camp);
  $('ouv-autre').onclick = () => ouvrirFiche({ ...o, camp: autre, categorie: autre === 'blancs' ? 'attaque' : 'defense', moi: null });
  box.querySelectorAll('[data-pas]').forEach((b) => { b.onclick = () => pasLecteur(b.dataset.pas); });
  afficherAriane();
  window.scrollTo({ top: 0 });
  presenter(o.nom, o.coups, o.famille_en);
}

// Les variantes de la fiche : quelques-unes d'abord, puis toutes (« Voir les N variantes ») : tout le livre y est
function remplirVariantes(o, toutes) {
  const bloc = $('ouv-bloc-variantes');
  const vs = toutes || o.variantes;
  if (!vs.length) { bloc.innerHTML = ''; return; }
  const reste = (o.variantes_total || vs.length) - vs.length;
  bloc.innerHTML = `<h3>${toutes ? `Toutes les variantes (${vs.length})` : 'Variantes principales'}</h3>
    <ul class="ouv-variantes">${vs.map((v, i) => `<li data-i="${i}">
      <div><b>${echapper(sousNom(v.nom))}</b><span class="petit">${echapper(v.san)}</span></div>
      <span class="petit">${v.lignes} ligne${pl(v.lignes)}</span>
      <button class="lien" data-presenter="${i}" title="Présenter cette variante coup par coup">▶ Présenter</button>
      <button class="lien" data-voir="${i}" title="Poser cette variante sur l'échiquier">♟ Voir</button>
      <button class="ouv-mini-go" data-entr="${i}">🎯 S'entraîner</button></li>`).join('')}</ul>
    ${reste > 0 ? `<button class="lien" id="ouv-toutes">📚 Voir les ${o.variantes_total} variantes</button>` : ''}`;
  bloc.querySelectorAll('[data-presenter]').forEach((b) => {
    const v = vs[+b.dataset.presenter];
    b.onclick = () => { presenter(v.nom, v.coups); window.scrollTo({ top: 0, behavior: 'smooth' }); };
  });
  bloc.querySelectorAll('[data-voir]').forEach((b) => { const v = vs[+b.dataset.voir]; b.onclick = () => voirLigne(v.nom, v.coups, o.camp); });
  bloc.querySelectorAll('[data-entr]').forEach((b) => { const v = vs[+b.dataset.entr]; b.onclick = () => entrainerLigne(v.nom, v.coups, o.camp); });
  if (reste > 0) {
    $('ouv-toutes').onclick = async () => {
      try {
        const r = await api('/api/ouvertures/variantes', { coups: o.coups, camp: o.camp });
        if (ficheOuv === o) remplirVariantes(o, r.variantes);
      } catch (e) { toast(e.message); }
    };
  }
}

// ---------------------------------------------------------------------------- Présentation coup par coup
// L'ouverture se rejoue toute seule sur la jaquette ; sous l'échiquier, le coup et ce qu'il apporte (faits de
// python-chess, cases entourées) ; à droite, la liste des coups (cliquable) et l'idée de l'ouverture.
const DEPART_PLATEAU = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR';
const PAS_LECTURE = 2200;      // ms entre deux coups
let lecteur = null;            // {nom, etapes, i (0 = départ), timer}
let presentationId = 0;

async function presenter(nom, coups, famille_en) {
  arreterLecture();
  const id = ++presentationId;
  let r;
  try {
    r = await api('/api/ouvertures/presentation', { coups, famille_en: famille_en || (ficheOuv && ficheOuv.famille_en) });
  } catch (e) {
    if (id === presentationId) $('ouv-legende').innerHTML = `<p class="note">${echapper(e.message)}</p>`;
    return;
  }
  if (id !== presentationId || !ficheOuv) return;  // une autre présentation a été demandée entre-temps
  lecteur = { nom, etapes: r.coups, i: 0, timer: null };
  $('ouv-presente').textContent = nom === ficheOuv.nom ? 'Présentation' : `Présentation : ${sousNom(nom)}`;
  $('ouv-coups').innerHTML = r.coups.map((e, k) => `${e.joueur === 'blancs' ? `<span class="num">${e.numero}</span>` : ''}`
    + `<button class="ouv-coup" data-k="${k + 1}">${echapper(e.san)}</button>`).join('');
  $('ouv-coups').querySelectorAll('.ouv-coup').forEach((b) => { b.onclick = () => { arreterLecture(); allerEtape(+b.dataset.k); }; });
  const idee = $('ouv-idee');
  idee.hidden = !r.idees;
  if (r.idees) {
    idee.innerHTML = `<b>💡 L'idée</b><p>${echapper(r.idees.texte)}</p>
      <button class="lien" id="ouv-idee-lire">📚 Lire la fiche « ${echapper(r.idees.titre)} »</button>`;
    $('ouv-idee-lire').onclick = () => { vue('progres'); lireFiche(r.idees.id); };
  }
  allerEtape(0);
  lancerLecture();
}

function allerEtape(i) {
  if (!lecteur || !ficheOuv) return;
  const n = lecteur.etapes.length;
  lecteur.i = Math.max(0, Math.min(n, i));
  const e = lecteur.i ? lecteur.etapes[lecteur.i - 1] : null;
  const cases = e ? [...new Set(e.faits.flatMap((f) => f.cases))] : [];
  $('ouv-fiche-plateau').innerHTML = miniPlateau(e ? e.position : DEPART_PLATEAU, ficheOuv.camp, e && e.uci, cases);
  $('ouv-avance').textContent = `${lecteur.i} / ${n}`;
  $('ouv-coups').querySelectorAll('.ouv-coup').forEach((b) => b.classList.toggle('actuel', +b.dataset.k === lecteur.i));
  const leg = $('ouv-legende');
  if (!e) {
    leg.innerHTML = `<p class="ouv-legende-coup">Position de départ</p><p class="petit">${n} coup${pl(n)} à voir :
      ${echapper(lecteur.nom)}.</p>`;
    return;
  }
  const qui = e.joueur === 'blancs' ? 'Les Blancs' : 'Les Noirs';
  leg.innerHTML = `<p class="ouv-legende-coup"><span class="pion ${e.joueur}"></span>${e.numero} ${echapper(e.san)}
      <span class="petit">${qui} jouent</span></p>
    ${e.nom ? `<p class="ouv-legende-nom">📖 ${echapper(e.nom)}${e.eco ? ` <span class="petit">${e.eco}</span>` : ''}</p>` : ''}
    <ul>${e.faits.map((f) => `<li>${ICONE[f.effet] || '•'} ${echapper(f.texte)}</li>`).join('')
      || '<li>➖ Un coup de mise en place : il prépare la suite.</li>'}</ul>`;
}

function lancerLecture() {
  if (!lecteur) return;
  if (lecteur.i >= lecteur.etapes.length) allerEtape(0);  // relancer depuis le début
  clearInterval(lecteur.timer);
  lecteur.timer = setInterval(() => {
    if (!lecteur || $('vue-ouvertures').hidden) { arreterLecture(); return; }
    allerEtape(lecteur.i + 1);
    if (lecteur.i >= lecteur.etapes.length) arreterLecture();
  }, PAS_LECTURE);
  $('ouv-lecture').textContent = '⏸';
}

function arreterLecture() {
  if (lecteur) { clearInterval(lecteur.timer); lecteur.timer = null; }
  if ($('ouv-lecture')) $('ouv-lecture').textContent = '⏵';
}

function pasLecteur(pas) {
  if (!lecteur) return;
  if (pas === 'lecture') { if (lecteur.timer) arreterLecture(); else lancerLecture(); return; }
  arreterLecture();
  allerEtape({ debut: 0, prec: lecteur.i - 1, suiv: lecteur.i + 1, fin: lecteur.etapes.length }[pas]);
}

function fermerFiche() {
  arreterLecture();
  lecteur = null;
  presentationId += 1;
  ficheOuv = null;
  $('ouv-fiche').hidden = true;
  $('ouv-catalogue').hidden = false;
  afficherAriane();
  filtrerCatalogue();
}

// Après TON coup en entraînement : on dit si tu restes dans la théorie, puis l'adversaire répond.
function suiteEntrainement(item, etatAvant) {
  livreVoir = false;
  const dansLeLivre = etatAvant.ouverture ? etatAvant.ouverture.theorie : (historique.length === 1 && !fenDepart);
  if (!item.theorie && dansLeLivre) {
    finEntrainement(`Tu sors de la théorie avec ${item.san} : Stockfish juge ton coup (est-il quand même bon ?).`);
    return;
  }
  const n = historique.length;
  const l = entrainement.ligne;
  if (!entrainement.horsLigne && n <= l.length && historique.slice(0, n).some((h, k) => h.uci !== l[k])) {
    entrainement.horsLigne = true;
    toast(`${item.san} : ce n'est pas la ligne choisie, mais c'est de la théorie. On continue.`, true);
  }
  reponseAdverse();
}

async function reponseAdverse() {
  if (!entrainement || cur !== historique.length) return;
  const e = etatCourant();
  if (e.fin || e.trait === entrainement.couleur) return;
  let r;
  try {
    r = await api('/api/livre/coup', { fen_depart: fenDepart, coups: coupsJusqua(cur), ligne: entrainement.ligne });
  } catch (err) { toast(err.message); return; }
  if (!r.uci) { finEntrainement('Fin de la théorie connue : bravo, tu as joué toute la ligne ! Continue librement ou recommence.'); return; }
  await new Promise((res) => setTimeout(res, 450));  // le temps de voir ton coup
  if (!entrainement || cur !== historique.length) return;  // tu es revenu en arrière entre-temps
  await jouerUci(r.uci, 'livre');
}

function finEntrainement(message) {
  entrainement = null;
  toast(message, true);
  afficher();
}

// ---------------------------------------------------------------------------- Mon répertoire
async function chargerRepertoire() {
  let r;
  try { r = await api('/api/repertoire'); } catch { return; }
  for (const couleur of ['blancs', 'noirs']) {
    const box = $(`repertoire-${couleur}`);
    const fams = r[couleur];
    if (!fams.length) { box.innerHTML = '<p class="vide">Aucune partie.</p>'; continue; }
    box.innerHTML = fams.map((g, gi) => {
      const prec = g.precision !== null ? ` · précision ${Math.round(g.precision)} %` : '';
      const lignes = g.lignes.length ? `<div class="petit">${g.lignes.map((l) =>
        `${echapper(sousNom(l.nom))} (${l.parties})`).join(' · ')}</div>` : '';
      const sortie = g.sortie_mediane ? `<div class="petit">Sortie de la théorie vers le coup ${g.sortie_mediane}`
        + ` (par toi ${g.sorties_moi}/${g.sorties})</div>` : '';
      const fautes = g.fautes.map((f, fi) => `<button class="faute ${f.verdict}" data-c="${couleur}" data-g="${gi}" data-f="${fi}"
        title="${echapper(f.libelle)} : meilleur ${echapper(f.meilleur)}${f.theorie ? ' (coup pourtant joué en théorie)' : ''}">
        ${echapper(f.coup)}${SYMBOLE[f.verdict] || ''}${f.fois > 1 ? ` <b>${f.fois}×</b>` : ''}</button>`).join('');
      const entr = g.etiquette ? `<button class="lien" data-entrainer="${echapper(g.famille_en)}" data-couleur="${couleur}">🎯 S'entraîner</button>` : '';
      return `<div class="rep-famille"><div class="rep-tete"><b>${echapper(g.famille)}</b>
        <span class="petit">${g.parties} partie(s) · ${g.score} %${prec}</span>${entr}</div>${lignes}${sortie}
        ${fautes ? `<div class="rep-fautes"><span class="petit">Fautes d'ouverture :</span>${fautes}</div>` : ''}</div>`;
    }).join('');
    box.querySelectorAll('.faute').forEach((b) => {
      const f = r[b.dataset.c][+b.dataset.g].fautes[+b.dataset.f];
      b.onclick = () => ouvrirPartie(f.partie, f.ply);
    });
    box.querySelectorAll('[data-entrainer]').forEach((b) => {
      b.onclick = () => ouvrirFamille(b.dataset.entrainer, b.dataset.couleur);
    });
  }
}

// ---------------------------------------------------------------------------- Exercices et finales (sur l'échiquier)
// mode = {type: 'exercice', liste, i, x, repondu, indice, coup} ou {type: 'finale', f, fini, message}
// ou {type: 'maia', niveau, couleur, coach: 'direct'|'fin', fini, message}
let mode = null;

// partie contre Maia, coaching à la fin : rien n'est montré (verdict, faits, éval, flèches, livre) avant la fin
const masque = () => !!(mode && mode.type === 'maia' && mode.coach === 'fin' && !mode.fini);

function afficherMode() {
  const box = $('mode');
  box.hidden = !mode;
  if (!mode) return;
  const act = $('mode-actions');
  act.innerHTML = '';
  const bouton = (txt, fn) => { const b = document.createElement('button'); b.textContent = txt; b.onclick = fn; act.appendChild(b); };
  if (mode.type === 'exercice') {
    const x = mode.x;
    $('mode-titre').textContent = `🧩 Exercice ${mode.i + 1} / ${mode.liste.length}`;
    const source = x.partie ? `ta partie du ${new Date(x.date).toLocaleDateString(locale)}` : 'l\'échiquier libre';
    let t = `Tiré de ${source} : tu avais joué ${x.coup_joue} (${x.verdict}). Trouve le meilleur coup pour les ${x.trait}.`;
    if (mode.indice) t += ` 💡 ${mode.indice}`;
    if (mode.repondu && mode.repondu.attente) t = 'Stockfish vérifie ta réponse…';
    else if (mode.repondu) {
      const r = mode.repondu;
      t = r.reussi ? `✅ Réussi ! ${r.solution_uci === mode.coup ? '' : `(Stockfish proposait ${r.solution} ; le tien est presque aussi bon.) `}`
        + `Prochaine révision dans ${r.jours} jour(s).`
        : `❌ Pas tout à fait : la solution était ${r.solution}. Cet exercice reviendra demain.`;
    }
    $('mode-texte').textContent = t;
    if (!mode.repondu && !mode.indice) bouton('💡 Indice', montrerIndiceExercice);
    if (!mode.repondu) bouton('Passer', exerciceSuivant);
    else if (!mode.repondu.attente) bouton(mode.i + 1 < mode.liste.length ? 'Exercice suivant ▶' : 'Terminer', exerciceSuivant);
  } else if (mode.type === 'maia') {
    $('mode-titre').textContent = `♟ Partie contre Maia ${mode.niveau}`;
    $('mode-texte').textContent = mode.fini ? `${mode.message} ${bilanMaia()}`
      : `Tu as les ${mode.couleur}. ${mode.coach === 'fin' ? 'Sans aide pendant la partie : le coaching viendra à la fin.'
        : 'Chaque coup est jugé par Stockfish et expliqué par Niran.'}`;
    if (!mode.fini) bouton('🏳 Abandonner', () => finMaia('Tu abandonnes : Maia gagne.'));
    bouton('↺ Nouvelle partie', () => commencerMaia(mode.niveau, mode.choixCouleur, mode.coach));
  } else {
    $('mode-titre').textContent = `♚ Finale : ${mode.f.titre}`;
    $('mode-texte').textContent = mode.message || `Objectif : ${mode.f.objectif === 'gagner' ? 'gagner' : 'faire nulle'} `
      + `avec les ${mode.f.camp}. ${mode.f.methode}`;
    bouton('↺ Recommencer', () => commencerFinale(mode.f));
  }
}

async function commencerExercices(motif) {
  let r;
  try { r = await api(`/api/exercices${motif ? `?motif=${encodeURIComponent(motif)}` : ''}`); } catch (e) { toast(e.message); return; }
  if (!r.exercices.length) { toast('Aucun exercice à revoir aujourd\'hui. Tes prochaines fautes en créeront.', true); return; }
  vue('libre');
  await ouvrirExercice(r.exercices, 0);
}

async function ouvrirExercice(liste, i) {
  const x = liste[i];
  orientation = x.trait === 'noirs' ? 'black' : 'white';
  await charger(x.fen, `Exercice ${i + 1} / ${liste.length}`);
  mode = { type: 'exercice', liste, i, x, repondu: null, indice: '', coup: null };
  afficher();
}

function exerciceSuivant() {
  if (!mode || mode.type !== 'exercice') return;
  if (mode.i + 1 < mode.liste.length) ouvrirExercice(mode.liste, mode.i + 1);
  else { toast('Exercices terminés !', true); mode = null; vue('progres'); }
}

async function montrerIndiceExercice() {
  try { mode.indice = (await api(`/api/exercices/indice?fen=${encodeURIComponent(mode.x.fen)}`)).indice; } catch (e) { toast(e.message); }
  afficherMode();
}

async function repondreExercice(item) {
  const m = mode;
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
  if (historique.includes(item)) afficher();
  if (!item.verdict.erreur && $('auto-niran').checked && item === itemVu()) expliquer(item, 'coup');
}

async function commencerFinale(f) {
  orientation = f.camp === 'noirs' ? 'black' : 'white';
  vue('libre');
  await charger(f.fen, `Finale : ${f.titre}`);
  mode = { type: 'finale', f, fini: false, message: '' };
  afficher();
}

async function reponseFinale() {
  const m = mode;
  let r;
  try { r = await api('/api/finales/coup', { id: m.f.id, coups: coupsJusqua(cur) }); } catch (e) { toast(e.message); return; }
  if (mode !== m) return;
  if (r.uci) {
    await new Promise((res) => setTimeout(res, 350));
    if (mode !== m || cur !== historique.length) return;
    await jouerUci(r.uci, 'stockfish');
  }
  if (r.fini) {
    m.fini = true;
    m.message = (r.reussi ? '🏆 ' : '❌ ') + r.message;
    toast(r.message, true);
    afficher();
  }
}

// ---------------------------------------------------------------------------- Jouer contre Maia
// Maia joue comme un humain du niveau choisi ; Stockfish reste le juge de TES coups (les siens ne sont pas jugés).
async function chargerMaia() {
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

async function commencerMaia(niveau, choixCouleur, coach) {
  const couleur = choixCouleur === 'hasard' ? (Math.random() < 0.5 ? 'blancs' : 'noirs') : choixCouleur;
  orientation = couleur === 'noirs' ? 'black' : 'white';
  vue('libre');
  await charger(null, `Partie contre Maia ${niveau}`);
  mode = { type: 'maia', niveau, couleur, choixCouleur, coach, fini: false, message: '' };
  afficher();
  toast(`Partie contre Maia ${niveau} : tu as les ${couleur}.`, true);
  reponseMaia();
}

// Après ton coup (ou au début si tu as les Noirs) : fin de partie ? sinon, Maia répond.
async function reponseMaia() {
  const m = mode;
  if (!m || m.type !== 'maia' || m.fini || cur !== historique.length) return;
  const e = etatCourant();
  if (e.fin) { finMaia(resultatMaia(e)); return; }
  if (e.trait === m.couleur) return;
  let r;
  try { r = await api('/api/maia/coup', { fen_depart: fenDepart, coups: coupsJusqua(cur), niveau: m.niveau }); }
  catch (err) { toast(err.message); return; }
  await new Promise((res) => setTimeout(res, 400));  // le temps de voir ton coup
  if (mode !== m || m.fini || cur !== historique.length || !r.uci) return;  // revenu en arrière entre-temps
  await jouerUci(r.uci, 'maia');
  const e2 = etatCourant();
  if (mode === m && e2.fin) finMaia(resultatMaia(e2));
}

function resultatMaia(e) {
  if (!e.fin.startsWith('Échec et mat')) return `${e.fin}`;
  return e.trait === mode.couleur ? `Échec et mat : Maia gagne.` : `Échec et mat : tu gagnes ! 🏆`;
}

function finMaia(message) {
  if (!mode || mode.type !== 'maia') return;
  mode.fini = true;
  mode.message = message;
  toast(message, true);
  afficher();  // coaching à la fin : verdicts, symboles, flèches et évaluation apparaissent maintenant
}

// Tes fautes de la partie (verdicts de Stockfish déjà calculés pendant la partie)
function bilanMaia() {
  const miens = historique.filter((h) => !h.adverse);
  if (miens.some((h) => h.verdict === 'attente')) return 'Stockfish termine de juger tes coups…';
  const n = (v) => miens.filter((h) => h.verdict && h.verdict.verdict === v).length;
  const parts = [[n('gaffe'), 'gaffe(s)'], [n('erreur'), 'erreur(s)'], [n('imprecision'), 'imprécision(s)']]
    .filter(([k]) => k).map(([k, t]) => `${k} ${t}`);
  return (parts.length ? `Tes coups : ${parts.join(', ')}.` : 'Aucune faute de ta part selon Stockfish !')
    + ' Clique sur un coup de la liste pour voir son verdict et l\'explication de Niran.';
}

// ---------------------------------------------------------------------------- Profil (compte Chess.com)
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

async function chargerCompte(url = '/api/compte', corps) {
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

async function chercherCompte(ev) {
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
// ---------------------------------------------------------------------------- Progresser
const PHASE_NOM ={ ouverture: 'Ouverture', milieu: 'Milieu de partie', finale: 'Finale' };
let progres = null;

async function chargerProgres() {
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
    else { filtreOuv = a.couleur === 'noirs' ? 'defense' : 'attaque'; vue('ouvertures'); toast('Choisis une ouverture à travailler.', true); }
  } else if (a.type === 'partie') ouvrirPartie(a.id);
  else if (a.type === 'parties') vue('parties');
  else if (a.type === 'fiche') lireFiche(a.id);
  else if (a.type === 'profil') document.querySelector('.profil').scrollIntoView({ behavior: 'smooth' });
  else if (a.type === 'jouer') toast('Joue sur Chess.com (coach fermé pendant la partie : fair-play), puis importe tes parties dans « Mes parties ».', true);
}

async function lireFiche(id) {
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

async function envoyerQuestion(ev) {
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
  if ($('question-position').checked && etatInitial) corps.fen = etatCourant().fen;
  try {
    const r = await api('/api/discussion', corps);
    Object.assign(rep, { attente: false, texte: r.reponse, fiches: r.fiches, note: r.note || '' });
  } catch (e) {
    Object.assign(rep, { attente: false, texte: e.message });
  }
  afficherFil();
}

// ---------------------------------------------------------------------------- Mes parties
const SITE = { chesscom: 'Chess.com' };
let listeParties = [];
let etatParties = null;
let dernierTermine = null;

function vue(nom) {
  for (const v of ['libre', 'ouvertures', 'parties', 'progres', 'profil']) {
    $(`vue-${v}`).hidden = nom !== v;
    $(`o-${v}`).classList.toggle('actif', nom === v);
  }
  if (nom === 'ouvertures') {
    document.querySelectorAll('#ouv-filtres button').forEach((b) => b.classList.toggle('actif', b.dataset.filtre === filtreOuv));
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

async function importer(source) {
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
async function suivreParties() {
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
  if (partie && !partie.bilan && finies.includes(partie.infos.id) && historique.every((h) => h.dePartie)) {
    ouvrirPartie(partie.infos.id, cur);
  }
}

// Retour sur l'application (après une partie sur Chess.com) : le suivi regarde tout de suite, pas dans 20 s
let dernierRegard = 0;
function regarderMaintenant() {
  if (document.hidden || Date.now() - dernierRegard < 10000) return;
  dernierRegard = Date.now();
  api('/api/parties/regarder', {}).then(() => setTimeout(suivreParties, 3000)).catch(() => {});
}
window.addEventListener('focus', regarderMaintenant);
document.addEventListener('visibilitychange', regarderMaintenant);

function verrouiller(message) {
  document.body.classList.add('verrou');
  $('fairplay').textContent = message.startsWith('🔒') ? message : `🔒 ${message}`;
  $('fairplay').hidden = false;
}

function deverrouiller() {
  if (!document.body.classList.contains('verrou')) return;
  document.body.classList.remove('verrou');
  $('fairplay').hidden = true;
  if (!etatInitial) charger(null, 'Position de départ');
}

async function ouvrirPartie(id, ply) {
  let r;
  try { r = await api(`/api/partie?id=${encodeURIComponent(id)}`); } catch (e) { toast(e.message); return; }
  const items = r.coups.map((c) => ({ ...c, verdict: c.verdict || 'attente', dePartie: true }));
  partie = { infos: r.partie, bilan: r.bilan, items, ouverture: r.ouverture };
  entrainement = null;
  mode = null;
  fenDepart = r.partie.fen_depart;
  etatInitial = r.etat_initial;
  evalInitiale = r.bilan ? { chances_blancs: r.bilan.courbe[0], lignes: [null] } : null;
  historique = items.slice();
  orientation = r.partie.couleur === 'noirs' ? 'black' : 'white';
  const [, mot] = resultatJoueur(r.partie);
  $('depart').textContent = `Débrief : contre ${r.partie.adversaire} (${mot.toLowerCase()})`;
  if (!r.bilan) {
    try { await api('/api/parties/analyser', { id }); } catch { /* déjà en file */ }
  }
  vue('libre');
  aller(ply !== undefined ? ply : (r.bilan && r.bilan.moments.length ? r.bilan.moments[0].ply : 0));
}

const estDeLaPartie = (item) => !!(partie && item && item.dePartie);

// Coup du débrief : le serveur reprend le verdict de l'analyse enregistrée (Niran explique ce qui est affiché)
function reperePartie(item) {
  if (!estDeLaPartie(item)) return {};
  return { partie: partie.infos.id, ply: partie.items.indexOf(item) };
}

// Le classement des coups de chaque camp (Brillant, Meilleur coup…, Gaffe) : un clic sur un nombre va au coup
// suivant de ce classement.
function afficherClasses(p, diverge) {
  const box = $('debrief-classes');
  const moi = p.couleur, lui = moi === 'blancs' ? 'noirs' : 'blancs';
  const coups = partie.items.map((it, i) => ({ ply: i + 1, couleur: it.verdict && it.verdict.couleur, cl: classe(it.verdict) }));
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
      const suivant = liste.find((x) => x.ply > cur) || liste[0];
      if (diverge) revenirPartie();
      aller(suivant.ply);
    };
  });
}

function afficherDebrief() {
  const box = $('debrief');
  if (!partie) { box.hidden = true; return; }
  box.hidden = false;
  const p = partie.infos;
  const [cls, mot] = resultatJoueur(p);
  $('debrief-titre').textContent = `Débrief — ${mot}`;
  $('debrief-titre').className = `res ${cls}`;
  const elo = (n, e) => `${echapper(n)}${e ? ` (${e})` : ''}`;
  $('debrief-infos').innerHTML = `${elo(p.blancs, p.elo_blancs)} – ${elo(p.noirs, p.elo_noirs)} · ${echapper(p.cadence)}
    ${echapper(p.controle)} · ${echapper(p.fin)} · ${new Date(p.date).toLocaleDateString(locale)}
    ${lienWeb(p.url) ? ` · <a href="${lienWeb(p.url)}" target="_blank" rel="noopener noreferrer">voir sur ${SITE[p.source]}</a>` : ''}`;
  const diverge = historique.length !== partie.items.length || historique.some((h, i) => h !== partie.items[i]);
  $('b-partie-retour').hidden = !diverge;
  const o = partie.ouverture;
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
  const b = partie.bilan;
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
  dessinerCourbe(b.courbe, diverge ? null : cur);
}

function dessinerCourbe(courbe, position) {
  const W = 400, H = 70, n = Math.max(1, courbe.length - 1);
  const x = (i) => (i / n) * W, y = (c) => H - (c / 100) * H;
  const pts = courbe.map((c, i) => `${x(i).toFixed(1)},${y(c).toFixed(1)}`).join(' ');
  let s = `<polygon points="0,${H} ${pts} ${W},${H}" fill="#f2f2f2" opacity=".9"/>`
    + `<line x1="0" y1="${H / 2}" x2="${W}" y2="${H / 2}" stroke="#888" stroke-dasharray="3 3" stroke-width=".6"/>`;
  const items = partie.items;
  items.forEach((it, i) => {
    const v = it.verdict;
    if (v && v.couleur === partie.infos.couleur && ['erreur', 'gaffe'].includes(v.verdict)) {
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

function revenirPartie(afficherAussi = true) {
  if (!partie) return;
  historique = partie.items.slice();
  fenDepart = partie.infos.fen_depart;
  if (afficherAussi) aller(Math.min(cur, historique.length));
}

// ---------------------------------------------------------------------------- Commandes
function aller(n) { cur = Math.max(0, Math.min(historique.length, n)); afficher(); }

$('b-debut').onclick = () => aller(0);
$('b-prec').onclick = () => aller(cur - 1);
$('b-suiv').onclick = () => aller(cur + 1);
$('b-fin').onclick = () => aller(historique.length);
$('b-annuler').onclick = () => {
  let n = cur;
  // contre Maia : on retire sa réponse ET ton dernier coup, pour revenir à TON tour
  if (mode && mode.type === 'maia' && !mode.fini) while (n > 0 && historique[n - 1].adverse) n -= 1;
  n = Math.max(0, n - 1);
  historique = historique.slice(0, n);
  aller(historique.length);
  if (mode && mode.type === 'maia') reponseMaia();  // tu avais les Noirs et tout est annulé : Maia rejoue
};
$('b-retourner').onclick = () => { orientation = orientation === 'white' ? 'black' : 'white'; afficher(); };
$('b-nouvelle').onclick = () => { orientation = 'white'; charger(null, 'Position de départ'); };
$('b-fen').onclick = () => { const f = $('fen').value.trim(); if (f) charger(f, 'Position FEN'); };
$('b-copier').onclick = async () => {
  const fen = etatCourant().fen;
  $('fen').value = fen;
  try { await navigator.clipboard.writeText(fen); toast('FEN copiée.', true); }
  catch { $('fen').select(); toast('FEN mise dans le champ ci-dessus : Ctrl+C pour la copier.', true); }
};
$('niveau').onchange = () => { localStorage.setItem('niveau', niveau()); afficher(); };
$('b-pourquoi').onclick = () => { const item = historique[cur - 1]; if (item) expliquer(item, 'pourquoi'); };
$('auto-niran').onchange = () => {
  localStorage.setItem('autoNiran', $('auto-niran').checked ? '1' : '0');
  if ($('auto-niran').checked) api('/api/niran/reveiller', {}).catch(() => {});
  afficher();
};

// Plein écran : F11 (et Échap pour en sortir). Dans l'application de bureau, c'est la fenêtre Windows qui bascule ;
// dans un navigateur, l'API plein écran de la page.
let pleinEcran = false;
async function basculerPleinEcran(voulu) {
  const api = window.pywebview && window.pywebview.api;
  if (api && api.plein_ecran) { pleinEcran = await api.plein_ecran(voulu === undefined ? null : voulu); return; }
  if (voulu === false || (voulu === undefined && document.fullscreenElement)) {
    if (document.fullscreenElement) await document.exitFullscreen();
  } else if (!document.fullscreenElement) await document.documentElement.requestFullscreen();
}
document.addEventListener('keydown', (ev) => {
  if (ev.key === 'F11') { ev.preventDefault(); basculerPleinEcran().catch(() => {}); return; }
  if (ev.key === 'Escape' && pleinEcran) { basculerPleinEcran(false).catch(() => {}); }
}, true);

document.addEventListener('keydown', (ev) => {
  if (ev.target.matches('input, select, textarea')) return;
  if (!$('vue-ouvertures').hidden) {  // onglet Ouvertures : les touches pilotent la présentation
    const pas = { ArrowLeft: 'prec', ArrowRight: 'suiv', Home: 'debut', End: 'fin', ' ': 'lecture' }[ev.key];
    if (!pas || !lecteur || $('ouv-fiche').hidden) return;
    pasLecteur(pas);
    ev.preventDefault();
    return;
  }
  if (ev.key === 'ArrowLeft') aller(cur - 1);
  else if (ev.key === 'ArrowRight') aller(cur + 1);
  else if (ev.key === 'Home') aller(0);
  else if (ev.key === 'End') aller(historique.length);
  else if (ev.key === 'z' && ev.ctrlKey) $('b-annuler').click();
  else if (ev.key === 'f') $('b-retourner').click();
  else return;
  ev.preventDefault();
});

$('o-libre').onclick = () => vue('libre');
$('o-ouvertures').onclick = () => { if (ficheOuv) fermerFiche(); vue('ouvertures'); };
$('o-parties').onclick = () => vue('parties');
$('o-progres').onclick = () => vue('progres');
$('o-profil').onclick = () => vue('profil');
$('compte-puce').onclick = () => vue('profil');
$('f-connexion').onsubmit = chercherCompte;
$('b-exercices').onclick = () => commencerExercices();
$('f-question').onsubmit = envoyerQuestion;
$('b-fiche-fermer').onclick = () => { $('fiche-lue').hidden = true; };
$('b-mode-fermer').onclick = () => { mode = null; afficher(); };
$('b-import-chesscom').onclick = () => importer('chesscom');
$('pseudo-chesscom').onchange = () => api('/api/reglages', { pseudo_chesscom: $('pseudo-chesscom').value }).catch((e) => toast(e.message));
$('suivi').onchange = () => api('/api/reglages', { suivi: $('suivi').checked }).catch((e) => toast(e.message));
$('b-liste').onclick = () => { charger(null, 'Position de départ'); vue('parties'); };
$('b-partie-retour').onclick = () => revenirPartie();

// Langue : un menu de l'en-tête (code et nom de chaque langue dans sa propre langue, sous-titre dans la langue
// affichée). Le choix est enregistré par le serveur (Niran répond aussi dans cette langue), puis la page se recharge.
(function menuLangue() {
  const bouton = $('langue-bouton'), menu = $('langue-menu');
  const choix = [...menu.querySelectorAll('.langue-choix')];
  // le menu va dans <body> : l'en-tête (défilement horizontal, flou d'arrière-plan) le couperait
  document.body.appendChild(menu);
  let noms = null;
  try { noms = new Intl.DisplayNames([langue], { type: 'language' }); } catch { /* navigateur ancien : pas de sous-titre */ }
  for (const li of choix) {
    const sous = noms ? noms.of(li.dataset.langue) : '';
    li.querySelector('.langue-sous').textContent = li.dataset.langue === langue ? '' : sous.charAt(0).toUpperCase() + sous.slice(1);
  }
  const ouvert = () => !menu.hidden;
  function placer() {
    const r = bouton.getBoundingClientRect();
    menu.style.top = `${r.bottom + 8}px`;
    menu.style.right = `${Math.max(8, document.documentElement.clientWidth - r.right)}px`;
  }
  function ouvrir(focus = choix.findIndex((li) => li.dataset.langue === langue)) {
    placer();
    menu.hidden = false;
    bouton.setAttribute('aria-expanded', 'true');
    choix[Math.max(0, focus)].focus();
  }
  function fermer(rendre = true) {
    if (!ouvert()) return;
    menu.hidden = true;
    bouton.setAttribute('aria-expanded', 'false');
    if (rendre) bouton.focus();
  }
  async function choisir(code) {
    if (code === langue) { fermer(); return; }
    choix.forEach((li) => li.classList.toggle('en-cours', li.dataset.langue === code));
    try { await api('/api/reglages', { langue: code }); } catch (e) { choix.forEach((li) => li.classList.remove('en-cours')); toast(e.message); return; }
    window.location.reload();
  }
  bouton.onclick = () => (ouvert() ? fermer() : ouvrir());
  bouton.onkeydown = (e) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); ouvrir(e.key === 'ArrowUp' ? choix.length - 1 : undefined); }
  };
  menu.onclick = (e) => { const li = e.target.closest('.langue-choix'); if (li) choisir(li.dataset.langue); };
  menu.onkeydown = (e) => {
    const i = choix.indexOf(document.activeElement);
    const aller = (j) => { e.preventDefault(); choix[(j + choix.length) % choix.length].focus(); };
    if (e.key === 'ArrowDown') aller(i + 1);
    else if (e.key === 'ArrowUp') aller(i - 1);
    else if (e.key === 'Home') aller(0);
    else if (e.key === 'End') aller(choix.length - 1);
    else if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); if (i >= 0) choisir(choix[i].dataset.langue); }
    else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); fermer(); }
    else if (e.key === 'Tab') fermer(false);
  };
  document.addEventListener('pointerdown', (e) => { if (ouvert() && !bouton.contains(e.target) && !menu.contains(e.target)) fermer(false); });
  window.addEventListener('resize', () => fermer(false));
  document.addEventListener('scroll', (e) => { if (ouvert() && !menu.contains(e.target)) fermer(false); }, true);
})();

// ---------------------------------------------------------------------------- Composants et mises à jour
// Composants (Stockfish, Niran, Maia, bibliothèque) : proposés au lancement s'il en manque (copie toute neuve chez un
// ami), installés sur un clic. Mise à jour de la copie partagée : proposée au démarrage, jamais imposée.
const taille = (o) => (o >= 1e9 ? `${(o / 1e9).toLocaleString(locale, { maximumFractionDigits: 1 })} Go`
  : `${Math.max(1, Math.round(o / 1e6))} Mo`);
const attendre = (ms) => new Promise((r) => setTimeout(r, ms));

const composantsUi = (() => {
  const fen = $('fenetre-composants');
  let suivi = false;

  function afficher(d) {
    const inst = d.installation || {};
    const enCours = inst.etat === 'en_cours';
    $('composants-liste').replaceChildren(...d.composants.map((c) => {
      const li = document.createElement('li');
      li.className = 'composant' + (c.installe ? ' installe' : '') + (enCours && inst.composant === c.id ? ' en-cours' : '');
      const noms = document.createElement('span');
      noms.className = 'composant-noms';
      noms.innerHTML = '<span class="composant-nom"></span><span class="composant-role"></span>';
      noms.firstChild.textContent = c.nom;
      noms.lastChild.textContent = c.role;
      const e = document.createElement('span');
      e.className = 'composant-etat';
      e.textContent = c.installe ? '✓ Installé' : (enCours && inst.composant === c.id ? 'En cours…' : taille(c.taille));
      li.append(noms, e);
      return li;
    }));
    const manquent = d.composants.filter((c) => !c.installe).map((c) => c.nom);
    $('composants-resume').textContent = enCours ? 'Installation des composants en cours…'
      : d.tout ? '✓ Tous les composants sont installés.' : `À installer : ${manquent.join(', ')}`;
    $('composants-progres').hidden = !enCours;
    if (enCours) {
      const pc = inst.total ? Math.floor((inst.fait * 100) / inst.total) : 0;
      $('composants-barre').style.width = `${pc}%`;
      const nom = (d.composants.find((c) => c.id === inst.composant) || {}).nom || '';
      $('composants-texte').textContent = inst.total ? `${nom} : ${pc} % (${taille(inst.fait)} sur ${taille(inst.total)})`
        : `${nom} : préparation…`;
    }
    $('composants-erreur').hidden = inst.etat !== 'erreur';
    $('composants-erreur').textContent = inst.erreur || '';
    const b = $('b-composants-installer');
    b.hidden = d.tout;
    b.disabled = enCours;
    b.textContent = inst.etat === 'erreur' ? 'Réessayer' : `Installer (${taille(d.manque)})`;
    $('b-composants-plus-tard').textContent = d.tout ? 'Fermer' : enCours ? 'Continuer en arrière-plan' : 'Plus tard';
  }

  async function charger() {
    const d = await api('/api/composants');
    afficher(d);
    return d;
  }

  async function suivre() {
    if (suivi) return;
    suivi = true;
    try {
      for (;;) {
        await attendre(600);
        const d = await charger();
        const etat = d.installation.etat;
        if (etat === 'en_cours') continue;
        if (etat === 'fini') {
          toast(t('Composants installés : Niran Échecs est prêt.'), true);
          fen.close();
          chargerMaia();
        }
        break;
      }
    } catch (e) { toast(e.message); } finally { suivi = false; }
  }

  $('b-composants').onclick = async () => {
    try { await charger(); fen.showModal(); } catch (e) { toast(e.message); }
  };
  $('b-composants-plus-tard').onclick = () => fen.close();
  $('b-composants-installer').onclick = async () => {
    try { afficher(await api('/api/composants', {})); suivre(); } catch (e) { toast(e.message); }
  };
  fen.addEventListener('close', () => {
    sessionStorage.setItem('composantsPlusTard', '1');  // reproposé au prochain lancement seulement
    majUi.verifier();
  });

  // Au lancement : proposés s'il en manque (une installation déjà en cours est suivie)
  async function demarrer() {
    try {
      const d = await charger();
      if (d.installation.etat === 'en_cours') suivre();
      if (!d.tout && !sessionStorage.getItem('composantsPlusTard')) { fen.showModal(); return; }
    } catch { /* le serveur répond plus tard : les réglages le montreront */ }
    majUi.verifier();
  }
  return { demarrer };
})();

const majUi = (() => {
  const fen = $('fenetre-maj');
  let vue = false, encours = false;

  function etape(titre, texte, pc) {
    $('maj-titre').textContent = titre;
    $('maj-progres').hidden = false;
    $('maj-barre').style.width = `${pc}%`;
    $('maj-etat').textContent = texte;
  }

  async function verifier() {
    if (vue || !document.body.hasAttribute('data-partage') || $('fenetre-composants').open) return;
    vue = true;
    let m;
    try { m = await api('/api/maj'); } catch { return; }  // hors ligne : ce sera pour le prochain lancement
    if (!m.disponible || sessionStorage.getItem('majPlusTard') === m.version) return;
    $('maj-titre').textContent = 'Nouvelle version disponible';
    $('maj-texte').textContent = `La version ${m.version} est prête (tu as la ${m.actuelle}). Tes parties, ton compte et tes réglages sont gardés.`;
    $('maj-notes').textContent = m.notes || '';
    $('maj-notes').hidden = !m.notes;
    $('maj-progres').hidden = true;
    $('maj-boutons').hidden = false;
    $('b-maj-plus-tard').onclick = () => { sessionStorage.setItem('majPlusTard', m.version); fen.close(); };
    fen.showModal();
  }

  $('b-maj').onclick = async () => {
    encours = true;
    $('maj-boutons').hidden = true;
    etape('Mise à jour en cours…', 'Téléchargement… 0 %', 0);
    try {
      let st = await api('/api/maj', {});
      while (st.etat === 'telechargement') {
        etape('Mise à jour en cours…', `Téléchargement… ${st.progres} %`, st.progres);
        await attendre(500);
        st = await api('/api/maj/etat');
      }
      if (st.etat === 'erreur') throw new Error(st.erreur);
      etape('Installation…', "L'application va se fermer puis se relancer toute seule dans quelques secondes.", 100);
    } catch (e) {
      encours = false;
      $('maj-progres').hidden = true;
      $('maj-titre').textContent = 'Nouvelle version disponible';
      $('maj-boutons').hidden = false;
      $('b-maj').textContent = 'Réessayer';
      toast(e.message);
    }
  };
  fen.addEventListener('cancel', (e) => { if (encours) e.preventDefault(); });  // Échap : pas pendant l'installation
  return { verifier };
})();

$('niveau').value = localStorage.getItem('niveau') || 'debutant';
$('auto-niran').checked = localStorage.getItem('autoNiran') !== '0';
if ($('auto-niran').checked) api('/api/niran/reveiller', {}).catch(() => {});  // Niran se charge pendant qu'on réfléchit
chargerMaia();
chargerCompte();  // la pastille du compte, en haut à droite
$('b-maia').onclick = () => commencerMaia(+$('maia-niveau').value, $('maia-couleur').value, $('maia-coach').value);
$('b-vers-ouvertures').onclick = () => vue('ouvertures');
$('ouv-recherche').oninput = filtrerCatalogue;
document.querySelectorAll('#ouv-filtres button').forEach((b) => {
  b.onclick = () => {
    filtreOuv = b.dataset.filtre;
    document.querySelectorAll('#ouv-filtres button').forEach((x) => x.classList.toggle('actif', x === b));
    filtrerCatalogue();
  };
});
$('b-entrainement-stop').onclick = () => finEntrainement('Entraînement arrêté : tu joues maintenant les deux camps.');
charger(null, 'Position de départ');
composantsUi.demarrer();
suivreParties();
setInterval(suivreParties, 4000);
