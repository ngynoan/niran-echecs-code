// Point d'entrée de la page : branche les boutons et les raccourcis, puis démarre l'application.

import { langue } from '/static/i18n.js';
import { afficher } from './affichage.js';
import { composantsUi } from './composants.js';
import { chargerCompte, chercherCompte } from './compte.js';
import { aller, basculerPleinEcran, charger, pleinEcran } from './echiquier.js';
import { etat, etatCourant, niveau } from './etat.js';
import { chargerMaia, commencerExercices, commencerMaia, reponseMaia } from './modes.js';
import { expliquer } from './niran.js';
import { $, api, toast } from './outils.js';
import { fermerFiche, ficheOuv, filtrerCatalogue, finEntrainement, lecteur, pasLecteur } from './ouvertures.js';
import { importer, regarderMaintenant, revenirPartie, suivreParties, verrouiller, vue } from './parties.js';
import { envoyerQuestion } from './progres.js';

window.addEventListener('focus', regarderMaintenant);
document.addEventListener('visibilitychange', regarderMaintenant);
// le serveur a refusé une demande (partie en cours contre un humain) : verrou fair-play tout de suite
document.addEventListener('niran:fairplay', (ev) => verrouiller(ev.detail));

$('b-debut').onclick = () => aller(0);
$('b-prec').onclick = () => aller(etat.cur - 1);
$('b-suiv').onclick = () => aller(etat.cur + 1);
$('b-fin').onclick = () => aller(etat.historique.length);
$('b-annuler').onclick = () => {
  let n = etat.cur;
  // contre Maia : on retire sa réponse ET ton dernier coup, pour revenir à TON tour
  if (etat.mode && etat.mode.type === 'maia' && !etat.mode.fini) while (n > 0 && etat.historique[n - 1].adverse) n -= 1;
  n = Math.max(0, n - 1);
  etat.historique = etat.historique.slice(0, n);
  aller(etat.historique.length);
  if (etat.mode && etat.mode.type === 'maia') reponseMaia();  // tu avais les Noirs et tout est annulé : Maia rejoue
};
$('b-retourner').onclick = () => { etat.orientation = etat.orientation === 'white' ? 'black' : 'white'; afficher(); };
$('b-nouvelle').onclick = () => { etat.orientation = 'white'; charger(null, 'Position de départ'); };
$('b-fen').onclick = () => { const f = $('fen').value.trim(); if (f) charger(f, 'Position FEN'); };
$('b-copier').onclick = async () => {
  const fen = etatCourant().fen;
  $('fen').value = fen;
  try { await navigator.clipboard.writeText(fen); toast('FEN copiée.', true); }
  catch { $('fen').select(); toast('FEN mise dans le champ ci-dessus : Ctrl+C pour la copier.', true); }
};
$('niveau').onchange = () => { localStorage.setItem('niveau', niveau()); afficher(); };
$('b-pourquoi').onclick = () => { const item = etat.historique[etat.cur - 1]; if (item) expliquer(item, 'pourquoi'); };
$('auto-niran').onchange = () => {
  localStorage.setItem('autoNiran', $('auto-niran').checked ? '1' : '0');
  if ($('auto-niran').checked) api('/api/niran/reveiller', {}).catch(() => {});
  afficher();
};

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
  if (ev.key === 'ArrowLeft') aller(etat.cur - 1);
  else if (ev.key === 'ArrowRight') aller(etat.cur + 1);
  else if (ev.key === 'Home') aller(0);
  else if (ev.key === 'End') aller(etat.historique.length);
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
$('b-mode-fermer').onclick = () => { etat.mode = null; afficher(); };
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
    etat.filtreOuv = b.dataset.filtre;
    document.querySelectorAll('#ouv-filtres button').forEach((x) => x.classList.toggle('actif', x === b));
    filtrerCatalogue();
  };
});
$('b-entrainement-stop').onclick = () => finEntrainement('Entraînement arrêté : tu joues maintenant les deux camps.');
charger(null, 'Position de départ');
composantsUi.demarrer();
suivreParties();
setInterval(suivreParties, 4000);
