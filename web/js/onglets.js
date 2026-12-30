"use strict";
// Onglets du panneau : itinéraire, avion, pilote, sponsors (courriers), bureau, journal.
// =================================================================== onglets
/** Escale en pastilles courtes (le détail au survol) : piste, carburant, hébergement, IFR, douane. */
function pastillesEscale(o, e, seg, saute) {
  const c = S.snap.campagne; const p = [];
  if (saute) p.push(pastille(S.aSauter.has(e.icao) ? "sera sautée" : "sautée", "alerte"));
  p.push(e.icao === seg.vers ? pastille("étape fixe", "fort", "Étape fixe obligatoire · piste en dur") : pastille(e.dur ? "dur" : "herbe", "", e.dur ? "Piste en dur" : "Piste sommaire"));
  // alertes à anticiper, mêmes icônes que la carte ; le détail complet est dans la fiche au survol du nom
  alertesTerrain(e.icao).forEach((x) => p.push(pastille(iconeSvc(x.icone, x.etat), x.etat === "danger" || x.etat === "danger-barre" ? "danger" : "alerte", x.texte)));
  if (entreesPays(o, seg).has(e.icao)) p.push(dedouane(e.icao) && !e.douane ? pastille(iconeSvc("douane", "ok"), "ok", "Autorités douanières prévenues (Bureau) : entrée autorisée par ce terrain") : e.douane || e.icao === seg.vers ? pastille(iconeSvc("douane", "ok"), "", "Douane : entrée dans le pays") : pastille(iconeSvc("douane", "danger-barre"), "danger", "Entrée dans le pays sans douane : amende, sauf dédouanement sur demande (Bureau)"));
  return `<span class="pastilles">${p.join("")}</span>`;
}
function tabItineraire(c) {
  const seg = c.segment;
  if (!seg) return `<div class="titre-dom" style="--dom:var(--itineraire)">Itinéraire</div><div class="note">Aucun segment en cours.</div>`;
  const permis = Object.fromEntries((c.bureau.permis || []).map((p) => [p.code, p]));
  let h = `<div class="titre-dom" style="--dom:var(--itineraire)">Segment ${seg.index} · ${esc(seg.de)} → ${esc(seg.vers)}</div>
    <div class="sous">${esc(seg.vers_nom)} · étape fixe prévue le ${jjmm(c.date_prevue_prochaine)} · ${n0(c.distance_prochaine_nm)} NM · coût estimé du segment ≈ ${eur(seg.crs)}</div>${fidsTableau(c, seg)}`;
  if (!seg.choix) {
    h += `<div class="bandeau alerte">Engagement définitif : l'itinéraire ne pourra plus être changé avant ${esc(seg.vers)}.</div>`;
    h += seg.options.map((o) => {
      const risques = Object.entries(RISQUES).map(([k, lbl]) => {
        const v = o.risques[k];
        return `<div class="risque" style="--r:${RISQUE_COUL(v)}" title="${lbl} : ${v}/5 — ${RISQUES_AIDE[k]}"><div class="lbl">${lbl}</div><div class="barres">${[1, 2, 3, 4, 5].map((n) => `<i class="${n <= v ? "on" : ""}"></i>`).join("")}</div></div>`;
      }).join("");
      const cible = o.objectif.condition?.cible;
      const esc_ = o.etapes.map((e, i) => `<span class="esc-fleche">→ ${n0(e.leg_nm)} NM →</span><span class="escale ${e.dur ? "" : "herbe"} ${i === o.etapes.length - 1 ? "fixe" : ""}" data-terrain="${esc(e.icao)}">${icaoHtml(e.icao)}${iconeCarbu(e)}${(o.douanes || []).includes(e.icao) && !(e.douane || e.icao === seg.vers) ? iconeSvc("douane", "danger-barre") : ""}${marqueObjectif(o.objectif, e.icao) ? " 🎯" : ""}${(c.rdv_options?.[o.id] || []).some((r) => r.icao === e.icao) ? " 📅" : ""}</span>`).join("");
      const manque = (o.exige || []).filter((x) => !c.mecanique.equipement.includes(x));
      const pays = (o.pays || []).map((code) => { const p = permis[code]; if (!p || p.type === "aucune") return ""; return `<span class="tag ${p.etat === "obtenu" ? "ok" : "alerte"}">${esc(p.nom)} : ${p.etat === "obtenu" ? "permis ok" : FORMALITES[p.type]}</span>`; }).join(" ");
      return `<div class="option ${S.survol === o.id ? "survol" : ""} ${S.selItin === o.id ? "selection" : ""} ${manque.length ? "bloquee" : ""}" id="opt-${o.id}" data-id="${o.id}" style="--prof:${PROFILS[o.id]}">
        <div class="entete"><span class="nom">${esc(o.nom)}</span><span class="arrivee ${ecartArrivee(o).cls}" title="Arrivée estimée le ${jjmm(o.arrivee_estimee)} · date annoncée de l'étape : ${jjmm(c.date_prevue_prochaine)}">${ecartArrivee(o).txt}</span></div>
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
          : ""}</div>`; })()}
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
      <span class="note" style="margin:0">${n0(o.distance_nm)} NM · ${o.legs} legs · ${ecartArrivee(o).txt}</span></div>
      ${blocObjectif(seg.objectif, true)}${seg.objectif?.archive && S.objDeplie ? '<button class="lien-discret" id="obj-replier">Replier l\'objectif</button>' : ""}
      ${blocEngagements(c)}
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
            <span class="nom-esc" data-terrain="${esc(e.icao)}">${icaoHtml(e.icao)} — ${esc(e.nom)}${pastillesEscale(o, e, seg, saute)}${rdvIci(e.icao).map((r) => `<span class="tag-obj rdv">${r.icone} ${esc(r.titre)} · le ${jjmm(r.date)}</span>`).join("")}${marqueObjectif(seg.objectif, e.icao) ? `<span class="tag-obj">${marqueObjectif(seg.objectif, e.icao)}</span>` : ""}</span>
            <span class="dist">${saute ? (S.aSauter.has(e.icao) ? "à sauter" : "sautée") : `${n0(dReel)} NM`}</span></li>`;
        }).join("")}
      </ul></div>
      ${sec("suivi-seg", "Suivi du segment", `<dl class="kv"><dt>Carburant consommé</dt><dd>${vol(seg.suivi.carburant_l)} / estimé ${vol(o.carburant_estime_l)}</dd>
        <dt>Touchers</dt><dd>${seg.suivi.touchers.map((v) => Math.abs(v)).join(", ") || "—"}</dd>
        <dt>Publications (dont sponsorisées)</dt><dd>${seg.suivi.posts.length} (${seg.suivi.posts_sponsorises})</dd>
        <dt>Franchissements</dt><dd>${seg.suivi.marqueurs.join(", ") || "—"}</dd>
        <dt>Retard subi</dt><dd>${seg.retard_subi_j || 0} j</dd></dl>`, { ouvert: false, resume: `${vol(seg.suivi.carburant_l)} consommés · ${seg.suivi.touchers.length} toucher(s) · ${seg.suivi.posts.length} publication(s)` })}`;
  }
  if (c.segments.length) {
    h += sec("segs-prec", "Segments précédents", c.segments.slice().reverse().slice(0, 10).map((s) =>
      `<div class="entree ${(c.rapports_etape || []).some((x) => x.index === s.index) ? "cliquable" : ""}" data-rapport-etape="${s.index}"><time>${s.index} · ${esc(s.vers)}</time><span>${esc(s.choix || "—")} · ${s.objectif ? esc(s.objectif.titre) : "—"}
        ${s.objectif ? `<span class="tag ${STATUTS[s.objectif.statut]?.[1] || ""}">${STATUTS[s.objectif.statut]?.[0] || ""}</span>` : ""}
        ${s.retard > 1 ? `<span class="tag alerte">+${s.retard} j</span>` : ""}</span></div>`).join(""), { ouvert: false, compte: c.segments.length, resume: "rapport d'étape au clic" });
  }
  return h;
}
// masses : stockées en kg, affichées dans l'unité choisie (kg / lb, comme le réglage de MSFS)
const fmtMasse = (kg, u) => (u === "lb" ? `${n0(kg / 0.45359237)} lb` : `${n0(kg)} kg`);
/** Masse avec une décimale sous 10 (consommables : quelques centaines de grammes par usage). */
const fmtMasseFine = (kg, u) => { const v = u === "lb" ? kg / 0.45359237 : kg; return `${v > 0 && v < 10 ? v.toFixed(1).replace(".", ",") : n0(v)} ${u === "lb" ? "lb" : "kg"}`; };
function blocChargement(c) {
  const ch = c.mecanique.chargement; const u = ch.unite;
  const lignes = ch.detail.map((x) => `<div class="item"><span>${esc(x.nom)}</span><b>${fmtMasse(x.kg, u)}</b></div>`).join("");
  const pil = u === "lb" ? Math.round(ch.masse_pilote_kg / 0.45359237) : Math.round(ch.masse_pilote_kg);
  return `<div class="catalogue">${lignes}<div class="item"><span><b>Total attendu</b></span><b>${fmtMasse(ch.total_kg, u)}</b></div></div>
    <div class="ligne"><span>Masse du pilote</span><input id="f-masse-pilote" type="number" min="40" max="330" value="${pil}" style="width:80px"><button id="f-masse-ok">OK</button>
      <span style="margin-left:auto">Unité</span><button class="${u === "kg" ? "primaire" : ""}" data-unite="kg">kg</button><button class="${u === "lb" ? "primaire" : ""}" data-unite="lb">lb</button></div>`;
}
function selUniteCarb() {
  const u = uCarb();
  return `<span style="margin-left:auto;font-size:12px;color:var(--texte-2)">Unité</span><button class="${u === "L" ? "primaire" : ""}" data-unite-carb="L" style="padding:2px 8px">L</button><button class="${u === "gal" ? "primaire" : ""}" data-unite-carb="gal" style="padding:2px 8px">gal</button>`;
}
/** Flotte du sponsor : à l'étape fixe, avant l'itinéraire, si les consignes sont respectées et le sérieux suffisant. */
function blocFlotte(c) {
  const f = c.flotte; const seg = c.segment;
  if (!f || !c.sponsor?.actif || !seg || seg.choix || seg.suivi.legs > 0 || c.phase !== "sol") return "";
  const titre = `Flotte de ${esc(c.sponsor.nom)}`;
  const aideF = `Le sponsor propose de changer d'appareil à chaque étape fixe, avant l'itinéraire, si ses consignes sont respectées et le sérieux d'au moins ${f.serieux_min}. Vitesse jusqu'à ${f.vitesse_max_kt} kt ; seule limite, l'autonomie face aux traversées du segment. Livré pleins faits, itinéraires recalculés, une fois par étape.`;
  if (!f.ouverte) return sec("flotte", titre, `<div class="note">Pas de changement proposé : ${esc(f.raison)}.</div>`, { ouvert: false, resume: "non proposé", aide: aideF });
  const av = f.avions.map((a) => `<button class="${a.dispo ? "" : "indispo"}" data-changer-avion="${a.id}" ${a.dispo ? "" : "disabled"} title="${esc(a.raison || a.alertes.join(" · "))}">
    <b>${esc(a.nom)}</b><small>${a.vitesse_kt} kt · autonomie ${n0(a.portee_nm)} NM · ${esc(a.carburant)} · ${consoH(a.conso_l_h)}${a.deja_pilote ? " · déjà piloté (rendu dans son état)" : ""}
    ${a.dispo ? "" : ` · ${esc(a.raison)}`}${a.alertes.length ? ` · ⚠ ${esc(a.alertes.join(" · "))}` : ""}</small></button>`).join("");
  const intro = f.impose ? `<div class="bandeau alerte">Traversée de ${n0(f.traversee_nm)} NM sur ce segment, au-delà de l'autonomie de l'appareil actuel : le sponsor impose un appareil capable avant le départ.</div>` : "";
  return sec("flotte", titre, `${intro}<div class="choix soins">${av || '<div class="note">Aucun autre appareil dans la sélection.</div>'}</div>`,
    { ouvert: true, resume: f.impose ? "changement imposé" : `${f.avions.filter((a) => a.dispo).length} appareil(s) proposé(s)`, aide: aideF, cls: f.impose ? "urgent" : "" });
}
function tabAvion(c) {
  const av = c.avion; const m = c.mecanique;
  const cap = av.reservoirs.reduce((s, r) => s + r.capacite_l, 0);
  const ad = c.aerodrome || {}; const prix = c.pays.carburant?.[av.carburant];
  const dispoIci = carbuInfo(c.position.icao);
  const vend = dispoIci ? dispoIci.dispo : (!ad.carburant || ad.carburant.includes(av.carburant));
  const sol = c.phase === "sol";
  const peutPlein = sol || (c.phase === "rituel" && !c.rituel?.pret);   // plein possible aussi pendant la préparation du leg
  const live = c.carburant_live_l;   // lu dans le sim en direct (préparation, vol)
  const totalLive = live ? Object.values(live).reduce((a, b) => a + b, 0) : null;
  const res = av.reservoirs.map((r) => { const v = (live ? live[r.id] : c.carburant_l[r.id]) || 0; return `<div class="reservoir"><div class="nom"><span>${esc(r.id)}${fleches(tendCarburant(c, r.id))}</span><span>${vol1(v)} / ${vol(r.capacite_l)}</span></div><div class="tube"><i style="width:${Math.min(100, (v / r.capacite_l) * 100)}%"></i></div></div>`; }).join("");
  const actuel = Math.round(c.carburant_total_l || 0);
  const cible = Math.max(0, Math.min(Math.round(cap), +(S.plein ?? actuel)));   // le curseur part du contenu actuel des réservoirs
  const est = estimLeg(c);
  const plein = peutPlein ? (vend && prix != null ? `<div class="curseur-plein" data-prix="${prix}" data-actuel="${c.carburant_total_l || 0}" data-conso="${av.conso_l_h}" data-vitesse="${av.vitesse_kt}">
        <input id="f-plein" type="range" min="0" max="${Math.round(cap)}" step="1" value="${cible}">
        <div class="lecture" id="f-plein-lecture"></div>
        <div class="ligne"><button id="f-plein-ok">Appliquer</button><button class="lien" id="f-plein-max">Plein complet</button><button class="lien" id="f-plein-reset">Contenu actuel</button>${est ? `<button class="lien" id="f-plein-leg" data-l="${Math.min(Math.round(cap), Math.ceil(est.besoin * 1.1))}">Le nécessaire pour ${esc(est.dest)} (+10 %)</button>` : ""}</div>
      </div>
      <div class="note">${prixVol(prix)} · capacité ${vol(cap)}</div>` : `<div class="note">Plein impossible ici : ${prix == null ? `pas de ${esc(av.carburant)} vendu dans ce pays` : esc(dispoIci?.raison || `l'aérodrome ne vend pas de ${av.carburant}`)}.</div>
      ${c.convoi?.possible ? `<div class="carte" style="border-color:var(--alerte)"><b>Affréter un convoi de carburant</b>
        <div class="note">Livraison du plein (${vol(c.convoi.litres)}) dans ${c.convoi.jours} jour${c.convoi.jours > 1 ? "s" : ""} (selon l'isolement du terrain), attente sur place nuits comprises : ${eur(c.convoi.cout)}. Le retard n'est pas pardonné par le sponsor.</div>
        <div class="ligne"><button id="f-convoi">Affréter le convoi (${eur(c.convoi.cout)})</button></div></div>` : ""}`)
    : `<div class="note">Plein impossible pour l'instant : ${c.phase === "vol" ? "avion en vol (le plein se fait au sol)" : c.phase === "rituel" ? "préparation du vol validée, réservoirs déjà réglés dans le sim — « Annuler » la préparation pour refaire le plein" : "phase en cours"}.</div>`;
  const jc = m.jerricans || { n: 0, litres: 0 };
  const jerricans = sec("jerricans", "Jerricans", `<div>${jc.n ? `${jc.n} bidon${jc.n > 1 ? "s" : ""} de ${vol(20)} · ${vol1(jc.litres)} de ${esc(av.carburant)} · ${n0(jc.masse_kg)} kg à charger dans le sim` : "Aucun jerrican à bord."}</div>
    ${sol ? `<div class="ligne">${vend && prix != null ? `<select id="f-jc-n">${[0, 1, 2, 4, 6, 8, 10].map((n) => `<option value="${n}" ${n === (jc.n ? 0 : 2) ? "selected" : ""}>${n ? `+${n} bidon${n > 1 ? "s" : ""}` : "aucun nouveau bidon"}</option>`).join("")}</select><button id="f-jc-acheter">Remplir</button>` : ""}
      ${jc.litres > 0.05 ? `<button id="f-jc-verser">Verser dans les réservoirs</button>` : ""}${jc.n && jc.litres < jc.n * 20 - 19.9 ? `<button class="lien" id="f-jc-abandon">Laisser les bidons vides</button>` : ""}</div>` : ""}`,
    { ouvert: false, resume: jc.n ? `${jc.n} bidon${jc.n > 1 ? "s" : ""} · ${vol(jc.litres)}` : "aucun", aide: "Bidons de 20 L remplis là où le carburant de l'avion est vendu, versés sur n'importe quel aérodrome où l'avion est posé (15 min et un peu de fatigue par bidon). Seule limite : la masse au décollage." });
  const systemes = m.systemes.map((s) => {
    const e = s.estimation; const v = e ? e.val : null;   // valeur de la dernière inspection (l'usure réelle avance en arrière-plan)
    const coul = v == null ? "var(--texte-3)" : v >= 70 ? "var(--danger)" : v >= 50 ? "var(--alerte)" : "var(--ok)";
    const dv = s.devis;
    const prixEnt = dv && !dv.inutile ? (dv.connu ? `${dv.exact ? "" : "≈ "}${eur(dv.cout)}` : `${eur(dv.min)} – ${eur(dv.max)}`) : "";
    const ent = dv?.inutile ? `<span class="note ent-inutile" title="${esc(tr(dv.moteur ? "entretien.moteur_inutile" : "entretien.inutile", { seuil: dv.seuil, usure: Math.round(v ?? 0) }))}">${tr(dv.moteur ? "entretien.rien_a_reviser" : "entretien.rien_a_faire")}</span>` : sol && m.atelier !== "aucun" && dv ? `<button data-entretien="${s.id}" data-prix="${esc(prixEnt)}" style="padding:2px 6px;font-size:11px" title="${esc(tr(dv.connu ? "entretien.aide_connu" : "entretien.aide_inconnu", { prix: prixEnt }))}"><span>${s.id === "moteur" ? "Révision" : "Entretien"}</span><span>${prixEnt}</span></button>` : "";
    return `<div class="systeme${sol && m.atelier !== "aucun" ? " avec-ent" : ""}" data-sys="${s.id}"><span>${esc(s.nom)}${s.panne ? ' <span class="tag danger">panne</span>' : s.defaut ? ` <span class="tag alerte" title="${esc(tr("symptome.defaut_aide"))}">${tr("symptome.defaut")}</span>` : ""}</span>${v == null ? '<span class="note" style="margin:0">non inspecté</span>' : rail(v, coul)}
      <span class="val">${v == null ? "?" : (e.exact ? v.toFixed(1).replace(".", ",") : "≈" + Math.round(v)) + " %"}</span>${sol && m.atelier !== "aucun" ? `<span class="ent">${ent}</span>` : ""}</div>`;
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
    const masse = e.masse_kg ? fmtMasse(e.masse_kg, m.chargement.unite) : e.masse_kg_unite ? `${fmtMasseFine(e.masse_kg_unite * (conso || 0), m.chargement.unite)} / ${fmtMasseFine(e.masse_kg_unite * (e.consommable || 1), m.chargement.unite)}` : "";
    return `<div class="item" title="${esc(e.texte)}"><span>${esc(e.nom)} ${abord ? '<span class="tag ok">à bord</span>' : ""}${conso ? `<span class="tag ok">${conso} restant${conso > 1 ? "s" : ""}</span>` : ""}${masse ? `<small>${masse}</small>` : ""}</span>${btn}</div>`;
  }).join("");
  const nbAbord = m.equipement.length + Object.values(m.consommables || {}).filter((n) => n > 0).length;
  const usureMax = Math.max(0, ...m.systemes.map((s) => s.estimation?.val ?? 0));
  const carbu = `<div class="carbu-tete"><span class="grand">${vol(live ? totalLive : c.carburant_total_l)}</span> à bord · portée ${n0(c.portee_nm)} / ${n0(c.portee_pleine_nm)} NM${live && c.phase === "vol" ? ` · ${vol(Math.max(0, c.carburant_total_l - totalLive))} consommés` : ""}<span class="unite">${selUniteCarb()}</span></div>${res}${plein}`;
  return `<div class="titre-dom" style="--dom:var(--avion)">Hangar · ${esc(av.nom)}</div>
    <div class="sous">Cellule n° ${c.cellule} · ${m.heures} h · ${esc(av.carburant)} · ${av.vitesse_kt} kt · ${consoH(av.conso_l_h)} · ${sol ? ATELIERS[m.atelier] : "en vol"}</div>
    ${pannes ? `<h2>Pannes actives</h2>${pannes}` : ""}
    ${sec("carburant", "Carburant", carbu, { badge: live ? ` <span class="tag-direct">● ${tr("commun.en_direct")}</span>` : "", resume: `${vol(c.carburant_total_l)} · ${n0(c.portee_nm)} NM` })}
    ${jerricans}${blocFlotte(c)}
    ${sec("usure", "Huile et usure", `<div class="huile-ligne"><span>Huile</span><div class="reservoir"><div class="tube"><i style="width:${huilePct}%;background:${m.huile_bas ? "var(--danger)" : "var(--avion)"}"></i></div></div><b title="${esc(m.huile_date ? tr("usure.huile_releve", { date: jjmm(m.huile_date.slice(0, 10)) }) : "")}">${huileVol(m.huile_l)} / ${huileVol(m.huile_capacite_l)}</b>
      ${sol ? `<button id="f-huile">Compléter (${eur((m.huile_capacite_l - m.huile_l) * (c.pays.prix_huile || 30))})</button>` : ""}</div>
    ${m.huile_bas ? '<div class="bandeau alerte">Niveau d\'huile bas : usure moteur accélérée, panne moteur plus probable.</div>' : ""}
    ${systemes}
    ${sol ? `<div class="ligne"><button id="f-insp-rapide" title="Tour de l'avion, fait soi-même : commandes, train/freins et hydraulique en estimation à ±15 %, et niveau d'huile mesuré">Inspection rapide (gratuite)</button><button id="f-insp-complete" ${m.inspection_complete?.possible ? "" : "disabled"} title="${m.inspection_complete?.possible ? "Atelier : tous les systèmes et l'huile, valeurs exactes" : "Atelier requis : aérodrome à piste en dur"}">Inspection complète (${eur(m.inspection_complete?.prix || 0)})</button></div>` : ""}
    ${graphUsure(m, !!live)}`, { resume: `huile ${huileVol(m.huile_l)} · usure max ${n0(usureMax)} %`, aide: tr("usure.aide") })}
    ${sec("chargement", "Chargement", blocChargement(c), { ouvert: false, resume: `${fmtMasse(m.chargement.total_kg, m.chargement.unite)} à charger dans MSFS`, aide: "Charger ces masses dans MSFS (poids et centrage : pilote sur son siège, le reste en bagages). Sous-chargé : départ bloqué. Surchargé : pénalité au décollage." })}
    ${sec("equipement", "Équipement", `<div class="catalogue">${cat}</div>`, { ouvert: false, resume: `${nbAbord} à bord · ${m.achat_possible ? "achat possible ici" : !m.equipement_modifiable && c.phase !== "vol" ? "moteur en marche : achat et revente impossibles" : "achat aux étapes fixes"}` })}
    ${sec("carnet", "Carnet de route", `<dl class="kv"><dt>Heures de vol</dt><dd>${c.stats.heures_vol.toFixed(1)} h</dd><dt>Distance</dt><dd>${n0(c.stats.distance_nm)} NM</dd>
      <dt>Atterrissages</dt><dd>${c.stats.atterrissages}</dd><dt>Accidents</dt><dd>${c.stats.accidents}</dd></dl>`, { ouvert: false, resume: `${c.stats.heures_vol.toFixed(1)} h · ${n0(c.stats.distance_nm)} NM` })}`;
}
// graphique de l'usure suivie (systèmes inspectés) : une courbe par système, seuils 50 % et 70 %
// systèmes masqués dans le graphique d'usure (clic sur la légende), gardés d'une session à l'autre
S.usureMasques = new Set((() => { try { return JSON.parse(localStorage.getItem("atw-usure-masques") || "[]"); } catch (e) { return []; } })());
document.addEventListener("click", (e) => {
  const b = e.target.closest?.("[data-usure-sys]"); if (!b) return;
  const s = b.dataset.usureSys;
  if (S.usureMasques.has(s)) S.usureMasques.delete(s); else S.usureMasques.add(s);
  try { localStorage.setItem("atw-usure-masques", JSON.stringify([...S.usureMasques])); } catch (er) { /* stockage indisponible */ }
  S.sigContenu = ""; rendreTout(true);
});
const COUL_SYS = { moteur: "#e8743b", electrique: "#f2c14e", instruments: "#5aa9e6", commandes: "#9b7fe6", avionique: "#4fc1a6", freins: "#e65a7a", hydraulique: "#8fbf4a" };
function graphUsure(m, direct) {
  // vitesse d'usure (% par heure de vol) : monte quand un système est maltraité (volets en survitesse, surrégime…), redescend ensuite
  const h = m.usure_taux || []; if (h.length < 2) return "";   // le graphique n'apparaît qu'en vol
  const W = 560, H = 150, g = 34;
  const t0 = Date.parse(h[0].t), t1 = Math.max(t0 + 1, Date.parse(h[h.length - 1].t));
  const sys = m.systemes.map((s) => s.id).filter((s) => h.some((p) => p.v[s] != null));
  const vus = sys.filter((s) => !S.usureMasques.has(s));   // l'échelle suit les courbes affichées
  const brut = Math.max(0, ...h.flatMap((p) => vus.map((s) => p.v[s] || 0)));
  const vmax = brut <= 1 ? 1 : brut <= 5 ? 5 : brut <= 20 ? 20 : Math.ceil(brut / 20) * 20;
  const X = (t) => g + ((Date.parse(t) - t0) / (t1 - t0)) * (W - g - 6), Y = (v) => H - 16 - (Math.min(v, vmax) / vmax) * (H - 26);
  const nom = (s) => m.systemes.find((x) => x.id === s)?.nom || s;
  const lignes = vus.map((s) => {
    const pts = h.map((p) => `${X(p.t).toFixed(1)},${Y(p.v[s] || 0).toFixed(1)}`).join(" ");
    return `<polyline points="${pts}" fill="none" stroke="${COUL_SYS[s] || "#aaa"}" stroke-width="1.8" stroke-linejoin="round"><title>${esc(nom(s))}</title></polyline>`;
  }).join("");
  const graduations = [0, vmax / 2, vmax].map((v) => `<line x1="${g}" x2="${W - 6}" y1="${Y(v)}" y2="${Y(v)}" class="axe" opacity="${v ? 0.4 : 1}"/><text x="${g - 4}" y="${Y(v) + 3}" text-anchor="end">${v}</text>`).join("");
  const deux = (n) => String(n).padStart(2, "0");
  const heure = (t) => { const d = new Date(t); return `${deux(d.getUTCHours())}:${deux(d.getUTCMinutes())}Z`; };
  const der = h[h.length - 1].v;
  return `<div class="graph-usure" title="Vitesse à laquelle chaque système s'use en ce moment : une montée signale un abus (volets sortis trop vite, surrégime, huile trop chaude…), la courbe redescend dès qu'il cesse."><div class="graph-titre">${tr("usure.moniteur")} <span>% par heure de vol</span>${direct ? ` <span class="tag-direct">● ${tr("commun.en_direct")}</span>` : ""}</div><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
    ${graduations}${lignes}
    <text x="${g}" y="${H - 2}">${heure(h[0].t)}</text><text x="${W - 6}" y="${H - 2}" text-anchor="end">${heure(h[h.length - 1].t)}</text></svg>
    <div class="legende">${sys.map((s) => `<button class="${S.usureMasques.has(s) ? "off" : ""}" data-usure-sys="${s}" title="${S.usureMasques.has(s) ? "Afficher" : "Masquer"} la courbe"><i style="background:${COUL_SYS[s] || "#aaa"}"></i>${esc(nom(s))} ${(der[s] || 0) < 0.05 ? "0" : (der[s] || 0).toFixed(1)}</button>`).join("")}</div>
    </div>`;
}
/** Maladie en cours : choix du traitement (durée, coût, risque) ou suivi si le pilote repart malade. */
function blocMaladie(c) {
  const m = c.pilote.maladie;
  const reste = Math.max(0, m.restant ?? m.jours);
  if (m.soin === "vol") return `<div class="bandeau alerte">Malade : ${esc(m.nom)} (${esc(m.gravite)}), le pilote vole quand même : fatigue ×1,5 et santé −2 par heure de vol, la maladie ne guérit que la nuit, à mi-vitesse (≈ ${reste.toFixed(1).replace(".", ",")} j restants). Risque d'aggravation chaque jour.
    <div class="ligne">${(c.soins || []).filter((o) => o.id !== "vol" && o.dispo).map((o) => `<button data-soin="${o.id}">${esc(o.nom)} (${o.jours} j${o.cout ? `, ${o.couvert ? "assurance" : eur(o.cout)}` : ""})</button>`).join("")}</div></div>`;
  const ops = (c.soins || []).map((o) => `<button class="${o.dispo ? "" : "indispo"}" data-soin="${o.id}" ${o.dispo ? "" : "disabled"} title="${esc(o.raison || "")}">
    <b>${esc(o.nom)}</b><small>${o.id === "vol" ? "la maladie ne s'écoule que la nuit, à mi-vitesse · fatigue ×1,5 et santé −2/h en vol" : `${o.jours} jour${o.jours > 1 ? "s" : ""}`}
    ${o.cout ? ` · ${o.couvert ? `${eur(o.cout)}, pris en charge par l'assurance santé` : eur(o.cout)}` : o.id === "vol" ? "" : " · logement seul"}
    ${o.risque ? ` · aggravation ${Math.round(o.risque * 100)} %/jour` : ""}${o.dispo ? "" : ` · ${esc(o.raison)}`}</small></button>`).join("");
  return `<div class="carte" style="border-color:var(--danger)"><b>Malade : ${esc(m.nom)} (${esc(m.gravite)})</b>
    <div class="note">Environ ${Math.ceil(reste)} jour${reste > 1 ? "s" : ""} d'arrêt sans soins particuliers. Décollage bloqué tant qu'aucun traitement n'est choisi${m.gravite === "grave" ? " ; grave non soignée : santé −5 par jour" : ""}.</div>
    <div class="choix soins" style="--dom:var(--danger)">${ops}</div></div>`;
}
function tabPilote(c) {
  const p = c.pilote; const sf = c.seuils_fatigue;
  const cf = (v, inverse) => (inverse ? (v >= 90 ? "var(--danger)" : v >= 70 ? "var(--alerte)" : "var(--pilote)") : (v < 30 ? "var(--danger)" : v < 50 ? "var(--alerte)" : "var(--pilote)"));
  const enVol = c.phase === "vol";   // en vol : ni nuit ni pause, et l'hébergement du terrain de départ ne compte plus
  const sansLog = c.logement === false && !enVol;
  const vil = enVol ? null : c.village; const aub = !!(p.nuit_village && vil?.auberge);
  const st = Object.entries(c.standings).map(([k, v]) => `<button class="${p.standing === k && !sansLog ? "actif" : ""}" data-standing="${k}" ${sansLog ? "disabled" : ""} title="${esc(`${v.texte} · récupération ${v.recup} · risque de maladie ×${v.maladie}`)}">
    <span class="h-tete"><span class="h-etoiles">${"★".repeat((typeof HOTELS_RANG !== "undefined" ? HOTELS_RANG[k] ?? 1 : 1) + 1)}</span>${typeof nomHotel === "function" && !sansLog ? `<span class="h-nom">${esc(nomHotel(c.pays.code, c.position.icao, k))}</span>` : ""}</span>
    <b>${v.nom}</b><small>≈ ${n0(c.base_hebergement * (c.pays.cout_vie || 1) * v.cout * (c.difficulte_def.cout_vie || 1))} €/nuit · récup. ${v.recup}</small></button>`).join("");
  // v0.10 : résumés des sections repliées (tuiles)
  const resStanding = sansLog ? (aub ? `${esc(c.auberge.nom)} · ${esc(vil.nom)}` : "nuit dans l'avion")
    : `${typeof nomHotel === "function" ? esc(nomHotel(c.pays.code, c.position.icao, p.standing)) + " · " : ""}${esc(c.standings[p.standing]?.nom || "")}`;
  const resRepos = enVol ? "en vol" : `fatigue ${n0(p.fatigue)} · activité ${(p.service_h || 0).toFixed(1).replace(".", ",")} h`;
  return `<div class="tete-pilote"><div><div class="titre-dom" style="--dom:var(--pilote)">${esc(c.pilote_nom)}</div>
    <div class="sous">Jour ${c.jour_campagne} · ${(() => { const h = p.service_h || 0; const txt = `Activité aujourd'hui : ${h.toFixed(1).replace(".", ",")} h (limite 8 h${h > 8 ? ", dépassée" : ""})`;
      return h > 8 ? `<span style="color:var(--danger)">${txt}</span>` : txt; })()} · difficulté ${esc(c.difficulte_def.nom)}</div></div></div>
    ${p.maladie ? blocMaladie(c) : ""}
    <div class="cadrans" style="--dom:var(--pilote)">
    ${cadran("Santé", p.sante, { tend: c.tendances_pilote?.sante, coul: cf(p.sante), seuils: [30], bas: "Sous 30 : décollage interdit. À 0 : mort du pilote." })}
    ${cadran("Moral", p.moral, { tend: c.tendances_pilote?.moral, coul: cf(p.moral), seuils: [30], bas: "Sous 30 : récupération réduite, un seul partenaire, offres moins bonnes." })}
    ${cadran("Fatigue", p.fatigue, { tend: c.tendances_pilote?.fatigue, coul: cf(p.fatigue, true), seuils: [sf.alerte, sf.interdit], bas: `Alerte à ${sf.alerte} (usure par abus aggravée), vol interdit à ${sf.interdit}.` })}
    ${cadran("Alimentation", p.alimentation, { tend: c.tendances_pilote?.alimentation, coul: cf(p.alimentation), seuils: [20], bas: "Sous 20 : fatigue ×1,5 en vol, santé en baisse chaque jour. Provisions de vol : onglet Avion." })}
    ${cadran("Stress", p.stress ?? 20, { tend: c.tendances_pilote?.stress, coul: (p.stress ?? 20) >= 80 ? "var(--danger)" : (p.stress ?? 20) >= 60 ? "var(--alerte)" : "var(--pilote)", seuils: [60, 80], bas: "Monte avec la météo difficile, les vols de nuit, les longs legs, les pannes, les atterrissages durs, le retard sur le planning et les clauses non tenues. Baisse avec les nuits (selon le standing), les jours sans voler, les pauses et les objectifs réussis. Dès 60 : fatigue ×1,15 en vol et moral en baisse chaque nuit. Dès 80 : nuits moins réparatrices." })}
    </div>
    ${sec("standing", "Standing (logement et repas)", `<div class="choix ${sansLog ? "cinq" : "quatre"}" style="--dom:var(--pilote)">${st}${sansLog ? `<button class="${aub ? "" : "actif"} nuit-avion" data-auberge="0" title="Pas d'hébergement sur ce terrain : la nuit se passe dans l'avion, repas sur les provisions (onglet Avion).">
      <b>${esc(c.nuit_avion.nom)}</b><small>${esc(c.nuit_avion.texte)} · gratuit · récup. ${c.nuit_avion.recup} · provisions : ${c.mecanique.consommables?.provisions || 0} ration(s)</small></button>` : ""}${vil?.auberge ? `<button class="${aub ? "actif" : ""} nuit-avion" data-auberge="1" title="Village tout proche : chambre simple, repas compris, mais marche le soir et le matin.">
      <b>${esc(c.auberge.nom)} · ${esc(vil.nom)}</b><small>${vil.km.toString().replace(".", ",")} km · ≈ ${n0(c.base_hebergement * (c.pays.cout_vie || 1) * c.auberge.cout * (c.difficulte_def.cout_vie || 1))} €/nuit · récup. ${c.auberge.recup} · ${hm(2 * vil.km / 4)} de marche aller-retour</small></button>` : ""}</div>
    ${sansLog ? `<div class="note">Ce terrain n'a pas d'hébergement : le standing choisi reprendra à la prochaine escale équipée.${(c.mecanique.consommables?.provisions || 0) || aub ? "" : " Aucune provision à bord : la nuit sera le ventre vide."}</div>` : ""}`, { aide: "Effet à partir de la prochaine nuit. Meilleur standing : meilleure récupération, moins de maladies, plus cher.", resume: resStanding })}
    ${sansLog ? (vil ? `<h2>Village</h2><div class="carte"><b>${esc(vil.nom)}</b> à ${vil.km.toString().replace(".", ",")} km : marche aller-retour et achats ≈ ${hm(vil.heures)}. Repas sur place, rations à ${eur(vil.prix_ration)} pièce. Magasins ouverts de 7 h à 20 h.
      ${vil.sur_place ? `<div class="note">${tr("village.sur_place")}</div>` : ""}${vil.ouvert ? "" : `<div class="note">${tr(vil.auberge ? "village.ferme_auberge" : "village.ferme")}</div>`}
      <div class="ligne"><select id="f-rations">${[0, 3, 6, 9, 12].map((n) => `<option value="${n}" ${n === 6 ? "selected" : ""}>${n} ration${n > 1 ? "s" : ""}</option>`).join("")}</select>
      <button id="f-village" ${c.phase === "sol" && vil.ouvert ? "" : "disabled"} title="${esc(tr(vil.ouvert ? "village.courses_aide" : "village.ferme"))}">${tr(vil.sur_place ? "village.courses_sur_place" : "village.courses")}</button></div></div>`
      : `<div class="note">Aucun village à distance de marche : aucune localité de 500 habitants ou plus à 15 km. Un hameau plus petit n'a ni commerce ni auberge ; seules les provisions emportées nourrissent le pilote.</div>`) : ""}
    ${sec("repos", "Repos", enVol ? `<div class="note">${tr("pilote.repos_en_vol")}</div>` : `<div class="repos10">${REPOS10.map(([k, n, u, t]) => `<button data-repos-choix="${k}" class="${(S.reposChoix || "nuit:1") === k ? "actif" : ""}" ${c.phase === "sol" ? "" : "disabled"} title="${esc(t)}"><b>${n}</b>${u}</button>`).join("")}
      <button id="f-repos-ok" class="primaire" ${c.phase === "sol" ? "" : "disabled"}>${libRepos10(S.reposChoix || "nuit:1")}</button></div>`, { aide: "Le temps avance d'autant dans l'appli, sans attendre. Les nuits en plus récupèrent mais créent du retard sur le planning.", resume: resRepos })}
    <button class="tuile-pp" id="f-passeport" title="${esc(tr("passeport.ouvrir_aide"))}"><span class="tp-titre"><span class="pp-ic">🛂</span>${tr("passeport.bouton")}</span>
      <span class="tp-resume">${(() => { const r = c.passeport_resume; if (!r) return "Ouvrir le passeport";
        return `${r.cachets} tampon${r.cachets > 1 ? "s" : ""} · ${r.pays} pays${r.dernier ? ` · dernier : ${esc(r.dernier)}` : ""}`; })()}</span></button>`;
}
function tabSponsors(c) {
  const sp = c.sponsor;
  const engSp = (c.engagements || []).filter((e) => sp && e.qui === sp.nom);
  const clauses = sp ? sp.clauses.map((cl) => { const e = engSp.find((x) => x.titre === cl.titre); const st = e && (ETATS_ENG[e.etat] || ETATS_ENG.en_cours);
    return `<div class="clause"><span><b>${esc(cl.titre)}</b><small>${esc(cl.texte)}</small>${e ? `<small class="eng-live ${e.etat}">Ce segment : ${esc(e.texte)}</small>` : ""}</span>
    <span>${e ? `<span class="tag ${st[1]}">${st[0]}</span>` : ""}${cl.violations ? `<span class="tag danger">${cl.violations} manquement${cl.violations > 1 ? "s" : ""}</span>` : e ? "" : `<span class="tag ok">respectée</span>`}</span></div>`; }).join("") : "";
  const parts = c.partenaires.map((p) => `<div class="carte dom" style="--dom:var(--sponsors)"><div style="display:flex;justify-content:space-between"><b>${esc(p.nom)}</b><span class="tag dom">${esc(p.categorie_nom)}</span></div>${descSp(p.nom)}
    <div class="note">${esc(p.texte)}</div><dl class="kv" style="margin-top:6px"><dt>Par segment</dt><dd>${eur(p.paiement)}</dd><dt>Segments restants</dt><dd>${p.segments_restants}</dd>
    <dt>Segments jugés</dt><dd>${p.jalons_tenus} tenu${p.jalons_tenus > 1 ? "s" : ""} · ${p.jalons_partiels || 0} partiel${(p.jalons_partiels || 0) > 1 ? "s" : ""} · ${p.jalons_rates} raté${p.jalons_rates > 1 ? "s" : ""}</dd></dl>
    ${c.jugements_partenaires?.[p.id] ? `<div class="note">${esc(c.jugements_partenaires[p.id])}</div>` : ""}
    ${(c.engagements || []).filter((e) => e.qui === p.nom).map((e) => `<div class="eng-qui">Segment en cours · jalon payé à l'étape fixe</div>${ligneEngagement(e)}`).join("")}</div>`).join("") || `<div class="note">Aucun partenaire sous contrat.</div>`;
  const signable = c.phase === "sol" && c.segment && c.segment.suivi.legs === 0;
  const offres = c.offres_partenaires.map((o) => `<div class="carte" style="--dom:var(--sponsors)"><div style="display:flex;justify-content:space-between"><b>${esc(o.nom)}</b><span class="tag dom">${esc(o.categorie_nom)}</span></div>${descSp(o.nom)}
    <div class="note">${esc(o.texte)}</div><div class="note">${eur(o.paiement)} par segment · ${o.duree} segments${c.jugements_partenaires?.[o.id] ? ` · ${esc(c.jugements_partenaires[o.id])}` : ""}</div>
    <div class="ligne"><button data-signer="${o.id}" ${signable ? "" : "disabled"}>Signer</button></div></div>`).join("");
  const offresSp = c.offres_sponsors.map((s) => `<div class="sponsor-offre"><div class="haut"><b>${esc(s.nom)}</b><span class="tag dom" style="--dom:var(--sponsors)">${esc(s.personnalite_nom)}</span></div>${descSp(s.nom)}
    <div class="chiffres trois"><div><div class="lbl">Avance</div><div class="val">${eur(s.avance)}</div></div><div><div class="lbl">Par étape</div><div class="val">${eur(s.versement)}</div></div><div title="Versées à 25, 50 et 75 % du tour et à l'arrivée (4 parts égales)"><div class="lbl">Primes de jalon</div><div class="val">${eur(s.prime_finale)}</div></div></div>
    <ul>${s.clauses.map((x) => `<li><b>${esc(x.titre)}</b> : ${esc(x.texte)}</li>`).join("")}</ul><div class="ligne"><button data-signer-sp="${s.id}" ${signable ? "" : "disabled"}>Signer</button></div></div>`).join("");
  const cats = { sponsor: "Sponsor principal", partenaires: "Partenaires", marques: "Marques", objectifs: "Objectifs", comite: "Comité", records: "Records", public: "Dons du public" };
  const tot = {}; c.comptes.forEach((m) => { if (cats[m.categorie] && m.montant > 0) tot[m.categorie] = (tot[m.categorie] || 0) + m.montant; });
  const max = Math.max(1, ...Object.values(tot));
  const rev = Object.entries(cats).map(([k, l]) => `<div class="barre-rev"><span>${l}</span><span class="rail"><i style="width:${((tot[k] || 0) / max) * 100}%"></i></span><span class="m">${eur(tot[k] || 0)}</span></div>`).join("");
  return `<div class="titre-dom" style="--dom:var(--sponsors)">${tr("affaires.sponsors")}</div>
    <div style="--dom:var(--sponsors)">${gauge("Sérieux", c.jauges.serieux, 100, { coul: "var(--sponsors)", bas: "Baisse avec les clauses non tenues, objectifs manqués, retards, déroutements, accidents, triche. Monte avec les objectifs réussis, les rendez-vous sponsor honorés et les décisions prudentes." })}</div>
    <h2>Sponsor principal</h2>
    ${sp ? `<div class="carte dom" style="--dom:var(--sponsors)"><div style="display:flex;justify-content:space-between;align-items:baseline"><b style="font-size:16px">${esc(sp.nom)}</b>
      <span class="tag ${sp.actif ? "ok" : "danger"}">${sp.actif ? sp.personnalite_nom : "contrat perdu"}</span></div>${descSp(sp.nom)}
      <div class="note">${esc(sp.texte)}</div>
      ${(() => {   // contrat : versement d'étape, puis les primes de jalon sur une frise du tour (position actuelle)
        const n = c.nb_etapes || 1, faites = c.etape_suivante - 1, jp = sp.jalons_prime || [];
        // frise du tour : départ (avance), primes de jalon à 25, 50, 75 % et prime d'arrivée, placées selon leur étape fixe
        const icaoEt = (k) => S.route?.etapes?.[k]?.icao || "";
        const points = [{ pos: 0, fait: true, haut: `🛫 ${icaoEt(0)}`, txt: eur(sp.avance || 0), titre: "Avance versée à la signature" },
          ...jp.map((j, k) => { const fin = k === jp.length - 1;
            return { pos: (100 * j.etape) / n, fait: j.verse != null, haut: `${j.etape} ${icaoEt(j.etape)}`, txt: fin ? "Prime<br>d'arrivée" : eur(j.verse != null ? j.verse : j.montant),
              titre: fin ? `Prime d'arrivée (${eur(j.montant)}, étape ${j.etape}) : avec le solde final, elle devient l'héritage du tour suivant`
                : `Prime de jalon à ${j.pct} % du tour : étape fixe ${j.etape}${j.verse != null ? " · versée" : ` · encore ${Math.max(0, j.etape - faites)} étape(s)`}, rognée en cas de retard` }; })];
        const cases = `<div class="frise-primes"><div class="rail"><i style="width:${Math.min(100, (100 * faites) / n)}%"></i></div>
          ${points.map((x, k) => `<div class="pt ${x.fait ? "fait" : ""} ${k === 0 ? "premier" : k === points.length - 1 ? "dernier" : ""}" style="left:${x.pos}%" title="${esc(x.titre)}"><em>${esc(x.haut)}</em><b></b><span>${x.txt}</span></div>`).join("")}</div>`;
        return `<div class="contrat-sp">
          <div class="cs-etape"><span class="lbl">Par étape fixe</span><b>${eur(sp.versement)}</b><small>${sp.versements} versement${sp.versements > 1 ? "s" : ""} reçu${sp.versements > 1 ? "s" : ""}</small></div>
          ${jp.length ? `<div class="cs-jalons"><span class="lbl">Avance et primes <span class="gris">· étape ${faites} / ${n}</span></span>
            ${cases}</div>` : ""}</div>`;
      })()}
      ${sec("clauses", "Clauses", clauses, { resume: sp.clauses.some((cl) => cl.violations) ? `${sp.clauses.filter((cl) => cl.violations).length} non tenue(s)` : "toutes respectées" })}
      ${c.renegociation ? sec("renego", "Renégociation", `<div class="note" style="margin:0">Hausse visée : +${Math.round(c.renegociation.hausse * 100)} % sur les versements et les primes de jalon · risque de refus ${Math.round(c.renegociation.risque_refus * 100)} % (selon le sérieux).</div>
        ${c.renegociation.conditions.map((x) => `<div class="note" style="margin:2px 0">${x.ok ? "✓" : "✗"} ${esc(x.libelle)}</div>`).join("")}
        <div class="ligne"><button id="f-renegocier" ${c.renegociation.possible ? "" : "disabled"}>Renégocier le contrat</button></div>`,
        { ouvert: false, resume: sp.renegocie ? "faite" : c.renegociation.possible ? "possible maintenant" : `${c.renegociation.conditions.filter((x) => !x.ok).length} condition(s) manquante(s)` }) : ""}</div>` : ""}
    ${blocCourriers(c)}
    ${offresSp ? `<h2>Nouveaux sponsors intéressés</h2>${offresSp}` : ""}
    ${sec("partenaires", "Partenaires techniques", parts, { compte: `${c.partenaires.length}/${c.pilote.moral < 30 ? 1 : 3}` })}
    ${offres ? `<h2>Offres à cette étape</h2>${signable ? "" : `<div class="note">Les offres se signent avant le premier leg du segment.</div>`}${offres}` : ""}
    ${sec("revenus", "Revenus cumulés", rev, { ouvert: false, resume: eur(Object.values(tot).reduce((a, b) => a + b, 0)) })}`;
}
// courriers officiels du sponsor : logo et signature fournis dans web/sponsors/<dossier>/ (sinon monogramme et signature manuscrite)
S.spImgs = {};
async function chargerImagesSponsors() { try { S.spImgs = await api("/api/sponsors/images"); S.sigContenu = ""; } catch (e) { /* dossier absent */ } }
function blocCourriers(c) {
  const ls = (c.courriers || []).slice().reverse();
  if (!ls.length) return "";
  const nl = ls.filter((l) => !l.lu).length;
  return sec("courrier", "Courrier", `<div class="courriers">${ls.map((l) => `<button class="courrier-ligne ${l.lu ? "" : "non-lu"}" data-courrier="${l.id}"><span class="enveloppe">✉</span>
      <span class="txt"><b>${esc(l.objet)}</b><small>${esc(l.sponsor)} · ${jjmm(l.horloge)}</small></span>${l.lu ? "" : '<span class="point"></span>'}</button>`).join("")}</div>`,
    { ouvert: nl > 0 || S.secs.courrier === true, compte: `${ls.length} lettre${ls.length > 1 ? "s" : ""}${nl ? ` · ${nl} non lue${nl > 1 ? "s" : ""}` : ""}` });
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
  const permis = b.permis.map((p) => `<div class="clause"><span><b>${esc(p.nom)}</b> <span class="tag">${FORMALITES[p.type]}</span><small>${p.type === "aucune" ? "Aucune formalité" : `${eur(p.cout)} · ${p.delai_reel_j > p.delai_j ? `${Math.ceil(p.delai_reel_j)} j (sérieux bas)` : `${p.delai_j} j`} · entrée prévue ${jjmm(p.entree)}${p.detail?.date_obtention && p.etat === "demande" ? ` · obtention ${jjmm(p.detail.date_obtention)}` : ""}`}</small>
      ${p.urgence ? `<small class="echeance ${p.urgence}">${p.urgence === "tard" ? `Trop tard pour la procédure normale (échéance ${jjmm(p.echeance)}) : attente sur place, ou procédure urgente` : `À demander avant le ${jjmm(p.echeance)}`}</small>` : ""}</span>
    <span>${p.etat === "obtenu" ? '<span class="tag ok">obtenu</span>' : p.etat === "inutile" ? "" : p.etat === "demande" ? `<span class="tag alerte">en cours</span> ${sol ? `<button data-permis-attendre="${p.code}" style="padding:2px 6px;font-size:11px">Attendre</button>` : ""}` :
      `${p.etat === "refuse" ? '<span class="tag danger">refusé</span>' : ""} ${sol ? `<button data-permis="${p.code}" style="padding:2px 6px;font-size:11px">Demander</button> <button data-permis-urgent="${p.code}" style="padding:2px 6px;font-size:11px">Urgent ×3</button>` : ""}`}</span></div>`).join("");
  const sv = b.offre_sauvetage;
  return `<h2 style="display:flex;justify-content:space-between;align-items:baseline">Trésorerie${aideI(`Le carburant doit toujours être payé. Découvert : 0,1 %/jour d'intérêts. Après ${b.jours_avant_faillite} jours sous le plafond, la faillite peut être déclarée : fin du tour, puis nouvelle campagne.`)} <button id="f-comptes" class="lien10" style="margin-left:auto">Historique des comptes</button></h2>
    <div class="chiffres trois"><div><div class="lbl">Solde</div><div class="val ${c.tresorerie < 0 ? "neg" : ""}">${eur(c.tresorerie)}</div></div>
      <div><div class="lbl">Plafond découvert</div><div class="val">${eur(b.plafond)}</div></div><div><div class="lbl">Jours sous plafond</div><div class="val ${b.jours_sous_plafond ? "neg" : ""}">${b.jours_sous_plafond}/${b.jours_avant_faillite}</div></div></div>
    ${b.faillite_possible ? `<div class="carte" style="border-color:var(--danger)"><b>Déclarer faillite</b><div class="note">La campagne s'arrête et entre dans l'historique. Un nouveau tour repart de zéro.</div><div class="ligne"><button class="danger" id="f-faillite">Déclarer faillite</button></div></div>` : ""}
    ${sv ? `<div class="carte" style="border-color:var(--danger)"><b>Offre de sauvetage : ${esc(sv.nom)}</b>${descSp(sv.nom)}<div class="note">+${eur(sv.montant)} immédiatement, ${sv.duree} segments de clauses dures (pénalité ${eur(sv.penalite)} par manquement) :</div>
      <ul class="note">${sv.clauses.map((x) => `<li>${esc(x)}</li>`).join("")}</ul><div class="ligne"><button class="primaire" id="f-sauv-oui">Accepter</button><button id="f-sauv-non">Refuser</button></div></div>` : ""}
    ${b.sauvetage ? `<div class="bandeau alerte">Contrat de sauvetage ${esc(b.sauvetage.nom)} : ${b.sauvetage.segments_restants} segment(s) restants.</div>` : ""}
    ${sec("permis", "Permis de survol et visas", (permis || '<div class="note">Rien à demander pour l\'instant.</div>') + '<div class="ligne" style="justify-content:flex-end"><button class="lien10" data-passeport>Voir le passeport</button></div>', { resume: (() => { const a = b.permis.filter((p) => p.urgence); return a.length ? `${a.length} à demander` : "à jour"; })(), cls: b.permis.some((p) => p.urgence === "tard" || p.urgence === "bientot") ? "urgent" : "" })}
    ${(() => { const l = c.liquide; if (!l) return "";
      const pm = l.porte_monnaie.map((x) => `<div class="clause"><span><b>${esc(x.texte)}</b><small>${x.devise} · ≈ ${eur(x.eur)}</small></span>${x.devise === l.devise ? `<span class="tag ok tag-devise">${esc(tr("liquide.devise_pays")).replace(" ", "<br>")}</span>` : ""}</div>`).join("") || `<div class="note">${tr("liquide.rien")}</div>`;
      const retrait = l.distributeur ? `<div class="ligne"><select id="f-liq-montant">${l.retraits.map((r) => `<option value="${r.eur}" data-texte="${esc(r.texte)}" data-frais="${r.frais}">${esc(r.texte)} · ≈ ${eur(r.eur)} · ${esc(tr("liquide.frais", { frais: eur(r.frais) }))}</option>`).join("")}</select><button id="f-liq-retrait">${tr("liquide.retirer")}</button></div>` : `<div class="note">${tr("liquide.pas_distributeur_ici")}</div>`;
      // bureau de change : aux étapes fixes seulement ; ailleurs, bouton grisé qui explique la règle
      const aideChange = tr("liquide.change_aide", { pct: Math.round((l.perte_change || 0.06) * 100) }) + (l.change ? "" : " " + tr("liquide.change_ailleurs"));
      const change = l.porte_monnaie.some((x) => x.devise !== l.devise) ? `<div class="ligne"><button id="f-liq-change" ${l.change ? "" : "disabled"} title="${esc(aideChange)}">${tr("liquide.changer")}</button></div>` : "";
      return sec("liquide", tr("liquide.titre"), `${(c.anticipation || []).filter((x) => x.type === "liquide").map((x) => `<small class="echeance ${x.niveau}" style="display:block;margin-bottom:4px">${esc(x.texte)}</small>`).join("")}<div class="note">${esc(tr("liquide.devise_ici", { nom: l.nom, code: l.devise }))}${l.exige_ici ? ` · <b>${tr("liquide.exige_ici")}</b>` : ""}</div>${pm}${retrait}${change}`,
        { ouvert: l.exige_ici || (c.anticipation || []).some((x) => x.type === "liquide"), cls: (c.anticipation || []).some((x) => x.type === "liquide") ? "urgent" : "", resume: tr("liquide.resume", { valeur: l.porte_monnaie.length ? l.porte_monnaie.map((x) => esc(x.texte)).join(" + ") : eur(0) }), aide: tr("liquide.aide") }); })()}
    ${(() => {   // dédouanement sur demande : entrer dans un pays par un terrain sans douane, sans amende
      const dd = b.dedouanements || [];
      const lignes = dd.map((x) => `<div class="clause"><span><b>${esc(x.icao)} — ${esc(x.nom)}</b><small>${esc(x.pays)} · surtaxe ${eur(x.prix)} · évite l'amende de ${eur(x.amende)} et −5 de sérieux</small></span>
        <span>${x.demande ? `<span class="tag ${x.actif ? "ok" : "alerte"}">${x.actif ? "entrée autorisée" : `autorisée dès ${esc(x.actif_local || "")}`}</span>`
          : `<button data-dedouane="${esc(x.icao)}">Demander (${eur(x.prix)})</button>`}</span></div>`).join("");
      const nb = dd.filter((x) => x.demande).length;
      return sec("douane", "Dédouanement sur demande", `${lignes || '<div class="note">Aucun terrain sans douane à l\'entrée d\'un pays sur l\'itinéraire.</div>'}
        <div class="ligne"><input id="f-dd-icao" placeholder="Autre terrain (OACI)" maxlength="6" style="max-width:190px;text-transform:uppercase"><button id="f-dd-ok">Demander</button></div>`,
        { ouvert: false, resume: nb ? `${nb} demandé${nb > 1 ? "s" : ""}` : dd.length ? `${dd.length} terrain${dd.length > 1 ? "s" : ""} sans douane` : "rien à prévoir",
          aide: `Pour entrer dans un pays par un terrain sans douane sans payer d'amende : les autorités douanières sont prévenues et autorisent l'entrée par ce terrain. À demander au moins ${b.dedouanement_preavis_h} h avant l'arrivée (au sol ou en vol), surtaxe payée tout de suite. Utile pour changer d'escale en cas de retard ou pour sauter un aéroport douanier.` });
    })()}
    ${sec("prets", "Prêts", `${prets}<div class="ligne"><input id="f-pret" type="number" min="100" step="100" value="${Math.min(S.pret, b.capacite_pret)}"><button id="f-pret-ok" ${b.capacite_pret > 0 ? "" : "disabled"}>Emprunter (10 %)</button></div>`,
      { ouvert: false, resume: b.prets.length ? `reste ${eur(b.prets.reduce((s, p) => s + p.restant, 0))}` : `aucun · capacité ${eur(b.capacite_pret)}`, aide: "Remboursé par retenue de 30 % sur chaque revenu (sponsor, comité, partenaires, objectifs, dons)." })}
    ${sec("assurances", "Assurances", ["avion", "sante"].map((t) => `<div class="clause"><span><b>${t === "avion" ? "Avion" : "Santé"}</b><small>${eur(b.primes[t])}/jour</small></span>
      <span><button data-assurance="${t}" data-actif="${b.assurance[t] ? 0 : 1}" ${sol && b.a_etape_fixe ? "" : "disabled"} title="${t === "avion" ? "Réparations au-delà de 300 € de franchise, remplacement après accident (franchise 10 %)." : "Soins, hôpital, évacuation sanitaire."}">${b.assurance[t] ? "Résilier" : "Souscrire"}</button></span></div>`).join(""),
      { ouvert: false, resume: ["avion", "sante"].filter((t) => b.assurance[t]).map((t) => (t === "avion" ? "avion" : "santé")).join(", ") || "aucune", aide: "Souscription et résiliation aux étapes fixes. Avion : réparations au-delà de 300 € de franchise, remplacement après accident. Santé : soins, hôpital, évacuation sanitaire. Exclusions : triche, usure signalée non traitée." })}
    ${sec("planning", "Planning", `<div class="ligne"><button id="f-replanifier" ${sol && b.a_etape_fixe && c.retard > 0 && b.replanifications < 3 ? "" : "disabled"}>Annoncer un nouveau planning (+${c.retard} j)</button></div>`,
      { ouvert: false, resume: `${b.replanifications}/3 replanifications`, aide: "Coût : sérieux −5×n, −2 % de followers ×n, avenant sur la prime finale (−10 %×n). À une étape fixe uniquement." })}
    ${sec("secours", "Sauvegardes de secours", `<div class="ligne"><button id="f-secours">Voir les sauvegardes de secours</button></div>`,
      { ouvert: false, resume: "5 copies automatiques", aide: "Une copie de la partie est faite à chaque leg et à chaque étape fixe (les 5 plus récentes sont gardées). En cas de fichier abîmé ou de blocage, une copie peut être restaurée." })}`;
}

/** v0.10 : cadran circulaire (Pilote) — chiffre au centre, anneau coloré, repères de seuil, tendance. */
function cadran(label, val, o = {}) {
  const r = 38, C = 2 * Math.PI * r, v = Math.max(0, Math.min(100, val));
  const rep = (o.seuils || []).map((x) => { const a = (x / 100) * 2 * Math.PI - Math.PI / 2;
    return `<line x1="${50 + 32 * Math.cos(a)}" y1="${50 + 32 * Math.sin(a)}" x2="${50 + 44 * Math.cos(a)}" y2="${50 + 44 * Math.sin(a)}" />`; }).join("");
  return `<div class="cadran" style="--c:${o.coul || "var(--dom)"}" ${o.bas ? `title="${esc(o.bas)}"` : ""}>
    <svg viewBox="0 0 100 100"><circle class="cd-fond" cx="50" cy="50" r="${r}"/><circle class="cd-val" cx="50" cy="50" r="${r}" stroke-dasharray="${(C * v) / 100} ${C}" transform="rotate(-90 50 50)"/><g class="cd-seuils">${rep}</g></svg>
    <b>${n0(val)}</b><span class="cd-lbl">${label}${fleches(o.tend)}</span>
    <span class="cd-rail"><i style="width:${v}%"></i>${(o.seuils || []).map((x) => `<em style="left:${x}%"></em>`).join("")}</span></div>`;
}

/** v0.10 : choix de repos (une ou deux nuits, pause de 2 ou 4 h), validé par un bouton. */
const REPOS10 = [["nuit:1", "1", "nuit", "Une nuit ici : récupération, coût d'hébergement."], ["nuit:2", "2", "nuits", "Deux nuits ici : meilleure récupération, mais retard possible sur le planning."],
  ["pause:2", "2 h", "pause", "Pause de 2 h : fatigue −8, repas si l'escale le permet."], ["pause:4", "4 h", "pause", "Pause de 4 h : fatigue −16, repas si l'escale le permet."]];
function libRepos10(k) { const [t, n] = k.split(":"); return t === "nuit" ? `Valider : ${n} nuit${n > 1 ? "s" : ""}` : `Valider : pause de ${n} h`; }
