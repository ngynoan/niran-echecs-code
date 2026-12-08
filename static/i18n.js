// Langue de l'application. Le programme écrit en français ; dans les huit autres langues, la page traduit ce
// qu'elle AFFICHE (textes, titres, champs) avec un dictionnaire (static/i18n/<langue>.json) : jamais les données
// échangées avec le serveur, dont le code a besoin telles quelles (« blancs », « gaffe »…).
//
// Pour chaque texte : correspondance exacte, puis modèles (« {n} parties importées » : les morceaux variables sont
// traduits à leur tour), puis découpage (« · », phrases). Les coups en notation française (Cf3, Fxc6+, e8=D)
// passent dans la notation de la langue (Nf3, Sf3, Pf3…). Les noms d'ouvertures viennent du serveur (livre Lichess).

const html = document.documentElement;
const LOCALES = { fr: 'fr-FR', en: 'en-GB', de: 'de-DE', nl: 'nl-NL', es: 'es-ES', pt: 'pt-BR', ru: 'ru-RU', zh: 'zh-CN',
  ja: 'ja-JP' };
export const langue = html.lang in LOCALES ? html.lang : 'fr';
export const locale = LOCALES[langue];

const exacts = new Map();      // texte français (espaces normalisés) -> traduction
const modeles = [];            // {re, noms, sortie}
const cache = new Map();
export const manquants = new Set();  // textes français restés tels quels (pour compléter le dictionnaire)

const espaces = (s) => s.replace(/\s+/g, ' ').trim();
const echapperRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

function ajouter(dico) {
  for (const [brut, en] of Object.entries(dico)) {
    // « ~{a} en {b} » : modèle trop général pour un texte entier, seulement pour un morceau variable
    const interne = brut.startsWith('~');
    const cle = espaces(interne ? brut.slice(1) : brut);
    if (!cle.includes('{')) { exacts.set(cle, en); continue; }
    const noms = [];
    const motif = cle.split(/(\{\w+\})/).map((morceau) => {
      const m = morceau.match(/^\{(\w+)\}$/);
      if (!m) return echapperRe(morceau);
      noms.push(m[1]);
      // un morceau variable ne déborde pas sur la phrase suivante (« … : 1235. D'où Maia 1200. »)
      return m[1].startsWith('n') ? '(-?\\d+(?:[.,]\\d+)?)' : '((?:(?![.!?…]\\s+[\\p{Lu}«(])[\\s\\S])+?)';
    }).join('');
    modeles.push({ re: new RegExp(`^${motif}$`, 'u'), noms, sortie: en, interne,
      poids: cle.replace(/\{\w+\}/g, '').length });
  }
  modeles.sort((a, b) => b.poids - a.poids);  // le modèle le plus précis d'abord
  cache.clear();
  manquants.clear();  // la page est reparcourue : ce qui manque encore y revient
}

// ---------------------------------------------------------------------------- notation
// lettres des pièces, dans l'ordre roi, dame, tour, fou, cavalier (comme moteur/notation.py)
// (le chinois et le japonais écrivent les coups comme l'anglais ; le russe a deux lettres pour le roi)
const LETTRES = { fr: ['R', 'D', 'T', 'F', 'C'], en: ['K', 'Q', 'R', 'B', 'N'], de: ['K', 'D', 'T', 'L', 'S'],
  nl: ['K', 'D', 'T', 'L', 'P'], es: ['R', 'D', 'T', 'A', 'C'], pt: ['R', 'D', 'T', 'B', 'C'],
  ru: ['Кр', 'Ф', 'Л', 'С', 'К'], zh: ['K', 'Q', 'R', 'B', 'N'], ja: ['K', 'Q', 'R', 'B', 'N'] };
const VERS = Object.fromEntries(LETTRES.fr.map((l, i) => [l, (LETTRES[langue] || LETTRES.fr)[i]]));
const COUP_FR = /(?<![\wÀ-ÿ'’-])(?:([RDTFC])(x?[a-h]?[1-8]?x?[a-h][1-8])|([a-h](?:x[a-h])?[18]))(?:=([DTFC]))?(?=[+#!?]|[^\w=]|$)/g;

// Les coups d'un texte, de la notation française à celle de la langue (Cf3 -> Nf3, Sf3, Pf3)
export function coupsDansLaLangue(s) {
  if (langue === 'fr') return s;
  return s.replace(COUP_FR, (tout, piece, reste, pion, promo) => {
    if (pion && !promo) return tout;
    return (piece ? VERS[piece] + reste : pion) + (promo ? `=${VERS[promo]}` : '');
  });
}

// ---------------------------------------------------------------------------- traduction d'un texte
// Reste-t-il du français ? (sans les lettres et les mots courants de la langue : « du » et « ü » en allemand,
// « pas » et « één » en néerlandais)
// (mots entiers au sens Unicode : « está », « león » ou le coup « Le2 » ne contiennent pas « est » ni « le »)
const francais = (lettres, mots) => new RegExp(`[${lettres}]|(?<![\\p{L}\\p{N}])(${mots})(?![\\p{L}\\p{N}])`, 'iu');
const MOTS = 'le|la|les|des|du|une?|et|est|pas|tu|ton|ta|tes|avec|pour|sur|dans|qui|ce|cette|aucune?';
const FRANCAIS = {
  en: francais('àâçéèêëîïôûùüœ', MOTS),
  de: francais('àâçéèêëîïôûùœ', MOTS.replace('des|du|', '')),
  nl: francais('àâçèêîôûùœ', MOTS.replace('pas|', '')),
  // espagnol : « la », « tu », « un » sont aussi espagnols ; portugais : « à », « ç », « ê », « ô », « um »,
  // « treiná-la » et « Qui » (quinta-feira) aussi
  es: francais('àâçèêëîïôûùœ', MOTS.replace('la|', '').replace('une?|', 'une|').replace('|tu|', '|')),
  pt: francais('èëîïûùœ', MOTS.replace('la|', '').replace('qui|', '').replace('une?|', 'une|')),
  ru: francais('àâçéèêëîïôûùœ', MOTS),
  zh: francais('àâçéèêëîïôûùœ', MOTS),
  ja: francais('àâçéèêëîïôûùœ', MOTS),
}[langue] || /$^/;

function parModele(s, profondeur, internes = false) {
  for (const m of modeles) {
    if (m.interne !== internes) continue;
    const r = s.match(m.re);
    if (!r) continue;
    let out = m.sortie;
    m.noms.forEach((nom, i) => { out = out.split(`{${nom}}`).join(traduireCoeur(r[i + 1], profondeur + 1)); });
    // « C'est dans {a} que… » -> « {a} is where… » : la phrase commence par le morceau variable
    if (m.sortie.startsWith('{') && /^\p{Lu}/u.test(s)) out = out.charAt(0).toUpperCase() + out.slice(1);
    return out;
  }
  return null;
}

function traduireCoeur(s, profondeur) {
  if (exacts.has(s)) return exacts.get(s);
  // emoji ou symbole devant le texte (« 🎯 Entraînement… », « ⚠️ La pièce jouée… ») : le texte seul
  const tete = s.match(/^([^\p{L}\p{N}«(−-]+)([\p{L}\p{N}][\s\S]*)$/u);
  if (tete && profondeur < 6) {
    const t = traduireCoeur(tete[2], profondeur);
    return t === tete[2] ? coupsDansLaLangue(s) : tete[1] + t;
  }
  const m = parModele(s, profondeur);
  if (m !== null) return m;
  if (profondeur < 6) {
    // phrase reprise en minuscule (« prend ta dame en d1 : … » après « Réponse de l'adversaire, Txd1 : »)
    if (/^\p{Ll}/u.test(s)) {
      const maj = s[0].toUpperCase() + s.slice(1);
      const t = exacts.get(maj) ?? parModele(maj, profondeur);
      if (t) return t[0].toLowerCase() + t.slice(1);
    }
    // plusieurs phrases : chacune à son tour
    const phrases = s.split(/(?<=[.!?…])\s+(?=[\p{Lu}«(📌✅❌🏆💡👍🔒])/u);
    if (phrases.length > 1) {
      const tr = phrases.map((p) => traduireCoeur(p, profondeur + 1));
      if (tr.some((t, i) => t !== phrases[i])) return tr.join(' ');
    }
    // fin entre parenthèses ou ponctuation (« Bon coup. », « Variante Najdorf (3) »)
    // (un résultat encore en partie français est gardé en réserve : le découpage en liste fait parfois mieux,
    // « Sur 8 exercice(s) tirés de tes erreurs · 0 maîtrisé(s) »)
    const entre = s.match(/^\(([^()]+)\)$/);  // « (tu revois un coup passé : …) »
    if (entre) {
      const t = traduireCoeur(entre[1], profondeur + 1);
      if (t !== entre[1]) return `(${t})`;
    }
    let reserve = null;
    const fin = s.match(/^([\s\S]*?\p{L}[\s\S]*?)(\s*)([.!?…:]+|\([^()]*\))$/u);
    if (fin) {
      const t = traduireCoeur(fin[1], profondeur + 1);
      const queue = fin[3].startsWith('(') ? `(${traduireCoeur(fin[3].slice(1, -1), profondeur + 1)})` : fin[3];
      if (t !== fin[1]) {
        if (!FRANCAIS.test(t)) return t + fin[2] + queue;
        reserve = t + fin[2] + queue;
      }
    }
    // listes (« 3 parties · 50 % », « 1 gaffe(s), 2 erreur(s) »)
    for (const sep of [' · ', ' — ', ' – ', ' ; ', ', ']) {
      if (!s.includes(sep)) continue;
      const parts = s.split(sep);
      const tr = parts.map((p) => traduireCoeur(p, profondeur + 1));
      if (tr.some((t, i) => t !== parts[i])) return tr.join(sep);
    }
    if (reserve !== null) return reserve;
    // en dernier, pour un morceau variable seulement : les modèles très généraux (« la dame en d8 et la tour en a8 »)
    if (profondeur > 0) {
      const g = parModele(s, profondeur, true);
      if (g !== null) return g;
    }
  }
  return coupsDansLaLangue(s);
}

// Traduit un texte affiché (les espaces autour sont gardés). En français : le texte tel quel.
export function tr(texte) {
  if (langue === 'fr' || texte == null) return texte;
  const s = String(texte);
  const coeur = espaces(s);
  if (!/\p{L}/u.test(coeur)) return s;
  let t = cache.get(coeur);
  if (t === undefined) {
    t = traduireCoeur(coeur, 0);
    if (FRANCAIS.test(t)) manquants.add(coeur);
    if (cache.size > 20000) cache.clear();
    cache.set(coeur, t);
  }
  if (t === coeur) return s;
  return (s.match(/^\s*/)[0]) + t + (s.match(/\s*$/)[0]);
}

// t('Déconnecter ton compte ?') : pour ce qui ne passe pas par la page (confirm, alert…)
export const t = tr;

// ---------------------------------------------------------------------------- la page
const ATTRIBUTS = ['title', 'placeholder', 'aria-label', 'alt'];
const vus = new WeakMap();     // nœud -> {fr, en} (texte source, traduction : pour ne pas retraduire sa traduction)

function exclu(el) {
  return !el || el.closest('script, style, textarea, [translate="no"]');
}

function texteNoeud(n) {
  if (exclu(n.parentElement)) return;
  const v = vus.get(n);
  const source = v && n.data === v.en ? v.fr : n.data;
  const en = tr(source);
  vus.set(n, { fr: source, en });
  if (n.data !== en) n.data = en;
}

function attributs(el) {
  if (exclu(el)) return;
  let v = vus.get(el);
  if (!v) { v = {}; vus.set(el, v); }
  for (const a of ATTRIBUTS) {
    const val = el.getAttribute(a);
    if (!val) continue;
    const prec = v[a];
    const source = prec && val === prec.en ? prec.fr : val;
    const en = tr(source);
    v[a] = { fr: source, en };
    if (val !== en) el.setAttribute(a, en);
  }
}

function parcourir(racine) {
  if (racine.nodeType === Node.TEXT_NODE) { texteNoeud(racine); return; }
  if (racine.nodeType !== Node.ELEMENT_NODE) return;
  attributs(racine);
  const w = document.createTreeWalker(racine, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    if (n.nodeType === Node.TEXT_NODE) texteNoeud(n); else attributs(n);
  }
}

async function demarrer() {
  try {
    ajouter(await (await fetch(`/static/i18n/${langue}.json`)).json());
  } catch { /* sans dictionnaire : la page reste en français */ }
  document.title = tr(document.title);
  parcourir(document.body);
  new MutationObserver((liste) => {
    for (const m of liste) {
      if (m.type === 'characterData') texteNoeud(m.target);
      else if (m.type === 'attributes') attributs(m.target);
      else m.addedNodes.forEach(parcourir);
    }
  }).observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true,
    attributeFilter: ATTRIBUTS });
  html.classList.add('i18n-pret');
  // les noms d'ouvertures (livre Lichess) et les titres des fiches : un peu plus tard (le livre se charge)
  fetch('/api/i18n/termes').then((r) => r.json()).then((termes) => {
    ajouter(termes);
    parcourir(document.body);
  }).catch(() => {});
}

if (langue !== 'fr') await demarrer();
else html.classList.add('i18n-pret');
window.__i18n = { tr, manquants };
