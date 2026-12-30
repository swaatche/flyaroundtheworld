"use strict";
// Panneau de droite (v0.7) : trajet, voyants « peut-on partir ? », file « À traiter », renvois vers les sections.
// Le haut répond d'abord à « puis-je partir, et sinon, que faire ? » ; le détail reste dans les onglets.

/** Trajet : départ, fil (distance, durée ou avancement), arrivée. versHtml peut contenir un <select> superposé. */
function trajetHtml(de, deNom, versHtml, versNom, milieu) {
  return `<div class="trajet"><div class="tj-de"><div class="tj-code">${de}</div><div class="tj-nom">${esc(deNom || "")}</div></div>
    <div class="tj-fil"><span>${milieu || ""}</span></div>
    <div class="tj-vers">${versHtml}<div class="tj-nom">${esc(versNom || "")}</div></div></div>`;
}

// ---------------------------------------------------------------- voyants
S.voyant = null;   // voyant ouvert (détail affiché, tâches liées éclairées)
function voyantsSol(c, dest) {
  const total = c.carburant_total_l || 0; const e = estimLeg(c);
  const ici = carbuInfo(c.position.icao), la = carbuInfo(dest);
  // météo
  const vd = verdictVol(c, dest); const mo = S.meteo[c.position.icao]?.d, md = dest ? S.meteo[dest]?.d : null;
  const douteux = [mo, md].some((d) => d && (d.defavorable || d.categorie === "MVFR")) || !!md?.taf?.tempo_imc;
  const meteo = { cle: "meteo", nom: tr("voyant.meteo"), etat: !vd.ok ? "rouge" : douteux ? "ambre" : mo || md ? "vert" : "",
    sous: `${mo?.categorie || "?"} · ${md?.categorie || "?"}`, detail: blocMeteo(c, dest) };
  // carburant
  const vide = total < 1;
  const manque = e && !e.ok ? e.besoin - total : 0;
  const carbu = { cle: "carbu", nom: tr("voyant.carburant"), etat: vide || manque > 0 ? "rouge" : (ici && !ici.dispo) || (la && la.dispo === false) ? "ambre" : "vert",
    sous: vide ? tr("voyant.vide") : manque > 0 ? "−" + vol(manque) : e ? tr("voyant.marge", { v: vol(total - e.besoin) }) : vol(total),
    detail: `${blocEstimLeg(c)}${la && la.dispo === false ? `<div class="note">${esc(tr("voyant.pas_carbu_dest", { icao: dest, raison: la.raison || "" }))}</div>` : ""}<div class="ligne"><button data-sec-go="avion:carburant">${tr("voyant.ouvrir_carburant")}</button></div>` };
  // papiers : contrôle aux frontières, permis, liquide
  const an = c.anticipation || []; const cp = c.controle_passeport;
  const dl = la?.liquide && !la.liquide.suffisant;
  const nPap = an.length + (cp ? 1 : 0) + (dl && !an.some((x) => x.type === "liquide") ? 1 : 0);
  const pap = { cle: "papiers", nom: tr("voyant.papiers"), etat: cp || an.some((x) => x.niveau === "tard") || dl ? "rouge" : nPap || c.liquide?.exige_ici ? "ambre" : "vert",
    sous: nPap ? tr("voyant.a_prevoir", { n: nPap }) : tr("voyant.en_regle"),
    detail: nPap || c.liquide?.exige_ici ? `<div class="note">${tr("voyant.papiers_detail")}</div>` : `<div class="note">${tr("voyant.papiers_ok")}</div>` };
  // pilote
  const p = c.pilote; const sf = c.seuils_fatigue || { alerte: 70, interdit: 90 };
  const pil = { cle: "pilote", nom: tr("voyant.pilote"), etat: !c.apte || p.maladie?.choix ? "rouge" : p.fatigue >= sf.alerte || p.alimentation < 20 || p.maladie ? "ambre" : "vert",
    sous: !c.apte ? tr("voyant.inapte") : tr("voyant.fatigue", { n: Math.round(p.fatigue) }),
    detail: `<div class="note">${esc(tr("voyant.pilote_detail", { sante: Math.round(p.sante), moral: Math.round(p.moral), fatigue: Math.round(p.fatigue), alim: Math.round(p.alimentation), alerte: sf.alerte, interdit: sf.interdit }))}</div>` };
  return [meteo, carbu, pap, pil];
}
function voyantsHtml(vs) {
  const ouvert = vs.find((v) => v.cle === S.voyant);
  return `<div class="voyants" role="group" aria-label="${esc(tr("voyant.groupe"))}">${vs.map((v) => `<button class="voyant ${v.etat}" data-voyant="${v.cle}" aria-expanded="${v.cle === S.voyant}">${esc(v.nom)}<small>${esc(v.sous)}</small></button>`).join("")}</div>
    ${ouvert ? `<div class="detail-voyant">${ouvert.detail}</div>` : ""}`;
}

// ---------------------------------------------------------------- file « À traiter »
/** Tâches au sol, de la plus urgente à la moins urgente : { cle (voyant lié), niv : rouge | ambre | info, t, d, btn }. */
function tachesSol(c, dest) {
  const L = []; const pe = c.prochaine_escale; const seg = c.segment;
  const add = (cle, niv, t, d, btn = "") => L.push({ cle, niv, t, d, btn });
  const go = (cible, txt) => `<button class="petit" data-sec-go="${cible}">${txt}</button>`;
  if (c.moteur_hors_rituel) add("carbu", "rouge", tr("tache.moteur"), tr("tache.moteur_d"));
  if (c.blocage) add("meteo", "rouge", c.blocage.titre, tr("tache.blocage_d", { date: jjmm(c.blocage.fin) }), `<button class="petit" id="f-attendre">${tr("tache.attendre")}</button>`);
  const cp = c.controle_passeport;
  if (cp) add("papiers", "rouge", tr("passeport.presenter"), cp.infraction ? tr("passeport.bandeau_infraction", { pays: cp.pays, amende: cp.amende }) : tr("passeport.bandeau", { pays: cp.pays, service: cp.service }), `<button class="petit" id="f-pp-bandeau">${tr("tache.presenter")}</button>`);
  const m = c.pilote.maladie;
  if (m?.choix) add("pilote", "rouge", tr("tache.malade", { nom: m.nom, gravite: m.gravite }), tr("tache.malade_d"), go("pilote", tr("tache.soigner")));
  else if (!c.apte) add("pilote", "rouge", tr("tache.inapte"), tr("tache.inapte_d"), go("pilote", tr("tache.voir")));
  if (seg?.choix) {
    const total = c.carburant_total_l || 0; const e = estimLeg(c); const ici = carbuInfo(c.position.icao);
    const vend = !ici || ici.dispo;
    if (total < 1) add("carbu", "rouge", tr("tache.vide"), vend ? tr("tache.vide_d") : tr("tache.sans_carbu_d", { raison: ici.raison || "" }), go("avion:carburant", tr("tache.plein")));
    else if (e && !e.ok) add("carbu", "rouge", tr("tache.manque", { v: vol(e.besoin - total) }), tr("tache.manque_d", { besoin: vol(e.besoin), bord: vol(total), dest: e.dest }), go("avion:carburant", vend ? tr("tache.plein") : tr("tache.voir")));
    if (ici && !ici.dispo && total >= 1) add("carbu", "ambre", tr("tache.sans_carbu", { icao: c.position.icao }), (ici.raison || "") + (c.convoi?.possible ? " · " + tr("tache.convoi", { j: c.convoi.jours, cout: eur(c.convoi.cout) }) : ""), go("avion:carburant", tr("tache.voir")));
  }
  const permis = c.bureau?.permis || [];
  (c.anticipation || []).forEach((x) => {
    if (x.type === "permis") {
      const pm = permis.find((p) => p.nom === x.pays);
      add("papiers", x.niveau === "tard" ? "rouge" : "ambre", tr("tache.permis", { pays: x.pays }), x.texte,
        pm && c.phase === "sol" && !["demande", "obtenu"].includes(pm.etat) ? `<button class="petit" data-permis-tache="${esc(pm.code)}">${tr("tache.demander")}</button>` : go("bureau:permis", tr("tache.voir")));
    } else add("papiers", x.niveau === "tard" ? "rouge" : "ambre", tr("tache.liquide", { devise: x.devise || "" }), x.texte, go("bureau:liquide", c.liquide?.distributeur ? tr("tache.retirer") : tr("tache.voir")));
  });
  const la = carbuInfo(dest)?.liquide;
  if (la && !la.suffisant && !(c.anticipation || []).some((x) => x.type === "liquide")) add("papiers", "rouge", tr("tache.liquide_dest", { icao: dest }), tr("liquide.bandeau_dest", { icao: dest, besoin: la.texte, en_poche: la.en_poche }), go("bureau:liquide", tr("tache.voir")));
  else if (c.liquide?.exige_ici && !(c.anticipation || []).some((x) => x.type === "liquide")) add("papiers", "info", tr("tache.liquide_ici", { icao: c.position.icao }), tr("liquide.bandeau_ici", { icao: c.position.icao, en_poche: (c.liquide.porte_monnaie.find((x) => x.devise === c.liquide.devise) || { texte: "0" }).texte }), go("bureau:liquide", tr("tache.voir")));
  if (seg?.choix && S.destChoisie && S.destChoisie !== pe?.icao) add("route", "ambre", tr("tache.saut"), tr("tache.saut_d"));
  if (c.objectif_differe) add("route", "info", tr("tache.objectif_differe", { titre: c.objectif_differe.obj.titre }), "");
  const ordre = { rouge: 0, ambre: 1, info: 2 };
  return L.sort((a, b) => ordre[a.niv] - ordre[b.niv]);
}
function fileTachesHtml(L) {
  if (!L.length) return "";
  return `<div class="file-taches"><div class="ft-titre">${tr("tache.titre")} <span class="n">${L.length}</span></div>
    ${L.map((x) => `<div class="tache ${x.niv} ${S.voyant && S.voyant === x.cle ? "eclaire" : ""}"><span class="bord"></span><div><div class="t">${esc(x.t)}</div>${x.d ? `<div class="d">${esc(x.d)}</div>` : ""}</div>${x.btn}</div>`).join("")}</div>`;
}

// ---------------------------------------------------------------- renvois : onglet + section ouverte et visible
function allerSection(cible, seul = false) {   // seul : les autres sections de l'onglet sont refermées
  const [o, s] = cible.split(":");
  if (s) { S.secs[s] = true; }
  allerOnglet(o);
  if (s) requestAnimationFrame(() => {
    const d = document.querySelector(`#contenu details[data-sec="${s}"]`); if (!d) return;
    if (seul) document.querySelectorAll("#contenu details.sec").forEach((x) => { if (x !== d && !x.contains(d) && !d.contains(x)) x.open = false; });
    d.open = true; d.scrollIntoView({ block: "start", behavior: "smooth" });
  });
}
function brancherPanneau() {
  document.querySelectorAll("#phase [data-voyant]").forEach((b) => (b.onclick = () => { S.voyant = S.voyant === b.dataset.voyant ? null : b.dataset.voyant; S.sigPhase = ""; rendreTout(true); }));
  document.querySelectorAll("#phase [data-sec-go]").forEach((b) => (b.onclick = () => allerSection(b.dataset.secGo)));
  document.querySelectorAll("#phase [data-permis-tache]").forEach((b) => (b.onclick = () => act("bureau/permis", { id: b.dataset.permisTache, actif: false })));
}

// ---------------------------------------------------------------- pastilles des onglets
function majPastille(onglet, n, orange) {
  const b = document.querySelector(`#onglets [data-o="${onglet}"] i`); if (!b) return;
  let p = b.querySelector(".pastille-onglet");
  if (!n) { p?.remove(); return; }
  if (!p) { p = document.createElement("span"); p.className = "pastille-onglet"; b.appendChild(p); }
  p.classList.toggle("orange", !!orange);
  if (p.textContent !== String(n)) { if (n > (parseInt(p.textContent) || 0)) sonUI(orange ? "notif" : "alerte"); p.textContent = String(n); }
}
function majPastilleAvion(c) {
  if (!c) return;
  const m = c.mecanique || {};
  const n = (m.pannes || []).length + (m.systemes || []).filter((s) => s.defaut && !s.panne).length + (c.phase === "sol" && (c.carburant_total_l || 0) < 1 ? 1 : 0);
  majPastille("avion", n, !(m.pannes || []).length);
}

// ---------------------------------------------------------------- Affaires (ex-Bureau) et Carnet (ex-Journal)
function tabAffaires(c) {
  const l = c.liquide; const poche = l ? (l.porte_monnaie.find((x) => x.devise === l.devise) || { texte: `0 ${l.symbole}` }).texte : "—";
  const anL = (c.anticipation || []).some((x) => x.type === "liquide");
  return `<div class="argent"><div><div class="lbl">${tr("affaires.tresorerie")}</div><div class="val ${c.tresorerie < 0 ? "neg" : ""}">${eur(c.tresorerie)}</div></div>
    <div><div class="lbl">${tr("affaires.liquide")}</div><div class="val ${anL ? "serre" : ""}">${esc(poche)}</div></div></div>
    ${tabBureau(c)}`;
}
function tabCarnet(c) {
  return tabJournal(c);   // v0.8 : passeport accessible depuis l'onglet Pilote uniquement
}

// ---------------------------------------------------------------- v0.8 : afficheur à palettes (FIDS) du titre de la Route
// Chaque caractère est une palette ; à chaque ouverture de l'onglet Route, les palettes basculent sur des caractères au
// hasard puis s'arrêtent une à une, de gauche à droite, sur le texte final. Les re-rendus suivants restent figés.
const FIDS_JEU = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
function fidsHtml(txt, titre) {
  const cases = [...String(txt).toUpperCase()].map((ch) => ch === " " ? '<span class="fids-blanc"></span>'
    : `<span class="fids-pal" data-c="${esc(ch)}"><span>${esc(ch)}</span></span>`).join("");
  return `<span class="fids" title="${esc(titre || txt)}" aria-label="${esc(titre || txt)}">${cases}</span>`;
}
// claquement des palettes : bruit bref filtré, synthétisé (Web Audio), limité à un clic toutes les ~20 ms quel que soit
// le nombre de palettes qui basculent ensemble. Le navigateur n'autorise le son qu'après un premier clic dans la page.
const FIDS_SON = { ctx: null, buf: null, dernier: 0 };
function fidsClic() {
  if (SON.coupe) return;
  try {
    if (!FIDS_SON.ctx) {
      const AC = window.AudioContext || window.webkitAudioContext; if (!AC) return;
      const ctx = FIDS_SON.ctx = new AC();
      const n = Math.floor(ctx.sampleRate * 0.03); const buf = FIDS_SON.buf = ctx.createBuffer(1, n, ctx.sampleRate); const d = buf.getChannelData(0);
      for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / n, 6);   // attaque sèche, extinction rapide
    }
    const ctx = FIDS_SON.ctx;
    if (ctx.state === "suspended") { ctx.resume(); return; }
    const t = ctx.currentTime; if (t - FIDS_SON.dernier < 0.02) return; FIDS_SON.dernier = t;
    const src = ctx.createBufferSource(); src.buffer = FIDS_SON.buf; src.playbackRate.value = 0.7 + Math.random() * 0.25;
    const bp = ctx.createBiquadFilter(); bp.type = "bandpass"; bp.frequency.value = 1000 + Math.random() * 700; bp.Q.value = 1.2;
    const g = ctx.createGain(); g.gain.value = 0.10 + Math.random() * 0.08;
    src.connect(bp).connect(g).connect(ctx.destination); src.start(t);
  } catch (e) { /* son indisponible : animation muette */ }
}
document.addEventListener("pointerdown", () => { if (FIDS_SON.ctx?.state === "suspended") FIDS_SON.ctx.resume(); }, true);

function fidsAnimer(racine, seulChange = false) {
  if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
  racine.querySelectorAll(".fids").forEach((f, r) => {
    if (f.closest(".fids-tab")?.dataset.cle?.endsWith("|vide")) return;   // tableau vide (itinéraire pas choisi) : rien ne bascule
    [...f.querySelectorAll(".fids-pal")].forEach((p, k) => {
      if (seulChange && !p.classList.contains("change")) return;
      const fin = p.dataset.c; const span = p.firstElementChild;
      if (!seulChange && fin === " ") return;   // v0.9 : les palettes vides restent immobiles (affichage plus rapide)
      let n = (seulChange ? 5 : 3 + Math.floor(k * 0.12)) + Math.floor(Math.random() * 3);   // nombre de bascules avant l'arrêt
      const tic = () => {
        if (!p.isConnected) return;
        p.classList.remove("bascule"); void p.offsetWidth; p.classList.add("bascule"); fidsClic();
        if (--n <= 0) { span.textContent = fin; return; }
        span.textContent = FIDS_JEU[Math.floor(Math.random() * FIDS_JEU.length)];
        setTimeout(tic, 50);
      };
      span.textContent = FIDS_JEU[Math.floor(Math.random() * FIDS_JEU.length)];
      setTimeout(tic, 20 + k * 6 + r * 25);
    });
  });
}

/** Tableau des départs du segment (Route) : vols déjà faits, vol en cours ou à venir, escales suivantes de l'itinéraire.
    Une ligne par vol : DESTINATION, ETE (durée réelle pour un vol fait, estimée sinon), DIST, REMARK (état selon la phase). */
const fidsNom = (t) => String(t || "—").normalize("NFD").replace(/[̀-ͯ]/g, "").toUpperCase().slice(0, 14);
// lieu (ville ou localité) de chaque terrain, demandé au serveur une fois puis gardé ; le tableau se redessine à l'arrivée
S.lieux = {}; S.lieuxDemandes = new Set();
function fidsLieu(icao, repli) {
  if (!icao) return repli;
  const l = S.lieux[icao];
  if (l) return (typeof l === "string" ? l : l.lieu) || repli;   // ancien format (texte seul) accepté
  if (!S.lieuxDemandes.has(icao)) {
    S.lieuxDemandes.add(icao);
    clearTimeout(fidsLieu.t);
    fidsLieu.t = setTimeout(() => {
      const manquants = [...S.lieuxDemandes].filter((x) => !(x in S.lieux));
      if (manquants.length) api(`/api/lieux?icaos=${encodeURIComponent(manquants.join(","))}`)
        .then((r) => { manquants.forEach((x) => (S.lieux[x] = r?.[x] || null)); S.sigContenu = ""; rendreTout(); }).catch(() => {});
    }, 30);
  }
  return repli;
}
const fidsHm = (h) => (h != null ? `${Math.floor(h)}:${String(Math.round((h % 1) * 60) % 60).padStart(2, "0")}` : "-:--");
const fidsNm = (d) => (d != null ? `${Math.round(d)}NM` : "---NM");
// heure locale d'arrivée (fuseau solaire, comme l'heure locale du bandeau) : instant UTC (ms) + longitude du terrain
const fidsDecal = (lon) => Math.max(-12, Math.min(12, Math.round((((lon + 540) % 360) - 180) / 15)));
function fidsArr(ms, lon) {
  if (ms == null || lon == null || Number.isNaN(ms)) return "--:--";
  const d = new Date(ms + fidsDecal(lon) * 3600e3);
  return `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")}`;
}
const fidsVol = (n) => `ATW${String(n).padStart(3, "0")}`;   // numéro de vol = numéro du leg
const fidsUtc = (t) => (t ? Date.parse(/Z|[+-]\d\d:?\d\d$/.test(t) ? t : t + "Z") : null);
/** Longitude d'un terrain : escale de l'itinéraire, sinon donnée du serveur (/api/lieux). */
const fidsLon = (icao, o) => o?.etapes.find((e) => e.icao === icao)?.lon ?? S.lieux[icao]?.lon ?? (fidsLieu(icao, null), null);
function fidsTableau(c, seg) {
  const vit = c.avion?.vitesse_kt; const ete = (d) => (d != null && vit ? d / vit + 0.2 : null);
  // itinéraire pas encore choisi et validé : tableau vide (intitulés et trois rangées de palettes blanches)
  if (c.statut === "en_cours" && !seg.choix) {
    const vide = [["", "", "", ""], ["", "", "", ""], ["", "", "", ""]];
    return `<div class="fids-tab" data-cle="${seg.index}|vide" data-lignes="${esc(JSON.stringify(vide))}"></div>`;
  }
  const lignes = [];
  const o = seg.choix ? seg.options.find((x) => x.id === seg.choix) : null;
  // vols déjà faits sur ce segment
  (c.legs || []).filter((l) => l.segment === seg.index).forEach((l) =>
    lignes.push([fidsNom(fidsLieu(l.vers, l.nom_arrivee || l.vers)), fidsArr(fidsUtc(l.fin), fidsLon(l.vers, o)), fidsVol(l.numero), l.mode === "interrompu" ? "INTERRUPTED" : l.deroute ? "DIVERTED" : "LANDED"]));
  // vol en cours ou prochain vol
  let dest, d;
  if (c.statut === "en_cours" && c.phase === "vol" && c.leg) {
    dest = c.leg.prevu; const co = c.leg.coords || {};
    d = co.de && co.vers ? distNm(co.de, co.vers) : S.dest?.find((x) => x.icao === dest)?.distance_nm;
  } else { const e = estimLeg(c); dest = e?.dest || seg.vers; d = e?.d ?? (dest === seg.vers ? c.distance_prochaine_nm : null); }
  let etat;
  if (c.statut !== "en_cours") etat = "ARRIVED";
  else if (c.phase === "vol") etat = c.leg?.pause ? "HOLDING" : "DEPARTED";
  else if (c.phase === "rituel") etat = c.rituel?.pret ? "FINAL CALL" : "BOARDING";
  else if (!seg.choix) etat = "SCHEDULED";
  else etat = !c.apte || c.blocage || (dest && !verdictVol(c, dest).ok) ? "HOLD" : c.retard > 0 ? "DELAYED" : "ON TIME";
  const info = S.dest?.find((x) => x.icao === dest) || o?.etapes.find((e) => e.icao === dest) || (c.prochaine_escale?.icao === dest ? c.prochaine_escale : null);
  // arrivée du vol en cours ou en préparation : maintenant + durée (en vol : distance restante à la vitesse sol du moment)
  // horloge du tour + temps déjà volé (l'horloge de campagne n'avance qu'à la fin du leg)
  const maint = fidsUtc(c.horloge_utc) + (c.phase === "vol" && c.leg ? (c.leg.secondes_sim || 0) * 1000 : 0); let hRest = ete(d);
  const tel = S.snap?.tel; const co = c.leg?.coords;
  const lonDest = c.phase === "vol" && co?.vers ? co.vers[1] : fidsLon(dest, o);
  const numCourant = c.phase === "vol" && c.leg ? c.leg.numero : (c.legs || []).length + 1;
  const arrMs = c.phase === "vol" && tel && co?.vers ? etaVolMs(c, tel) : hRest != null ? maint + hRest * 3600e3 : null;
  // v0.8 : en vol, l'ETA comparée aux seules échéances qui existent (jour annoncé de l'étape fixe, fenêtre TV)
  if (c.statut === "en_cours" && c.phase === "vol" && !c.leg?.pause && dest === seg.vers && arrMs != null && lonDest != null) {
    const loc = new Date(arrMs + fidsDecal(lonDest) * 3600e3);
    const jourArr = loc.toISOString().slice(0, 10), mnArr = loc.getUTCHours() * 60 + loc.getUTCMinutes();
    const prevue = c.date_prevue_prochaine;
    const ob = seg.objectif; const cond = ob?.statut === "en_cours" ? ob.condition || {} : {};
    if (cond.type === "fenetre_arrivee") {
      const jour = cond.date || prevue;
      etat = jourArr > jour || (jourArr === jour && mnArr >= cond.h2 * 60) ? "DELAYED" : jourArr < jour || mnArr < cond.h1 * 60 ? "EARLY" : "ON TIME";
    } else if ((prevue && jourArr > prevue) || c.retard > 0) etat = "DELAYED";
  }
  const courant = [fidsNom(fidsLieu(dest, (dest === seg.vers ? seg.vers_nom : info?.nom) || dest)), c.statut !== "en_cours" ? "--:--" : fidsArr(arrMs, lonDest), fidsVol(numCourant), etat];
  let numSuivant = numCourant;
  if (c.statut !== "en_cours" || !o) lignes.push(courant);
  else {
    // escales restantes de l'itinéraire : sautées avant la destination (CANCELLED), puis à venir (SCHEDULED)
    const sautees = escalesSautees(o, seg);
    const reste = o.etapes.filter((e) => !seg.suivi.visites.includes(e.icao) && e.icao !== c.position.icao && !(sautees.has(e.icao) && !S.aSauter?.has(e.icao)));
    const iDest = reste.findIndex((e) => e.icao === dest);
    if (iDest < 0) lignes.push(courant);   // destination hors itinéraire (déroutement, destination libre)
    reste.forEach((e, i) => {
      if (i === iDest) return lignes.push(courant);
      const annule = iDest >= 0 && i < iDest;
      lignes.push([fidsNom(fidsLieu(e.icao, e.nom || e.icao)), "--:--", annule ? "------" : fidsVol(++numSuivant), annule ? "CANCELLED" : "SCHEDULED"]);
    });
  }
  const cle = seg.index + "|" + lignes.map((l) => l.join(",")).join(";");
  const titre = lignes.map((l) => l.join(" · ")).join("\n");
  return `<div class="fids-tab" data-cle="${esc(cle)}" data-lignes="${esc(JSON.stringify(lignes))}" title="${esc(titre)}"></div>`;
}
/** Lignes complètes de palettes sur toute la largeur : chaque colonne a une largeur fixe (en palettes), les espaces entre
    colonnes sont égaux et remplis de palettes vides ; les intitulés sont posés au-dessus du début de chaque colonne.
    Les palettes dont le caractère a changé depuis l'affichage précédent sont marquées .change (bascule à la mise à jour). */
const FIDS_PAS = 13;   // largeur d'une palette (12 px) + écart (1 px)
const FIDS_COLS = [["DESTINATION", 14], ["ARRIVAL", 5], ["FLIGHT", 6], ["REMARK", 11]];
function fidsComposer(tab) {
  const lignes = JSON.parse(tab.dataset.lignes || "[]");
  const st = getComputedStyle(tab);
  const dispo = tab.clientWidth - parseFloat(st.paddingLeft) - parseFloat(st.paddingRight);
  const largeurs = FIDS_COLS.map(([, l], j) => Math.max(l, ...lignes.map((x) => x[j].length)));
  const somme = largeurs.reduce((a, b) => a + b, 0);
  const n = Math.max(somme + FIDS_COLS.length - 1, Math.floor((dispo + 1) / FIDS_PAS));
  const ecart = Math.max(1, Math.floor((n - somme) / (FIDS_COLS.length - 1)));
  const debuts = []; let x = 0; largeurs.forEach((l) => { debuts.push(x); x += l + ecart; });
  const rangs = lignes.map((li) => { const r = Array(n).fill(" "); li.forEach((v, j) => [...v].forEach((ch, k) => (r[debuts[j] + k] = ch))); return r.join(""); });
  const sig = n + "|" + rangs.join("|");
  if (tab.dataset.sig === sig) return;
  const prec = S.fidsRangs && S.fidsRangs.n === n ? S.fidsRangs.rangs : null;
  tab.dataset.sig = sig; S.fidsRangs = { n, rangs };
  tab.style.setProperty("--fids-n", n);
  tab.innerHTML = FIDS_COLS.map(([t], j) => `<span class="fids-tete" style="grid-column:${debuts[j] + 1} / span ${largeurs[j]}">${t}</span>`).join("")
    + rangs.map((r, i) => `<span class="fids fids-ligne">${[...r].map((ch, k) => `<span class="fids-pal${prec && (prec[i] || "")[k] !== ch ? " change" : ""}" style="grid-row:${i + 2}" data-c="${esc(ch)}"><span>${esc(ch)}</span></span>`).join("")}</span>`).join("");
}
// recomposer quand la largeur du panneau change (glisser l'accroche, fenêtre redimensionnée), sans rejouer l'animation
new ResizeObserver(() => document.querySelectorAll("#contenu .fids-tab").forEach(fidsComposer)).observe(document.getElementById("contenu"));

/** v0.8 : écart entre l'arrivée estimée d'un itinéraire et la date annoncée de l'étape (planning public). */
function ecartArrivee(o) {
  const prevue = S.snap?.campagne?.date_prevue_prochaine;
  if (!o?.arrivee_estimee || !prevue) return { txt: o?.arrivee_estimee ? `arrivée ≈ ${jjmm(o.arrivee_estimee)}` : "", cls: "" };
  const j = Math.round((Date.parse(o.arrivee_estimee + "T12:00:00Z") - Date.parse(prevue + "T12:00:00Z")) / 864e5);
  if (j === 0) return { txt: `à l'heure (${jjmm(prevue)})`, cls: "ok" };
  return j < 0 ? { txt: `${-j} j d'avance`, cls: "ok" } : { txt: `${j} j de retard`, cls: "retard" };
}

/** v0.8 : ETA du vol en cours, une seule source pour le panneau de vol et le tableau des vols.
    Instant UTC (ms) = horloge du tour + temps volé + distance restante à la vitesse sol du moment (vitesse de croisière
    si l'avion roule encore). Null sans télémétrie ou sans destination. */
function etaVolMs(c, tel) {
  const co = c?.leg?.coords;
  if (!tel || !co?.vers) return null;
  const reste = distNm([tel.lat, tel.lon], co.vers);
  const v = tel.vs_kt > 30 ? tel.vs_kt : c.avion?.vitesse_kt || 100;
  return fidsUtc(c.horloge_utc) + (c.leg.secondes_sim || 0) * 1000 + (reste / v) * 3600e3;
}
