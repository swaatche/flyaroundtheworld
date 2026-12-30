"use strict";
// Calendrier mensuel, lancement du tour, import d'un avion depuis le simulateur.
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
  cal.echeances.filter((e) => e.type !== "rdv").forEach((e) => add(e.date, { t: "echeance", e }));   // rendez-vous : déjà leurs propres puces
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
      // écart au planning : affiché pour les étapes atteintes et pour l'étape fixe en cours seulement
      // (les suivantes sont décalées d'autant, par simple conséquence)
      const enCours = x.e.index === S.snap?.campagne?.etape_suivante;
      const ec = x.t === "projetee" && !enCours ? "" : x.e.ecart > 0 ? ` <small>+${x.e.ecart} j</small>` : x.e.ecart < 0 ? ` <small>${x.e.ecart} j</small>` : "";
      if (x.t === "depart") return `<div class="puce-cal depart" title="Départ du tour : ${esc(x.e.nom)}">🛫 ${esc(x.e.icao)}</div>`;
      if (x.t === "prevue") return `<div class="puce-cal prevue" title="Date annoncée (planning public) : étape ${x.e.index} ${esc(x.e.nom)}">◇ ${x.e.index} ${esc(x.e.icao)}${badgePrime(x.e.index)}</div>`;
      if (x.t === "reelle") return `<div class="puce-cal reelle" title="Atteinte : ${esc(x.e.nom)}${x.e.ecart ? "" : ", le jour prévu"}">● ${x.e.index} ${esc(x.e.icao)}${ec}</div>`;
      if (x.t === "projetee") return `<div class="puce-cal projetee ${x.e.etat}" title="Arrivée projetée${x.e.ecart ? "" : ", le jour prévu"}">◌ ${x.e.index} ${esc(x.e.icao)}${ec}${sais}${badgePrime(x.e.index)}</div>`;
      return `<div class="puce-cal echeance ${x.e.type}" title="${esc(x.e.titre)}">${x.e.type === "sponsor" ? "⚑ " : ""}${esc(x.e.titre)}</div>`;
    }).join("");
    const per = dansPeriode(iso).map((p) => `<div class="periode" title="${esc(p.texte)}">${esc(p.texte)}</div>`).join("");
    const rdv = (cal.rendezvous || []).filter((r) => r.date === iso).map((r) => `<div class="puce-cal rdv ${r.statut} rdv-${r.type}" title="${esc(r.titre)} à ${esc(r.icao)} (${esc(r.lieu || "")})${r.statut === "honore" ? " — honoré" : r.statut === "manque" ? " — manqué" : r.statut === "excuse" ? " — annulé (météo)" : " — être posé sur place ce jour-là"}${r.bilan ? " : " + esc(r.bilan) : ""}">${r.icone} ${esc(r.icao)}${r.statut === "honore" ? " ✓" : r.statut === "manque" ? " ✗" : ""}</div>`).join("");
    const evt = evts(iso).map((e) => `<div class="evt" title="${esc(e.titre)}${e.icao ? " à " + esc(e.icao) : ""}"><b class="evt-alerte">⚠</b> ${esc(e.titre)}${e.local && e.icao ? ` (${esc(e.icao)})` : ""}</div>`).join("");
    const act = `${legs[iso] ? `<span title="legs volés">✈${legs[iso]}</span>` : ""}${posts[iso] ? `<span title="publications">▣${posts[iso]}</span>` : ""}`;
    cases += `<div class="cal-jour ${d.getMonth() !== m.getMonth() ? "hors" : ""} ${iso < cal.aujourdhui ? "passe" : ""} ${iso === cal.aujourdhui ? "auj" : ""} ${iso === S.calSel ? "sel" : ""}" data-jour="${iso}">
      <div class="num"><span>${d.getDate()}</span><span class="activ">${act}</span></div>${per}${rdv}${evt}${items}</div>`;
  }
  let detail = "";
  if (S.calSel) {
    const it = ev[S.calSel] || []; const lg = cal.legs.filter((l) => l.date === S.calSel);
    detail = `<div class="cal-detail carte"><b>${jjmm(S.calSel)}</b>
      ${it.map((x) => `<div class="note">${x.t === "echeance" ? "⚑ " + esc(x.e.titre) : `${{ depart: "Départ", prevue: "Prévue", reelle: "Atteinte", projetee: "Projetée" }[x.t]} : étape ${x.e.index} ${esc(x.e.icao)} — ${esc(x.e.nom)}`}</div>`).join("")}
      ${(cal.rendezvous || []).filter((r) => r.date === S.calSel).map((r) => `<div class="note">${r.icone} ${esc(r.titre)} à ${esc(r.icao)} — ${r.statut === "honore" ? "honoré" : r.statut === "manque" ? "manqué" : r.statut === "excuse" ? "annulé pour cause de météo, sans conséquence" : "à honorer : être posé sur place ce jour-là"}${r.bilan ? " (" + esc(r.bilan) + ")" : ""}</div>`).join("")}${dansPeriode(S.calSel).map((p) => `<div class="note">⛔ ${esc(p.texte)}</div>`).join("")}${evts(S.calSel).map((e) => `<div class="note">⚠ ${esc(e.titre)} (${esc(e.icao || "")})</div>`).join("")}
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
      <span><span class="puce-cal echeance sponsor">⚑</span> ${tr("cal.leg_sponsor")}</span>
      <span class="leg-encre"><i class="encre-rdv"></i>${tr("cal.leg_rdv")}</span><span class="leg-encre"><i class="encre-partenaire"></i>${tr("cal.leg_partenaire")}</span>
      <span class="leg-encre"><i class="encre-permis"></i>${tr("cal.leg_permis")}</span><span class="leg-encre"><i class="encre-star"></i>${tr("cal.leg_star")}</span>
      <span class="leg-encre"><i class="encre-objectif"></i>${tr("cal.leg_objectif")}</span><span class="leg-encre"><i class="encre-evt"></i>⚠ ${tr("cal.leg_evt")}</span>
      <span class="leg-encre"><i class="encre-periode"></i>${tr("cal.leg_periode")}</span><span>✈ legs · ▣ publications</span>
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
// v0.10 : introduction (logo, titre) puis choix du tour : tour du monde ou tour d'un continent
const AVION_LOGO = '<svg viewBox="0 0 24 24"><path d="M21 15.5v-2l-8-5V3.5a1.5 1.5 0 0 0-3 0V8.5l-8 5v2l8-2.5V18l-2 1.5V21l3.5-1 3.5 1v-1.5L13 18v-5z"/></svg>';
function vueIntro() {
  return `<div id="intro10"><div class="i10-voile"></div><div class="i10-centre">
    <div class="i10-logo" aria-hidden="true"><span class="i10-globe"></span><span class="i10-orbite"><span class="i10-avion">${AVION_LOGO}</span></span></div>
    <h1 class="i10-titre">Fly around the world</h1>
    <p class="i10-sous">Escale après escale, autour du globe.</p>
    <div class="i10-choix">
      <button data-mode="monde"><b>Tour du monde</b><small>Boucler le globe vers l'ouest, d'étape fixe en étape fixe</small></button>
      <button data-mode="continent"><b>Découvrir un continent</b><small>Une boucle autour du continent de ton choix</small></button>
    </div></div></div>`;
}
/** Points à traiter du tracé : bloquants d'abord, chaque point lié à son étape (clic : mise en valeur sur la carte). */
function listeValidations(ap) {
  const ordre = { bloquant: 0, alerte: 1, info: 2 };
  // les « info » (variantes courte autonomie) ne demandent rien : elles sont déjà appliquées → encart à part (ajustementsTrace)
  const vs = ap.route.validations.filter((v) => v.niveau !== "info").sort((a, b) => (ordre[a.niveau] ?? 3) - (ordre[b.niveau] ?? 3));
  if (!vs.length) return '<div class="v10-ok">✓ Aucun point à traiter : le tracé est faisable.</div>';
  const nb = (n) => vs.filter((v) => v.niveau === n).length;
  const ico = { bloquant: "⛔", alerte: "⚠", info: "ℹ" };
  return `<div class="v10-tete">${nb("bloquant") ? `<span class="v10-compte bloquant">${nb("bloquant")} bloquant${nb("bloquant") > 1 ? "s" : ""}</span>` : ""}${nb("alerte") ? `<span class="v10-compte alerte">${nb("alerte")} à surveiller</span>` : ""}</div>
    <div class="v10-liste">${vs.map((v) => `<${v.etape != null ? `button data-voir-etape="${v.etape}" title="Voir sur la carte"` : "div"} class="v10-point ${v.niveau}">
      <span class="v10-ico">${ico[v.niveau] || "•"}</span>${v.etape != null ? `<span class="v10-etape">Étape ${v.etape}</span>` : ""}<span class="v10-txt">${esc(v.texte)}</span>${v.etape != null ? '<span class="v10-voir">Voir ›</span>' : ""}</${v.etape != null ? "button" : "div"}>`).join("")}</div>`;
}
/** Ajustements déjà appliqués au tracé (variantes courte autonomie) : simple information, aucune action. */
function ajustementsTrace(ap) {
  const inf = ap.route.validations.filter((v) => v.niveau === "info");
  if (!inf.length) return "";
  const txt = (t) => esc(t.replace(/^Variante courte autonomie\s*:\s*/, ""));
  return `<div class="ajust10"><div class="ajust10-titre">✓ Ajustements appliqués pour ton autonomie</div>
    <ul>${inf.map((v) => `<li>${txt(v.texte)}</li>`).join("")}</ul></div>`;
}
async function vueLancement() {
  const L_ = S.lanc;
  if (L_.etape === 0) return vueIntro();
  const cont = L_.mode === "continent";
  if (cont && !L_.continents) L_.continents = await api("/api/continents");
  if (cont && !L_.continent) {   // 1 · Discover a continent : d'abord le choix du continent
    return `<div class="etapes-lancement"><span class="actif">1 · Discover a continent</span><span>2 · Pilote et sponsor</span></div>
      <div class="note" style="margin-top:0"><button class="lien" id="l-intro">‹ Changer de tour</button></div>
      <h2>Continent</h2><div class="note" style="margin-top:0">Une route est tracée automatiquement autour du continent ; elle se modifie ensuite sur la carte, comme pour le tour du monde.</div>
      <div class="continents10">${L_.continents.map((k) => `<button data-continent="${k.id}"><b>${esc(k.nom)}</b></button>`).join("")}</div>`;
  }
  if (!L_.pays.length) { L_.pays = await api("/api/pays" + (cont ? `?continent=${L_.continent}` : "")); L_.code = L_.pays[0]?.code; L_.depart = L_.pays[0]?.aerodromes[0]?.icao; }
  const pays = L_.pays.find((p) => p.code === L_.code) || L_.pays[0];
  const ap = L_.apercu;
  const nomCont = cont ? (L_.continents || []).find((k) => k.id === L_.continent)?.nom : "";
  const etapes = `<div class="etapes-lancement"><span class="${L_.etape === 1 ? "actif" : "fait"}">1 · ${cont ? "Discover a continent" : "Fly around the world"}</span><span class="${L_.etape === 2 ? "actif" : ""}">2 · Pilote et sponsor</span></div>`;
  if (L_.etape === 1) {
    const val = ap ? listeValidations(ap) : "";
    const nbBloq = ap ? ap.route.validations.filter((v) => v.niveau === "bloquant").length : 0;
    const saisonsVues = ap ? [...new Set(ap.infos_etapes.flatMap((i) => i.saisons))] : [];
    return `${etapes}<div class="note" style="margin-top:0"><button class="lien" id="l-intro">‹ Changer de tour</button>${cont ? ` · <b>${esc(nomCont || "")}</b> <button class="lien" id="l-continent">changer de continent</button>` : ""}</div>
      <h2>Départ</h2>
      <div class="note" style="margin-top:0">${cont ? "Pays traversés par la boucle du continent, dans l'ordre du tour." : "Pays traversés par l'itinéraire de base, dans l'ordre du tour (vers l'ouest)."}</div>
      <div class="ligne"><select id="l-pays">${L_.pays.map((p) => `<option value="${p.code}" ${p.code === L_.code ? "selected" : ""}>${esc(p.nom)} (${p.aerodromes.length})</option>`).join("")}</select></div>
      <div class="ligne"><select id="l-depart">${pays.aerodromes.map((a) => `<option value="${a.icao}" ${a.icao === L_.depart ? "selected" : ""}>${a.icao} — ${esc(a.nom)}${a.carburant ? " ⛽" : ""}</option>`).join("")}</select></div>
      <h2>Avion et difficulté</h2>
      <div class="avions">${S.meta.avions.map((a) => `<button class="${L_.avion === a.id ? "actif" : ""}" data-avion="${a.id}"><span class="modif-avion" data-modif-avion="${a.id}" title="Modifier la fiche">✎</span><b>${esc(a.nom)}</b><small>${a.vitesse_kt} kt · ${a.conso_l_h} L/h${a.importe_du_sim ? ` · conso ${a.conso_source || "estimée"}` : ""}</small></button>`).join("")}</div>
      ${ligneImportAvion()}
      <div class="diff10">${Object.entries(S.meta.difficultes).map(([k, d]) => `<button class="${L_.diff === k ? "actif" : ""}" data-diff="${k}"><b>${esc(d.nom)}</b><small>capital ${L_.apercu?.crs ? "≈ " + eur(d.capital_crs * L_.apercu.crs) : "…"}</small><small>pannes ×${d.pannes}</small></button>`).join("")}</div>
      <h2>Tracé ${L_.calcul ? '<span class="compte">calcul…</span>' : ""}</h2>
      ${ap ? `<div class="chiffres"><div><div class="lbl">Étapes fixes</div><div class="val">${cont && ap.taille ? compteurEtapes(ap) : ap.route.etapes.length - 1}</div></div><div><div class="lbl">Distance</div><div class="val">${kfmt(ap.route.total_nm)}</div></div>
        <div><div class="lbl">Durée prévue</div><div class="val">${ap.duree_jours} j</div></div><div><div class="lbl">Autonomie</div><div class="val">${ap.portee_pleine} NM</div></div></div>
        ${saisonsVues.length ? `<div class="bandeaux">${saisonsVues.map((s) => `<span class="bandeau-saison" style="--s:${ap.saisons[s].couleur}">${esc(ap.saisons[s].nom)}</span>`).join("")}</div>` : ""}
        ${ap.pays_permis_long.length ? `<div class="note">Permis long (à anticiper) : ${ap.pays_permis_long.map((p) => esc(p.nom)).join(", ")}.</div>` : ""}
        ${ajustementsTrace(ap)}
        <h2>À traiter</h2><div class="validations10">${val}</div>` : '<div class="note">Calcul…</div>'}
      ${L_.annuler?.length ? `<div class="note">Dernière suppression : ${esc(L_.annuler[L_.annuler.length - 1].icao)} <button class="lien" id="l-annuler">↺ Annuler</button></div>` : ""}
      <div class="ligne"><button id="l-reinit">Réinitialiser le tracé</button><button class="primaire" id="l-valider" ${ap && !nbBloq && !L_.calcul ? "" : "disabled"}>Valider le tour →</button></div>
      ${nbBloq ? `<div class="note">${nbBloq} point(s) bloquant(s) : modifier le tracé sur la carte ou choisir un avion à plus grande autonomie.</div>` : ""}`;
  }
  const hist = (S.meta.historique || []).slice().reverse().map((h) => `<div class="entree"><time>${esc(h.depart_reel)}</time><span>${esc(h.pilote || "")} · ${esc(h.avion)} — ${esc(h.cause)} · ${h.etapes}/${h.etapes_total} étapes</span></div>`).join("");
  const sponsors = ap.sponsors.map((s) => `<div class="sponsor-offre ${L_.sponsor === s.id ? "sel" : ""}" data-sponsor="${s.id}">
      <div class="haut"><b>${esc(s.nom)}</b><span class="tag dom" style="--dom:var(--sponsors)">${esc(s.personnalite_nom)}</span></div>
      ${descSp(s.nom)}<div class="note" style="margin:2px 0 0">${esc(s.texte)}</div>
      <div class="chiffres trois"><div><div class="lbl">Avance</div><div class="val">${eur(s.avance)}</div></div><div><div class="lbl">Par étape</div><div class="val">${eur(s.versement)}</div></div><div title="Versées à 25, 50 et 75 % du tour et à l'arrivée (4 parts égales)"><div class="lbl">Primes de jalon</div><div class="val">${eur(s.prime_finale)}</div></div></div>
      <ul>${s.clauses.map((c) => `<li><b>${esc(c.titre)}</b> : ${esc(c.texte)}</li>`).join("")}</ul></div>`).join("");
  return `${etapes}<div class="note" style="margin-top:0">Tour validé : ${ap.route.etapes.length - 1} étapes fixes, ${kfmt(ap.route.total_nm)} NM, ${ap.duree_jours} jours prévus. <button class="lien" id="l-retour">Modifier le tour</button></div>
    <h2>Pilote</h2><div class="ligne"><input id="l-pilote" placeholder="Nom du pilote" value="${esc(L_.pilote)}"></div>
    <div class="note">Capital de départ : ${eur(ap.capital)} (hors avance du sponsor)${ap.heritage ? ` + héritage du tour précédent (${esc(ap.heritage.pilote)}) : <b>${eur(ap.heritage.montant)}</b>` : ""}.</div>
    <h2>Sponsor principal</h2>${sponsors}
    <div class="ligne"><button class="primaire" id="l-lancer" ${L_.sponsor ? "" : "disabled"}>Lancer le tour</button></div>
    <div class="note">Une fois lancé, le tracé est figé.</div>
    ${hist ? `<h2 style="display:flex;justify-content:space-between;align-items:baseline">Historique <button class="lien" id="l-hist-effacer">Effacer l'historique</button></h2>${hist}` : ""}`;
}

// v0.10 : tour de continent — moins d'étapes : boucle plus courte ; plus d'étapes : boucle plus large
function compteurEtapes(ap) {
  const n = ap.route.etapes.length - 1, t = ap.taille, off = S.lanc.calcul ? "disabled" : "";
  return `<span class="taille10"><button data-taille="-1" title="Moins d'étapes : boucle plus courte" ${off || (n <= t.min ? "disabled" : "")}>−</button><b>${n}</b><button data-taille="1" title="Plus d'étapes : boucle plus large" ${off || (n >= t.max ? "disabled" : "")}>+</button></span>`;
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
  ["huile_capacite_l", "Huile : capacité (L)", "nb"], ["conso_huile_l_h", "Huile : consommation (L/h)", "nb"], ["vfe_kt", "Vfe, volets sortis (kt)", "nb"], ["vno_kt", "Vno, début de l'arc jaune (kt)", "nb"], ["rpm_max", "Régime max (tr/min)", "nb"],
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
