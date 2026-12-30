"use strict";
// Rendu principal : navigation entre onglets, rafraîchissement selon les signatures.
// =================================================================== rendu principal
function allerOnglet(o) {
  o = ONGLETS_ALIAS[o] || o;
  if (o !== S.onglet) { sonUI("onglet"); S.phaseDeplie = false; }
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
  const sel = S.onglet;
  $("#onglets").innerHTML = ongletsListe().map(([k, l]) => `<button data-o="${k}" class="${actif && k === sel ? "actif" : ""}" style="--dom:var(--${k})"${actif ? "" : " disabled"}><i>${ICONES[k]}</i>${l}</button>`).join("");
  $("#onglets").hidden = false;   // v0.10 : grisés pendant la conception du tour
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
// pastille sur l'icône Bureau : points à anticiper (permis à demander, liquide à prévoir)
function majPastilleBureau(c) {
  const a = c?.anticipation || [];
  majPastille("affaires", a.length, !a.some((x) => x.niveau === "tard"));
  majPastille("sponsors", (c?.courriers || []).filter((l) => !l.lu).length, true);
  majPastilleAvion(c);
}
function majPastilleReseau(c) {
  majPastilleBureau(c);
  const b = document.querySelector('#onglets [data-o="reseau"] i'); if (!b) return;
  const n = nbNonLusReseau(c); let p = b.querySelector(".pastille-onglet");
  if (!n) { p?.remove(); return; }
  if (!p) { p = document.createElement("span"); p.className = "pastille-onglet"; b.appendChild(p); }
  const txt = n > 99 ? "99+" : String(n);
  if (p.textContent !== txt) { if (n > (parseInt(p.textContent) || 0)) sonUI("notif"); p.textContent = txt; p.classList.remove("pop"); void p.offsetWidth; p.classList.add("pop"); }
}
let enLancement = false;
function sigOnglet(c) {
  const base = [S.onglet, S.onglet === "reseau" ? c.horloge_utc.slice(0, 13) : c.horloge_utc, c.phase, c.tresorerie, S.selItin, S.destChoisie, S.captureSel, !!S.apercuPub, S.sponsorise, S.filtre, S.nuits, !!S.cal, S.attente, c.journal.length, c.notifications.length];
  const parTab = {
    itineraire: () => JSON.stringify([c.carburant_escales, c.segment?.choix, c.objectif_progres, c.engagements, c.segment?.suivi, c.segment?.objectif?.statut, c.segment?.objectif?.archive, c.rdv_options, S.objDeplie, c.mecanique.equipement, c.bureau.permis.map((p) => p.etat)]),
    // usure et carburant arrondis : l'onglet ne se reconstruit que pour un changement visible (1 % d'usure, 1 L)
    avion: () => JSON.stringify([[...S.usureMasques].join(), c.flotte, c.avion_id, { ...c.mecanique, usure_taux: c.mecanique.usure_taux?.length, huile_l: Math.round(c.mecanique.huile_l * 10),
      systemes: c.mecanique.systemes.map((s) => [s.id, Math.round(((s.suivi || s.estimation || {}).val ?? -1) * 10), s.estimation?.exact, !!s.panne]) },
      c.carburant_l, c.carburant_live_l && Object.values(c.carburant_live_l).map(Math.round), c.unite_carburant, c.avion.reservoirs.map((r) => tendCarburant(c, r.id)?.niveau)]),
    pilote: () => JSON.stringify([JSON.stringify(c.pilote, (k, v) => (typeof v === "number" ? Math.round(v * 10) / 10 : v)), Object.entries(c.tendances_pilote || {}).map(([k, t]) => k + t.sens + t.niveau + t.causes.join())]),
    sponsors: () => JSON.stringify([c.engagements, c.sponsor, c.renegociation, c.partenaires, c.offres_partenaires, c.offres_sponsors, c.jauges.serieux, (c.courriers || []).map((l) => l.id + l.lu), Object.keys(S.spImgs)]),
    bureau: () => JSON.stringify([c.bureau, c.liquide]),
    affaires: () => JSON.stringify([c.bureau, c.liquide, c.anticipation]),
    reseau: () => JSON.stringify([S.ig?.page, c.social.profil, c.pilote_nom, c.pseudo, c.social.followers, c.social.captures.length, c.social.posts.map((p) => p.likes), c.stars]),
    calendrier: () => JSON.stringify([S.cal?.aujourdhui, S.cal?.retard]),
    journal: () => JSON.stringify([c.legs.length, c.comptes.length, c.records]),
    carnet: () => JSON.stringify([c.legs.length, c.comptes.length, c.records]),
  };
  return base.join("|") + (parTab[S.onglet]?.() || "");
}
async function rendreTout(force) {
  const snap = S.snap; const c = snap?.campagne; const tel = snap?.tel;
  // v0.10 : aucun tour en cours (jamais lancé, abandonné, bouclé…) → la page d'accueil est toujours l'introduction et le choix du tour
  if (c && c.statut !== "en_cours" && !S.forceNouvelle) {
    S.forceNouvelle = true;
    const ordre = ["decouverte", "standard", "expedition", "pionnier"];
    if (c.statut === "bouclée" && !rendreTout.diffMontee) { rendreTout.diffMontee = true; S.lanc.diff = ordre[Math.min(3, ordre.indexOf(c.difficulte) + 1)]; }
    Object.assign(S.lanc, { etape: 0, apercu: null, boucle: null, sponsor: null }); S.sigContenu = "";
  }
  if (typeof majDisposition === "function") majDisposition();   // v0.9 : carte grande, mini ou cachée selon la situation
  const lancement = !c || (c.statut !== "en_cours" && S.forceNouvelle);
  if (!lancement || S.lanc.etape !== 0) retirerDemarrage();   // l'introduction retire le voile elle-même, au début de son animation
  if (lancement) {
    if (!enLancement) {
      enLancement = true; rendreOnglets(false); $("#phase").innerHTML = ""; $("#vue-carte").hidden = true;
      ["options", "choisi", "pos", "avion"].forEach((k) => C[k].clearLayers()); marqAvion = null; S.sigPhase = "";
      $("#carte").hidden = false; $("#calendrier").hidden = true; majAideCarte();
    }
    const sig = "lanc" + S.lanc.etape + S.lanc.mode + S.lanc.continent + S.lanc.diff + !!snap?.sim?.connecte + (snap?.sim?.avion || "") + !!S.lanc.apercu + S.lanc.calcul + S.lanc.sponsor + S.lanc.exclus.join() + (S.lanc.annuler?.length || 0);
    if (!force && S.sigContenu === sig) return;
    S.sigContenu = sig;
    const box = $("#contenu"); box.className = "lancement"; box.innerHTML = await vueLancement(); brancherLancement();
    if (S.lanc.etape >= 1 && (S.lanc.mode !== "continent" || S.lanc.continent) && !S.lanc.apercu && !S.lanc.calcul && !nouveauTour.enCours) { nouveauTour.enCours = true; nouveauTour(true).finally(() => (nouveauTour.enCours = false)); }
    return;
  }
  if (enLancement) { enLancement = false; rendreOnglets(true); $("#contenu").className = ""; C.edition.clearLayers(); majAideCarte(); $("#vue-carte").hidden = S.onglet === "calendrier"; }
  let sigP, htmlP;
  const sigMeteo = JSON.stringify([Object.entries(S.meteo).map(([k, v]) => k + v.t), c.nogo, c.nogo_du_jour]);
  if (c.statut !== "en_cours") { sigP = "fin" + c.statut; htmlP = phaseFin(c); }
  else if (c.phase === "sol") { sigP = JSON.stringify(["sol", c.objectif_progres, sigMeteo, S.plein, S.destChoisie, c.position.icao, c.segment?.choix, S.dest.length, c.carburant_total_l, c.unite_carburant, c.unite_masse, Math.round(c.pilote.fatigue), c.moteur_hors_rituel, c.apte, c.blocage, c.controle_passeport, c.liquide, c.carburant_escales, c.anticipation, !!c.objectif_differe, S.meteoLive, S.voyant, c.bureau?.permis?.map((p) => p.etat), c.pilote.maladie, c.pilote.alimentation > 20, c.mecanique.pannes.length, c.blocage]); htmlP = phaseSol(c); }
  else if (c.phase === "rituel") { sigP = "rituel" + sigMeteo + c.unite_carburant + JSON.stringify(c.controles) + c.rituel?.pret + c.rituel?.meteo_live + !!S.checksOuverts; htmlP = phaseRituel(c); }
  else { sigP = "vol" + !!c.leg.pause + (c.leg.couve ? c.leg.couve.texte : "") + Math.ceil(c.leg.surregime_run || 0) + JSON.stringify(c.objectif_progres) + JSON.stringify(c.leg.meteo_causes || []) + JSON.stringify(c.tendances_pilote || {}) + JSON.stringify(c.leg.abus || []).replace(/\d+/g, "") + sigMeteo + Math.round(c.leg.secondes_sim / 2) + (tel ? Math.round(tel.alt_ft / 50) + "|" + Math.round((tel.hauteur_sol_ft || 0) / 50) + "|" + Math.round(tel.vs_kt / 2) : "") + c.leg.atterrissages.length + c.mecanique.pannes.length; htmlP = phaseVol(c, tel); }
  // v0.10 : hors Route, l'état au sol tient sur une ligne (dépliable)
  const compact = typeof phaseEnCompact === "function" && phaseEnCompact(c);
  if (compact) { sigP = "compact|" + S.onglet + "|" + sigP; htmlP = phaseCompacte(c); }
  else if (S.phaseDeplie && c.statut === "en_cours" && (c.phase === "sol" || c.phase === "rituel") && S.onglet !== "itineraire") {
    sigP = "deplie|" + sigP; htmlP = `<button class="pc-replier" id="f-replier" title="Réduire l'état en une ligne">Réduire ▴</button>` + htmlP;
  }
  $("#phase").classList.toggle("compacte", !!compact);
  $("#phase").hidden = S.onglet === "calendrier";   // v0.10 : le calendrier n'a pas besoin de l'état du vol
  if (force || (sigP !== S.sigPhase && !S.pauseEnCours)) {   // pas pendant l'animation de pause
    const garde = $("#f-dest")?.value;
    S.sigPhase = sigP; $("#phase").innerHTML = htmlP; brancherPhase(); brancherPanneau(); if (typeof brancherCompacte === "function") brancherCompacte();
    const etatP = c.statut !== "en_cours" ? "fin" : c.phase === "sol" ? "sol" : c.phase === "rituel" ? "rituel" : "vol";
    if (S.etatSon && S.etatSon !== etatP) sonUI("phase");   // préparation, décollage, arrivée, fin du tour
    S.etatSon = etatP;
    fondPhase(etatP);
    if (garde && $("#f-dest")) $("#f-dest").value = garde;
  }
  const tabs = { itineraire: tabItineraire, avion: tabAvion, pilote: tabPilote, affaires: tabAffaires, sponsors: tabSponsors, bureau: tabAffaires, reseau: tabReseau, calendrier: tabCalendrier, carnet: tabCarnet, journal: tabCarnet };
  igSuivre(c);
  majPastilleReseau(c);
  const sigC = sigOnglet(c);
  if (force || sigC !== S.sigContenu) {
    const box = $("#contenu"); const st = box.scrollTop; const stIg = box.querySelector(".ig-corps")?.scrollTop || 0;
    box.classList.toggle("plein", S.onglet === "reseau");
    const focus = document.activeElement?.id;
    if (focus && (["f-legende", "f-plein", "f-pret", "f-dossier", "f-masse-pilote", "f-dd-icao"].includes(focus) || focus.startsWith("ige-")) && !force) return;
    if (box.querySelector(".ig-voile") && !force) return;
    if (S.pauseEnCours && !force) return;   // animation de pause ou de repos en cours dans l'onglet
    if (S.inspection && !force) return;   // animation d'inspection en cours   // feuille d'actions ouverte : ne pas la détruire
    S.sigContenu = sigC;
    const htmlC = tabs[S.onglet](c);
    box.innerHTML = typeof PAGES10 !== "undefined" && PAGES10.has(S.onglet) ? composerPage(htmlC, S.onglet) : htmlC;   // v0.10 : mise en page par onglet
    brancherContenu();
    // afficheur à palettes : rejoué à chaque ouverture de l'onglet Route et quand une valeur change (état du vol…), pas aux autres mises à jour
    // ouverture de l'onglet Route (ou autre segment) : tout le tableau bascule ; ensuite seules les palettes changées
    const cleFids = S.onglet + "|" + (c.segment?.index ?? "");
    if (S.onglet === "itineraire" && S.fidsCle !== cleFids) S.fidsRangs = null;
    box.querySelectorAll(".fids-tab").forEach(fidsComposer);   // composé avant de rétablir le défilement (hauteur finale)

    box.scrollTop = st;
    if (S.onglet === "itineraire") fidsAnimer(box, S.fidsCle === cleFids);
    S.fidsCle = cleFids;
    const ci = box.querySelector(".ig-corps"); if (ci) ci.scrollTop = stIg;
  }
}

// =================================================================== v0.8 : photo de fond du panneau selon l'état
// Image servie par /api/fond/<etat> (photo d'exemple ou image déposée dans web/fonds). Posée seulement une fois chargée :
// hors ligne ou en cas d'échec, le panneau reste uni. Apparition en fondu à chaque changement d'état.
S.fonds = {};   // etat -> "ok" | "ko" | "charge"
function fondPhase(etat) {
  const ph = $("#phase");
  if (ph.dataset.fond === etat) return;
  ph.dataset.fond = etat;
  const poser = () => {
    if (ph.dataset.fond !== etat) return;
    ph.style.setProperty("--fond-img", S.fonds[etat] === "ok" ? `url("/api/fond/${etat}?v=2")` : "none");
    ph.classList.remove("fond-fondu"); void ph.offsetWidth; ph.classList.add("fond-fondu");
    // la classe ne reste que le temps des animations : les re-rendus suivants du même état ne doivent pas rejouer l'entrée
    clearTimeout(fondPhase.t); fondPhase.t = setTimeout(() => ph.classList.remove("fond-fondu"), 1000);
  };
  if (S.fonds[etat] === "ok" || S.fonds[etat] === "ko") return poser();
  if (S.fonds[etat] === "charge") return;
  S.fonds[etat] = "charge";
  const img = new Image();
  img.onload = () => { S.fonds[etat] = "ok"; poser(); };
  img.onerror = () => { S.fonds[etat] = "ko"; poser(); };
  img.src = `/api/fond/${etat}?v=2`;
}
