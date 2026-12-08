// Composants (Stockfish, Niran, Maia, bibliothèque) : proposés au lancement s'il en manque (copie toute neuve chez un
// ami), installés sur un clic. Mise à jour de la copie partagée : proposée au démarrage, jamais imposée.

import { t } from '/static/i18n.js';
import { afficher } from './affichage.js';
import { charger } from './echiquier.js';
import { etat } from './etat.js';
import { chargerMaia } from './modes.js';
import { $, api, attendre, taille, toast } from './outils.js';
import { vue } from './parties.js';

export const composantsUi = (() => {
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
