"use strict";
// v0.10 : pages de gestion repensées.
// 1. Barre d'état compacte : hors de l'onglet Route, l'état au sol (ou la préparation du vol) tient sur une ligne ;
//    « Détails » la déplie. Le vol garde son panneau complet.
// 2. Pages en deux colonnes : les sections deviennent des panneaux posés côte à côte (jamais étirés sur toute la largeur).
S.phaseDeplie = false;
const PAGES10 = new Set(["itineraire", "avion", "pilote", "affaires", "bureau", "carnet", "journal"]);

function phaseCompacte(c) {
  const seg = c.segment; const pe = c.prochaine_escale;
  const dest = seg?.choix ? S.destChoisie || pe?.icao : null;
  const e = estimLeg(c);
  const route = c.phase === "rituel"
    ? `<b>${esc(c.position.icao)}</b><span class="pc-fl">→</span><b>${esc(c.rituel?.destination || "—")}</b>`
    : `<b>${esc(c.position.icao)}</b>${dest ? `<span class="pc-fl">→</span><b>${esc(dest)}</b>` : ""}`;
  const info = e && (dest || c.phase === "rituel") ? `<span class="pc-info">${n0(e.d)} NM · ${hm(e.h)}</span>` : "";
  let milieu = "", action = "";
  if (c.phase === "rituel") {
    const reste = c.controles.filter((x) => !x.ok).length;
    milieu = `<span class="pc-etat ${c.rituel?.pret ? "ok" : ""}">${c.rituel?.pret ? "Prêt : le leg commence au démarrage du moteur" : `Préparation du vol : ${reste} contrôle${reste > 1 ? "s" : ""} à régler`}</span>`;
  } else if (!seg) {
    milieu = `<span class="pc-etat">${tr("panneau.fin_trace")}</span>`;
  } else if (!seg.choix) {
    milieu = `<span class="pc-etat">Itinéraire du segment ${seg.index} à choisir</span>`;
    action = `<button class="primaire" data-onglet-go="itineraire">${tr("panneau.choisir")}</button>`;
  } else {
    const vs = voyantsSol(c, dest);
    milieu = `<span class="pc-voyants">${vs.map((v) => `<span class="pc-v ${v.etat}" title="${esc(v.nom + " : " + v.sous)}"><i></i>${esc(v.nom)}</span>`).join("")}</span>`;
    const v = verdictVol(c, dest); const bloque = vs.some((x) => x.etat === "rouge");
    action = `<button class="primaire" id="f-rituel" ${c.apte && v.ok ? "" : "disabled"} title="${esc(tr("panneau.preparer_aide"))}">${tr("panneau.preparer")}</button>`;
    if (bloque || !c.apte || !v.ok) action += "";
  }
  const nT = c.phase === "sol" ? tachesSol(c, dest).length : 0;
  return `<div class="phase-compacte">
    <span class="pc-pastille ${c.phase}"></span>
    <span class="pc-route">${route}${info}</span>
    ${milieu}
    <span class="pc-droite">${nT ? `<button class="pc-taches" id="f-deplier" title="Voir les points à traiter">À traiter <span>${nT}</span></button>` : ""}
      ${action}<button class="pc-plus" id="f-deplier2" title="Afficher l'état complet">Détails ▾</button></span></div>`;
}
function brancherCompacte() {
  const ouvrir = () => { S.phaseDeplie = true; S.sigPhase = ""; rendreTout(true); };
  on("#f-deplier", ouvrir); on("#f-deplier2", ouvrir);
  on("#f-replier", () => { S.phaseDeplie = false; S.sigPhase = ""; rendreTout(true); });
}
/** La barre compacte s'applique-t-elle ? Hors Route, au sol ou en préparation, si l'état n'a pas été déplié. */
function phaseEnCompact(c) {
  return c.statut === "en_cours" && (c.phase === "sol" || c.phase === "rituel") && S.onglet !== "itineraire" && !S.phaseDeplie;
}

// --------------------------------------------------------------------------- composition des pages
// En-tête de l'onglet en pleine largeur, puis les sections réparties sur deux colonnes indépendantes
// (chaque colonne s'empile à son rythme : pas de trous quand une section est plus haute que sa voisine).
const COLONNES10 = { itineraire: { g: ["suivi-seg"], d: ["segs-prec"] } };   // les autres pages : une colonne

/** Jauge d'en-tête (même esprit que le sérieux de la page Sponsors) : libellé, grand chiffre, rail fin. */
function jaugeTete({ label, txt, pct, coul, aide }) {
  return `<div class="j10" style="--j:${coul}" ${aide ? `title="${esc(aide)}"` : ""}><span>${label}</span><b>${txt}</b>
    ${pct != null ? `<span class="j10-rail"><i style="width:${Math.max(0, Math.min(100, pct))}%"></i></span>` : ""}</div>`;
}
const JAUGES10 = {
  pilote: (c) => {
    const f = c.pilote.fatigue, sf = c.seuils_fatigue || { alerte: 70, interdit: 90 };
    const coul = f >= sf.interdit ? "var(--danger)" : f >= sf.alerte ? "var(--alerte)" : "var(--pilote)";
    return jaugeTete({ label: "Fatigue", txt: Math.round(f), pct: f, coul, aide: `Alerte à ${sf.alerte}, vol interdit à ${sf.interdit}. Le repos et les nuits la font baisser.` });
  },
  avion: (c) => {
    const cap = (c.avion?.reservoirs || []).reduce((t, r) => t + (r.capacite_l || 0), 0) || 1;
    const l = c.carburant_total_l || 0;
    return jaugeTete({ label: "Carburant à bord", txt: vol(l), pct: (100 * l) / cap, coul: "var(--avion)", aide: `Portée ${n0(c.portee_nm)} NM sur ${n0(c.portee_pleine_nm)} NM pleins faits.` });
  },
  affaires: (c) => jaugeTete({ label: "Trésorerie", txt: eur(c.tresorerie), coul: c.tresorerie < 0 ? "var(--danger)" : "var(--bureau)", aide: "Solde du compte du tour. Sous le plafond de découvert, la faillite menace." }),
};
JAUGES10.bureau = JAUGES10.affaires;
const TITRES10 = { affaires: "Bureau", bureau: "Bureau" };

function composerPage(html, onglet) {
  const c = S.snap?.campagne;
  const tmp = document.createElement("div"); tmp.innerHTML = html;
  let enfants = [...tmp.children];
  // en-tête : titre de l'onglet (et sous-titre) à gauche, jauge à droite
  const nTete = enfants.findIndex((e) => !e.matches(".titre-dom, .sous, .tete-pilote"));
  let tete = enfants.slice(0, nTete < 0 ? enfants.length : nTete);
  enfants = enfants.slice(tete.length);
  const jauge = JAUGES10[onglet] && c ? JAUGES10[onglet](c) : "";
  let teteHtml = tete.map((e) => e.outerHTML).join("");
  if (!tete.length && TITRES10[onglet]) teteHtml = `<div class="titre-dom" style="--dom:var(--bureau)">${TITRES10[onglet]}</div>`;
  if (jauge || teteHtml) teteHtml = `<header class="p10-tete"><div class="p10-tete-g">${teteHtml}</div>${jauge}</header>`;
  const conf = COLONNES10[onglet];
  const iSec = enfants.findIndex((e) => e.matches("details.sec"));
  if (!conf || iSec < 0) return `<div class="page10 page10-${onglet}">${teteHtml}${enfants.map((e) => e.outerHTML).join("")}</div>`;
  const avant = enfants.slice(0, iSec), reste = enfants.slice(iSec);
  const g = document.createElement("div"), d = document.createElement("div");
  g.className = d.className = "p10-pile";
  let bascule = 0;
  reste.forEach((el) => {
    const id = el.dataset?.sec;
    if (conf.g.includes(id)) g.appendChild(el); else if (conf.d.includes(id)) d.appendChild(el); else (bascule++ % 2 ? d : g).appendChild(el);
  });
  return `<div class="page10 page10-${onglet}">${teteHtml}${avant.map((e) => e.outerHTML).join("")}<div class="p10-grille">${g.outerHTML}${d.outerHTML}</div></div>`;
}
