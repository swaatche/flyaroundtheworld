"use strict";
// État partagé, utilitaires, écran de chargement, panneau redimensionnable.

// =================================================================== état et utilitaires
const S = {
  meta: null, snap: null, route: null, routeId: null, T: [], dest: [], onglet: "itineraire", vue: "etape",
  cal: null, calMois: null, calSel: null, attente: 0,
  lanc: { etape: 0, mode: "monde", continent: null, continents: null, pays: [], code: null, depart: null, avion: "c172", diff: "standard", pilote: "", apercu: null, boucle: null, sponsor: null, calcul: false, exclus: [] },
  survol: null, captureSel: null, sponsorise: false, legende: "", apercuPub: null, filtre: "journal",
  sigPhase: "", sigContenu: "", segId: null, plein: null, nuits: 1, pret: 1000, meteoLive: false,
};
const $ = (s) => document.querySelector(s);
/** Texte traduit (data/i18n/<langue>.json, reçu dans /api/meta) : tr("vol.en_pause"), tr("commun.cliquer_copier", { texte: "#x" }).
 *  Clé absente : la clé elle-même s'affiche (repérable). Valeurs entre accolades. */
function tr(cle, v) {
  const s = S.meta?.textes?.[cle];
  if (s == null) return cle;
  return v ? s.replace(/\{(\w+)\}/g, (m, k) => (v[k] ?? m)) : s;
}
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const eur = (v) => (v < 0 ? "−" : "") + Math.abs(Math.round(v)).toLocaleString("fr-BE") + " €";
const n0 = (v) => (v == null ? "—" : Math.round(v).toLocaleString("fr-BE"));
const jjmm = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}` : "—");
const hhmm = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)} ${iso.slice(11, 16)}` : "");
const kfmt = (n) => (n >= 10000 ? (n / 1000).toFixed(n >= 100000 ? 0 : 1).replace(".", ",") + " k" : n0(n));
const PROFILS = { prudent: "var(--prudent)", direct: "var(--direct)", audacieux: "var(--audacieux)" };
const PROFILS_HEX = { prudent: "#6aa8c9", direct: "#e8a33d", audacieux: "#e0573c" };
/** Code OACI cliquable : un clic le copie dans le presse-papiers. */
const icaoHtml = (code) => (code ? `<span class="icao" data-icao="${esc(code)}" title="Cliquer pour copier ${esc(code)}">${esc(code)}</span>` : "");
async function copierIcao(code) {
  try { await navigator.clipboard.writeText(code); }
  catch (e) { const t = document.createElement("textarea"); t.value = code; document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove(); }
  toast(`${code} copié dans le presse-papiers`, true);
}
document.addEventListener("click", (e) => {
  const el = e.target.closest?.("[data-icao]"); if (!el) return;
  e.stopPropagation(); e.preventDefault(); copierIcao(el.dataset.icao);
}, true);
const RISQUES = { meteo: "Météo", terrain: "Terrain", eau: "Eau", logistique: "Logistique", sante: "Santé" };
const RISQUES_AIDE = {
  meteo: "Conditions de vol attendues : latitude du parcours (froid, vent, tempêtes) et saison défavorable (mousson, cyclones, hiver arctique). Plus élevé en Audacieux.",
  terrain: "Part des escales sans piste en dur (herbe, gravier, terre) : usure du train et des freins, posés plus délicats.",
  eau: "Plus longue portion sans terrain à moins de 25 NM (traversée maritime ou zone vide). Au-delà de 80 NM, kit de survie maritime exigé.",
  logistique: "Part des escales sans carburant garanti : risque de ne pas pouvoir refaire le plein en route.",
  sante: "Risque de maladie pour le pilote : élevé en zone tropicale (risque infectieux), plus fort en Audacieux.",
};
const RISQUE_COUL = (v) => (v >= 4 ? "var(--danger)" : v === 3 ? "var(--alerte)" : "var(--ok)");
const STATUTS = { en_cours: ["En cours", ""], reussi: ["Réussi", "ok"], echoue: ["Manqué", "danger"], differe: ["Au départ", "alerte"], sans_objet: ["—", ""] };
const RESEAU = "Altigram";
const ATELIERS = { complet: "Atelier complet", basique: "Atelier basique", aucun: "Pas d'atelier" };
const FORMALITES = { aucune: "Aucune", simple: "Déclaration", permis: "Permis", permis_long: "Permis long" };

const ICONES = {
  itineraire: '<svg viewBox="0 0 24 24"><path d="M4 19c4 0 4-6 8-6s4-6 8-6"/><circle cx="4" cy="19" r="2"/><circle cx="20" cy="7" r="2"/></svg>',
  avion: '<svg viewBox="0 0 24 24"><path d="M2 13l8-2 4-8h2l-2 8 6 1 2-2h1l-1 4 1 4h-1l-2-2-6 1 2 8h-2l-4-8-8-2z"/></svg>',
  pilote: '<svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 21c1-5 4-7 8-7s7 2 8 7"/></svg>',
  sponsors: '<svg viewBox="0 0 24 24"><path d="M12 3l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.4 6.8 19.1l1-5.8L3.5 9.2l5.9-.9z"/></svg>',
  bureau: '<svg viewBox="0 0 24 24"><rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V5h6v2M3 12h18"/></svg>',
  reseau: '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.5" r="1"/></svg>',
  calendrier: '<svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/></svg>',
  journal: '<svg viewBox="0 0 24 24"><path d="M5 4h11l3 3v13H5z"/><path d="M8 10h8M8 14h8M8 18h5"/></svg>',
};
ICONES.affaires = ICONES.bureau; ICONES.carnet = '<svg viewBox="0 0 24 24"><path d="M6 3h11a1 1 0 0 1 1 1v17l-6-3-6 3V4a1 1 0 0 1 1-1z"/></svg>';
// v0.7 : Bureau devient Affaires, Journal devient Carnet ; Sponsors et Calendrier gardent leur onglet
const ONGLETS_CLES = ["itineraire", "avion", "pilote", "sponsors", "affaires", "reseau", "calendrier", "carnet"];
const ONGLETS_ALIAS = { bureau: "affaires", journal: "carnet" };
const ongletsListe = () => { const l = { itineraire: tr("onglet.itineraire"), avion: tr("onglet.avion"), pilote: tr("onglet.pilote"), sponsors: tr("onglet.sponsors"), affaires: tr("onglet.affaires"), reseau: tr("onglet.reseau"), calendrier: tr("onglet.calendrier"), carnet: tr("onglet.carnet") }; return ONGLETS_CLES.map((k) => [k, l[k]]); };

// retour visuel : le bouton cliqué affiche une petite roue tant que l'action envoyée au serveur n'a pas répondu
// (repéré par son id ou son premier attribut data-*, pour survivre au re-rendu du panneau)
document.addEventListener("click", (e) => { const b = e.target.closest("button"); if (b && !b.closest(".ig")) S.dernierClic = { b, t: performance.now() }; }, true);
function cleBouton(b) {
  if (b.id) return "#" + CSS.escape(b.id);
  const d = [...b.attributes].find((a) => a.name.startsWith("data-"));
  return d ? `[${d.name}="${CSS.escape(d.value)}"]` : null;
}
S.charges = new Map();   // clé -> { n : requêtes en cours, t : début }
const DELAI_ROUE_MS = 350;   // la roue n'apparaît que si l'action tarde : un retour rapide ne fait pas « hésiter » le bouton
function marquerCharges() {
  const visibles = new Set([...S.charges].filter(([, v]) => performance.now() - v.t >= DELAI_ROUE_MS).map(([k]) => k));
  document.querySelectorAll(".en-charge").forEach((b) => { const k = cleBouton(b); if (!k || !visibles.has(k)) b.classList.remove("en-charge"); });
  visibles.forEach((k) => document.querySelectorAll(k).forEach((b) => b.classList.add("en-charge")));
}
new MutationObserver(() => { if (S.charges?.size) marquerCharges(); }).observe(document.body, { childList: true, subtree: true });
async function api(path, body) {
  let cle = null;
  const dc = S.dernierClic;
  if (body !== undefined && dc && performance.now() - dc.t < 600) {
    cle = cleBouton(dc.b);
    if (cle) {
      const v = S.charges.get(cle); S.charges.set(cle, { n: (v?.n || 0) + 1, t: v?.t ?? performance.now() });
      setTimeout(marquerCharges, DELAI_ROUE_MS + 10);
    }
    S.dernierClic = null;
  }
  try {
    const r = await fetch(path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) { toast(j.detail || "Erreur"); throw new Error(j.detail); }
    return j;
  } finally {
    if (cle) { const v = S.charges.get(cle); if (v && v.n > 1) v.n -= 1; else S.charges.delete(cle); marquerCharges(); }
  }
}
// =================================================================== v0.8 : petits effets sonores de l'interface
// Synthétisés (Web Audio), discrets. Coupables dans la fenêtre « À propos » (retenu dans le navigateur).
// Pas de son pendant les premières secondes (rendu initial, pastilles déjà présentes au chargement).
const SON = { ctx: null, coupe: lireStockTot("atw-son") === "0", pret: false, dernier: {} };
function lireStockTot(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
setTimeout(() => (SON.pret = true), 3000);
document.addEventListener("pointerdown", () => { if (SON.ctx?.state === "suspended") SON.ctx.resume(); }, true);
function audioCtx() {
  if (!SON.ctx) { const AC = window.AudioContext || window.webkitAudioContext; if (!AC) return null; SON.ctx = new AC(); }
  if (SON.ctx.state === "suspended") { SON.ctx.resume(); return null; }
  return SON.ctx;
}
/** Une note : fréquence (ou [début, fin] pour un glissé), durée (s), forme, volume, décalage (s). */
function note(ctx, f, dur, forme = "sine", vol = 0.05, dt = 0) {
  const t = ctx.currentTime + dt; const o = ctx.createOscillator(); const g = ctx.createGain();
  o.type = forme;
  if (Array.isArray(f)) { o.frequency.setValueAtTime(f[0], t); o.frequency.exponentialRampToValueAtTime(f[1], t + dur); } else o.frequency.setValueAtTime(f, t);
  g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(vol, t + 0.008); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  o.connect(g).connect(ctx.destination); o.start(t); o.stop(t + dur + 0.02);
}
const SONS = {
  onglet: (x) => note(x, [720, 560], 0.05, "sine", 0.035),
  section: (x) => note(x, 980, 0.025, "triangle", 0.02),
  modale: (x) => note(x, [420, 640], 0.09, "sine", 0.03),
  succes: (x) => { note(x, 660, 0.09, "sine", 0.045); note(x, 990, 0.14, "sine", 0.04, 0.08); },
  erreur: (x) => { note(x, 300, 0.10, "triangle", 0.06); note(x, 220, 0.16, "triangle", 0.06, 0.10); },
  notif: (x) => { note(x, 1175, 0.12, "sine", 0.035); note(x, 1568, 0.22, "sine", 0.03, 0.09); },
  alerte: (x) => { note(x, 740, 0.12, "square", 0.025); note(x, 740, 0.12, "square", 0.025, 0.18); },
  phase: (x) => { note(x, 523, 0.12, "sine", 0.04); note(x, 659, 0.12, "sine", 0.04, 0.1); note(x, 784, 0.2, "sine", 0.035, 0.2); },
};
function sonUI(type) {
  if (SON.coupe || !SON.pret || !SONS[type]) return;
  const now = performance.now(); if (now - (SON.dernier[type] || 0) < 120) return; SON.dernier[type] = now;   // pas de rafale
  try { const x = audioCtx(); if (x) SONS[type](x); } catch (e) { /* son indisponible */ }
}
// ouverture / fermeture d'une section repliable (clic de l'utilisateur seulement)
document.addEventListener("click", (e) => { if (e.target.closest("details.sec > summary")) sonUI("section"); }, true);

function toast(msg, info) {
  const t = $("#toast"); t.textContent = msg; t.hidden = false; t.className = info ? "info" : "";
  sonUI(info ? "succes" : "erreur");
  clearTimeout(toast.t); toast.t = setTimeout(() => (t.hidden = true), 4500);
}
async function act(nom, body = {}) {
  try { const r = await api("/api/action/" + nom, body); S.sigPhase = S.sigContenu = ""; return r; } catch (e) { return null; }
}
async function agir(path, body) {
  try { const r = await api(path, body ?? {}); S.sigPhase = S.sigContenu = ""; return r; } catch (e) { return null; }
}
// écran de chargement (démarrage de l'appli, lancement du tour)
/** v0.10 : voile opaque du démarrage — rien de l'appli n'apparaît avant l'introduction (ou la partie en cours) ; retiré en fondu. */
function retirerDemarrage() {
  const d = document.getElementById("demarrage"); if (!d || d.classList.contains("parti")) return;
  d.classList.add("parti"); setTimeout(() => d.remove(), 700);
}
function chargement(msg, detail = "") {
  const el = $("#chargement");
  if (!msg) { el.classList.add("cache"); clearInterval(chargement.t); return; }
  $("#charg-msg").textContent = msg; $("#charg-detail").textContent = detail; el.classList.remove("cache");
}
function chargementEtapes(etapes) {
  let i = 0; clearInterval(chargement.t);
  chargement(etapes[0][0], etapes[0][1]);
  chargement.t = setInterval(() => { i = Math.min(i + 1, etapes.length - 1); $("#charg-msg").textContent = etapes[i][0]; $("#charg-detail").textContent = etapes[i][1]; }, 1600);
}
function modale(html) { $("#modale-boite").classList.remove("ig-modale", "large", "lettre-boite", "pp-boite"); $("#modale-boite").innerHTML = html; if ($("#modale").hidden) sonUI("modale"); $("#modale").hidden = false; }
$("#modale").onclick = (e) => { if (e.target.id === "modale") $("#modale").hidden = true; };
const stocker = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* */ } };
const lireStock = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } };

// =================================================================== panneau redimensionnable
(function () {
  const sep = $("#separateur");
  const w = parseInt(lireStock("tdm-largeur") || "", 10);
  if (w >= 360) document.documentElement.style.setProperty("--largeur-panneau", w + "px");
  // v0.7 : largeur affichée pendant le glissement ; double-clic : largeur par défaut ; flèches au clavier
  sep.innerHTML = '<span class="sep-largeur"></span>'; sep.tabIndex = 0; sep.setAttribute("role", "separator"); sep.setAttribute("aria-orientation", "vertical");
  sep.onpointerenter = () => (sep.title = tr("panneau.separateur"));
  const regler = (larg) => {
    larg = Math.round(Math.max(360, Math.min(window.innerWidth * 0.7, larg)));
    document.documentElement.style.setProperty("--largeur-panneau", larg + "px");
    sep.firstChild.textContent = larg + " px";
    return larg;
  };
  const finir = (larg) => { stocker("tdm-largeur", larg); carte.invalidateSize(); };
  sep.ondblclick = () => finir(regler(460));
  sep.onkeydown = (e) => {
    const w = parseInt(getComputedStyle(document.documentElement).getPropertyValue("--largeur-panneau"), 10) || 460;
    if (e.key === "ArrowLeft") finir(regler(w - 20)); else if (e.key === "ArrowRight") finir(regler(w + 20));   // v0.10 : panneau à gauche
  };
  sep.onpointerdown = (e) => {
    sep.setPointerCapture(e.pointerId); sep.classList.add("actif"); document.body.classList.add("redim");
    const move = (ev) => regler(ev.clientX - $("#panneau").getBoundingClientRect().left);   // v0.10 : panneau à gauche, carte à droite
    const up = () => {
      sep.classList.remove("actif"); document.body.classList.remove("redim");
      sep.removeEventListener("pointermove", move); sep.removeEventListener("pointerup", up);
      stocker("tdm-largeur", parseInt(getComputedStyle(document.documentElement).getPropertyValue("--largeur-panneau"), 10));
      carte.invalidateSize();
    };
    sep.addEventListener("pointermove", move); sep.addEventListener("pointerup", up);
  };
})();

// =================================================================== mise en page (v0.6) : sections repliables, aides, pastilles
// Une section = un titre (h2) cliquable, un résumé d'une ligne quand elle est repliée, le contenu dessous.
// L'état ouvert/fermé de chaque section est retenu (par joueur, dans le navigateur).
S.secs = (() => { try { return JSON.parse(localStorage.getItem("atw-sections") || "{}"); } catch (e) { return {}; } })();
function sec(id, titre, corps, o = {}) {
  const ouvert = S.secs[id] ?? (o.ouvert !== false);
  return `<details class="sec ${o.cls || ""}" data-sec="${id}" ${ouvert ? "open" : ""}>
    <summary><h2>${titre}${o.badge || ""}${o.aide ? aideI(o.aide) : ""}${o.compte != null ? `<span class="compte">${o.compte}</span>` : ""}</h2>${o.resume ? `<span class="sec-resume">${o.resume}</span>` : ""}</summary>
    <div class="sec-corps">${corps}</div></details>`;
}
document.addEventListener("toggle", (e) => {
  const d = e.target; if (!d.matches?.("details.sec")) return;
  S.secs[d.dataset.sec] = d.open;
  try { localStorage.setItem("atw-sections", JSON.stringify(S.secs)); } catch (er) { /* stockage indisponible */ }
}, true);
/** Petit « ? » : l'explication apparaît au survol, au lieu d'un paragraphe permanent. */
const aideI = (txt) => `<span class="aide-i" title="${esc(txt)}">?</span>`;
/** Pastille d'information courte (le détail au survol). */
const pastille = (txt, cls = "", title = "") => `<span class="pastille-info ${cls}" ${title ? `title="${esc(title)}"` : ""}>${txt}</span>`;

// =================================================================== confirmations dans l'appli (plus de fenêtre du navigateur)
// confirmer({ titre, texte, ok, annuler, danger, qui, officiel }) → Promise<boolean>
//  qui : id d'une star (Altigram) : sa photo de profil et son nom en tête, ton « contact » ;
//  officiel : nom d'un sponsor ou partenaire : en-tête de papier à lettres, ton contractuel (bouton « Signer »).
const slugSponsor = (nom) => String(nom || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
function logoSponsor(nom, taille = 44) {
  const im = S.spImgs?.[slugSponsor(nom)]?.logo;
  if (im) return `<img class="cf-logo" src="${im}" alt="" style="max-height:${taille}px">`;
  const ini = String(nom || "?").split(/[\s&]+/).filter(Boolean).slice(0, 2).map((m) => m[0].toUpperCase()).join("");
  return `<span class="cf-mono" style="width:${taille}px;height:${taille}px">${esc(ini)}</span>`;
}
/** Petite photo de profil d'une star (défis, confirmations). */
function photoStar(id, taille = 22) {
  const st = (S.snap?.campagne?.stars || []).find((x) => x.id === id);
  return st && typeof igPortrait === "function" ? `<span class="photo-star" data-star-profil="${esc(st.id)}" role="button" title="${esc(st.nom)} · clic : voir son profil Altigram">${igPortrait(st, taille)}</span>` : "";
}
// v0.8 : clic sur la photo d'une star (défis, confirmations…) : son profil dans Altigram
document.addEventListener("click", (e) => {
  const ph = e.target.closest("[data-star-profil]"); if (!ph) return;
  e.preventDefault(); e.stopPropagation();
  const id = ph.dataset.starProfil;
  $("#modale").hidden = true;
  S.ig = S.ig || { page: "feed" }; S.igVusStars?.add(id); S.ig.page = "star:" + id; S.sigContenu = "";
  if (typeof chargerImagesStars === "function") chargerImagesStars().then(() => rendreTout(true));
  allerOnglet("reseau");
}, true);
/** Contact greffé à une confirmation (défi d'un influenceur) : petite photo, nom, et sa phrase d'incitation en citation. */
function blocContact(c) {
  if (!c) return "";
  const st = (S.snap?.campagne?.stars || []).find((x) => x.id === c.id); if (!st) return "";
  const dm = (st.dm || []).slice().reverse().find((m) => m.texte && !m.moi);
  const cit = String(c.citation || dm?.texte || "").replace(/^«\s*|\s*»$/g, "");
  return `<div class="cf-contact"><div class="cf-contact-qui">${igPortrait(st, 24)}<span><b>${esc(st.nom)}</b> ${esc(tr("confirm.propose_defi"))}</span></div>
    ${cit ? `<blockquote>${esc(cit)}</blockquote>` : ""}</div>`;
}
function confirmer(o) {
  return new Promise((resoudre) => {
    let el = document.getElementById("confirm");
    if (!el) { el = document.createElement("div"); el.id = "confirm"; document.body.appendChild(el); }
    const origine = S.dernierClic?.b;   // bouton d'origine : il garde sa roue d'attente une fois confirmé
    const st = o.qui ? (S.snap?.campagne?.stars || []).find((x) => x.id === o.qui) : null;
    const tete = st ? `<div class="cf-qui">${igPortrait(st, 44)}<div><b>${esc(st.nom)}</b><small>@${esc(st.pseudo || st.id)}</small></div></div>`
      : o.officiel ? `<div class="cf-entete">${logoSponsor(o.officiel)}<b>${esc(o.officiel)}</b></div>` : "";
    el.className = st ? "contact" : o.officiel ? "officiel" : "";
    el.style.setProperty("--cf-accent", o.accent || "");
    el.innerHTML = `<div class="cf-boite" role="dialog" aria-modal="true" aria-labelledby="cf-titre">${tete}
      <div class="cf-titre" id="cf-titre">${o.titre}</div>${o.texte ? `<div class="cf-texte">${o.texte}</div>` : ""}${blocContact(o.contact)}
      ${o.officiel ? `<div class="cf-signature"><span>${esc(tr("confirm.lu_approuve"))}</span><i>${esc(S.snap?.campagne?.pilote_nom || "")}</i></div>` : ""}
      <div class="cf-boutons"><button class="cf-non">${esc(o.annuler || tr("confirm.annuler"))}</button><button class="cf-oui ${o.danger ? "danger" : "primaire"}">${esc(o.ok || (o.officiel ? tr("confirm.signer") : tr("confirm.confirmer")))}</button></div></div>`;
    el.hidden = false;
    const clavier = (e) => {
      if (e.key === "Escape") { e.stopPropagation(); e.preventDefault(); fin(false); }
      else if (e.key === "Enter") { e.preventDefault(); fin(true); }
    };
    const fin = (v) => {
      el.hidden = true; document.removeEventListener("keydown", clavier, true);
      if (v && origine) S.dernierClic = { b: origine, t: performance.now() };
      resoudre(v);
    };
    document.addEventListener("keydown", clavier, true);
    el.querySelector(".cf-oui").onclick = () => fin(true);
    el.querySelector(".cf-non").onclick = () => fin(false);
    el.onmousedown = (e) => { if (e.target === el) fin(false); };
    el.querySelector(".cf-oui").focus();
  });
}
