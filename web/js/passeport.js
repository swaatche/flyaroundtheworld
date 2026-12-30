"use strict";
// Passeport du pilote : double page. À gauche l'identité (données officielles du tour), à droite les cachets d'entrée,
// un par pays : forme, couleur, taille, position et orientation tirées d'une graine (le pays), donc stables d'une
// ouverture à l'autre ; encre usée (filtres SVG). Au-delà d'une page de cachets : doubles pages suivantes.

const PP_ENCRES = ["#a3261f", "#1f4f9e", "#5a2b88", "#1d7346", "#2b2b2b", "#9c4f08", "#0f6b74"];
const PP_FORMES = ["rond", "rect", "ovale", "hexa", "rond", "rect"];
const PP_PAR_PAGE = 8;

/** Générateur pseudo-aléatoire reproductible (mulberry32) à partir d'un texte. */
function ppRng(txt) {
  let h = 1779033703 ^ txt.length;
  for (let i = 0; i < txt.length; i++) { h = Math.imul(h ^ txt.charCodeAt(i), 3432918353); h = (h << 13) | (h >>> 19); }
  let a = h >>> 0;
  return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t2 = Math.imul(a ^ (a >>> 15), 1 | a); t2 = (t2 + Math.imul(t2 ^ (t2 >>> 7), 61 | t2)) ^ t2; return ((t2 ^ (t2 >>> 14)) >>> 0) / 4294967296; };
}
const ppDate = (iso) => (iso ? `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${iso.slice(0, 4)}` : "");
const ppCourt = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);

/** Un cachet : SVG autonome. Texte en majuscules, sens d'entrée ou de sortie, date, terrain, service. */
function ppCachet(c, i, place, tombe) {
  const r = ppRng(`${c.code}|${c.date}|${c.icao}`);
  const forme = PP_FORMES[Math.floor(r() * PP_FORMES.length)];
  const encre = PP_ENCRES[Math.floor(r() * PP_ENCRES.length)];
  const filtre = `pp-use${1 + Math.floor(r() * 3)}`;
  const pays = esc(c.pays.toUpperCase());
  const sens = esc(tr("passeport.entree"));
  const date = ppDate(c.date);
  const serv = esc(ppCourt(c.service.toUpperCase(), 34));
  const id = `pp-arc-${i}`;
  let corps, w, h;
  if (forme === "rond") {
    w = h = 120;
    corps = `<circle cx="60" cy="60" r="55" fill="none" stroke-width="3.2"/><circle cx="60" cy="60" r="47" fill="none" stroke-width="1.2"/>
      <defs><path id="${id}" d="M60,60 m-41,0 a41,41 0 1,1 82,0 a41,41 0 1,1 -82,0"/></defs>
      <text font-size="8.4" font-weight="700" letter-spacing="1"><textPath href="#${id}" startOffset="25%" text-anchor="middle">${pays}</textPath></text>
      <text font-size="5.2" letter-spacing=".4"><textPath href="#${id}" startOffset="75%" text-anchor="middle">${serv}</textPath></text>
      <text x="60" y="52" font-size="8" text-anchor="middle" font-weight="700">${sens}</text>
      <text x="60" y="66" font-size="11" text-anchor="middle" font-family="var(--mono)" font-weight="700">${date}</text>
      <text x="60" y="78" font-size="7.5" text-anchor="middle" letter-spacing="1.5">${esc(c.icao)}</text>`;
  } else if (forme === "ovale") {
    w = 150; h = 100;
    corps = `<ellipse cx="75" cy="50" rx="71" ry="45" fill="none" stroke-width="3"/><ellipse cx="75" cy="50" rx="63" ry="38" fill="none" stroke-width="1" stroke-dasharray="3 2"/>
      <text x="75" y="30" font-size="10" text-anchor="middle" font-weight="700" letter-spacing="1.5">${pays}</text>
      <text x="75" y="53" font-size="13" text-anchor="middle" font-family="var(--mono)" font-weight="700">${date}</text>
      <text x="75" y="65" font-size="7" text-anchor="middle">${sens} · ${esc(c.icao)}</text>
      <text x="75" y="76" font-size="5" text-anchor="middle">${serv}</text>`;
  } else if (forme === "hexa") {
    w = 130; h = 116;
    corps = `<polygon points="35,4 95,4 126,58 95,112 35,112 4,58" fill="none" stroke-width="3"/><polygon points="39,12 91,12 117,58 91,104 39,104 13,58" fill="none" stroke-width="1"/>
      <text x="65" y="34" font-size="9.5" text-anchor="middle" font-weight="700" letter-spacing="1">${pays}</text>
      <line x1="24" y1="41" x2="106" y2="41" stroke-width="1"/>
      <text x="65" y="60" font-size="12" text-anchor="middle" font-family="var(--mono)" font-weight="700">${date}</text>
      <text x="65" y="73" font-size="7.5" text-anchor="middle" font-weight="700">${sens}</text>
      <line x1="24" y1="80" x2="106" y2="80" stroke-width="1"/>
      <text x="65" y="91" font-size="5" text-anchor="middle">${esc(ppCourt(c.service.toUpperCase(), 28))}</text>
      <text x="65" y="100" font-size="6.5" text-anchor="middle" letter-spacing="1.5">${esc(c.icao)}</text>`;
  } else {
    w = 160; h = 86;
    corps = `<rect x="3" y="3" width="154" height="80" rx="5" fill="none" stroke-width="3"/><rect x="9" y="9" width="142" height="68" rx="2" fill="none" stroke-width="1"/>
      <text x="80" y="25" font-size="10.5" text-anchor="middle" font-weight="700" letter-spacing="1.5">${pays}</text>
      <text x="16" y="47" font-size="14" font-family="var(--mono)" font-weight="700">${date}</text>
      <text x="144" y="47" font-size="8" text-anchor="end" font-weight="700">${sens}</text>
      <text x="80" y="60" font-size="7.5" text-anchor="middle" letter-spacing="1.5">${esc(c.icao)}</text>
      <text x="80" y="71" font-size="5" text-anchor="middle">${serv}</text>`;
  }
  const echelle = 0.85 + r() * 0.3;           // tailles différentes
  const rot = Math.round(-32 + r() * 64);     // orientation
  // v0.8 : taille en % de la zone de cachets (suit la taille de la page) ; centre dans une case d'une grille 2 × 4 (place),
  // décalé au hasard, puis ramené pour que le cachet tourné reste entier dans la page (chevauchements légers seulement)
  const ZW = 384, ZH = 530;                   // zone de cachets d'une page de 400 px (référence)
  const wPct = (w * echelle) / ZW * 100;
  const a = Math.abs(rot) * Math.PI / 180;
  const bw = ((w * Math.cos(a) + h * Math.sin(a)) * echelle) / ZW * 100;   // encombrement du cachet tourné
  const bh = ((w * Math.sin(a) + h * Math.cos(a)) * echelle) / ZH * 100;
  const col = place % 2, lig = Math.floor(place / 2) % 4;
  const borne = (v, demi) => Math.min(100 - demi - 1, Math.max(demi + 1, v));
  const cx = borne(25 + col * 50 + (r() - 0.5) * 16, bw / 2), cy = borne(12.5 + lig * 25 + (r() - 0.5) * 10, bh / 2);
  const x = cx - wPct / 2, y = cy - ((h * echelle) / ZH * 100) / 2;
  const op = (0.82 + r() * 0.16).toFixed(2);
  const svg = `<svg class="pp-cachet${tombe ? " pp-tombe" : ""}" viewBox="0 0 ${w} ${h}" style="left:${x.toFixed(1)}%;top:${y.toFixed(1)}%;width:${wPct.toFixed(1)}%;--rot:${rot}deg;--op:${op}"
    fill="${encre}" stroke="${encre}" font-family="var(--sans)"><g filter="url(#${filtre})">${corps}</g></svg>`;
  // entrée régularisée : cachet rouge « amende acquittée » apposé par-dessus, un peu décalé
  const am = c.amende ? `<svg class="pp-cachet${tombe ? " pp-tombe pp-tombe2" : ""}" viewBox="0 0 150 46" style="left:${Math.min(55, Math.max(2, x > 40 ? x - 18 : x + 20)).toFixed(1)}%;top:${Math.min(88, Math.max(2, y > 60 ? y - 12 : y + 14)).toFixed(1)}%;width:${(150 * echelle * 0.8 / ZW * 100).toFixed(1)}%;--rot:${-rot / 2 + 8}deg;--op:.9"
    fill="#b0161a" stroke="#b0161a" font-family="var(--sans)"><g filter="url(#pp-use2)"><rect x="3" y="3" width="144" height="40" rx="3" fill="none" stroke-width="3"/>
    <text x="75" y="21" font-size="11" text-anchor="middle" font-weight="800" letter-spacing="1.2">${esc(tr("passeport.amende_cachet"))}</text>
    <text x="75" y="35" font-size="10" text-anchor="middle" font-family="var(--mono)" font-weight="700">${c.amende} € · ${ppDate(c.date)}</text></g></svg>` : "";
  return svg + am;
}

/** Bruit sourd du tampon (Web Audio : choc grave bref + frottement), sans fichier son. */
function ppBruitTampon() {
  try {
    const ctx = ppBruitTampon.ctx || (ppBruitTampon.ctx = new (window.AudioContext || window.webkitAudioContext)());
    const t0 = ctx.currentTime;
    const o = ctx.createOscillator(), g = ctx.createGain();
    o.type = "sine"; o.frequency.setValueAtTime(140, t0); o.frequency.exponentialRampToValueAtTime(45, t0 + 0.12);
    g.gain.setValueAtTime(0.0001, t0); g.gain.exponentialRampToValueAtTime(0.9, t0 + 0.008); g.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.18);
    o.connect(g).connect(ctx.destination); o.start(t0); o.stop(t0 + 0.2);
    const n = ctx.sampleRate * 0.08, buf = ctx.createBuffer(1, n, ctx.sampleRate), d = buf.getChannelData(0);
    for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / n, 3);
    const src = ctx.createBufferSource(), gn = ctx.createGain(), fl = ctx.createBiquadFilter();
    fl.type = "lowpass"; fl.frequency.value = 1400; gn.gain.value = 0.35;
    src.buffer = buf; src.connect(fl).connect(gn).connect(ctx.destination); src.start(t0);
  } catch (e) { /* audio indisponible */ }
}

/** Filtres « encre usée » : bruit qui ronge l'encre (trois graines pour varier), léger bavé. */
const PP_FILTRES = `<svg width="0" height="0" style="position:absolute"><defs>${[1, 2, 3].map((n) => `
  <filter id="pp-use${n}" x="-10%" y="-10%" width="120%" height="120%">
    <feTurbulence type="fractalNoise" baseFrequency="${0.7 + n * 0.15}" numOctaves="3" seed="${n * 7}" result="bruit"/>
    <feColorMatrix in="bruit" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -1.7 1.65" result="trous"/>
    <feTurbulence type="fractalNoise" baseFrequency="0.035" numOctaves="2" seed="${n * 13}" result="nappe"/>
    <feColorMatrix in="nappe" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -1.1 1.4" result="pression"/>
    <feComposite in="trous" in2="pression" operator="arithmetic" k1="1" k2="0" k3="0" k4="0" result="masque"/>
    <feDisplacementMap in="SourceGraphic" in2="bruit" scale="1.6" result="bave"/>
    <feComposite in="bave" in2="masque" operator="in"/>
  </filter>`).join("")}</defs></svg>`;

function ppIdentite(p, c) {
  const photo = c.social?.profil?.avatar_url;
  const ligne = (k, v, mono) => `<div class="pp-champ"><span>${tr(k)}</span><b class="${mono ? "mono" : ""}">${v}</b></div>`;
  const nomMrz = (p.nom || "").toUpperCase().normalize("NFD").replace(/[^A-Z ]/g, "").replace(/ +/g, "<");
  const mrz1 = `P<${(p.code_mrz || p.code_emission || "XXX").padEnd(3, "<")}${nomMrz}`.padEnd(44, "<").slice(0, 44);
  const mrz2 = `${p.numero}<${p.date_emission.replace(/-/g, "").slice(2)}<<ATW${String(p.distance_nm).padStart(6, "0")}NM`.padEnd(44, "<").slice(0, 44);
  return `<div class="pp-page pp-id">
    <div class="pp-entete"><span>${tr("passeport.titre")}</span><span>${tr("passeport.titre_en")}</span></div>
    <div class="pp-id-haut">
      <div class="pp-photo">${photo ? `<img src="${photo}" alt="">` : `<span>${esc((p.nom || "?")[0].toUpperCase())}</span>`}</div>
      <div class="pp-champs">
        ${ligne("passeport.type", "P")}${ligne("passeport.numero", esc(p.numero), true)}
        ${ligne("passeport.nom", esc(p.nom.toUpperCase()))}
        ${ligne("passeport.emission", `${esc(p.pays_emission)} · ${esc(p.lieu_emission)}`)}
        ${ligne("passeport.date_emission", ppDate(p.date_emission), true)}${ligne("passeport.expiration", ppDate(p.expiration), true)}
      </div>
    </div>
    <div class="pp-stats">
      ${ligne("passeport.avion", esc(p.avion))}
      ${ligne("passeport.distance", `${n0(p.distance_nm)} NM`, true)}${ligne("passeport.heures", hm(p.heures), true)}
      ${ligne("passeport.legs", p.legs, true)}${ligne("passeport.pays", p.pays, true)}
      ${ligne("passeport.etapes", `${p.etapes} / ${p.etapes_total}`, true)}${ligne("passeport.jour", p.jour, true)}
    </div>
    <div class="pp-signature"><span>${tr("passeport.signature")}</span><i>${esc(p.nom)}</i></div>
    <div class="pp-embleme" aria-hidden="true"><svg viewBox="0 0 120 120"><g fill="none" stroke="currentColor">
      <circle cx="60" cy="60" r="34" stroke-width="1.4"/><ellipse cx="60" cy="60" rx="15" ry="34" stroke-width=".9"/><ellipse cx="60" cy="60" rx="28" ry="34" stroke-width=".7"/>
      <path d="M26 60h68M30 43h60M30 77h60" stroke-width=".8"/><circle cx="60" cy="60" r="47" stroke-width=".7" stroke-dasharray="2 3"/>
      <circle cx="60" cy="60" r="52" stroke-width="1.2"/></g>
      <path fill="currentColor" d="M60 4.5l1.6 4.2 4.6.6-3.6 2.8 1.2 4.4L60 14l-3.8 2.5 1.2-4.4-3.6-2.8 4.6-.6z" transform="rotate(38 60 60)"/></svg>
      <span>${esc(tr("passeport.titre"))} · FLY AROUND THE WORLD</span></div>
    <div class="pp-mrz">${esc(mrz1)}<br>${esc(mrz2)}</div>
  </div>`;
}

/** Ordre des cases de la grille pour une page (mélangé, stable) : les cachets ne se suivent pas en colonne. */
function ppOrdre(graine) {
  const r = ppRng(`page${graine}`); const o = [...Array(PP_PAR_PAGE).keys()];
  for (let k = o.length - 1; k > 0; k--) { const j = Math.floor(r() * (k + 1)); [o[k], o[j]] = [o[j], o[k]]; }
  return o;
}
/** Page de cachets. tombeIdx : indice (global) du cachet qui vient d'être apposé (animation). guichet : contrôle en attente. */
const ppPageCachets = (liste, debut, num, tombeIdx = -1, guichet = "") => `<div class="pp-page pp-visas"><div class="pp-entete"><span>${tr("passeport.visas")}</span><span class="pp-num">${num}</span></div>
  <div class="pp-zone">${liste.map((x, k) => ppCachet(x, debut + k, ppOrdre(debut)[k], debut + k === tombeIdx)).join("")}</div>${guichet}</div>`;

/** Encart du guichet sur la page où tombera le prochain cachet. */
function ppGuichet(cp) {
  return `<div class="pp-guichet${cp.infraction ? " infraction" : ""}"><button class="primaire" id="pp-presenter" title="${esc(tr("passeport.guichet_texte", { pays: cp.pays, icao: cp.icao }))}">🛂 ${tr("passeport.presenter")}</button>
    ${cp.infraction ? `<small>${esc(tr("passeport.guichet_amende", { amende: cp.amende }))}</small>` : ""}</div>`;
}

async function ouvrirPasseport(tombeIdx = -1) {
  let p;
  try { p = await api("/api/passeport"); } catch (e) { toast(e.message || String(e)); return; }
  if (!p) return;
  const c = S.snap.campagne;
  const cp = p.controle;
  // pages de cachets (la 1re face à l'identité, puis par doubles pages) ; une page de plus si le prochain cachet y tombe
  const nb = p.cachets.length + (cp ? 1 : 0);
  const pages = [];
  for (let k = 0; k < Math.max(1, nb); k += PP_PAR_PAGE) pages.push(p.cachets.slice(k, k + PP_PAR_PAGE));
  const pageDe = (idx) => Math.floor(idx / PP_PAR_PAGE);
  const doubleDe = (pg) => (pg === 0 ? 0 : Math.floor((pg + 1) / 2));
  const pGuichet = cp ? pageDe(p.cachets.length) : -1;
  const page = (k) => ppPageCachets(pages[k] || [], k * PP_PAR_PAGE, k + 1, tombeIdx, k === pGuichet ? ppGuichet(cp) : "");
  const doubles = [[ppIdentite(p, c), page(0)]];
  for (let k = 1; k < pages.length; k += 2) doubles.push([page(k), pages[k + 1] || k + 1 === pGuichet ? page(k + 1) : `<div class="pp-page pp-visas"><div class="pp-entete"><span>${tr("passeport.visas")}</span><span class="pp-num">${k + 2}</span></div></div>`]);
  // ouverture sur la double page utile : celle du guichet, ou celle du cachet qui vient de tomber
  let n = tombeIdx >= 0 ? doubleDe(pageDe(tombeIdx)) : cp ? doubleDe(pGuichet) : 0;
  n = Math.min(n, doubles.length - 1);
  const dessiner = () => {
    modale(`${PP_FILTRES}<div class="pp-livre"><div class="pp-double">${doubles[n][0]}<div class="pp-pli"></div>${doubles[n][1]}</div>
      <div class="pp-nav">${doubles.length > 1 ? `<button id="pp-prec" ${n === 0 ? "disabled" : ""}>‹</button><span>${n + 1} / ${doubles.length}</span><button id="pp-suiv" ${n === doubles.length - 1 ? "disabled" : ""}>›</button>` : ""}
      <button class="primaire" id="pp-fermer">${tr("passeport.fermer")}</button></div></div>`);
    $("#modale-boite").classList.add("pp-boite");
    $("#pp-fermer").onclick = () => ($("#modale").hidden = true);
    const pr = $("#pp-prec"), sv = $("#pp-suiv");
    if (pr) pr.onclick = () => { n--; dessiner(); };
    if (sv) sv.onclick = () => { n++; dessiner(); };
    const bp = $("#pp-presenter");
    if (bp) bp.onclick = async () => {
      bp.disabled = true;
      const r = await act("passeport/presenter");
      if (!r) { bp.disabled = false; return; }
      await ouvrirPasseport(p.cachets.length);   // le nouveau cachet tombe
    };
    // tampon : choc au moment où le cachet touche la page (synchronisé avec l'animation CSS)
    const tombe = document.querySelector("#modale-boite .pp-tombe");
    if (tombe) {
      setTimeout(() => { ppBruitTampon(); tombe.closest(".pp-page")?.classList.add("pp-choc"); }, 380);
      if (document.querySelector("#modale-boite .pp-tombe2")) setTimeout(ppBruitTampon, 1030);
    }
  };
  dessiner();
}
