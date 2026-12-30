"use strict";
// Services des terrains : icônes monochromes communes (carte, liste des escales, légende) et fiche de survol unique.
// Sur la carte, l'étiquette ne montre que les alertes à anticiper ; le détail est dans la fiche, la même partout :
// tout élément portant data-terrain="ICAO" l'ouvre au survol.

const ICONES_SVC = {
  carburant: '<path d="M5 20V5.5A1.5 1.5 0 0 1 6.5 4h6A1.5 1.5 0 0 1 14 5.5V20M3.5 20h12M7.5 8.5h4M14 9.5h2a2 2 0 0 1 2 2v4.5a1.5 1.5 0 0 0 3 0V8.5l-3-3"/>',
  liquide: '<rect x="2.5" y="6.5" width="19" height="11" rx="2"/><circle cx="12" cy="12" r="2.6"/><path d="M6 9.5v.01M18 14.5v.01"/>',
  carte: '<rect x="2.5" y="5.5" width="19" height="13" rx="2"/><path d="M2.5 10h19M6.5 14.5h4"/>',
  distributeur: '<rect x="3.5" y="3.5" width="17" height="9" rx="1.5"/><path d="M6.5 12.5v8h11v-8M10 16.5h4M7.5 7h9"/>',
  douane: '<rect x="5" y="3" width="14" height="18" rx="2"/><circle cx="12" cy="10" r="3"/><path d="M9 16.5h6"/>',
  logement: '<path d="M3 18.5V6.5M3 13.5h18v5M21 18.5v-2M7 12a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM11 13.5V9.5h7a3 3 0 0 1 3 3v1"/>',
  tente: '<path d="M2.5 20 12 4l9.5 16zM12 4v16M8.5 20 12 13.5 15.5 20"/>',
  atelier: '<path d="M14.6 6.4a4 4 0 0 0-5.3 5.3L4 17l3 3 5.3-5.3a4 4 0 0 0 5.3-5.3l-2.3 2.3-2.6-.7-.7-2.6z"/>',
  ifr: '<path d="M12 21v-8.5M8.5 21h7M5.6 8.4a9 9 0 0 1 12.8 0M8.4 11.2a5 5 0 0 1 7.2 0"/><circle cx="12" cy="13.5" r="1.2"/>',
  piste: '<path d="M8 21 10 3h4l2 18M12 6v2.5M12 11v2.5M12 16v2.5"/>',
  feux: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',
  tour: '<path d="M9 21l1-10h4l1 10M8 11h8l-1-4H9zM12 7V3M10 21h4"/>',
  meteo: '<path d="M7 18a4 4 0 0 1-.6-8A6 6 0 0 1 18 9a4.5 4.5 0 0 1-.5 9z"/>',
};
/** Icône : etat = "ok" | "non" (absent, barré) | "alerte" | "danger" | "" ; taille en px. */
function iconeSvc(nom, etat = "", titre = "", taille = 14) {
  const barre = etat === "non" || etat === "danger-barre" ? '<path class="barre" d="M4 4l16 16"/>' : "";
  return `<svg class="ico-svc ${etat}" viewBox="0 0 24 24" width="${taille}" height="${taille}" aria-hidden="true">${titre ? `<title>${esc(titre)}</title>` : ""}${ICONES_SVC[nom] || ""}${barre}</svg>`;
}

/** Alertes à anticiper d'un terrain (étiquettes de la carte, pastilles de la liste) : [{icone, etat, texte}]. */
function alertesTerrain(icao) {
  const s = servicesTerrain(icao); if (!s) return [];
  const a = [];
  if (!s.carburant) a.push({ icone: "carburant", etat: "danger-barre", texte: s.carburant_raison || tr("services.sans_carburant") });
  if (s.liquide) a.push({ icone: "liquide", etat: s.liquide.suffisant ? "alerte" : "danger", texte: tr("services.liquide", { devise: s.devise, besoin: s.liquide.texte, en_poche: s.liquide.en_poche }) });
  if (!s.logement) a.push({ icone: "tente", etat: "alerte", texte: tr("services.sans_logement") });
  return a;
}
const iconesAlertes = (icao) => alertesTerrain(icao).map((x) => iconeSvc(x.icone, x.etat)).join("");

/** Fiche complète d'un terrain : services disponibles (vert) ou absents (gris barré), puis les compléments. */
function ficheTerrain(icao) {
  const s = servicesTerrain(icao); let extra = S.extrasTerrain?.[icao] || "";
  if (typeof extra === "function") extra = extra();
  const etape = (S.route?.etapes || []).find((e) => e.icao === icao);
  const nom = s?.nom || etape?.nom || "";
  const cat = s?.categorie ? { international: tr("categorie.international"), regional: tr("categorie.regional"), leger: tr("categorie.leger"), brousse: tr("categorie.brousse"), fixe: tr("categorie.fixe") }[s.categorie] : "";
  const tete = `<div class="ft-tete"><b>${esc(icao)}</b> ${esc(nom)}${s?.pays_nom || cat ? `<span>${esc([cat, s?.pays_nom].filter(Boolean).join(" · "))}</span>` : ""}</div>`;
  if (!s) return tete + (extra ? `<div class="ft-extra">${extra}</div>` : "");
  // disponible : vert ; absent : gris barré ; contrainte (liquide, piste sommaire, pas d'hébergement) : orange, non barré
  const item = (ic, ok, texte, etat) => `<div class="ft-i ${etat === "alerte" ? "alerte" : ok ? "ok" : "non"}">${iconeSvc(ic, etat || (ok ? "ok" : "non"))}<span>${texte}</span></div>`;
  const at = { complet: tr("services.atelier_complet"), basique: tr("services.atelier_basique") }[s.atelier] || tr("services.atelier_aucun");
  const grille = [
    item("piste", true, tr(s.dur ? "services.dur" : "services.sommaire"), s.dur ? "ok" : "alerte"),
    item("carburant", s.carburant, s.carburant ? tr("services.carburant") : esc(s.carburant_raison || tr("services.sans_carburant")), s.carburant ? "ok" : "danger-barre"),
    item(s.liquide ? "liquide" : "carte", !s.liquide, s.liquide ? tr("services.liquide_court") : tr("services.carte"), s.liquide ? "alerte" : "ok"),
    item("distributeur", s.distributeur, tr(s.distributeur ? "services.distributeur" : "services.sans_distributeur")),
    item("douane", s.douane, tr(s.douane ? "services.douane" : "services.sans_douane")),
    item(s.logement ? "logement" : "tente", s.logement, tr(s.logement ? "services.logement" : "services.sans_logement_court"), s.logement ? "ok" : "alerte"),
    item("atelier", s.atelier !== "aucun", at),
    item("ifr", !!s.ifr, s.ifr ? tr("services.ifr", { type: s.ifr }) : tr("services.sans_ifr")),
    item("feux", !!s.feux, s.feux ? tr("services.feux") : tr("services.sans_feux"), s.feux ? "ok" : "alerte"),
    s.tour ? item("tour", true, tr("services.tour")) : "",
    s.meteo ? item("meteo", true, tr("services.meteo")) : "",
  ].join("");
  const lignes = [];
  if (s.fixe) lignes.push(`<div class="ft-l fort">★ ${tr("services.fixe")}</div>`);
  // escale : objectif et rendez-vous qui l'attendent (ceux d'une étape fixe sont déjà dans son bloc d'étape)
  const seg = S.snap?.campagne?.segment;
  if (seg && !s.fixe) {
    const o = seg.choix ? seg : seg.options?.find((x) => x.id === (S.survol || S.selItin));
    const obj = typeof marqueObjectif === "function" ? marqueObjectif(o?.objectif, icao) : "";
    if (obj) lignes.push(`<div class="ft-l ft-obj">${obj}</div>`);
    const rdv = typeof rdvCarte === "function" ? (seg.choix ? rdvIci(icao) : rdvCarte(icao, o)) : [];
    rdv.forEach((r) => lignes.push(`<div class="ft-l ft-rdv">📅 ${esc(r.titre)} le ${jjmm(r.date)}</div>`));
  }
  if (s.liquide) lignes.push(`<div class="ft-l ${s.liquide.suffisant ? "" : "alerte"}">${iconeSvc("liquide", s.liquide.suffisant ? "alerte" : "danger")} ${esc(tr("services.liquide_detail", { devise: s.devise, besoin: s.liquide.texte, en_poche: s.liquide.en_poche }))}</div>`);
  if (!s.logement) lignes.push(`<div class="ft-l">${iconeSvc("tente", "alerte")} ${s.village ? esc(tr("services.village", { nom: s.village.nom, km: String(s.village.km).replace(".", ","), auberge: s.village.auberge ? tr("services.auberge") : "" })) : esc(tr("services.sans_village"))}</div>`);
  return tete + (lignes.length ? `<div class="ft-lignes">${lignes.join("")}</div>` : "") + `<div class="ft-grille">${grille}</div>` + (extra ? `<div class="ft-extra">${extra}</div>` : "");
}

// ---------- fiche de survol : un seul composant pour la carte et les listes
(function () {
  const fiche = document.createElement("div"); fiche.id = "fiche-terrain"; fiche.hidden = true; document.body.appendChild(fiche);
  let cible = null;
  const placerFiche = (el, ev) => {
    let r = el.getBoundingClientRect(); const w = fiche.offsetWidth, h = fiche.offsetHeight;
    // v0.10 : ligne large (liste d'escales) — la fiche s'ancre au nom du terrain (ou au pointeur), pas au bout de la ligne
    if (r.width > 260) {
      const nom = el.querySelector(".icao") || el.querySelector("b");
      let rn = null;
      if (nom) {   // code et nom du terrain (« CYIF — Saint-Augustin ») : on se place juste après le texte
        const rg = document.createRange(); rg.setStartBefore(nom);
        const suite = nom.nextSibling; if (suite && suite.nodeType === 3) rg.setEndAfter(suite); else rg.setEndAfter(nom);
        rn = rg.getBoundingClientRect();
      }
      r = rn && rn.width ? { left: rn.left, right: rn.right, top: r.top } : { left: ev.clientX - 4, right: ev.clientX + 12, top: r.top };
    }
    let x = r.right + 10, y = r.top - 8;
    if (x + w > innerWidth - 8) x = Math.max(8, r.left - w - 10);
    if (y + h > innerHeight - 8) y = Math.max(8, innerHeight - h - 8);
    fiche.style.left = x + "px"; fiche.style.top = y + "px";
  };
  document.addEventListener("mouseover", (e) => {
    const el = e.target.closest?.("[data-terrain]"); if (!el || el === cible) return;
    cible = el; fiche.innerHTML = ficheTerrain(el.dataset.terrain); fiche.hidden = false; placerFiche(el, e);
  });
  document.addEventListener("mouseout", (e) => {
    if (!cible) return;
    const vers = e.relatedTarget;
    if (vers && cible.contains(vers)) return;
    if (e.target.closest?.("[data-terrain]") !== cible) return;
    cible = null; fiche.hidden = true;
  });
  // la carte bouge ou se redessine : la fiche n'a plus d'ancre
  document.addEventListener("wheel", () => { cible = null; fiche.hidden = true; }, { passive: true });
})();

// ---------- légende de la carte
function legendeCarteHtml() {
  const l = (ic, etat, txt) => `<div class="lg-l">${iconeSvc(ic, etat, "", 15)}<span>${txt}</span></div>`;
  return `<b>${tr("legende.titre")}</b><div class="lg-note">${tr("legende.note")}</div>
    ${l("carburant", "danger-barre", tr("services.sans_carburant"))}${l("liquide", "alerte", tr("services.liquide_court"))}${l("liquide", "danger", tr("legende.liquide_manque"))}
    ${l("tente", "alerte", tr("services.sans_logement_court"))}${l("douane", "danger-barre", tr("legende.sans_douane"))}
    <div class="lg-sep"></div><div class="lg-note">${tr("legende.fiche")}</div>
    ${l("piste", "ok", tr("services.dur"))}${l("carburant", "ok", tr("services.carburant"))}${l("carte", "ok", tr("services.carte"))}${l("distributeur", "ok", tr("services.distributeur"))}
    ${l("douane", "ok", tr("services.douane"))}${l("logement", "ok", tr("services.logement"))}${l("atelier", "ok", tr("legende.atelier"))}${l("ifr", "ok", tr("legende.ifr"))}
    ${l("feux", "ok", tr("services.feux"))}${l("tour", "ok", tr("services.tour"))}${l("meteo", "ok", tr("services.meteo"))}
    <div class="lg-sep"></div>${["📅 " + tr("legende.rdv"), "🎯 " + tr("legende.objectif"), "📄 " + tr("legende.permis"), `<span class="badge-prime lg-badge">€</span> ` + tr("legende.prime")].map((x) => `<div class="lg-l"><span>${x}</span></div>`).join("")}`;
}
