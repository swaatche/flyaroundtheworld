"use strict";
// Branchements des boutons, bouchon, flux temps réel, modales, bulles d'aide.
// =================================================================== branchements
function on(sel, fn, racine = document) { const el = racine.querySelector(sel); if (el) el.onclick = fn; }
function brancherPhase() {
  document.querySelectorAll("[data-vue-go]").forEach((b) => (b.onclick = () => (b.dataset.vueGo === "deroutements" ? $("#b-derout") : document.querySelector(`#vue-carte button[data-vue="${b.dataset.vueGo}"]`))?.click()));
  on("#f-pp-bandeau", () => ouvrirPasseport());
  on("#f-rituel", () => (S.checksOuverts = false) || agir("/api/rituel", { destination: ($("#f-dest") ? $("#f-dest").value : S.destChoisie) || null, meteo_live: S.meteoLive }));
  const fd = $("#f-dest"); if (fd) fd.onchange = () => { S.destChoisie = fd.value || null; dessinerSegment(); S.sigContenu = ""; rendreTout(); };
  const fm = $("#f-meteo"); if (fm) fm.onchange = () => { S.meteoLive = fm.checked; };
  document.querySelectorAll('#phase [data-check="meteo"]').forEach((li) => (li.onclick = () => act("rituel/meteo", { actif: !li.classList.contains("ok") })));
  document.querySelectorAll('#phase [data-check="chargement"]').forEach((li) => (li.onclick = () => act("rituel/chargement", { actif: !li.classList.contains("ok") })));
  on("#f-annuler", () => act("rituel/annuler"));
  on("#f-checks", () => { S.checksOuverts = !S.checksOuverts; S.sigPhase = ""; rendreTout(true); });
  on("#f-attendre", () => act("attendre"));
  on("#f-pause", () => pauseAnimee($("#f-pause")));
  on("#f-nogo", async () => { if (await confirmer({ titre: tr("confirm.nogo"), texte: tr("confirm.nogo_d") })) act("meteo/nogo"); });
  on("#f-interrompre", async () => { if (await confirmer({ titre: tr("confirm.interrompre"), texte: tr("confirm.definitif"), danger: true })) agir("/api/interruption"); });
  on("#f-nouvelle", async () => {
    const prev = S.snap.campagne; S.meta = await api("/api/meta"); S.forceNouvelle = true;
    const ordre = ["decouverte", "standard", "expedition", "pionnier"];
    if (prev.statut === "bouclée") S.lanc.diff = ordre[Math.min(3, ordre.indexOf(prev.difficulte) + 1)];
    Object.assign(S.lanc, { etape: 0, apercu: null, boucle: null, sponsor: null }); S.sigContenu = ""; rendreTout(true);
  });
  document.querySelectorAll("[data-onglet-go]").forEach((b) => (b.onclick = () => { allerOnglet(b.dataset.ongletGo); S.vue = "etape"; cadrer(); }));
}
function brancherContenu() {
  const box = $("#contenu");
  box.querySelectorAll("[data-o-go]").forEach((b) => (b.onclick = () => allerOnglet(b.dataset.oGo)));
  box.querySelectorAll("[data-rapport-etape]").forEach((el) => (el.onclick = () => {
    const r = (S.snap.campagne.rapports_etape || []).find((x) => x.index === +el.dataset.rapportEtape); if (r) ouvrirRapportEtape(r);
  }));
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
    const vers = S.snap.campagne.segment.vers;
    const coul = PROFILS_HEX[o.id] || "var(--itineraire)";
    confirmer({ accent: coul, titre: tr("confirm.engager", { nom: `<span class="cf-profil" style="color:${coul}">${esc(o.nom)}</span>` }),
      texte: `<b>${esc(o.objectif.titre)}</b><br>${esc(tr("confirm.engager_d", { vers }))}`,
      contact: o.objectif.star ? { id: o.objectif.star, citation: o.objectif.citation } : null, ok: tr("confirm.engager_ok") })
      .then((oui) => { if (oui) act("itineraire", { id: o.id }).then(() => { S.survol = null; }); });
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
  each("[data-entretien]", async (b) => { if (await confirmer({ titre: tr(b.dataset.entretien === "moteur" ? "entretien.confirmer_moteur" : "entretien.confirmer", { prix: b.dataset.prix }) })) act("avion/entretien", { id: b.dataset.entretien }); });
  each("[data-acheter]", (b) => act("avion/acheter", { id: b.dataset.acheter }));
  each("[data-vendre]", async (b) => { if (await confirmer({ titre: tr("confirm.revendre") })) act("avion/vendre", { id: b.dataset.vendre }); });
  const fn = box.querySelector("#f-nuits"); if (fn) fn.onchange = () => (S.nuits = parseInt(fn.value, 10));
  on("#f-repos", () => reposAnime($("#f-repos"), S.nuits), box);
  box.querySelectorAll("[data-repos-choix]").forEach((b) => (b.onclick = () => {
    S.reposChoix = b.dataset.reposChoix;
    box.querySelectorAll("[data-repos-choix]").forEach((x) => x.classList.toggle("actif", x === b));
    const ok = box.querySelector("#f-repos-ok"); if (ok) ok.textContent = libRepos10(S.reposChoix);
  }));
  on("#f-repos-ok", () => { const [t, n] = (S.reposChoix || "nuit:1").split(":"); const v = parseInt(n, 10);
    if (t === "nuit") { S.nuits = v; reposAnime($("#f-repos-ok"), v); } else pauseAnimee($("#f-repos-ok"), v); }, box);
  on("#f-passeport", () => ouvrirPasseport(), box);
  box.querySelectorAll("[data-passeport]").forEach((b) => (b.onclick = () => ouvrirPasseport()));
  on("#f-pause2", () => pauseAnimee($("#f-pause2")), box);
  each("[data-standing]", (b) => act("standing", { id: b.dataset.standing }));
  each("[data-changer-avion]", async (b) => { const sp = S.snap.campagne.sponsor?.nom;
    if (await confirmer({ officiel: sp, titre: tr("confirm.changer_avion", { nom: b.querySelector("b").textContent }), texte: tr("confirm.changer_avion_d"), ok: tr("confirm.accepter") })) act("avion/changer", { id: b.dataset.changerAvion }); });
  each("[data-soin]", (b) => act("pilote/soin", { id: b.dataset.soin }));
  each("[data-auberge]", (b) => act("pilote/auberge", { actif: b.dataset.auberge === "1" }));
  each("[data-signer]", async (b) => { const o = (S.snap.campagne.offres_partenaires || []).find((x) => x.id === b.dataset.signer); if (!o) return;
    if (await confirmer({ officiel: o.nom, titre: tr("confirm.signer_partenaire", { nom: o.nom }), texte: `${esc(o.texte)}<br>${esc(tr("confirm.partenaire_d", { paiement: eur(o.paiement), duree: o.duree }))}` })) act("partenaire", { id: o.id }); });
  each("[data-signer-sp]", async (b) => { const s = (S.snap.campagne.offres_sponsors || []).find((x) => x.id === b.dataset.signerSp); if (!s) return;
    if (await confirmer({ officiel: s.nom, titre: tr("confirm.signer_sponsor", { nom: s.nom }), texte: `${esc(tr("confirm.sponsor_d", { avance: eur(s.avance), versement: eur(s.versement) }))}<br>${s.clauses.map((x) => `• ${esc(x.titre)} : ${esc(x.texte)}`).join("<br>")}` })) act("sponsor", { id: s.id }); });
  const fpr = box.querySelector("#f-pret"); if (fpr) fpr.oninput = () => (S.pret = parseFloat(fpr.value) || 0);
  on("#f-liq-retrait", () => { const o = $("#f-liq-montant").selectedOptions[0];
    confirmer({ titre: tr("liquide.confirm_retrait", { texte: o.dataset.texte, eur: o.value, frais: o.dataset.frais }) }).then((oui) => { if (oui) act("liquide/retrait", { valeur: +o.value }); }); }, box);
  on("#f-liq-change", () => act("liquide/change"), box);
  on("#f-pret-ok", async () => { if (await confirmer({ titre: tr("confirm.pret", { montant: eur(S.pret) }), texte: tr("confirm.pret_d") })) act("bureau/pret", { valeur: S.pret }); }, box);
  on("#f-sauv-oui", async () => { const sv = S.snap.campagne.bureau?.offre_sauvetage;
    if (await confirmer({ officiel: sv?.nom, titre: tr("confirm.sauvetage", { nom: sv?.nom || "" }), texte: (sv?.clauses || []).map((x) => "• " + esc(x)).join("<br>") })) act("bureau/sauvetage", { actif: true }); }, box);
  on("#f-sauv-non", () => act("bureau/sauvetage", { actif: false }), box);
  on("#f-comptes", () => ouvrirComptes(), box);
  on("#f-secours", () => ouvrirSecours(), box);
  on("#f-jc-acheter", () => act("avion/jerricans", { valeur: +($("#f-jc-n")?.value || 0) }), box);
  on("#f-jc-verser", () => act("avion/jerricans_verser", {}), box);
  on("#f-jc-abandon", () => act("avion/jerricans_abandon", {}), box);
  on("#f-village", () => act("pilote/village", { valeur: +($("#f-rations")?.value ?? 6) }), box);
  on("#f-convoi", async () => { const cv = S.snap.campagne.convoi;
    if (await confirmer({ titre: tr("confirm.convoi", { cout: eur(cv.cout), jours: cv.jours }) })) act("avion/convoi"); }, box);
  on("#f-faillite", async () => { if (await confirmer({ titre: tr("confirm.faillite"), texte: tr("confirm.definitif"), danger: true })) act("bureau/faillite"); }, box);
  each("[data-assurance]", (b) => act("bureau/assurance", { id: b.dataset.assurance, actif: b.dataset.actif === "1" }));
  each("[data-permis]", (b) => act("bureau/permis", { id: b.dataset.permis, actif: false }));
  each("[data-dedouane]", (b) => act("bureau/dedouanement", { id: b.dataset.dedouane }));
  on("#f-dd-ok", () => { const v = ($("#f-dd-icao")?.value || "").trim().toUpperCase(); if (v) act("bureau/dedouanement", { id: v }); }, box);
  each("[data-permis-urgent]", (b) => act("bureau/permis", { id: b.dataset.permisUrgent, actif: true }));
  each("[data-permis-attendre]", (b) => act("bureau/permis/attendre", { id: b.dataset.permisAttendre }));
  const repl = async () => { if (await confirmer({ officiel: S.snap.campagne.sponsor?.nom, titre: tr("confirm.replanifier"), texte: tr("confirm.replanifier_d") })) act("bureau/replanifier").then(chargerCalendrier); };
  on("#f-replanifier", repl, box); on("#f-replanifier2", repl, box);
  const fa = box.querySelector("#f-attente"); if (fa) fa.onchange = () => { S.attente = parseInt(fa.value, 10); chargerCalendrier(); };
  each("[data-filtre]", (b) => { S.filtre = b.dataset.filtre; rendreTout(true); });
  on("#f-renegocier", async () => { if (await confirmer({ officiel: S.snap.campagne.sponsor?.nom, titre: tr("confirm.renegocier"), texte: tr("confirm.renegocier_d"), ok: tr("confirm.envoyer") })) act("bureau/renegocier"); }, box);
  on("#f-abandon", async () => { if (await confirmer({ titre: tr("confirm.abandon"), texte: tr("confirm.definitif"), danger: true })) act("abandon"); }, box);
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
    if (!(await confirmer({ titre: tr("confirm.effacer_hist"), texte: tr("confirm.definitif"), danger: true }))) return;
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
  document.querySelectorAll("[data-diff]").forEach((b) => (b.onclick = () => { L_.diff = b.dataset.diff; recalculerTour(); }));
  // v0.10 : introduction, choix du tour et du continent, points à traiter liés à la carte
  // v0.10 : introduction plein écran (sans bandeau, rail ni panneau) ; la carte recule jusqu'à montrer chaque continent une seule fois
  const intro = !!$("#intro10");
  if (document.body.classList.contains("intro10") !== intro) {
    document.body.classList.toggle("intro10", intro);
    // pas de zones interdites, massifs ni déserts pendant l'introduction
    if (intro) carte.removeLayer(calqueGeo); else if (!carte.hasLayer(calqueGeo)) calqueGeo.addTo(carte);
    fondIntro(intro);
    carte.invalidateSize();
    if (!intro) { carte.options.zoomSnap = 0.25; }
  }
  if (intro) effacerTourCarte();
  if (intro && !brancherLancement.introVue) {
    brancherLancement.introVue = true;
    retirerDemarrage();
    carte.options.zoomSnap = 0.05;
    // carte fixe : vue d'emblée sur le monde entier, puis les contours se dessinent (pas de recul animé)
    carte.invalidateSize({ animate: false });
    carte.fitBounds(MONDE_VUE, { animate: false, padding: [0, 0] });
    fondIntro(true).then(() => setTimeout(() => fondIntro(true, true), 250));
  }
  document.querySelectorAll("[data-mode]").forEach((b) => (b.onclick = () => {
    const mode = b.dataset.mode; sonUI("section");
    $("#intro10")?.classList.add("sortie");
    setTimeout(() => {
      Object.assign(L_, { etape: 1, mode, continent: null, pays: [], apercu: null, boucle: null, exclus: [], annuler: [], edite: false, sponsor: null, taille: null });
      document.body.classList.remove("intro10"); carte.options.zoomSnap = 0.25; carte.invalidateSize({ animate: false });
      if (!carte.hasLayer(calqueGeo)) calqueGeo.addTo(carte); fondIntro(false);
      if (mode === "monde") carte.fitBounds(MONDE_VUE, { animate: false });   // le monde entier, une seule fois, sans zoom animé
      S.sigContenu = ""; rendreTout(true);
    }, 450);
  }));
  document.querySelectorAll("[data-continent]").forEach((b) => (b.onclick = () => {
    const k = (L_.continents || []).find((x) => x.id === b.dataset.continent);
    Object.assign(L_, { continent: b.dataset.continent, pays: [], apercu: null, boucle: null, exclus: [], annuler: [], edite: false, sponsor: null, taille: null });
    if (k?.centre) carte.flyTo(k.centre, k.zoom || 3, { duration: 1.2 });
    S.sigContenu = ""; rendreTout(true);
  }));
  on("#l-intro", () => { brancherLancement.introVue = false; Object.assign(L_, { etape: 0, apercu: null }); effacerTourCarte(); S.sigContenu = ""; rendreTout(true); });
  document.querySelectorAll("[data-taille]").forEach((b) => (b.onclick = async () => {
    const ap = L_.apercu; if (!ap?.taille || L_.calcul) return;
    const n = ap.route.etapes.length - 1, t = ap.taille, d = Number(b.dataset.taille);
    // certains nombres d'étapes n'existent pas pour une boucle donnée : on continue dans le même sens
    for (let v = n + d; v >= t.min && v <= t.max; v += d) {
      L_.taille = v; await nouveauTour(true);
      if (!L_.apercu || L_.apercu.route.etapes.length - 1 !== n) break;
    }
  }));
  on("#l-continent", () => { Object.assign(L_, { continent: null, pays: [], apercu: null }); effacerTourCarte(); S.sigContenu = ""; rendreTout(true); });
  document.querySelectorAll("[data-voir-etape]").forEach((b) => (b.onclick = () => montrerEtapeTour(parseInt(b.dataset.voirEtape, 10))));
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
    const r = await agir("/api/campagne", { avion: L_.avion, depart: L_.depart, difficulte: L_.diff, sponsor_id: L_.sponsor, pilote_nom: L_.pilote, boucle: L_.boucle, exclus: L_.exclus, continent: L_.mode === "continent" ? L_.continent : null });
    if (r) { S.forceNouvelle = false; S.routeId = null; S.segId = null; S.onglet = "itineraire"; S.cal = null; S.vue = "etape"; Object.assign(L_, { etape: 0, apercu: null }); }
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
  majDeroutements();
  if (c && c.statut === "en_cours" && !S.forceNouvelle) {
    if (c.id !== S.routeId) { S.routeId = c.id; S.route = await api("/api/route"); dernierePos = null; S.vue = "etape"; }
    const segKey = c.segment ? c.segment.index + (c.segment.choix || "") : "";
    const posKey = [c.position.icao, c.etape_suivante, c.phase, segKey, c.segment?.suivi.visites.length,
      (c.bureau?.permis || []).map((p) => p.code + p.etat).join(), (c.bureau?.dedouanements || []).filter((x) => x.demande).map((x) => x.icao).join(),
      // services des terrains (symboles et bulles de la carte) : redessiner s'ils changent (liquide en poche, serveur relancé…)
      JSON.stringify(c.services || {})].join("|");   // permis obtenu : icônes 📄 de la carte à jour
    if (posKey !== dernierePos) {
      if (dernierePos && dernierePos.split("|")[0] !== posKey.split("|")[0]) S.destChoisie = null;   // nouvelle position : choix remis à zéro
      dernierePos = posKey;
      if (c.phase !== "vol") S.dest = await api("/api/destinations");
      dessinerTour(S.route, c.etape_suivante, null); dessinerSegment(); dessinerPosition(); majDevDest();
      $("#vue-carte").hidden = S.onglet === "calendrier";
      if (S.onglet === "calendrier") $("#legende-carte").hidden = true;
      if (c.segment && S.segId !== c.segment.index) { S.segId = c.segment.index; S.vue = "etape"; cadrer(); }
      if (S.onglet === "calendrier" || S.cal) chargerCalendrier();
      S.sigPhase = ""; S.sigContenu = "";
    }
  } else if (c && c.statut !== "en_cours" && !S.forceNouvelle) { dessinerSegment(); }
  dessinerAvion(c && c.statut === "en_cours" ? snap.tel : null);
  // nouveau leg validé : popup du rapport (pas au premier chargement de la page)
  const dernier = c?.legs?.length ? c.legs[c.legs.length - 1] : null;
  if (S.dernierLegVu === undefined) S.dernierLegVu = dernier?.numero || 0;
  else if (dernier && dernier.numero > S.dernierLegVu) {
    S.dernierLegVu = dernier.numero;
    const re = (c.rapports_etape || []).find((x) => x.dernier_leg === dernier.numero);   // étape fixe : son rapport remplace celui du leg
    if (re) ouvrirRapportEtape(re); else if (dernier.finances) ouvrirRapportLeg(dernier);
  }
  await rendreTout();
  if (!S.premierRendu || (S.lancementEnCours && c && c.statut === "en_cours" && !S.forceNouvelle)) {
    S.premierRendu = true; S.lancementEnCours = false; chargement(null);
  }
}
// bouton « Quitter » : sauvegarde, arrêt du serveur, puis écran de fin (l'onglet peut être fermé)
async function quitterAppli() {
  const vol = S.snap?.campagne?.phase === "vol";
  if (!(await confirmer({ titre: tr("confirm.quitter"), texte: vol ? tr("confirm.quitter_vol") : "" }))) return;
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
  const att = (l.atterrissages || []).map((a) => `<span class="tag ${Math.abs(a.vz_fpm) > seuil ? "danger" : Math.abs(a.vz_fpm) <= 150 ? "ok" : ""}" title="Taux de chute au contact, mesuré par le simulateur">${Math.abs(a.vz_fpm)} fpm · ${a.g} G${a.icao ? " · " + esc(a.icao) : ""}</span>`).join(" ") || "—";
  const kv = [["Distance", `${n0(l.distance_nm)} NM`], ["Temps bloc", hm(l.duree_h)], ["Temps de vol", hm(l.air_h || 0)],
    ["Vitesse moyenne", l.vitesse_moy_kt ? `${n0(l.vitesse_moy_kt)} kt` : "—"], ["Altitude max", `${n0(l.alt_max)} ft`], ["Facteur de charge max", `${l.g_max} G`],
    ["Carburant utilisé", vol(l.carburant_l)], ["Consommation", l.conso_l_h ? `${uCarb() === "gal" ? (l.conso_l_h / GAL_L).toFixed(1) + " gal" : l.conso_l_h + " L"}/h` : "—"],
    ["Carburant restant", l.carburant_restant_l != null ? vol(l.carburant_restant_l) : "—"],
    ["Fatigue", l.fatigue ? `${l.fatigue[0]} → ${l.fatigue[1]}${(l.meteo_causes || []).length ? ` (météo difficile : ${l.meteo_causes.join(", ")})` : ""}` : "—"]].map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("");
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
// rapport d'étape fixe : bilan du segment, avec le rapport du dernier leg (il le remplace à l'arrivée)
function rapportEtape(r) {
  const c = S.snap.campagne;
  const l = (c.legs || []).find((x) => x.numero === r.dernier_leg);
  const d = r.delta || {};
  const sgn = (v, unite = "") => v == null ? "—" : `${v > 0 ? "+" : ""}${String(v).replace(".", ",")}${unite}`;
  const statutObj = (o) => ({ en_cours: "en cours", reussi: "réussi", echoue: "manqué", differe: "en attente", sans_objet: "sans objet" })[o.statut] || o.statut;
  const ligneArgent = (x) => `<div class="rap-l"><span>${esc(x.categorie)}</span><b class="${x.montant < 0 ? "neg" : ""}">${eur(x.montant)}</b></div>`;
  const somme = (l) => l.reduce((a, x) => a + x.montant, 0);
  const titreSec = (txt) => `<h4 class="rap-titre">${txt}</h4>`;
  const kv = [["Itinéraire", esc(r.itineraire)], ["Legs", r.nb_legs], ["Distance", `${n0(r.distance_nm)} NM`], ["Heures de vol", hm(r.heures)],
    ["Carburant", `${vol(r.carburant_l)}${r.estime_l ? ` / estimé ${vol(r.estime_l)}` : ""}`],
    ["Touchers", r.touchers.map((v) => `<span class="tag ${v > r.seuil_dur_fpm ? "danger" : v <= 150 ? "ok" : ""}">${v}</span>`).join(" ") || "—"],
    ["Escales sautées", r.escales_sautees.length ? r.escales_sautees.map(esc).join(", ") : "aucune"]].map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("");
  // rendez-vous : titre et bilan sur deux lignes à gauche, statut compact à droite
  const rdv = r.rendezvous.map((x) => `<div class="entree rdv-rap"><span class="rdv-txt"><b>${esc(x.titre)}</b><small>${esc(x.icao)} le ${jjmm(x.date)}${x.bilan ? ` · ${esc(x.bilan)}` : ""}</small></span><span class="tag ${x.statut === "honore" ? "ok" : x.statut === "manque" ? "danger" : ""}">${x.statut === "honore" ? "honoré" : x.statut === "manque" ? "manqué" : x.statut === "excuse" ? "reporté (météo)" : "prévu"}</span></div>`).join("");
  const lettres = r.courriers.map((x) => `<button class="courrier-ligne" data-courrier="${x.id}"><span class="enveloppe">✉</span><span class="txt"><b>${esc(x.objet)}</b><small>${esc(x.sponsor)}</small></span></button>`).join("");
  return `<div class="rapport-leg rapport-etape"><div class="phase-etat"><span class="pastille"></span>Rapport d'étape fixe ${r.index}</div>
    <h3 style="margin:4px 0 2px">${esc(r.de)} → ${esc(r.vers)} <small style="font-weight:400;color:var(--texte-2)">${esc(r.vers_nom)}</small></h3>
    <div class="bandeau ${r.retard_j > 1 ? "alerte" : "ok"}">${jjmm(r.date)} · ${r.retard_j > 0 ? `${r.retard_j} jour${r.retard_j > 1 ? "s" : ""} de retard sur le planning` : r.retard_j < 0 ? `${-r.retard_j} jour${r.retard_j < -1 ? "s" : ""} d'avance` : "à l'heure"}</div>
    ${r.objectif ? `<div class="bandeau ${r.objectif.statut === "reussi" ? "ok" : r.objectif.statut === "echoue" ? "alerte" : ""}">🎯 ${esc(r.objectif.titre)} · ${statutObj(r.objectif)}${r.objectif.detail ? ` (${esc(r.objectif.detail)})` : ""}</div>` : ""}
    ${titreSec(tr("rapport.sec_vol"))}<dl class="kv">${kv}</dl>
    ${titreSec(tr("rapport.sec_image"))}${d.followers == null && d.notoriete == null && d.serieux == null ? `<div class="note">${tr("rapport.sans_delta")}</div>` : `<div class="chiffres trois"><div><div class="lbl">Followers</div><div class="val">${sgn(d.followers)}</div></div><div><div class="lbl">Notoriété</div><div class="val">${sgn(d.notoriete)}</div></div><div><div class="lbl">Sérieux</div><div class="val">${sgn(d.serieux)}</div></div></div>`}
    ${titreSec(tr("rapport.sec_finances"))}
    <div class="rap-fin">
      <div class="rap-col"><div class="rap-sous">${tr("rapport.recettes")}</div>${r.recettes.map(ligneArgent).join("") || '<div class="note">—</div>'}<div class="rap-l rap-tot"><span>${tr("rapport.total")}</span><b>${eur(somme(r.recettes))}</b></div></div>
      <div class="rap-col"><div class="rap-sous">${tr("rapport.depenses")}</div>${r.depenses.map(ligneArgent).join("") || '<div class="note">—</div>'}<div class="rap-l rap-tot"><span>${tr("rapport.total")}</span><b class="neg">${eur(somme(r.depenses))}</b></div></div>
    </div>
    <div class="rap-bilan"><div><span>${tr("rapport.bilan")}</span><b class="${r.bilan_eur < 0 ? "neg" : "pos"}">${r.bilan_eur > 0 ? "+" : ""}${eur(r.bilan_eur)}</b></div><div><span>${tr("rapport.tresorerie")}</span><b>${eur(r.tresorerie)}</b></div></div>
    ${rdv ? `${titreSec(tr("rapport.sec_rdv"))}${rdv}` : ""}
    ${lettres ? `${titreSec(tr("rapport.sec_courrier"))}<div class="courriers">${lettres}</div>` : ""}
    ${l ? `<details class="dernier-leg"><summary>Dernier leg : ${esc(l.de)} → ${esc(l.vers)} (rapport complet)</summary>${rapportLeg(l).replace(/<div class="ligne" style="margin-top:12px">.*?<\/div><\/div>$/s, "</div>")}</details>` : ""}
    <div class="ligne" style="margin-top:12px"><button class="primaire" id="f-rapport-ok">OK</button></div></div>`;
}
function ouvrirRapportEtape(r) {
  modale(rapportEtape(r));
  const b = $("#f-rapport-ok"); if (b) b.onclick = () => ($("#modale").hidden = true);
  $("#modale-boite").querySelectorAll("[data-courrier]").forEach((x) => (x.onclick = () => {
    const l = (S.snap.campagne.courriers || []).find((y) => y.id === x.dataset.courrier); if (l) ouvrirCourrier(l);
  }));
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
// copies de secours de la partie : liste et restauration
async function ouvrirSecours() {
  let l; try { l = await api("/api/secours"); } catch (e) { return; }
  const lignes = l.map((s) => s.lisible
    ? `<div class="clause"><span><b>${esc(s.enregistree.replace("T", " "))}</b><small>Jour du tour ${esc((s.horloge || "").slice(0, 10))} · à ${esc(s.position)} · ${s.legs} leg(s) · étape ${s.etape} · ${eur(s.tresorerie)}${s.nom.includes("avant-restauration") ? " · partie remplacée lors d'une restauration" : ""}</small></span>
       <span><button data-restaurer="${esc(s.nom)}">Restaurer</button></span></div>`
    : `<div class="clause"><span><b>${esc(s.nom)}</b><small>Copie illisible</small></span></div>`).join("") || '<div class="note">Aucune copie pour l\'instant.</div>';
  modale(`<h2 style="margin-top:0">Sauvegardes de secours</h2><div class="note">Restaurer remplace la partie en cours par la copie choisie (la partie actuelle est d'abord copiée à son tour).</div>${lignes}
    <div class="ligne" style="justify-content:flex-end"><button onclick="document.getElementById('modale').hidden=true">Fermer</button></div>`);
  $("#modale-boite").querySelectorAll("[data-restaurer]").forEach((b) => (b.onclick = async () => {
    if (!(await confirmer({ titre: tr("confirm.restaurer"), texte: tr("confirm.restaurer_d"), danger: true }))) return;
    try { await api("/api/secours/restaurer", { action: "restaurer", valeur: b.dataset.restaurer }); } catch (e) { return; }
    $("#modale").hidden = true; toast("Copie de secours restaurée.", true); S.sigPhase = S.sigContenu = ""; S.routeId = null;
  }));
}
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
function pauseAnimee(btn, h = 2) {
  return actionTemps(btn, { nom: "pause", body: { valeur: h }, icone: "🕑", texte: "Pause en cours…",
    bilan: (a, b) => `Pause de ${h} h : fatigue ${n0(a.fatigue)} → ${n0(b.fatigue)}${b.alimentation > a.alimentation + 0.5 ? `, alimentation ${n0(a.alimentation)} → ${n0(b.alimentation)}` : ""}.` });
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
  "#v-horloge": "Heure locale à la position de l'avion, selon l'horloge du tour (pas celle du PC). Cliquer pour recaler l'heure du simulateur dessus.",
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
  "[data-acheter]": "Acheter cet équipement (masse ajoutée au chargement).",
  "[data-vendre]": "Revendre cet équipement.",
  "[data-standing]": "Niveau de logement et de repas : coût par nuit, récupération, risque de maladie.",
  "[data-auberge]": "Terrain sans hébergement : nuit dans l'avion (pas de temps perdu, repas sur les provisions) ou à l'auberge du village tout proche (meilleure nuit, repas compris, mais marche aller-retour).",
  "[data-changer-avion]": "Appareil de la flotte du sponsor : proposé à l'étape fixe si les consignes sont respectées et le sérieux suffisant. L'appareil rendu garde son état.",
  ".meteo-ligne": "METAR actuel et, à l'arrivée, prévision TAF à l'heure estimée. Par mauvais temps (IFR), le vol n'est possible que vers une piste dotée d'une approche aux instruments.",
  "#b-derout": "Terrains de déroutement autour de l'avion, à portée du carburant restant : boule jaune (gris : hors de portée). Un clic sur un terrain donne distance, cap, piste, carburant, approche IFR et météo.",
  "[data-soin]": "Traitement de la maladie : repos seul (lent, risque d'aggravation), médecin local, hôpital (étapes fixes et terrains équipés), évacuation sanitaire (maladie grave), ou repartir malade.",
  "#f-jc-acheter": "Ajouter des bidons de 20 L et remplir tous les bidons à bord, au prix local du carburant. Leur masse s'ajoute au chargement à faire dans le sim.",
  "#f-jc-verser": "Vider les jerricans dans les réservoirs : 15 min et un peu de fatigue par bidon. Appliqué au sim au départ du leg suivant.",
  "#f-jc-abandon": "Laisser sur place les bidons vides, pour gagner leur masse.",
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

// fenêtre « À propos » (clic sur le titre)
function ouvrirAPropos() {
  const m = S.meta || {};
  modale(`<div class="apropos"><div class="apropos-titre">FLY AROUND THE WORLD <span>v${esc(m.version || "?")}</span></div>
    <div class="apropos-mot">
      <p>En 2021, à 19 ans, Zara Rutherford s'élance pour un tour du monde en solitaire aux commandes d'un ULM, le Shark UL. Depuis, une envie ne m'a plus quitté : refaire ce voyage dans Flight Simulator, sur les traces de son itinéraire.</p>
      <p>Il manquait pourtant la carotte qui donne envie d'aller au bout d'un si long périple. Avec l'aide de Claude, l'idée est devenue une application : des objectifs à atteindre, un avion, un pilote et un budget à gérer, des contraintes à déjouer, étape après étape.</p>
      <p>J'ai pris beaucoup de plaisir à la concevoir, et plus encore à parcourir le monde avec. J'espère qu'il en sera de même pour vous. Bon vol ! :)</p>
      <p><a href="https://flyzolo.com/" target="_blank" rel="noopener">FlyZolo – Youngest Woman Solo ↗</a></p>
    </div>
    <dl class="kv"><dt>Version</dt><dd>${esc(m.version || "?")}${m.exe ? " (exe)" : ""}${m.mock ? " · simulateur bouchon" : ""}</dd>
      <dt>Parties</dt><dd class="chemin">${esc(m.dossier_parties || "")}</dd>
      <dt>Mise à jour</dt><dd id="maj-zone"><button class="petit" id="f-maj">Rechercher une mise à jour</button></dd>
      <dt><label for="f-son">Effets sonores</label></dt><dd><input type="checkbox" id="f-son" ${SON.coupe ? "" : "checked"} style="margin:0;vertical-align:middle"></dd></dl>
    <h3>Données et services</h3>
    <ul class="note">
      <li>Météo réelle (METAR, TAF) : aviationweather.gov (NOAA)</li>
      <li>Fond de carte : © contributeurs OpenStreetMap · affichage Leaflet</li>
      <li>Localités : GeoNames (CC BY 4.0)</li>
      <li>Aérodromes : MSFS 2024</li>
      <li>Liaison simulateur : SimConnect</li>
    </ul>
    <p class="note">Les personnages, sponsors et marques du jeu sont fictifs.</p>
    <div class="ligne" style="justify-content:flex-end"><button onclick="document.getElementById('modale').hidden=true">Fermer</button></div></div>`);
  $("#f-maj").onclick = () => verifierMaj(true);
  if (S.maj?.disponible) afficherMaj(S.maj);
  $("#f-son").onchange = (e) => { SON.coupe = !e.target.checked; stocker("atw-son", SON.coupe ? "0" : "1"); if (!SON.coupe) sonUI("succes"); };
}

// =================================================================== v0.10 : mises à jour (releases GitHub)
async function verifierMaj(force) {
  const z = $("#maj-zone"); if (z) z.innerHTML = '<span class="note">Recherche…</span>';
  let r; try { r = await api("/api/maj" + (force ? "?force=true" : "")); } catch (e) { r = { erreur: "Vérification impossible." }; }
  S.maj = r; majBadge(); if (z) afficherMaj(r);
  return r;
}
function majBadge() { $("#marque").classList.toggle("maj-dispo", !!S.maj?.disponible); }
function afficherMaj(r) {
  const z = $("#maj-zone"); if (!z) return;
  if (r.erreur) { z.innerHTML = `<span class="note">${esc(r.erreur)}</span> <a href="${esc(r.page || "")}" target="_blank" rel="noopener">Voir sur GitHub ↗</a>`; return; }
  if (!r.disponible) { z.innerHTML = `<span class="maj-ok">✓ Tu as la dernière version (${esc(r.installee)}).</span> <button class="lien" id="f-maj">Vérifier à nouveau</button>`; $("#f-maj").onclick = () => verifierMaj(true); return; }
  z.innerHTML = `<div class="maj-dispo-boite"><b>Version ${esc(r.version)} disponible</b>${r.date ? ` <small>· publiée le ${esc(r.date)}</small>` : ""}
    ${r.notes ? `<div class="maj-notes">${esc(r.notes)}</div>` : ""}
    <div class="ligne">${r.exe && r.zip ? `<button class="primaire" id="f-maj-installer">Installer et redémarrer</button>` : ""}
      <a href="${esc(r.page)}" target="_blank" rel="noopener">${r.exe ? "Voir sur GitHub ↗" : "Télécharger sur GitHub ↗"}</a></div>
    ${r.exe ? '<div class="note">La partie est sauvegardée avant la mise à jour ; elle n\'est pas modifiée.</div>' : '<div class="note">Version lancée depuis les fichiers Python : mise à jour à faire à la main.</div>'}</div>`;
  const b = $("#f-maj-installer");
  if (b) b.onclick = async () => {
    b.disabled = true; b.textContent = "Téléchargement…";
    try { await api("/api/maj/installer", {}); } catch (e) { b.disabled = false; b.textContent = "Installer et redémarrer"; toast(e.message || String(e)); return; }
    S.quitte = true;
    modale(`<div class="apropos"><div class="apropos-titre">Mise à jour vers la ${esc(r.version)}</div><p>L'appli se ferme, installe la nouvelle version puis se relance dans un nouvel onglet. Tu peux fermer celui-ci.</p></div>`);
  };
}

(async function init() {
  chargementEtapes([["Chargement de l'appli…", "Connexion au serveur"], ["Chargement de l'appli…", "Aérodromes, route et campagne"], ["Chargement de l'appli…", "Carte et contraintes géographiques"]]);
  try { S.meta = await api("/api/meta"); } catch (e) { retirerDemarrage(); chargement("Serveur injoignable", "Lancer run.py puis recharger la page (F5)."); clearInterval(chargement.t); return; }
  chargerImagesStars(); chargerImagesSponsors();
  $("#v-version").textContent = S.meta.version ? "v" + S.meta.version : "";
  $("#marque").onclick = ouvrirAPropos;
  // clic sur l'heure locale : l'heure du simulateur est recalée sur celle du jeu
  const jh = $("#j-horloge");
  jh.title = "Cliquer pour recaler l'heure du simulateur sur celle du jeu";
  jh.onclick = async () => { if (!S.snap?.sim?.connecte) return toast("Simulateur non connecté."); await act("sim/heure", {}); toast("Heure du simulateur recalée.", true); };
  $("#btn-quitter").onclick = quitterAppli;
  // recherche discrète d'une mise à jour au démarrage : pastille sur le titre et message si une version plus récente existe
  setTimeout(async () => { const r = await verifierMaj(false); if (r?.disponible) toast(`Version ${r.version} disponible : clic sur le titre FLY AROUND THE WORLD pour l'installer.`, true); }, 4000);
  if (S.meta.mock) brancherDev();
  rendreOnglets(true);
  connecter();
})();

// jauges Liquide et Permis de la barre du haut : ouvrent l'onglet Bureau
// v0.8 : toutes les jauges renvoient à leur onglet ; Liquide et Permis ouvrent seulement leur section du Bureau
document.querySelectorAll("[data-onglet-barre]").forEach((b) => (b.onclick = () => {
  if (S.snap?.campagne?.statut !== "en_cours") return;
  if (b.dataset.secSeul) allerSection(`${b.dataset.ongletBarre}:${b.dataset.secSeul}`, true); else allerOnglet(b.dataset.ongletBarre);
}));

// légende de la carte (symboles des terrains)
$("#b-legende").onclick = () => { const l = $("#legende-carte"); l.hidden = !l.hidden; if (!l.hidden) l.innerHTML = legendeCarteHtml(); $("#b-legende").classList.toggle("actif", !l.hidden); };
