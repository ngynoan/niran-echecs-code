// Ouvertures : explorateur et entraînement sur l'échiquier, onglet « Ouvertures » (catalogue, fiches, présentation coup par coup), répertoire.

import { tr } from '/static/i18n.js';
import { afficher } from './affichage.js';
import { charger, ICONE, jouerUci, SYMBOLE } from './echiquier.js';
import { coupsJusqua, etat, etatCourant } from './etat.js';
import { masque } from './modes.js';
import { $, api, echapper, pl, toast } from './outils.js';
import { ouvrirPartie, vue } from './parties.js';
import { lireFiche } from './progres.js';

let livreVoir = false;         // entraînement : coups de théorie cachés tant qu'on ne demande pas à les voir
let livreTout = false;         // « +n » cliqué : tous les coups de théorie, pour la suite de la séance
const livreCache = new Map();

const cleLivre = () => `${etat.fenDepart || ''}|${coupsJusqua(etat.cur).join(' ')}`;

export async function afficherLivre() {
  const e = etatCourant();
  const o = e.ouverture;
  const depart = etat.cur === 0 && !etat.fenDepart;
  // milieu de partie, finale, position FEN, partie contre Maia sans aide : pas de livre
  $('livre').hidden = (!o && !depart && !etat.entrainement) || masque();
  if ($('livre').hidden) return;
  $('livre-nom').textContent = o ? o.nom : depart ? 'Position de départ' : 'Ouverture';
  let etatTxt = '';
  if (o) {
    const s = o.sortie !== null && etat.historique[o.sortie];
    etatTxt = `${o.eco} · ` + (o.theorie ? 'dans la théorie' : `hors théorie depuis ${s ? s.san : 'un coup'}`);
  }
  $('livre-etat').textContent = etatTxt;
  const ent = $('entrainement-actif');
  ent.hidden = !etat.entrainement;
  if (etat.entrainement) $('entrainement-texte').textContent = `🎯 Entraînement : ${etat.entrainement.nom} (avec les ${etat.entrainement.couleur})`;
  const box = $('livre-coups');
  const dansLeLivre = o ? o.theorie : depart;
  if (!dansLeLivre || e.fin) {
    box.innerHTML = o || !depart ? '<p class="petit">Hors de la théorie connue : à toi de réfléchir (principes et calcul).</p>' : '';
    return;
  }
  if (etat.entrainement && !livreVoir && e.trait === etat.entrainement.couleur) {
    box.innerHTML = '<button class="lien" id="b-livre-voir">👁 Voir les coups de théorie</button>';
    $('b-livre-voir').onclick = () => { livreVoir = true; afficherLivre(); };
    return;
  }
  const cle = cleLivre();
  if (!livreCache.has(cle)) {
    box.innerHTML = '<p class="petit chargement">…</p>';
    try { livreCache.set(cle, await api('/api/livre', { fen_depart: etat.fenDepart, coups: coupsJusqua(etat.cur) })); } catch { return; }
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
      if (etat.entrainement && etatCourant().trait !== etat.entrainement.couleur) return;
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
  etat.orientation = couleur === 'noirs' ? 'black' : 'white';
  await charger(null, `Entraînement : ${nom}`);
  etat.entrainement = { couleur, ligne: coups, nom, horsLigne: false };
  livreVoir = false;
  vue('libre');
  afficher();
  toast(`À toi : joue la ${nom} avec les ${couleur}. L'adversaire répond avec la théorie.`, true);
  reponseAdverse();
}

// Poser l'ouverture sur l'échiquier (sans adversaire) : on part de sa position, du côté de qui la joue.
function voirLigne(nom, coups, couleur) {
  etat.orientation = couleur === 'noirs' ? 'black' : 'white';
  vue('libre');
  charger(null, `Ouverture : ${nom}`, coups);
}

// Catalogue façon vitrine : bannière « à travailler », tes ouvertures, puis attaques et défenses en jaquettes
// (la position de l'ouverture). Une carte ouvre sa fiche : coups, variantes, tes chiffres, entraînement.
let catalogueOuv = null;
export let ficheOuv = null;           // la fiche ouverte (carte du serveur)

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

export async function chargerCatalogue() {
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

export function filtrerCatalogue() {
  if (!catalogueOuv) return;
  const q = sansAccents($('ouv-recherche').value.trim());
  let n = 0;
  document.querySelectorAll('#ouv-catalogue .ouv-bloc[data-bloc]').forEach((bloc) => {
    const garde = etat.filtreOuv === 'tout' || bloc.dataset.bloc === etat.filtreOuv;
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
  $('ouv-priorite').hidden = !!q || etat.filtreOuv !== 'tout';
  $('ouv-bloc-miennes').hidden = !!q || etat.filtreOuv !== 'tout' || !catalogueOuv.miennes.length;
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

export async function ouvrirFamille(famille_en, camp) {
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

// L'ouverture se rejoue toute seule sur la jaquette ; sous l'échiquier, le coup et ce qu'il apporte (faits de
// python-chess, cases entourées) ; à droite, la liste des coups (cliquable) et l'idée de l'ouverture.
const DEPART_PLATEAU = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR';
const PAS_LECTURE = 2200;      // ms entre deux coups
export let lecteur = null;            // {nom, etapes, i (0 = départ), timer}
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

export function pasLecteur(pas) {
  if (!lecteur) return;
  if (pas === 'lecture') { if (lecteur.timer) arreterLecture(); else lancerLecture(); return; }
  arreterLecture();
  allerEtape({ debut: 0, prec: lecteur.i - 1, suiv: lecteur.i + 1, fin: lecteur.etapes.length }[pas]);
}

export function fermerFiche() {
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
export function suiteEntrainement(item, etatAvant) {
  livreVoir = false;
  const dansLeLivre = etatAvant.ouverture ? etatAvant.ouverture.theorie : (etat.historique.length === 1 && !etat.fenDepart);
  if (!item.theorie && dansLeLivre) {
    finEntrainement(`Tu sors de la théorie avec ${item.san} : Stockfish juge ton coup (est-il quand même bon ?).`);
    return;
  }
  const n = etat.historique.length;
  const l = etat.entrainement.ligne;
  if (!etat.entrainement.horsLigne && n <= l.length && etat.historique.slice(0, n).some((h, k) => h.uci !== l[k])) {
    etat.entrainement.horsLigne = true;
    toast(`${item.san} : ce n'est pas la ligne choisie, mais c'est de la théorie. On continue.`, true);
  }
  reponseAdverse();
}

async function reponseAdverse() {
  if (!etat.entrainement || etat.cur !== etat.historique.length) return;
  const e = etatCourant();
  if (e.fin || e.trait === etat.entrainement.couleur) return;
  let r;
  try {
    r = await api('/api/livre/coup', { fen_depart: etat.fenDepart, coups: coupsJusqua(etat.cur), ligne: etat.entrainement.ligne });
  } catch (err) { toast(err.message); return; }
  if (!r.uci) { finEntrainement('Fin de la théorie connue : bravo, tu as joué toute la ligne ! Continue librement ou recommence.'); return; }
  await new Promise((res) => setTimeout(res, 450));  // le temps de voir ton coup
  if (!etat.entrainement || etat.cur !== etat.historique.length) return;  // tu es revenu en arrière entre-temps
  await jouerUci(r.uci, 'livre');
}

export function finEntrainement(message) {
  etat.entrainement = null;
  toast(message, true);
  afficher();
}

export async function chargerRepertoire() {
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
