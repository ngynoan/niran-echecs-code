// Outils communs : accès aux éléments, requêtes au serveur, messages, échappement HTML.

import { locale, t } from '/static/i18n.js';

export const $ = (id) => document.getElementById(id);

export async function api(chemin, corps) {
  const r = await fetch(chemin, corps === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corps),
  });
  const data = await r.json().catch(() => ({ erreur: `Erreur du serveur (${r.status})` }));
  if (!r.ok || data.erreur) {
    const e = new Error(data.erreur || `Erreur ${r.status}`);
    e.fairplay = !!data.fairplay;
    if (e.fairplay) document.dispatchEvent(new CustomEvent('niran:fairplay', { detail: data.erreur }));
    throw e;
  }
  return data;
}

export function toast(msg, info = false) {
  const t = $('toast');
  t.textContent = msg;
  t.className = 'toast' + (info ? ' info' : '');
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { t.hidden = true; }, info ? 6000 : 5000);
}

// Adresse d'un lien vers un site (Chess.com, Lichess) : seulement https, sinon rien (« javascript:… » venu des
// données importées ne doit jamais devenir un lien cliquable).
export function lienWeb(url) {
  return /^https:\/\/[^\s"<>]+$/i.test(String(url ?? '')) ? echapper(url) : '';
}

// « s » du pluriel : `partie${pl(n)}`
export const pl = (n) => (n > 1 ? 's' : '');

export function echapper(t) {
  return String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}

export const taille = (o) => (o >= 1e9 ? `${(o / 1e9).toLocaleString(locale, { maximumFractionDigits: 1 })} Go`
  : `${Math.max(1, Math.round(o / 1e6))} Mo`);
export const attendre = (ms) => new Promise((r) => setTimeout(r, ms));
