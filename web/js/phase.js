"use strict";
// Barre du haut, carte de phase (sol, préparation, vol), météo METAR, petits composants.
// =================================================================== barre du haut
function majBarre() {
  const snap = S.snap; const c = snap?.campagne; const sim = snap?.sim || {};
  const se = $("#sim-etat"); se.classList.toggle("on", !!sim.connecte);
  se.querySelector("span").textContent = (sim.nom || "Simulateur") + (sim.connecte ? "" : " — déconnecté");
  const set = (id, txt, cls = "") => { const el = $(id); el.textContent = txt; el.className = "val " + cls; };
  const ids = ["#v-jour", "#v-horloge", "#v-fatigue", "#v-planning", "#v-treso", "#v-liquide", "#v-permis", "#v-noto", "#v-followers", "#v-serieux"];
  if (!c || c.statut !== "en_cours" || S.forceNouvelle) { ids.forEach((s) => set(s, "—")); return; }
  const dec = c.decalage_local >= 0 ? "+" + c.decalage_local : c.decalage_local;
  set("#v-jour", `J${c.jour_campagne} · ${c.etape_suivante - 1}/${c.nb_etapes}`);
  set("#v-horloge", `${hhmm(c.heure_locale.replace(" ", "T"))} UTC${dec}`);
  const fa = c.pilote.fatigue; const sf = c.seuils_fatigue || { alerte: 70, interdit: 90 };
  const clsFa = fa >= sf.interdit ? "compromis" : fa >= sf.alerte ? "serre" : "ok";
  const vf = $("#v-fatigue"); vf.className = "val barre-fatigue " + clsFa;
  vf.innerHTML = `<span class="rail"><i style="width:${Math.max(0, Math.min(100, fa))}%"></i><b style="left:${sf.alerte}%"></b><b style="left:${sf.interdit}%"></b></span><small>${Math.round(fa)}</small>${fleches(c.tendances_pilote?.fatigue)}`;
  vf.title = fa >= sf.interdit ? "Décollage interdit : repos obligatoire" : fa >= sf.alerte ? "Fatigue élevée : repos conseillé" : "Pilote en forme";
  const r = c.retard; set("#v-planning", r <= 0 ? "à l'heure" : `+${r} j`, r <= 1 ? "ok" : r <= 3 ? "serre" : "compromis");
  set("#v-treso", eur(c.tresorerie), c.tresorerie < 0 ? "neg" : "");
  // permis et liquide : peuvent bloquer s'ils ne sont pas anticipés, d'où leur place dans la barre (clic : onglet Bureau)
  const an = c.anticipation || [];
  const pire = (type) => { const a = an.filter((x) => x.type === type); return a.some((x) => x.niveau === "tard") ? "compromis" : a.length ? "serre" : "ok"; };
  const aPermis = (c.bureau?.permis || []).filter((p) => p.urgence).length;
  set("#v-permis", aPermis ? tr("barre.permis_n", { n: aPermis }) : tr("barre.permis_ok"), pire("permis"));
  const l = c.liquide; const poche = l ? (l.porte_monnaie.find((x) => x.devise === l.devise) || { texte: `0 ${l.symbole}` }).texte : "—";
  set("#v-liquide", poche, pire("liquide") === "ok" ? "" : pire("liquide"));
  $("#l-permis").textContent = tr("barre.permis"); $("#l-liquide").textContent = tr("barre.liquide");
  $("#j-permis").title = [tr("barre.permis_aide"), ...an.filter((x) => x.type === "permis").map((x) => "• " + x.texte)].join("\n");
  $("#j-liquide").title = [tr("barre.liquide_aide"), ...(l ? l.porte_monnaie.map((x) => `${x.texte} (≈ ${eur(x.eur)})`) : []), ...an.filter((x) => x.type === "liquide").map((x) => "• " + x.texte)].join("\n");
  set("#v-noto", `${Math.round(c.jauges.notoriete)}/100`);
  set("#v-followers", kfmt(c.social.followers));
  set("#v-serieux", `${Math.round(c.jauges.serieux)}/100`, c.jauges.serieux < 30 ? "neg" : "");
}

// =================================================================== carte de phase
// =================================================================== météo (METAR) au départ et à destination
S.meteo = {};   // icao -> { d: données (ou null), t: horodatage }
function meteoTerrain(icao) {
  if (!icao) return null;
  const e = S.meteo[icao];
  if (e && (e.enCours || Date.now() - e.t < 10 * 60 * 1000)) return e;
  S.meteo[icao] = { ...(e || {}), enCours: true, t: e?.t || 0 };
  api(`/api/meteo?icao=${encodeURIComponent(icao)}`).then((d) => { S.meteo[icao] = { d: d && d.icao ? d : null, t: Date.now() }; S.sigPhase = ""; rendreTout(); })
    .catch(() => { S.meteo[icao] = { d: null, t: Date.now() }; });
  return S.meteo[icao];
}
function ligneMeteo(icao, role) {
  const e = meteoTerrain(icao);
  const tete = `<span class="mt-role">${role}</span> <b class="mt-icao">${esc(icao)}</b>`;
  if (!e || e.enCours && !e.d) return `<div class="meteo-ligne attente">${tete} <span class="note">chargement…</span></div>`;
  const d = e.d;
  if (!d) return `<div class="meteo-ligne">${tete} <span class="note">pas de METAR (terrain non équipé ou hors ligne)</span></div>`;
  const vent = ventTxt(d);
  const station = d.station && d.station !== icao ? `METAR de ${d.station}${d.distance_nm != null ? ` à ${n0(d.distance_nm)} NM` : ""}` : (d.source === "simulee" ? "météo simulée" : "METAR");
  const detail = `${station} · ${d.brut || ""}`;
  const valeurs = `<b class="cat cat-${esc(d.categorie)}">${esc(d.categorie)}</b><span class="mt-val">${vent}</span><span class="mt-val" ${d.visibilite_km != null ? "" : `title="${esc(tr("meteo.visi_inconnue_aide"))}"`}>${d.visibilite_km != null ? n0(d.visibilite_km) + " km" + (d.visi_plus ? "+" : "") : tr("meteo.visi_inconnue")}</span><span class="mt-val">${d.plafond_ft ? n0(d.plafond_ft) + " ft" : "dégagé"}</span>${d.qnh_hpa ? `<span class="mt-val" title="${esc(tr("meteo.qnh_aide", { inhg: (d.qnh_hpa / 33.8639).toFixed(2) }))}">${tr("meteo.qnh", { v: d.qnh_hpa })}</span>` : ""}
    ${d.defavorable ? `<span class="raison">${esc(d.raisons.join(", "))}</span>` : ""}`;
  // terrain sans METAR : sa ligne reste vide, l'observation de la station de secours vient en dessous
  if (d.station && d.station !== icao && d.source !== "simulee")
    return `<div class="meteo-ligne ${d.defavorable ? "defavorable" : ""}" title="${esc(detail)}">${tete} <span class="note">${tr("meteo.pas_de_metar")}</span>
      <div class="mt-sous"><span class="mt-secours" title="${esc(tr("meteo.secours_aide"))}">${esc(tr("meteo.secours", { st: d.station, nm: d.distance_nm != null ? n0(d.distance_nm) : "?" }))}</span>${valeurs}</div>${ligneTaf(d, icao, role)}</div>`;
  return `<div class="meteo-ligne ${d.defavorable ? "defavorable" : ""}" title="${esc(detail)}">${tete}
    ${valeurs}${ligneTaf(d, icao, role)}</div>`;
}
/** Prévision (TAF) à l'heure d'arrivée et approche aux instruments du terrain. */
const ventTxt = (d) => d.vent_kt ? `${d.vent_dir && d.vent_dir !== "VRB" ? String(d.vent_dir).padStart(3, "0") + "°" : "VRB"}/${d.vent_kt} kt${d.rafales_kt ? ` G${d.rafales_kt}` : ""}` : "calme";
function ligneTaf(d, icao, role) {
  if (role !== "Arrivée") return "";
  const app = S.snap?.campagne?.approches?.[icao];
  const ifr = app ? pastille(`IFR${app.ils ? " · ILS" : ""}`, "ok", `${app.n} procédure(s) d'approche aux instruments${app.ils ? ", ILS" : ""}`) : pastille("VFR seul", "", "Aucune approche aux instruments : vol à vue uniquement");
  const t = d.taf;
  const taf = t ? `<span class="mt-taf" title="${esc(t.brut || "")}">TAF${t.station && t.station !== icao ? ` ${esc(t.station)}${t.distance_nm != null ? ` (${n0(t.distance_nm)} NM)` : ""}` : ""} ${new Date(t.eta * 1000).toISOString().slice(11, 16)}Z <b class="cat cat-${esc(t.categorie)}">${esc(t.categorie)}</b></span><span class="mt-val">${ventTxt(t)}</span>${t.visibilite_km != null ? `<span class="mt-val">${n0(t.visibilite_km)} km</span>` : ""}<span class="mt-val">${t.plafond_ft ? n0(t.plafond_ft) + " ft" : "dégagé"}</span>${t.tempo ? `<span class="mt-val" title="${esc(tr("meteo.tempo_aide"))}">TEMPO <b class="cat cat-${esc(t.tempo)}">${esc(t.tempo)}</b></span>` : ""}` : `<span class="mt-taf note">pas de TAF</span>`;
  return `<div class="mt-arrivee">${taf}${ifr}</div>`;
}
/** Verdict météo du vol vers dest : {ok, html}. Seule condition pour voler par mauvais temps : une approche aux
    instruments à l'arrivée (le départ par mauvais temps n'est jamais limité). Après un no-go, la météo réglée à la main est permise. */
function verdictVol(c, dest) {
  if (!dest) return { ok: true, html: "" };
  const d = S.meteo[dest]?.d; const app = c.approches?.[dest];
  const imc = !!d && (["IFR", "LIFR"].includes(d.categorie) || !!d.taf?.imc);
  const tempo = !!d?.taf?.tempo_imc;
  const nogo = c.nogo?.possible ? ` · No-go justifié (${c.nogo.role} ${esc(c.nogo.icao)} : ${esc(c.nogo.raisons.join(", "))})` : "";
  if (c.nogo_du_jour) return { ok: true, html: `<div class="verdict ok">✓ Vol possible : météo réglée à la main après le no-go</div>` };
  if (imc && !app) return { ok: false, html: `<div class="verdict ko">✗ Vol impossible vers ${esc(dest)} : conditions IFR et aucune approche aux instruments. No-go, ou autre destination équipée IFR.</div>` };
  const base = imc ? "arrivée en IFR, terrain équipé d'une approche aux instruments" : d ? "à vue" : "météo d'arrivée inconnue";
  const risque = tempo && !app ? " · risque temporaire IFR à l'arrivée : prévoir un dégagement" : "";
  return { ok: true, html: `<div class="verdict ok">✓ Vol possible : ${base}${risque}${nogo}</div>` };
}
function blocMeteo(c, dest, sansNogo) {   // sansNogo : préparation du vol lancée, la décision est prise
  const nogo = c.nogo?.possible && !sansNogo
    ? `<div class="ligne"><button id="f-nogo" title="Décale le vol au lendemain : une nuit passe dans le jeu et le retard est compté comme subi (en partie pardonné). Pour ce vol, une météo clémente réglée à la main dans MSFS est ensuite permise : inutile d'attendre que le temps réel s'améliore.">No-go météo : décaler le vol au lendemain</button></div>`
    : "";
  const apres = c.nogo_du_jour ? `<div class="note" style="margin:2px 0">Après le no-go : une météo clémente réglée à la main dans MSFS est permise pour ce vol.</div>` : "";
  return `<div class="meteo">${ligneMeteo(c.position.icao, "Départ")}${dest && dest !== c.position.icao ? ligneMeteo(dest, "Arrivée") : ""}${verdictVol(c, dest).html}${apres}${nogo}</div>`;
}
function phaseSol(c) {
  const ad = c.aerodrome || {}; const seg = c.segment; const pe = c.prochaine_escale;
  const tete = `<div class="phase-etat"><span class="pastille"></span>${esc(tr("panneau.au_sol", { lieu: ad.nom || c.position.icao }))}<span class="pe-droite">${ATELIERS[c.atelier] || ""}${c.pays?.nom ? " · " + esc(c.pays.nom) : ""}</span></div>`;
  const deNom = `${ad.dur ? tr("panneau.dur") : tr("panneau.sommaire")}${c.a_etape_fixe ? " · " + tr("panneau.etape_fixe") : ""}`;
  let corps = "", dest = null;
  if (!seg) corps = `<div class="bandeau">${tr("panneau.fin_trace")}</div>`;
  else if (!seg.choix) {
    corps = trajetHtml(icaoHtml(c.position.icao), deNom, `<div class="tj-code">${icaoHtml(seg.vers)}</div>`, tr("panneau.prevue", { nom: seg.vers_nom, date: jjmm(c.date_prevue_prochaine) }), tr("panneau.n_itineraires", { seg: seg.index, n: seg.options.length }))
      + `<div class="action"><button class="primaire" data-onglet-go="itineraire">${tr("panneau.choisir")}</button><span class="pourquoi">${tr("panneau.choisir_d", { vers: seg.vers })}</span></div>`;
  } else {
    // destination déclarée : prochaine escale, ou une escale plus loin (escales sautées). Un atterrissage ailleurs est un déroutement.
    const vide = (c.carburant_total_l || 0) < 1;
    const litres = S.plein != null ? +S.plein : (c.carburant_total_l || 0);
    const portee = Math.max(0, (litres / c.avion.conso_l_h - 45 / 60) * c.avion.vitesse_kt);
    const lib = (d) => `${d.icao} — ${esc(d.nom)} · ${n0(d.distance_nm)} NM · ${d.dur ? "dur" : "sommaire"}${d.distance_nm <= portee || (vide && S.plein == null) ? "" : " (hors portée)"}${d.ferme ? " (fermé)" : ""}${d.sans_douane ? " · sans douane" : ""}${marqueObjectif(seg.objectif, d.icao) ? " · 🎯 objectif" : ""}`;
    const iti = S.dest.filter((d) => d.restante && (!pe || d.icao !== pe.icao));
    const opts = `<option value="">${pe ? `Prochaine escale : ${esc(pe.icao)} — ${esc(pe.nom)} (${pe.dur ? "dur" : "sommaire"})${marqueObjectif(seg.objectif, pe.icao) ? " · 🎯 objectif" : ""}` : "Destination libre"}</option>`
      + (iti.length ? `<optgroup label="Plus loin sur l'itinéraire (escales sautées)">${iti.map((d) => `<option value="${d.icao}" ${S.destChoisie === d.icao ? "selected" : ""}>${d.etape_fixe ? "★ Étape fixe — " : ""}${lib(d)}</option>`).join("")}</optgroup>` : "");
    dest = S.destChoisie || pe?.icao;
    const dInfo = S.dest.find((d) => d.icao === dest) || (pe && pe.icao === dest ? pe : null);
    const e = estimLeg(c);
    const milieu = e ? `${n0(e.d)} NM · ${hm(e.h)}` : "";
    const versNom = dInfo ? `${dInfo.nom || ""}${dest === seg.vers ? " · " + tr("panneau.etape_fixe") : S.destChoisie && S.destChoisie !== pe?.icao ? " · " + tr("panneau.escales_sautees") : ""}` : "";
    const vers = `<div class="tj-choix" title="${esc(tr("panneau.changer_dest"))}"><span class="tj-code">${dest ? esc(dest) : "—"}</span>${iti.length ? '<span class="tj-fleche">▾</span>' : ""}<select id="f-dest" aria-label="${esc(tr("panneau.changer_dest"))}">${opts}</select></div>`;
    const v = verdictVol(c, dest);
    const vs = voyantsSol(c, dest);
    const bloque = vs.filter((x) => x.etat === "rouge");
    const raison = !c.apte ? tr("panneau.raison_inapte") : !v.ok ? tr("panneau.raison_meteo") : bloque.length ? { meteo: tr("panneau.raison_meteo"), carbu: tr("panneau.raison_carbu"), papiers: tr("panneau.raison_papiers"), pilote: tr("panneau.raison_pilote") }[bloque[0].cle] : tr("panneau.pret");
    corps = trajetHtml(icaoHtml(c.position.icao), deNom, vers, versNom, milieu) + voyantsHtml(vs)
      + `<div class="action"><button class="primaire" id="f-rituel" ${c.apte && v.ok ? "" : "disabled"} title="${esc(tr("panneau.preparer_aide"))}">${tr("panneau.preparer")}</button><button id="f-pause" title="Pause de 2 h : fatigue −8, repas si l'escale le permet">${tr("panneau.pause")}</button><span class="pourquoi ${bloque.length || !c.apte || !v.ok ? "ko" : ""}">${esc(raison)}</span></div>`;
  }
  const taches = fileTachesHtml(tachesSol(c, dest));
  return `${tete}${corps}${seg?.choix ? progresObjectif(c, true) : ""}${taches}`;
}
function phaseRituel(c) {
  const ordre = ["itineraire", "avion", "pilote"];
  // v0.6 : on montre d'abord ce qui reste à faire ; les contrôles au vert tiennent sur une ligne (dépliable)
  const tous = c.controles.slice().sort((a, b) => (a.ok - b.ok) || (ordre.indexOf(a.domaine) - ordre.indexOf(b.domaine)));
  const nbOk = c.controles.filter((x) => x.ok).length;
  const visibles = S.checksOuverts ? tous : tous.filter((x) => !x.ok);
  const li = visibles.map((x) =>
    `<li class="${x.ok ? "ok" : x.bloquant ? "" : "info"} ${x.manuel ? "manuel" : ""}" style="--dom:var(--${x.domaine})" ${x.manuel ? `data-check="${x.id}" title="Cliquer pour valider"` : ""}><span class="puce">${x.manuel ? (x.ok ? "✓" : "") : ""}</span>
      <span>${esc(x.libelle)}<span class="det">${esc(x.detail)}</span></span><span class="dom">${{ itineraire: "Itinéraire", avion: "Avion", pilote: "Pilote" }[x.domaine]}</span></li>`).join("");
  const pret = c.rituel?.pret;
  return `<div class="phase-etat rituel"><span class="pastille"></span>Préparation du vol</div>
    ${(() => { const e = estimLeg(c); const d = c.rituel?.destination; return trajetHtml(icaoHtml(c.position.icao), c.aerodrome?.nom || "", `<div class="tj-code">${d ? icaoHtml(d) : "—"}</div>`, d ? (S.dest.find((x) => x.icao === d)?.nom || "") : tr("panneau.dest_libre"), e ? `${n0(e.d)} NM · ${hm(e.h)}` : ""); })()}
    ${li ? `<ul class="checks">${li}</ul>` : (c.controles.length ? "" : "<ul class=\"checks\"><li>En attente du simulateur…</li></ul>")}
    ${nbOk ? `<button class="checks-resume" id="f-checks">✓ ${nbOk} contrôle${nbOk > 1 ? "s" : ""} au vert <span>${S.checksOuverts ? "Masquer ▴" : "Afficher ▾"}</span></button>` : ""}
    ${blocMeteo(c, c.rituel?.destination, true)}
    ${blocEstimLeg(c)}

    <div class="bandeau ${pret ? "ok" : ""}">${pret ? (c.controles.some((x) => !x.ok) ? `Prêt au départ, avec ${c.controles.filter((x) => !x.ok).length} rappel(s) en orange : le leg commence au démarrage du moteur.` : "Tout est au vert : le leg commence au démarrage du moteur.") : "Carburant, heure et pannes imposés automatiquement tant que le moteur est coupé."}</div>
    <div class="ligne"><button id="f-annuler">Annuler</button>${!pret && (c.carburant_total_l < 1 || c.controles.some((x) => x.id === "portee" && !x.ok)) ? '<button data-onglet-go="avion">Faire le plein (onglet Avion)</button>' : ""}</div>`;
}
function phaseVol(c, tel) {
  const leg = c.leg; const min = Math.floor(leg.secondes_sim / 60);
  const carbu = tel ? Object.values(tel.reservoirs_gal).reduce((s, g) => s + g * 3.785411784, 0) : null;
  // ETE / ETA et distances : à vol d'oiseau vers la destination annoncée, à la vitesse sol du moment
  const co = leg.coords || {};
  const reste = tel && co.vers ? distNm([tel.lat, tel.lon], co.vers) : null;
  const total = co.de && co.vers ? distNm(co.de, co.vers) : null;
  let tps = "", dist = "";
  if (reste != null) {
    dist = `<small><span>reste ${n0(reste)} NM</span>${total != null ? `<span>total ${n0(total)} NM</span>` : ""}</small>`;
    if (tel.vs_kt > 30) {
      const ete = Math.round((reste / tel.vs_kt) * 60);
      // v0.8 : même calcul que l'ARRIVAL du tableau des vols (heure locale de la destination)
      const eta = fidsArr(etaVolMs(c, tel), co.vers[1]);
      tps = `<small><span>ETE ${Math.floor(ete / 60)} h ${String(ete % 60).padStart(2, "0")}</span><span title="Heure locale d'arrivée estimée (à destination)">ETA ${eta}</span></small>`;
    } else tps = "<small>ETE —</small>";
  }
  // carburant : débit du moment (lissé sur une minute) comparé à la consommation de croisière de la fiche
  let carbSous = ""; const carbLbl = "Carburant";
  if (leg.debit_l_h != null && carbu != null) {
    const auto = leg.debit_l_h > 0 ? carbu / leg.debit_l_h : null;
    carbSous = `<small><span>${vol(leg.debit_l_h)}/h</span>${auto != null ? `<span title="Autonomie au débit actuel, sans réserve">autonomie ${Math.floor(auto)} h ${String(Math.round((auto % 1) * 60) % 60).padStart(2, "0")}</span>` : ""}</small>`;
  }
  const hSol = tel && tel.hauteur_sol_ft != null ? `<small><span title="Hauteur au-dessus du sol">AGL ${n0(Math.max(0, tel.hauteur_sol_ft))} ft</span></small>` : "";
  const ins = [["Alt", tel ? n0(tel.alt_ft) + " ft" : "—", hSol], ["Vit. sol", tel ? n0(tel.vs_kt) + " kt" : "—"], ["V/S", tel ? n0(tel.vz_fpm) + " fpm" : "—"],
    ["Temps", `${Math.floor(min / 60)} h ${String(min % 60).padStart(2, "0")}`, tps], ["Distance", n0(leg.distance_nm) + " NM", dist], [carbLbl, carbu != null ? vol(carbu) : "—", carbSous]]
    .map(([l, v, sous]) => sous ? `<div class="avec-sous"><div><div class="lbl">${l}</div><div class="val">${v}</div></div>${sous}</div>`
      : `<div><div class="lbl">${l}</div><div class="val">${v}</div></div>`).join("");
  const att = leg.atterrissages.map((a) => `<span class="tag ${Math.abs(a.vz_fpm) > (c.difficulte_def?.seuil_dur_fpm || 300) ? "danger" : ""}">${Math.abs(a.vz_fpm)} fpm</span>`).join(" ");
  const pannes = c.mecanique.pannes.map((p) => `<div class="bandeau alerte">PANNE : ${esc(p.nom)}</div>`).join("");
  return `<div class="phase-etat vol"><span class="pastille"></span>En vol · leg ${leg.numero}${tel && tel.taux_sim > 1 ? ` · ×${tel.taux_sim}` : ""}${leg.pause ? ` · ⏸ ${tr("vol.en_pause")}` : ""}</div>
    ${leg.pause ? `<div class="bandeau">⏸ ${tr("vol.bandeau_pause")}</div>` : ""}
    ${trajetHtml(icaoHtml(leg.de), "", `<div class="tj-code">${leg.prevu ? icaoHtml(leg.prevu) : "—"}</div>`, leg.prevu ? (S.dest.find((x) => x.icao === leg.prevu)?.nom || "") : tr("panneau.dest_libre"), reste != null ? tr("panneau.reste", { nm: n0(reste) }) : "")}
    <div class="instruments">${ins}</div>${pannes}
    ${leg.couve ? `<div class="bandeau ${leg.couve.fort ? "danger" : "alerte"} symptome" title="${esc(tr("symptome.bandeau_aide"))}">⚠ ${esc(leg.couve.texte.charAt(0).toUpperCase() + leg.couve.texte.slice(1))}${aideI(tr("symptome.bandeau_aide"))}
      <button class="lien" data-vue-go="deroutements">${tr("symptome.voir_deroutements")}</button></div>` : ""}
    ${(leg.abus || []).length ? `<div class="bandeau alerte">Usure accélérée en ce moment : ${leg.abus.map(esc).join(" · ")}${leg.surregime_run > 0 && !leg.surregime
      ? ` · réduire le régime : compté pour les contrats dans ${Math.max(0, Math.ceil(30 - leg.surregime_run))} s` : ""}</div>` : ""}${(() => {
        // fatigue accélérée : causes en clair, en direct
        const f = (c.tendances_pilote?.fatigue?.facteurs || []).filter((x) => x.x > 1);
        return f.length ? `<div class="bandeau alerte">${esc(tr("fatigue.acceleree"))} ${f.map((x) => `${esc(x.texte)} ×${String(x.x).replace(".", ",")}`).join(" · ")}</div>` : "";
      })()}${progresObjectif(c, true)}
    ${leg.prevu ? `<div class="meteo">${ligneMeteo(leg.prevu, "Arrivée")}${S.meteo[leg.prevu]?.d?.defavorable ? '<div class="note" style="margin:2px 0">Se poser ailleurs à cause de la météo de destination est justifié : pas de pénalité de déroutement ni d\'escale sautée.</div>' : ""}</div>` : ""}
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
/** Tendance d'une jauge du pilote : flèches dans le sens du mouvement (> faible, >> moyen, >>> fort), sans valeur ; causes au survol. */
function fleches(t) {
  if (!t || !t.niveau) return "";
  const force = ["", "faible", "moyenne", "forte"][t.niveau];
  return `<span class="tend ${t.sens > 0 ? "hausse" : "baisse"}" title="${esc(`${t.sens > 0 ? "En hausse" : "En baisse"} (${force})\n` + t.causes.map((x) => "• " + x).join("\n"))}">${esc((t.sens > 0 ? ">" : "<").repeat(t.niveau))}</span>`;
}
/** Tendance d'un réservoir en vol (jauges de l'onglet Avion) : son débit du moment comparé à sa part de la consommation
 *  de croisière de la fiche (moitié si deux réservoirs alimentent le moteur, tout si un seul). Réservoir qui ne débite pas : rien. */
function tendCarburant(c, rid) {
  const par = c.phase === "vol" ? c.leg?.debit_res : null;
  const d = par?.[rid];
  if (!d || d < 0.5) return null;
  const actifs = Object.values(par).filter((x) => x >= 0.5).length || 1;
  const ref = (c.avion?.conso_l_h || 0) / actifs; const r = ref ? d / ref : 1;
  const niveau = r < 0.8 ? 1 : r <= 1.15 ? 2 : 3;
  return { sens: -1, niveau, causes: [`Débit de ce réservoir : ${vol(d)}/h` + (actifs > 1 ? ` (${actifs} réservoirs alimentent le moteur)` : " (seul réservoir sélectionné)"),
    `Référence : ${vol(ref)}/h pour ce réservoir en croisière`,
    ["", "Consommation faible (réduit, descente)", "Consommation normale (croisière)", "Consommation forte (montée, pleine puissance)"][niveau]] };
}
function gauge(label, val, max, opts = {}) {
  const pct = Math.max(0, Math.min(100, (val / max) * 100));
  const seuils = (opts.seuils || []).map((s) => `<span class="seuil" style="left:${(s / max) * 100}%"></span>`).join("");
  // le texte des seuils passe en bulle d'aide (survol de la jauge) : la jauge reste lisible d'un coup d'œil
  return `<div class="gauge" style="${opts.coul ? `--dom:${opts.coul}` : ""}" ${opts.bas ? `title="${esc(opts.bas)}"` : ""}><div class="tete"><span>${label}${fleches(opts.tend)}</span><b>${opts.txt ?? n0(val)}</b></div>
    <div class="rail"><i style="width:${pct}%"></i>${seuils}</div></div>`;
}
/** Avancement en direct de l'objectif du segment (photos publiées, paliers tenus, carburant consommé…). */
function progresObjectif(c, compact) {
  const p = c?.objectif_progres; const o = c?.segment?.objectif;
  if (!p || !o || o.statut !== "en_cours") return "";
  // v0.8 : en vol, un objectif jugé à l'arrivée sur un terrain précis (fenêtre TV, toucher, escale, photo d'arrivée…)
  // n'est affiché que sur le leg qui y mène
  if (c.phase === "vol" && c.leg) {
    const cond = o.condition || {};
    const surEtape = ["fenetre_arrivee", "toucher_etape_max", "photo_arrivee", "protocolaire"].includes(cond.type);
    const cible = cond.type === "escale" ? cond.cible : surEtape ? c.segment.vers : null;
    if (cible && c.leg.prevu !== cible) return "";
  }
  const barre = p.cible ? `<span class="rail"><i style="width:${Math.max(0, Math.min(100, (100 * p.n) / p.cible))}%;background:var(${p.alerte ? "--danger" : p.n >= p.cible ? "--ok" : "--reseau"})"></i></span>` : "";
  return `<div class="obj-progres ${p.alerte ? "alerte" : p.cible && p.n >= p.cible ? "ok" : ""}">${compact ? `<span class="obj-t">🎯 ${esc(o.titre)}</span>` : ""}<span>${esc(p.texte)}</span>${barre}</div>`;
}
/** Clauses du sponsor et jalons des partenaires, suivis en direct sur le segment. */
const ETATS_ENG = { ok: ["tenu", "ok"], en_cours: ["en cours", ""], menace: ["menacé", "alerte"], manque: ["manqué", "danger"] };
/** Série d'atterrissages : un plot par toucher (vert sous le seuil, rouge au-dessus), les reportés du segment
 *  précédent avant le trait, puis les plots encore à réussir pour compléter la série. */
function pucesSerie(e) {
  let cur = 0; for (const p of e.puces) cur = p.ok ? cur + 1 : 0;
  const plot = (p, i) => `${i === e.nb_avant && i > 0 ? '<span class="ps-sep" title="début du segment"></span>' : ""}<span class="ps ${p.ok ? "ok" : "ko"} ${i < e.nb_avant ? "avant" : ""}" title="${p.fpm} fpm${i < e.nb_avant ? " · segment précédent" : ""}"></span>`;
  const reste = Math.max(0, e.serie_n - cur);
  return `<span class="puces-serie">${e.puces.map(plot).join("")}${e.nb_avant && e.nb_avant === e.puces.length ? '<span class="ps-sep" title="début du segment"></span>' : ""}${'<span class="ps vide" title="à réussir"></span>'.repeat(reste)}</span>`;
}
function ligneEngagement(e) {
  const st = ETATS_ENG[e.etat] || ETATS_ENG.en_cours;
  const barre = e.puces ? pucesSerie(e) : e.cible ? `<span class="rail"><i style="width:${Math.max(0, Math.min(100, (100 * e.n) / e.cible))}%"></i></span>` : "";
  return `<div class="eng ${e.etat}"><span class="eng-t"><b>${esc(e.titre)}</b><small>${esc(e.texte)}</small>${barre}</span><span class="tag ${st[1]}">${st[0]}</span></div>`;
}
function blocEngagements(c) {
  const l = c.engagements || []; if (!l.length) return "";
  const qui = [...new Set(l.map((e) => e.qui))];
  const alertes = l.filter((e) => e.etat === "manque" || e.etat === "menace").length;
  return sec("engagements", "Engagements sponsors", qui.map((q) => `<div class="eng-qui">${esc(q)}</div>${l.filter((e) => e.qui === q).map(ligneEngagement).join("")}`).join(""),
    { resume: alertes ? `${alertes} à surveiller` : "rien de compromis", cls: alertes ? "alerte" : "" });
}
function blocObjectif(o, statut) {
  const st = statut ? STATUTS[o.statut] || ["", ""] : null;
  if (statut && o.archive && !S.objDeplie) {   // terminé lors d'un leg précédent : une ligne, dépliable
    return `<button class="objectif-archive ${o.statut}" id="obj-deplier"><span class="tag ${st[1]}">${st[0]}</span> Objectif · ${esc(o.titre)}<span class="fl">▸</span></button>`;
  }
  return `<div class="objectif ${statut ? o.statut : ""} ${o.star ? "star" : ""}">
    <div class="haut">${o.star ? photoStar(o.star, 22) : ""}<span class="${o.star ? "emetteur-star" : ""}">${o.star ? "★ Défi · " : "Objectif · "}${esc(o.emetteur)}</span><span>· ${o.famille}</span>
      ${o.chronometre ? '<span class="tag alerte">chronométré</span>' : ""}
      <span class="difficulte" title="Difficulté de l'objectif (1 à 5) — le risque de l'itinéraire, ce sont les 5 jauges">difficulté ${"★".repeat(o.difficulte)}${"☆".repeat(5 - o.difficulte)}</span>
      ${st ? `<span class="tag ${st[1]}" style="margin-left:auto">${st[0]}</span>` : ""}</div>
    <div class="titre">${esc(o.titre)}</div><div class="desc">${esc(o.texte)}</div>
    <div class="gain"><span class="eur">+${n0(o.recompense_eur)} €</span><span class="noto">+${o.recompense_notoriete} notoriété</span>${o.recompense_serieux ? `<span>+${o.recompense_serieux} sérieux</span>` : ""}</div>
    ${statut && o.statut === "en_cours" ? progresObjectif(S.snap?.campagne) : ""}
    ${statut && o.detail ? `<div class="desc">${esc(o.detail)}</div>` : ""}</div>`;
}
function rail(v, coul) { return `<span class="rail"><i style="width:${Math.max(0, Math.min(100, v))}%;background:${coul}"></i></span>`; }
