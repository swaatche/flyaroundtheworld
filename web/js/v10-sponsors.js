"use strict";
// v0.10 : page Sponsors repensée. Plus d'empilement de sections repliables : le contrat du sponsor principal (dossier),
// la boîte aux lettres (courriers en papier, cachet pour les non lus), les partenaires côte à côte, les revenus en fin de page.

function spFrise(c, sp) {
  const n = c.nb_etapes || 1, faites = c.etape_suivante - 1, jp = sp.jalons_prime || [];
  if (!jp.length) return "";
  const icaoEt = (k) => S.route?.etapes?.[k]?.icao || "";
  const points = [{ pos: 0, fait: true, haut: `🛫 ${icaoEt(0)}`, txt: eur(sp.avance || 0), titre: "Avance versée à la signature" },
    ...jp.map((j, k) => { const fin = k === jp.length - 1;
      return { pos: (100 * j.etape) / n, fait: j.verse != null, haut: `${j.etape} ${icaoEt(j.etape)}`, txt: fin ? "Prime<br>d'arrivée" : eur(j.verse != null ? j.verse : j.montant),
        titre: fin ? `Prime d'arrivée (${eur(j.montant)}, étape ${j.etape}) : avec le solde final, elle devient l'héritage du tour suivant`
          : `Prime de jalon à ${j.pct} % du tour : étape fixe ${j.etape}${j.verse != null ? " · versée" : ` · encore ${Math.max(0, j.etape - faites)} étape(s)`}, rognée en cas de retard` }; })];
  return `<div class="sp10-frise"><div class="sp10-frise-tete">Avance et primes <span>étape ${faites} sur ${n}</span></div>
    <div class="frise-primes"><div class="rail"><i style="width:${Math.min(100, (100 * faites) / n)}%"></i></div>
    ${points.map((x, k) => `<div class="pt ${x.fait ? "fait" : ""} ${k === 0 ? "premier" : k === points.length - 1 ? "dernier" : ""}" style="left:${x.pos}%" title="${esc(x.titre)}"><em>${esc(x.haut)}</em><b></b><span>${x.txt}</span></div>`).join("")}</div></div>`;
}

function spContrat(c, sp) {
  if (!sp) return `<section class="sp10-contrat vide"><p>Aucun sponsor principal sous contrat.</p></section>`;
  const engSp = (c.engagements || []).filter((e) => e.qui === sp.nom);
  const clauses = sp.clauses.map((cl) => {
    const e = engSp.find((x) => x.titre === cl.titre); const st = e && (ETATS_ENG[e.etat] || ETATS_ENG.en_cours);
    const pastille = cl.violations ? `<span class="tag danger">${cl.violations} manquement${cl.violations > 1 ? "s" : ""}</span>` : "";
    const etat = e ? `<span class="tag ${st[1]}">${st[0]}</span>` : cl.violations ? "" : `<span class="tag ok">respectée</span>`;
    return `<li class="sp10-clause ${e ? e.etat : ""}"><div><b>${esc(cl.titre)}</b><p>${esc(cl.texte)}</p>${e ? `<p class="sp10-live">Ce segment : ${esc(e.texte)}</p>` : ""}</div><div class="sp10-etats">${etat}${pastille}</div></li>`;
  }).join("");
  const rn = c.renegociation;
  const renego = rn ? `<div class="sp10-renego"><div><b>Renégociation</b>
      <span>${sp.renegocie ? "déjà faite pour ce tour" : `+${Math.round(rn.hausse * 100)} % visés sur les versements et les primes · risque de refus ${Math.round(rn.risque_refus * 100)} %`}</span>
      ${sp.renegocie ? "" : `<ul>${rn.conditions.map((x) => `<li class="${x.ok ? "ok" : ""}">${x.ok ? "✓" : "✗"} ${esc(x.libelle)}</li>`).join("")}</ul>`}</div>
      ${sp.renegocie ? "" : `<button id="f-renegocier" ${rn.possible ? "" : "disabled"}>Renégocier</button>`}</div>` : "";
  return `<section class="sp10-contrat ${sp.actif ? "" : "perdu"}">
    <header><div><h3>${esc(sp.nom)}</h3><span class="sp10-perso">${sp.actif ? esc(sp.personnalite_nom) : "contrat perdu"}</span></div>
      <div class="sp10-versement"><b>${eur(sp.versement)}</b><span>par étape fixe · ${sp.versements} versement${sp.versements > 1 ? "s" : ""} reçu${sp.versements > 1 ? "s" : ""}</span></div></header>
    ${descSp(sp.nom)}<p class="sp10-attente">${esc(sp.texte)}</p>
    ${spFrise(c, sp)}
    <h4>Clauses du contrat</h4><ul class="sp10-clauses">${clauses}</ul>
    ${renego}</section>`;
}

// courriers : des lettres sur papier, cachet de cire tant qu'elles ne sont pas lues
function blocCourriers(c) {
  const ls = (c.courriers || []).slice().reverse();
  const nl = ls.filter((l) => !l.lu).length;
  const lettre = (l) => {
    const im = S.spImgs?.[l.dossier] || {};
    const ini = l.sponsor.split(/[\s&]+/).filter(Boolean).slice(0, 2).map((m) => m[0].toUpperCase()).join("");
    // v0.10 : icône d'enveloppe — fermée si non lu, ouverte si lu
    const ico = l.lu
      ? '<svg class="sp10-env" viewBox="0 0 32 28" aria-label="Lu"><path d="M3 12 L16 3 L29 12 V26 H3 Z" fill="#e9dfca" stroke="#7a6a50" stroke-width="1.6" stroke-linejoin="round"/><path d="M3 12 L16 20 L29 12" fill="none" stroke="#7a6a50" stroke-width="1.6" stroke-linejoin="round"/></svg>'
      : '<svg class="sp10-env" viewBox="0 0 32 28" aria-label="Non lu"><rect x="3" y="6" width="26" height="18" rx="2" fill="#e9dfca" stroke="#7a6a50" stroke-width="1.6"/><path d="M3.5 7 L16 17 L28.5 7" fill="none" stroke="#7a6a50" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    return `<button class="sp10-lettre ${l.lu ? "" : "non-lu"}" data-courrier="${l.id}" title="${l.lu ? "Courrier lu" : "Courrier non lu : cliquer pour l'ouvrir"}">
      <span class="sp10-embleme">${im.logo ? `<img src="${im.logo}" alt="">` : esc(ini)}</span>
      <span class="sp10-lettre-txt"><span class="sp10-objet">${esc(l.objet)}</span><span class="sp10-de">${esc(l.sponsor)}, le ${jjmm(l.horloge)}</span></span>
      ${ico}</button>`;

  };
  return `<section class="sp10-courrier"><h3>Courrier ${nl ? `<span class="sp10-nl">${nl} non lu${nl > 1 ? "s" : ""}</span>` : ""}</h3>
    ${ls.length ? `<div class="sp10-lettres">${ls.map(lettre).join("")}</div>` : `<p class="sp10-vide">Pas encore de courrier. Les sponsors écrivent à la signature et lors des événements du calendrier.</p>`}</section>`;
}

function spPartenaires(c) {
  const max = c.pilote.moral < 30 ? 1 : 3;
  const cartes = c.partenaires.map((p) => {
    const eng = (c.engagements || []).filter((e) => e.qui === p.nom).map(ligneEngagement).join("");
    const reste = "●".repeat(Math.min(12, p.segments_restants));
    return `<article class="sp10-part"><header><b>${esc(p.nom)}</b><span class="tag dom" style="--dom:var(--sponsors)">${esc(p.categorie_nom)}</span></header>
      ${descSp(p.nom)}<p class="sp10-attente">${esc(p.texte)}</p>
      <div class="sp10-part-chiffres"><div><b>${eur(p.paiement)}</b><span>par segment</span></div>
        <div title="${p.segments_restants} segment(s) restant(s)"><b class="sp10-points">${reste}</b><span>${p.segments_restants} restant${p.segments_restants > 1 ? "s" : ""}</span></div>
        <div><b>${p.jalons_tenus}<i>/</i>${p.jalons_partiels || 0}<i>/</i>${p.jalons_rates}</b><span>tenus, partiels, ratés</span></div></div>
      ${c.jugements_partenaires?.[p.id] ? `<p class="sp10-note">${esc(c.jugements_partenaires[p.id])}</p>` : ""}
      ${eng ? `<div class="sp10-eng"><span>Ce segment, jalon payé à l'étape fixe</span>${eng}</div>` : ""}</article>`;
  }).join("");
  return `<section class="sp10-partenaires"><h3>Partenaires techniques <span>${c.partenaires.length} sur ${max}</span></h3>
    ${cartes ? `<div class="sp10-grille sp10-partage" style="--n:${c.partenaires.length}">${cartes}</div>` : `<p class="sp10-vide">Aucun partenaire sous contrat. Des offres arrivent aux étapes fixes.</p>`}</section>`;
}

function spOffres(c) {
  const signable = c.phase === "sol" && c.segment && c.segment.suivi.legs === 0;
  const offresSp = c.offres_sponsors.map((s) => `<article class="sp10-offre"><header><b>${esc(s.nom)}</b><span class="tag dom" style="--dom:var(--sponsors)">${esc(s.personnalite_nom)}</span></header>${descSp(s.nom)}
    <div class="sp10-part-chiffres"><div><b>${eur(s.avance)}</b><span>d'avance</span></div><div><b>${eur(s.versement)}</b><span>par étape</span></div></div>
    <ul class="sp10-offre-clauses">${s.clauses.map((x) => `<li><b>${esc(x.titre)}</b> : ${esc(x.texte)}</li>`).join("")}</ul>
    <button class="primaire" data-signer-sp="${s.id}" ${signable ? "" : "disabled"}>Signer avec ${esc(s.nom)}</button></article>`).join("");
  const offres = c.offres_partenaires.map((o) => `<article class="sp10-offre"><header><b>${esc(o.nom)}</b><span class="tag dom" style="--dom:var(--sponsors)">${esc(o.categorie_nom)}</span></header>${descSp(o.nom)}
    <p class="sp10-attente">${esc(o.texte)}</p><div class="sp10-part-chiffres"><div><b>${eur(o.paiement)}</b><span>par segment</span></div><div><b>${o.duree}</b><span>segments</span></div></div>
    ${c.jugements_partenaires?.[o.id] ? `<p class="sp10-note">${esc(c.jugements_partenaires[o.id])}</p>` : ""}
    <button class="primaire" data-signer="${o.id}" ${signable ? "" : "disabled"}>Signer avec ${esc(o.nom)}</button></article>`).join("");
  if (!offresSp && !offres) return "";
  return `<section class="sp10-offres"><h3>Offres à signer</h3>${signable ? "" : `<p class="sp10-note">Les offres se signent au sol, avant le premier leg du segment.</p>`}
    <div class="sp10-grille">${offresSp}${offres}</div></section>`;
}

function spRevenus(c) {
  const cats = { sponsor: "Sponsor principal", partenaires: "Partenaires", marques: "Marques", objectifs: "Objectifs", comite: "Comité", records: "Records", public: "Dons du public" };
  const tot = {}; c.comptes.forEach((m) => { if (cats[m.categorie] && m.montant > 0) tot[m.categorie] = (tot[m.categorie] || 0) + m.montant; });
  const somme = Object.values(tot).reduce((a, b) => a + b, 0);
  const max = Math.max(1, ...Object.values(tot));
  const lignes = Object.entries(cats).filter(([k]) => tot[k]).sort((a, b) => tot[b[0]] - tot[a[0]])
    .map(([k, l]) => `<div class="sp10-rev"><span>${l}</span><span class="sp10-rev-rail"><i style="width:${(tot[k] / max) * 100}%"></i></span><b>${eur(tot[k])}</b></div>`).join("");
  return `<section class="sp10-revenus"><h3>Revenus depuis le départ <span>${eur(somme)}</span></h3>${lignes || `<p class="sp10-vide">Rien encore.</p>`}</section>`;
}

function tabSponsors(c) {
  const s = c.jauges.serieux;
  return `<div class="sp10">
    <header class="sp10-tete"><h2>Sponsors</h2>
      <div class="sp10-serieux" title="Sérieux aux yeux des sponsors. Baisse avec les clauses non tenues, les objectifs manqués, les retards, les déroutements, les accidents et la triche. Monte avec les objectifs réussis et les rendez-vous honorés.">
        <span>Sérieux</span><b class="${s < 30 ? "neg" : ""}">${Math.round(s)}</b><span class="sp10-serieux-rail"><i style="width:${Math.max(0, Math.min(100, s))}%"></i></span></div></header>
    ${spOffres(c)}
    <div class="sp10-haut">${spContrat(c, c.sponsor)}${blocCourriers(c)}</div>
    ${spPartenaires(c)}
    ${spRevenus(c)}</div>`;
}
