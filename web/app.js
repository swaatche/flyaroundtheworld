"use strict";

// =================================================================== état et utilitaires
const S = {
  meta: null, snap: null, route: null, routeId: null, T: [], dest: [], onglet: "itineraire", vue: "etape",
  cal: null, calMois: null, calSel: null, attente: 0,
  lanc: { etape: 1, pays: [], code: null, depart: null, avion: "c172", diff: "standard", pilote: "", apercu: null, boucle: null, sponsor: null, calcul: false, exclus: [] },
  survol: null, captureSel: null, sponsorise: false, legende: "", apercuPub: null, filtre: "journal",
  sigPhase: "", sigContenu: "", segId: null, plein: null, nuits: 1, pret: 1000, meteoLive: false,
};
const $ = (s) => document.querySelector(s);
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
const ONGLETS = [["itineraire", "Itinéraire"], ["avion", "Avion"], ["pilote", "Pilote"], ["sponsors", "Sponsors"], ["bureau", "Bureau"],
  ["reseau", "Réseau"], ["calendrier", "Calendrier"], ["journal", "Journal"]];

// retour visuel : le bouton cliqué affiche une petite roue tant que l'action envoyée au serveur n'a pas répondu
// (repéré par son id ou son premier attribut data-*, pour survivre au re-rendu du panneau)
document.addEventListener("click", (e) => { const b = e.target.closest("button"); if (b && !b.closest(".ig")) S.dernierClic = { b, t: performance.now() }; }, true);
function cleBouton(b) {
  if (b.id) return "#" + CSS.escape(b.id);
  const d = [...b.attributes].find((a) => a.name.startsWith("data-"));
  return d ? `[${d.name}="${CSS.escape(d.value)}"]` : null;
}
S.charges = new Map();   // clé -> nombre de requêtes en cours
function marquerCharges() {
  document.querySelectorAll(".en-charge").forEach((b) => { const k = cleBouton(b); if (!k || !S.charges.has(k)) b.classList.remove("en-charge"); });
  S.charges.forEach((_, k) => document.querySelectorAll(k).forEach((b) => b.classList.add("en-charge")));
}
new MutationObserver(() => { if (S.charges?.size) marquerCharges(); }).observe(document.body, { childList: true, subtree: true });
async function api(path, body) {
  let cle = null;
  const dc = S.dernierClic;
  if (body !== undefined && dc && performance.now() - dc.t < 600) {
    cle = cleBouton(dc.b);
    if (cle) { S.charges.set(cle, (S.charges.get(cle) || 0) + 1); dc.b.classList.add("en-charge"); }
    S.dernierClic = null;
  }
  try {
    const r = await fetch(path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) { toast(j.detail || "Erreur"); throw new Error(j.detail); }
    return j;
  } finally {
    if (cle) { const n = S.charges.get(cle) - 1; if (n > 0) S.charges.set(cle, n); else S.charges.delete(cle); marquerCharges(); }
  }
}
function toast(msg, info) {
  const t = $("#toast"); t.textContent = msg; t.hidden = false; t.className = info ? "info" : "";
  clearTimeout(toast.t); toast.t = setTimeout(() => (t.hidden = true), 4500);
}
async function act(nom, body = {}) {
  try { const r = await api("/api/action/" + nom, body); S.sigPhase = S.sigContenu = ""; return r; } catch (e) { return null; }
}
async function agir(path, body) {
  try { const r = await api(path, body ?? {}); S.sigPhase = S.sigContenu = ""; return r; } catch (e) { return null; }
}
// écran de chargement (démarrage de l'appli, lancement du tour)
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
function modale(html) { $("#modale-boite").classList.remove("ig-modale", "large", "lettre-boite"); $("#modale-boite").innerHTML = html; $("#modale").hidden = false; }
$("#modale").onclick = (e) => { if (e.target.id === "modale") $("#modale").hidden = true; };
const stocker = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* */ } };
const lireStock = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } };

// =================================================================== panneau redimensionnable
(function () {
  const sep = $("#separateur");
  const w = parseInt(lireStock("tdm-largeur") || "", 10);
  if (w >= 360) document.documentElement.style.setProperty("--largeur-panneau", w + "px");
  sep.onpointerdown = (e) => {
    sep.setPointerCapture(e.pointerId); sep.classList.add("actif"); document.body.classList.add("redim");
    const move = (ev) => {
      const larg = Math.max(360, Math.min(window.innerWidth * 0.7, window.innerWidth - ev.clientX));
      document.documentElement.style.setProperty("--largeur-panneau", larg + "px");
    };
    const up = () => {
      sep.classList.remove("actif"); document.body.classList.remove("redim");
      sep.removeEventListener("pointermove", move); sep.removeEventListener("pointerup", up);
      stocker("tdm-largeur", parseInt(getComputedStyle(document.documentElement).getPropertyValue("--largeur-panneau"), 10));
      carte.invalidateSize();
    };
    sep.addEventListener("pointermove", move); sep.addEventListener("pointerup", up);
  };
})();

// =================================================================== carte
const carte = L.map("carte", { zoomControl: true, attributionControl: true, doubleClickZoom: false }).setView([50, 0], 3);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>', maxZoom: 18, className: "tuiles-sombres",
}).addTo(carte);
// contraintes géographiques (data/geographie.json) : sous les autres calques
const calqueGeo = L.layerGroup().addTo(carte);
async function dessinerGeographie() {
  let g; try { g = await api("/api/geographie"); } catch (e) { return; }
  const styles = {
    zones_interdites: { color: "#d9534f", weight: 1, dashArray: "4 3", fillColor: "#d9534f", fillOpacity: 0.13 },
    massifs: { color: "#a9825a", weight: 1, fillColor: "#a9825a", fillOpacity: 0.12 },
    deserts: { color: "#e3c27a", weight: 1, opacity: 0.45, dashArray: "1 5", lineCap: "round", fillColor: "#e3c27a", fillOpacity: 0.09 },
  };
  const info = {
    zones_interdites: (z) => `<b>⛔ ${esc(z.nom)}</b><br>${esc(z.motif)} : survol interdit (amende)${z.plafond_ft != null ? `<br>${z.plancher_ft ? n0(z.plancher_ft) + " ft" : "sol"} → ${z.plafond_ft >= 99999 ? "illimité" : z.plafond_ft >= 18000 ? "FL" + Math.round(z.plafond_ft / 100) : n0(z.plafond_ft) + " ft"}` : ""}`,
    massifs: (z) => `<b>▲ ${esc(z.nom)}</b><br>franchissement vers ${n0(z.plancher_ft)} ft`,
    deserts: (z) => `<b>☀ ${esc(z.nom)}</b><br>désert : kit désert exigé au-delà de ${n0(g.deserts_seuil_nm || 100)} NM de survol continu`,
  };
  for (const type of ["deserts", "massifs", "zones_interdites"]) {
    for (const z of g[type] || []) for (const k of [-360, 0, 360]) {
      const forme = z.centre ? L.circle([z.centre[0], z.centre[1] + k], { radius: z.rayon_nm * 1852, ...styles[type], interactive: true })
        : L.polygon((z.polys || [z.poly]).map((r) => r.map(([la, lo]) => [la, lo + k])), { ...styles[type], interactive: true });
      forme.bindTooltip(info[type](z), { sticky: true });   // déserts dessinés en premier : massifs et zones interdites restent prioritaires au survol
      forme.addTo(calqueGeo);
    }
  }
}
dessinerGeographie();
const C = {};
["base", "edition", "etapes", "options", "choisi", "pos", "avion"].forEach((k) => (C[k] = L.layerGroup().addTo(carte)));
let marqAvion = null;

function deroule(points, ref) {
  const out = []; let prev = ref ?? null;
  for (const [la, lo] of points) {
    let l = lo;
    if (prev !== null) { while (l - prev > 180) l -= 360; while (l - prev < -180) l += 360; }
    out.push([la, l]); prev = l;
  }
  return out;
}
const normLon = (l) => ((((l + 180) % 360) + 360) % 360) - 180;
/** Place un point sur la copie de longitude la plus proche du tracé déroulé courant. */
function placer(lat, lon, T = S.T) {
  // En campagne, le tour commence et finit au même endroit : le tracé déroulé y passe deux fois (à 360° d'écart).
  // On place donc ce qui concerne la position actuelle sur la copie de longitude de l'étape en cours.
  if (T === S.T && S.lonRef != null) {
    let l = lon; while (l - S.lonRef > 180) l -= 360; while (l - S.lonRef < -180) l += 360;
    return [lat, l];
  }
  if (!T.length) return [lat, lon];
  let best = [lat, lon], bd = Infinity;
  for (const k of [0, -360, 360, -720, 720]) {
    const l = lon + k;
    for (let i = 0; i < T.length; i += 3) {
      const d = (T[i][0] - lat) ** 2 + (T[i][1] - l) ** 2;
      if (d < bd - 1e-6) { bd = d; best = [lat, l]; }
    }
  }
  return best;
}
const icone = (html, taille) => L.divIcon({ className: "icone-centre", html, iconSize: [taille, taille], iconAnchor: [taille / 2, taille / 2] });

function dessinerTour(route, atteintes, infos) {
  C.base.clearLayers(); C.etapes.clearLayers();
  if (!route) return;
  S.T = deroule(route.trace);
  const enCampagne = S.snap?.campagne?.statut === "en_cours" && !S.forceNouvelle;
  S.Tet = deroule(route.etapes.map((e) => [e.lat, e.lon]), S.T.length ? S.T[0][1] : null);   // longitudes déroulées des étapes
  S.lonRef = enCampagne ? S.Tet[Math.min(Math.max((atteintes || 1) - 1, 0), S.Tet.length - 1)][1] : null;
  if (enCampagne) {
    // Tracé théorique en tirets, étape par étape ; le segment dont l'itinéraire est engagé n'en a plus besoin.
    // Segments déjà réalisés : l'itinéraire réellement choisi, dans le même style en tirets.
    const seg = S.snap.campagne.segment; const sauter = seg?.choix ? seg.index : null;
    const faits = Object.fromEntries((S.snap.campagne.segments || []).filter((x) => x.trace?.length > 1).map((x) => [x.index, x.trace]));
    for (let i = 1; i < route.etapes.length; i++) {
      if (i === sauter) continue;
      const a = route.etapes[i - 1], b = route.etapes[i];
      const brut = faits[i] || gcLigne([a.lat, a.lon], [b.lat, b.lon]);
      const pts = deroule(brut, S.Tet[i - 1][1]);
      L.polyline(pts, { color: "#c9c2b4", weight: 1.5, opacity: 0.45, dashArray: "5 6", interactive: false }).addTo(C.base);
    }
  }
  const saisonsDef = S.lanc.apercu?.saisons || S.cal?.saisons_def || {};
  route.etapes.forEach((e, i) => {
    if (i === route.etapes.length - 1 && i > 0) return;
    const cls = i < atteintes ? "atteinte" : i === atteintes ? "suivante" : "";
    const inf = infos?.[i];
    const s = inf?.saisons?.[0];
    const style = s && saisonsDef[s] ? `style="--s:${saisonsDef[s].couleur}"` : "";
    const form = { simple: "formalite-d", permis: "formalite-p", permis_long: "formalite-pl" }[inf?.formalite] || "";
    const extra = `${s ? "saison" : ""} ${form}`;
    L.marker(S.Tet[i] || placer(e.lat, e.lon), { icon: icone(`<div class="marq-etape ${cls} ${extra}" ${style}></div>`, 16) })
      .bindTooltip(() => `Étape ${i} · ${esc(e.icao)} — ${esc(e.nom)}${rdvEtapeHtml(e.icao)}${inf ? `<br>prévue ${jjmm(inf.date)}` : ""}${s ? `<br>${esc(saisonsDef[s]?.nom || s)}` : ""}${inf?.formalite && inf.formalite !== "aucune" ? `<br>Entrée : ${FORMALITES[inf.formalite]}` : ""}`, { direction: "top" })
      .addTo(C.etapes);
  });
}

// ---------- édition du tracé (vision globale, avant le lancement)
// On attrape la ligne entre deux étapes et on la tire : elle s'accroche sur une ou plusieurs pistes en dur selon la distance.
// Un morceau devient rouge si sa portion sans terrain dépasse l'autonomie de l'avion choisi.
let DURS = null, GRILLE = null;
async function chargerAerodromes() {
  if (!DURS) DURS = await api("/api/aerodromes_durs");
  if (!GRILLE) {
    const tous = await api("/api/aerodromes_tous"); GRILLE = new Map();
    for (const [la, lo] of tous) { const k = Math.floor(la) + "|" + Math.floor(lo); if (!GRILLE.has(k)) GRILLE.set(k, []); GRILLE.get(k).push([la, lo]); }
  }
}
const RAD = Math.PI / 180;
function distNm(a, b) {
  const dp = (b[0] - a[0]) * RAD, dl = (b[1] - a[1]) * RAD;
  const h = Math.sin(dp / 2) ** 2 + Math.cos(a[0] * RAD) * Math.cos(b[0] * RAD) * Math.sin(dl / 2) ** 2;
  return 2 * 3440.065 * Math.asin(Math.min(1, Math.sqrt(h)));
}
function gcPoint(a, b, f) {
  const [p1, l1, p2, l2] = [a[0] * RAD, a[1] * RAD, b[0] * RAD, b[1] * RAD];
  const d = distNm(a, b) / 3440.065; if (d < 1e-9) return [a[0], a[1]];
  const A = Math.sin((1 - f) * d) / Math.sin(d), B = Math.sin(f * d) / Math.sin(d);
  const x = A * Math.cos(p1) * Math.cos(l1) + B * Math.cos(p2) * Math.cos(l2);
  const y = A * Math.cos(p1) * Math.sin(l1) + B * Math.cos(p2) * Math.sin(l2);
  const z = A * Math.sin(p1) + B * Math.sin(p2);
  return [Math.atan2(z, Math.hypot(x, y)) / RAD, Math.atan2(y, x) / RAD];
}
function gcLigne(a, b, pas = 20) {
  const n = Math.max(2, Math.ceil(distNm(a, b) / pas)); const out = [];
  for (let k = 0; k <= n; k++) out.push(gcPoint(a, b, k / n));
  return out;
}
function couvert(la, lo) {
  if (!GRILLE) return true;
  const dlo = Math.ceil(1 / Math.max(0.1, Math.cos(la * RAD)));
  for (let y = Math.floor(la) - 1; y <= Math.floor(la) + 1; y++)
    for (let x = Math.floor(lo) - dlo; x <= Math.floor(lo) + dlo; x++) {
      const lst = GRILLE.get(y + "|" + (((x + 180) % 360 + 360) % 360 - 180)); if (!lst) continue;
      for (const p of lst) if (distNm([la, lo], p) <= 40) return true;
    }
  return false;
}
/** Plus long saut inévitable entre deux points : chemin de terrain en terrain (tout type) minimisant le plus grand leg. */
function trouMax(a, b) {
  if (!GRILLE) return 0;
  const D = distNm(a, b); const mid = gcPoint(a, b, 0.5); const rayonDeg = (D * 0.65 + 60) / 60;
  const cells = new Map();
  const dlo = Math.ceil(rayonDeg / Math.max(0.15, Math.cos(mid[0] * RAD)));
  for (let y = Math.floor(mid[0] - rayonDeg); y <= Math.floor(mid[0] + rayonDeg); y++)
    for (let x = Math.floor(mid[1]) - dlo; x <= Math.floor(mid[1]) + dlo; x++) {
      const lst = GRILLE.get(y + "|" + (((x + 180) % 360 + 360) % 360 - 180)); if (!lst) continue;
      for (const p of lst) {
        if (distNm(a, p) + distNm(p, b) > D * 1.3 + 60) continue;
        const k = Math.floor(p[0] / 0.75) + "|" + Math.floor((p[1] * Math.max(0.2, Math.cos(p[0] * RAD))) / 0.75);
        if (!cells.has(k)) cells.set(k, p);
      }
    }
  const n = [a, ...cells.values(), b]; const N = n.length;
  const best = new Array(N).fill(Infinity), fait = new Array(N).fill(false); best[0] = 0;
  for (let it = 0; it < N; it++) {
    let i = -1, m = Infinity;
    for (let k = 0; k < N; k++) if (!fait[k] && best[k] < m) { m = best[k]; i = k; }
    if (i < 0 || i === N - 1) break;
    fait[i] = true;
    for (let j = 0; j < N; j++) if (!fait[j]) { const c = Math.max(m, distNm(n[i], n[j])); if (c < best[j]) best[j] = c; }
  }
  return Math.round(best[N - 1]);
}
function couleurTrou(t, portee) { return t > portee ? "#d9534f" : t > 0.8 * portee ? "#e0903c" : "#e8a33d"; }
function aerodromeProche(ll, rayon = 80) {
  if (!DURS) return null;
  const lon = normLon(ll.lng ?? ll[1]); const lat = ll.lat ?? ll[0]; const k = Math.cos(lat * RAD);
  let best = null, bd = Infinity;
  for (const a of DURS) {
    let dl = a[2] - lon; if (dl > 180) dl -= 360; if (dl < -180) dl += 360;
    const d = (a[1] - lat) ** 2 + (dl * k) ** 2;
    if (d < bd) { bd = d; best = a; }
  }
  const nm = Math.sqrt(bd) * 60;
  return best && nm <= rayon ? { icao: best[0], lat: best[1], lon: best[2], nom: best[3], nm } : null;
}
/** Étapes intermédiaires (≈ 500 NM) accrochées sur des pistes en dur entre deux points. */
function intermediaires(a, b) {
  const D = distNm(a, b); if (D <= 550) return [];
  const n = Math.ceil(D / 500); const out = [];
  for (let k = 1; k < n; k++) { const g = gcPoint(a, b, k / n); const p = aerodromeProche(g, 120); out.push(p ? [p.lat, p.lon, p] : [g[0], g[1], null]); }
  return out;
}
function dessinerMorceaux(groupe, chaine, portee, opts = {}) {
  // chaine : [[lat, lon, info?], ...] ; dessine chaque morceau coloré selon sa portion sans terrain
  let ref = placer(chaine[0][0], chaine[0][1])[1];
  const morceaux = [];
  for (let k = 1; k < chaine.length; k++) {
    const a = chaine[k - 1], b = chaine[k];
    const t = opts.trous?.[k] ?? trouMax(a, b);
    const pts = deroule(gcLigne(a, b), ref); ref = pts[pts.length - 1][1];
    const coul = couleurTrou(t, portee);
    const l = L.polyline(pts, { color: coul, weight: opts.poids || 3, opacity: 0.95, dashArray: opts.tirets || null, interactive: false }).addTo(groupe);
    if (t > 0.8 * portee && opts.etiquettes !== false) {
      const mid = pts[Math.floor(pts.length / 2)];
      L.marker(mid, { icon: L.divIcon({ className: "", html: `<div class="etiquette-trou" style="--c:${coul}">saut de ${t} NM${t > portee ? " > autonomie" : ""}</div>`, iconSize: [0, 0] }), interactive: false }).addTo(groupe);
    }
    morceaux.push({ pts, t, coul });
  }
  return morceaux;
}
const apercuDrag = L.layerGroup().addTo(carte);
let drag = null;
function demarrerDrag(info) { drag = info; carte.dragging.disable(); carte.getContainer().style.cursor = "grabbing"; }
let dragRaf = 0;
carte.on("mousemove", (e) => {
  if (!drag) return;
  drag.ll = e.latlng;
  if (dragRaf) return;
  dragRaf = requestAnimationFrame(() => {
    dragRaf = 0; if (!drag) return;
    const p = aerodromeProche(drag.ll); drag.cible = p;
    apercuDrag.clearLayers();
    const portee = S.lanc.apercu?.portee_pleine || 9999;
    const A = [drag.a.lat, drag.a.lon], B = [drag.b.lat, drag.b.lon];
    if (!p) {
      L.polyline([placer(A[0], A[1]), [drag.ll.lat, drag.ll.lng], placer(B[0], B[1])], { color: "#d9534f", weight: 3, dashArray: "6 6" }).addTo(apercuDrag);
      L.circleMarker([drag.ll.lat, drag.ll.lng], { radius: 6, color: "#d9534f" }).bindTooltip("Aucune piste en dur à moins de 80 NM", { permanent: true, direction: "right" }).addTo(apercuDrag);
      return;
    }
    const P = [p.lat, p.lon];
    const chaine = [A, ...intermediaires(A, P), [P[0], P[1], p], ...intermediaires(P, B), B];
    const morceaux = dessinerMorceaux(apercuDrag, chaine, portee, { poids: 4 });
    const pts = [morceaux[0].pts[0], ...morceaux.map((m) => m.pts[m.pts.length - 1])];
    chaine.slice(1, -1).forEach((x, k) => {
      const info = x[2]; const pt = pts[k + 1];
      L.marker(pt, { icon: icone(`<div class="marq-etape ${info === p ? "suivante" : "intermediaire"}"></div>`, info === p ? 16 : 12), interactive: false })
        .bindTooltip(info ? `${info.icao}${info === p ? "" : " (auto)"}` : "aucune piste en dur", { permanent: true, direction: "right", className: "etiquette-carte", offset: [8, 0] }).addTo(apercuDrag);
    });
    const pire = Math.max(...morceaux.map((m) => m.t));
    drag.bloquant = pire > portee;
  });
});
function finirDrag() {
  if (!drag) return;
  const d = drag; drag = null; apercuDrag.clearLayers(); carte.dragging.enable(); carte.getContainer().style.cursor = "";
  if (!d.ll) return; // simple clic (ou double-clic) : pas de déplacement
  if (!d.cible) { toast("Lâcher refusé : aucune piste en dur à proximité.", true); return; }
  const b = S.lanc.boucle; const pt = [d.cible.lat, d.cible.lon, 1];
  S.lanc.exclus = S.lanc.exclus.filter((x) => x !== d.cible.icao); // lâcher sur une étape supprimée la rétablit
  S.lanc.edite = true;
  if (d.type === "ligne") b.splice(d.seg.debut, Math.max(0, d.seg.fin - d.seg.debut), pt);
  else b[d.sommet] = pt;
  if (d.bloquant) toast("Attention : une portion dépasse l'autonomie de l'avion (en rouge).", true);
  recalculerTour();
}
carte.on("mouseup", finirDrag);
document.addEventListener("mouseup", () => { if (drag) finirDrag(); });

function dessinerEditeur() {
  C.edition.clearLayers();
  const ap = S.lanc.apercu; if (!ap) return;
  chargerAerodromes();
  const r = ap.route; const portee = ap.portee_pleine || 9999;
  const chaine = r.etapes.map((e) => [e.lat, e.lon]);
  const trous = Object.fromEntries(r.etapes.map((e, i) => [i, e.saut_max_nm || 0]));
  const morceaux = dessinerMorceaux(C.edition, chaine, portee, { poids: 3, trous });
  if (S.lanc.etape !== 1) return;   // étape 2 (pilote et sponsor) : le tracé reste affiché, mais n'est plus modifiable
  r.segments.forEach((seg) => {
    const m = morceaux[seg.segment - 1]; if (!m) return;
    const A = r.etapes[seg.segment - 1], B = r.etapes[seg.segment];
    const ligne = L.polyline(m.pts, { color: "#000", weight: 16, opacity: 0.01, className: "ligne-editable" }).addTo(C.edition);
    ligne.bindTooltip(`${esc(A.icao)} → ${esc(B.icao)} · ${n0(B.depuis_prec_nm)} NM · plus long saut inévitable ${n0(B.saut_max_nm)} NM${B.saut_de ? ` (${esc(B.saut_de)} → ${esc(B.saut_vers)})` : ""}<br>Tirer pour modifier le tour`, { sticky: true });
    ligne.on("mousedown", (e) => { L.DomEvent.stop(e); demarrerDrag({ type: "ligne", seg, a: A, b: B }); });
  });
  const pts = [morceaux[0]?.pts[0], ...morceaux.map((m) => m.pts[m.pts.length - 1])];
  r.etapes.forEach((e, i) => {
    if (i === 0 || i === r.etapes.length - 1) return;
    const imp = e.impose && e.sommet != null;
    const m = L.marker(pts[i], { icon: icone(`<div class="marq-etape ${imp ? "impose" : "editable"}"></div>`, imp ? 18 : 14), zIndexOffset: 600 })
      .bindTooltip(`Étape ${i} · ${esc(e.icao)} — ${esc(e.nom)}<br>${imp ? "Étape imposée : glisser pour déplacer, double-clic pour supprimer." : "Double-clic pour supprimer : ligne directe entre les étapes voisines."}`).addTo(C.edition);
    if (imp) m.on("mousedown", (ev) => { L.DomEvent.stop(ev); demarrerDrag({ type: "sommet", sommet: e.sommet, a: r.etapes[i - 1], b: r.etapes[i + 1] }); });
    m.on("dblclick", (ev) => {
      L.DomEvent.stop(ev); if (drag) { drag = null; apercuDrag.clearLayers(); carte.dragging.enable(); }
      supprimerEtape(r, i);
    });
  });
}
/** Supprime l'étape i : ligne directe entre ses voisines ; si elle est trop longue, étapes ajoutées près de cette ligne. */
function supprimerEtape(r, i) {
  const L_ = S.lanc; const et = r.etapes; const prev = et[i - 1], next = et[i + 1];
  const segA = r.segments.find((x) => x.segment === i), segB = r.segments.find((x) => x.segment === i + 1);
  if (!segA || !segB) return;
  const debut = segA.debut, fin = Math.max(debut, segB.fin);
  // Les voisines sont figées ; entre elles, le tracé devient une ligne directe. Si elle dépasse ≈ 550 NM,
  // le moteur pose lui-même des étapes sur des pistes en dur proches de cette ligne (jamais l'étape supprimée).
  const ancre = (e, k) => (e.impose || k === 0 || k === et.length - 1 ? [] : [[e.lat, e.lon, 1]]);
  L_.annuler = [...(L_.annuler || []), { boucle: JSON.parse(JSON.stringify(L_.boucle)), exclus: [...L_.exclus], icao: et[i].icao }].slice(-10);
  L_.boucle.splice(debut, Math.max(0, Math.min(fin, L_.boucle.length) - debut), ...ancre(prev, i - 1), ...ancre(next, i + 1));
  if (!L_.exclus.includes(et[i].icao)) L_.exclus.push(et[i].icao);
  L_.edite = true;
  const D = distNm([prev.lat, prev.lon], [next.lat, next.lon]);
  if (D > 550) toast(`${et[i].icao} supprimée : ${prev.icao} → ${next.icao} fait ${n0(D)} NM, des étapes sont ajoutées près de la nouvelle ligne.`, true);
  recalculerTour();
}
async function recalculerTour() {
  const L_ = S.lanc;
  L_.calcul = true; majAideCarte(); S.sigContenu = ""; rendreTout(true);
  try {
    const ap = await api("/api/apercu", { depart: L_.depart, avion: L_.avion, difficulte: L_.diff, boucle: L_.boucle, exclus: L_.exclus });
    const sel = L_.sponsor; L_.apercu = ap; L_.boucle = ap.route.points;
    if (!ap.sponsors.some((s) => s.id === sel)) L_.sponsor = null;
    dessinerTour(ap.route, 1, ap.infos_etapes); dessinerEditeur();
  } catch (e) { /* toast */ }
  L_.calcul = false; majAideCarte(); S.sigContenu = ""; rendreTout(true);
}
async function nouveauTour(recentrer) {
  const L_ = S.lanc; L_.boucle = null; L_.exclus = []; L_.annuler = []; L_.edite = false; L_.calcul = true; S.sigContenu = ""; rendreTout(true);
  try {
    const ap = await api("/api/apercu", { depart: L_.depart, avion: L_.avion, difficulte: L_.diff });
    L_.apercu = ap; L_.boucle = ap.route.points; L_.sponsor = null;
    dessinerTour(ap.route, 1, ap.infos_etapes); dessinerEditeur();
    if (recentrer) carte.fitBounds(L.latLngBounds(S.T).pad(0.05));
  } catch (e) { /* */ }
  L_.calcul = false; majAideCarte(); S.sigContenu = ""; rendreTout(true);
}
function majAideCarte() {
  const el = $("#aide-carte");
  const lancement = !S.snap?.campagne || S.snap.campagne.statut !== "en_cours" || S.forceNouvelle;
  if (lancement && S.lanc.etape === 1) {
    el.hidden = false;
    el.innerHTML = S.lanc.calcul ? "<b>Recalcul du tour…</b>" : "<b>Préparation du tour du monde.</b> Tirer la ligne entre deux étapes modifie l'itinéraire. Les étapes font environ 500 NM et chacune se compose de plusieurs legs. Trait rouge = un saut inévitable dépasse l'autonomie de l'avion ; orange = plus de 80 % de l'autonomie. Un double-clic sur une étape la supprime.";
  } else el.hidden = true;
}

// ---------- vision par étape (campagne)
// 🛂 entrée dans un pays avec douane ; 🚫🛂 entrée sans douane (amende) — même règle que le panneau Itinéraire
// Itinéraire engagé : les entrées dans un pays sont recalculées en tenant compte des escales sautées (ou à sauter),
// avec la même règle que le serveur (Schengen et territoires douaniers communs exemptés).
function douaneRequise(a, b) {
  if (!a || !b || a === b || a === "??" || b === "??") return false;
  const d = S.meta?.douane || {}; const sch = new Set(d.schengen || []);
  if ((d.territoires || []).some((t) => t.includes(a) && t.includes(b))) return false;
  return !(sch.has(a) && sch.has(b));
}
function entreesPays(o, seg) {
  if (!o || !seg || seg.choix !== o.id || !S.meta?.douane) return new Set(o?.douanes || []);   // règle Schengen pas encore reçue : liste du serveur
  const sautees = escalesSautees(o, seg);
  let pays = (S.route?.etapes || []).find((x) => x.icao === seg.de)?.pays;
  if (!pays) return new Set(o.douanes || []);
  const out = new Set();
  for (const e of o.etapes) {
    if (sautees.has(e.icao)) continue;
    if (douaneRequise(pays, e.pays)) out.add(e.icao);
    pays = e.pays;
  }
  return out;
}
// rendez-vous datés (fans, presse, sponsor) sur une escale de l'itinéraire engagé
const rdvIci = (icao) => (S.snap?.campagne?.rendezvous || []).filter((r) => r.icao === icao && r.statut === "prevu");
const iconeRdv = (icao) => rdvIci(icao).map((r) => " " + r.icone).join("");
// rendez-vous à un terrain pour la carte : confirmés, ou annoncés sur un itinéraire proposé (o : un seul itinéraire)
// rendez-vous d'une étape fixe au survol : avant le choix, seulement ceux de l'itinéraire survolé ou sélectionné ;
// sans itinéraire désigné, chacun avec le nom de son itinéraire ; après l'engagement, ceux confirmés
function rdvEtapeHtml(icao) {
  const c = S.snap?.campagne; const seg = c?.segment;
  const ligne = (r, pre = "") => `<br>📅 ${pre}${esc(r.titre)} le ${jjmm(r.date)}`;
  if (!seg || seg.choix) { const l = rdvIci(icao); return l.length ? " 📅" + l.map((r) => ligne(r)).join("") : ""; }
  const id = S.survol || S.selItin;
  if (id) { const l = (c.rdv_options?.[id] || []).filter((r) => r.icao === icao); return l.length ? " 📅" + l.map((r) => ligne(r)).join("") : ""; }
  const parOpt = seg.options.map((o) => [o, (c.rdv_options?.[o.id] || []).filter((r) => r.icao === icao)]).filter(([, l]) => l.length);
  return parOpt.length ? " 📅" + parOpt.map(([o, l]) => l.map((r) => ligne(r, `${esc(o.nom)} : `)).join("")).join("") : "";
}
const rdvCarte = (icao, o) => {
  const c = S.snap?.campagne; const ro = c?.rdv_options || {};
  const prevus = (o ? ro[o.id] || [] : Object.values(ro).flat()).filter((r) => r.icao === icao);
  return [...rdvIci(icao), ...prevus.filter((p) => !rdvIci(icao).some((r) => r.id === p.id))];
};
const iconeDouane = (o, e, seg) => (entreesPays(o, seg).has(e.icao) ? (e.douane || e.icao === seg?.vers ? " 🛂" : " 🚫🛂") : "");
function dessinerSegment() {
  C.options.clearLayers(); C.choisi.clearLayers();
  const c = S.snap?.campagne; const seg = c?.segment; if (!seg || c.statut !== "en_cours") return;
  const ref = placer(c.position.lat, c.position.lon)[1];
  if (S.selItinSeg !== seg.index) { S.selItin = null; S.selItinSeg = seg.index; }
  if (!seg.choix) {
    // Lignes et escales créées une seule fois ; survol et sélection ne font que changer leur style
    // (recréer la ligne sous le pointeur au survol empêchait le clic d'aboutir).
    S.itinCalques = {};
    // dates du segment sur la carte : départ (aujourd'hui, heure locale) et étape fixe d'arrivée (date prévue au planning)
    const etiquetteDate = (ll, txt) => L.marker(ll, { interactive: false, icon: L.divIcon({ className: "", html: "", iconSize: [0, 0] }) })
      .bindTooltip(txt, { permanent: true, direction: "left", className: "etiquette-carte etiquette-date", offset: [-8, 0] }).addTo(C.options);
    S.etiqDepart = c.heure_locale ? etiquetteDate(placer(c.position.lat, c.position.lon), `Départ ${jjmm(c.heure_locale.slice(0, 10))}`) : null;
    const B = seg.options[0]?.etapes?.[seg.options[0].etapes.length - 1];
    S.etiqArrivee = B ? etiquetteDate(deroule([[B.lat, B.lon]], ref)[0], texteArrivee() || "") : null;
    majEtiqArrivee();
    seg.options.forEach((o) => {
      const pts = deroule(o.trace, ref);
      const ligne = L.polyline(pts, { color: PROFILS_HEX[o.id], weight: 3, opacity: 0.45, dashArray: "8 7" }).addTo(C.options);
      ligne.bindTooltip(`<b>${o.nom}</b> · ${n0(o.distance_nm)} NM · ${o.legs} leg${o.legs > 1 ? "s" : ""}<br>Objectif : ${esc(o.objectif.titre)} (+${n0(o.objectif.recompense_eur)} €)<br><i>Clic : sélectionner</i>`, { sticky: true });
      ligne.on("mouseover", () => survoler(o.id)); ligne.on("mouseout", () => survoler(null));
      ligne.on("click", (ev) => { L.DomEvent.stop(ev); selectionnerItin(o.id); allerOnglet("itineraire"); setTimeout(() => document.getElementById("opt-" + o.id)?.scrollIntoView({ behavior: "smooth", block: "center" }), 50); });
      const escales = L.layerGroup();
      o.etapes.slice(0, -1).forEach((e, k) => {
        // escales non interactives : le pointeur traverse jusqu'au tracé (sinon apparition/disparition au survol = clic perdu)
        L.marker(pts[k + 1], { interactive: false, icon: icone(`<div class="marq-escale ${e.dur ? "" : "herbe"}" style="--c:${PROFILS_HEX[o.id]}"></div>`, 12) })
          .bindTooltip(esc(e.icao) + iconeDouane(o, e, seg) + (rdvCarte(e.icao, o).length ? " 📅" : "") + (marqueObjectif(o.objectif, e.icao) ? " 🎯" : ""), { permanent: true, direction: "right", className: "etiquette-carte", offset: [6, 0], interactive: false }).addTo(escales);
      });
      S.itinCalques[o.id] = { ligne, escales };
    });
    majStyleItin();
  } else {
    const o = seg.options.find((x) => x.id === seg.choix); const coul = PROFILS_HEX[o.id];
    const pts = deroule(o.trace, ref);
    const sautees = escalesSautees(o, seg);
    // tracé prévu en léger pointillé, puis le tracé effectif (sans les escales sautées) en trait plein
    if (sautees.size) L.polyline(pts, { color: coul, weight: 2, opacity: 0.35, dashArray: "4 6", interactive: false }).addTo(C.choisi);
    L.polyline(pts.filter((p, k) => k === 0 || !sautees.has(o.etapes[k - 1].icao)), { color: coul, weight: 3, opacity: 0.9 }).addTo(C.choisi);
    let prochaine = c.prochaine_escale?.icao;
    if (sautees.has(prochaine)) prochaine = o.etapes.find((e) => !sautees.has(e.icao) && !seg.suivi.visites.includes(e.icao))?.icao;
    o.etapes.slice(0, -1).forEach((e, k) => {
      const fait = seg.suivi.visites.includes(e.icao);
      const cls = `${fait ? "fait" : ""} ${e.icao === prochaine ? "prochaine" : ""} ${e.dur ? "" : "herbe"} ${sautees.has(e.icao) ? "sautee" : ""}`;
      L.marker(pts[k + 1], { icon: icone(`<div class="marq-escale ${cls}" style="--c:${coul}"></div>`, 14) })
        .bindTooltip(icaoHtml(e.icao) + iconeDouane(o, e, seg) + (rdvIci(e.icao).length ? " 📅" : "") + (marqueObjectif(seg.objectif, e.icao) ? " 🎯" : ""), { permanent: true, direction: "right", className: "etiquette-carte", offset: [6, 0], interactive: true }).addTo(C.choisi);
    });
  }
}
/** Estimation carburant du prochain leg (destination déclarée, sinon prochaine escale) :
 *  vol à la vitesse de croisière + 12 min de roulage/montée, plus la réserve réglementaire de 45 min. */
function estimLeg(c) {
  const pe = c.prochaine_escale; const dest = (c.phase === "rituel" && c.rituel?.destination) || S.destChoisie || pe?.icao;
  if (!dest) return null;
  const d = S.dest?.find((x) => x.icao === dest)?.distance_nm
    ?? (pe && pe.icao === dest ? distNm([c.position.lat, c.position.lon], [pe.lat, pe.lon]) : null);
  if (d == null) return null;
  const av = c.avion; const h = d / av.vitesse_kt + 0.2;
  const vol = h * av.conso_l_h, reserve = 0.75 * av.conso_l_h, besoin = vol + reserve;
  return { dest, d, h, vol, reserve, besoin, ok: (c.carburant_total_l || 0) >= besoin };
}
// carburant : stocké en litres, affiché en litres ou en gallons US (huile : quarts US)
const GAL_L = 3.785411784, QT_L = 0.946352946;
const uCarb = () => S.snap?.campagne?.unite_carburant || "L";
const vol = (l) => (uCarb() === "gal" ? `${n0((+l || 0) / GAL_L)} gal` : `${n0(+l || 0)} L`);
const vol1 = (l) => (uCarb() === "gal" ? `${((+l || 0) / GAL_L).toFixed(1)} gal` : `${(+l || 0).toFixed(1)} L`);
const prixVol = (p) => (uCarb() === "gal" ? `${(p * GAL_L).toFixed(2)} €/gal` : `${p.toFixed(2)} €/L`);
const consoH = (lh) => (uCarb() === "gal" ? `${(lh / GAL_L).toFixed(1)} gal/h` : `${lh} L/h`);
const huileVol = (l) => (uCarb() === "gal" ? `${((+l || 0) / QT_L).toFixed(1)} qt` : `${(+l || 0).toFixed(1)} L`);
const hm = (h) => `${Math.floor(h)} h ${String(Math.round((h % 1) * 60)).padStart(2, "0")}`;
function blocEstimLeg(c, court) {
  const e = estimLeg(c); if (!e) return "";
  return `<div class="estim-leg ${e.ok ? "ok" : "manque"}">⛽ Leg vers ${icaoHtml(e.dest)} : ${n0(e.d)} NM · ≈ ${hm(e.h)} · carburant ≈ <b>${vol(e.vol)}</b> + réserve 45 min ${vol(e.reserve)} = <b>${vol(e.besoin)}</b>
    ${court ? "" : ` · à bord ${vol(c.carburant_total_l || 0)}`}${e.ok ? "" : ` — <b>manque ${vol(e.besoin - (c.carburant_total_l || 0))}</b>`}</div>`;
}
/** Repère d'objectif pour une escale : tronçon désigné (arrivée du leg) ou escale cible. */
const TYPES_RDV_NOM = { fans: "Rendez-vous avec des fans", presse: "Rendez-vous presse", sponsor: "Rendez-vous sponsor" };
function marqueObjectif(obj, icao) {
  const cd = obj?.condition; if (!cd || obj.archive) return "";
  if (cd.vers === icao) return `🎯 Objectif sur le leg ${esc(cd.de)} → ${esc(cd.vers)} : ${esc(obj.titre)}`;
  if (cd.cible === icao) return `🎯 Objectif à cette escale : ${esc(obj.titre)}`;
  return "";
}
/** Escales sautées : avant la dernière escale visitée, sans y avoir atterri. */
function escalesSautees(o, seg) {
  const vis = seg.suivi.visites; let dernier = -1;
  o.etapes.forEach((e, k) => { if (vis.includes(e.icao)) dernier = k; });
  const out = new Set(o.etapes.filter((e, k) => k < dernier && !vis.includes(e.icao)).map((e) => e.icao));
  // Escales que la destination déclarée fait sauter (choix dans la liste, rituel ou vol en cours)
  S.aSauter = new Set();
  const c = S.snap?.campagne;
  const dest = c?.phase === "vol" ? c.leg?.prevu : c?.phase === "rituel" ? c.rituel?.destination : S.destChoisie;
  const kDest = dest ? o.etapes.findIndex((e) => e.icao === dest) : -1;
  if (kDest > dernier + 1) o.etapes.forEach((e, k) => { if (k > dernier && k < kDest && !vis.includes(e.icao)) { out.add(e.icao); S.aSauter.add(e.icao); } });
  return out;
}
function majStyleItin() {
  const actif = S.survol || S.selItin;   // le survol prime ; sinon l'itinéraire sélectionné reste en gras
  for (const [id, k] of Object.entries(S.itinCalques || {})) {
    const on = id === actif;
    k.ligne.setStyle({ weight: on ? 5 : 3, opacity: on ? 0.95 : 0.45 });
    if (on) { if (!C.options.hasLayer(k.escales)) k.escales.addTo(C.options); }   // pas de bringToFront ici : déplacer le tracé sous le pointeur annule le clic
    else if (C.options.hasLayer(k.escales)) C.options.removeLayer(k.escales);
  }
}
// date d'arrivée sur la carte : celle de l'itinéraire survolé ou sélectionné (estimée), sinon la date prévue au planning
function texteArrivee() {
  const c = S.snap?.campagne; const id = S.survol || S.selItin;
  const o = id && c?.segment?.options?.find((x) => x.id === id);
  return o?.arrivee_estimee ? `Arrivée ≈ ${jjmm(o.arrivee_estimee)} (${o.nom})` : null;
}
// dates de départ et d'arrivée : seulement quand un itinéraire est survolé ou sélectionné
function majEtiqArrivee() {
  const t = texteArrivee();
  [S.etiqDepart, S.etiqArrivee].forEach((m) => m?.getTooltip()?.setOpacity(t ? 0.9 : 0));
  if (t) S.etiqArrivee?.setTooltipContent(t);
}
function survoler(id) {
  if (S.survol === id) return;
  S.survol = id; majStyleItin(); majEtiqArrivee();
  document.querySelectorAll(".option").forEach((el) => el.classList.toggle("survol", el.dataset.id === id));
}
/** Clic sur un itinéraire (carte ou fiche) : il reste en gras jusqu'au choix d'un autre. L'engagement se fait toujours par le bouton. */
function selectionnerItin(id) {
  S.selItin = id; S.survol = null; majStyleItin(); majEtiqArrivee();
  setTimeout(() => S.itinCalques?.[id]?.ligne.bringToFront(), 0);   // au premier plan, une fois le clic traité
  document.querySelectorAll(".option").forEach((el) => { el.classList.toggle("selection", el.dataset.id === id); el.classList.remove("survol"); });
}
function dessinerPosition() {
  C.pos.clearLayers();
  const c = S.snap?.campagne; if (!c || S.forceNouvelle) return;
  L.marker(placer(c.position.lat, c.position.lon), { icon: icone('<div class="marq-pos"></div>', 14) }).bindTooltip(`${esc(c.pilote_nom)} · ${esc(c.position.icao)}`).addTo(C.pos);
}
function dessinerAvion(tel) {
  if (!tel || !S.snap?.campagne || S.forceNouvelle) { C.avion.clearLayers(); marqAvion = null; return; }
  const ll = placer(tel.lat, tel.lon);
  // Silhouette dessinée nez vers le haut (nord), tournée selon le cap vrai de l'avion.
  if (!marqAvion) marqAvion = L.marker(ll, { icon: icone('<div class="marq-avion"><svg viewBox="0 0 24 24"><path d="M12 2c.8 0 1.3.9 1.3 2v5.2l7.7 4.6v2l-7.7-2.3v4.6l2.2 1.7V21L12 20l-3.5 1v-1.2l2.2-1.7v-4.6L3 15.8v-2l7.7-4.6V4c0-1.1.5-2 1.3-2z"/></svg></div>', 26), interactive: false, zIndexOffset: 1000 }).addTo(C.avion);
  else marqAvion.setLatLng(ll);
  const el = marqAvion.getElement()?.querySelector(".marq-avion");
  if (el && tel.cap_deg != null) el.style.transform = `rotate(${tel.cap_deg}deg)`;
}
function cadrer() {
  const c = S.snap?.campagne; if (!c) return;
  document.querySelectorAll("#vue-carte button").forEach((b) => b.classList.toggle("actif", b.dataset.vue === S.vue));
  if (S.vue === "globale") { if (S.T.length) carte.fitBounds(L.latLngBounds(S.T).pad(0.05)); return; }
  const ref = placer(c.position.lat, c.position.lon)[1];
  const pts = [placer(c.position.lat, c.position.lon)];
  c.segment?.options.forEach((o) => deroule(o.trace, ref).forEach((p) => pts.push(p)));
  if (pts.length < 2 && c.prochaine_etape) pts.push(placer(c.prochaine_etape.lat, c.prochaine_etape.lon));
  carte.fitBounds(L.latLngBounds(pts).pad(0.25), { maxZoom: 9 });
}
document.querySelectorAll("#vue-carte button").forEach((b) => (b.onclick = () => { S.vue = b.dataset.vue; cadrer(); }));

// =================================================================== barre du haut
function majBarre() {
  const snap = S.snap; const c = snap?.campagne; const sim = snap?.sim || {};
  const se = $("#sim-etat"); se.classList.toggle("on", !!sim.connecte);
  se.querySelector("span").textContent = (sim.nom || "Simulateur") + (sim.connecte ? "" : " — déconnecté");
  const set = (id, txt, cls = "") => { const el = $(id); el.textContent = txt; el.className = "val " + cls; };
  const ids = ["#v-jour", "#v-horloge", "#v-fatigue", "#v-planning", "#v-treso", "#v-noto", "#v-followers", "#v-serieux"];
  if (!c || c.statut !== "en_cours" || S.forceNouvelle) { ids.forEach((s) => set(s, "—")); return; }
  const dec = c.decalage_local >= 0 ? "+" + c.decalage_local : c.decalage_local;
  set("#v-jour", `J${c.jour_campagne} · ${c.etape_suivante - 1}/${c.nb_etapes}`);
  set("#v-horloge", `${hhmm(c.heure_locale.replace(" ", "T"))} UTC${dec}`);
  const fa = c.pilote.fatigue; const sf = c.seuils_fatigue || { alerte: 70, interdit: 90 };
  const clsFa = fa >= sf.interdit ? "compromis" : fa >= sf.alerte ? "serre" : "ok";
  const vf = $("#v-fatigue"); vf.className = "val barre-fatigue " + clsFa;
  vf.innerHTML = `<span class="rail"><i style="width:${Math.max(0, Math.min(100, fa))}%"></i><b style="left:${sf.alerte}%"></b><b style="left:${sf.interdit}%"></b></span><small>${Math.round(fa)}</small>`;
  vf.title = fa >= sf.interdit ? "Décollage interdit : repos obligatoire" : fa >= sf.alerte ? "Fatigue élevée : repos conseillé" : "Pilote en forme";
  const r = c.retard; set("#v-planning", r <= 0 ? "à l'heure" : `+${r} j`, r <= 1 ? "ok" : r <= 3 ? "serre" : "compromis");
  set("#v-treso", eur(c.tresorerie), c.tresorerie < 0 ? "neg" : "");
  set("#v-noto", `${Math.round(c.jauges.notoriete)}/100`);
  set("#v-followers", kfmt(c.social.followers));
  set("#v-serieux", `${Math.round(c.jauges.serieux)}/100`, c.jauges.serieux < 30 ? "neg" : "");
}

// =================================================================== carte de phase
function phaseSol(c) {
  const ad = c.aerodrome || {}; const seg = c.segment; const pe = c.prochaine_escale;
  let action;
  if (c.blocage) action = `<div class="bandeau alerte">${esc(c.blocage.titre)} : départs bloqués jusqu'au ${jjmm(c.blocage.fin)}.</div><div class="ligne"><button id="f-attendre">Attendre (ellipse)</button></div>`;
  else if (!seg) action = `<div class="bandeau">Fin du tracé disponible.</div>`;
  else if (!seg.choix) action = `<div class="bandeau alerte">Itinéraire à choisir vers ${esc(seg.vers)} : ${seg.options.length} options en tirets sur la carte.</div>
      <div class="ligne"><button class="primaire" data-onglet-go="itineraire">Voir les itinéraires et leurs objectifs</button></div>`;
  else {
    // Destination déclarée : prochaine escale ou escale plus loin sur l'itinéraire. Un atterrissage ailleurs
    // est détecté à l'arrivée (déroutement) : inutile de le déclarer avant de partir.
    const vide = (c.carburant_total_l || 0) < 1;
    // portée recalculée ici : elle suit le curseur de carburant de l'onglet Avion pendant le réglage (45 min de réserve)
    const litres = S.plein != null ? +S.plein : (c.carburant_total_l || 0);
    const portee = Math.max(0, (litres / c.avion.conso_l_h - 45 / 60) * c.avion.vitesse_kt);
    const lib = (d) => `${d.icao} — ${esc(d.nom)} · ${n0(d.distance_nm)} NM · ${d.dur ? "dur" : "sommaire"}${d.distance_nm <= portee || (vide && S.plein == null) ? "" : " (hors portée)"}${d.ferme ? " (fermé)" : ""}${d.sans_douane ? " · sans douane" : ""}${marqueObjectif(seg.objectif, d.icao) ? " · 🎯 objectif" : ""}`;
    const iti = S.dest.filter((d) => d.restante && (!pe || d.icao !== pe.icao));   // seulement les escales encore prévues
    const opts = `<option value="">${pe ? `Prochaine escale : ${esc(pe.icao)} — ${esc(pe.nom)} (${pe.dur ? "dur" : "sommaire"})${marqueObjectif(seg.objectif, pe.icao) ? " · 🎯 objectif" : ""}` : "Destination libre"}</option>`
      + (iti.length ? `<optgroup label="Plus loin sur l'itinéraire (escales sautées)">${iti.map((d) => `<option value="${d.icao}">${d.etape_fixe ? "★ Étape fixe — " : ""}${lib(d)}</option>`).join("")}</optgroup>` : "");
    action = `${vide ? `<div class="bandeau alerte">Réservoirs vides : faire le plein (onglet Avion). <button class="lien" data-onglet-go="avion">Ouvrir l'onglet Avion</button></div>` : ""}
      <div class="ligne"><select id="f-dest">${opts}</select></div>
      <div class="note">Escales facultatives : il est possible d'en sauter. Chaque arrêt coûte du temps (roulage, préparation) mais permet de souffler.
        Sauter une escale a un prix : les followers qui l'attendaient sont déçus (followers et notoriété en baisse), le leg est plus long (carburant, fatigue)
        et l'objectif échoue s'il porte sur cette escale ou sur son tronçon.</div>
      ${blocEstimLeg(c)}
      ${S.destChoisie && S.destChoisie !== pe?.icao ? `<div class="bandeau alerte">Escale(s) annoncée(s) sautée(s) : des followers y attendent le passage. Déception à l'arrivée (followers et notoriété en baisse), sauf saut justifié (panne, terrain fermé).</div>` : ""}
      <div class="ligne"><button class="primaire" id="f-rituel" ${c.apte ? "" : "disabled"}>Préparer le leg (1 h) →</button><button id="f-pause" title="Pause de 2 h : fatigue −8, repas si l'escale le permet">Pause 2 h</button>
      <span class="note" style="margin:0">${c.apte ? `Fatigue ${n0(c.pilote.fatigue)} · santé ${n0(c.pilote.sante)} · ${vol(c.carburant_total_l)}` : "Pilote inapte : repos ou soins (onglet Pilote)"}</span></div>`;
  }
  const differe = c.objectif_differe ? `<div class="bandeau">Objectif « ${esc(c.objectif_differe.obj.titre)} » évalué au départ de l'étape.</div>` : "";
  return `<div class="phase-etat"><span class="pastille"></span>Au sol · ${ATELIERS[c.atelier] || ""}</div>
    <div class="titre-lieu">${esc(ad.nom || c.position.icao)}<small>${icaoHtml(c.position.icao)} · ${esc(c.pays.nom || "")} · ${ad.dur ? "piste en dur" : "piste sommaire"}${c.a_etape_fixe ? " · étape fixe" : ""}</small></div>
    ${c.moteur_hors_rituel ? `<div class="bandeau alerte">Moteur en marche sans préparation du vol : aucun leg n'est enregistré.</div>` : ""}${differe}${action}`;
}
function phaseRituel(c) {
  const ordre = ["itineraire", "avion", "pilote"];
  const li = c.controles.slice().sort((a, b) => ordre.indexOf(a.domaine) - ordre.indexOf(b.domaine)).map((x) =>
    `<li class="${x.ok ? "ok" : x.bloquant ? "" : "info"} ${x.manuel ? "manuel" : ""}" style="--dom:var(--${x.domaine})" ${x.manuel ? `data-check="${x.id}" title="Cliquer pour valider"` : ""}><span class="puce">${x.manuel ? (x.ok ? "✓" : "") : ""}</span>
      <span>${esc(x.libelle)}<span class="det">${esc(x.detail)}</span></span><span class="dom">${{ itineraire: "Itinéraire", avion: "Avion", pilote: "Pilote" }[x.domaine]}</span></li>`).join("");
  const pret = c.rituel?.pret;
  return `<div class="phase-etat rituel"><span class="pastille"></span>Préparation du vol</div>
    <div class="titre-lieu">${icaoHtml(c.position.icao)} → ${c.rituel?.destination ? icaoHtml(c.rituel.destination) : "destination libre"}</div>
    ${pret && !S.checksOuverts
      ? `<button class="checks-resume" id="f-checks">✓ ${c.controles.filter((x) => x.ok).length} contrôles au vert${c.controles.some((x) => !x.ok) ? ` · ${c.controles.filter((x) => !x.ok).length} rappel(s)` : ""} <span>Afficher la checklist ▾</span></button>`
      : `<ul class="checks">${li || "<li>En attente du simulateur…</li>"}</ul>${pret ? '<button class="lien" id="f-checks">Réduire la checklist ▴</button>' : ""}`}
    ${blocEstimLeg(c)}

    <div class="bandeau ${pret ? "ok" : ""}">${pret ? (c.controles.some((x) => !x.ok) ? `Prêt au départ, avec ${c.controles.filter((x) => !x.ok).length} rappel(s) en orange : le leg commence au démarrage du moteur.` : "Tout est au vert : le leg commence au démarrage du moteur.") : "Carburant, heure et pannes imposés automatiquement tant que le moteur est coupé."}</div>
    <div class="ligne"><button id="f-annuler">Annuler</button>${!pret && (c.carburant_total_l < 1 || c.controles.some((x) => x.id === "portee" && !x.ok)) ? '<button data-onglet-go="avion">Faire le plein (onglet Avion)</button>' : ""}</div>`;
}
function phaseVol(c, tel) {
  const leg = c.leg; const min = Math.floor(leg.secondes_sim / 60);
  const carbu = tel ? Object.values(tel.reservoirs_gal).reduce((s, g) => s + g * 3.785411784, 0) : null;
  const ins = [["Alt", tel ? n0(tel.alt_ft) + " ft" : "—"], ["Vit. sol", tel ? n0(tel.vs_kt) + " kt" : "—"], ["V/S", tel ? n0(tel.vz_fpm) + " fpm" : "—"],
    ["Temps", `${Math.floor(min / 60)} h ${String(min % 60).padStart(2, "0")}`], ["Distance", n0(leg.distance_nm) + " NM"], ["Carburant", carbu != null ? vol(carbu) : "—"]]
    .map(([l, v]) => `<div><div class="lbl">${l}</div><div class="val">${v}</div></div>`).join("");
  const att = leg.atterrissages.map((a) => `<span class="tag ${Math.abs(a.vz_fpm) > (c.difficulte_def?.seuil_dur_fpm || 300) ? "danger" : ""}">${Math.abs(a.vz_fpm)} fpm</span>`).join(" ");
  const pannes = c.mecanique.pannes.map((p) => `<div class="bandeau alerte">PANNE : ${esc(p.nom)}</div>`).join("");
  return `<div class="phase-etat vol"><span class="pastille"></span>En vol · leg ${leg.numero}${tel && tel.taux_sim > 1 ? ` · ×${tel.taux_sim}` : ""}</div>
    <div class="titre-lieu">${icaoHtml(leg.de)} → ${leg.prevu ? icaoHtml(leg.prevu) : "destination libre"}</div>
    <div class="instruments">${ins}</div>${pannes}
    ${att ? `<div class="ligne">${att}</div>` : ""}
    ${leg.alertes.map((a) => `<div class="bandeau alerte">${esc(a.texte)}</div>`).join("")}
    <div class="ligne"><span class="note" style="margin:0;flex:1">Fin du leg : au sol, moteur coupé, sur un aérodrome.</span>
    <button class="danger" id="f-interrompre">Vol interrompu</button></div>`;
}
function phaseFin(c) {
  const titres = { "bouclée": "Tour bouclé !", morte: "Le pilote n'a pas survécu", faillite: "Faillite", "abandonnée": "Campagne abandonnée" };
  return `<div class="phase-etat"><span class="pastille"></span>Campagne terminée</div>
    <div class="titre-lieu">${titres[c.statut] || esc(c.statut)}</div>
    <div class="chiffres"><div><div class="lbl">Distance</div><div class="val">${n0(c.stats.distance_nm)}</div></div>
    <div><div class="lbl">Heures</div><div class="val">${c.stats.heures_vol.toFixed(0)}</div></div>
    <div><div class="lbl">Étapes</div><div class="val">${c.etapes_atteintes.length - 1}</div></div>
    <div><div class="lbl">Followers</div><div class="val">${kfmt(c.social.followers)}</div></div></div>
    <div class="ligne"><button class="primaire" id="f-nouvelle">${c.statut === "bouclée" ? "Tour suivant (plus difficile)" : "Nouvelle campagne"}</button></div>`;
}

// =================================================================== composants
function gauge(label, val, max, opts = {}) {
  const pct = Math.max(0, Math.min(100, (val / max) * 100));
  const seuils = (opts.seuils || []).map((s) => `<span class="seuil" style="left:${(s / max) * 100}%"></span>`).join("");
  return `<div class="gauge" style="${opts.coul ? `--dom:${opts.coul}` : ""}"><div class="tete"><span>${label}</span><b>${opts.txt ?? n0(val)}</b></div>
    <div class="rail"><i style="width:${pct}%"></i>${seuils}</div>${opts.bas ? `<div class="bas">${opts.bas}</div>` : ""}</div>`;
}
function blocObjectif(o, statut) {
  const st = statut ? STATUTS[o.statut] || ["", ""] : null;
  if (statut && o.archive && !S.objDeplie) {   // terminé lors d'un leg précédent : une ligne, dépliable
    return `<button class="objectif-archive ${o.statut}" id="obj-deplier"><span class="tag ${st[1]}">${st[0]}</span> Objectif · ${esc(o.titre)}<span class="fl">▸</span></button>`;
  }
  return `<div class="objectif ${statut ? o.statut : ""} ${o.star ? "star" : ""}">
    <div class="haut"><span class="${o.star ? "emetteur-star" : ""}">${o.star ? "★ Défi · " : "Objectif · "}${esc(o.emetteur)}</span><span>· ${o.famille}</span>
      ${o.chronometre ? '<span class="tag alerte">chronométré</span>' : ""}
      <span class="difficulte" title="Difficulté de l'objectif (1 à 5) — le risque de l'itinéraire, ce sont les 5 jauges">difficulté ${"★".repeat(o.difficulte)}${"☆".repeat(5 - o.difficulte)}</span>
      ${st ? `<span class="tag ${st[1]}" style="margin-left:auto">${st[0]}</span>` : ""}</div>
    <div class="titre">${esc(o.titre)}</div><div class="desc">${esc(o.texte)}</div>
    <div class="gain"><span class="eur">+${n0(o.recompense_eur)} €</span><span class="noto">+${o.recompense_notoriete} notoriété</span>${o.recompense_serieux ? `<span>+${o.recompense_serieux} sérieux</span>` : ""}</div>
    ${statut && o.detail ? `<div class="desc">${esc(o.detail)}</div>` : ""}</div>`;
}
function rail(v, coul) { return `<span class="rail"><i style="width:${Math.max(0, Math.min(100, v))}%;background:${coul}"></i></span>`; }

// =================================================================== onglets
function tabItineraire(c) {
  const seg = c.segment;
  if (!seg) return `<div class="titre-dom" style="--dom:var(--itineraire)">Itinéraire</div><div class="note">Aucun segment en cours.</div>`;
  const permis = Object.fromEntries((c.bureau.permis || []).map((p) => [p.code, p]));
  let h = `<div class="titre-dom" style="--dom:var(--itineraire)">Segment ${seg.index} · ${esc(seg.de)} → ${esc(seg.vers)}</div>
    <div class="sous">${esc(seg.vers_nom)} · étape fixe prévue le ${jjmm(c.date_prevue_prochaine)} · ${n0(c.distance_prochaine_nm)} NM · coût estimé du segment ≈ ${eur(seg.crs)}</div>`;
  if (!seg.choix) {
    h += `<div class="bandeau alerte">Engagement définitif : l'itinéraire ne pourra plus être changé avant ${esc(seg.vers)}.</div>`;
    h += seg.options.map((o) => {
      const risques = Object.entries(RISQUES).map(([k, lbl]) => {
        const v = o.risques[k];
        return `<div class="risque" style="--r:${RISQUE_COUL(v)}" title="${lbl} : ${v}/5 — ${RISQUES_AIDE[k]}"><div class="lbl">${lbl}</div><div class="barres">${[1, 2, 3, 4, 5].map((n) => `<i class="${n <= v ? "on" : ""}"></i>`).join("")}</div></div>`;
      }).join("");
      const cible = o.objectif.condition?.cible;
      const esc_ = o.etapes.map((e, i) => `<span class="esc-fleche">→ ${n0(e.leg_nm)} NM →</span><span class="escale ${e.dur ? "" : "herbe"} ${i === o.etapes.length - 1 ? "fixe" : ""}" title="${esc(e.nom)} · ${n0(e.leg_nm)} NM${e.carburant ? " · carburant" : ""}">${icaoHtml(e.icao)}${e.carburant ? " ⛽" : ""}${(o.douanes || []).includes(e.icao) ? (e.douane || e.icao === seg.vers ? " 🛂" : " 🚫🛂") : ""}${marqueObjectif(o.objectif, e.icao) ? " 🎯" : ""}${(c.rdv_options?.[o.id] || []).some((r) => r.icao === e.icao) ? " 📅" : ""}</span>`).join("");
      const manque = (o.exige || []).filter((x) => !c.mecanique.equipement.includes(x));
      const pays = (o.pays || []).map((code) => { const p = permis[code]; if (!p || p.type === "aucune") return ""; return `<span class="tag ${p.etat === "obtenu" ? "ok" : "alerte"}">${esc(p.nom)} : ${p.etat === "obtenu" ? "permis ok" : FORMALITES[p.type]}</span>`; }).join(" ");
      return `<div class="option ${S.survol === o.id ? "survol" : ""} ${S.selItin === o.id ? "selection" : ""} ${manque.length ? "bloquee" : ""}" id="opt-${o.id}" data-id="${o.id}" style="--prof:${PROFILS[o.id]}">
        <div class="entete"><span class="nom">${esc(o.nom)}</span><span class="arrivee">arrivée ≈ ${jjmm(o.arrivee_estimee)}</span></div>
        ${blocObjectif(o.objectif)}
        <div class="texte" style="margin-top:8px">${esc(o.texte)}</div>
        <div class="chiffres"><div><div class="lbl">Distance</div><div class="val">${n0(o.distance_nm)}</div></div>
          <div><div class="lbl">Legs</div><div class="val">${o.legs}</div></div><div><div class="lbl">Leg max</div><div class="val">${n0(o.leg_max_nm)}</div></div>
          <div><div class="lbl">Jours</div><div class="val">${o.jours}</div></div></div>
        <div class="titre-risques">Risques de l'itinéraire</div>
        <div class="risques">${risques}</div>
        ${o.etapes.length > 1
          ? `<div class="note">Escales facultatives (${(() => { const t = o.types_pistes || []; return t.includes("dur") && t.includes("sommaire") ? "pistes dures et sommaires" : t.includes("sommaire") ? "pistes sommaires" : "pistes dures"; })()})</div>`
          : `<div class="note">Sans escale : ${n0(o.direct_nm)} NM d'une traite jusqu'à ${esc(seg.vers)}.</div>`}
        <div class="escales"><span class="escale depart">${icaoHtml(seg.de)}</span>${esc_}</div>
        ${(() => { const rv = c.rdv_options?.[o.id] || []; return `<div class="rdv-option">${rv.length
          ? rv.map((r) => `<span class="tag-obj rdv" title="${esc(TYPES_RDV_NOM[r.type] || "")}">📅 ${esc(r.titre)} · ${esc(r.icao)} le ${jjmm(r.date)}</span>`).join("")
          : '<span class="note" style="margin:0">Aucun rendez-vous prévu sur cet itinéraire.</span>'}</div>`; })()}
        ${pays ? `<div class="ligne" style="flex-wrap:wrap">${pays}</div>` : ""}
        ${o.alertes.length ? `<div class="alertes">${o.alertes.map(esc).join("<br>")}</div>` : ""}
        ${manque.length ? `<div class="bandeau alerte">Équipement exigé : ${manque.map((x) => esc(c.mecanique.catalogue[x]?.nom || x)).join(", ")} (onglet Avion).</div>` : ""}
        <button class="engager" data-engager="${o.id}" ${manque.length ? "disabled" : ""}>Engager l'itinéraire ${esc(o.nom)}</button></div>`;
    }).join("");
  } else {
    const o = seg.options.find((x) => x.id === seg.choix); let pe = c.prochaine_escale?.icao;
    { const sa = escalesSautees(o, seg); if (sa.has(pe)) pe = o.etapes.find((e) => !sa.has(e.icao) && !seg.suivi.visites.includes(e.icao))?.icao; }
    h += `<div class="carte" style="border-left:3px solid ${PROFILS_HEX[o.id]}">
      <div style="display:flex;gap:8px;align-items:baseline"><b style="color:${PROFILS_HEX[o.id]};font-size:16px">${esc(o.nom)}</b>
      <span class="note" style="margin:0">${n0(o.distance_nm)} NM · ${o.legs} legs · arrivée ≈ ${jjmm(o.arrivee_estimee)}</span></div>
      ${blocObjectif(seg.objectif, true)}${seg.objectif?.archive && S.objDeplie ? '<button class="lien-discret" id="obj-replier">Replier l\'objectif</button>' : ""}
      <h2>Escales <span class="compte">${seg.suivi.legs} leg${seg.suivi.legs > 1 ? "s" : ""} volé${seg.suivi.legs > 1 ? "s" : ""}</span></h2>
      <ul class="timeline" style="--prof:${PROFILS_HEX[o.id]}">
        <li class="fait"><span class="symbole">${c.position.icao === seg.de ? '<div class="marq-pos"></div>' : '<div class="marq-etape atteinte"></div>'}</span><span class="nom-esc">${icaoHtml(seg.de)}<small>Départ du segment${c.position.icao === seg.de ? " · position actuelle" : ""}</small></span><span class="dist"></span></li>
        ${(() => { S.sauteesListe = escalesSautees(o, seg); S.precListe = [o.trace[0][0], o.trace[0][1]]; return ""; })()}
        ${o.etapes.map((e, k) => {
          const fait = seg.suivi.visites.includes(e.icao);
          const saute = S.sauteesListe.has(e.icao);
          // distance réelle depuis la dernière escale conservée (les escales sautées ne comptent plus)
          const dReel = saute ? null : distNm(S.precListe, [e.lat, e.lon]); if (!saute) S.precListe = [e.lat, e.lon];
          const cdn = seg.objectif?.condition; const legD = (cdn?.vers ? cdn.vers === e.icao : cdn?.leg === k + 1) ? ` · <b>tronçon désigné de l'objectif${cdn?.de ? ` (depuis ${esc(cdn.de)})` : ""}</b>` : "";
          // mêmes symboles que sur la carte : escale (anneau, tirets si piste sommaire), étape fixe (pastille), position (losange)
          const ici = c.position.icao === e.icao;
          const sym = e.icao === seg.vers
            ? `<div class="marq-etape ${fait ? "atteinte" : "suivante"}"></div>`
            : ici ? '<div class="marq-pos"></div>'
            : `<div class="marq-escale ${fait ? "fait" : ""} ${e.icao === pe ? "prochaine" : ""} ${e.dur ? "" : "herbe"} ${saute ? "sautee" : ""}" style="--c:${PROFILS_HEX[o.id]}"></div>`;
          return `<li class="${fait ? "fait" : ""} ${e.icao === pe ? "prochaine" : ""} ${saute ? "sautee" : ""}"><span class="symbole">${sym}</span>
            <span class="nom-esc">${icaoHtml(e.icao)} — ${esc(e.nom)}${iconeDouane(o, e, seg)}${iconeRdv(e.icao)}${marqueObjectif(seg.objectif, e.icao) ? " 🎯" : ""}<small>${saute ? (S.aSauter.has(e.icao) ? "Sera sautée · " : "Escale sautée · ") : ""}${e.icao === seg.vers ? "Étape fixe obligatoire · piste en dur" : `Escale facultative · ${e.dur ? "piste en dur" : "piste sommaire"}`} · ${e.carburant ? "carburant " + e.carburant.join("/") : "carburant non garanti"}${entreesPays(o, seg).has(e.icao) ? (e.douane || e.icao === seg.vers ? " · douane (entrée dans le pays)" : " · entrée dans le pays sans douane (amende)") : ""}</small>${rdvIci(e.icao).map((r) => `<span class="tag-obj rdv">${r.icone} ${esc(r.titre)} · le ${jjmm(r.date)}</span>`).join("")}${marqueObjectif(seg.objectif, e.icao) ? `<span class="tag-obj">${marqueObjectif(seg.objectif, e.icao)}</span>` : ""}</span>
            <span class="dist">${saute ? (S.aSauter.has(e.icao) ? "à sauter" : "sautée") : `${n0(dReel)} NM`}</span></li>`;
        }).join("")}
      </ul></div>
      <h2>Suivi du segment</h2>
      <dl class="kv"><dt>Carburant consommé</dt><dd>${vol(seg.suivi.carburant_l)} / estimé ${vol(o.carburant_estime_l)}</dd>
        <dt>Touchers</dt><dd>${seg.suivi.touchers.map((v) => Math.abs(v)).join(", ") || "—"}</dd>
        <dt>Publications (dont sponsorisées)</dt><dd>${seg.suivi.posts.length} (${seg.suivi.posts_sponsorises})</dd>
        <dt>Franchissements</dt><dd>${seg.suivi.marqueurs.join(", ") || "—"}</dd>
        <dt>Retard subi</dt><dd>${seg.retard_subi_j || 0} j</dd></dl>`;
  }
  if (c.segments.length) {
    h += `<h2>Segments précédents</h2>` + c.segments.slice().reverse().slice(0, 10).map((s) =>
      `<div class="entree"><time>${s.index} · ${esc(s.vers)}</time><span>${esc(s.choix || "—")} · ${s.objectif ? esc(s.objectif.titre) : "—"}
        ${s.objectif ? `<span class="tag ${STATUTS[s.objectif.statut]?.[1] || ""}">${STATUTS[s.objectif.statut]?.[0] || ""}</span>` : ""}
        ${s.retard > 1 ? `<span class="tag alerte">+${s.retard} j</span>` : ""}</span></div>`).join("");
  }
  return h;
}
// masses : stockées en kg, affichées dans l'unité choisie (kg / lb, comme le réglage de MSFS)
const fmtMasse = (kg, u) => (u === "lb" ? `${n0(kg / 0.45359237)} lb` : `${n0(kg)} kg`);
function blocChargement(c) {
  const ch = c.mecanique.chargement; const u = ch.unite;
  const lignes = ch.detail.map((x) => `<div class="item"><span>${esc(x.nom)}</span><b>${fmtMasse(x.kg, u)}</b></div>`).join("");
  const pil = u === "lb" ? Math.round(ch.masse_pilote_kg / 0.45359237) : Math.round(ch.masse_pilote_kg);
  return `<h2>Chargement <span class="compte">à faire dans MSFS · vérifié au départ</span></h2>
    <div class="note" style="margin-top:0">Charger ces masses dans MSFS (poids et centrage : pilote sur son siège, le reste en bagages). Sous-chargé : départ bloqué. Surchargé au-delà de ${fmtMasse(10, u)} : pénalité au décollage.</div>
    <div class="catalogue">${lignes}<div class="item"><span><b>Total attendu</b></span><b>${fmtMasse(ch.total_kg, u)}</b></div></div>
    <div class="ligne"><span>Masse du pilote</span><input id="f-masse-pilote" type="number" min="40" max="330" value="${pil}" style="width:80px"><button id="f-masse-ok">OK</button>
      <span style="margin-left:auto">Unité</span><button class="${u === "kg" ? "primaire" : ""}" data-unite="kg">kg</button><button class="${u === "lb" ? "primaire" : ""}" data-unite="lb">lb</button></div>`;
}
function selUniteCarb() {
  const u = uCarb();
  return `<span style="margin-left:auto;font-size:12px;color:var(--texte-2)">Unité</span><button class="${u === "L" ? "primaire" : ""}" data-unite-carb="L" style="padding:2px 8px">L</button><button class="${u === "gal" ? "primaire" : ""}" data-unite-carb="gal" style="padding:2px 8px">gal</button>`;
}
function tabAvion(c) {
  const av = c.avion; const m = c.mecanique;
  const cap = av.reservoirs.reduce((s, r) => s + r.capacite_l, 0);
  const ad = c.aerodrome || {}; const prix = c.pays.carburant?.[av.carburant];
  const vend = !ad.carburant || ad.carburant.includes(av.carburant);
  const sol = c.phase === "sol";
  const peutPlein = sol || (c.phase === "rituel" && !c.rituel?.pret);   // plein possible aussi pendant la préparation du leg
  const live = c.carburant_live_l;   // lu dans le sim en direct (préparation, vol)
  const totalLive = live ? Object.values(live).reduce((a, b) => a + b, 0) : null;
  const res = av.reservoirs.map((r) => { const v = (live ? live[r.id] : c.carburant_l[r.id]) || 0; return `<div class="reservoir"><div class="nom"><span>${esc(r.id)}</span><span>${vol1(v)} / ${vol(r.capacite_l)}</span></div><div class="tube"><i style="width:${Math.min(100, (v / r.capacite_l) * 100)}%"></i></div></div>`; }).join("");
  const actuel = Math.round(c.carburant_total_l || 0);
  const cible = Math.max(0, Math.min(Math.round(cap), +(S.plein ?? actuel)));   // le curseur part du contenu actuel des réservoirs
  const est = estimLeg(c);
  const plein = peutPlein ? (vend && prix != null ? `${blocEstimLeg(c)}<div class="curseur-plein" data-prix="${prix}" data-actuel="${c.carburant_total_l || 0}" data-conso="${av.conso_l_h}" data-vitesse="${av.vitesse_kt}">
        <input id="f-plein" type="range" min="0" max="${Math.round(cap)}" step="1" value="${cible}">
        <div class="lecture" id="f-plein-lecture"></div>
        <div class="ligne"><button id="f-plein-ok">Appliquer</button><button class="lien" id="f-plein-max">Plein complet</button><button class="lien" id="f-plein-reset">Contenu actuel</button>${est ? `<button class="lien" id="f-plein-leg" data-l="${Math.min(Math.round(cap), Math.ceil(est.besoin * 1.1))}">Le nécessaire pour ${esc(est.dest)} (+10 %)</button>` : ""}</div>
      </div>
      <div class="note">${prixVol(prix)} (table pays) · capacité ${vol(cap)} · déjà à bord ${vol(c.carburant_total_l || 0)}</div>` : `<div class="note">Plein impossible ici : ${prix == null ? `pas de ${esc(av.carburant)} vendu dans ce pays` : `l'aérodrome ne vend pas de ${esc(av.carburant)}`}.</div>`)
    : `<div class="note">Plein impossible pour l'instant : ${c.phase === "vol" ? "avion en vol (le plein se fait au sol)" : c.phase === "rituel" ? "préparation du vol validée, réservoirs déjà réglés dans le sim — « Annuler » la préparation pour refaire le plein" : "phase en cours"}.</div>`;
  const systemes = m.systemes.map((s) => {
    const e = s.suivi || s.estimation; const v = e ? e.val : null;   // suivi : inspection + usure accumulée depuis
    const coul = v == null ? "var(--texte-3)" : v >= 70 ? "var(--danger)" : v >= 50 ? "var(--alerte)" : "var(--ok)";
    const ent = sol && m.atelier !== "aucun" ? `<button data-entretien="${s.id}" style="padding:2px 6px;font-size:11px">${s.id === "moteur" ? "Révision" : "Entretien"}</button>` : "";
    return `<div class="systeme" data-sys="${s.id}"><span>${esc(s.nom)}${s.panne ? ' <span class="tag danger">panne</span>' : ""}</span>${v == null ? '<span class="note" style="margin:0">non inspecté</span>' : rail(v, coul)}
      <span class="val">${v == null ? "?" : (e.exact ? v.toFixed(0) : "≈" + Math.round(v)) + " %"} ${ent}</span></div>`;
  }).join("");
  const pannes = m.pannes.map((p) => `<div class="panne"><b>${esc(p.nom)}</b> <span class="tag">gravité ${p.gravite}</span>
    <div class="note">Depuis ${hhmm(p.depuis)}Z${p.simulee ? " · simulée par l'appli" : " · panne native du sim"}</div>
    ${sol ? `<div class="ligne">${p.devis_atelier?.possible ? `<button data-reparer="${p.id}" data-mode="atelier">${ATELIERS[p.devis_atelier.atelier]} : ${eur(p.devis_atelier.cout)}${p.devis_atelier.jours ? `, ${p.devis_atelier.jours} j` : `, ${p.devis_atelier.heures} h`}</button>` : ""}
      ${p.devis_fortune?.possible ? `<button data-reparer="${p.id}" data-mode="fortune">Réparation de fortune (kit)</button>` : ""}
      ${!p.devis_atelier?.possible && !p.devis_fortune?.possible ? '<span class="note">Pas d\'atelier ici ni de kit de pièces.</span>' : ""}</div>` : ""}</div>`).join("");
  const huilePct = (m.huile_l / m.huile_capacite_l) * 100;
  const cat = Object.entries(m.catalogue).map(([id, e]) => {
    const abord = m.equipement.includes(id); const conso = m.consommables[id];
    const btn = !m.equipement_modifiable ? "" : abord ? `<button data-vendre="${id}">Revendre</button>` : `<button data-acheter="${id}" ${m.achat_possible && !(e.condition && !av[e.condition]) ? "" : "disabled"}>${eur(e.prix)}</button>`;
    const masse = e.masse_kg ? fmtMasse(e.masse_kg, m.chargement.unite) : e.masse_kg_unite ? `${fmtMasse(e.masse_kg_unite * (e.consommable || 1), m.chargement.unite)} (plein)` : "";
    return `<div class="item"><span>${esc(e.nom)} ${abord ? '<span class="tag ok">à bord</span>' : ""}${conso ? `<span class="tag ok">${conso} restant(s)</span>` : ""}<small>${esc(e.texte)}${masse ? ` · ${masse}` : ""}</small></span>${btn}</div>`;
  }).join("");
  return `<div class="titre-dom" style="--dom:var(--avion)">Hangar · ${esc(av.nom)}</div>
    <div class="sous">Cellule n° ${c.cellule} · ${m.heures} h · ${esc(av.carburant)} · ${av.vitesse_kt} kt · ${consoH(av.conso_l_h)} · ${sol ? ATELIERS[m.atelier] : "en vol"}</div>
    ${pannes ? `<h2>Pannes actives</h2>${pannes}` : ""}
    <h2 style="display:flex;align-items:baseline;gap:6px">Carburant ${selUniteCarb()}${live ? '<span class="tag-direct">● en direct</span>' : ""}</h2><div class="note" style="margin-top:0">${vol(live ? totalLive : c.carburant_total_l)} à bord${live && c.phase === "vol" ? ` · ${vol(Math.max(0, c.carburant_total_l - totalLive))} consommés depuis le départ` : ""} · portée ${n0(c.portee_nm)} / ${n0(c.portee_pleine_nm)} NM</div>${res}${plein}
    <h2>Huile <span class="compte">${huileVol(m.huile_l)} / ${huileVol(m.huile_capacite_l)}</span></h2>
    <div class="reservoir"><div class="tube"><i style="width:${huilePct}%;background:${m.huile_bas ? "var(--danger)" : "var(--avion)"}"></i></div></div>
    ${m.huile_bas ? '<div class="bandeau alerte">Niveau bas : usure moteur accélérée, panne moteur plus probable.</div>' : ""}
    ${sol ? `<div class="ligne"><button id="f-huile">Compléter l'huile (${eur((m.huile_capacite_l - m.huile_l) * (c.pays.prix_huile || 30))})</button></div>` : ""}
    <h2>Usure des systèmes</h2>
    <div class="note" style="margin-top:0">Valeurs connues seulement après inspection, puis suivies en direct (l'usure accumulée depuis s'y ajoute). Inspection rapide = tour de l'avion : commandes, train/freins et hydraulique, en estimation. Inspection complète (atelier) : tous les systèmes, valeurs exactes.</div>
    ${systemes}${graphUsure(m)}
    ${sol ? `<div class="ligne"><button id="f-insp-rapide" title="Tour de l'avion, fait soi-même : commandes, train/freins et hydraulique seulement, estimation à ±15 %">Inspection rapide (gratuite)</button><button id="f-insp-complete" ${m.inspection_complete?.possible ? "" : "disabled"} title="${m.inspection_complete?.possible ? "Atelier : valeurs exactes" : "Atelier requis : aérodrome à piste en dur"}">Inspection complète (${eur(m.inspection_complete?.prix || 0)})</button></div>
      ${m.inspection_complete?.possible ? "" : '<div class="note">Inspection complète : atelier requis, uniquement sur un aérodrome à piste en dur.</div>'}` : ""}
    ${blocChargement(c)}
    <h2>Équipement <span class="compte">${m.achat_possible ? "achat possible ici" : !m.equipement_modifiable && c.phase !== "vol" ? "moteur en marche : achat et revente impossibles" : "achat aux étapes fixes ou ateliers complets"}</span></h2>
    <div class="catalogue">${cat}</div>
    <h2>Carnet de route</h2>
    <dl class="kv"><dt>Heures de vol</dt><dd>${c.stats.heures_vol.toFixed(1)} h</dd><dt>Distance</dt><dd>${n0(c.stats.distance_nm)} NM</dd>
      <dt>Atterrissages</dt><dd>${c.stats.atterrissages}</dd><dt>Accidents</dt><dd>${c.stats.accidents}</dd></dl>`;
}
// graphique de l'usure suivie (systèmes inspectés) : une courbe par système, seuils 50 % et 70 %
const COUL_SYS = { moteur: "#e8743b", electrique: "#f2c14e", instruments: "#5aa9e6", commandes: "#9b7fe6", avionique: "#4fc1a6", freins: "#e65a7a", hydraulique: "#8fbf4a" };
function graphUsure(m) {
  // vitesse d'usure (% par heure de vol) : monte quand un système est maltraité (volets en survitesse, surrégime…), redescend ensuite
  const h = m.usure_taux || []; if (h.length < 2) return `<div class="graph-usure"><div class="graph-titre">Usure en temps réel</div><div class="note">Le graphique s'affiche en vol.</div></div>`;
  const W = 560, H = 150, g = 34;
  const t0 = Date.parse(h[0].t), t1 = Math.max(t0 + 1, Date.parse(h[h.length - 1].t));
  const sys = m.systemes.map((s) => s.id).filter((s) => h.some((p) => p.v[s] != null));
  const brut = Math.max(...h.flatMap((p) => Object.values(p.v)));
  const vmax = brut <= 1 ? 1 : brut <= 5 ? 5 : brut <= 20 ? 20 : Math.ceil(brut / 20) * 20;
  const X = (t) => g + ((Date.parse(t) - t0) / (t1 - t0)) * (W - g - 6), Y = (v) => H - 16 - (Math.min(v, vmax) / vmax) * (H - 26);
  const nom = (s) => m.systemes.find((x) => x.id === s)?.nom || s;
  const lignes = sys.map((s) => {
    const pts = h.map((p) => `${X(p.t).toFixed(1)},${Y(p.v[s] || 0).toFixed(1)}`).join(" ");
    return `<polyline points="${pts}" fill="none" stroke="${COUL_SYS[s] || "#aaa"}" stroke-width="1.8" stroke-linejoin="round"><title>${esc(nom(s))}</title></polyline>`;
  }).join("");
  const graduations = [0, vmax / 2, vmax].map((v) => `<line x1="${g}" x2="${W - 6}" y1="${Y(v)}" y2="${Y(v)}" class="axe" opacity="${v ? 0.4 : 1}"/><text x="${g - 4}" y="${Y(v) + 3}" text-anchor="end">${v}</text>`).join("");
  const deux = (n) => String(n).padStart(2, "0");
  const heure = (t) => { const d = new Date(t); return `${deux(d.getUTCHours())}:${deux(d.getUTCMinutes())}Z`; };
  const der = h[h.length - 1].v;
  return `<div class="graph-usure"><div class="graph-titre">Usure en temps réel <span>% par heure de vol</span></div><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
    ${graduations}${lignes}
    <text x="${g}" y="${H - 2}">${heure(h[0].t)}</text><text x="${W - 6}" y="${H - 2}" text-anchor="end">${heure(h[h.length - 1].t)}</text></svg>
    <div class="legende">${sys.map((s) => `<span><i style="background:${COUL_SYS[s] || "#aaa"}"></i>${esc(nom(s))} ${(der[s] || 0) < 0.05 ? "0" : (der[s] || 0).toFixed(1)}</span>`).join("")}</div>
    <div class="note" style="margin:2px 0 4px;font-size:11px">Vitesse à laquelle chaque système s'use en ce moment : une montée signale un abus (volets sortis trop vite, surrégime, huile trop chaude…), la courbe redescend dès qu'il cesse.</div></div>`;
}
function tabPilote(c) {
  const p = c.pilote; const sf = c.seuils_fatigue;
  const cf = (v, inverse) => (inverse ? (v >= 90 ? "var(--danger)" : v >= 70 ? "var(--alerte)" : "var(--pilote)") : (v < 30 ? "var(--danger)" : v < 50 ? "var(--alerte)" : "var(--pilote)"));
  const st = Object.entries(c.standings).map(([k, v]) => `<button class="${p.standing === k ? "actif" : ""}" data-standing="${k}">
    <b>${v.nom}</b><small>${esc(v.texte)} · ≈ ${n0(c.base_hebergement * (c.pays.cout_vie || 1) * v.cout * (c.difficulte_def.cout_vie || 1))} €/nuit · récup. ${v.recup} · maladie ×${v.maladie}</small></button>`).join("");
  return `<div class="titre-dom" style="--dom:var(--pilote)">${esc(c.pilote_nom)}</div>
    <div class="sous">Jour ${c.jour_campagne} · ${(() => { const h = p.service_h || 0; const txt = `Activité aujourd'hui : ${h.toFixed(1).replace(".", ",")} h (limite 8 h${h > 8 ? ", dépassée" : ""})`;
      return h > 8 ? `<span style="color:var(--danger)">${txt}</span>` : txt; })()} · difficulté ${esc(c.difficulte_def.nom)}</div>
    ${p.maladie ? `<div class="bandeau alerte">Malade : ${esc(p.maladie.nom)} (${esc(p.maladie.gravite)}).</div>` : ""}
    <div style="--dom:var(--pilote)">
    ${gauge("Santé", p.sante, 100, { coul: cf(p.sante), seuils: [30], bas: "Sous 30 : décollage interdit. À 0 : mort du pilote." })}
    ${gauge("Moral", p.moral, 100, { coul: cf(p.moral), seuils: [30], bas: "Sous 30 : récupération réduite, un seul partenaire, offres moins bonnes." })}
    ${gauge("Fatigue", p.fatigue, 100, { coul: cf(p.fatigue, true), seuils: [sf.alerte, sf.interdit], bas: `Alerte à ${sf.alerte} (usure par abus aggravée), vol interdit à ${sf.interdit}.` })}
    ${gauge("Alimentation", p.alimentation, 100, { coul: cf(p.alimentation), seuils: [20], bas: "Sous 20 : fatigue ×1,5 en vol, santé en baisse chaque jour. Provisions de vol : onglet Avion." })}
    </div>
    <h2>Standing (logement et repas)</h2><div class="choix quatre" style="--dom:var(--pilote)">${st}</div>
    <h2>Repos</h2>
    <div class="ligne"><select id="f-nuits">${[1, 2, 3, 4, 5, 7].map((n) => `<option value="${n}" ${S.nuits === n ? "selected" : ""}>${n} nuit${n > 1 ? "s" : ""}</option>`).join("")}</select>
      <button id="f-repos" ${c.phase === "sol" ? "" : "disabled"}>Se reposer</button><button id="f-pause2" ${c.phase === "sol" ? "" : "disabled"}>Pause 2 h</button></div>
    <div class="note">Le temps avance d'autant dans l'appli, sans attendre. Les nuits en plus récupèrent mais créent du retard sur le planning.</div>`;
}
function tabSponsors(c) {
  const sp = c.sponsor;
  const clauses = sp ? sp.clauses.map((cl) => `<div class="clause"><span><b>${esc(cl.titre)}</b><small>${esc(cl.texte)}</small></span>
    <span>${cl.violations ? `<span class="tag danger">${cl.violations} manquement${cl.violations > 1 ? "s" : ""}</span>` : `<span class="tag ok">respectée</span>`}</span></div>`).join("") : "";
  const parts = c.partenaires.map((p) => `<div class="carte dom" style="--dom:var(--sponsors)"><div style="display:flex;justify-content:space-between"><b>${esc(p.nom)}</b><span class="tag dom">${esc(p.categorie_nom)}</span></div>${descSp(p.nom)}
    <div class="note">${esc(p.texte)}</div><dl class="kv" style="margin-top:6px"><dt>Par segment</dt><dd>${eur(p.paiement)}</dd><dt>Segments restants</dt><dd>${p.segments_restants}</dd>
    <dt>Jalons tenus / ratés</dt><dd>${p.jalons_tenus} / ${p.jalons_rates}</dd></dl></div>`).join("") || `<div class="note">Aucun partenaire sous contrat.</div>`;
  const signable = c.phase === "sol" && c.segment && c.segment.suivi.legs === 0;
  const offres = c.offres_partenaires.map((o) => `<div class="carte" style="--dom:var(--sponsors)"><div style="display:flex;justify-content:space-between"><b>${esc(o.nom)}</b><span class="tag dom">${esc(o.categorie_nom)}</span></div>${descSp(o.nom)}
    <div class="note">${esc(o.texte)}</div><div class="note">${eur(o.paiement)} par segment si le jalon est tenu · ${o.duree} segments</div>
    <div class="ligne"><button data-signer="${o.id}" ${signable ? "" : "disabled"}>Signer</button></div></div>`).join("");
  const offresSp = c.offres_sponsors.map((s) => `<div class="sponsor-offre"><div class="haut"><b>${esc(s.nom)}</b><span class="tag dom" style="--dom:var(--sponsors)">${esc(s.personnalite_nom)}</span></div>${descSp(s.nom)}
    <div class="chiffres trois"><div><div class="lbl">Avance</div><div class="val">${eur(s.avance)}</div></div><div><div class="lbl">Par étape</div><div class="val">${eur(s.versement)}</div></div><div><div class="lbl">Finale</div><div class="val">${eur(s.prime_finale)}</div></div></div>
    <ul>${s.clauses.map((x) => `<li><b>${esc(x.titre)}</b> : ${esc(x.texte)}</li>`).join("")}</ul><div class="ligne"><button data-signer-sp="${s.id}" ${signable ? "" : "disabled"}>Signer</button></div></div>`).join("");
  const cats = { sponsor: "Sponsor principal", partenaires: "Partenaires", marques: "Marques", objectifs: "Objectifs", comite: "Comité", records: "Records", public: "Dons du public" };
  const tot = {}; c.comptes.forEach((m) => { if (cats[m.categorie] && m.montant > 0) tot[m.categorie] = (tot[m.categorie] || 0) + m.montant; });
  const max = Math.max(1, ...Object.values(tot));
  const rev = Object.entries(cats).map(([k, l]) => `<div class="barre-rev"><span>${l}</span><span class="rail"><i style="width:${((tot[k] || 0) / max) * 100}%"></i></span><span class="m">${eur(tot[k] || 0)}</span></div>`).join("");
  return `<div class="titre-dom" style="--dom:var(--sponsors)">Sponsors</div>
    <div class="sous">Sérieux ${n0(c.jauges.serieux)}/100 · baisse avec les clauses non tenues, objectifs manqués, retards, déroutements, accidents, triche.</div>
    <div style="--dom:var(--sponsors)">${gauge("Sérieux", c.jauges.serieux, 100, { coul: "var(--sponsors)" })}</div>
    <h2>Sponsor principal</h2>
    ${sp ? `<div class="carte dom" style="--dom:var(--sponsors)"><div style="display:flex;justify-content:space-between;align-items:baseline"><b style="font-size:16px">${esc(sp.nom)}</b>
      <span class="tag ${sp.actif ? "ok" : "danger"}">${sp.actif ? sp.personnalite_nom : "contrat perdu"}</span></div>${descSp(sp.nom)}
      <div class="note">${esc(sp.texte)}</div>
      <div class="chiffres trois"><div><div class="lbl">Par étape</div><div class="val">${eur(sp.versement)}</div></div><div><div class="lbl">Prime finale</div><div class="val">${eur(sp.prime_finale)}</div></div><div><div class="lbl">Versements</div><div class="val">${sp.versements}</div></div></div>
      <h2>Clauses</h2>${clauses}
      ${c.renegociation ? `<h2>Renégociation <span class="compte">${sp.renegocie ? "faite" : "une fois par tour"}</span></h2>
        <div class="note" style="margin:0">Hausse visée : +${Math.round(c.renegociation.hausse * 100)} % sur les versements et la prime finale · risque de refus ${Math.round(c.renegociation.risque_refus * 100)} % (selon le sérieux).</div>
        ${c.renegociation.conditions.map((x) => `<div class="note" style="margin:2px 0">${x.ok ? "✓" : "✗"} ${esc(x.libelle)}</div>`).join("")}
        <div class="ligne"><button id="f-renegocier" ${c.renegociation.possible ? "" : "disabled"}>Renégocier le contrat</button></div>` : ""}</div>` : ""}
    ${blocCourriers(c)}
    ${offresSp ? `<h2>Nouveaux sponsors intéressés</h2>${offresSp}` : ""}
    <h2>Partenaires techniques <span class="compte">${c.partenaires.length}/${c.pilote.moral < 30 ? 1 : 3}</span></h2>${parts}
    ${offres ? `<h2>Offres à cette étape</h2>${signable ? "" : `<div class="note">Les offres se signent avant le premier leg du segment.</div>`}${offres}` : ""}
    <h2>Revenus cumulés</h2>${rev}`;
}
// courriers officiels du sponsor : logo et signature fournis dans web/sponsors/<dossier>/ (sinon monogramme et signature manuscrite)
S.spImgs = {};
async function chargerImagesSponsors() { try { S.spImgs = await api("/api/sponsors/images"); S.sigContenu = ""; } catch (e) { /* dossier absent */ } }
function blocCourriers(c) {
  const ls = (c.courriers || []).slice().reverse();
  if (!ls.length) return "";
  const nl = ls.filter((l) => !l.lu).length;
  return `<h2>Courrier <span class="compte">${ls.length} lettre${ls.length > 1 ? "s" : ""}${nl ? ` · ${nl} non lue${nl > 1 ? "s" : ""}` : ""}</span></h2>
    <div class="courriers">${ls.map((l) => `<button class="courrier-ligne ${l.lu ? "" : "non-lu"}" data-courrier="${l.id}"><span class="enveloppe">✉</span>
      <span class="txt"><b>${esc(l.objet)}</b><small>${esc(l.sponsor)} · ${jjmm(l.horloge)}</small></span>${l.lu ? "" : '<span class="point"></span>'}</button>`).join("")}</div>`;
}
function ouvrirCourrier(l) {
  const im = S.spImgs[l.dossier] || {};
  const ini = l.sponsor.split(/[\s&]+/).filter(Boolean).slice(0, 2).map((m) => m[0].toUpperCase()).join("");
  const logo = im.logo ? `<img class="lettre-logo" src="${im.logo}" alt="">` : `<span class="lettre-mono">${esc(ini)}</span>`;
  const sig = im.signature ? `<img class="lettre-sig-img" src="${im.signature}" alt="">` : `<div class="lettre-sig-main">${esc(l.signataire)}</div>`;
  modale(`<div class="lettre"><div class="lettre-tete">${logo}<div class="lettre-exp"><b>${esc(l.sponsor)}</b></div></div>
    <div class="lettre-date">${esc(l.lieu_date)}</div>
    <div class="lettre-dest">À l'attention de ${esc(l.destinataire)}</div>
    <div class="lettre-objet"><b>Objet :</b> ${esc(l.objet)}</div>
    <p>${esc(l.appel)}</p>${l.corps.map((p) => `<p>${esc(p)}</p>`).join("")}<p>${esc(l.cloture)}</p>
    <div class="lettre-sig">${sig}<div class="lettre-nom">${esc(l.signataire)}</div><div class="lettre-fonction">${esc(l.fonction)}, ${esc(l.sponsor)}</div></div>
    <div class="ligne" style="justify-content:flex-end;margin-top:14px"><button onclick="document.getElementById('modale').hidden=true">Fermer</button></div></div>`);
  $("#modale-boite").classList.add("lettre-boite");
  if (!l.lu) { l.lu = true; act("courrier/lire", { id: l.id }); }
}
function tabBureau(c) {
  const b = c.bureau; const sol = c.phase === "sol";
  const prets = b.prets.map((p) => `<div class="entree"><time>${jjmm(p.date)}</time><span>${eur(p.montant)} empruntés · reste ${eur(p.restant)}${p.force ? " · rachat d'avion" : ""}</span></div>`).join("") || `<div class="note">Aucun prêt.</div>`;
  const permis = b.permis.map((p) => `<div class="clause"><span><b>${esc(p.nom)}</b> <span class="tag">${FORMALITES[p.type]}</span><small>${p.type === "aucune" ? "Aucune formalité" : `${eur(p.cout)} · ${p.delai_j} j${p.detail?.date_obtention ? ` · obtention ${jjmm(p.detail.date_obtention)}` : ""}`}</small></span>
    <span>${p.etat === "obtenu" ? '<span class="tag ok">obtenu</span>' : p.etat === "inutile" ? "" : p.etat === "demande" ? `<span class="tag alerte">en cours</span> ${sol ? `<button data-permis-attendre="${p.code}" style="padding:2px 6px;font-size:11px">Attendre</button>` : ""}` :
      `${p.etat === "refuse" ? '<span class="tag danger">refusé</span>' : ""} ${sol ? `<button data-permis="${p.code}" style="padding:2px 6px;font-size:11px">Demander</button> <button data-permis-urgent="${p.code}" style="padding:2px 6px;font-size:11px">Urgent ×3</button>` : ""}`}</span></div>`).join("");
  const sv = b.offre_sauvetage;
  return `<div class="titre-dom" style="--dom:var(--bureau)">Bureau d'expédition</div>
    <div class="sous">Trésorerie, prêts, assurances, permis. Le carburant doit toujours être payé.</div>
    <h2 style="display:flex;justify-content:space-between;align-items:baseline">Trésorerie <button id="f-comptes">Historique des comptes</button></h2>
    <div class="chiffres trois"><div><div class="lbl">Solde</div><div class="val ${c.tresorerie < 0 ? "neg" : ""}">${eur(c.tresorerie)}</div></div>
      <div><div class="lbl">Plafond découvert</div><div class="val">${eur(b.plafond)}</div></div><div><div class="lbl">Jours sous plafond</div><div class="val ${b.jours_sous_plafond ? "neg" : ""}">${b.jours_sous_plafond}/${b.jours_avant_faillite}</div></div></div>
    <div class="note">Découvert : 0,1 %/jour d'intérêts. Après ${b.jours_avant_faillite} jours sous le plafond, la faillite peut être déclarée : fin du tour, puis nouvelle campagne.</div>
    ${b.faillite_possible ? `<div class="carte" style="border-color:var(--danger)"><b>Déclarer faillite</b><div class="note">La campagne s'arrête et entre dans l'historique. Un nouveau tour repart de zéro.</div><div class="ligne"><button class="danger" id="f-faillite">Déclarer faillite</button></div></div>` : ""}
    ${sv ? `<div class="carte" style="border-color:var(--danger)"><b>Offre de sauvetage : ${esc(sv.nom)}</b>${descSp(sv.nom)}<div class="note">+${eur(sv.montant)} immédiatement, ${sv.duree} segments de clauses dures (pénalité ${eur(sv.penalite)} par manquement) :</div>
      <ul class="note">${sv.clauses.map((x) => `<li>${esc(x)}</li>`).join("")}</ul><div class="ligne"><button class="primaire" id="f-sauv-oui">Accepter</button><button id="f-sauv-non">Refuser</button></div></div>` : ""}
    ${b.sauvetage ? `<div class="bandeau alerte">Contrat de sauvetage ${esc(b.sauvetage.nom)} : ${b.sauvetage.segments_restants} segment(s) restants.</div>` : ""}
    <h2>Prêts <span class="compte">capacité ${eur(b.capacite_pret)}</span></h2>${prets}
    <div class="ligne"><input id="f-pret" type="number" min="100" step="100" value="${Math.min(S.pret, b.capacite_pret)}"><button id="f-pret-ok" ${b.capacite_pret > 0 ? "" : "disabled"}>Emprunter (10 %)</button></div>
    <div class="note">Remboursé par retenue de 30 % sur chaque revenu (sponsor, comité, partenaires, objectifs, dons).</div>
    <h2>Assurances</h2>
    ${["avion", "sante"].map((t) => `<div class="clause"><span><b>${t === "avion" ? "Avion" : "Santé"}</b><small>${t === "avion" ? "Réparations au-delà de 300 € de franchise, remplacement après accident (franchise 10 %)." : "Soins, hospitalisation, rapatriement."} · ${eur(b.primes[t])}/jour</small></span>
      <span><button data-assurance="${t}" data-actif="${b.assurance[t] ? 0 : 1}" ${sol && b.a_etape_fixe ? "" : "disabled"}>${b.assurance[t] ? "Résilier" : "Souscrire"}</button></span></div>`).join("")}
    <div class="note">Souscription et résiliation aux étapes fixes. Exclusions : triche, usure signalée non traitée.</div>
    <h2>Permis de survol et visas</h2>${permis || '<div class="note">Rien à demander pour l\'instant.</div>'}
    <h2>Planning</h2>
    <div class="ligne"><button id="f-replanifier" ${sol && b.a_etape_fixe && c.retard > 0 && b.replanifications < 3 ? "" : "disabled"}>Annoncer un nouveau planning (+${c.retard} j)</button><span class="note" style="margin:0">${b.replanifications}/3 utilisées</span></div>
    <div class="note">Coût : sérieux −5×n, −2 % de followers ×n, avenant sur la prime finale (−10 %×n). À une étape fixe uniquement.</div>`;
}
// =================================================================== Altigram (clone Instagram)
const IG = {
  coeur: '<svg viewBox="0 0 24 24"><path d="M12 20.5s-7.5-4.6-9.3-9.2C1.4 7.9 3.6 4.5 7 4.5c2.1 0 3.6 1.2 5 3 1.4-1.8 2.9-3 5-3 3.4 0 5.6 3.4 4.3 6.8-1.8 4.6-9.3 9.2-9.3 9.2z"/></svg>',
  bulle: '<svg viewBox="0 0 24 24"><path d="M20.7 16.6A9 9 0 1 0 17 20.4L21.5 21.5z"/></svg>',
  envoi: '<svg viewBox="0 0 24 24"><line x1="22" y1="3" x2="9.218" y2="10.083"/><polygon points="11.698 20.334 22 3.001 2 3.001 9.218 10.084 11.698 20.334"/></svg>',
  signet: '<svg viewBox="0 0 24 24"><path d="M19 21l-7-6.2L5 21V3h14z"/></svg>',
  maison: '<svg viewBox="0 0 24 24"><path d="M3 10.5L12 3l9 7.5V21h-6v-6H9v6H3z"/></svg>',
  plus: '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="5"/><path d="M12 7.5v9M7.5 12h9"/></svg>',
  retour: '<svg viewBox="0 0 24 24"><path d="M15 4l-8 8 8 8"/></svg>',
  croix: '<svg viewBox="0 0 24 24"><path d="M5 5l14 14M19 5L5 19"/></svg>',
  grille: '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18"/><path d="M9 3v18M15 3v18M3 9h18M3 15h18"/></svg>',
  points: '<svg viewBox="0 0 24 24"><circle cx="5" cy="12" r="1.3" fill="currentColor"/><circle cx="12" cy="12" r="1.3" fill="currentColor"/><circle cx="19" cy="12" r="1.3" fill="currentColor"/></svg>',
  coche: '<svg viewBox="0 0 24 24"><path d="M6 12.5l4 4 8-9"/></svg>',
  photo: '<svg viewBox="0 0 24 24"><rect x="2.5" y="5" width="19" height="15" rx="3"/><circle cx="12" cy="12.5" r="4"/><path d="M8 5l1.5-2h5L16 5"/></svg>',
  repost: '<svg viewBox="0 0 24 24"><path d="M17 2l4 4-4 4M3 11V9a3 3 0 0 1 3-3h15M7 22l-4-4 4-4M21 13v2a3 3 0 0 1-3 3H3"/></svg>',
  personne: '<svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 21c1-5 4-7 8-7s7 2 8 7"/></svg>',
};
const igNb = (n) => Math.round(n).toLocaleString("fr-FR");
const igHash = (s) => [...String(s)].reduce((h, ch) => (h * 31 + ch.charCodeAt(0)) >>> 0, 7);
const igPseudo = (c) => (c.pseudo || "pilote").replace(/^@/, "");
function igQuand(iso, ref) {
  const m = Math.max(0, (new Date(ref) - new Date(iso)) / 60000);
  if (m < 1) return "À l'instant";
  if (m < 60) return `Il y a ${Math.round(m)} minute${m >= 1.5 ? "s" : ""}`;
  const h = m / 60; if (h < 24) return `Il y a ${Math.round(h)} heure${h >= 1.5 ? "s" : ""}`;
  const j = h / 24; if (j < 7) return `Il y a ${Math.round(j)} jour${j >= 1.5 ? "s" : ""}`;
  return new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "long" });
}
// Portrait généré (« photo » de profil) : fond dégradé, silhouette, teintes dérivées du pseudo.
// photos réelles des stars : web/stars/<id>/profil.jpg, 01.jpg, 02.jpg…
S.starImgs = {};
async function chargerImagesStars() {
  try { S.starImgs = await api("/api/stars/images"); S.sigContenu = ""; } catch (e) { /* dossier absent : portraits dessinés */ }
}
function igPortrait(star, taille) {
  const photo = S.starImgs[star.id]?.profil;
  if (photo) return `<img class="ig-av" src="${photo}" alt="" style="width:${taille}px;height:${taille}px;object-fit:cover">`;
  if (star.marque) {   // logo de marque par défaut : monogramme
    const ini = (star.nom || "?").split(/[\s&]+/).filter(Boolean).slice(0, 2).map((m) => m[0].toUpperCase()).join("");
    return `<span class="ig-av" style="width:${taille}px;height:${taille}px;display:inline-grid;place-items:center;background:${star.couleur || "#555"};color:#fff;font:700 ${Math.round(taille * 0.36)}px/1 Georgia, serif;letter-spacing:.5px">${esc(ini)}</span>`;
  }
  const h = igHash(star.pseudo || star.id); const c = star.couleur || "#888";
  const peau = ["#f1c7a5", "#d9a77f", "#b07a52", "#8a5a3b", "#e8b896"][h % 5];
  const cheveux = ["#2b1d14", "#5a3a22", "#c9a35a", "#111", "#8b4a2b", "#ddd"][(h >> 3) % 6];
  const habit = ["#fafafa", "#20242a", "#1d4e89", "#7a2e2e", "#2f5d3a"][(h >> 6) % 5];
  const id = "p" + h;
  return `<svg class="ig-av" style="width:${taille}px;height:${taille}px" viewBox="0 0 100 100"><defs><linearGradient id="${id}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${c}"/><stop offset="1" stop-color="#111"/></linearGradient></defs>
    <rect width="100" height="100" fill="url(#${id})"/><path d="M14 104c2-22 16-32 36-32s34 10 36 32z" fill="${habit}"/><rect x="43" y="56" width="14" height="18" rx="6" fill="${peau}"/>
    <ellipse cx="50" cy="44" rx="17" ry="20" fill="${peau}"/><path d="M32 44c-2-18 8-27 18-27s21 7 18 27c-2-9-7-14-18-15-10 1-16 6-18 15z" fill="${cheveux}"/></svg>`;
}
function igMoi(c, taille) {
  const url = S.igEdit?.apercuAvatar !== undefined && S.ig?.page === "editer" ? S.igEdit.apercuAvatar : c.social.profil?.avatar_url;
  if (url) return `<img class="ig-av moi" src="${url}" alt="" style="width:${taille}px;height:${taille}px;object-fit:cover">`;
  return `<span class="ig-av moi" style="width:${taille}px;height:${taille}px;font-size:${Math.round(taille * 0.4)}px">${esc((c.pilote_nom || "?")[0].toUpperCase())}</span>`;
}
const igAnneau = (html, cls = "") => `<span class="ig-anneau ${cls}">${html}</span>`;
const igBadgeHtml = `<span class="ig-badge">${IG.coche}</span>`;
const igB = (st) => (st && st.verifie === false ? "" : igBadgeHtml);
const igBadge = igBadgeHtml;

// ------------------------------------------------------------ suivi des nouveautés (animations)
function igSuivre(c) {
  const posts = c.social.posts; const notifs = c.notifications || [];
  if (!S.igConnus) { S.igConnus = new Set(posts.map((p) => p.id)); S.igNotifs = notifs.length; S.igAnim = {}; S.igAime = S.igAime || new Set(); S.igVusStars = new Set(); S.igActiviteVue = notifs.length; return; }
  for (const p of posts) {
    if (S.igConnus.has(p.id)) continue;
    S.igConnus.add(p.id);
    S.igAnim[p.id] = { t0: performance.now(), duree: 4500, likes: p.likes, com: p.commentaires || 0 };
    S.igRecent = p.id;
    setTimeout(() => igBulleActivite(p), 4600);
    igTick();
  }
  if (notifs.length < S.igNotifs) S.igNotifs = notifs.length;
  for (const n of notifs.slice(S.igNotifs)) {
    const st = c.stars.find((x) => x.id === n.star);
    if (n.type === "abonnement" && st) igBanniere(igPortrait(st, 36), `<b>${esc(st.pseudo)}</b> ${igB(st)} s'est abonné(e) au compte.`);
    else if (st && /partage/i.test(n.texte)) igBanniere(igPortrait(st, 36), `<b>${esc(st.pseudo)}</b> a partagé une publication dans sa story.`);
    else if (st && n.type === "star" && n.texte.startsWith("«") && S.ig?.page !== "dm:" + st.id)
      igBanniere(igPortrait(st, 36), `<b>${esc(st.pseudo)}</b> ${igB(st)} · nouveau message<br><span style="color:#a8a8a8">${esc(n.texte.replace(/^«\s*|\s*».*$/g, "").slice(0, 60))}…</span>`);
  }
  S.igNotifs = notifs.length;
}
function igValeur(p, k) {
  const a = S.igAnim?.[p.id]; const fin = k === "likes" ? p.likes : p.commentaires || 0;
  if (!a) return fin;
  const t = Math.min(1, (performance.now() - a.t0) / a.duree);
  if (t >= 1) { return fin; }
  return Math.round(fin * (1 - Math.pow(1 - t, 3)));
}
function igTick() {
  if (igTick.actif) return; igTick.actif = true;
  const pas = () => {
    let reste = false;
    for (const [id, a] of Object.entries(S.igAnim || {})) {
      const p = S.snap?.campagne?.social.posts.find((x) => x.id === id); if (!p) continue;
      const fini = performance.now() - a.t0 >= a.duree; if (!fini) reste = true;
      const aime = S.igAime.has(id) ? 1 : 0;
      document.querySelectorAll(`[data-cnt-likes="${id}"]`).forEach((e) => { e.textContent = igNb(igValeur(p, "likes") + aime - (e.dataset.moins ? 1 : 0)); e.classList.toggle("anim", !fini); });
      document.querySelectorAll(`[data-cnt-com="${id}"]`).forEach((e) => { e.textContent = igNb(igValeur(p, "com")); });
      if (fini) delete S.igAnim[id];
    }
    if (reste) requestAnimationFrame(pas); else igTick.actif = false;
  };
  requestAnimationFrame(pas);
}
function igCalque() {
  const ig = document.querySelector(".ig"); if (!ig) return null;
  const r = ig.getBoundingClientRect(); let k = $("#ig-calque");
  if (!k) { k = document.createElement("div"); k.id = "ig-calque"; document.body.appendChild(k); }
  Object.assign(k.style, { left: r.left + "px", top: r.top + "px", width: r.width + "px", height: r.height + "px" });
  return k;
}
function igBanniere(avatar, html) {
  const now = Date.now(); const t = Math.max(now, (igBanniere.suivante || 0));
  igBanniere.suivante = t + 3100;
  setTimeout(() => igBanniereMontrer(avatar, html), t - now);
}
function igBanniereMontrer(avatar, html) {
  const k = S.onglet === "reseau" && igCalque();
  if (!k) { toast(html.replace(/<[^>]+>/g, ""), true); return; }
  const b = document.createElement("div"); b.className = "ig-banniere"; b.innerHTML = `${avatar}<span>${html}</span>`;
  k.appendChild(b); setTimeout(() => b.remove(), 3100);
}
function igBulleActivite(p) {
  const k = S.onglet === "reseau" && igCalque();
  const txt = `♥ ${igNb(p.likes)} · 💬 ${igNb(p.commentaires || 0)} · +${igNb(p.nouveaux)} abonnés`;
  if (!k) { toast(`${RESEAU} : ${txt}`, true); return; }
  const b = document.createElement("div"); b.className = "ig-bulle-activite";
  b.innerHTML = `<span>${IG.coeur}${kfmt(p.likes)}</span><span>${IG.bulle}${kfmt(p.commentaires || 0)}</span><span>${IG.personne}+${kfmt(p.nouveaux)}</span>`;
  k.appendChild(b); setTimeout(() => b.remove(), 5200);
}

// ------------------------------------------------------------ pages
function tabReseau(c) {
  S.ig = S.ig || { page: "feed" };
  const page = S.ig.page; const s = c.social;
  const nonVue = (c.notifications || []).slice(S.igActiviteVue ?? 0).some((n) => n.type === "abonnement" || n.type === "star");
  let haut, corps;
  if (page === "editer") {
    haut = `<button data-ig="profil">${IG.retour}</button><span class="ig-titre">Modifier le profil</span><button class="ig-lien" id="ige-ok">Terminé</button>`; corps = igEditer(c);
  } else if (page === "profil") { haut = `<span class="ig-titre">${esc(igPseudo(c))}</span><button>${IG.points}</button>`; corps = igProfil(c); }
  else if (page === "abonnes" || page === "abonnements") { haut = `<button data-ig="profil">${IG.retour}</button><span class="ig-titre">${esc(igPseudo(c))}</span>`; corps = igAbonnes(c, page); }
  else if (page === "activite") { haut = `<button data-ig="feed">${IG.retour}</button><span class="ig-titre">Notifications</span>`; corps = igActivite(c); }
  else if (page === "nouveau") {
    haut = `<button data-ig="feed">${IG.croix}</button><span class="ig-titre">Nouvelle publication</span>${S.captureSel ? `<button class="ig-lien" data-publier>Partager</button>` : ""}`;
    corps = igNouveau(c);
  } else if (page === "dm") {
    haut = `<button data-ig="feed">${IG.retour}</button><span class="ig-titre">${esc(igPseudo(c))}</span>`; corps = igBoite(c);
  } else if (page.startsWith("dm:")) {
    const st = c.stars.find((x) => "dm:" + x.id === page);
    if (!st) { S.ig.page = "dm"; return tabReseau(c); }
    haut = `<button data-ig="dm">${IG.retour}</button><button class="ig-titre" data-ig="star:${st.id}" style="gap:8px">${igPortrait(st, 28)}<span>${esc(st.pseudo)} ${igB(st)}</span></button>`;
    corps = igConversation(c, st);
  } else if (page.startsWith("star:")) {
    const st = c.stars.find((x) => "star:" + x.id === page);
    if (!st) { S.ig.page = "feed"; return tabReseau(c); }
    haut = `<button data-ig="feed">${IG.retour}</button><span class="ig-titre">${esc(st.pseudo)} ${igB(st)}</span><button>${IG.points}</button>`; corps = igStar(c, st);
  } else {
    haut = `<span class="ig-logo">${RESEAU}</span><button class="ig-icone" data-ig="activite">${IG.coeur}${nonVue ? '<span class="ig-pastille"></span>' : ""}</button><button class="ig-icone" data-ig="dm">${IG.envoi}${(() => { const n = c.stars.filter((x) => x.dm_non_lus > 0).length; return n ? `<span class="ig-compte">${n}</span>` : ""; })()}</button>`;
    corps = igFeed(c);
  }
  const nav = [["feed", IG.maison], ["nouveau", IG.plus], ["activite", IG.coeur], ["profil", null]].map(([k, ic]) =>
    `<button data-ig="${k}" class="${page === k ? "actif" : ""}">${ic || igMoi(c, 26).replace('class="ig-av moi"', 'class="ig-av moi mini-avatar"')}</button>`).join("");
  const statut = `<div class="ig-statut"><span class="heure" data-ig-heure>${esc(igHeure())}</span><span class="ile"></span><span class="icones">
    <span class="reseau${S.igSignal ? "" : " aucun"}" data-ig-reseau><span class="sans">Aucun service</span><svg viewBox="0 0 18 12"><rect x="0" y="8" width="3" height="4" rx="1"/><rect x="5" y="5.5" width="3" height="6.5" rx="1" opacity=".3"/><rect x="10" y="3" width="3" height="9" rx="1" opacity=".3"/><rect x="15" y="0" width="3" height="12" rx="1" opacity=".3"/></svg><b>E</b></span>
    <span class="batterie"></span></span></div>`;
  return `<div class="ig-cadre"><div class="ig">${statut}<div class="ig-haut">${haut}</div><div class="ig-corps">${corps}</div><nav class="ig-nav">${nav}</nav><button class="ig-home" data-ig-quitter title="Quitter ${RESEAU} (Échap)" aria-label="Quitter ${RESEAU}"></button></div>
    <button class="ig-quitter" data-ig-quitter title="Quitter ${RESEAU} (Échap)" aria-label="Quitter ${RESEAU}">${IG.croix}<span>Quitter</span></button></div>`;
}
function igStories(c) {
  const moi = `<button class="ig-story" data-ig="nouveau"><span style="position:relative">${igAnneau(igMoi(c, 58), "vu")}<span style="position:absolute;right:0;bottom:2px;width:20px;height:20px;border-radius:50%;background:var(--ig-blue);border:2px solid #000;display:grid;place-items:center;font-weight:700;font-size:15px;line-height:1">+</span></span><span>Story</span></button>`;
  const stars = c.stars.slice().sort((a, b) => (S.igVusStars.has(a.id) ? 1 : 0) - (S.igVusStars.has(b.id) ? 1 : 0)).map((st) =>
    `<button class="ig-story" data-ig="star:${st.id}">${igAnneau(igPortrait(st, 58), S.igVusStars.has(st.id) ? "vu" : "")}<span>${esc(st.pseudo)}</span></button>`).join("");
  return `<div class="ig-stories">${moi}${stars}</div>`;
}
function igMedia(p) {
  if (p.type !== "resume") return `<div class="ig-media" data-ig-tap="${p.id}"><img src="${p.url}" alt="" draggable="false"></div>`;
  const st = p.stats;
  return `<div class="ig-media resume" data-ig-tap="${p.id}"><div class="titre-etape">${esc((p.legende.split(":")[1] || p.legende).trim())}</div>
    ${miniTrace(st.trace).replace("<svg ", '<svg class="trace" ')}
    <div class="stats"><span><b>${st.legs}</b>legs</span><span><b>${st.heures} h</b>de vol</span><span><b>${vol(st.carburant_l)}</b>essence</span><span><b>${st.retard_j > 0 ? "+" + st.retard_j + " j" : "✓"}</b>planning</span></div></div>`;
}
function igLegende(t) { return esc(t).replace(/(#[\wÀ-ÿ]+)/g, '<span style="color:#e0f1ff">$1</span>').replace(/(@[\w.]+)/g, '<span style="color:#e0f1ff">$1</span>'); }
function igPost(c, p) {
  const aime = S.igAime.has(p.id); const anim = !!S.igAnim[p.id];
  const likes = igValeur(p, "likes") + (aime ? 1 : 0); const com = igValeur(p, "com");
  const sous = p.type === "sponsorise" || p.marque ? `<small class="sponso">Partenariat rémunéré avec ${esc(p.marque || p.mention || "")}</small>` : p.lieu ? `<small>${esc(p.lieu)}</small>` : "";
  const partageurs = (p.partage_par || []).map((nom) => c.stars.find((x) => x.nom === nom)).filter(Boolean);
  const ligneLikes = partageurs.length
    ? `Aimé par <b>${esc(partageurs[0].pseudo)}</b> et <b><span data-cnt-likes="${p.id}" data-moins="1">${igNb(likes - 1)}</span> autres personnes</b>`
    : `<span data-cnt-likes="${p.id}" class="ig-chiffre ${anim ? "anim" : ""}">${igNb(likes)}</span> J'aime`;
  return `<article class="ig-post ${S.igRecent === p.id && anim ? "entre" : ""}" id="igp-${p.id}">
    <div class="ig-post-haut">${igAnneau(igMoi(c, 32), "vu")}<div class="noms"><b>${esc(igPseudo(c))}</b>${sous}</div><button data-ig-menu="${p.id}" title="Options">${IG.points}</button></div>
    ${igMedia(p)}
    <div class="ig-actions"><button data-ig-aime="${p.id}" class="${aime ? "aime" : ""}">${IG.coeur}</button><button>${IG.bulle}</button><button>${IG.envoi}</button><button class="droite">${IG.signet}</button></div>
    <div class="ig-likes">${ligneLikes}</div>
    ${p.legende && p.type !== "resume" ? `<div class="ig-legende"><b>${esc(igPseudo(c))}</b>${igLegende(p.legende)}</div>` : p.type === "resume" ? `<div class="ig-legende"><b>${esc(igPseudo(c))}</b>${igLegende(p.legende)} · ${esc(p.stats.itineraire)} · objectif ${esc(p.stats.objectif)}</div>` : ""}
    ${partageurs.length ? `<div class="ig-partage">${IG.repost.replace("<svg", '<svg style="width:13px;height:13px;vertical-align:-2px"')} Partagé par ${partageurs.map((x) => `<b>${esc(x.pseudo)}</b>`).join(", ")}</div>` : ""}
    ${com ? `<div class="ig-com">Afficher les <span data-cnt-com="${p.id}">${igNb(com)}</span> commentaires</div>` : ""}
    <div class="ig-date">${igQuand(p.horloge, c.horloge_utc)}</div></article>`;
}
function igFeed(c) {
  const posts = c.social.posts.slice().reverse();
  const vide = `<div class="ig-vide">${IG.photo}<h4>Partager des photos</h4><div>Les captures partagées pendant le tour du monde apparaissent ici.</div><button class="ig-lien" data-ig="nouveau" style="margin-top:14px">Partager une première photo</button></div>`;
  return igStories(c) + (posts.length ? posts.map((p) => igPost(c, p)).join("") : vide);
}
function igGrilleMoi(c) {
  return c.social.posts.slice().reverse().map((p) => `<button class="tuile" data-ig-voir="${p.id}">${p.type === "resume"
    ? `<div class="ig-media resume" style="aspect-ratio:auto;height:100%">${miniTrace(p.stats.trace).replace("<svg ", '<svg class="trace" ')}</div>` : `<img src="${p.url}" alt="">`}
    ${p.partage_par ? `<span class="coin">${IG.repost}</span>` : ""}
    <span class="survol"><span>${IG.coeur}${kfmt(p.likes)}</span><span>${IG.bulle}${kfmt(p.commentaires || 0)}</span></span></button>`).join("");
}
function igProfil(c) {
  const s = c.social; const pos = c.position?.icao || "";
  return `<div class="ig-profil"><div class="ig-profil-haut">${igAnneau(igMoi(c, 84), s.posts.length ? "" : "vu")}
    <div class="ig-compteurs"><div><b>${igNb(s.posts.length)}</b><span>publications</span></div><button data-ig="abonnes"><b>${kfmt(s.followers)}</b><span>followers</span></button><button data-ig="abonnements"><b>${c.stars.filter((x) => x.suivi).length}</b><span>suivi(e)s</span></button></div></div>
    <div class="ig-nom">${esc(c.pilote_nom)}</div>
    <div class="ig-bio"><span class="gris">Pilote · aventurier</span>${s.profil?.bio ? "\n" + igLegende(s.profil.bio) : ""}
✈️ Tour du monde en ${esc(c.avion.nom)}
📍 Étape ${c.etape_suivante} · ${esc(pos)}${c.sponsor && c.sponsor.actif ? `\n🤝 avec ${esc(c.sponsor.nom)}` : ""}${s.profil?.lien ? `\n<span class="ig-lien-bio">🔗 ${esc(s.profil.lien)}</span>` : ""}</div>
    <div class="ig-boutons"><button class="ig-btn" data-ig="editer">Modifier le profil</button><a class="ig-btn" href="/api/social/export" download title="Toutes les publications dans une page HTML autonome">Exporter (HTML)</a></div></div>
    <div class="ig-onglets"><button>${IG.grille}</button></div>
    ${s.posts.length ? `<div class="ig-grille">${igGrilleMoi(c)}</div>` : `<div class="ig-vide">${IG.photo}<h4>Aucune publication</h4></div>`}`;
}
// listes Abonnés / Suivi(e)s. Seuls les comptes connus (stars, marques, proches) sont chargés ;
// le reste de la liste « ne charge pas » : en tour du monde, le réseau (EDGE ou aucun service) ne suit pas.
function igAbonnes(c, page) {
  const abonnes = c.stars.filter((st) => !st.desinteresse);
  const suivis = c.stars.filter((st) => st.suivi);
  const liste = page === "abonnes" ? abonnes : suivis;
  const onglets = `<div class="ig-abo-onglets"><button data-ig="abonnes" class="${page === "abonnes" ? "actif" : ""}"><b>${kfmt(c.social.followers)}</b> followers</button><button data-ig="abonnements" class="${page === "abonnements" ? "actif" : ""}"><b>${suivis.length}</b> suivi(e)s</button></div>`;
  const recherche = `<div class="ig-abo-recherche"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg><span>Rechercher</span></div>`;
  const ligne = (st) => `<div class="ig-abo-ligne"><button class="ig-abo-qui" data-ig="star:${st.id}">${igPortrait(st, 50)}<span class="txt"><b>${esc(st.pseudo)} ${igB(st)}</b><small>${esc(st.nom)}</small></span></button>
      ${page === "abonnes" && !st.suivi ? `<button class="ig-btn bleu" data-suivre="${st.id}">Suivre en retour</button>` : `<button class="ig-btn" data-ig="dm:${st.id}">Message</button>`}</div>`;
  const reste = page === "abonnes" ? Math.max(0, c.social.followers - abonnes.length) : 0;
  const vide = !liste.length && !reste ? `<div class="ig-vide">${IG.personne}<h4>${page === "abonnes" ? "Followers" : "Comptes suivis"}</h4><div>${page === "abonnes" ? "Les personnes qui suivent le tour apparaîtront ici." : "Les comptes suivis apparaîtront ici."}</div></div>` : "";
  const pied = reste ? `<div class="ig-abo-echec" data-ig-abo-echec>${igAboEchec(reste)}</div>` : "";
  return onglets + recherche + (liste.length ? `<div class="ig-section-titre">${page === "abonnes" ? "Tous les followers" : "Comptes suivis"}</div>` : "") + liste.map(ligne).join("") + vide + pied;
}
function igAboEchec(reste) {
  return `<div class="ig-abo-flou">${Array.from({ length: 3 }, () => `<div class="ig-abo-squelette"><i></i><span><em></em><em></em></span></div>`).join("")}</div>
    <div class="ig-abo-msg"><b>${S.igSignal ? "Impossible de charger la suite" : "Aucune connexion Internet"}</b>
    ${igNb(reste)} autre${reste > 1 ? "s" : ""} follower${reste > 1 ? "s" : ""} · ${S.igSignal ? "connexion EDGE trop lente" : "aucun service"}<button class="ig-lien" data-ig-abo-reessayer>Réessayer</button></div>`;
}
function igBriefsMarque(st) {
  const b = st.brief;
  const actif = b ? `<div class="ig-carte-defi"><b>📸 Demande en cours : ${esc(b.titre)}</b>${esc(b.texte)}<br><span class="gris">Cachet ${eur(b.cachet_eur)} · à publier avant le ${jjmm(b.echeance)} avec ${esc(st.hashtag)} dans la légende</span></div>`
    : `<div class="ig-carte-defi" style="border-style:dashed"><b>📸 Pas de demande en cours</b>La marque reprendra contact quand le tour passera dans sa région.</div>`;
  const ico = { reussi: "✅", expire: "⌛", manque: "—" }, lib = { reussi: "réalisé", expire: "délai dépassé", manque: "région déjà passée" };
  const faits = (st.briefs_faits || []).map((f) => `<div>${ico[f.statut] || ""} ${esc(f.titre)} <span class="gris">· ${lib[f.statut] || f.statut}</span></div>`).join("");
  return actif + (faits ? `<div class="ig-carte-defi" style="border-style:dashed"><b>Demandes passées</b>${faits}</div>` : "");
}
// followers affichés d'un compte : audience de base + nous (si on le suit) + retombées de nos publications
// (marque : publications avec son hashtag ; star ou marque : publications qui la mentionnent en @pseudo)
const igSansAcc = (t) => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
function igAudience(c, st) {
  let n = st.audience + (st.suivi ? 1 : 0);
  const tag = st.hashtag ? igSansAcc(st.hashtag) : null; const at = "@" + igSansAcc(st.pseudo);
  for (const p of c.social?.posts || []) {
    const l = igSansAcc(p.legende);
    if (tag && l.includes(tag)) n += Math.round((p.likes || 0) * 0.02);     // le hashtag fait découvrir la marque
    if (l.includes(at)) n += Math.round((p.likes || 0) * 0.01);             // la mention renvoie vers le compte
  }
  return n;
}
// nombre de publications affiché : plausible pour le type de compte (les profils ne montrent que 9 vraies photos)
function igNbPubs(st) {
  const reelles = (S.starImgs[st.id]?.photos || []).length; const h = igHash(st.id + "pubs");
  const fictif = st.locale ? 24 + h % 160 : st.proche ? 38 + h % 90 : st.marque ? 260 + h % 1500 : 340 + h % 2700;
  return reelles ? Math.max(reelles, fictif) : 0;
}
const igRoue = () => `<span class="ig-roue">${Array.from({ length: 8 }, (_, i) => `<i style="transform:rotate(${i * 45}deg);opacity:${0.25 + i * 0.1}"></i>`).join("")}</span>`;
function igPubEchec(reste) {
  return `<div class="ig-abo-msg"><b>${S.igSignal ? "Impossible de charger les publications" : "Aucune connexion Internet"}</b>
    ${igNb(reste)} autre${reste > 1 ? "s" : ""} publication${reste > 1 ? "s" : ""} · ${S.igSignal ? "connexion EDGE trop lente" : "aucun service"}<button class="ig-lien" data-ig-pub-reessayer>Réessayer</button></div>`;
}
// lance (ou relance) le faux chargement de la suite d'un profil : roue 1,5 à 3,5 s puis échec
function igPubCharger(z) {
  const id = z.dataset.igPubSuite; const reste = +z.dataset.reste;
  z.innerHTML = igRoue(); clearTimeout(z._t);
  z._t = setTimeout(() => {
    (S.igPubEchec = S.igPubEchec || new Set()).add(id);
    if (!z.isConnected) return;
    z.innerHTML = igPubEchec(reste);
    z.querySelector("[data-ig-pub-reessayer]").onclick = () => { S.igPubEchec.delete(id); igPubCharger(z); };
  }, 1500 + Math.random() * 2000);
}
function igStar(c, st) {
  const h = igHash(st.pseudo); const nbPubs = igNbPubs(st); const nbAbo = st.proche ? 63 + ((h >>> 4) % 40) : st.marque ? 12 + ((h >>> 4) % 140) : 90 + ((h >>> 4) % 900);
  const photos = S.starImgs[st.id]?.photos || [];
  const reelles = photos.map((u, i) => `<div class="tuile" data-star-photo="${i}"><img src="${u}" alt="" loading="lazy"></div>`).join("");
  // au-delà des photos réelles (9 max), la suite du profil « charge »… et échoue faute de réseau
  const reste = nbPubs - photos.length;
  const tuiles = reelles + (reste > 0 && photos.length ? Array.from({ length: Math.min(6, reste) }, () => `<div class="tuile ig-tuile-vide"></div>`).join("") : "");
  const suite = reste > 0 && photos.length ? `<div class="ig-pub-suite" data-ig-pub-suite="${st.id}" data-reste="${reste}">${S.igPubEchec?.has(st.id) ? igPubEchec(reste) : igRoue()}</div>` : "";
  const msgs = (st.messages || []).filter((m) => m.type !== "abonnement").slice().reverse().map((m) => `<div class="ig-bulle">${esc(m.texte)}<small>${igQuand(m.horloge, c.horloge_utc)}</small></div>`).join("");
  return `<div class="ig-profil"><div class="ig-profil-haut">${igAnneau(igPortrait(st, 84), "vu")}
    <div class="ig-compteurs"><div><b>${igNb(nbPubs)}</b><span>publications</span></div><div><b>${(() => { const n = igAudience(c, st); return n < 1e6 ? igNb(n) : kfmt(n); })()}</b><span>followers</span></div><div><b>${igNb(nbAbo)}</b><span>suivi(e)s</span></div></div></div>
    <div class="ig-nom">${esc(st.nom)} ${igB(st)}</div>
    <div class="ig-bio"><span class="gris">${esc(st.profil)}</span>
${esc(st.bio)}
📍 ${esc(st.origine)}</div>
    ${st.marque ? `<div class="ig-affinite">🏷️ Compte de marque · hashtag <b>${esc(st.hashtag)}</b></div>` : st.proche ? `<div class="ig-affinite">❤️ Abonnée de tout cœur, quoi qu'il arrive.</div>` : `<div class="ig-affinite">Affinité · ${n0(st.affinite)}/100${st.desinteresse ? " · ne suit plus l'aventure" : ""}${st.partages ? ` · ${st.partages} partage(s)` : ""}<div class="rail"><i style="width:${st.affinite}%"></i></div></div>`}
    <div class="ig-boutons"><button class="ig-btn ${st.suivi ? "" : "bleu"}" data-suivre="${st.id}">${st.suivi ? "Suivi(e) ⌄" : st.desinteresse ? "Suivre" : "Suivre en retour"}</button><button class="ig-btn" data-ig="dm:${st.id}">Message</button></div>
    <div style="margin-top:8px;font-size:12px;color:var(--ig-sec)">${st.desinteresse ? "Désabonné(e)" : `<span class="ig-chip" style="margin:0">Abonné(e)</span> depuis ${st.depuis ? igQuand(st.depuis, c.horloge_utc).toLowerCase() : "peu"}`}${st.rival ? ` · rival de ${esc(st.rival)}` : ""}</div></div>
    ${st.defi ? `<div class="ig-carte-defi"><b>🎯 Défi : ${esc(st.defi.titre)}</b>Échéance ${jjmm(st.defi.echeance)}${st.defi.engage ? " · engagé" : " · proposé sur un itinéraire du prochain choix"}</div>` : ""}
    ${st.marque || st.proche ? "" : `<div class="ig-carte-defi" style="border-style:dashed"><b>🔑 Porte possible</b>${esc(st.porte)}</div>`}

    <div class="ig-onglets"><button>${IG.grille}</button></div>${tuiles ? `<div class="ig-grille">${tuiles}</div>${suite}` : `<div class="ig-vide" style="padding:36px 16px">${IG.photo || ""}<b>Aucune publication</b></div>`}`;
}
function igEditer(c) {
  const p = c.social.profil || {};
  if (!S.igEdit) S.igEdit = { nom: p.nom || c.pilote_nom, pseudo: p.pseudo || igPseudo(c), bio: p.bio || "", lien: p.lien || "", avatar: p.avatar || null, apercuAvatar: p.avatar_url || null, choix: false };
  const e = S.igEdit;
  const caps = c.social.captures.slice().reverse();
  const choix = e.choix ? `<div class="ig-choix" style="margin-top:10px">${caps.map((x) => `<button data-ige-avatar="${x.id}" class="${x.id === e.avatar ? "sel" : ""}"><img src="${x.url}" alt=""></button>`).join("")
    || '<div class="ig-vide" style="grid-column:1/-1;padding:16px">Aucune capture : les photos se prennent dans MSFS.</div>'}</div>
    ${e.avatar ? '<button class="ig-lien" data-ige-avatar="" style="color:var(--ig-red)!important;margin-top:8px">Supprimer la photo actuelle</button>' : ""}` : "";
  const champ = (id, lib, val, extra = "") => `<label class="ig-edit"><span>${lib}</span><input id="ige-${id}" value="${esc(val)}" ${extra}></label>`;
  return `<div style="text-align:center;padding:18px 14px 8px">${igMoi(c, 86)}<div><button class="ig-lien" id="ige-photo" style="margin-top:10px">${e.choix ? "Fermer" : "Modifier la photo"}</button></div>${choix}</div>
    <div class="ig-form">${champ("nom", "Nom", e.nom, 'maxlength="30"')}${champ("pseudo", "Nom d'utilisateur", e.pseudo, 'maxlength="30" autocapitalize="off" spellcheck="false"')}
    <label class="ig-edit"><span>Bio</span><textarea id="ige-bio" maxlength="150" rows="3">${esc(e.bio)}</textarea><small id="ige-compte">${e.bio.length} / 150</small></label>
    ${champ("lien", "Lien", e.lien, 'maxlength="60" placeholder="Ajouter un lien"')}</div>
    <div class="ig-reglages">Le nom et le nom d'utilisateur apparaissent sur les publications, le profil et dans les messages privés.</div>`;
}
function igBoite(c) {
  const convs = c.stars.filter((st) => st.dm?.length).sort((a, b) => (a.dm[a.dm.length - 1].horloge < b.dm[b.dm.length - 1].horloge ? 1 : -1));
  if (!convs.length) return `<div class="ig-vide">${IG.envoi}<h4>Messages</h4><div>Les messages privés apparaissent ici.</div></div>`;
  return `<div class="ig-section-titre">Messages</div>` + convs.map((st) => {
    const der = st.dm[st.dm.length - 1]; const nl = st.dm_non_lus > 0;
    return `<button class="ig-conv ${nl ? "non-lu" : ""}" data-ig="dm:${st.id}">${igAnneau(igPortrait(st, 52), nl ? "" : "vu")}
      <span class="txt"><b>${esc(st.nom)}</b><small>${nl ? `${st.dm_non_lus > 1 ? st.dm_non_lus + " nouveaux messages" : esc(der.texte)}` : esc(der.texte)} · ${igQuand(der.horloge, c.horloge_utc).replace("Il y a ", "")}</small></span>
      ${nl ? '<span class="ig-point-bleu"></span>' : ""}</button>`;
  }).join("");
}
function igConversation(c, st) {
  const bulles = st.dm.map((m) => `<div class="ig-dm ${m.aime ? "aime" : ""}" data-dm-aimer="${st.id}|${m.horloge}" title="Double-clic pour aimer">
      <span class="ig-dm-texte">${esc(m.texte)}${m.suite ? `<small>${esc(m.suite)}</small>` : ""}${m.aime ? '<span class="ig-dm-reaction">❤️</span>' : ""}</span>
      <button class="ig-dm-coeur" data-dm-coeur="${st.id}|${m.horloge}" title="${m.aime ? "Ne plus aimer" : "Aimer"}">${IG.coeur}</button>
      <div class="ig-dm-heure">${igQuand(m.horloge, c.horloge_utc)}</div></div>`).join("");
  return `<div class="ig-dm-entete">${igPortrait(st, 76)}<b>${esc(st.nom)}</b><small>${esc(st.pseudo)} · ${kfmt(igAudience(c, st))} followers</small>
      <button class="ig-btn" data-ig="star:${st.id}" style="flex:0;margin-top:8px">Voir le profil</button></div>
    <div class="ig-dm-fil">${bulles || '<div class="ig-vide">Aucun message.</div>'}${(S.igEnvois?.[st.id] || []).map((e, k) => `
      <div class="ig-dm moi ${e.etat}"><span class="ig-dm-texte">${esc(e.texte)}</span>${e.etat === "echec" ? '<span class="ig-dm-erreur" title="Non envoyé">!</span>' : ""}
        <div class="ig-dm-heure">${e.etat === "envoi" ? "Envoi…" : `Échec de l'envoi : problème de réseau. <button class="ig-lien" data-dm-reessayer="${st.id}|${k}">Réessayer</button>`}</div></div>`).join("")}</div>
    <div class="ig-dm-saisie"><input id="ige-dm" placeholder="Message…" value="${esc(S.igBrouillon?.[st.id] || "")}" autocomplete="off"><button class="ig-lien" id="ig-dm-envoyer" data-star="${st.id}">Envoyer</button></div>`;
}
function igActivite(c) {
  S.igActiviteVue = (c.notifications || []).length;
  const items = [];
  for (const n of c.notifications || []) {
    const st = c.stars.find((x) => x.id === n.star);
    if (n.type === "abonnement" && st) items.push({ t: n.horloge, html: `<button data-ig="star:${st.id}">${igPortrait(st, 44)}</button><span class="txt"><b>${esc(st.pseudo)}</b> ${igB(st)} s'est abonné(e) au compte. <small>${igQuand(n.horloge, c.horloge_utc)}</small></span><button class="ig-btn bleu" style="flex:0" data-ig="star:${st.id}">Voir</button>` });
    else if (n.type === "star" && st && n.texte.startsWith("«")) items.push({ t: n.horloge, html: `<button data-ig="dm:${st.id}">${igPortrait(st, 44)}</button><span class="txt"><b>${esc(st.pseudo)}</b> a envoyé un message. <small>${igQuand(n.horloge, c.horloge_utc)}</small></span><button class="ig-btn" style="flex:0" data-ig="dm:${st.id}">Lire</button>` });
    else if (n.type === "star" && st) items.push({ t: n.horloge, html: `<button data-ig="star:${st.id}">${igPortrait(st, 44)}</button><span class="txt"><b>${esc(st.pseudo)}</b> ${esc(n.texte)} <small>${igQuand(n.horloge, c.horloge_utc)}</small></span>` });
  }
  for (const p of c.social.posts) {
    const vign = p.type === "resume" ? `<span class="vignette" style="display:grid;place-items:center;color:var(--ig-sec)">✈</span>` : `<img class="vignette" src="${p.url}" alt="">`;
    items.push({ t: p.horloge, html: `<span class="ic coeur">${IG.coeur}</span><span class="txt"><b>${igNb(p.likes)} personnes</b> ont aimé la publication${p.commentaires ? ` et <b>${igNb(p.commentaires)}</b> l'ont commentée` : ""}. +${igNb(p.nouveaux)} abonnés. <small>${igQuand(p.horloge, c.horloge_utc)}</small></span><button data-ig-voir="${p.id}">${vign}</button>` });
  }
  items.sort((a, b) => (a.t < b.t ? 1 : -1));
  if (!items.length) return `<div class="ig-vide">${IG.coeur}<h4>Activité des publications</h4><div>Les J'aime, commentaires et nouveaux abonnements apparaissent ici.</div></div>`;
  const ref = new Date(c.horloge_utc); const age = (t) => (ref - new Date(t)) / 864e5;
  const groupes = [["Aujourd'hui", (x) => age(x.t) < 1], ["Cette semaine", (x) => age(x.t) >= 1 && age(x.t) < 7], ["Plus tôt", (x) => age(x.t) >= 7]];
  return groupes.map(([titre, f]) => { const g = items.filter(f); return g.length ? `<div class="ig-section-titre">${titre}</div>` + g.map((x) => `<div class="ig-activite">${x.html}</div>`).join("") : ""; }).join("");
}
function igReglagesHtml(c) {
  const s = c.social;
  return `<div class="ig-reglages">Dossier des captures MSFS<div class="ig-champ-dossier"><input id="f-dossier" placeholder="ex. C:\\Users\\…\\Pictures\\Screenshots" value="${esc(s.dossier_captures)}"><button id="f-dossier-parcourir" title="Parcourir… (choisir le dossier dans l'explorateur Windows)"><svg viewBox="0 0 24 24"><path d="M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2h8.5A1.5 1.5 0 0 1 21 8.5v9a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5z"/></svg></button></div><div style="display:flex;gap:16px"><button class="ig-lien" id="f-dossier-ok">Surveiller ce dossier</button>${s.dossier_captures ? '<button class="ig-lien" id="f-dossier-ouvrir">📂 Ouvrir le dossier</button>' : ""}</div>
    ${(() => { const e = S.snap?.captures_etat; if (!s.dossier_captures) return '<div style="margin-top:6px;color:var(--ig-red)">Aucun dossier défini.</div>';
      if (!e || !e.lecture) return '<div style="margin-top:6px">Lecture du dossier en attente…</div>';
      if (!e.existe) return '<div style="margin-top:6px;color:var(--ig-red)">Dossier introuvable sur ce PC.</div>';
      const imp = s.captures.filter((x) => x.fichier).length;
      return `<div style="margin-top:6px">Dossier lu à ${e.lecture} : <b>${e.images_jour}</b> image(s) du jour · ${imp} importée(s)${e.erreur ? ` · <span style="color:var(--ig-red)">${esc(e.erreur)}</span>` : ""}</div>`; })()}
    <div style="margin-top:6px">Les photos du jour apparaissent ici ; celles prises en vol avec le sim connecté gardent leur position et leur heure exactes. ${s.posts_max_par_jour} publications max par jour ; sans publication pendant 3 jours, les followers s'érodent.</div></div>`;
}
// demandes de marques en cours : la photo convient-elle ? bouton pour ajouter le hashtag
function igBriefsPub(a) {
  const briefs = a?.briefs || []; if (!briefs.length) return "";
  const leg = (S.legende || "").toLowerCase();
  return `<div class="ig-briefs">${briefs.map((b) => { const present = leg.includes(b.hashtag.toLowerCase());
    return `<div class="ig-brief ${b.ok ? "ok" : ""}"><div><b>${esc(b.marque)}</b> · ${esc(b.titre)}<small>${b.ok ? `✓ Photo conforme · cachet ${eur(b.cachet_eur)}` : `✗ ${esc(b.raison)}`} · avant le ${jjmm(b.echeance)}${b.exclusivite ? `<br><span style="color:var(--ig-red)">⚠ Exclusivité ${esc(b.exclusivite)} : violation du contrat</span>` : ""}</small></div>
      ${present ? `<span class="ig-chip" style="margin:0">${esc(b.hashtag)} ✓</span>` : `<button class="ig-btn ${b.ok ? "bleu" : ""}" data-hashtag="${esc(b.hashtag)}">+ ${esc(b.hashtag)}</button>`}</div>`; }).join("")}</div>`;
}
function igNouveau(c) {
  const s = c.social;
  const caps = s.captures.filter((x) => !x.publiee && !x.delai?.expiree).slice().reverse();
  const expirees = s.captures.filter((x) => !x.publiee && x.delai?.expiree).length;
  const delai = (x) => { const d = x.delai || {}; const h = d.reste_h ?? 0;
    const reste = h >= 1 ? `encore ${Math.floor(h)} h` : `encore ${Math.max(1, Math.round(h * 60))} min`;
    return { reste, bonus: d.bonus_fraicheur || 1, txt: d.bonus_fraicheur > 1 ? `fraîche ×${String(d.bonus_fraicheur).replace(".", ",")}` : "du jour" }; };
  if (S.captureSel && !caps.find((x) => x.id === S.captureSel)) S.captureSel = null;
  const sel = caps.find((x) => x.id === S.captureSel);
  const reglages = igReglagesHtml(c);
  if (!caps.length) return `<div class="ig-vide">${IG.photo}<h4>Aucune capture</h4><div>Les photos prises dans MSFS apparaissent ici si la télémétrie correspond.</div>${c.social.dossier_captures ? "" : '<div style="margin-top:8px;color:var(--ig-red)">Aucun dossier de captures défini.</div>'}</div>${reglages}`;
  const a = S.apercuPub;
  const m = sel?.meta;
  const apercu = sel ? `<div class="ig-apercu-grand"><img src="${sel.url}" alt=""><button class="ig-desel" id="ig-desel" title="Annuler la sélection">${IG.croix}</button><span class="meta">${m.sans_telemetrie ? "Sans télémétrie" : m.au_sol ? "Au sol" : `En vol · ${n0(m.hauteur_sol_ft)} ft`} · ${esc(m.lumiere)}${m.meteo_dramatique ? " · météo dramatique" : ""}</span><span class="delai ${delai(sel).bonus > 1 ? "frais" : ""}">⏱ ${delai(sel).txt} · ${delai(sel).reste}</span></div>`
    : `<div class="ig-vide" style="padding:28px">Sélection d'une capture ci-dessous.</div>`;
  const grille = `<div class="ig-choix">${caps.map((x) => `<button data-capture="${x.id}" class="${x.id === S.captureSel ? "sel" : ""}"><img src="${x.url}" alt="">${delai(x).bonus > 1 ? '<span class="frais-pastille">●</span>' : ""}</button>`).join("")}</div>
    <div class="ig-reglages" style="margin-top:8px">Publication possible jusqu'à minuit (heure locale) le jour de la prise de vue. Bonus si publiée vite : ×1,3 la première heure, ×1,15 jusqu'à 3 h.${expirees ? ` ${expirees} capture(s) expirée(s).` : ""}</div>`;
  const form = sel ? `<div class="ig-champ">${igMoi(c, 32)}<textarea id="f-legende" rows="3" placeholder="Ajoutez une légende…">${esc(S.legende)}</textarea></div>
    <div class="ig-ligne"><span>Partenariat rémunéré<small>Mention du sponsor · attrait −20 %</small></span><button class="ig-interrupteur ${S.sponsorise ? "on" : ""}" id="ig-sponso"></button></div>
    <div class="ig-portee">${a ? `Portée estimée <b>≈ ${igNb(a.likes)}</b> J'aime · <b>+${igNb(a.nouveaux)}</b> abonnés<div style="color:var(--ig-sec);font-size:12px;margin-top:2px">${a.remunere && !S.sponsorise ? "Partenariat rémunéré (hashtag de marque) : attrait −20 % · " : ""}Attrait ×${a.attrait}${a.saturation > 0.2 ? ` · saturation ${Math.round(a.saturation * 100)} %` : ""}</div>
      <div class="facteurs-ig">${Object.entries(a.facteurs).map(([k, v]) => `<span>${esc(k)} ×${v}</span>`).join("")}</div>` : "Calcul de la portée…"}</div>
    ${igBriefsPub(a)}
    <div style="padding:0 14px 6px"><button class="ig-btn bleu" data-publier style="width:100%">Partager</button></div>` : "";
  return apercu + form + grille + reglages;
}
// photo agrandie dans l'écran Altigram ; un clic la referme
function igZoom(box, anime) {
  const ig = box.querySelector(".ig"); if (!ig) return;
  ig.querySelector(".ig-zoom")?.remove();
  if (!S.igZoom || !S.ig?.page?.startsWith("star:")) { S.igZoom = null; return; }
  const z = document.createElement("div"); z.className = "ig-zoom" + (anime ? " ouvre" : "");
  z.innerHTML = `<img src="${S.igZoom}" alt="">`;
  z.onclick = () => { z.classList.add("ferme"); S.igZoom = null; setTimeout(() => z.remove(), 180); };
  ig.appendChild(z);
}

// menu « … » d'une publication : feuille d'actions façon Instagram
function igMenuPost(id) {
  const ig = document.querySelector("#contenu .ig"); if (!ig) return;
  ig.querySelector(".ig-voile")?.remove();
  const voile = document.createElement("div"); voile.className = "ig-voile";
  const fermer = () => { voile.classList.add("ferme"); setTimeout(() => voile.remove(), 160); };
  const afficher = (html) => { voile.innerHTML = `<div class="ig-feuille">${html}</div>`; };
  afficher(`<button class="rouge" data-f="suppr">Supprimer</button><button data-f="annuler">Annuler</button>`);
  voile.onclick = async (e) => {
    if (e.target === voile) return fermer();
    const f = e.target.closest("[data-f]")?.dataset.f;
    if (f === "annuler") fermer();
    else if (f === "suppr") afficher(`<div class="ig-feuille-titre"><b>Supprimer la publication ?</b><span>Les abonnés gagnés restent acquis, mais la photo ne comptera plus pour les objectifs.</span></div>
      <button class="rouge" data-f="ok">Supprimer</button><button data-f="annuler">Annuler</button>`);
    else if (f === "ok") {
      const ok = e.target.closest("[data-f]");
      const r = await occupe(ok, () => act("social/supprimer", { id }));
      fermer();
      if (r) { const el = document.getElementById("igp-" + id); if (el) el.classList.add("sortie"); setTimeout(() => { S.sigContenu = ""; rendreTout(true); }, 250); toast("Publication supprimée.", true); }
    }
  };
  ig.appendChild(voile);
}

// retour visuel des boutons Altigram : bouton « occupé » (anneau) pendant l'action
async function occupe(boutons, action) {
  const bs = [].concat(boutons).filter(Boolean);
  if (bs.some((b) => b.classList.contains("charge"))) return null;
  bs.forEach((b) => { b.classList.add("charge"); b.disabled = true; });
  try { return await action(); } finally { bs.forEach((b) => { b.classList.remove("charge"); b.disabled = false; }); }
}
async function publierCapture(box) {
  if (!S.captureSel) return;
  const avant = S.snap.campagne.social.posts.length;
  const r = await occupe([...box.querySelectorAll("[data-publier]")], async () => {
    const res = await agir("/api/social/publier", { capture_id: S.captureSel, legende: S.legende, sponsorise: S.sponsorise });
    // attendre que la publication arrive dans l'état du jeu (instantané suivant) avant d'afficher le fil
    for (let i = 0; res && i < 20 && S.snap.campagne.social.posts.length <= avant; i++) await new Promise((ok) => setTimeout(ok, 100));
    return res;
  });
  if (!r) return;
  toast(`Publié : ${r.resultat.likes} likes, +${r.resultat.nouveaux} followers${r.resultat.partage_par ? " · partagé par " + r.resultat.partage_par.join(", ") : ""}`, true);
  S.captureSel = null; S.apercuPub = null; S.legende = ""; S.sponsorise = false; S.ig.page = "feed"; S.sigContenu = ""; rendreTout(true);
  box.querySelector(".ig-corps")?.scrollTo(0, 0);
}
function brancherIg(box) {
  if (!box.querySelector(".ig")) return;
  const aller = (page) => {
    if (page.startsWith("star:")) { S.igVusStars.add(page.slice(5)); chargerImagesStars().then(() => rendreTout(true)); }
    if (page !== "editer") S.igEdit = null;
    if (page.startsWith("dm:")) act("social/dm/lire", { id: page.slice(3) });
    S.ig.page = page; S.sigContenu = ""; rendreTout(true); box.querySelector(".ig-corps")?.scrollTo(0, 0);
    const corps = box.querySelector(".ig-corps"); if (corps) { corps.classList.remove("ig-entree"); void corps.offsetWidth; corps.classList.add("ig-entree"); }
  };
  box.querySelectorAll("[data-ig]").forEach((b) => (b.onclick = () => aller(b.dataset.ig)));
  box.querySelectorAll("[data-star-photo]").forEach((t) => (t.onclick = () => {
    const st = S.snap.campagne.stars.find((x) => "star:" + x.id === S.ig.page); const u = S.starImgs[st?.id]?.photos?.[+t.dataset.starPhoto];
    if (u) { S.igZoom = u; igZoom(box, true); }
  }));
  igZoom(box, false);
  const aimer = (id, force) => {
    if (S.igAime.has(id) && !force) S.igAime.delete(id); else S.igAime.add(id);
    const p = S.snap.campagne.social.posts.find((x) => x.id === id); const on = S.igAime.has(id);
    box.querySelectorAll(`[data-ig-aime="${id}"]`).forEach((b) => { b.classList.remove("aime"); void b.offsetWidth; b.classList.toggle("aime", on); });
    box.querySelectorAll(`[data-cnt-likes="${id}"]`).forEach((e) => (e.textContent = igNb(igValeur(p, "likes") + (on ? 1 : 0) - (e.dataset.moins ? 1 : 0))));
  };
  box.querySelectorAll("[data-ig-aime]").forEach((b) => (b.onclick = () => aimer(b.dataset.igAime)));
  box.querySelectorAll("[data-ig-menu]").forEach((b) => (b.onclick = () => igMenuPost(b.dataset.igMenu)));
  box.querySelectorAll("[data-ig-tap]").forEach((m) => (m.ondblclick = () => {
    const pop = document.createElement("div"); pop.className = "ig-coeur-pop"; pop.innerHTML = IG.coeur; m.appendChild(pop); setTimeout(() => pop.remove(), 950);
    aimer(m.dataset.igTap, true);
  }));
  box.querySelectorAll("[data-ig-pub-suite]").forEach((z) => {
    if (!S.igPubEchec?.has(z.dataset.igPubSuite)) igPubCharger(z);
    else z.querySelector("[data-ig-pub-reessayer]")?.addEventListener("click", () => { S.igPubEchec.delete(z.dataset.igPubSuite); igPubCharger(z); });
  });
  box.querySelectorAll("[data-ig-abo-reessayer]").forEach((b) => (b.onclick = () => {
    const z = box.querySelector("[data-ig-abo-echec]"); if (!z) return;
    const reste = Math.max(0, S.snap.campagne.social.followers - S.snap.campagne.stars.filter((st) => !st.desinteresse).length);
    z.innerHTML = `<div class="ig-abo-charge"><span class="ig-anneau-charge"></span></div>`;
    setTimeout(() => { if (!z.isConnected) return; z.innerHTML = igAboEchec(reste); brancherContenu(); }, 1800 + Math.random() * 2200);
  }));
  box.querySelectorAll("[data-ig-voir]").forEach((b) => (b.onclick = () => { const id = b.dataset.igVoir; aller("feed"); setTimeout(() => $("#igp-" + id)?.scrollIntoView({ behavior: "smooth" }), 30); }));
  if (box.querySelector("#ige-nom")) {
    const e = S.igEdit;
    ["nom", "pseudo", "lien"].forEach((k) => { const el = box.querySelector("#ige-" + k); el.oninput = () => (e[k] = el.value); });
    const bio = box.querySelector("#ige-bio"); bio.oninput = () => { e.bio = bio.value; box.querySelector("#ige-compte").textContent = `${bio.value.length} / 150`; };
    box.querySelector("#ige-photo").onclick = () => { e.choix = !e.choix; S.sigContenu = ""; rendreTout(true); };
    box.querySelectorAll("[data-ige-avatar]").forEach((b) => (b.onclick = () => {
      const id = b.dataset.igeAvatar || null; e.avatar = id; e.apercuAvatar = id ? `/api/captures/${id}/image` : null; e.choix = false; S.sigContenu = ""; rendreTout(true);
    }));
    const ok = box.querySelector("#ige-ok");
    ok.onclick = async () => {
      const r = await occupe(ok, () => agir("/api/social/profil", { nom: e.nom, pseudo: e.pseudo, bio: e.bio, lien: e.lien, avatar: e.avatar }));
      if (r) { S.igEdit = null; S.ig.page = "profil"; S.sigContenu = ""; rendreTout(true); toast("Profil mis à jour.", true); }
    };
  }
  const pc = box.querySelector("#f-dossier-parcourir");
  if (pc) pc.onclick = () => occupe(pc, async () => {
    try {
      const r = await api("/api/social/choisir_dossier", {});
      if (r.resultat) { toast(`Dossier surveillé : ${r.resultat}`, true); S.sigContenu = ""; rendreTout(true); }
    } catch (e) { /* toast déjà affiché */ }
  });
  const od = box.querySelector("#f-dossier-ouvrir"); if (od) od.onclick = () => occupe(od, () => api("/api/social/ouvrir_dossier", {}).then(() => toast("Dossier ouvert dans l'explorateur Windows.", true)).catch(() => {}));
  const aimerDm = (cle) => { const [id, ...h] = cle.split("|"); const hor = h.join("|");
    const el = box.querySelector(`[data-dm-aimer="${cle}"]`);
    if (el && !el.classList.contains("aime")) { el.classList.add("aime", "pop"); el.querySelector(".ig-dm-texte").insertAdjacentHTML("beforeend", '<span class="ig-dm-reaction">❤️</span>'); }
    else if (el) { el.classList.remove("aime", "pop"); el.querySelector(".ig-dm-reaction")?.remove(); }
    act("social/dm/aimer", { id, texte: hor }); };
  box.querySelectorAll("[data-suivre]").forEach((b) => (b.onclick = () => {
    const st = S.snap.campagne.stars.find((x) => x.id === b.dataset.suivre);
    if (st?.suivi && !confirm(`Ne plus suivre ${st.pseudo} ? (affinité −5)`)) return;
    occupe(b, () => act("social/suivre", { id: b.dataset.suivre }).then((r) => { if (r) toast(st?.suivi ? `Vous ne suivez plus ${st.pseudo}.` : `Vous suivez ${st?.pseudo}.`, true); return r; }));
  }));
  box.querySelectorAll("[data-dm-aimer]").forEach((b) => (b.ondblclick = () => aimerDm(b.dataset.dmAimer)));
  // Réponse : le message part… et échoue toujours (réseau capricieux en tour du monde).
  const envoyer = (sid, k) => {
    S.igEnvois = S.igEnvois || {}; const l = (S.igEnvois[sid] = S.igEnvois[sid] || []);
    if (k == null) {
      const inp = box.querySelector("#ige-dm"); const t = (inp?.value || "").trim(); if (!t) return;
      l.push({ texte: t, etat: "envoi" }); k = l.length - 1; S.igBrouillon = { ...(S.igBrouillon || {}), [sid]: "" };
    } else l[k].etat = "envoi";
    S.sigContenu = ""; rendreTout(true);
    setTimeout(() => { if (l[k]) l[k].etat = "echec"; if (S.ig?.page === "dm:" + sid) { S.sigContenu = ""; rendreTout(true); } }, 1400 + Math.random() * 1200);
  };
  const dmIn = box.querySelector("#ige-dm");
  if (dmIn) {
    const sid = box.querySelector("#ig-dm-envoyer").dataset.star;
    dmIn.oninput = () => (S.igBrouillon = { ...(S.igBrouillon || {}), [sid]: dmIn.value });
    dmIn.onkeydown = (e) => { if (e.key === "Enter") envoyer(sid); };
    box.querySelector("#ig-dm-envoyer").onclick = () => envoyer(sid);
  }
  box.querySelectorAll("[data-dm-reessayer]").forEach((b) => (b.onclick = () => { const [sid, k] = b.dataset.dmReessayer.split("|"); envoyer(sid, +k); }));
  box.querySelectorAll("[data-dm-coeur]").forEach((b) => (b.onclick = (e) => { e.stopPropagation(); aimerDm(b.dataset.dmCoeur); }));
  const fil = box.querySelector(".ig-corps"); if (fil && S.ig.page.startsWith("dm:") && !S.igDmDefile) { fil.scrollTop = fil.scrollHeight; }
  const sp = box.querySelector("#ig-sponso"); if (sp) sp.onclick = () => { S.sponsorise = !S.sponsorise; majApercuPub(); };
  box.querySelectorAll("[data-publier]").forEach((b) => (b.onclick = () => publierCapture(box)));
  box.querySelectorAll("[data-hashtag]").forEach((b) => (b.onclick = () => {
    const h = b.dataset.hashtag; S.legende = ((S.legende || "").trim() + " " + h).trim();
    const lg = box.querySelector("#f-legende"); if (lg) lg.value = S.legende;
    majApercuPub();
    S.sigContenu = ""; rendreTout(true);
  }));
}

function miniTrace(trace) {
  if (!trace || trace.length < 2) return "";
  const pts = deroule(trace); const las = pts.map((p) => p[0]); const los = pts.map((p) => p[1]);
  const [a, b, c2, d] = [Math.min(...los), Math.max(...los), Math.min(...las), Math.max(...las)];
  const w = Math.max(b - a, 0.01), h = Math.max(d - c2, 0.01), k = 90 / Math.max(w, h);
  const path = pts.map(([la, lo], i) => `${i ? "L" : "M"}${(5 + (lo - a) * k).toFixed(1)},${(95 - (la - c2) * k).toFixed(1)}`).join(" ");
  return `<svg viewBox="0 0 100 100"><path d="${path}" fill="none" stroke="#e8a33d" stroke-width="3"/></svg>`;
}
function tabCalendrier(c) {
  const cal = S.cal; if (!cal) return `<div class="note">Chargement…</div>`;
  const sd = cal.saisons_def;
  const prochaines = cal.etapes.filter((e) => !e.reelle).slice(0, 12).map((e) => `<div class="etape"><span class="i">${e.index}</span>
    <span>${icaoHtml(e.icao)} — ${esc(e.nom)} ${e.saisons.map((s) => `<span class="bandeau-saison" style="--s:${sd[s].couleur}">${esc(sd[s].nom)}</span>`).join("")}</span>
    <span class="dates">${jjmm(e.projetee)} <span class="tag ${e.etat === "ok" ? "ok" : e.etat === "serre" ? "alerte" : "danger"}">${e.ecart > 0 ? "+" + e.ecart + " j" : "ok"}</span><small>prévu ${jjmm(e.prevue)}</small></span></div>`).join("");
  const ech = cal.echeances.map((e) => `<div class="entree"><time>${jjmm(e.date)}</time><span>${esc(e.titre)}</span></div>`).join("") || `<div class="note">Aucune échéance.</div>`;
  const per = cal.periodes.slice().reverse().slice(0, 8).map((p) => `<div class="entree"><time>${jjmm(p.debut)}→${jjmm(p.fin)}</time><span>${esc(p.texte)}</span></div>`).join("");
  return `<div class="titre-dom" style="--dom:var(--calendrier)">Calendrier</div>
    <div class="sous">Aujourd'hui ${jjmm(cal.aujourdhui)} ${cal.heure_locale} · soleil ${cal.soleil.lever}–${cal.soleil.coucher} · départ ${jjmm(cal.depart)} · fin prévue ${jjmm(cal.fin_prevue)}</div>
    <div class="simulation"><span>Simuler : si je reste</span><select id="f-attente">${[0, 1, 2, 3, 5, 7].map((n) => `<option value="${n}" ${S.attente === n ? "selected" : ""}>${n} jour(s)</option>`).join("")}</select><span>ici</span></div>
    ${S.attente ? `<div class="bandeau alerte">Simulation : +${S.attente} j d'attente → retard projeté ${cal.retard > 0 ? "+" + cal.retard : 0} j (couleurs du calendrier).</div>` : ""}
    <h2>Prochaines étapes fixes</h2><div class="liste-etapes">${prochaines}</div>
    <h2>Échéances</h2>${ech}
    ${cal.recurrentes.length ? `<h2>Échéances récurrentes</h2>${cal.recurrentes.map((r) => `<div class="note">${esc(r)}</div>`).join("")}` : ""}
    ${per ? `<h2>Périodes bloquées</h2>${per}` : ""}
    <div class="ligne"><button id="f-replanifier2" ${c.phase === "sol" && cal.a_etape_fixe && c.retard > 0 && cal.replanifications < 3 ? "" : "disabled"}>Annoncer un nouveau planning</button></div>`;
}
function tabJournal(c) {
  const f = S.filtre; let corps;
  if (f === "journal") corps = c.journal.slice().reverse().map((j) => `<div class="entree ${j.niveau}"><time>${hhmm(j.horloge)}Z</time><span>${esc(j.texte)}</span></div>`).join("");
  else if (f === "legs") corps = c.legs.slice().reverse().map((l) => `<div class="entree cliquable" data-rapport="${l.numero}" title="Voir le rapport du leg"><time>#${l.numero} ${jjmm(l.fin)}</time><span>${esc(l.de)} → ${esc(l.vers)} · ${l.duree_h.toFixed(1)} h · ${n0(l.distance_nm)} NM · ${vol(l.carburant_l)}
      ${l.atterrissages.map((a) => `<span class="tag">${Math.abs(a.vz_fpm)} fpm</span>`).join(" ")}${l.deroute ? ' <span class="tag alerte">dérouté</span>' : ""}${l.panne ? ' <span class="tag danger">panne</span>' : ""}${l.mode !== "normal" ? ` <span class="tag alerte">${l.mode}</span>` : ""}</span></div>`).join("") || `<div class="note">Aucun leg.</div>`;
  else if (f === "comptes") corps = c.comptes.slice().reverse().map((m) => `<div class="entree"><time>${jjmm(m.horloge)}</time><span style="display:flex;justify-content:space-between;gap:8px"><span>${esc(m.libelle)}</span><span class="montant ${m.montant > 0 ? "pos" : ""}">${eur(m.montant)}</span></span></div>`).join("");
  else {
    const libs = { segment_rapide_h: ["Segment le plus rapide", "h"], leg_long_nm: ["Plus longue étape sans escale", "NM"], efficacite_l_100nm: ["Meilleure efficacité", "L/100 NM"], altitude_ft: ["Plus haute altitude", "ft"] };
    const ref = c.avion.records_ref || {};
    corps = `<h2>Records (${esc(c.avion.nom)})</h2>` + Object.entries(libs).map(([k, [l, u]]) => `<div class="clause"><span><b>${l}</b><small>référence avion : ${ref[k] ?? "—"} ${u}</small></span><span class="montant">${c.records[k] ? `${c.records[k].val} ${u}` : "—"}</span></div>`).join("")
      + `<h2>Spécialisations</h2>${Object.entries(c.tags).map(([k, v]) => `<span class="tag ok">${esc(k)} ×${v}</span>`).join(" ") || '<div class="note">Aucune pour l\'instant.</div>'}`
      + `<h2>Historique des campagnes</h2>${(S.meta.historique || []).slice().reverse().map((h) => `<div class="entree"><time>${esc(h.depart_reel)}</time><span>${esc(h.pilote || "")} · ${esc(h.avion)} — ${esc(h.cause)} · ${h.etapes}/${h.etapes_total} étapes · ${kfmt(h.followers || 0)} followers</span></div>`).join("") || '<div class="note">Aucune.</div>'}`;
  }
  return `<div class="filtres">${[["journal", "Journal"], ["legs", "Legs"], ["comptes", "Comptes"], ["records", "Records et historique"]].map(([k, l]) => `<button data-filtre="${k}" class="${f === k ? "actif" : ""}">${l}</button>`).join("")}
    <button id="f-abandon" class="danger" style="margin-left:auto" ${c.statut === "en_cours" ? "" : "disabled"}>Abandonner</button></div>${corps}`;
}

// =================================================================== calendrier mensuel
const MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];
const isoDate = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
function rendreCalendrier() {
  const cal = S.cal; const el = $("#calendrier");
  if (!cal) { el.innerHTML = ""; return; }
  if (!S.calMois) { const t = new Date(cal.aujourdhui + "T12:00"); S.calMois = new Date(t.getFullYear(), t.getMonth(), 1); }
  const m = S.calMois; const debut = new Date(m); const dow = (debut.getDay() + 6) % 7; debut.setDate(1 - dow);
  const ev = {}; const add = (d, x) => { if (d) (ev[d] = ev[d] || []).push(x); };
  // Une seule pastille par étape quand la date réelle (ou projetée) tombe le jour prévu ; sinon « prévue » + « réelle/projetée ».
  // L'étape 0 est le départ : simple repère, sans notion de prévu/atteint.
  cal.etapes.forEach((e) => {
    if (e.index === 0) { add(e.reelle || e.prevue, { t: "depart", e }); return; }
    const eff = e.reelle || e.projetee;
    if (!eff || eff !== e.prevue) add(e.prevue, { t: "prevue", e });
    if (e.reelle) add(e.reelle, { t: "reelle", e }); else if (e.projetee) add(e.projetee, { t: "projetee", e });
  });
  cal.echeances.forEach((e) => add(e.date, { t: "echeance", e }));
  const legs = {}; cal.legs.forEach((l) => (legs[l.date] = (legs[l.date] || 0) + 1));
  const posts = {}; cal.posts.forEach((p) => (posts[p.date] = (posts[p.date] || 0) + 1));
  const dansPeriode = (iso) => cal.periodes.filter((p) => p.debut <= iso && iso <= p.fin);
  const evts = (iso) => cal.evenements.filter((e) => e.debut <= iso && iso <= e.fin);
  const sd = cal.saisons_def;
  let cases = "";
  for (let k = 0; k < 42; k++) {
    const d = new Date(debut); d.setDate(debut.getDate() + k); const iso = isoDate(d);
    const items = (ev[iso] || []).map((x) => {
      const sais = x.e.saisons?.map((s) => `<span class="saison" title="${esc(sd[s].nom)}" style="color:${sd[s].couleur}">●</span>`).join("") || "";
      const ec = x.e.ecart > 0 ? ` <small>+${x.e.ecart} j</small>` : x.e.ecart < 0 ? ` <small>${x.e.ecart} j</small>` : "";
      if (x.t === "depart") return `<div class="puce-cal depart" title="Départ du tour : ${esc(x.e.nom)}">🛫 ${esc(x.e.icao)}</div>`;
      if (x.t === "prevue") return `<div class="puce-cal prevue" title="Date annoncée (planning public) : étape ${x.e.index} ${esc(x.e.nom)}">◇ ${x.e.index} ${esc(x.e.icao)}</div>`;
      if (x.t === "reelle") return `<div class="puce-cal reelle" title="Atteinte : ${esc(x.e.nom)}${x.e.ecart ? "" : ", le jour prévu"}">● ${x.e.index} ${esc(x.e.icao)}${ec}</div>`;
      if (x.t === "projetee") return `<div class="puce-cal projetee ${x.e.etat}" title="Arrivée projetée${x.e.ecart ? "" : ", le jour prévu"}">◌ ${x.e.index} ${esc(x.e.icao)}${ec}${sais}</div>`;
      return `<div class="puce-cal echeance ${x.e.type}" title="${esc(x.e.titre)}">⚑ ${esc(x.e.titre)}</div>`;
    }).join("");
    const per = dansPeriode(iso).map((p) => `<div class="periode" title="${esc(p.texte)}">${esc(p.texte)}</div>`).join("");
    const rdv = (cal.rendezvous || []).filter((r) => r.date === iso).map((r) => `<div class="puce-cal rdv ${r.statut}" title="${esc(r.titre)} à ${esc(r.icao)} (${esc(r.lieu || "")})${r.statut === "honore" ? " — honoré" : r.statut === "manque" ? " — manqué" : " — être posé sur place ce jour-là"}${r.bilan ? " : " + esc(r.bilan) : ""}">${r.icone} ${esc(r.icao)}${r.statut === "honore" ? " ✓" : r.statut === "manque" ? " ✗" : ""}</div>`).join("");
    const evt = evts(iso).map((e) => `<div class="evt" title="${esc(e.titre)}${e.icao ? " à " + esc(e.icao) : ""}">⚠ ${esc(e.titre)}${e.local && e.icao ? ` (${esc(e.icao)})` : ""}</div>`).join("");
    const act = `${legs[iso] ? `<span title="legs volés">✈${legs[iso]}</span>` : ""}${posts[iso] ? `<span title="publications">▣${posts[iso]}</span>` : ""}`;
    cases += `<div class="cal-jour ${d.getMonth() !== m.getMonth() ? "hors" : ""} ${iso < cal.aujourdhui ? "passe" : ""} ${iso === cal.aujourdhui ? "auj" : ""} ${iso === S.calSel ? "sel" : ""}" data-jour="${iso}">
      <div class="num"><span>${d.getDate()}</span><span class="activ">${act}</span></div>${per}${rdv}${evt}${items}</div>`;
  }
  let detail = "";
  if (S.calSel) {
    const it = ev[S.calSel] || []; const lg = cal.legs.filter((l) => l.date === S.calSel);
    detail = `<div class="cal-detail carte"><b>${jjmm(S.calSel)}</b>
      ${it.map((x) => `<div class="note">${x.t === "echeance" ? "⚑ " + esc(x.e.titre) : `${{ depart: "Départ", prevue: "Prévue", reelle: "Atteinte", projetee: "Projetée" }[x.t]} : étape ${x.e.index} ${esc(x.e.icao)} — ${esc(x.e.nom)}`}</div>`).join("")}
      ${(cal.rendezvous || []).filter((r) => r.date === S.calSel).map((r) => `<div class="note">${r.icone} ${esc(r.titre)} à ${esc(r.icao)} — ${r.statut === "honore" ? "honoré" : r.statut === "manque" ? "manqué" : "à honorer : être posé sur place ce jour-là"}${r.bilan ? " (" + esc(r.bilan) + ")" : ""}</div>`).join("")}${dansPeriode(S.calSel).map((p) => `<div class="note">⛔ ${esc(p.texte)}</div>`).join("")}${evts(S.calSel).map((e) => `<div class="note">⚠ ${esc(e.titre)} (${esc(e.icao || "")})</div>`).join("")}
      ${lg.map((l) => `<div class="note">✈ ${esc(l.de)} → ${esc(l.vers)} · ${l.duree_h.toFixed(1)} h · ${n0(l.distance_nm)} NM</div>`).join("")}
      ${!it.length && !lg.length ? '<div class="note">Rien ce jour-là.</div>' : ""}</div>`;
  }
  el.innerHTML = `<div class="cal-tete"><button id="cal-prec">‹</button><h1>${MOIS[m.getMonth()]} ${m.getFullYear()}</h1><button id="cal-suiv">›</button>
      <button id="cal-auj">Aujourd'hui</button><span class="note" style="margin-left:auto">Planning public : sponsors et followers attendent le pilote à ces dates.${S.attente ? ` <b>Simulation +${S.attente} j.</b>` : ""}</span></div>
    <div class="cal-aide"><b>Temps de campagne.</b> Le calendrier n'avance pas en temps réel : il est figé entre deux sessions.
      Les jours avancent uniquement avec les actions du pilote : le vol (temps simulé, de la mise en route à la coupure moteur), la préparation d'un leg (1 h),
      les pauses, les nuits de repos et les attentes (météo, maintenance, maladie, permis). Accélérer le temps dans MSFS fait gagner du temps réel, mais la durée du vol comptée reste la même (temps simulé).</div>
    <div class="cal-legende"><span><span class="puce-cal depart">🛫</span> départ</span><span><span class="puce-cal prevue">◇</span> date annoncée (si décalée)</span><span><span class="puce-cal reelle">●</span> atteinte</span>
      <span><span class="puce-cal projetee ok">◌</span> tenable</span><span><span class="puce-cal projetee serre">◌</span> serrée</span><span><span class="puce-cal projetee compromis">◌</span> compromise</span>
      <span><span class="puce-cal echeance">⚑</span> échéance</span><span><span class="puce-cal rdv">🎉🎤🤝</span> rendez-vous (fans, presse, sponsor)</span><span><span class="periode">bloqué</span></span><span>✈ legs · ▣ publications</span>
      ${Object.values(sd).map((s) => `<span><span style="color:${s.couleur}">●</span> ${esc(s.nom)}</span>`).join("")}</div>
    <div class="cal-grille">${["lun", "mar", "mer", "jeu", "ven", "sam", "dim"].map((j) => `<div class="jsem">${j}</div>`).join("")}${cases}</div>${detail}`;
  $("#cal-prec").onclick = () => { S.calMois = new Date(m.getFullYear(), m.getMonth() - 1, 1); rendreCalendrier(); };
  $("#cal-suiv").onclick = () => { S.calMois = new Date(m.getFullYear(), m.getMonth() + 1, 1); rendreCalendrier(); };
  $("#cal-auj").onclick = () => { S.calMois = null; rendreCalendrier(); };
  el.querySelectorAll("[data-jour]").forEach((d) => (d.onclick = () => { S.calSel = d.dataset.jour; rendreCalendrier(); }));
}
async function chargerCalendrier() {
  try { S.cal = await api(`/api/calendrier?attente=${S.attente}`); } catch (e) { S.cal = null; }
  if (S.onglet === "calendrier") rendreCalendrier();
  S.sigContenu = "";
}

// =================================================================== lancement (vision globale du tour)
async function vueLancement() {
  const L_ = S.lanc;
  if (!L_.pays.length) { L_.pays = await api("/api/pays"); L_.code = L_.pays[0]?.code; L_.depart = L_.pays[0]?.aerodromes[0]?.icao; }
  const pays = L_.pays.find((p) => p.code === L_.code) || L_.pays[0];
  const ap = L_.apercu;
  const etapes = `<div class="etapes-lancement"><span class="${L_.etape === 1 ? "actif" : "fait"}">1 · Around the world</span><span class="${L_.etape === 2 ? "actif" : ""}">2 · Pilote et sponsor</span></div>`;
  if (L_.etape === 1) {
    const val = ap ? ap.route.validations.map((v) => `<div class="validation ${v.niveau}">${esc(v.texte)}</div>`).join("") : "";
    const nbBloq = ap ? ap.route.validations.filter((v) => v.niveau === "bloquant").length : 0;
    const saisonsVues = ap ? [...new Set(ap.infos_etapes.flatMap((i) => i.saisons))] : [];
    return `${etapes}<h2>Départ</h2>
      <div class="note" style="margin-top:0">Pays traversés par l'itinéraire de base, dans l'ordre du tour (vers l'ouest).</div>
      <div class="ligne"><select id="l-pays">${L_.pays.map((p) => `<option value="${p.code}" ${p.code === L_.code ? "selected" : ""}>${esc(p.nom)} (${p.aerodromes.length})</option>`).join("")}</select></div>
      <div class="ligne"><select id="l-depart">${pays.aerodromes.map((a) => `<option value="${a.icao}" ${a.icao === L_.depart ? "selected" : ""}>${a.icao} — ${esc(a.nom)}${a.carburant ? " ⛽" : ""}</option>`).join("")}</select></div>
      <h2>Avion et difficulté</h2>
      <div class="avions">${S.meta.avions.map((a) => `<button class="${L_.avion === a.id ? "actif" : ""}" data-avion="${a.id}"><span class="modif-avion" data-modif-avion="${a.id}" title="Modifier la fiche">✎</span><b>${esc(a.nom)}</b><small>${a.vitesse_kt} kt · ${a.conso_l_h} L/h${a.importe_du_sim ? ` · conso ${a.conso_source || "estimée"}` : ""}</small></button>`).join("")}</div>
      ${ligneImportAvion()}
      <div class="ligne"><select id="l-diff">${Object.entries(S.meta.difficultes).map(([k, d]) => `<option value="${k}" ${L_.diff === k ? "selected" : ""}>${esc(d.nom)} — capital ${L_.apercu?.crs ? "≈ " + eur(d.capital_crs * L_.apercu.crs) : "…"}, pannes ×${d.pannes}</option>`).join("")}</select></div>
      <h2>Tracé ${L_.calcul ? '<span class="compte">calcul…</span>' : ""}</h2>
      ${ap ? `<div class="chiffres"><div><div class="lbl">Étapes fixes</div><div class="val">${ap.route.etapes.length - 1}</div></div><div><div class="lbl">Distance</div><div class="val">${kfmt(ap.route.total_nm)}</div></div>
        <div><div class="lbl">Durée prévue</div><div class="val">${ap.duree_jours} j</div></div><div><div class="lbl">Autonomie</div><div class="val">${ap.portee_pleine} NM</div></div></div>
        ${saisonsVues.length ? `<div class="bandeaux">${saisonsVues.map((s) => `<span class="bandeau-saison" style="--s:${ap.saisons[s].couleur}">${esc(ap.saisons[s].nom)}</span>`).join("")}</div>` : ""}
        ${ap.pays_permis_long.length ? `<div class="note">Permis long (à anticiper) : ${ap.pays_permis_long.map((p) => esc(p.nom)).join(", ")}.</div>` : ""}
        <div class="validations">${val || '<div class="validation" style="border-color:var(--ok)">Aucun problème détecté.</div>'}</div>` : '<div class="note">Calcul…</div>'}
      ${L_.annuler?.length ? `<div class="note">Dernière suppression : ${esc(L_.annuler[L_.annuler.length - 1].icao)} <button class="lien" id="l-annuler">↺ Annuler</button></div>` : ""}
      <div class="ligne"><button id="l-reinit">Réinitialiser le tracé</button><button class="primaire" id="l-valider" ${ap && !nbBloq && !L_.calcul ? "" : "disabled"}>Valider le tour →</button></div>
      ${nbBloq ? `<div class="note">${nbBloq} point(s) bloquant(s) : modifier le tracé sur la carte ou choisir un avion à plus grande autonomie.</div>` : ""}`;
  }
  const hist = (S.meta.historique || []).slice().reverse().map((h) => `<div class="entree"><time>${esc(h.depart_reel)}</time><span>${esc(h.pilote || "")} · ${esc(h.avion)} — ${esc(h.cause)} · ${h.etapes}/${h.etapes_total} étapes</span></div>`).join("");
  const sponsors = ap.sponsors.map((s) => `<div class="sponsor-offre ${L_.sponsor === s.id ? "sel" : ""}" data-sponsor="${s.id}">
      <div class="haut"><b>${esc(s.nom)}</b><span class="tag dom" style="--dom:var(--sponsors)">${esc(s.personnalite_nom)}</span></div>
      ${descSp(s.nom)}<div class="note" style="margin:2px 0 0">${esc(s.texte)}</div>
      <div class="chiffres trois"><div><div class="lbl">Avance</div><div class="val">${eur(s.avance)}</div></div><div><div class="lbl">Par étape</div><div class="val">${eur(s.versement)}</div></div><div><div class="lbl">Prime finale</div><div class="val">${eur(s.prime_finale)}</div></div></div>
      <ul>${s.clauses.map((c) => `<li><b>${esc(c.titre)}</b> : ${esc(c.texte)}</li>`).join("")}</ul></div>`).join("");
  return `${etapes}<div class="note" style="margin-top:0">Tour validé : ${ap.route.etapes.length - 1} étapes fixes, ${kfmt(ap.route.total_nm)} NM, ${ap.duree_jours} jours prévus. <button class="lien" id="l-retour">Modifier le tour</button></div>
    <h2>Pilote</h2><div class="ligne"><input id="l-pilote" placeholder="Nom du pilote" value="${esc(L_.pilote)}"></div>
    <div class="note">Capital de départ : ${eur(ap.capital)} (hors avance du sponsor).</div>
    <h2>Sponsor principal</h2>${sponsors}
    <div class="ligne"><button class="primaire" id="l-lancer" ${L_.sponsor ? "" : "disabled"}>Lancer le tour</button></div>
    <div class="note">Une fois lancé, le tracé est figé.</div>
    ${hist ? `<h2 style="display:flex;justify-content:space-between;align-items:baseline">Historique <button class="lien" id="l-hist-effacer">Effacer l'historique</button></h2>${hist}` : ""}`;
}

// =================================================================== import d'un avion depuis le simulateur
function ligneImportAvion() {
  const sim = S.snap?.sim || {};
  if (!sim.connecte) return `<div class="note">Un autre avion ? Le charger dans MSFS : sa fiche pourra être importée une fois le simulateur connecté.</div>`;
  const titre = (sim.avion || "").toLowerCase();
  const connu = titre && S.meta.avions.find((a) => !(a.exclure || []).some((x) => titre.includes(x.toLowerCase())) && a.mots_cles.some((k) => titre.includes(k.toLowerCase())));
  if (connu) return `<div class="note">Avion chargé dans le sim : ${esc(sim.avion)} (reconnu : ${esc(connu.nom)}).</div>`;
  return `<div class="ligne"><button class="lien" id="l-import-avion">＋ Ajouter l'avion chargé dans le sim${sim.avion ? ` (${esc(sim.avion)})` : ""}</button></div>`;
}
const CHAMPS_IMPORT = [
  ["nom", "Nom", "texte"], ["mots_cles", "Mots-clés de reconnaissance", "texte", "Séparés par des virgules ; l'avion est reconnu si l'un d'eux figure dans le titre chargé."],
  ["carburant", "Carburant", "carb"], ["vitesse_kt", "Vitesse de croisière (kt)", "nb"], ["conso_l_h", "Consommation (L/h)", "nb", "Estimée d'après la masse : elle sera mesurée en croisière pendant les premiers vols."],
  ["croisiere_alt_ft", "Altitude de croisière (ft)", "nb"], ["valeur", "Valeur de l'avion (€)", "nb"], ["cout_horaire_maintenance", "Maintenance (€/h)", "nb"],
  ["huile_capacite_l", "Huile : capacité (L)", "nb"], ["conso_huile_l_h", "Huile : consommation (L/h)", "nb"], ["vfe_kt", "Vfe, volets sortis (kt)", "nb"], ["rpm_max", "Régime max (tr/min)", "nb"],
  ["plafond_ft", "Plafond pratique (ft)", "nb", "Massifs plus hauts : contournement obligatoire."], ["pressurise", "Cabine pressurisée", "ouinon", "Pressurisée : pas besoin d'oxygène au-dessus de 10 000 ft."],
];
const ORIGINES = { sim: ["sim", "lu dans le simulateur"], calcul: ["calc.", "calculé"], "défaut": ["défaut", "valeur par défaut de la catégorie, à vérifier"] };
function autonomieImport(f, v) {
  const cap = f.reservoirs.reduce((t, r) => t + r.capacite_l, 0);
  return Math.max(0, (cap / (+v.conso_l_h || 1) - 0.75) * (+v.vitesse_kt || 0));
}
async function ouvrirImportAvion() {
  let r; try { r = await api("/api/avion_sim"); } catch (e) { return; }
  ficheAvionModale({ f: r.fiche, o: r.origines, titre: `Nouvel avion · ${r.categorie_nom}`, dejaConnu: r.deja_connu, nouveau: true });
}
function ouvrirModifAvion(id) {
  const f = S.meta.avions.find((a) => a.id === id); if (!f) return;
  ficheAvionModale({ f, o: {}, titre: `Modifier · ${f.nom}`, nouveau: false });
}
function ficheAvionModale({ f, o, titre, dejaConnu, nouveau }) {
  const val = (k) => (k === "mots_cles" ? f.mots_cles.join(", ") : f[k] ?? "");
  const aideConso = nouveau ? "Estimée d'après la masse : elle sera mesurée en croisière pendant les premiers vols."
    : f.importe_du_sim ? `Source : ${f.conso_source || "estimée"}${f.calibrages ? ` (${f.calibrages} mesure${f.calibrages > 1 ? "s" : ""} en vol)` : ""}.` : "";
  const champ = ([k, lbl, typ, aide]) => {
    const org = ORIGINES[o[k]] ? `<span class="origine org-${o[k] === "défaut" ? "defaut" : o[k]}" title="${ORIGINES[o[k]][1]}">${ORIGINES[o[k]][0]}</span>` : "";
    const input = typ === "ouinon" ? `<select data-imp="${k}"><option value="false">Non</option><option value="true" ${f[k] ? "selected" : ""}>Oui</option></select>`
      : typ === "carb" ? `<select data-imp="${k}">${["AVGAS", "UL91", "JETA"].map((c) => `<option ${c === f[k] ? "selected" : ""}>${c}</option>`).join("")}</select>`
      : `<input data-imp="${k}" ${typ === "nb" ? 'type="number" step="any"' : ""} value="${esc(String(val(k)))}">`;
    const a = k === "conso_l_h" ? aideConso : aide;
    return `<label class="imp-champ"><span>${lbl} ${org}</span>${input}${a ? `<small>${a}</small>` : ""}</label>`;
  };
  const verrou = f.importe_du_sim || nouveau
    ? `<label class="imp-verrou"><input type="checkbox" id="imp-verrou" ${f.conso_verrouillee ? "checked" : ""}> Bloquer la consommation : le calibrage en vol ne la modifie plus</label>` : "";
  modale(`<div class="titre-dom" style="--dom:var(--avion)">${esc(titre)}</div>
    ${dejaConnu ? `<div class="validation avertissement">Cet avion semble déjà reconnu comme « ${esc(dejaConnu)} ».</div>` : ""}
    <div class="note">${f.nb_moteurs || (f.bimoteur ? 2 : 1)} moteur${(f.nb_moteurs || (f.bimoteur ? 2 : 1)) > 1 ? "s" : ""} · train ${f.train_rentrant ? "rentrant" : "fixe"}${f.vne_kt ? ` · Vne ${f.vne_kt} kt` : ""}${f.vs0_kt ? ` · Vs0 ${f.vs0_kt} kt` : ""}${f.masse_max_lb ? ` · masse max ${n0(f.masse_max_lb * 0.4536)} kg` : ""}</div>
    <div class="note">Réservoirs : ${f.reservoirs.map((x) => `${esc(x.nom || x.id)} : ${n0(x.capacite_l)} L`).join(" · ")} (total ${n0(f.reservoirs.reduce((t, x) => t + x.capacite_l, 0))} L)</div>
    <div class="imp-grille">${CHAMPS_IMPORT.map(champ).join("")}</div>
    ${verrou}
    <div class="chiffres"><div><div class="lbl">Autonomie (réserve 45 min)</div><div class="val" id="imp-autonomie">${n0(autonomieImport(f, f))} NM</div></div></div>
    ${nouveau ? `<div class="note">Les valeurs marquées « défaut » viennent de la catégorie de l'avion : le simulateur ne les fournit pas.</div>` : `<div class="note">Les modifications s'appliquent aux prochains tours ; l'avion d'un tour en cours reste figé.</div>`}
    <div class="ligne"><button id="imp-annuler">Annuler</button><button class="primaire" id="imp-ok">${nouveau ? "Ajouter au hangar" : "Enregistrer"}</button></div>`);
  const lire = () => {
    const m = Object.fromEntries([...document.querySelectorAll("[data-imp]")].map((el) => [el.dataset.imp, el.value]));
    if ($("#imp-verrou")) m.conso_verrouillee = $("#imp-verrou").checked;
    return m;
  };
  document.querySelectorAll("[data-imp]").forEach((el) => (el.oninput = () => { $("#imp-autonomie").textContent = n0(autonomieImport(f, lire())) + " NM"; }));
  on("#imp-annuler", () => ($("#modale").hidden = true));
  on("#imp-ok", async () => {
    let res; try { res = await api(nouveau ? "/api/avion_sim" : "/api/avion/modifier", nouveau ? { modifs: lire() } : { id: f.id, modifs: lire() }); } catch (e) { return; }
    $("#modale").hidden = true;
    S.meta = await api("/api/meta");
    toast(nouveau ? `${res.avion.nom} ajouté au hangar.` : `Fiche « ${res.avion.nom} » enregistrée.`, true);
    const L_ = S.lanc; if (nouveau) L_.avion = res.avion.id;
    if (!L_.edite && (nouveau || L_.avion === res.avion.id)) { L_.boucle = null; L_.exclus = []; L_.annuler = []; }
    S.sigContenu = ""; recalculerTour();
  });
}

// =================================================================== rendu principal
function allerOnglet(o) {
  if (o === "reseau" && S.onglet !== "reseau") S.ongletAvantReseau = S.onglet;
  S.onglet = o; S.sigContenu = ""; rendreOnglets(true);
  $("#carte").hidden = o === "calendrier"; $("#calendrier").hidden = o !== "calendrier";
  $("#vue-carte").hidden = o === "calendrier" || !S.snap?.campagne || S.forceNouvelle;
  if (o === "calendrier") chargerCalendrier(); else carte.invalidateSize();
  rendreTout(true);
}
// barre d'état du téléphone : heure réelle du PC (HH:MM) ; signal capricieux : « Aucun service » ou 1 barre en EDGE
function igHeure() { const d = new Date(); return `${d.getHours()}:${String(d.getMinutes()).padStart(2, "0")}`; }
S.igSignal = 0;
setInterval(() => { const e = document.querySelector("[data-ig-heure]"); if (e) { const h = igHeure(); if (e.textContent !== h) e.textContent = h; } }, 1000);
(function igSignalVarie() {
  S.igSignal = Math.random() < 0.5 ? 1 : 0;
  document.querySelector("[data-ig-reseau]")?.classList.toggle("aucun", !S.igSignal);
  setTimeout(igSignalVarie, 30000 + Math.random() * 150000);   // change toutes les 30 s à 3 min
})();
// Altigram s'ouvre en surimpression centrée ; on revient à l'onglet d'avant en le quittant
function quitterReseau() {
  if (S.onglet !== "reseau") return;
  const box = $("#contenu"); box.classList.add("ferme");
  setTimeout(() => { box.classList.remove("ferme"); allerOnglet(S.ongletAvantReseau && S.ongletAvantReseau !== "reseau" ? S.ongletAvantReseau : "itineraire"); }, 160);
}
$("#contenu").addEventListener("mousedown", (e) => { if (S.onglet === "reseau" && e.currentTarget.classList.contains("plein") && e.target === e.currentTarget) quitterReseau(); });
$("#contenu").addEventListener("click", (e) => { if (e.target.closest("[data-ig-quitter]")) { e.stopPropagation(); quitterReseau(); } });
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || S.onglet !== "reseau" || !$("#contenu").classList.contains("plein") || !$("#modale").hidden) return;
  const ig = document.querySelector("#contenu .ig");
  const sur = ig?.querySelector(".ig-voile, .ig-zoom");
  if (sur) { sur.remove(); S.igZoom = null; return; }        // ferme d'abord la feuille / la photo ouverte
  if (/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName)) { document.activeElement.blur(); return; }
  quitterReseau();
});
// qui est le sponsor ou le partenaire, et ce qui le lie au tour (data/sponsors.json, descriptions)
function descSp(nom) { const t = S.meta?.descriptions_sponsors?.[nom]; return t ? `<div class="note sp-desc">${esc(t)}</div>` : ""; }
function rendreOnglets(actif) {
  $("#onglets").innerHTML = ONGLETS.map(([k, l]) => `<button data-o="${k}" class="${k === S.onglet ? "actif" : ""}" style="--dom:var(--${k})"><i>${ICONES[k]}</i>${l}</button>`).join("");
  $("#onglets").hidden = !actif;
  $("#onglets").querySelectorAll("[data-o]").forEach((b) => (b.onclick = () => allerOnglet(b.dataset.o)));
  majPastilleReseau(S.snap?.campagne);
}
// pastille rouge sur l'icône Réseau : notifications Altigram non vues (abonnements, activité des stars) + messages privés non lus
function nbNonLusReseau(c) {
  if (!c || !S.igConnus) return 0;
  const activite = (c.notifications || []).slice(S.igActiviteVue ?? 0)
    .filter((n) => n.type === "abonnement" || (n.type === "star" && !String(n.texte || "").startsWith("«"))).length;
  return activite + (c.stars || []).reduce((t, st) => t + (st.dm_non_lus || 0), 0);
}
function majPastilleReseau(c) {
  const b = document.querySelector('#onglets [data-o="reseau"] i'); if (!b) return;
  const n = nbNonLusReseau(c); let p = b.querySelector(".pastille-onglet");
  if (!n) { p?.remove(); return; }
  if (!p) { p = document.createElement("span"); p.className = "pastille-onglet"; b.appendChild(p); }
  const txt = n > 99 ? "99+" : String(n);
  if (p.textContent !== txt) { p.textContent = txt; p.classList.remove("pop"); void p.offsetWidth; p.classList.add("pop"); }
}
let enLancement = false;
function sigOnglet(c) {
  const base = [S.onglet, S.onglet === "reseau" ? c.horloge_utc.slice(0, 13) : c.horloge_utc, c.phase, c.tresorerie, S.survol, S.selItin, S.destChoisie, S.captureSel, !!S.apercuPub, S.sponsorise, S.filtre, S.nuits, !!S.cal, S.attente, c.journal.length, c.notifications.length];
  const parTab = {
    itineraire: () => JSON.stringify([c.segment?.choix, c.segment?.suivi, c.segment?.objectif?.statut, c.segment?.objectif?.archive, c.rdv_options, S.objDeplie, c.mecanique.equipement, c.bureau.permis.map((p) => p.etat)]),
    // usure et carburant arrondis : l'onglet ne se reconstruit que pour un changement visible (1 % d'usure, 1 L)
    avion: () => JSON.stringify([{ ...c.mecanique, usure_taux: c.mecanique.usure_taux?.length, huile_l: Math.round(c.mecanique.huile_l * 10),
      systemes: c.mecanique.systemes.map((s) => [s.id, Math.round((s.suivi || s.estimation || {}).val ?? -1), s.estimation?.exact, !!s.panne]) },
      c.carburant_l, c.carburant_live_l && Object.values(c.carburant_live_l).map(Math.round), c.unite_carburant]),
    pilote: () => JSON.stringify(c.pilote),
    sponsors: () => JSON.stringify([c.sponsor, c.renegociation, c.partenaires, c.offres_partenaires, c.offres_sponsors, c.jauges.serieux, (c.courriers || []).map((l) => l.id + l.lu), Object.keys(S.spImgs)]),
    bureau: () => JSON.stringify(c.bureau),
    reseau: () => JSON.stringify([S.ig?.page, c.social.profil, c.pilote_nom, c.pseudo, c.social.followers, c.social.captures.length, c.social.posts.map((p) => p.likes), c.stars]),
    calendrier: () => JSON.stringify([S.cal?.aujourdhui, S.cal?.retard]),
    journal: () => JSON.stringify([c.legs.length, c.comptes.length, c.records]),
  };
  return base.join("|") + (parTab[S.onglet]?.() || "");
}
async function rendreTout(force) {
  const snap = S.snap; const c = snap?.campagne; const tel = snap?.tel;
  const lancement = !c || (c.statut !== "en_cours" && S.forceNouvelle);
  if (lancement) {
    if (!enLancement) {
      enLancement = true; rendreOnglets(false); $("#phase").innerHTML = ""; $("#vue-carte").hidden = true;
      ["options", "choisi", "pos", "avion"].forEach((k) => C[k].clearLayers()); marqAvion = null; S.sigPhase = "";
      $("#carte").hidden = false; $("#calendrier").hidden = true; majAideCarte();
    }
    const sig = "lanc" + S.lanc.etape + !!snap?.sim?.connecte + (snap?.sim?.avion || "") + !!S.lanc.apercu + S.lanc.calcul + S.lanc.sponsor + S.lanc.exclus.join() + (S.lanc.annuler?.length || 0);
    if (!force && S.sigContenu === sig) return;
    S.sigContenu = sig;
    const box = $("#contenu"); box.className = "lancement"; box.innerHTML = await vueLancement(); brancherLancement();
    if (!S.lanc.apercu && !S.lanc.calcul && !nouveauTour.enCours) { nouveauTour.enCours = true; nouveauTour(true).finally(() => (nouveauTour.enCours = false)); }
    return;
  }
  if (enLancement) { enLancement = false; rendreOnglets(true); $("#contenu").className = ""; C.edition.clearLayers(); majAideCarte(); $("#vue-carte").hidden = S.onglet === "calendrier"; }
  let sigP, htmlP;
  if (c.statut !== "en_cours") { sigP = "fin" + c.statut; htmlP = phaseFin(c); }
  else if (c.phase === "sol") { sigP = JSON.stringify(["sol", S.plein, S.destChoisie, c.position.icao, c.segment?.choix, S.dest.length, c.carburant_total_l, c.unite_carburant, c.unite_masse, Math.round(c.pilote.fatigue), c.moteur_hors_rituel, c.apte, c.blocage, !!c.objectif_differe, S.meteoLive]); htmlP = phaseSol(c); }
  else if (c.phase === "rituel") { sigP = "rituel" + c.unite_carburant + JSON.stringify(c.controles) + c.rituel?.pret + c.rituel?.meteo_live + !!S.checksOuverts; htmlP = phaseRituel(c); }
  else { sigP = "vol" + Math.round(c.leg.secondes_sim / 2) + (tel ? Math.round(tel.alt_ft / 50) + "|" + Math.round(tel.vs_kt / 2) : "") + c.leg.atterrissages.length + c.mecanique.pannes.length; htmlP = phaseVol(c, tel); }
  if (force || (sigP !== S.sigPhase && !S.pauseEnCours)) {   // pas pendant l'animation de pause
    const garde = $("#f-dest")?.value;
    S.sigPhase = sigP; $("#phase").innerHTML = htmlP; brancherPhase();
    if (garde && $("#f-dest")) $("#f-dest").value = garde;
  }
  const tabs = { itineraire: tabItineraire, avion: tabAvion, pilote: tabPilote, sponsors: tabSponsors, bureau: tabBureau, reseau: tabReseau, calendrier: tabCalendrier, journal: tabJournal };
  igSuivre(c);
  majPastilleReseau(c);
  const sigC = sigOnglet(c);
  if (force || sigC !== S.sigContenu) {
    const box = $("#contenu"); const st = box.scrollTop; const stIg = box.querySelector(".ig-corps")?.scrollTop || 0;
    box.classList.toggle("plein", S.onglet === "reseau");
    const focus = document.activeElement?.id;
    if (focus && (["f-legende", "f-plein", "f-pret", "f-dossier", "f-masse-pilote"].includes(focus) || focus.startsWith("ige-")) && !force) return;
    if (box.querySelector(".ig-voile") && !force) return;
    if (S.pauseEnCours && !force) return;   // animation de pause ou de repos en cours dans l'onglet
    if (S.inspection && !force) return;   // animation d'inspection en cours   // feuille d'actions ouverte : ne pas la détruire
    S.sigContenu = sigC; box.innerHTML = tabs[S.onglet](c); brancherContenu(); box.scrollTop = st;
    const ci = box.querySelector(".ig-corps"); if (ci) ci.scrollTop = stIg;
  }
}

// =================================================================== branchements
function on(sel, fn, racine = document) { const el = racine.querySelector(sel); if (el) el.onclick = fn; }
function brancherPhase() {
  on("#f-rituel", () => (S.checksOuverts = false) || agir("/api/rituel", { destination: $("#f-dest").value || null, meteo_live: S.meteoLive }));
  const fd = $("#f-dest"); if (fd) fd.onchange = () => { S.destChoisie = fd.value || null; dessinerSegment(); S.sigContenu = ""; rendreTout(); };
  const fm = $("#f-meteo"); if (fm) fm.onchange = () => { S.meteoLive = fm.checked; };
  document.querySelectorAll('#phase [data-check="meteo"]').forEach((li) => (li.onclick = () => act("rituel/meteo", { actif: !li.classList.contains("ok") })));
  document.querySelectorAll('#phase [data-check="chargement"]').forEach((li) => (li.onclick = () => act("rituel/chargement", { actif: !li.classList.contains("ok") })));
  on("#f-annuler", () => act("rituel/annuler"));
  on("#f-checks", () => { S.checksOuverts = !S.checksOuverts; S.sigPhase = ""; rendreTout(true); });
  on("#f-attendre", () => act("attendre"));
  on("#f-pause", () => pauseAnimee($("#f-pause")));
  on("#f-interrompre", () => { if (confirm("Déclarer le vol interrompu ? (définitif)")) agir("/api/interruption"); });
  on("#f-nouvelle", async () => {
    const prev = S.snap.campagne; S.meta = await api("/api/meta"); S.forceNouvelle = true;
    const ordre = ["decouverte", "standard", "expedition", "pionnier"];
    if (prev.statut === "bouclée") S.lanc.diff = ordre[Math.min(3, ordre.indexOf(prev.difficulte) + 1)];
    Object.assign(S.lanc, { etape: 1, apercu: null, boucle: null, sponsor: null }); S.sigContenu = ""; rendreTout(true);
  });
  document.querySelectorAll("[data-onglet-go]").forEach((b) => (b.onclick = () => { allerOnglet(b.dataset.ongletGo); S.vue = "etape"; cadrer(); }));
}
function brancherContenu() {
  const box = $("#contenu");
  box.querySelectorAll("[data-rapport]").forEach((el) => (el.onclick = () => {
    const l = S.snap.campagne.legs.find((x) => x.numero === +el.dataset.rapport); if (l) ouvrirRapportLeg(l);
  }));
  const each = (sel, fn) => box.querySelectorAll(sel).forEach((b) => (b.onclick = () => fn(b)));
  box.querySelectorAll("[data-courrier]").forEach((b) => (b.onclick = () => {
    const l = (S.snap.campagne.courriers || []).find((x) => x.id === b.dataset.courrier); if (l) ouvrirCourrier(l);
  }));
  on("#obj-deplier", () => { S.objDeplie = true; S.sigContenu = ""; rendreTout(true); }, box);
  on("#obj-replier", () => { S.objDeplie = false; S.sigContenu = ""; rendreTout(true); }, box);
  box.querySelectorAll(".option").forEach((el) => {
    el.onmouseenter = () => survoler(el.dataset.id); el.onmouseleave = () => survoler(null);
    el.onclick = (e) => { if (!e.target.closest("button")) selectionnerItin(el.dataset.id); };
  });
  box.querySelectorAll("[data-engager]").forEach((b) => (b.onclick = (e) => {
    e.stopPropagation();
    const o = S.snap.campagne.segment.options.find((x) => x.id === b.dataset.engager);
    if (confirm(`Engager l'itinéraire ${o.nom} ? Objectif : ${o.objectif.titre}. Le choix est définitif jusqu'à ${S.snap.campagne.segment.vers}.`)) act("itineraire", { id: o.id }).then(() => { S.survol = null; });
  }));
  on("#f-plein-ok", () => act("carburant", { valeur: parseFloat($("#f-plein").value) }).then(() => { S.plein = null; }), box);
  const fp = box.querySelector("#f-plein");
  if (fp) {
    const z = fp.closest(".curseur-plein"); const prix = +z.dataset.prix, actuel = +z.dataset.actuel, conso = +z.dataset.conso, vit = +z.dataset.vitesse;
    const maj = () => {
      const v = +fp.value; const delta = v - actuel;
      const portee = Math.max(0, (v / conso - 0.75) * vit);
      const op = Math.abs(delta) < 0.5 ? "contenu actuel des réservoirs" : delta > 0 ? `+${vol(delta)} · ≈ ${eur(delta * prix)}` : `−${vol(-delta)} retirés · reprise ≈ ${eur(-delta * prix * 0.8)}`;
      box.querySelector("#f-plein-lecture").innerHTML = `<b>${vol(v)}</b> à bord · ${op} · autonomie ≈ ${n0(portee)} NM`;
      fp.style.setProperty("--p", `${((v - fp.min) / Math.max(1, fp.max - fp.min)) * 100}%`);
      const ok = box.querySelector("#f-plein-ok"); if (ok) { ok.disabled = Math.abs(delta) < 0.5; ok.textContent = delta < -0.5 ? "Retirer du carburant" : "Faire le plein"; }
    };
    fp.oninput = () => { S.plein = fp.value; maj(); rendreTout(); }; maj();   // la liste des escales (hors portée) suit le curseur
    on("#f-plein-max", () => { fp.value = fp.max; S.plein = fp.max; maj(); }, box);
    on("#f-plein-reset", () => { fp.value = actuel; S.plein = null; maj(); }, box);
    const fl = box.querySelector("#f-plein-leg"); if (fl) fl.onclick = () => { fp.value = Math.max(+fp.min, +fl.dataset.l); S.plein = fp.value; maj(); };
  }
  on("#f-huile", () => act("avion/huile"), box);
  on("#f-insp-rapide", () => inspecter(box, false), box);
  on("#f-masse-ok", () => act("pilote/masse", { valeur: parseFloat($("#f-masse-pilote").value) }), box);
  box.querySelectorAll("[data-unite]").forEach((b) => (b.onclick = () => act("reglages/unite_masse", { id: b.dataset.unite })));
  box.querySelectorAll("[data-unite-carb]").forEach((b) => (b.onclick = () => act("reglages/unite_carburant", { id: b.dataset.uniteCarb })));
  on("#f-insp-complete", () => inspecter(box, true), box);
  each("[data-reparer]", (b) => act("avion/reparer", { id: b.dataset.reparer, mode: b.dataset.mode }));
  each("[data-entretien]", (b) => { if (confirm(b.dataset.entretien === "moteur" ? "Révision moteur (2 jours, atelier complet) ?" : "Remise en état de ce système ?")) act("avion/entretien", { id: b.dataset.entretien }); });
  each("[data-acheter]", (b) => act("avion/acheter", { id: b.dataset.acheter }));
  each("[data-vendre]", (b) => { if (confirm("Revendre à 50 % ?")) act("avion/vendre", { id: b.dataset.vendre }); });
  const fn = box.querySelector("#f-nuits"); if (fn) fn.onchange = () => (S.nuits = parseInt(fn.value, 10));
  on("#f-repos", () => reposAnime($("#f-repos"), S.nuits), box);
  on("#f-pause2", () => pauseAnimee($("#f-pause2")), box);
  each("[data-standing]", (b) => act("standing", { id: b.dataset.standing }));
  each("[data-signer]", (b) => act("partenaire", { id: b.dataset.signer }));
  each("[data-signer-sp]", (b) => act("sponsor", { id: b.dataset.signerSp }));
  const fpr = box.querySelector("#f-pret"); if (fpr) fpr.oninput = () => (S.pret = parseFloat(fpr.value) || 0);
  on("#f-pret-ok", () => { if (confirm(`Emprunter ${S.pret} € (remboursement 110 %) ?`)) act("bureau/pret", { valeur: S.pret }); }, box);
  on("#f-sauv-oui", () => act("bureau/sauvetage", { actif: true }), box);
  on("#f-sauv-non", () => act("bureau/sauvetage", { actif: false }), box);
  on("#f-comptes", () => ouvrirComptes(), box);
  on("#f-faillite", () => { if (confirm("Déclarer faillite ? La campagne se termine définitivement (ironman).")) act("bureau/faillite"); }, box);
  each("[data-assurance]", (b) => act("bureau/assurance", { id: b.dataset.assurance, actif: b.dataset.actif === "1" }));
  each("[data-permis]", (b) => act("bureau/permis", { id: b.dataset.permis, actif: false }));
  each("[data-permis-urgent]", (b) => act("bureau/permis", { id: b.dataset.permisUrgent, actif: true }));
  each("[data-permis-attendre]", (b) => act("bureau/permis/attendre", { id: b.dataset.permisAttendre }));
  const repl = () => { if (confirm("Annoncer un nouveau planning ? (coûts en sérieux, followers et prime finale)")) act("bureau/replanifier").then(chargerCalendrier); };
  on("#f-replanifier", repl, box); on("#f-replanifier2", repl, box);
  const fa = box.querySelector("#f-attente"); if (fa) fa.onchange = () => { S.attente = parseInt(fa.value, 10); chargerCalendrier(); };
  each("[data-filtre]", (b) => { S.filtre = b.dataset.filtre; rendreTout(true); });
  on("#f-renegocier", () => { if (confirm("Renégocier le contrat ? (une seule tentative par tour)")) act("bureau/renegocier"); }, box);
  on("#f-abandon", () => { if (confirm("Abandonner définitivement la campagne ?")) act("abandon"); }, box);
  each("[data-capture]", (b) => {
    if (S.captureSel === b.dataset.capture) { S.captureSel = null; S.apercuPub = null; S.sigContenu = ""; rendreTout(true); return; }   // re-clic : désélection
    S.captureSel = b.dataset.capture; S.legende = ""; majApercuPub();
  });
  on("#ig-desel", () => { S.captureSel = null; S.apercuPub = null; S.legende = ""; S.sponsorise = false; S.sigContenu = ""; rendreTout(true); }, box);
  const lg = box.querySelector("#f-legende");
  if (lg) {
    lg.oninput = () => { S.legende = lg.value; clearTimeout(majApercuPub.t); majApercuPub.t = setTimeout(majApercuPub, 900); };
    lg.onblur = () => { S.sigContenu = ""; rendreTout(); };   // portée recalculée (hashtag de marque = partenariat rémunéré)
  }
  const sp = box.querySelector("#f-sponsorise"); if (sp) sp.onchange = () => { S.sponsorise = sp.checked; majApercuPub(); };
  on("#f-dossier-ok", (e) => occupe(e.currentTarget, () => act("social/dossier", { texte: $("#f-dossier").value }).then((r) => r && toast("Dossier surveillé.", true))), box);
  each("[data-post]", (b) => ouvrirPost(b.dataset.post));
  brancherIg(box);
}
async function majApercuPub() {
  S.apercuPub = null; S.sigContenu = ""; rendreTout();
  try { S.apercuPub = await api(`/api/social/apercu?capture_id=${S.captureSel}&sponsorise=${S.sponsorise}&legende=${encodeURIComponent(S.legende || "")}`); } catch (e) { /* */ }
  S.sigContenu = ""; rendreTout();
}
function ouvrirPost(id) {
  const p = S.snap.campagne.social.posts.find((x) => x.id === id); if (!p) return;
  const fac = Object.entries(p.facteurs || {}).map(([k, v]) => `${k} ×${v}`).join(" · ");
  modale(p.type === "resume"
    ? `<div class="titre-dom" style="--dom:var(--reseau)">Résumé d'étape</div><div style="background:var(--fond-3);border-radius:4px;padding:8px;margin-top:10px;height:200px">${miniTrace(p.stats.trace)}</div>
      <p>${esc(p.legende)}</p><dl class="kv"><dt>Itinéraire</dt><dd>${esc(p.stats.itineraire)}</dd><dt>Legs</dt><dd>${p.stats.legs}</dd><dt>Heures</dt><dd>${p.stats.heures} h</dd><dt>Carburant</dt><dd>${p.stats.carburant_l} L</dd>
      <dt>Objectif</dt><dd>${esc(p.stats.objectif)} (${esc(STATUTS[p.stats.objectif_statut]?.[0] || "—")})</dd><dt>Incidents</dt><dd>${p.stats.incidents}</dd><dt>Ponctualité</dt><dd>${p.stats.retard_j > 0 ? "+" + p.stats.retard_j + " j" : "à l'heure"}</dd>
      <dt>Likes</dt><dd>♥ ${n0(p.likes)}</dd><dt>Nouveaux followers</dt><dd>+${n0(p.nouveaux)}</dd></dl>${p.partage_par ? `<div class="note">Partagé par ${p.partage_par.map(esc).join(", ")}</div>` : ""}`
    : `<img src="${p.url}" alt=""><p><b>${esc(S.snap.campagne.pseudo)}</b> ${esc(p.legende)}</p>
      ${p.mention ? `<div class="note">Avec ${esc(p.mention)} · sponsorisé</div>` : ""}${p.partage_par ? `<div class="note">★ Partagé par ${p.partage_par.map(esc).join(", ")}</div>` : ""}
      <div class="prevision"><span>♥ <b>${n0(p.likes)}</b></span><span>+${n0(p.nouveaux)} followers</span><span>attrait ${p.attrait}</span></div>
      <div class="note">${esc(p.lumiere || "")} · ${fac}</div><div class="note">${hhmm(p.horloge)}Z</div>`);
}
function brancherLancement() {
  on("#l-hist-effacer", async () => {
    if (!confirm("Effacer tout l'historique des campagnes ? (définitif)")) return;
    await api("/api/historique/effacer", {}); S.meta.historique = []; S.sigContenu = ""; rendreTout(true);
  });
  const L_ = S.lanc;
  const ps = $("#l-pays"); if (ps) ps.onchange = () => { L_.code = ps.value; L_.depart = L_.pays.find((p) => p.code === ps.value).aerodromes[0].icao; nouveauTour(false); };
  const dp = $("#l-depart"); if (dp) dp.onchange = () => { L_.depart = dp.value; nouveauTour(false); };
  document.querySelectorAll("[data-avion]").forEach((b) => (b.onclick = () => {
    L_.avion = b.dataset.avion;
    if (!L_.edite) { L_.boucle = null; L_.exclus = []; L_.annuler = []; } // tracé non retouché : variantes selon l'autonomie
    recalculerTour();
  }));
  on("#l-import-avion", ouvrirImportAvion);
  document.querySelectorAll("[data-modif-avion]").forEach((b) => (b.onclick = (e) => { e.stopPropagation(); ouvrirModifAvion(b.dataset.modifAvion); }));
  const df = $("#l-diff"); if (df) df.onchange = () => { L_.diff = df.value; recalculerTour(); };
  on("#l-reinit", () => nouveauTour(true));
  const an = $("#l-annuler"); if (an) an.onclick = () => { const h = L_.annuler.pop(); if (h) { L_.boucle = h.boucle; L_.exclus = h.exclus; recalculerTour(); } };
  on("#l-valider", () => { L_.etape = 2; S.sigContenu = ""; dessinerEditeur(); majAideCarte(); rendreTout(true); });
  on("#l-retour", () => { L_.etape = 1; S.sigContenu = ""; dessinerEditeur(); majAideCarte(); rendreTout(true); });
  const pi = $("#l-pilote"); if (pi) pi.oninput = () => (L_.pilote = pi.value);
  document.querySelectorAll("[data-sponsor]").forEach((b) => (b.onclick = () => { L_.sponsor = b.dataset.sponsor; S.sigContenu = ""; rendreTout(true); }));
  on("#l-lancer", async () => {
    S.lancementEnCours = true;
    chargementEtapes([["Lancement du tour…", "Tracé figé, planning des étapes"], ["Préparation du premier segment…", "Itinéraires, escales, douanes et relief"],
      ["Objectifs et sponsors…", "Contrats et premiers objectifs"], ["Presque prêt…", "Ouverture du carnet de route"]]);
    const r = await agir("/api/campagne", { avion: L_.avion, depart: L_.depart, difficulte: L_.diff, sponsor_id: L_.sponsor, pilote_nom: L_.pilote, boucle: L_.boucle, exclus: L_.exclus });
    if (r) { S.forceNouvelle = false; S.routeId = null; S.segId = null; S.onglet = "itineraire"; S.cal = null; S.vue = "etape"; Object.assign(L_, { etape: 1, apercu: null }); }
    else { S.lancementEnCours = false; chargement(null); }
  });
}

// =================================================================== bouchon
function brancherDev() {
  $("#dev").hidden = false;
  document.querySelectorAll("[data-mock]").forEach((b) => (b.onclick = () => api("/api/mock", { action: b.dataset.mock, ...(b.dataset.v ? { valeur: parseFloat(b.dataset.v) } : {}) }).catch(() => {})));
  document.querySelectorAll("[data-taux]").forEach((b) => (b.onclick = () => api("/api/mock", { action: "taux", valeur: parseFloat(b.dataset.taux) }).catch(() => {})));
  $("#dev-voler").onclick = () => { const v = $("#dev-dest").value; if (v) api("/api/mock", { action: "voler_vers", icao: v }).catch(() => {}); };
  $("#dev-titre-ok").onclick = () => api("/api/mock", { action: "titre", valeur: $("#dev-titre").value }).catch(() => {});
}
function majDevDest() {
  const sel = $("#dev-dest"); if (!sel) return;
  const c = S.snap?.campagne; const pref = c?.rituel?.destination || c?.leg?.prevu || c?.prochaine_escale?.icao;
  sel.innerHTML = S.dest.map((d) => `<option value="${d.icao}">${d.icao} · ${n0(d.distance_nm)} NM${d.itineraire ? " •" : ""}</option>`).join("");
  if (pref && S.dest.some((d) => d.icao === pref)) sel.value = pref;
}

// =================================================================== flux temps réel
let dernierePos = null;
// Économie de rendu (FPS du sim) : en vol, au plus un traitement par seconde ; rien tant que la page est cachée.
const INTERVALLE_VOL_MS = 1000;
document.addEventListener("visibilitychange", () => { if (!document.hidden && S.snap) { S.sigPhase = S.sigContenu = ""; surSnapshot(S.snap); } });
async function surSnapshot(snap) {
  S.snap = snap;
  if (document.hidden) return;
  if (snap.campagne?.phase === "vol") {
    const reste = INTERVALLE_VOL_MS - (performance.now() - (S.dernierTraitement || 0));
    if (reste > 0) {   // l'instantané le plus récent sera traité au prochain créneau
      if (!S.attenteSnap) S.attenteSnap = setTimeout(() => { S.attenteSnap = null; surSnapshot(S.snap); }, reste);
      return;
    }
  }
  S.dernierTraitement = performance.now();
  const c = snap.campagne;
  majBarre();
  if (c && c.statut === "en_cours" && !S.forceNouvelle) {
    if (c.id !== S.routeId) { S.routeId = c.id; S.route = await api("/api/route"); dernierePos = null; S.vue = "etape"; }
    const segKey = c.segment ? c.segment.index + (c.segment.choix || "") : "";
    const posKey = [c.position.icao, c.etape_suivante, c.phase, segKey, c.segment?.suivi.visites.length].join("|");
    if (posKey !== dernierePos) {
      if (dernierePos && dernierePos.split("|")[0] !== posKey.split("|")[0]) S.destChoisie = null;   // nouvelle position : choix remis à zéro
      dernierePos = posKey;
      if (c.phase !== "vol") S.dest = await api("/api/destinations");
      dessinerTour(S.route, c.etape_suivante, null); dessinerSegment(); dessinerPosition(); majDevDest();
      $("#vue-carte").hidden = S.onglet === "calendrier";
      if (c.segment && S.segId !== c.segment.index) { S.segId = c.segment.index; S.vue = "etape"; cadrer(); }
      if (S.onglet === "calendrier" || S.cal) chargerCalendrier();
      S.sigPhase = ""; S.sigContenu = "";
    }
  } else if (c && c.statut !== "en_cours" && !S.forceNouvelle) { dessinerSegment(); }
  dessinerAvion(c && c.statut === "en_cours" ? snap.tel : null);
  // nouveau leg validé : popup du rapport (pas au premier chargement de la page)
  const dernier = c?.legs?.length ? c.legs[c.legs.length - 1] : null;
  if (S.dernierLegVu === undefined) S.dernierLegVu = dernier?.numero || 0;
  else if (dernier && dernier.numero > S.dernierLegVu) { S.dernierLegVu = dernier.numero; if (dernier.finances) ouvrirRapportLeg(dernier); }
  await rendreTout();
  if (!S.premierRendu || (S.lancementEnCours && c && c.statut === "en_cours" && !S.forceNouvelle)) {
    S.premierRendu = true; S.lancementEnCours = false; chargement(null);
  }
}
// bouton « Quitter » : sauvegarde, arrêt du serveur, puis écran de fin (l'onglet peut être fermé)
async function quitterAppli() {
  const vol = S.snap?.campagne?.phase === "vol";
  if (!confirm(vol ? "Un vol est en cours : il sera repris au prochain lancement si le simulateur est toujours en vol. Sauvegarder et quitter ?" : "Sauvegarder la partie et fermer l'appli ?")) return;
  S.quitte = true;
  chargement("Sauvegarde…", "Arrêt du serveur");
  try { await api("/api/quitter", {}); } catch (e) { S.quitte = false; chargement(null); return; }
  $("#chargement").classList.add("fin");
  chargement("Partie sauvegardée", "L'appli est fermée. Cet onglet peut être fermé ; relancer run.py pour reprendre.");
  setTimeout(() => window.close(), 800);
}
// rapport de leg (popup) : affiché à la validation de chaque leg, et depuis le journal des legs
const NOMS_SYS = { moteur: "Moteur", electrique: "Électrique", instruments: "Instruments", commandes: "Commandes", avionique: "Avionique", freins: "Train / freins", hydraulique: "Hydraulique" };
function rapportLeg(l) {
  const seuil = l.seuil_dur_fpm || 300;
  const att = (l.atterrissages || []).map((a) => `<span class="tag ${Math.abs(a.vz_fpm) > seuil ? "danger" : Math.abs(a.vz_fpm) <= 150 ? "ok" : ""}" title="Valeur retenue : la plus sévère des deux mesures">${Math.abs(a.vz_fpm)} fpm · ${a.g} G${a.icao ? " · " + esc(a.icao) : ""}</span>${a.vz_sim != null ? `<small class="note" style="margin:0 6px">VS ${a.vz_vs} · contact sim ${a.vz_sim}</small>` : ""}`).join(" ") || "—";
  const kv = [["Distance", `${n0(l.distance_nm)} NM`], ["Temps bloc", hm(l.duree_h)], ["Temps de vol", hm(l.air_h || 0)],
    ["Vitesse moyenne", l.vitesse_moy_kt ? `${n0(l.vitesse_moy_kt)} kt` : "—"], ["Altitude max", `${n0(l.alt_max)} ft`], ["Facteur de charge max", `${l.g_max} G`],
    ["Carburant utilisé", vol(l.carburant_l)], ["Consommation", l.conso_l_h ? `${uCarb() === "gal" ? (l.conso_l_h / GAL_L).toFixed(1) + " gal" : l.conso_l_h + " L"}/h` : "—"],
    ["Carburant restant", l.carburant_restant_l != null ? vol(l.carburant_restant_l) : "—"],
    ["Fatigue", l.fatigue ? `${l.fatigue[0]} → ${l.fatigue[1]}` : "—"]].map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("");
  const usure = Object.entries(l.usure || {}).map(([s, d]) => `${NOMS_SYS[s] || s} +${d.toFixed(1)} %`).join(" · ");
  const fin = (l.finances || []).map((m) => `<div class="entree"><span>${esc(m.libelle)}</span><b class="${m.montant < 0 ? "neg" : ""}" style="margin-left:auto">${eur(m.montant)}</b></div>`).join("");
  const o = l.objectif;
  const objTxt = o ? `<div class="bandeau ${o.statut === "reussi" ? "ok" : o.statut === "echoue" ? "alerte" : ""}">🎯 ${esc(o.titre)} · ${({ en_cours: "en cours", reussi: "réussi", echoue: "manqué", differe: "en attente", sans_objet: "sans objet" })[o.statut] || o.statut}${o.detail ? ` (${esc(o.detail)})` : ""}</div>` : "";
  return `<div class="rapport-leg"><div class="phase-etat"><span class="pastille"></span>Rapport du leg ${l.numero}${l.mode !== "normal" ? ` · ${esc(l.mode)}` : ""}</div>
    <h3 style="margin:4px 0 2px">${esc(l.de)} → ${esc(l.vers)}${l.nom_arrivee ? ` <small style="font-weight:400;color:var(--texte-2)">${esc(l.nom_arrivee)}</small>` : ""}</h3>
    ${l.deroute ? `<div class="bandeau alerte">Dérouté : prévu ${esc(l.prevu)}</div>` : ""}${l.panne ? `<div class="bandeau alerte">Panne pendant le leg</div>` : ""}
    ${(l.alertes || []).map((a) => `<div class="bandeau alerte">${esc(a.texte)}</div>`).join("")}
    <dl class="kv">${kv}</dl>
    <div class="note" style="margin:6px 0 2px">Atterrissage(s)</div><div class="ligne">${att}</div>
    ${usure ? `<div class="note" style="margin:8px 0 0">Usure : ${esc(usure)}</div>` : ""}
    ${objTxt}
    ${fin ? `<div class="note" style="margin:10px 0 2px">Dépenses et recettes</div>${fin}<div class="entree"><span><b>Bilan du leg</b></span><b class="${l.bilan_eur < 0 ? "neg" : ""}" style="margin-left:auto">${eur(l.bilan_eur)}</b></div>` : ""}
    <div class="ligne" style="margin-top:12px"><button class="primaire" id="f-rapport-ok">OK</button></div></div>`;
}
function ouvrirRapportLeg(l) {
  modale(rapportLeg(l));
  const b = $("#f-rapport-ok"); if (b) b.onclick = () => ($("#modale").hidden = true);
}
// inspection : les jauges se remplissent système par système, puis les résultats s'affichent
async function inspecter(box, complete) {
  if (S.inspection) return;
  const VISUEL = ["commandes", "freins", "hydraulique"];   // inspection rapide : seulement ce qui se voit en faisant le tour de l'avion
  const lignes = [...box.querySelectorAll(".systeme[data-sys]")].filter((l) => complete || VISUEL.includes(l.dataset.sys)); if (!lignes.length) return;
  S.inspection = true;
  box.querySelectorAll("#f-insp-rapide, #f-insp-complete").forEach((b) => (b.disabled = true));
  const duree = complete ? 900 : 500;
  try {
    for (const l of lignes) {
      const cell = l.children[1]; const val = l.querySelector(".val");
      cell.outerHTML = `<span class="insp-barre"><i style="transition-duration:${duree}ms"></i></span>`;
      if (val) val.textContent = "…";
      l.classList.add("en-cours");
      const barre = l.querySelector(".insp-barre i"); void barre.offsetWidth; barre.style.width = "100%";
      await new Promise((r) => setTimeout(r, duree + 60));
      l.classList.remove("en-cours"); l.classList.add("fait"); if (val) val.textContent = "✓";
    }
    await act("avion/inspection", { actif: complete });
  } finally { S.inspection = false; S.sigContenu = ""; rendreTout(true); }
}
// historique des comptes : cachets, versements, salaires… et dépenses, avec solde après chaque opération
const CAT_COMPTES = { sponsor: "Sponsor principal", partenaires: "Partenaires", marques: "Marques", objectifs: "Objectifs", comite: "Comité", records: "Records",
  public: "Dons du public", sauvetage: "Sauvetage", depart: "Départ", carburant: "Carburant", taxes: "Taxes et amendes", vie: "Vie (nuits, repas)",
  maintenance: "Maintenance", permis: "Permis", equipement: "Équipement", assurance: "Assurance", finances: "Intérêts", pret: "Prêts", sante: "Santé",
  avion: "Avion", divers: "Divers" };
async function ouvrirComptes() {
  let d; try { d = await api("/api/comptes"); } catch (e) { return; }
  S.comptesFiltre = S.comptesFiltre || "tous";
  const rendre = () => {
    const f = S.comptesFiltre;
    let solde = d.tresorerie; const lignes = [];
    for (let i = d.comptes.length - 1; i >= 0; i--) { const m = d.comptes[i]; lignes.push({ ...m, solde }); solde -= m.montant; }
    const vis = lignes.filter((m) => f === "tous" || (f === "recettes" ? m.montant > 0 : m.montant < 0));
    const tot = {}; d.comptes.forEach((m) => { const k = m.categorie || "divers"; tot[k] = (tot[k] || 0) + m.montant; });
    const rec = Object.entries(tot).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]);
    const dep = Object.entries(tot).filter(([, v]) => v < 0).sort((a, b) => a[1] - b[1]);
    const ligneTot = ([k, v]) => `<div class="entree"><span>${esc(CAT_COMPTES[k] || k)}</span><b class="${v < 0 ? "neg" : ""}" style="margin-left:auto">${eur(v)}</b></div>`;
    const sRec = rec.reduce((t, [, v]) => t + v, 0), sDep = dep.reduce((t, [, v]) => t + v, 0);
    modale(`<div class="comptes-hist"><div class="phase-etat"><span class="pastille"></span>Historique des comptes</div>
      <div class="chiffres trois"><div><div class="lbl">Recettes</div><div class="val">${eur(sRec)}</div></div><div><div class="lbl">Dépenses</div><div class="val neg">${eur(sDep)}</div></div><div><div class="lbl">Solde</div><div class="val ${d.tresorerie < 0 ? "neg" : ""}">${eur(d.tresorerie)}</div></div></div>
      <details><summary>Par catégorie</summary><div class="note" style="margin:6px 0 2px">Recettes</div>${rec.map(ligneTot).join("") || '<div class="note">—</div>'}
        <div class="note" style="margin:8px 0 2px">Dépenses</div>${dep.map(ligneTot).join("") || '<div class="note">—</div>'}</details>
      <div class="filtres" style="margin:10px 0 6px">${[["tous", "Tout"], ["recettes", "Recettes"], ["depenses", "Dépenses"]].map(([k, l]) => `<button class="${f === k ? "actif" : ""}" data-cf="${k}">${l}</button>`).join("")}</div>
      <div class="comptes-liste">${vis.map((m) => `<div class="entree"><time>${jjmm(m.horloge)}</time><span>${esc(m.libelle)}<small class="note" style="display:block;margin:0">${esc(CAT_COMPTES[m.categorie] || m.categorie || "")}</small></span>
        <span style="margin-left:auto;text-align:right"><b class="${m.montant < 0 ? "neg" : ""}">${eur(m.montant)}</b><small class="note" style="display:block;margin:0">solde ${eur(m.solde)}</small></span></div>`).join("") || '<div class="note">Aucune opération.</div>'}</div>
      ${d.comptes.length >= 600 ? '<div class="note">Seules les 600 dernières opérations sont conservées.</div>' : ""}
      <div class="ligne" style="margin-top:12px"><button class="primaire" id="f-comptes-ok">Fermer</button></div></div>`);
    $("#modale-boite").classList.add("large");
    document.querySelectorAll("[data-cf]").forEach((b) => (b.onclick = () => { S.comptesFiltre = b.dataset.cf; rendre(); }));
    $("#f-comptes-ok").onclick = () => ($("#modale").hidden = true);
  };
  rendre();
}
// pause de 2 h : le bouton se remplit (horloge qui tourne), puis un message résume l'effet
// Action qui fait passer du temps (pause, nuits de repos) : le bouton s'anime (icône + barre qui se remplit),
// puis un bilan s'affiche. Le panneau n'est pas reconstruit pendant l'animation.
async function actionTemps(btn, { nom, body, icone, texte, duree = 1600, bilan }) {
  if (!btn || S.pauseEnCours) return;
  S.pauseEnCours = true;
  const p0 = { ...(S.snap?.campagne?.pilote || {}) };
  btn.disabled = true; btn.classList.add("en-pause");
  btn.style.setProperty("--duree", duree + "ms");
  btn.innerHTML = `<span class="pause-anim"><span class="horloge">${icone}</span>${texte}</span><i class="pause-barre"></i>`;
  const anim = new Promise((r) => setTimeout(r, duree));
  const r = await act(nom, body);
  await anim;
  S.pauseEnCours = false;
  if (r) {
    await new Promise((res) => setTimeout(res, 300));   // laisser arriver l'instantané à jour
    toast(bilan(p0, S.snap?.campagne?.pilote || {}), true);
  }
  S.sigPhase = S.sigContenu = ""; rendreTout(true);
}
function pauseAnimee(btn) {
  return actionTemps(btn, { nom: "pause", body: { valeur: 2 }, icone: "🕑", texte: "Pause en cours…",
    bilan: (a, b) => `Pause de 2 h : fatigue ${n0(a.fatigue)} → ${n0(b.fatigue)}${b.alimentation > a.alimentation + 0.5 ? `, alimentation ${n0(a.alimentation)} → ${n0(b.alimentation)}` : ""}.` });
}
function reposAnime(btn, nuits) {
  return actionTemps(btn, { nom: "repos", body: { valeur: nuits }, icone: "🌙", texte: nuits > 1 ? `${nuits} nuits de repos…` : "Nuit de repos…",
    duree: Math.min(3200, 1800 + 350 * (nuits - 1)),
    bilan: (a, b) => `Repos de ${nuits} nuit${nuits > 1 ? "s" : ""} : fatigue ${n0(a.fatigue)} → ${n0(b.fatigue)}, santé ${n0(a.sante)} → ${n0(b.sante)}.` });
}
function connecter() {
  const ws = new WebSocket(`ws://${location.host}/ws`);
  ws.onmessage = (e) => surSnapshot(JSON.parse(e.data));
  ws.onclose = () => { if (S.quitte) return; $("#sim-etat").classList.remove("on"); $("#sim-etat span").textContent = "Appli déconnectée"; setTimeout(connecter, 2000); };
}


// =================================================================== bulles d'aide (survol)
// Explications posées automatiquement après chaque affichage, sur les éléments qui n'ont pas déjà leur propre bulle.
const AIDES_SEL = {
  // barre du haut
  "#v-jour": "Jour du tour (depuis le départ) · étapes fixes atteintes / total.",
  "#v-horloge": "Heure locale à la position de l'avion, selon l'horloge du tour (pas celle du PC).",
  "#v-fatigue": "Fatigue du pilote (0 à 100). Repère jaune : alerte (usure par abus aggravée). Repère rouge : vol interdit. Se repose avec les nuits et les pauses.",
  "#v-planning": "Avance ou retard sur la date prévue de la prochaine étape fixe. Au-delà de 1 jour, versements, likes et sérieux en pâtissent.",
  "#v-treso": "Argent disponible. Sous zéro : découvert (intérêts). Plusieurs jours sous le plafond : la faillite peut être déclarée.",
  "#v-noto": "Notoriété (0 à 100) : portée des publications, offres des sponsors et des marques, renégociation.",
  "#v-followers": "Abonnés Altigram. Ils font les likes, les dons du public et la notoriété.",
  "#v-serieux": "Sérieux (0 à 100) : fiabilité aux yeux des sponsors et des autorités. Baisse avec les clauses non tenues, retards, triche, objectifs manqués.",
  "#sim-etat": "Connexion au simulateur (MSFS via SimConnect, ou bouchon de test).",
  "#btn-quitter": "Sauvegarder la partie et arrêter le serveur de l'appli.",
  // onglets
  '[data-o="itineraire"]': "Segment en cours : choix de l'itinéraire, objectif, escales, suivi.",
  '[data-o="avion"]': "Hangar : carburant, huile, usure, inspections, chargement, équipement.",
  '[data-o="pilote"]': "Pilote : fatigue, santé, alimentation, moral, standing, repos.",
  '[data-o="sponsors"]': "Sponsor principal, clauses, partenaires techniques, courrier officiel, revenus.",
  '[data-o="bureau"]': "Trésorerie, prêts, assurances, permis de survol, planning.",
  '[data-o="reseau"]': "Altigram : publications, stars, marques, messages.",
  '[data-o="calendrier"]': "Calendrier : étapes prévues, rendez-vous, événements locaux, échéances.",
  '[data-o="journal"]': "Journal de bord : tout ce qui s'est passé, dans l'ordre.",
  // actions
  "#f-rituel": "Préparer le leg (1 h) : contrôles avant vol (avion, carburant, chargement, heure, météo, permis). Le moteur peut être démarré une fois tout au vert.",
  "#f-pause": "Pause de 2 h : fatigue −8, repas si l'escale le permet.",
  "#f-pause2": "Pause de 2 h : fatigue −8, repas si l'escale le permet.",
  "#f-repos": "Passer le nombre de nuits choisi ici : récupération (fatigue, santé), coût d'hébergement, retard sur le planning si les nuits s'ajoutent.",
  "#f-nuits": "Nombre de nuits de repos.",
  "#f-dest": "Destination du prochain leg : la prochaine escale prévue, ou une escale plus loin (les escales sautées décevront les followers qui les attendaient).",
  "#f-annuler": "Annuler la préparation du leg (le réglage des réservoirs reste à refaire).",
  "#f-interrompre": "Vol interrompu : repositionnement sur un terrain proche, leg non validé.",
  "#f-attendre": "Laisser passer les jours du blocage (grève…) : le temps avance, retard subi.",
  "#f-checks": "Afficher ou réduire la liste des contrôles avant vol.",
  "#f-plein": "Quantité de carburant voulue à bord (réglée dans le simulateur par l'appli).",
  "#f-plein-ok": "Acheter (ou vidanger) jusqu'à la quantité choisie. Le carburant n'est ajouté que par l'appli.",
  "#f-plein-max": "Régler le curseur sur le plein complet.",
  "#f-plein-reset": "Revenir au contenu actuel des réservoirs.",
  "#f-plein-leg": "Régler le curseur sur le carburant nécessaire pour la prochaine destination, plus 10 %.",
  "#f-huile": "Compléter l'huile jusqu'à la capacité (niveau bas = usure moteur et panne plus probables).",
  "#f-insp-rapide": "Tour de l'avion, fait soi-même : commandes, train/freins, hydraulique. Estimation à ±15 %, gratuite.",
  "#f-insp-complete": "Inspection en atelier (piste en dur) : tous les systèmes, valeurs exactes. Payante, 3 h.",
  "#f-renegocier": "Demander une hausse des versements et de la prime finale (une fois par tour). Refus possible selon le sérieux. Réponse par courrier.",
  "#f-comptes": "Historique des recettes et dépenses, avec le solde après chaque opération.",
  "#f-pret": "Montant à emprunter.",
  "#f-pret-ok": "Emprunter (10 % d'intérêt). Remboursement par retenue de 30 % sur chaque revenu.",
  "#f-replanifier": "Annoncer un nouveau planning (décale toutes les dates). Coûte du sérieux, des followers et une partie de la prime finale.",
  "#f-faillite": "Déclarer faillite : fin de la campagne, elle entre dans l'historique.",
  "#f-sauv-oui": "Accepter l'argent du sauvetage, en échange de clauses dures pendant quelques segments.",
  "#f-sauv-non": "Refuser l'offre de sauvetage.",
  "#f-abandon": "Abandonner la campagne en cours.",
  "#f-masse-pilote": "Masse du pilote, utilisée pour le chargement attendu dans le simulateur.",
  "#obj-deplier": "Objectif terminé lors d'un leg précédent : cliquer pour revoir le détail.",
  "[data-engager]": "Engager cet itinéraire : choix définitif jusqu'à l'étape fixe.",
  "[data-signer]": "Signer ce partenaire technique (avant le premier leg du segment).",
  "[data-signer-sp]": "Signer ce sponsor principal (avant le premier leg du segment).",
  "[data-assurance]": "Souscrire ou résilier (aux étapes fixes). Prime payée chaque jour.",
  "[data-permis]": "Demander le permis ou la déclaration au prix normal. Résultat à la date prévue (refus possible).",
  "[data-permis-urgent]": "Demande urgente : 3 fois le prix, délai divisé par 2 (une déclaration d'1 jour est obtenue tout de suite).",
  "[data-permis-attendre]": "Laisser passer les jours jusqu'à la date d'obtention (retard subi).",
  "[data-entretien]": "Entretien du système en atelier : remet l'usure à un niveau bas. Payant, prend du temps.",
  "[data-reparer]": "Réparer la panne (atelier, ou réparation de fortune avec le kit de pièces).",
  "[data-acheter]": "Acheter cet équipement (masse ajoutée au chargement). Possible jusqu'au lancement du moteur, préparation du leg comprise.",
  "[data-vendre]": "Revendre cet équipement. Possible jusqu'au lancement du moteur.",
  "[data-standing]": "Niveau de logement et de repas : coût par nuit, récupération, risque de maladie.",
  "[data-courrier]": "Ouvrir le courrier officiel.",
  "[data-rapport]": "Ouvrir le rapport de ce leg.",
  ".graph-usure svg": "Vitesse d'usure de chaque système (% par heure de vol) : une montée signale un abus en cours.",
  ".tag-obj.rdv": "Rendez-vous : être posé à ce terrain ce jour-là. Honoré : bonus et courrier ; manqué : pénalité.",
};
const AIDES_TXT = {
  // chiffres et listes
  "Distance": "Distance totale de l'itinéraire ou parcourue, en milles nautiques.",
  "Legs": "Nombre de vols (décollage → atterrissage).",
  "Leg max": "Plus long leg de l'itinéraire, à comparer à l'autonomie.",
  "Jours": "Durée estimée de l'itinéraire, nuits comprises.",
  "Heures": "Heures de vol.",
  "Étapes": "Étapes fixes atteintes.",
  "Étapes fixes": "Étapes imposées du tour (piste en dur), avec leur date prévue.",
  "Followers": "Abonnés Altigram.",
  "Avance": "Somme versée à la signature.",
  "Par étape": "Versement à chaque étape fixe atteinte (réduit si des clauses ne sont pas tenues).",
  "Finale": "Prime versée à l'arrivée du tour.",
  "Prime finale": "Prime versée à l'arrivée du tour.",
  "Versements": "Nombre de versements d'étape déjà reçus.",
  "Solde": "Trésorerie disponible.",
  "Plafond découvert": "Découvert maximal toléré. En dessous, les jours sont comptés vers la faillite.",
  "Jours sous plafond": "Jours passés sous le plafond de découvert : au-delà de la limite, la faillite peut être déclarée.",
  "Recettes": "Total des entrées d'argent.",
  "Dépenses": "Total des sorties d'argent.",
  "Autonomie": "Distance possible avec le carburant à bord.",
  "Autonomie (réserve 45 min)": "Distance possible en gardant 45 minutes de carburant en réserve.",
  "Durée prévue": "Temps de vol estimé.",
  "Carburant consommé": "Carburant consommé sur le segment (lu dans le simulateur), comparé à l'estimation de l'itinéraire.",
  "Touchers": "Taux de chute de chaque atterrissage du segment (fpm, valeur du simulateur au contact).",
  "Publications (dont sponsorisées)": "Publications Altigram du segment, dont celles qui mentionnent un sponsor.",
  "Franchissements": "Méridiens, équateur, cercles polaires… franchis sur le segment.",
  "Retard subi": "Jours de retard dus à des événements extérieurs (grève, permis…), en partie pardonnés par les sponsors.",
  "Jalons tenus / ratés": "Objectifs du partenaire tenus ou ratés par segment.",
  "Par segment": "Paiement du partenaire par segment si le jalon est tenu.",
  "Segments restants": "Durée restante du contrat.",
  "Heures de vol": "Total des heures de vol du tour.",
  "Atterrissages": "Nombre total d'atterrissages.",
  "Accidents": "Accidents depuis le départ.",
  "Ponctualité": "Retard à l'arrivée de l'étape fixe.",
  "Incidents": "Atterrissages durs sur le segment.",
  // jauges du pilote
  "Fatigue": "Monte avec le vol (plus vite sans escale, de nuit, par mauvais temps). Alerte : usure par abus aggravée. Seuil rouge : vol interdit.",
  "Alimentation": "Baisse chaque jour. Sous 20 : fatigue ×1,5 en vol et santé en baisse. Repas en escale ou provisions de vol.",
  "Santé": "Baisse avec la fatigue prolongée, la faim, la maladie. Basse : risque de vol interdit.",
  "Moral": "Monte avec les réussites, baisse avec les échecs. Bas : moins de partenaires possibles.",
  "Sérieux": "Fiabilité aux yeux des sponsors et des autorités.",
  // titres de sections
  "Usure des systèmes": "État estimé de chaque système (après inspection), suivi en direct ensuite.",
  "Carnet de route": "Totaux du tour.",
  "Clauses": "Conditions du contrat : chaque manquement réduit le versement de l'étape ; trop de manquements = résiliation.",
  "Courrier": "Lettres officielles du sponsor : engagement, rendez-vous, avertissements, avenant, résiliation.",
  "Renégociation": "Une fois par tour : hausse des versements selon le sérieux et la notoriété.",
  "Partenaires techniques": "Contrats courts liés à un jalon (pneus, moteur, carburant…), payés par segment.",
  "Offres à cette étape": "Partenaires disponibles, à signer avant le premier leg du segment.",
  "Nouveaux sponsors intéressés": "Après la perte du sponsor principal : nouvelles offres.",
  "Revenus cumulés": "Total reçu par source depuis le départ.",
  "Assurances": "Avion (réparations, remplacement) et santé (soins, rapatriement). Exclusions : triche, usure signalée non traitée.",
  "Permis de survol et visas": "Formalités des pays à traverser : à obtenir avant d'y entrer.",
  "Planning": "Dates prévues des étapes fixes ; un nouveau planning peut être annoncé, avec un coût.",
  "Repos": "Nuits et pauses : récupération du pilote, le temps avance.",
  "Standing (logement et repas)": "Coût par nuit, récupération et risque de maladie.",
  "Équipement": "Matériel à bord (kits, provisions…), exigé par certains itinéraires.",
  "Pannes actives": "Pannes en cours : à réparer en atelier ou avec le kit de pièces.",
  "Suivi du segment": "Bilan du segment en cours.",
  "Segments précédents": "Itinéraires choisis et objectifs des segments déjà faits.",
  "Sponsor principal": "Contrat sur la durée du tour : avance, versements par étape, prime finale, clauses.",
  "Trésorerie": "Solde, plafond de découvert et faillite.",
  "Huile": "Niveau d'huile moteur : bas = usure accélérée et panne plus probable.",
  "Chargement": "Masses à charger dans MSFS, vérifiées au départ : sous-chargé = départ bloqué, surchargé = pénalité.",
  "Échéances": "Dates à venir : permis, contrats, remboursements.",
  "Escales": "Escales de l'itinéraire engagé : facultatives (on peut en sauter), puis l'étape fixe obligatoire.",
  "Carburant": "Contenu des réservoirs (en direct pendant la préparation et le vol) et réglage du plein.",
  "Prêts": "Emprunts en cours ; la capacité d'emprunt dépend des revenus attendus.",
};
function poserAides(racine = document) {
  for (const [sel, txt] of Object.entries(AIDES_SEL)) {
    racine.querySelectorAll(sel).forEach((el) => { if (!el.title) el.title = txt; });
  }
  racine.querySelectorAll(".lbl, dt, .gauge .tete span:first-child, h2, .jauge .lbl").forEach((el) => {
    if (el.title) return;
    const t = (el.firstChild?.nodeType === 3 ? el.firstChild.textContent : el.textContent).trim();
    const aide = AIDES_TXT[t];
    if (aide) { el.title = aide; el.style.cursor = "help"; }
  });
}
let aidesPrevu = false;
new MutationObserver(() => {
  if (aidesPrevu) return;
  aidesPrevu = true;
  requestAnimationFrame(() => { aidesPrevu = false; poserAides(); });
}).observe(document.body, { childList: true, subtree: true });

(async function init() {
  chargementEtapes([["Chargement de l'appli…", "Connexion au serveur"], ["Chargement de l'appli…", "Aérodromes, route et campagne"], ["Chargement de l'appli…", "Carte et contraintes géographiques"]]);
  try { S.meta = await api("/api/meta"); } catch (e) { chargement("Serveur injoignable", "Lancer run.py puis recharger la page (F5)."); clearInterval(chargement.t); return; }
  chargerImagesStars(); chargerImagesSponsors();
  $("#btn-quitter").onclick = quitterAppli;
  if (S.meta.mock) brancherDev();
  rendreOnglets(true);
  connecter();
})();
