"use strict";
// Carte Leaflet : vision globale (édition du tracé) et vision par étape (itinéraires, escales, traces).
// =================================================================== carte
const carte = L.map("carte", { zoomControl: true, attributionControl: true, doubleClickZoom: false }).setView([50, 0], 3);
// calque dédié à l'avion : au-dessus de tous les marqueurs et des bulles (marqueurs 600, bulles 650, popups 700)
carte.createPane("avion").style.zIndex = 690;
// v0.10 : calques météo (sous les tracés) et noms des lieux du fond de jour
carte.createPane("meteo").style.zIndex = 330; carte.getPane("meteo").style.pointerEvents = "none";
carte.createPane("etiquettes").style.zIndex = 340; carte.getPane("etiquettes").style.pointerEvents = "none";
// v0.10 : fond de carte selon le thème — nuit : OpenStreetMap assombri ; jour : OpenTopoMap adouci
const FONDS_CARTE = {
  // nuit : OpenStreetMap assombri (filtre CSS .tuiles-sombres), comme avant la 0.10
  nuit: L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>', maxZoom: 18, className: "tuiles-sombres" }),
  // jour : OpenTopoMap (relief, bathymétrie, noms des lieux)
  jour: L.tileLayer("https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png", {
    maxZoom: 17, subdomains: "abc", className: "tuiles-douces",
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>, SRTM | &copy; <a href="https://opentopomap.org">OpenTopoMap</a> (<a href="https://creativecommons.org/licenses/by-sa/3.0/">CC-BY-SA</a>)' }),
};
function appliquerTheme(t) {
  t = t === "jour" ? "jour" : "nuit";
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem("atw-theme", t); } catch (e) { /* stockage indisponible */ }
  Object.entries(FONDS_CARTE).forEach(([k, l]) => { if (k === t) { if (!carte.hasLayer(l)) l.addTo(carte); } else if (carte.hasLayer(l)) carte.removeLayer(l); });
}
appliquerTheme(document.documentElement.dataset.theme);
document.getElementById("btn-theme").onclick = () => { appliquerTheme(document.documentElement.dataset.theme === "jour" ? "nuit" : "jour"); if (document.body.classList.contains("intro10")) fondIntro(true, true); };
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

/** Prime de jalon du sponsor pas encore versée à cette étape fixe (index) : {montant, pct, fin} ou null. */
function primeEtape(index) {
  const sp = S.snap?.campagne?.sponsor; const l = sp?.actif ? sp.jalons_prime || [] : [];
  const k = l.findIndex((j) => j.etape === index && j.verse == null);
  return k < 0 ? null : { montant: l[k].montant, pct: l[k].pct, fin: k === l.length - 1 };
}
const badgePrime = (index) => { const p = primeEtape(index); return p ? `<span class="badge-prime" title="Prime ${p.fin ? "d'arrivée" : `de jalon (${p.pct} % du tour)`} : ${eur(p.montant)}">€</span>` : ""; };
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
    const prime = enCampagne ? primeEtape(i) || (i === 0 && route.etapes.length > 1 ? primeEtape(route.etapes.length - 1) : null) : null;
    S.extrasTerrain = S.extrasTerrain || {};
    S.extrasTerrain[e.icao] = () => `Étape ${i}${statsEtapeHtml(i)}${rdvEtapeHtml(e.icao)}${prime ? `<br>€ Prime ${prime.fin ? "d'arrivée" : `de jalon (${prime.pct} % du tour)`} : ${eur(prime.montant)}` : ""}${inf ? `<br>prévue ${jjmm(inf.date)}` : ""}${s ? `<br>${esc(saisonsDef[s]?.nom || s)}` : ""}${inf?.formalite && inf.formalite !== "aucune" ? `<br>Entrée : ${FORMALITES[inf.formalite]}` : ""}`;
    L.marker(S.Tet[i] || placer(e.lat, e.lon), { icon: icone(`<div class="marq-etape ${cls} ${extra}" data-terrain="${esc(e.icao)}" ${style}>${prime ? '<span class="badge-prime">€</span>' : ""}</div>`, 16) })
      .addTo(C.etapes);
    // étape fixe visée par le segment en cours : code et services toujours affichés
    if (enCampagne && i === atteintes)
      L.marker(S.Tet[i] || placer(e.lat, e.lon), { interactive: false, icon: L.divIcon({ className: "", html: "", iconSize: [0, 0] }) })
        .bindTooltip(etiqTerrain(e.icao, `★ ${esc(e.icao)}`), { permanent: true, direction: "right", className: "etiquette-carte etiquette-fixe", offset: [10, 0], interactive: true }).addTo(C.etapes);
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
/** Chaîne de points (escales) → tracé suivant le grand cercle entre chaque paire, déroulé à partir de ref. */
function gcChaine(points, ref) {
  const out = [];
  points.forEach((p, k) => { if (k === 0) out.push([p[0], p[1]]); else out.push(...gcLigne([points[k - 1][0], points[k - 1][1]], [p[0], p[1]]).slice(1)); });
  return deroule(out, ref);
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
  else if (d.type === "auto") {   // v0.10 : étape automatique déplacée → étape imposée au point de lâcher
    b.splice(d.segA.debut, Math.max(0, d.segB.fin - d.segA.debut), pt);
    if (d.icao !== d.cible.icao && !S.lanc.exclus.includes(d.icao)) S.lanc.exclus.push(d.icao);
  } else b[d.sommet] = pt;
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
      .bindTooltip(`Étape ${i} · ${esc(e.icao)} — ${esc(e.nom)}<br>${imp ? "Étape imposée : glisser pour déplacer, double-clic pour supprimer." : "Glisser pour déplacer (elle devient imposée), double-clic pour supprimer."}`).addTo(C.edition);
    if (imp) m.on("mousedown", (ev) => { L.DomEvent.stop(ev); demarrerDrag({ type: "sommet", sommet: e.sommet, a: r.etapes[i - 1], b: r.etapes[i + 1] }); });
    else {
      const segA = r.segments.find((x) => x.segment === i), segB = r.segments.find((x) => x.segment === i + 1);
      if (segA && segB) m.on("mousedown", (ev) => { L.DomEvent.stop(ev); demarrerDrag({ type: "auto", segA, segB, icao: e.icao, a: r.etapes[i - 1], b: r.etapes[i + 1] }); });
    }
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
    const ap = await api("/api/apercu", { depart: L_.depart, avion: L_.avion, difficulte: L_.diff, boucle: L_.boucle, exclus: L_.exclus, continent: L_.mode === "continent" ? L_.continent : null });
    const sel = L_.sponsor; L_.apercu = ap; L_.boucle = ap.route.points;
    if (!ap.sponsors.some((s) => s.id === sel)) L_.sponsor = null;
    dessinerTour(ap.route, 1, ap.infos_etapes); dessinerEditeur();
  } catch (e) { /* toast */ }
  L_.calcul = false; majAideCarte(); S.sigContenu = ""; rendreTout(true);
}
async function nouveauTour(recentrer) {
  const L_ = S.lanc; L_.boucle = null; L_.exclus = []; L_.annuler = []; L_.edite = false; L_.calcul = true; S.sigContenu = ""; rendreTout(true);
  try {
    const ap = await api("/api/apercu", { depart: L_.depart, avion: L_.avion, difficulte: L_.diff, continent: L_.mode === "continent" ? L_.continent : null, etapes: L_.mode === "continent" ? L_.taille || null : null });
    L_.apercu = ap; L_.boucle = ap.route.points; L_.sponsor = null;
    dessinerTour(ap.route, 1, ap.infos_etapes); dessinerEditeur();
    // tour du monde : le tracé fait plus de 360° de longitude ; cadrer dessus montrerait les continents plusieurs fois
    if (recentrer) { if (L_.mode === "continent") carte.fitBounds(L.latLngBounds(S.T).pad(0.05), { animate: false }); else carte.flyToBounds(vueMondeTour(), { duration: 0.8 }); }
  } catch (e) { /* */ }
  L_.calcul = false; majAideCarte(); S.sigContenu = ""; rendreTout(true);
}
// v0.10 : légende des étapes fixes pendant la conception (saisons présentes sur le tour, formalités d'entrée)
function legendeLancementHtml() {
  const ap = S.lanc.apercu; if (!ap) return "";
  const def = ap.saisons || {}; const vues = new Set(); const forms = new Set();
  (ap.infos_etapes || []).forEach((i) => { (i.saisons || []).forEach((x) => vues.add(x)); if (i.formalite && i.formalite !== "aucune") forms.add(i.formalite); });
  const marq = (extra = "", st = "") => `<span class="lg-marq"><span class="marq-etape ${extra}" ${st}></span></span>`;
  const lignes = [`<span>${marq()}Étape fixe</span>`];
  Object.keys(def).filter((k) => vues.has(k)).forEach((k) => lignes.push(`<span>${marq("saison", `style="--s:${def[k].couleur}"`)}${esc(def[k].nom)} à la date prévue</span>`));
  const F = { simple: ["D", "#9fb0b3", "déclaration"], permis: ["P", "#e0903c", "permis"], permis_long: ["PL", "var(--danger)", "permis long"] };
  Object.keys(F).filter((k) => forms.has(k)).forEach((k) => lignes.push(`<span><b class="lg-form" style="color:${F[k][1]}">${F[k][0]}</b>Entrée : ${F[k][2]}</span>`));
  return `<div class="lg-lanc">${lignes.join("")}</div>`;
}
function majAideCarte() {
  const el = $("#aide-carte");
  const lancement = !S.snap?.campagne || S.snap.campagne.statut !== "en_cours" || S.forceNouvelle;
  if (lancement && S.lanc.etape === 1) {
    el.hidden = false;
    el.innerHTML = S.lanc.calcul ? "<b>Recalcul du tour…</b>" : `<b>Préparation du ${S.lanc.mode === "continent" ? "tour du continent" : "tour du monde"}.</b> Tirer la ligne ou glisser une étape modifie le tour. Les étapes fixes sont espacées d'environ 500 NM : pendant le tour, entre deux étapes fixes, tu choisiras entre 3 itinéraires (Prudent, Direct, Audacieux), chacun fait de plusieurs legs. Trait rouge = un saut inévitable dépasse l'autonomie de l'avion ; orange = plus de 80 % de l'autonomie. Un double-clic sur une étape la supprime.` + (S.lanc.calcul ? "" : legendeLancementHtml());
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
// dédouanement sur demande réservé au Bureau : le terrain compte comme douanier pour l'affichage
const dedouane = (icao) => (S.snap?.campagne?.bureau?.dedouanements || []).some((x) => x.icao === icao && x.demande);
// entrée dans un pays : un terrain douanier porte déjà 🛂 dans ses symboles ; sans douane, 🚫🛂 (ou 🛂 si dédouanement demandé)
const iconeDouane = (o, e, seg) => (entreesPays(o, seg).has(e.icao) && !(e.douane || e.icao === seg?.vers)
  ? (dedouane(e.icao) ? iconeSvc("douane", "ok", "Autorités douanières prévenues : entrée autorisée") : iconeSvc("douane", "danger-barre", "Entrée dans le pays sans douane : amende, sauf dédouanement sur demande (Bureau)")) : "");
// 📄 première escale d'un pays dont le permis de survol ou le visa n'est pas encore obtenu (disparaît une fois obtenu)
const iconePermis = (o, e, seg) => {
  if (!entreesPays(o, seg).has(e.icao)) return "";
  const p = (S.snap?.campagne?.bureau?.permis || []).find((x) => x.code === e.pays);
  return p && !["obtenu", "inutile"].includes(p.etat) ? ` <span title="${esc(p.nom)} : ${p.etat === "demande" ? "permis demandé, pas encore obtenu" : p.etat === "refuse" ? "permis refusé : nouvelle demande au Bureau" : "permis à demander (Bureau)"}">📄</span>` : "";
};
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
      const pts = deroule(o.trace, ref);   // escales (marqueurs) ; le tracé suit le grand cercle entre elles
      const ch = gcChaine(o.trace, ref);
      const ligne = L.polyline(ch, { color: PROFILS_HEX[o.id], weight: 3, opacity: 0.45, dashArray: "8 7", interactive: false }).addTo(C.options);
      // v0.8 : zone de sélection invisible et large (≈ 9 px de part et d'autre) posée sur le tracé fin
      const zone = L.polyline(ch, { color: "#000", weight: 18, opacity: 0.001, lineCap: "round", lineJoin: "round", className: "zone-itin" }).addTo(C.options);
      zone.bindTooltip(`<b>${o.nom}</b> · ${n0(o.distance_nm)} NM · ${o.legs} leg${o.legs > 1 ? "s" : ""}<br>Objectif : ${esc(o.objectif.titre)} (+${n0(o.objectif.recompense_eur)} €)<br><i>Clic : sélectionner</i>`, { sticky: true });
      zone.on("mouseover", () => survoler(o.id)); zone.on("mouseout", () => survoler(null));
      zone.on("click", (ev) => { L.DomEvent.stop(ev); selectionnerItin(o.id); allerOnglet("itineraire"); setTimeout(() => document.getElementById("opt-" + o.id)?.scrollIntoView({ behavior: "smooth", block: "center" }), 50); });
      const escales = L.layerGroup();
      o.etapes.slice(0, -1).forEach((e, k) => {
        // escales non interactives : le pointeur traverse jusqu'au tracé (sinon apparition/disparition au survol = clic perdu)
        L.marker(pts[k + 1], { interactive: false, icon: icone(`<div class="marq-escale ${e.dur ? "" : "herbe"}" style="--c:${PROFILS_HEX[o.id]}"></div>`, 12) })
          .bindTooltip(etiqTerrain(e.icao, esc(e.icao), iconeDouane(o, e, seg) + iconePermis(o, e, seg) + (rdvCarte(e.icao, o).length ? " 📅" : "") + (marqueObjectif(o.objectif, e.icao) ? " 🎯" : "")), { permanent: true, direction: "right", className: "etiquette-carte", offset: [6, 0], interactive: true }).addTo(escales);
      });
      S.itinCalques[o.id] = { ligne, escales };
    });
    majStyleItin();
  } else {
    const o = seg.options.find((x) => x.id === seg.choix); const coul = PROFILS_HEX[o.id];
    const pts = deroule(o.trace, ref);
    const sautees = escalesSautees(o, seg);
    // legs déjà volés : tracé réel en tirets gris, comme les segments terminés ; reste à faire en trait plein
    // (depuis la position actuelle, sans les escales visitées ni sautées) ; escales sautées : tracé prévu en léger pointillé
    if (sautees.size) L.polyline(gcChaine(o.trace, ref), { color: coul, weight: 2, opacity: 0.35, dashArray: "4 6", interactive: false }).addTo(C.choisi);
    if ((c.trace_segment || []).length > 1)
      L.polyline(deroule(c.trace_segment, S.Tet?.[seg.index - 1]?.[1] ?? ref), { color: "#c9c2b4", weight: 1.5, opacity: 0.45, dashArray: "5 6", interactive: false }).addTo(C.choisi);
    const kPos = o.etapes.findIndex((e) => e.icao === c.position.icao);
    const iPos = c.position.icao === seg.de ? 0 : kPos >= 0 ? kPos + 1 : -1;   // −1 : posé hors itinéraire (déroutement)
    const depart = iPos >= 0 ? pts[iPos] : deroule([[c.position.lat, c.position.lon]], ref)[0];
    const reste = [depart, ...pts.filter((p, k) => k > 0 && k > iPos && !sautees.has(o.etapes[k - 1].icao) && !seg.suivi.visites.includes(o.etapes[k - 1].icao))];
    const resteIcao = [null, ...o.etapes.filter((e, k) => k + 1 > iPos && !sautees.has(e.icao) && !seg.suivi.visites.includes(e.icao)).map((e) => e.icao)];
    if (reste.length > 1) {
      const ch = gcChaine(reste, reste[0][1]);
      L.polyline(ch, { color: coul, weight: 3, opacity: 0.9 }).addTo(C.choisi);
      // v0.8 : léger flux lumineux sur le vol en cours seulement (position → destination du vol), dans le sens du vol
      const destVol = c.phase === "vol" ? c.leg?.prevu : c.phase === "rituel" ? c.rituel?.destination : S.destChoisie || c.prochaine_escale?.icao;
      const kVol = destVol ? resteIcao.indexOf(destVol) : -1;
      let flux = null;
      if (kVol > 0) flux = gcChaine(reste.slice(0, kVol + 1), reste[0][1]);
      else if (destVol) {   // destination hors itinéraire : ligne directe vers elle si ses coordonnées sont connues
        const dd = c.phase === "vol" && c.leg?.coords?.vers ? c.leg.coords.vers : (() => { const x = S.dest?.find((y) => y.icao === destVol); return x?.lat != null ? [x.lat, x.lon] : null; })();
        if (dd) flux = gcChaine([depart, deroule([dd], depart[1])[0]], depart[1]);
      }
      if (flux) L.polyline(flux, { color: "#ffffff", weight: 3, opacity: 0.55, interactive: false, className: "flux-route" }).addTo(C.choisi);
    }
    let prochaine = c.prochaine_escale?.icao;
    if (sautees.has(prochaine)) prochaine = o.etapes.find((e) => !sautees.has(e.icao) && !seg.suivi.visites.includes(e.icao))?.icao;
    o.etapes.slice(0, -1).forEach((e, k) => {
      const fait = seg.suivi.visites.includes(e.icao);
      const cls = `${fait ? "fait" : ""} ${e.icao === prochaine ? "prochaine" : ""} ${e.dur ? "" : "herbe"} ${sautees.has(e.icao) ? "sautee" : ""}`;
      L.marker(pts[k + 1], { icon: icone(`<div class="marq-escale ${cls}" style="--c:${coul}"></div>`, 14) })
        .bindTooltip(etiqTerrain(e.icao, icaoHtml(e.icao), iconeDouane(o, e, seg) + iconePermis(o, e, seg) + (rdvIci(e.icao).length ? " 📅" : "") + (marqueObjectif(seg.objectif, e.icao) ? " 🎯" : "")), { permanent: true, direction: "right", className: "etiquette-carte", offset: [6, 0], interactive: true }).addTo(C.choisi);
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
  const det = `Carburant du leg ≈ ${vol(e.vol)} + réserve 45 min ${vol(e.reserve)} = ${vol(e.besoin)}`;
  return `<div class="estim-leg ${e.ok ? "ok" : "manque"}" title="${esc(det)}"><span class="el-dest">${icaoHtml(e.dest)}</span><span>${n0(e.d)} NM</span><span>${hm(e.h)}</span>
    <span>besoin <b>${vol(e.besoin)}</b></span>${court ? "" : `<span>à bord <b>${vol(c.carburant_total_l || 0)}</b></span>`}<span class="el-etat">${e.ok ? "✓" : `manque ${vol(e.besoin - (c.carburant_total_l || 0))}`}</span></div>`;
}
/** Repère d'objectif pour une escale : tronçon désigné (arrivée du leg) ou escale cible. */
const TYPES_RDV_NOM = { fans: "Rendez-vous avec des fans", presse: "Rendez-vous presse", sponsor: "Rendez-vous sponsor" };
/** Étape fixe déjà atteinte : distance parcourue et temps de vol depuis l'étape fixe précédente (somme des legs). */
function statsEtapeHtml(i) {
  const c = S.snap?.campagne; if (!c || !i) return "";
  const at = c.etapes_atteintes || [];
  const a = at.find((x) => x.index === i), p = at.find((x) => x.index === i - 1); if (!a || !p) return "";
  const t0 = Date.parse(p.horloge), t1 = Date.parse(a.horloge);
  const legs = (c.legs || []).filter((l) => { const t = Date.parse(l.fin); return t > t0 && t <= t1; });
  if (!legs.length) return "";
  const nm = legs.reduce((s, l) => s + (l.distance_nm || 0), 0), h = legs.reduce((s, l) => s + (l.duree_h || 0), 0);
  return `<div class="ft-stats">${esc(tr("etape.stats", { nm: n0(nm), temps: hm(h) }))}</div>`;
}
// carburant et logement d'un terrain, connus à l'avance pour le segment
function carbuInfo(icao) { return S.snap?.campagne?.carburant_escales?.[icao] || null; }
// ---------- services des terrains : petits symboles sur la carte, détail au survol
function servicesTerrain(icao) { return S.snap?.campagne?.services?.[icao] || null; }
/** Étiquette de terrain sur la carte : code + icônes d'alerte seulement ; la fiche complète s'ouvre au survol (terrains.js). */
const etiqTerrain = (icao, html, extra = "") => `<span class="etiq-terrain" data-terrain="${esc(icao)}">${html}<span class="symb">${iconesAlertes(icao)}</span>${extra}</span>`;
function texteCarbu(e) {
  const d = carbuInfo(e.icao);
  if (!d) return e.carburant ? "carburant " + e.carburant.join("/") : "carburant non garanti";
  return d.dispo ? `carburant ${esc(S.snap.campagne.avion.carburant)}${d.connu ? "" : " (vérifié)"}` : `<span class="sans-carbu">⛽✗ ${esc(d.raison)}</span>`;
}
const iconeCarbu = (e) => iconesAlertes(e.icao);   // alertes à anticiper (mêmes icônes que la carte)
const sansLogement = (e) => !e.dur && !e.carburant;
/** Village à distance de marche d'un terrain sans hébergement (connu à l'avance). */
function texteVillage(icao) {
  const v = S.snap?.campagne?.villages?.[icao];
  if (!v) return " · aucune localité de 500 habitants ou plus à 15 km (les hameaux plus petits n'ont ni commerce ni auberge)";
  return ` · village ${esc(v.nom)} à ${String(v.km).replace(".", ",")} km${v.auberge ? " (auberge)" : ""}`;
}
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
  return o?.arrivee_estimee ? `${o.nom} : ${ecartArrivee(o).txt}` : null;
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
// position du pilote : toujours au-dessus des escales (zIndexOffset)
function dessinerPosition() {
  C.pos.clearLayers();
  const c = S.snap?.campagne; if (!c || S.forceNouvelle) return;
  marqPos = L.marker(placer(c.position.lat, c.position.lon), { icon: icone('<div class="marq-pos"></div>', 14), zIndexOffset: 1000 })
    .bindTooltip(etiqPos(!!S.snap?.tel)).addTo(C.pos);
}
// simulateur connecté : le nom du pilote est porté par l'avion, le losange ne donne plus que le terrain
let marqPos = null;
function etiqPos(connecte) {
  const c = S.snap.campagne;
  return connecte ? esc(c.position.icao) : `${esc(c.pilote_nom)} · ${esc(c.position.icao)}`;
}
function majEtiqPos(connecte) {
  if (!marqPos || !S.snap?.campagne) return;
  const t = etiqPos(connecte);
  if (marqPos.getTooltip()?.getContent() !== t) marqPos.setTooltipContent(t);
}
function dessinerAvion(tel) {
  majEtiqPos(!!tel);
  if (!tel || !S.snap?.campagne || S.forceNouvelle) { C.avion.clearLayers(); marqAvion = null; return; }
  const ll = placer(tel.lat, tel.lon);
  // Silhouette dessinée nez vers le haut (nord), tournée selon le cap vrai de l'avion.
  if (!marqAvion) marqAvion = L.marker(ll, { pane: "avion", icon: icone('<div class="marq-avion"><svg viewBox="0 0 24 24"><path d="M12 2c.8 0 1.3.9 1.3 2v5.2l7.7 4.6v2l-7.7-2.3v4.6l2.2 1.7V21L12 20l-3.5 1v-1.2l2.2-1.7v-4.6L3 15.8v-2l7.7-4.6V4c0-1.1.5-2 1.3-2z"/></svg></div>', 26) }).bindTooltip("", { direction: "top", offset: [0, -12] }).addTo(C.avion);
  else marqAvion.setLatLng(ll);
  const c = S.snap.campagne;
  const nom = `${esc(c.pilote_nom)}${tel.au_sol ? "" : " · en vol"}`;
  if (marqAvion.getTooltip()?.getContent() !== nom) marqAvion.setTooltipContent(nom);
  const el = marqAvion.getElement()?.querySelector(".marq-avion");
  if (el && tel.cap_deg != null) el.style.transform = `rotate(${tel.cap_deg}deg)`;
}
function cadrer() {
  const c = S.snap?.campagne; if (!c) return;
  if (c.statut !== "en_cours" || S.forceNouvelle) return;   // v0.10 : écran de lancement — le cadrage est géré par la conception du tour
  document.querySelectorAll("#vue-carte button[data-vue]").forEach((b) => b.classList.toggle("actif", b.dataset.vue === S.vue));
  if (S.vue === "globale") {   // tour du monde : le monde une seule fois plutôt que le tracé déroulé sur plus de 360°
    if (S.T.length) { const b = L.latLngBounds(S.T); carte.fitBounds(b.getEast() - b.getWest() > 300 ? vueMondeTour() : b.pad(0.05)); }
    return;
  }
  const ref = placer(c.position.lat, c.position.lon)[1];
  const pts = [placer(c.position.lat, c.position.lon)];
  c.segment?.options.forEach((o) => deroule(o.trace, ref).forEach((p) => pts.push(p)));
  if (pts.length < 2 && c.prochaine_etape) pts.push(placer(c.prochaine_etape.lat, c.prochaine_etape.lon));
  carte.fitBounds(L.latLngBounds(pts).pad(0.25), { maxZoom: 9 });
}
document.querySelectorAll("#vue-carte button[data-vue]").forEach((b) => (b.onclick = () => { S.vue = b.dataset.vue; cadrer(); }));

// =================================================================== terrains de déroutement (filtre de la carte)
// Bouton « Déroutements » : terrains autour de l'avion, à portée du carburant restant (30 à 150 NM), en boules jaunes
// qui pulsent avec leur code OACI. Gris : hors portée. Rafraîchi toutes les 20 s, ou après 3 NM parcourus.
C.derout = L.layerGroup().addTo(carte);
S.derout = (() => { try { return localStorage.getItem("atw-derout") === "1"; } catch (e) { return false; } })();
let derMaj = { t: 0, lat: null, lon: null, enCours: false };
function basculerDeroutements() {
  S.derout = !S.derout;
  try { localStorage.setItem("atw-derout", S.derout ? "1" : "0"); } catch (e) { /* stockage indisponible */ }
  derMaj.t = 0;
  majDeroutements();
}
async function majDeroutements() {
  const b = $("#b-derout"); if (b) b.classList.toggle("actif", S.derout);
  const c = S.snap?.campagne;
  if (!S.derout || !c || c.statut !== "en_cours" || S.forceNouvelle) { C.derout.clearLayers(); return; }
  const tel = S.snap.tel;
  const lat = c.phase === "vol" && tel ? tel.lat : c.position.lat; const lon = c.phase === "vol" && tel ? tel.lon : c.position.lon;
  const bouge = derMaj.lat == null || haversineNm(lat, lon, derMaj.lat, derMaj.lon) > 3;
  if (derMaj.enCours || (!bouge && performance.now() - derMaj.t < 20000)) return;
  derMaj = { t: performance.now(), lat, lon, enCours: true };
  let r;
  try { r = await api(`/api/deroutements?lat=${lat}&lon=${lon}`); } catch (e) { r = null; } finally { derMaj.enCours = false; }
  if (!r || !S.derout) return;
  C.derout.clearLayers();
  for (const t of r.terrains) {
    const piste = `${t.dur ? "piste en dur" : "piste sommaire"}${t.piste_m ? ` ${n0(t.piste_m)} m` : ""}`;
    const infos = [`${n0(t.distance_nm)} NM au ${String(t.cap_deg).padStart(3, "0")}°`, piste, t.carburant ? "carburant" : "pas de carburant",
      t.ifr ? `approche IFR${t.ifr.ils ? " (ILS)" : ""}` : "VFR seul", t.logement ? "hébergement" : "pas d'hébergement"];
    if (t.meteo) infos.push(`météo ${t.meteo}`);
    const m = L.marker(placer(t.lat, t.lon), { icon: icone(`<div class="marq-derout ${t.atteignable ? "" : "hors"}"><i></i></div>`, 16), zIndexOffset: 500 })
      .bindTooltip(esc(t.icao), { permanent: true, direction: "right", offset: [8, 0], className: "etiquette-derout" })
      .bindPopup(`<b>${esc(t.icao)}</b> — ${esc(t.nom)}<br>${infos.map(esc).join(" · ")}${t.atteignable ? "" : "<br><i>Hors de portée avec le carburant restant</i>"}`);
    m.addTo(C.derout);
  }
}
function haversineNm(la1, lo1, la2, lo2) {
  const r = Math.PI / 180, dp = (la2 - la1) * r, dl = (lo2 - lo1) * r;
  const a = Math.sin(dp / 2) ** 2 + Math.cos(la1 * r) * Math.cos(la2 * r) * Math.sin(dl / 2) ** 2;
  return 3440.065 * 2 * Math.asin(Math.sqrt(a));
}
document.addEventListener("click", (e) => { if (e.target.closest?.("#b-derout")) basculerDeroutements(); });

// v0.10 : lancement — mettre en valeur une étape du tracé (point à traiter) et effacer le tracé (retour à l'introduction)
const calqueFocus = L.layerGroup().addTo(carte);
function montrerEtapeTour(i) {
  const et = S.lanc.apercu?.route?.etapes; if (!et || !et[i]) return;
  // longitudes « déroulées » du tracé dessiné (S.Tet) : la mise en valeur tombe sur la même copie du monde que le tracé
  const ia = Math.max(0, i - 1);
  const pa = S.Tet?.[ia] || [et[ia].lat, et[ia].lon], pb = S.Tet?.[i] || [et[i].lat, et[i].lon];
  const a = { lat: pa[0], lon: pa[1] }, b = { lat: pb[0], lon: pb[1] };
  calqueFocus.clearLayers();
  const ligne = L.polyline(deroule([[a.lat, a.lon], [b.lat, b.lon]], a.lon), { color: "#ff5a4f", weight: 6, opacity: .9, dashArray: "10 8", className: "focus-ligne" }).addTo(calqueFocus);
  [a, b].forEach((e, k) => L.marker([e.lat, e.lon], { interactive: false, icon: L.divIcon({ className: "focus-etape", iconSize: [44, 44], iconAnchor: [22, 22],
    html: `<span></span><b>${k ? "Étape " + i : ""}</b>` }) }).addTo(calqueFocus));
  carte.flyToBounds(ligne.getBounds().pad(0.6), { duration: 0.8, maxZoom: 7 });
  clearTimeout(montrerEtapeTour.t); montrerEtapeTour.t = setTimeout(() => calqueFocus.clearLayers(), 9000);
}
function effacerTourCarte() {
  calqueFocus.clearLayers(); C.base.clearLayers(); C.etapes.clearLayers(); C.edition.clearLayers();
}

// v0.10 : fond de l'introduction — pas de tuiles ni de noms ; les contours des terres (Natural Earth 1:110m) se dessinent en traits fins lumineux
carte.createPane("intro").style.zIndex = 320; carte.getPane("intro").style.pointerEvents = "none";
let calqueIntro = null;
const MONDE_VUE = [[-56, -169], [76, 191]];   // le monde une seule fois (hors Antarctique)
/** Tour du monde : une fenêtre de 360° centrée sur le tracé déroulé — chaque continent une seule fois, tout le tracé visible. */
function vueMondeTour() {
  if (!S.T?.length) return MONDE_VUE;
  const lons = S.T.map((p) => p[1]); const c = (Math.min(...lons) + Math.max(...lons)) / 2;
  return [[-56, c - 180], [76, c + 180]];
}
async function fondIntro(actif, tracer = false) {
  if (actif) {
    Object.values(FONDS_CARTE).forEach((l) => { if (carte.hasLayer(l)) carte.removeLayer(l); });
    if (!calqueIntro) {
      let terres = [];
      try { terres = await (await fetch("/web/data/terres.json")).json(); } catch (e) { return; }
      calqueIntro = L.layerGroup();
      // les contours qui traversent l'antiméridien (Russie, Fidji…) sont coupés en morceaux, sinon une ligne traverse toute la carte
      const morceaux = [];
      terres.forEach((r) => { let cur = []; [...r, r[0]].forEach((p, k, a) => { if (k && Math.abs(p[1] - a[k - 1][1]) > 180) { if (cur.length > 1) morceaux.push(cur); cur = []; } cur.push(p); }); if (cur.length > 1) morceaux.push(cur); });
      morceaux.sort((a, b) => b.length - a.length);
      morceaux.forEach((r, i) => {
        // deux traits par contour : la trace, qui s'estompe derrière, et la « mine du crayon », courte et lumineuse, qui avance devant
        const delai = (0.15 + Math.min(i, 40) * 0.035 + (i % 3) * 0.08).toFixed(2) + "s", duree = (i < 8 ? 2.6 : 1.4) + "s";
        ["trait-intro", "mine-intro"].forEach((cls) => {
          const pl = L.polyline(r, { pane: "intro", className: cls, weight: cls === "mine-intro" ? 2.2 : (i < 8 ? 1.3 : 1), interactive: false, smoothFactor: 0.5 });
          pl.on("add", () => { const el = pl.getElement(); if (!el) return; el.setAttribute("pathLength", "1");
            // la trace s'estompe lentement après le passage de la mine (pas toutes en même temps) ; la mine s'éteint en douceur
            const d0 = parseFloat(delai), du = parseFloat(duree);
            if (cls === "mine-intro") { el.style.animationDelay = `${d0}s, ${d0}s`; el.style.animationDuration = `${du}s, ${du * 1.15}s`; }
            else { el.style.animationDelay = `${d0}s, ${(d0 + du * 0.6).toFixed(2)}s`; el.style.animationDuration = `${du}s, ${(2.2 + (i % 5) * 0.3).toFixed(2)}s`; } });
          calqueIntro.addLayer(pl);
        });
      });
    }
    if (tracer && document.body.classList.contains("intro10") && !carte.hasLayer(calqueIntro)) calqueIntro.addTo(carte);   // tracé une fois la carte immobile
  } else {
    if (calqueIntro && carte.hasLayer(calqueIntro)) carte.removeLayer(calqueIntro);
    appliquerTheme(document.documentElement.dataset.theme);
  }
}
