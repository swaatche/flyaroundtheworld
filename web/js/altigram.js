"use strict";
// Altigram : le réseau social (profil, fil, publications, stars).
// =================================================================== Altigram (clone Instagram)
const IG = {
  coeur: '<svg viewBox="0 0 24 24"><path d="M12 20.5s-7.5-4.6-9.3-9.2C1.4 7.9 3.6 4.5 7 4.5c2.1 0 3.6 1.2 5 3 1.4-1.8 2.9-3 5-3 3.4 0 5.6 3.4 4.3 6.8-1.8 4.6-9.3 9.2-9.3 9.2z"/></svg>',
  bulle: '<svg viewBox="0 0 24 24"><path d="M20.7 16.6A9 9 0 1 0 17 20.4L21.5 21.5z"/></svg>',
  envoi: '<svg viewBox="0 0 24 24"><line x1="22" y1="3" x2="9.218" y2="10.083"/><polygon points="11.698 20.334 22 3.001 2 3.001 9.218 10.084 11.698 20.334"/></svg>',
  signet: '<svg viewBox="0 0 24 24"><path d="M19 21l-7-6.2L5 21V3h14z"/></svg>',
  maison: '<svg viewBox="0 0 24 24"><path d="M3 10.5L12 3l9 7.5V21h-6v-6H9v6H3z"/></svg>',
  plus: '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="5"/><path d="M12 7.5v9M7.5 12h9"/></svg>',
  retour: '<svg viewBox="0 0 24 24"><path d="M15 4l-8 8 8 8"/></svg>',
  croix: '<svg viewBox="0 0 24 24"><path d="M5 5l14 14M19 5L5 19"/></svg>',
  grille: '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18"/><path d="M9 3v18M15 3v18M3 9h18M3 15h18"/></svg>',
  points: '<svg viewBox="0 0 24 24"><circle cx="5" cy="12" r="1.3" fill="currentColor"/><circle cx="12" cy="12" r="1.3" fill="currentColor"/><circle cx="19" cy="12" r="1.3" fill="currentColor"/></svg>',
  coche: '<svg viewBox="0 0 24 24"><path d="M6 12.5l4 4 8-9"/></svg>',
  photo: '<svg viewBox="0 0 24 24"><rect x="2.5" y="5" width="19" height="15" rx="3"/><circle cx="12" cy="12.5" r="4"/><path d="M8 5l1.5-2h5L16 5"/></svg>',
  repost: '<svg viewBox="0 0 24 24"><path d="M17 2l4 4-4 4M3 11V9a3 3 0 0 1 3-3h15M7 22l-4-4 4-4M21 13v2a3 3 0 0 1-3 3H3"/></svg>',
  personne: '<svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 21c1-5 4-7 8-7s7 2 8 7"/></svg>',
};
const igNb = (n) => Math.round(n).toLocaleString("fr-FR");
const igHash = (s) => [...String(s)].reduce((h, ch) => (h * 31 + ch.charCodeAt(0)) >>> 0, 7);
const igPseudo = (c) => (c.pseudo || "pilote").replace(/^@/, "");
function igQuand(iso, ref) {
  const m = Math.max(0, (new Date(ref) - new Date(iso)) / 60000);
  if (m < 1) return "À l'instant";
  if (m < 60) return `Il y a ${Math.round(m)} minute${m >= 1.5 ? "s" : ""}`;
  const h = m / 60; if (h < 24) return `Il y a ${Math.round(h)} heure${h >= 1.5 ? "s" : ""}`;
  const j = h / 24; if (j < 7) return `Il y a ${Math.round(j)} jour${j >= 1.5 ? "s" : ""}`;
  return new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "long" });
}
// Portrait généré (« photo » de profil) : fond dégradé, silhouette, teintes dérivées du pseudo.
// photos réelles des stars : web/stars/<id>/profil.jpg, 01.jpg, 02.jpg…
S.starImgs = {};
async function chargerImagesStars() {
  try { S.starImgs = await api("/api/stars/images"); S.sigContenu = ""; } catch (e) { /* dossier absent : portraits dessinés */ }
}
function igPortrait(star, taille) {
  const photo = S.starImgs[star.id]?.profil;
  if (photo) return `<img class="ig-av" src="${photo}" alt="" style="width:${taille}px;height:${taille}px;object-fit:cover">`;
  if (star.marque) {   // logo de marque par défaut : monogramme
    const ini = (star.nom || "?").split(/[\s&]+/).filter(Boolean).slice(0, 2).map((m) => m[0].toUpperCase()).join("");
    return `<span class="ig-av" style="width:${taille}px;height:${taille}px;display:inline-grid;place-items:center;background:${star.couleur || "#555"};color:#fff;font:700 ${Math.round(taille * 0.36)}px/1 Georgia, serif;letter-spacing:.5px">${esc(ini)}</span>`;
  }
  const h = igHash(star.pseudo || star.id); const c = star.couleur || "#888";
  const peau = ["#f1c7a5", "#d9a77f", "#b07a52", "#8a5a3b", "#e8b896"][h % 5];
  const cheveux = ["#2b1d14", "#5a3a22", "#c9a35a", "#111", "#8b4a2b", "#ddd"][(h >> 3) % 6];
  const habit = ["#fafafa", "#20242a", "#1d4e89", "#7a2e2e", "#2f5d3a"][(h >> 6) % 5];
  const id = "p" + h;
  return `<svg class="ig-av" style="width:${taille}px;height:${taille}px" viewBox="0 0 100 100"><defs><linearGradient id="${id}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${c}"/><stop offset="1" stop-color="#111"/></linearGradient></defs>
    <rect width="100" height="100" fill="url(#${id})"/><path d="M14 104c2-22 16-32 36-32s34 10 36 32z" fill="${habit}"/><rect x="43" y="56" width="14" height="18" rx="6" fill="${peau}"/>
    <ellipse cx="50" cy="44" rx="17" ry="20" fill="${peau}"/><path d="M32 44c-2-18 8-27 18-27s21 7 18 27c-2-9-7-14-18-15-10 1-16 6-18 15z" fill="${cheveux}"/></svg>`;
}
function igMoi(c, taille) {
  const url = S.igEdit?.apercuAvatar !== undefined && S.ig?.page === "editer" ? S.igEdit.apercuAvatar : c.social.profil?.avatar_url;
  if (url) return `<img class="ig-av moi" src="${url}" alt="" style="width:${taille}px;height:${taille}px;object-fit:cover">`;
  return `<span class="ig-av moi" style="width:${taille}px;height:${taille}px;font-size:${Math.round(taille * 0.4)}px">${esc((c.pilote_nom || "?")[0].toUpperCase())}</span>`;
}
const igAnneau = (html, cls = "") => `<span class="ig-anneau ${cls}">${html}</span>`;
const igBadgeHtml = `<span class="ig-badge">${IG.coche}</span>`;
const igB = (st) => (st && st.verifie === false ? "" : igBadgeHtml);
const igBadge = igBadgeHtml;

// ------------------------------------------------------------ suivi des nouveautés (animations)
function igSuivre(c) {
  const posts = c.social.posts; const notifs = c.notifications || [];
  if (!S.igConnus) { S.igConnus = new Set(posts.map((p) => p.id)); S.igNotifs = notifs.length; S.igAnim = {}; S.igAime = S.igAime || new Set(); S.igVusStars = new Set(); S.igActiviteVue = notifs.length; return; }
  for (const p of posts) {
    if (S.igConnus.has(p.id)) continue;
    S.igConnus.add(p.id);
    S.igAnim[p.id] = { t0: performance.now(), duree: 4500, likes: p.likes, com: p.commentaires || 0 };
    S.igRecent = p.id;
    setTimeout(() => igBulleActivite(p), 4600);
    igTick();
  }
  if (notifs.length < S.igNotifs) S.igNotifs = notifs.length;
  for (const n of notifs.slice(S.igNotifs)) {
    const st = c.stars.find((x) => x.id === n.star);
    if (n.type === "abonnement" && st) igBanniere(igPortrait(st, 36), `<b>${esc(st.pseudo)}</b> ${igB(st)} s'est abonné(e) au compte.`);
    else if (st && /partage/i.test(n.texte)) igBanniere(igPortrait(st, 36), `<b>${esc(st.pseudo)}</b> a partagé une publication dans sa story.`);
    else if (st && n.type === "star" && n.texte.startsWith("«") && S.ig?.page !== "dm:" + st.id)
      igBanniere(igPortrait(st, 36), `<b>${esc(st.pseudo)}</b> ${igB(st)} · nouveau message<br><span style="color:#a8a8a8">${esc(n.texte.replace(/^«\s*|\s*».*$/g, "").slice(0, 60))}…</span>`);
  }
  S.igNotifs = notifs.length;
}
function igValeur(p, k) {
  const a = S.igAnim?.[p.id]; const fin = k === "likes" ? p.likes : p.commentaires || 0;
  if (!a) return fin;
  const t = Math.min(1, (performance.now() - a.t0) / a.duree);
  if (t >= 1) { return fin; }
  return Math.round(fin * (1 - Math.pow(1 - t, 3)));
}
function igTick() {
  if (igTick.actif) return; igTick.actif = true;
  const pas = () => {
    let reste = false;
    for (const [id, a] of Object.entries(S.igAnim || {})) {
      const p = S.snap?.campagne?.social.posts.find((x) => x.id === id); if (!p) continue;
      const fini = performance.now() - a.t0 >= a.duree; if (!fini) reste = true;
      const aime = S.igAime.has(id) ? 1 : 0;
      document.querySelectorAll(`[data-cnt-likes="${id}"]`).forEach((e) => { e.textContent = igNb(igValeur(p, "likes") + aime - (e.dataset.moins ? 1 : 0)); e.classList.toggle("anim", !fini); });
      document.querySelectorAll(`[data-cnt-com="${id}"]`).forEach((e) => { e.textContent = igNb(igValeur(p, "com")); });
      if (fini) delete S.igAnim[id];
    }
    if (reste) requestAnimationFrame(pas); else igTick.actif = false;
  };
  requestAnimationFrame(pas);
}
function igCalque() {
  const ig = document.querySelector(".ig"); if (!ig) return null;
  const r = ig.getBoundingClientRect(); let k = $("#ig-calque");
  if (!k) { k = document.createElement("div"); k.id = "ig-calque"; document.body.appendChild(k); }
  Object.assign(k.style, { left: r.left + "px", top: r.top + "px", width: r.width + "px", height: r.height + "px" });
  return k;
}
function igBanniere(avatar, html) {
  const now = Date.now(); const t = Math.max(now, (igBanniere.suivante || 0));
  igBanniere.suivante = t + 3100;
  setTimeout(() => igBanniereMontrer(avatar, html), t - now);
}
function igBanniereMontrer(avatar, html) {
  const k = S.onglet === "reseau" && igCalque();
  if (!k) { toast(html.replace(/<[^>]+>/g, ""), true); return; }
  const b = document.createElement("div"); b.className = "ig-banniere"; b.innerHTML = `${avatar}<span>${html}</span>`;
  k.appendChild(b); setTimeout(() => b.remove(), 3100);
}
function igBulleActivite(p) {
  const k = S.onglet === "reseau" && igCalque();
  const txt = `♥ ${igNb(p.likes)} · 💬 ${igNb(p.commentaires || 0)} · +${igNb(p.nouveaux)} abonnés`;
  if (!k) { toast(`${RESEAU} : ${txt}`, true); return; }
  const b = document.createElement("div"); b.className = "ig-bulle-activite";
  b.innerHTML = `<span>${IG.coeur}${kfmt(p.likes)}</span><span>${IG.bulle}${kfmt(p.commentaires || 0)}</span><span>${IG.personne}+${kfmt(p.nouveaux)}</span>`;
  k.appendChild(b); setTimeout(() => b.remove(), 5200);
}

// ------------------------------------------------------------ pages
function tabReseau(c) {
  S.ig = S.ig || { page: "feed" };
  const page = S.ig.page; const s = c.social;
  const nonVue = (c.notifications || []).slice(S.igActiviteVue ?? 0).some((n) => n.type === "abonnement" || n.type === "star");
  let haut, corps;
  if (page === "editer") {
    haut = `<button data-ig="profil">${IG.retour}</button><span class="ig-titre">Modifier le profil</span><button class="ig-lien" id="ige-ok">Terminé</button>`; corps = igEditer(c);
  } else if (page === "profil") { haut = `<span class="ig-titre">${esc(igPseudo(c))}</span><button>${IG.points}</button>`; corps = igProfil(c); }
  else if (page === "abonnes" || page === "abonnements") { haut = `<button data-ig="profil">${IG.retour}</button><span class="ig-titre">${esc(igPseudo(c))}</span>`; corps = igAbonnes(c, page); }
  else if (page === "activite") { haut = `<button data-ig="feed">${IG.retour}</button><span class="ig-titre">Notifications</span>`; corps = igActivite(c); }
  else if (page === "nouveau") {
    haut = `<button data-ig="feed">${IG.croix}</button><span class="ig-titre">Nouvelle publication</span>${S.captureSel ? `<button class="ig-lien" data-publier>Partager</button>` : ""}`;
    corps = igNouveau(c);
  } else if (page === "dm") {
    haut = `<button data-ig="feed">${IG.retour}</button><span class="ig-titre">${esc(igPseudo(c))}</span>`; corps = igBoite(c);
  } else if (page.startsWith("dm:")) {
    const st = c.stars.find((x) => "dm:" + x.id === page);
    if (!st) { S.ig.page = "dm"; return tabReseau(c); }
    haut = `<button data-ig="dm">${IG.retour}</button><button class="ig-titre" data-ig="star:${st.id}" style="gap:8px">${igPortrait(st, 28)}<span>${esc(st.pseudo)} ${igB(st)}</span></button>`;
    corps = igConversation(c, st);
  } else if (page.startsWith("star:")) {
    const st = c.stars.find((x) => "star:" + x.id === page);
    if (!st) { S.ig.page = "feed"; return tabReseau(c); }
    haut = `<button data-ig="feed">${IG.retour}</button><span class="ig-titre">${esc(st.pseudo)} ${igB(st)}</span><button>${IG.points}</button>`; corps = igStar(c, st);
  } else {
    haut = `<span class="ig-logo">${RESEAU}</span><button class="ig-icone" data-ig="activite">${IG.coeur}${nonVue ? '<span class="ig-pastille"></span>' : ""}</button><button class="ig-icone" data-ig="dm">${IG.envoi}${(() => { const n = c.stars.filter((x) => x.dm_non_lus > 0).length; return n ? `<span class="ig-compte">${n}</span>` : ""; })()}</button>`;
    corps = igFeed(c);
  }
  const nav = [["feed", IG.maison], ["nouveau", IG.plus], ["activite", IG.coeur], ["profil", null]].map(([k, ic]) =>
    `<button data-ig="${k}" class="${page === k ? "actif" : ""}">${ic || igMoi(c, 26).replace('class="ig-av moi"', 'class="ig-av moi mini-avatar"')}</button>`).join("");
  const statut = `<div class="ig-statut"><span class="heure" data-ig-heure>${esc(igHeure())}</span><span class="ile"></span><span class="icones">
    <span class="reseau${S.igSignal ? "" : " aucun"}" data-ig-reseau><span class="sans">Aucun service</span><svg viewBox="0 0 18 12"><rect x="0" y="8" width="3" height="4" rx="1"/><rect x="5" y="5.5" width="3" height="6.5" rx="1" opacity=".3"/><rect x="10" y="3" width="3" height="9" rx="1" opacity=".3"/><rect x="15" y="0" width="3" height="12" rx="1" opacity=".3"/></svg><b>E</b></span>
    <span class="batterie"></span></span></div>`;
  return `<div class="ig-cadre"><div class="ig">${statut}<div class="ig-haut">${haut}</div><div class="ig-corps">${corps}</div><nav class="ig-nav">${nav}</nav><button class="ig-home" data-ig-quitter title="Quitter ${RESEAU} (Échap)" aria-label="Quitter ${RESEAU}"></button></div>
    <button class="ig-quitter" data-ig-quitter title="Quitter ${RESEAU} (Échap)" aria-label="Quitter ${RESEAU}">${IG.croix}<span>Quitter</span></button></div>`;
}
function igStories(c) {
  const moi = `<button class="ig-story" data-ig="nouveau"><span style="position:relative">${igAnneau(igMoi(c, 58), "vu")}<span style="position:absolute;right:0;bottom:2px;width:20px;height:20px;border-radius:50%;background:var(--ig-blue);border:2px solid #000;display:grid;place-items:center;font-weight:700;font-size:15px;line-height:1">+</span></span><span>Story</span></button>`;
  const stars = c.stars.slice().sort((a, b) => (S.igVusStars.has(a.id) ? 1 : 0) - (S.igVusStars.has(b.id) ? 1 : 0)).map((st) =>
    `<button class="ig-story" data-ig="star:${st.id}">${igAnneau(igPortrait(st, 58), S.igVusStars.has(st.id) ? "vu" : "")}<span>${esc(st.pseudo)}</span></button>`).join("");
  return `<div class="ig-stories">${moi}${stars}</div>`;
}
function igMedia(p) {
  if (p.type !== "resume") return `<div class="ig-media" data-ig-tap="${p.id}"><img src="${p.url}" alt="" draggable="false"></div>`;
  const st = p.stats;
  const fond = carteResume(st.trace);
  return `<div class="ig-media resume ${fond ? "avec-carte" : ""}" data-ig-tap="${p.id}">${fond}<div class="titre-etape">${esc((p.legende.split(":")[1] || p.legende).trim())}</div>
    ${fond ? '<div class="ig-espace"></div>' : miniTrace(st.trace).replace("<svg ", '<svg class="trace" ')}
    <div class="stats"><span><b>${st.legs}</b>legs</span><span><b>${st.heures} h</b>de vol</span><span><b>${vol(st.carburant_l)}</b>essence</span><span><b>${st.retard_j > 0 ? "+" + st.retard_j + " j" : "✓"}</b>planning</span></div></div>`;
}
// hashtag copiable en un clic (pour le reprendre dans une publication)
function igTag(h) { return `<span class="ig-tag" data-copier="${esc(h)}" title="${esc(tr("commun.cliquer_copier", { texte: h }))}">${esc(h)}</span>`; }
function igLegende(txt) { return esc(txt).replace(/(#[\wÀ-ÿ]+)/g, (m) => igTag(m)).replace(/(@[\w.]+)/g, '<span style="color:#e0f1ff">$1</span>'); }
function igPost(c, p) {
  const aime = S.igAime.has(p.id); const anim = !!S.igAnim[p.id];
  const likes = igValeur(p, "likes") + (aime ? 1 : 0); const com = igValeur(p, "com");
  const sous = p.type === "sponsorise" || p.marque ? `<small class="sponso">Partenariat rémunéré avec ${esc(p.marque || p.mention || "")}</small>` : p.lieu ? `<small>${esc(p.lieu)}</small>` : "";
  const partageurs = (p.partage_par || []).map((nom) => c.stars.find((x) => x.nom === nom)).filter(Boolean);
  const ligneLikes = partageurs.length
    ? `Aimé par <b>${esc(partageurs[0].pseudo)}</b> et <b><span data-cnt-likes="${p.id}" data-moins="1">${igNb(likes - 1)}</span> autres personnes</b>`
    : `<span data-cnt-likes="${p.id}" class="ig-chiffre ${anim ? "anim" : ""}">${igNb(likes)}</span> J'aime`;
  return `<article class="ig-post ${S.igRecent === p.id && anim ? "entre" : ""}" id="igp-${p.id}">
    <div class="ig-post-haut">${igAnneau(igMoi(c, 32), "vu")}<div class="noms"><b>${esc(igPseudo(c))}</b>${sous}</div><button data-ig-menu="${p.id}" title="Options">${IG.points}</button></div>
    ${igMedia(p)}
    <div class="ig-actions"><button data-ig-aime="${p.id}" class="${aime ? "aime" : ""}">${IG.coeur}</button><button>${IG.bulle}</button><button>${IG.envoi}</button><button class="droite">${IG.signet}</button></div>
    <div class="ig-likes">${ligneLikes}</div>
    ${p.legende && p.type !== "resume" ? `<div class="ig-legende"><b>${esc(igPseudo(c))}</b>${igLegende(p.legende)}</div>` : p.type === "resume" ? `<div class="ig-legende"><b>${esc(igPseudo(c))}</b>${igLegende(p.legende)} · ${esc(p.stats.itineraire)} · objectif ${esc(p.stats.objectif)}</div>` : ""}
    ${partageurs.length ? `<div class="ig-partage">${IG.repost.replace("<svg", '<svg style="width:13px;height:13px;vertical-align:-2px"')} Partagé par ${partageurs.map((x) => `<b>${esc(x.pseudo)}</b>`).join(", ")}</div>` : ""}
    ${com ? `<div class="ig-com">Afficher les <span data-cnt-com="${p.id}">${igNb(com)}</span> commentaires</div>` : ""}
    <div class="ig-date">${igQuand(p.horloge, c.horloge_utc)}</div></article>`;
}
function igFeed(c) {
  const posts = c.social.posts.slice().reverse();
  const vide = `<div class="ig-vide">${IG.photo}<h4>Partager des photos</h4><div>Les captures partagées pendant le tour du monde apparaissent ici.</div><button class="ig-lien" data-ig="nouveau" style="margin-top:14px">Partager une première photo</button></div>`;
  return igStories(c) + (posts.length ? posts.map((p) => igPost(c, p)).join("") : vide);
}
function igGrilleMoi(c) {
  return c.social.posts.slice().reverse().map((p) => `<button class="tuile" data-ig-voir="${p.id}">${p.type === "resume"
    ? `<div class="ig-media resume" style="aspect-ratio:auto;height:100%">${miniTrace(p.stats.trace).replace("<svg ", '<svg class="trace" ')}</div>` : `<img src="${p.url}" alt="">`}
    ${p.partage_par ? `<span class="coin">${IG.repost}</span>` : ""}
    <span class="survol"><span>${IG.coeur}${kfmt(p.likes)}</span><span>${IG.bulle}${kfmt(p.commentaires || 0)}</span></span></button>`).join("");
}
function igProfil(c) {
  const s = c.social; const pos = c.position?.icao || "";
  return `<div class="ig-profil"><div class="ig-profil-haut">${igAnneau(igMoi(c, 84), s.posts.length ? "" : "vu")}
    <div class="ig-compteurs"><div><b>${igNb(s.posts.length)}</b><span>publications</span></div><button data-ig="abonnes"><b>${kfmt(s.followers)}</b><span>followers</span></button><button data-ig="abonnements"><b>${c.stars.filter((x) => x.suivi).length}</b><span>suivi(e)s</span></button></div></div>
    <div class="ig-nom">${esc(c.pilote_nom)}</div>
    <div class="ig-bio"><span class="gris">Pilote · aventurier</span>${s.profil?.bio ? "\n" + igLegende(s.profil.bio) : ""}
✈️ Tour du monde en solitaire
📍 Étape ${c.etape_suivante} · ${esc(pos)}${c.sponsor && c.sponsor.actif ? `\n🤝 avec ${esc(c.sponsor.nom)}` : ""}${s.profil?.lien ? `\n<span class="ig-lien-bio">🔗 ${esc(s.profil.lien)}</span>` : ""}</div>
    <div class="ig-boutons"><button class="ig-btn" data-ig="editer">Modifier le profil</button><a class="ig-btn" href="/api/social/export" download title="Toutes les publications dans une page HTML autonome">Exporter (HTML)</a></div></div>
    <div class="ig-onglets"><button>${IG.grille}</button></div>
    ${s.posts.length ? `<div class="ig-grille">${igGrilleMoi(c)}</div>` : `<div class="ig-vide">${IG.photo}<h4>Aucune publication</h4></div>`}`;
}
// listes Abonnés / Suivi(e)s. Seuls les comptes connus (stars, marques, proches) sont chargés ;
// le reste de la liste « ne charge pas » : en tour du monde, le réseau (EDGE ou aucun service) ne suit pas.
function igAbonnes(c, page) {
  const abonnes = c.stars.filter((st) => !st.desinteresse);
  const suivis = c.stars.filter((st) => st.suivi);
  const liste = page === "abonnes" ? abonnes : suivis;
  const onglets = `<div class="ig-abo-onglets"><button data-ig="abonnes" class="${page === "abonnes" ? "actif" : ""}"><b>${kfmt(c.social.followers)}</b> followers</button><button data-ig="abonnements" class="${page === "abonnements" ? "actif" : ""}"><b>${suivis.length}</b> suivi(e)s</button></div>`;
  const recherche = `<div class="ig-abo-recherche"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg><span>Rechercher</span></div>`;
  const ligne = (st) => `<div class="ig-abo-ligne"><button class="ig-abo-qui" data-ig="star:${st.id}">${igPortrait(st, 50)}<span class="txt"><b>${esc(st.pseudo)} ${igB(st)}</b><small>${esc(st.nom)}</small></span></button>
      ${page === "abonnes" && !st.suivi ? `<button class="ig-btn bleu" data-suivre="${st.id}">Suivre en retour</button>` : `<button class="ig-btn" data-ig="dm:${st.id}">Message</button>`}</div>`;
  const reste = page === "abonnes" ? Math.max(0, c.social.followers - abonnes.length) : 0;
  const vide = !liste.length && !reste ? `<div class="ig-vide">${IG.personne}<h4>${page === "abonnes" ? "Followers" : "Comptes suivis"}</h4><div>${page === "abonnes" ? "Les personnes qui suivent le tour apparaîtront ici." : "Les comptes suivis apparaîtront ici."}</div></div>` : "";
  const pied = reste ? `<div class="ig-abo-echec" data-ig-abo-echec>${igAboEchec(reste)}</div>` : "";
  return onglets + recherche + (liste.length ? `<div class="ig-section-titre">${page === "abonnes" ? "Tous les followers" : "Comptes suivis"}</div>` : "") + liste.map(ligne).join("") + vide + pied;
}
function igAboEchec(reste) {
  return `<div class="ig-abo-flou">${Array.from({ length: 3 }, () => `<div class="ig-abo-squelette"><i></i><span><em></em><em></em></span></div>`).join("")}</div>
    <div class="ig-abo-msg"><b>${S.igSignal ? "Impossible de charger la suite" : "Aucune connexion Internet"}</b>
    ${igNb(reste)} autre${reste > 1 ? "s" : ""} follower${reste > 1 ? "s" : ""} · ${S.igSignal ? "connexion EDGE trop lente" : "aucun service"}<button class="ig-lien" data-ig-abo-reessayer>Réessayer</button></div>`;
}
function igBriefsMarque(st) {
  const b = st.brief;
  const actif = b ? `<div class="ig-carte-defi"><b>📸 Demande en cours : ${esc(b.titre)}</b>${esc(b.texte)}<br><span class="gris">Cachet ${eur(b.cachet_eur)} · à publier avant le ${jjmm(b.echeance)} avec ${igTag(st.hashtag)} dans la légende</span></div>`
    : `<div class="ig-carte-defi" style="border-style:dashed"><b>📸 Pas de demande en cours</b>La marque reprendra contact quand le tour passera dans sa région.</div>`;
  const ico = { reussi: "✅", expire: "⌛", manque: "—" }, lib = { reussi: "réalisé", expire: "délai dépassé", manque: "région déjà passée" };
  const faits = (st.briefs_faits || []).map((f) => `<div>${ico[f.statut] || ""} ${esc(f.titre)} <span class="gris">· ${lib[f.statut] || f.statut}</span></div>`).join("");
  return actif + (faits ? `<div class="ig-carte-defi" style="border-style:dashed"><b>Demandes passées</b>${faits}</div>` : "");
}
// followers affichés d'un compte : audience de base + nous (si on le suit) + retombées de nos publications
// (marque : publications avec son hashtag ; star ou marque : publications qui la mentionnent en @pseudo)
const igSansAcc = (t) => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
function igAudience(c, st) {
  let n = st.audience + (st.suivi ? 1 : 0);
  const tag = st.hashtag ? igSansAcc(st.hashtag) : null; const at = "@" + igSansAcc(st.pseudo);
  for (const p of c.social?.posts || []) {
    const l = igSansAcc(p.legende);
    if (tag && l.includes(tag)) n += Math.round((p.likes || 0) * 0.02);     // le hashtag fait découvrir la marque
    if (l.includes(at)) n += Math.round((p.likes || 0) * 0.01);             // la mention renvoie vers le compte
  }
  return n;
}
// nombre de publications affiché : plausible pour le type de compte (les profils ne montrent que 9 vraies photos)
function igNbPubs(st) {
  const reelles = (S.starImgs[st.id]?.photos || []).length; const h = igHash(st.id + "pubs");
  const fictif = st.locale ? 24 + h % 160 : st.proche ? 38 + h % 90 : st.marque ? 260 + h % 1500 : 340 + h % 2700;
  return reelles ? Math.max(reelles, fictif) : 0;
}
const igRoue = () => `<span class="ig-roue">${Array.from({ length: 8 }, (_, i) => `<i style="transform:rotate(${i * 45}deg);opacity:${0.25 + i * 0.1}"></i>`).join("")}</span>`;
function igPubEchec(reste) {
  return `<div class="ig-abo-msg"><b>${S.igSignal ? "Impossible de charger les publications" : "Aucune connexion Internet"}</b>
    ${igNb(reste)} autre${reste > 1 ? "s" : ""} publication${reste > 1 ? "s" : ""} · ${S.igSignal ? "connexion EDGE trop lente" : "aucun service"}<button class="ig-lien" data-ig-pub-reessayer>Réessayer</button></div>`;
}
// lance (ou relance) le faux chargement de la suite d'un profil : roue 1,5 à 3,5 s puis échec
function igPubCharger(z) {
  const id = z.dataset.igPubSuite; const reste = +z.dataset.reste;
  z.innerHTML = igRoue(); clearTimeout(z._t);
  z._t = setTimeout(() => {
    (S.igPubEchec = S.igPubEchec || new Set()).add(id);
    if (!z.isConnected) return;
    z.innerHTML = igPubEchec(reste);
    z.querySelector("[data-ig-pub-reessayer]").onclick = () => { S.igPubEchec.delete(id); igPubCharger(z); };
  }, 1500 + Math.random() * 2000);
}
/** Ce qui compte pour une star : ce qu'elle aime voir publié, ce qui la touche, ses défis, la suite de son histoire. */
function igAideAffinite(st) {
  const a = st.affinite_aide; if (!a || st.desinteresse) return "";
  const l = [];
  if (a.publier) l.push(["📷", "Aime voir publiées", a.publier]);
  if (a.touche.length) l.push(["💬", "Réagit à", a.touche.join(", ")]);
  l.push(["🎯", "Défis", "relever ceux qui sont proposés (ils apparaissent sur un itinéraire) ; les manquer ou les laisser expirer déçoit"]);
  if (a.rival) l.push(["⚔️", "Rivalité", `réussir un défi de ${a.rival} est mal vu`]);
  l.push(["🤝", "Attentions", `${st.suivi ? "" : "suivre le compte en retour, "}aimer ses messages`]);
  return `${a.prochain ? `<div class="ig-aff-prochain">Prochaine étape : ${esc(a.prochain.texte)}</div>` : ""}
    <details class="ig-aff-aide" data-ig-aide-aff ${S.igAideAff ? "open" : ""}><summary>Ce qui compte pour ${esc(st.nom.replace(/^(Pr|Dr|Cdt|Capt\.?) /, "").split(" ")[0])}</summary>
    <ul>${l.map(([i, t, x]) => `<li><span class="ic">${i}</span><span><b>${t} :</b> ${esc(x)}</span></li>`).join("")}</ul></details>`;
}
function igStar(c, st) {
  const h = igHash(st.pseudo); const nbPubs = igNbPubs(st); const nbAbo = st.proche ? 63 + ((h >>> 4) % 40) : st.marque ? 12 + ((h >>> 4) % 140) : 90 + ((h >>> 4) % 900);
  const photos = S.starImgs[st.id]?.photos || [];
  const reelles = photos.map((u, i) => `<div class="tuile" data-star-photo="${i}"><img src="${u}" alt="" loading="lazy"></div>`).join("");
  // au-delà des photos réelles (9 max), la suite du profil « charge »… et échoue faute de réseau
  const reste = nbPubs - photos.length;
  const tuiles = reelles + (reste > 0 && photos.length ? Array.from({ length: Math.min(6, reste) }, () => `<div class="tuile ig-tuile-vide"></div>`).join("") : "");
  const suite = reste > 0 && photos.length ? `<div class="ig-pub-suite" data-ig-pub-suite="${st.id}" data-reste="${reste}">${S.igPubEchec?.has(st.id) ? igPubEchec(reste) : igRoue()}</div>` : "";
  const msgs = (st.messages || []).filter((m) => m.type !== "abonnement").slice().reverse().map((m) => `<div class="ig-bulle">${esc(m.texte)}<small>${igQuand(m.horloge, c.horloge_utc)}</small></div>`).join("");
  return `<div class="ig-profil"><div class="ig-profil-haut">${igAnneau(igPortrait(st, 84), "vu")}
    <div class="ig-compteurs"><div><b>${igNb(nbPubs)}</b><span>publications</span></div><div><b>${(() => { const n = igAudience(c, st); return n < 1e6 ? igNb(n) : kfmt(n); })()}</b><span>followers</span></div><div><b>${igNb(nbAbo)}</b><span>suivi(e)s</span></div></div></div>
    <div class="ig-nom">${esc(st.nom)} ${igB(st)}</div>
    <div class="ig-bio"><span class="gris">${esc(st.profil)}</span>
${esc(st.bio)}
📍 ${esc(st.origine)}</div>
    ${st.marque ? `<div class="ig-affinite">🏷️ Compte de marque · hashtag <b>${igTag(st.hashtag)}</b></div>` : st.proche ? `<div class="ig-affinite">❤️ Abonnée de tout cœur, quoi qu'il arrive.</div>` : `<div class="ig-affinite">Affinité · ${n0(st.affinite)}/100${st.desinteresse ? " · ne suit plus l'aventure" : ""}${st.partages ? ` · ${st.partages} partage(s)` : ""}<div class="rail"><i style="width:${st.affinite}%"></i>${st.affinite_aide?.prochain ? `<span class="seuil" style="left:${st.affinite_aide.prochain.seuil}%" title="Prochain palier : ${st.affinite_aide.prochain.seuil}"></span>` : ""}</div></div>${igAideAffinite(st)}`}
    <div class="ig-boutons"><button class="ig-btn ${st.suivi ? "" : "bleu"}" data-suivre="${st.id}">${st.suivi ? "Suivi(e) ⌄" : st.desinteresse ? "Suivre" : "Suivre en retour"}</button><button class="ig-btn" data-ig="dm:${st.id}">Message</button></div>
    <div style="margin-top:8px;font-size:12px;color:var(--ig-sec)">${st.desinteresse ? "Désabonné(e)" : `<span class="ig-chip" style="margin:0">Abonné(e)</span> depuis ${st.depuis ? igQuand(st.depuis, c.horloge_utc).toLowerCase() : "peu"}`}${st.rival ? ` · rival de ${esc(st.rival)}` : ""}</div></div>
    ${st.defi ? `<div class="ig-carte-defi"><b>🎯 Défi : ${esc(st.defi.titre)}</b>${st.defi.lieu_attente ? esc(tr("lieu.carte_attente")) : `Échéance ${jjmm(st.defi.echeance)}${st.defi.engage ? " · engagé" : " · proposé sur un itinéraire du prochain choix"}`}</div>` : ""}
    ${st.marque || st.proche ? "" : `<div class="ig-carte-defi" style="border-style:dashed"><b>🔑 Porte possible</b>${esc(st.porte)}</div>`}

    <div class="ig-onglets"><button>${IG.grille}</button></div>${tuiles ? `<div class="ig-grille">${tuiles}</div>${suite}` : `<div class="ig-vide" style="padding:36px 16px">${IG.photo || ""}<b>Aucune publication</b></div>`}`;
}
function igEditer(c) {
  const p = c.social.profil || {};
  if (!S.igEdit) S.igEdit = { nom: p.nom || c.pilote_nom, pseudo: p.pseudo || igPseudo(c), bio: p.bio || "", lien: p.lien || "", avatar: p.avatar || null, apercuAvatar: p.avatar_url || null, choix: false };
  const e = S.igEdit;
  const caps = c.social.captures.slice().reverse();
  const choix = e.choix ? `<div class="ig-choix" style="margin-top:10px">${caps.map((x) => `<button data-ige-avatar="${x.id}" class="${x.id === e.avatar ? "sel" : ""}"><img src="${x.url}" alt=""></button>`).join("")
    || '<div class="ig-vide" style="grid-column:1/-1;padding:16px">Aucune capture. ${esc(tr("altigram.mode_photo"))}</div>'}</div>
    ${e.avatar ? '<button class="ig-lien" data-ige-avatar="" style="color:var(--ig-red)!important;margin-top:8px">Supprimer la photo actuelle</button>' : ""}` : "";
  const champ = (id, lib, val, extra = "") => `<label class="ig-edit"><span>${lib}</span><input id="ige-${id}" value="${esc(val)}" ${extra}></label>`;
  return `<div style="text-align:center;padding:18px 14px 8px">${igMoi(c, 86)}<div><button class="ig-lien" id="ige-photo" style="margin-top:10px">${e.choix ? "Fermer" : "Modifier la photo"}</button></div>${choix}</div>
    <div class="ig-form">${champ("nom", "Nom", e.nom, 'maxlength="30"')}${champ("pseudo", "Nom d'utilisateur", e.pseudo, 'maxlength="30" autocapitalize="off" spellcheck="false"')}
    <label class="ig-edit"><span>Bio</span><textarea id="ige-bio" maxlength="150" rows="3">${esc(e.bio)}</textarea><small id="ige-compte">${e.bio.length} / 150</small></label>
    ${champ("lien", "Lien", e.lien, 'maxlength="60" placeholder="Ajouter un lien"')}</div>
    <div class="ig-reglages">Le nom et le nom d'utilisateur apparaissent sur les publications, le profil et dans les messages privés.</div>`;
}
function igBoite(c) {
  const convs = c.stars.filter((st) => st.dm?.length).sort((a, b) => (a.dm[a.dm.length - 1].horloge < b.dm[b.dm.length - 1].horloge ? 1 : -1));
  if (!convs.length) return `<div class="ig-vide">${IG.envoi}<h4>Messages</h4><div>Les messages privés apparaissent ici.</div></div>`;
  return `<div class="ig-section-titre">Messages</div>` + convs.map((st) => {
    const der = st.dm[st.dm.length - 1]; const nl = st.dm_non_lus > 0;
    return `<button class="ig-conv ${nl ? "non-lu" : ""}" data-ig="dm:${st.id}">${igAnneau(igPortrait(st, 52), nl ? "" : "vu")}
      <span class="txt"><b>${esc(st.nom)}</b><small>${nl ? `${st.dm_non_lus > 1 ? st.dm_non_lus + " nouveaux messages" : esc(der.texte)}` : esc(der.texte)} · ${igQuand(der.horloge, c.horloge_utc).replace("Il y a ", "")}</small></span>
      ${nl ? '<span class="ig-point-bleu"></span>' : ""}</button>`;
  }).join("");
}
function igConversation(c, st) {
  const bulles = st.dm.map((m) => `<div class="ig-dm ${m.aime ? "aime" : ""}" data-dm-aimer="${st.id}|${m.horloge}" title="Double-clic pour aimer">
      <span class="ig-dm-texte">${esc(m.texte)}${m.suite ? `<small>${esc(m.suite)}</small>` : ""}${m.aime ? '<span class="ig-dm-reaction">❤️</span>' : ""}</span>
      <button class="ig-dm-coeur" data-dm-coeur="${st.id}|${m.horloge}" title="${m.aime ? "Ne plus aimer" : "Aimer"}">${IG.coeur}</button>
      <div class="ig-dm-heure">${igQuand(m.horloge, c.horloge_utc)}</div></div>`).join("");
  return `<div class="ig-dm-entete">${igPortrait(st, 76)}<b>${esc(st.nom)}</b><small>${esc(st.pseudo)} · ${kfmt(igAudience(c, st))} followers</small>
      <button class="ig-btn" data-ig="star:${st.id}" style="flex:0;margin-top:8px">Voir le profil</button></div>
    <div class="ig-dm-fil">${bulles || '<div class="ig-vide">Aucun message.</div>'}${(S.igEnvois?.[st.id] || []).map((e, k) => `
      <div class="ig-dm moi ${e.etat}"><span class="ig-dm-texte">${esc(e.texte)}</span>${e.etat === "echec" ? '<span class="ig-dm-erreur" title="Non envoyé">!</span>' : ""}
        <div class="ig-dm-heure">${e.etat === "envoi" ? "Envoi…" : `Échec de l'envoi : problème de réseau. <button class="ig-lien" data-dm-reessayer="${st.id}|${k}">Réessayer</button>`}</div></div>`).join("")}</div>
    <div class="ig-dm-saisie"><input id="ige-dm" placeholder="Message…" value="${esc(S.igBrouillon?.[st.id] || "")}" autocomplete="off"><button class="ig-lien" id="ig-dm-envoyer" data-star="${st.id}">Envoyer</button></div>`;
}
function igActivite(c) {
  S.igActiviteVue = (c.notifications || []).length;
  const items = [];
  for (const n of c.notifications || []) {
    const st = c.stars.find((x) => x.id === n.star);
    if (n.type === "abonnement" && st) items.push({ t: n.horloge, html: `<button data-ig="star:${st.id}">${igPortrait(st, 44)}</button><span class="txt"><b>${esc(st.pseudo)}</b> ${igB(st)} s'est abonné(e) au compte. <small>${igQuand(n.horloge, c.horloge_utc)}</small></span><button class="ig-btn bleu" style="flex:0" data-ig="star:${st.id}">Voir</button>` });
    else if (n.type === "star" && st && n.texte.startsWith("«")) items.push({ t: n.horloge, html: `<button data-ig="dm:${st.id}">${igPortrait(st, 44)}</button><span class="txt"><b>${esc(st.pseudo)}</b> a envoyé un message. <small>${igQuand(n.horloge, c.horloge_utc)}</small></span><button class="ig-btn" style="flex:0" data-ig="dm:${st.id}">Lire</button>` });
    else if (n.type === "star" && st) items.push({ t: n.horloge, html: `<button data-ig="star:${st.id}">${igPortrait(st, 44)}</button><span class="txt"><b>${esc(st.pseudo)}</b> ${esc(n.texte)} <small>${igQuand(n.horloge, c.horloge_utc)}</small></span>` });
  }
  for (const p of c.social.posts) {
    const vign = p.type === "resume" ? `<span class="vignette" style="display:grid;place-items:center;color:var(--ig-sec)">✈</span>` : `<img class="vignette" src="${p.url}" alt="">`;
    items.push({ t: p.horloge, html: `<span class="ic coeur">${IG.coeur}</span><span class="txt"><b>${igNb(p.likes)} personnes</b> ont aimé la publication${p.commentaires ? ` et <b>${igNb(p.commentaires)}</b> l'ont commentée` : ""}. +${igNb(p.nouveaux)} abonnés. <small>${igQuand(p.horloge, c.horloge_utc)}</small></span><button data-ig-voir="${p.id}">${vign}</button>` });
  }
  items.sort((a, b) => (a.t < b.t ? 1 : -1));
  if (!items.length) return `<div class="ig-vide">${IG.coeur}<h4>Activité des publications</h4><div>Les J'aime, commentaires et nouveaux abonnements apparaissent ici.</div></div>`;
  const ref = new Date(c.horloge_utc); const age = (t) => (ref - new Date(t)) / 864e5;
  const groupes = [["Aujourd'hui", (x) => age(x.t) < 1], ["Cette semaine", (x) => age(x.t) >= 1 && age(x.t) < 7], ["Plus tôt", (x) => age(x.t) >= 7]];
  return groupes.map(([titre, f]) => { const g = items.filter(f); return g.length ? `<div class="ig-section-titre">${titre}</div>` + g.map((x) => `<div class="ig-activite">${x.html}</div>`).join("") : ""; }).join("");
}
function igReglagesHtml(c) {
  const s = c.social;
  return `<div class="ig-reglages"><div class="ig-mode-photo">📷 ${esc(tr("altigram.mode_photo"))}</div>Dossier des captures MSFS<div class="ig-champ-dossier"><input id="f-dossier" placeholder="ex. C:\\Users\\…\\Pictures\\Screenshots" value="${esc(s.dossier_captures)}"><button id="f-dossier-parcourir" title="Parcourir… (choisir le dossier dans l'explorateur Windows)"><svg viewBox="0 0 24 24"><path d="M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2h8.5A1.5 1.5 0 0 1 21 8.5v9a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5z"/></svg></button></div><div style="display:flex;gap:16px"><button class="ig-lien" id="f-dossier-ok">Surveiller ce dossier</button>${s.dossier_captures ? '<button class="ig-lien" id="f-dossier-ouvrir">📂 Ouvrir le dossier</button>' : ""}</div>
    ${(() => { const e = S.snap?.captures_etat; if (!s.dossier_captures) return '<div style="margin-top:6px;color:var(--ig-red)">Aucun dossier défini.</div>';
      if (!e || !e.lecture) return '<div style="margin-top:6px">Lecture du dossier en attente…</div>';
      if (!e.existe) return '<div style="margin-top:6px;color:var(--ig-red)">Dossier introuvable sur ce PC.</div>';
      const imp = s.captures.filter((x) => x.fichier).length;
      return `<div style="margin-top:6px">Dossier lu à ${e.lecture} : <b>${e.images_jour}</b> image(s) du jour · ${imp} importée(s)${e.erreur ? ` · <span style="color:var(--ig-red)">${esc(e.erreur)}</span>` : ""}</div>`; })()}
    <div style="margin-top:6px">Les photos du jour apparaissent ici ; celles prises en vol avec le sim connecté gardent leur position et leur heure exactes. ${s.posts_max_par_jour} publications max par jour ; sans publication pendant 3 jours, les followers s'érodent.</div></div>`;
}
// demandes de marques en cours : la photo convient-elle ? bouton pour ajouter le hashtag
function igBriefsPub(a) {
  const briefs = a?.briefs || []; if (!briefs.length) return "";
  const leg = (S.legende || "").toLowerCase();
  return `<div class="ig-briefs">${briefs.map((b) => { const present = leg.includes(b.hashtag.toLowerCase());
    return `<div class="ig-brief ${b.ok ? "ok" : ""}"><div><b>${esc(b.marque)}</b> · ${esc(b.titre)}<small>${b.ok ? `✓ Photo conforme · cachet ${eur(b.cachet_eur)}` : `✗ ${esc(b.raison)}`} · avant le ${jjmm(b.echeance)}${b.exclusivite ? `<br><span style="color:var(--ig-red)">⚠ Exclusivité ${esc(b.exclusivite)} : violation du contrat</span>` : ""}</small></div>
      ${present ? `<span class="ig-chip" style="margin:0">${esc(b.hashtag)} ✓</span>` : `<button class="ig-btn ${b.ok ? "bleu" : ""}" data-hashtag="${esc(b.hashtag)}">+ ${esc(b.hashtag)}</button>`}</div>`; }).join("")}</div>`;
}
function igNouveau(c) {
  const s = c.social;
  const caps = s.captures.filter((x) => !x.publiee && !x.delai?.expiree).slice().reverse();
  const expirees = s.captures.filter((x) => !x.publiee && x.delai?.expiree).length;
  const delai = (x) => { const d = x.delai || {}; const h = d.reste_h ?? 0;
    const reste = h >= 1 ? `encore ${Math.floor(h)} h` : `encore ${Math.max(1, Math.round(h * 60))} min`;
    return { reste, bonus: d.bonus_fraicheur || 1, txt: d.veille ? `${tr("altigram.souvenir")} ×${String(d.bonus_fraicheur).replace(".", ",")}` : d.bonus_fraicheur > 1 ? `fraîche ×${String(d.bonus_fraicheur).replace(".", ",")}` : "du jour" }; };
  if (S.captureSel && !caps.find((x) => x.id === S.captureSel)) S.captureSel = null;
  const sel = caps.find((x) => x.id === S.captureSel);
  const reglages = igReglagesHtml(c);
  if (!caps.length) return `<div class="ig-vide">${IG.photo}<h4>Aucune capture</h4><div>${esc(tr("altigram.mode_photo"))} Elles apparaissent ici si la télémétrie correspond.</div>${c.social.dossier_captures ? "" : '<div style="margin-top:8px;color:var(--ig-red)">Aucun dossier de captures défini.</div>'}</div>${reglages}`;
  const a = S.apercuPub;
  const m = sel?.meta;
  const apercu = sel ? `<div class="ig-apercu-grand"><img src="${sel.url}" alt=""><button class="ig-desel" id="ig-desel" title="Annuler la sélection">${IG.croix}</button><span class="meta">${m.sans_telemetrie ? "Sans télémétrie" : m.au_sol ? "Au sol" : `En vol · ${n0(m.hauteur_sol_ft)} ft`} · ${esc(m.lumiere)}${m.meteo_dramatique ? " · météo dramatique" : ""}</span><span class="delai ${delai(sel).bonus > 1 ? "frais" : ""}">⏱ ${delai(sel).txt} · ${delai(sel).reste}</span></div>`
    : `<div class="ig-vide" style="padding:28px">Sélection d'une capture ci-dessous.</div>`;
  const grille = `<div class="ig-choix">${caps.map((x) => `<button data-capture="${x.id}" class="${x.id === S.captureSel ? "sel" : ""}"><img src="${x.url}" alt="">${delai(x).bonus > 1 ? '<span class="frais-pastille">●</span>' : ""}</button>`).join("")}</div>
    <div class="ig-reglages" style="margin-top:8px">${esc(tr("altigram.delai_publication"))}${expirees ? ` ${expirees} capture(s) expirée(s).` : ""}</div>`;
  const form = sel ? `<div class="ig-champ">${igMoi(c, 32)}<textarea id="f-legende" rows="3" placeholder="Ajoutez une légende…">${esc(S.legende)}</textarea></div>
    <div class="ig-ligne"><span>Partenariat rémunéré<small>Mention du sponsor · attrait −20 %</small></span><button class="ig-interrupteur ${S.sponsorise ? "on" : ""}" id="ig-sponso"></button></div>
    <div class="ig-portee">${a ? `Portée estimée <b>≈ ${igNb(a.likes)}</b> J'aime · <b>+${igNb(a.nouveaux)}</b> abonnés<div style="color:var(--ig-sec);font-size:12px;margin-top:2px">${a.remunere && !S.sponsorise ? "Partenariat rémunéré (hashtag de marque) : attrait −20 % · " : ""}Attrait ×${a.attrait}${a.saturation > 0.2 ? ` · saturation ${Math.round(a.saturation * 100)} %` : ""}</div>
      <div class="facteurs-ig">${Object.entries(a.facteurs).map(([k, v]) => `<span>${esc(k)} ×${v}</span>`).join("")}</div>` : "Calcul de la portée…"}</div>
    ${igBriefsPub(a)}
    <div style="padding:0 14px 6px"><button class="ig-btn bleu" data-publier style="width:100%">Partager</button></div>` : "";
  return apercu + form + grille + reglages;
}
// photo agrandie dans l'écran Altigram ; un clic la referme
function igZoom(box, anime) {
  const ig = box.querySelector(".ig"); if (!ig) return;
  ig.querySelector(".ig-zoom")?.remove();
  if (!S.igZoom || !S.ig?.page?.startsWith("star:")) { S.igZoom = null; return; }
  const z = document.createElement("div"); z.className = "ig-zoom" + (anime ? " ouvre" : "");
  z.innerHTML = `<img src="${S.igZoom}" alt="">`;
  z.onclick = () => { z.classList.add("ferme"); S.igZoom = null; setTimeout(() => z.remove(), 180); };
  ig.appendChild(z);
}

// menu « … » d'une publication : feuille d'actions façon Instagram
function igMenuPost(id) {
  const ig = document.querySelector("#contenu .ig"); if (!ig) return;
  ig.querySelector(".ig-voile")?.remove();
  const voile = document.createElement("div"); voile.className = "ig-voile";
  const fermer = () => { voile.classList.add("ferme"); setTimeout(() => voile.remove(), 160); };
  const afficher = (html) => { voile.innerHTML = `<div class="ig-feuille">${html}</div>`; };
  afficher(`<button class="rouge" data-f="suppr">Supprimer</button><button data-f="annuler">Annuler</button>`);
  voile.onclick = async (e) => {
    if (e.target === voile) return fermer();
    const f = e.target.closest("[data-f]")?.dataset.f;
    if (f === "annuler") fermer();
    else if (f === "suppr") afficher(`<div class="ig-feuille-titre"><b>Supprimer la publication ?</b><span>Les abonnés gagnés restent acquis, mais la photo ne comptera plus pour les objectifs.</span></div>
      <button class="rouge" data-f="ok">Supprimer</button><button data-f="annuler">Annuler</button>`);
    else if (f === "ok") {
      const ok = e.target.closest("[data-f]");
      const r = await occupe(ok, () => act("social/supprimer", { id }));
      fermer();
      if (r) { const el = document.getElementById("igp-" + id); if (el) el.classList.add("sortie"); setTimeout(() => { S.sigContenu = ""; rendreTout(true); }, 250); toast("Publication supprimée.", true); }
    }
  };
  ig.appendChild(voile);
}

// retour visuel des boutons Altigram : bouton « occupé » (anneau) pendant l'action
async function occupe(boutons, action) {
  const bs = [].concat(boutons).filter(Boolean);
  if (bs.some((b) => b.classList.contains("charge"))) return null;
  bs.forEach((b) => { b.classList.add("charge"); b.disabled = true; });
  try { return await action(); } finally { bs.forEach((b) => { b.classList.remove("charge"); b.disabled = false; }); }
}
async function publierCapture(box) {
  if (!S.captureSel) return;
  const avant = S.snap.campagne.social.posts.length;
  const r = await occupe([...box.querySelectorAll("[data-publier]")], async () => {
    const res = await agir("/api/social/publier", { capture_id: S.captureSel, legende: S.legende, sponsorise: S.sponsorise });
    // attendre que la publication arrive dans l'état du jeu (instantané suivant) avant d'afficher le fil
    for (let i = 0; res && i < 20 && S.snap.campagne.social.posts.length <= avant; i++) await new Promise((ok) => setTimeout(ok, 100));
    return res;
  });
  if (!r) return;
  toast(`Publié : ${r.resultat.likes} likes, +${r.resultat.nouveaux} followers${r.resultat.partage_par ? " · partagé par " + r.resultat.partage_par.join(", ") : ""}`, true);
  S.captureSel = null; S.apercuPub = null; S.legende = ""; S.sponsorise = false; S.ig.page = "feed"; S.sigContenu = ""; rendreTout(true);
  box.querySelector(".ig-corps")?.scrollTo(0, 0);
}
function brancherIg(box) {
  if (!box.querySelector(".ig")) return;
  const aller = (page) => {
    if (page.startsWith("star:")) { S.igVusStars.add(page.slice(5)); chargerImagesStars().then(() => rendreTout(true)); }
    if (page !== "editer") S.igEdit = null;
    if (page.startsWith("dm:")) act("social/dm/lire", { id: page.slice(3) });
    S.ig.page = page; S.sigContenu = ""; rendreTout(true); box.querySelector(".ig-corps")?.scrollTo(0, 0);
    const corps = box.querySelector(".ig-corps"); if (corps) { corps.classList.remove("ig-entree"); void corps.offsetWidth; corps.classList.add("ig-entree"); }
  };
  box.querySelectorAll("[data-ig]").forEach((b) => (b.onclick = () => aller(b.dataset.ig)));
  box.querySelectorAll("[data-star-photo]").forEach((t) => (t.onclick = () => {
    const st = S.snap.campagne.stars.find((x) => "star:" + x.id === S.ig.page); const u = S.starImgs[st?.id]?.photos?.[+t.dataset.starPhoto];
    if (u) { S.igZoom = u; igZoom(box, true); }
  }));
  igZoom(box, false);
  const aimer = (id, force) => {
    if (S.igAime.has(id) && !force) S.igAime.delete(id); else S.igAime.add(id);
    const p = S.snap.campagne.social.posts.find((x) => x.id === id); const on = S.igAime.has(id);
    box.querySelectorAll(`[data-ig-aime="${id}"]`).forEach((b) => { b.classList.remove("aime"); void b.offsetWidth; b.classList.toggle("aime", on); });
    box.querySelectorAll(`[data-cnt-likes="${id}"]`).forEach((e) => (e.textContent = igNb(igValeur(p, "likes") + (on ? 1 : 0) - (e.dataset.moins ? 1 : 0))));
  };
  box.querySelectorAll("[data-ig-aime]").forEach((b) => (b.onclick = () => aimer(b.dataset.igAime)));
  box.querySelectorAll("[data-copier]").forEach((b) => (b.onclick = (e) => { e.stopPropagation(); igCopier(b); }));
  box.querySelectorAll("[data-ig-menu]").forEach((b) => (b.onclick = () => igMenuPost(b.dataset.igMenu)));
  box.querySelectorAll("[data-ig-tap]").forEach((m) => (m.ondblclick = () => {
    const pop = document.createElement("div"); pop.className = "ig-coeur-pop"; pop.innerHTML = IG.coeur; m.appendChild(pop); setTimeout(() => pop.remove(), 950);
    aimer(m.dataset.igTap, true);
  }));
  box.querySelectorAll("[data-ig-pub-suite]").forEach((z) => {
    if (!S.igPubEchec?.has(z.dataset.igPubSuite)) igPubCharger(z);
    else z.querySelector("[data-ig-pub-reessayer]")?.addEventListener("click", () => { S.igPubEchec.delete(z.dataset.igPubSuite); igPubCharger(z); });
  });
  box.querySelectorAll("[data-ig-abo-reessayer]").forEach((b) => (b.onclick = () => {
    const z = box.querySelector("[data-ig-abo-echec]"); if (!z) return;
    const reste = Math.max(0, S.snap.campagne.social.followers - S.snap.campagne.stars.filter((st) => !st.desinteresse).length);
    z.innerHTML = `<div class="ig-abo-charge"><span class="ig-anneau-charge"></span></div>`;
    setTimeout(() => { if (!z.isConnected) return; z.innerHTML = igAboEchec(reste); brancherContenu(); }, 1800 + Math.random() * 2200);
  }));
  box.querySelectorAll("[data-ig-voir]").forEach((b) => (b.onclick = () => { const id = b.dataset.igVoir; aller("feed"); setTimeout(() => $("#igp-" + id)?.scrollIntoView({ behavior: "smooth" }), 30); }));
  if (box.querySelector("#ige-nom")) {
    const e = S.igEdit;
    ["nom", "pseudo", "lien"].forEach((k) => { const el = box.querySelector("#ige-" + k); el.oninput = () => (e[k] = el.value); });
    const bio = box.querySelector("#ige-bio"); bio.oninput = () => { e.bio = bio.value; box.querySelector("#ige-compte").textContent = `${bio.value.length} / 150`; };
    box.querySelector("#ige-photo").onclick = () => { e.choix = !e.choix; S.sigContenu = ""; rendreTout(true); };
    box.querySelectorAll("[data-ige-avatar]").forEach((b) => (b.onclick = () => {
      const id = b.dataset.igeAvatar || null; e.avatar = id; e.apercuAvatar = id ? `/api/captures/${id}/image` : null; e.choix = false; S.sigContenu = ""; rendreTout(true);
    }));
    const ok = box.querySelector("#ige-ok");
    ok.onclick = async () => {
      const r = await occupe(ok, () => agir("/api/social/profil", { nom: e.nom, pseudo: e.pseudo, bio: e.bio, lien: e.lien, avatar: e.avatar }));
      if (r) { S.igEdit = null; S.ig.page = "profil"; S.sigContenu = ""; rendreTout(true); toast("Profil mis à jour.", true); }
    };
  }
  const pc = box.querySelector("#f-dossier-parcourir");
  if (pc) pc.onclick = () => occupe(pc, async () => {
    try {
      const r = await api("/api/social/choisir_dossier", {});
      if (r.resultat) { toast(`Dossier surveillé : ${r.resultat}`, true); S.sigContenu = ""; rendreTout(true); }
    } catch (e) { /* toast déjà affiché */ }
  });
  const od = box.querySelector("#f-dossier-ouvrir"); if (od) od.onclick = () => occupe(od, () => api("/api/social/ouvrir_dossier", {}).then(() => toast("Dossier ouvert dans l'explorateur Windows.", true)).catch(() => {}));
  const aimerDm = (cle) => { const [id, ...h] = cle.split("|"); const hor = h.join("|");
    const el = box.querySelector(`[data-dm-aimer="${cle}"]`);
    if (el && !el.classList.contains("aime")) { el.classList.add("aime", "pop"); el.querySelector(".ig-dm-texte").insertAdjacentHTML("beforeend", '<span class="ig-dm-reaction">❤️</span>'); }
    else if (el) { el.classList.remove("aime", "pop"); el.querySelector(".ig-dm-reaction")?.remove(); }
    act("social/dm/aimer", { id, texte: hor }); };
  box.querySelectorAll("[data-ig-aide-aff]").forEach((d) => d.addEventListener("toggle", () => { S.igAideAff = d.open; }));
  box.querySelectorAll("[data-suivre]").forEach((b) => (b.onclick = async () => {
    const st = S.snap.campagne.stars.find((x) => x.id === b.dataset.suivre);
    if (st?.suivi && !(await confirmer({ qui: st.id, titre: tr("confirm.ne_plus_suivre", { pseudo: st.pseudo }), texte: tr("confirm.ne_plus_suivre_d"), ok: tr("confirm.ne_plus_suivre_ok") }))) return;
    occupe(b, () => act("social/suivre", { id: b.dataset.suivre }).then((r) => { if (r) toast(st?.suivi ? `Vous ne suivez plus ${st.pseudo}.` : `Vous suivez ${st?.pseudo}.`, true); return r; }));
  }));
  box.querySelectorAll("[data-dm-aimer]").forEach((b) => (b.ondblclick = () => aimerDm(b.dataset.dmAimer)));
  // Réponse : le message part… et échoue toujours (réseau capricieux en tour du monde).
  const envoyer = (sid, k) => {
    S.igEnvois = S.igEnvois || {}; const l = (S.igEnvois[sid] = S.igEnvois[sid] || []);
    if (k == null) {
      const inp = box.querySelector("#ige-dm"); const t = (inp?.value || "").trim(); if (!t) return;
      l.push({ texte: t, etat: "envoi" }); k = l.length - 1; S.igBrouillon = { ...(S.igBrouillon || {}), [sid]: "" };
    } else l[k].etat = "envoi";
    S.sigContenu = ""; rendreTout(true);
    setTimeout(() => { if (l[k]) l[k].etat = "echec"; if (S.ig?.page === "dm:" + sid) { S.sigContenu = ""; rendreTout(true); } }, 1400 + Math.random() * 1200);
  };
  const dmIn = box.querySelector("#ige-dm");
  if (dmIn) {
    const sid = box.querySelector("#ig-dm-envoyer").dataset.star;
    dmIn.oninput = () => (S.igBrouillon = { ...(S.igBrouillon || {}), [sid]: dmIn.value });
    dmIn.onkeydown = (e) => { if (e.key === "Enter") envoyer(sid); };
    box.querySelector("#ig-dm-envoyer").onclick = () => envoyer(sid);
  }
  box.querySelectorAll("[data-dm-reessayer]").forEach((b) => (b.onclick = () => { const [sid, k] = b.dataset.dmReessayer.split("|"); envoyer(sid, +k); }));
  box.querySelectorAll("[data-dm-coeur]").forEach((b) => (b.onclick = (e) => { e.stopPropagation(); aimerDm(b.dataset.dmCoeur); }));
  const fil = box.querySelector(".ig-corps"); if (fil && S.ig.page.startsWith("dm:") && !S.igDmDefile) { fil.scrollTop = fil.scrollHeight; }
  const sp = box.querySelector("#ig-sponso"); if (sp) sp.onclick = () => { S.sponsorise = !S.sponsorise; majApercuPub(); };
  box.querySelectorAll("[data-publier]").forEach((b) => (b.onclick = () => publierCapture(box)));
  box.querySelectorAll("[data-hashtag]").forEach((b) => (b.onclick = () => {
    const h = b.dataset.hashtag; S.legende = ((S.legende || "").trim() + " " + h).trim();
    const lg = box.querySelector("#f-legende"); if (lg) lg.value = S.legende;
    majApercuPub();
    S.sigContenu = ""; rendreTout(true);
  }));
}

/** v0.10 : fond de carte léger pour la publication d'un segment — tuiles OpenStreetMap assombries comme la carte de nuit (projection Mercator),
 *  le tracé du segment dessiné dans la même projection, cadré au centre. */
function carteResume(trace) {
  if (!trace || trace.length < 2) return "";
  const T = 512;   // côté de la vue en pixels « monde »
  const pts = deroule(trace);
  const merc = (la, lo, z) => { const n = 256 * 2 ** z, s = Math.sin(Math.max(-85, Math.min(85, la)) * Math.PI / 180);
    return [(lo + 180) / 360 * n, (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * n]; };
  let z = 2;
  for (let k = 11; k >= 2; k--) {
    const xy = pts.map(([la, lo]) => merc(la, lo, k)); const xs = xy.map((q) => q[0]), ys = xy.map((q) => q[1]);
    if (Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)) <= T * 0.5) { z = k; break; }
  }
  const xy = pts.map(([la, lo]) => merc(la, lo, z)); const xs = xy.map((q) => q[0]), ys = xy.map((q) => q[1]);
  const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2 + T * 0.04;   // tracé un peu au-dessus du centre (place des chiffres)
  const x0 = cx - T / 2, y0 = cy - T / 2, n = 2 ** z;
  let tuiles = "";
  for (let ty = Math.floor(y0 / 256); ty <= Math.floor((y0 + T) / 256); ty++) {
    if (ty < 0 || ty >= n) continue;
    for (let tx = Math.floor(x0 / 256); tx <= Math.floor((x0 + T) / 256); tx++) {
      const wx = ((tx % n) + n) % n;
      tuiles += `<img src="https://tile.openstreetmap.org/${z}/${wx}/${ty}.png" alt="" draggable="false" onerror="this.style.visibility='hidden'" style="left:${((tx * 256 - x0) / T * 100).toFixed(3)}%;top:${((ty * 256 - y0) / T * 100).toFixed(3)}%">`;
    }
  }
  const d = xy.map(([x, y], i) => `${i ? "L" : "M"}${(x - x0).toFixed(1)},${(y - y0).toFixed(1)}`).join(" ");
  const [ax, ay] = xy[0], [bx, by] = xy[xy.length - 1];
  return `<div class="ig-carte">${tuiles}<svg viewBox="0 0 ${T} ${T}" preserveAspectRatio="none"><path d="${d}" fill="none" stroke="#e8a33d" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="${(ax - x0).toFixed(1)}" cy="${(ay - y0).toFixed(1)}" r="7" fill="#0a0d0e" stroke="#e8a33d" stroke-width="3"/><circle cx="${(bx - x0).toFixed(1)}" cy="${(by - y0).toFixed(1)}" r="8" fill="#e8a33d"/></svg>
    <span class="ig-carte-credit">© OpenStreetMap</span></div>`;
}
function miniTrace(trace) {
  if (!trace || trace.length < 2) return "";
  const pts = deroule(trace); const las = pts.map((p) => p[0]); const los = pts.map((p) => p[1]);
  const [a, b, c2, d] = [Math.min(...los), Math.max(...los), Math.min(...las), Math.max(...las)];
  const w = Math.max(b - a, 0.01), h = Math.max(d - c2, 0.01), k = 90 / Math.max(w, h);
  const path = pts.map(([la, lo], i) => `${i ? "L" : "M"}${(5 + (lo - a) * k).toFixed(1)},${(95 - (la - c2) * k).toFixed(1)}`).join(" ");
  return `<svg viewBox="0 0 100 100"><path d="${path}" fill="none" stroke="#e8a33d" stroke-width="3"/></svg>`;
}
function tabCalendrier(c) {
  const cal = S.cal; if (!cal) return `<div class="note">Chargement…</div>`;
  const sd = cal.saisons_def;
  const prochaines = cal.etapes.filter((e) => !e.reelle).slice(0, 12).map((e) => `<div class="etape"><span class="i">${e.index}</span>
    <span>${icaoHtml(e.icao)} — ${esc(e.nom)}${badgePrime(e.index)} ${e.saisons.map((s) => `<span class="bandeau-saison" style="--s:${sd[s].couleur}">${esc(sd[s].nom)}</span>`).join("")}</span>
    <span class="dates">${jjmm(e.projetee)} ${e.index === c.etape_suivante ? `<span class="tag ${e.etat === "ok" ? "ok" : e.etat === "serre" ? "alerte" : "danger"}">${e.ecart > 0 ? "+" + e.ecart + " j" : "ok"}</span>` : ""}<small>prévu ${jjmm(e.prevue)}</small></span></div>`).join("");
  const ech = cal.echeances.map((e) => `<div class="entree ${e.type === "sponsor" || e.rdv === "sponsor" ? "" : `manuscrit encre-${e.type === "rdv" ? "rdv" : e.type}`}"><time>${jjmm(e.date)}</time><span>${esc(e.titre)}</span></div>`).join("") || `<div class="note">Aucune échéance.</div>`;
  const per = cal.periodes.slice().reverse().slice(0, 8).map((p) => `<div class="entree"><time>${jjmm(p.debut)}→${jjmm(p.fin)}</time><span>${esc(p.texte)}</span></div>`).join("");
  return `<div class="titre-dom" style="--dom:var(--calendrier)">Calendrier</div>
    <div class="sous">Aujourd'hui ${jjmm(cal.aujourdhui)} ${cal.heure_locale} · soleil ${cal.soleil.lever}–${cal.soleil.coucher} · départ ${jjmm(cal.depart)} · fin prévue ${jjmm(cal.fin_prevue)}</div>
    <div class="simulation"><span>Simuler : si je reste</span><select id="f-attente">${[0, 1, 2, 3, 5, 7].map((n) => `<option value="${n}" ${S.attente === n ? "selected" : ""}>${n} jour(s)</option>`).join("")}</select><span>ici</span></div>
    ${S.attente ? `<div class="bandeau alerte">Simulation : +${S.attente} j d'attente → retard projeté ${cal.retard > 0 ? "+" + cal.retard : 0} j (couleurs du calendrier).</div>` : ""}
    <h2>Prochaines étapes fixes</h2><div class="liste-etapes">${prochaines}</div>
    <h2>Échéances</h2>${ech}
    ${cal.recurrentes.length ? `<h2>Échéances récurrentes</h2>${cal.recurrentes.map((r) => `<div class="note">${esc(r)}</div>`).join("")}` : ""}
    ${per ? `<h2>Périodes bloquées</h2>${per}` : ""}
    <div class="ligne"><button id="f-replanifier2" ${c.phase === "sol" && cal.a_etape_fixe && c.retard > 0 && cal.replanifications < 3 ? "" : "disabled"}>Annoncer un nouveau planning</button></div>`;
}
function tabJournal(c) {
  const f = S.filtre; let corps;
  if (f === "journal") corps = c.journal.slice().reverse().map((j) => `<div class="entree ${j.niveau}"><time>${hhmm(j.horloge)}Z</time><span>${esc(j.texte)}</span></div>`).join("");
  else if (f === "legs") corps = c.legs.slice().reverse().map((l) => `<div class="entree cliquable" data-rapport="${l.numero}" title="Voir le rapport du leg"><time>#${l.numero} ${jjmm(l.fin)}</time><span>${esc(l.de)} → ${esc(l.vers)} · ${l.duree_h.toFixed(1)} h · ${n0(l.distance_nm)} NM · ${vol(l.carburant_l)}
      ${l.atterrissages.map((a) => `<span class="tag">${Math.abs(a.vz_fpm)} fpm</span>`).join(" ")}${l.deroute ? ' <span class="tag alerte">dérouté</span>' : ""}${l.panne ? ' <span class="tag danger">panne</span>' : ""}${l.mode !== "normal" ? ` <span class="tag alerte">${l.mode}</span>` : ""}</span></div>`).join("") || `<div class="note">Aucun leg.</div>`;
  else if (f === "comptes") corps = c.comptes.slice().reverse().map((m) => `<div class="entree"><time>${jjmm(m.horloge)}</time><span style="display:flex;justify-content:space-between;gap:8px"><span>${esc(m.libelle)}</span><span class="montant ${m.montant > 0 ? "pos" : ""}">${eur(m.montant)}</span></span></div>`).join("");
  else {
    const libs = { segment_rapide_h: ["Segment le plus rapide", "h"], leg_long_nm: ["Plus longue étape sans escale", "NM"], efficacite_l_100nm: ["Meilleure efficacité", "L/100 NM"], altitude_ft: ["Plus haute altitude", "ft"] };
    const ref = c.avion.records_ref || {};
    corps = `<h2>Records (${esc(c.avion.nom)})</h2>` + Object.entries(libs).map(([k, [l, u]]) => `<div class="clause"><span><b>${l}</b><small>référence avion : ${ref[k] ?? "—"} ${u}</small></span><span class="montant">${c.records[k] ? `${c.records[k].val} ${u}` : "—"}</span></div>`).join("")
      + `<h2>Spécialisations</h2>${Object.entries(c.tags).map(([k, v]) => `<span class="tag ok">${esc(k)} ×${v}</span>`).join(" ") || '<div class="note">Aucune pour l\'instant.</div>'}`
      + `<h2>Historique des campagnes</h2>${(S.meta.historique || []).slice().reverse().map((h) => `<div class="entree"><time>${esc(h.depart_reel)}</time><span>${esc(h.pilote || "")} · ${esc(h.avion)} — ${esc(h.cause)} · ${h.etapes}/${h.etapes_total} étapes · ${kfmt(h.followers || 0)} followers</span></div>`).join("") || '<div class="note">Aucune.</div>'}`;
  }
  return `<div class="filtres">${[["journal", "Journal"], ["legs", "Legs"], ["comptes", "Comptes"], ["records", "Records et historique"]].map(([k, l]) => `<button data-filtre="${k}" class="${f === k ? "actif" : ""}">${l}</button>`).join("")}
    <button id="f-abandon" class="danger" style="margin-left:auto" ${c.statut === "en_cours" ? "" : "disabled"}>Abandonner</button></div>${corps}`;
}

// copie d'un hashtag dans le presse-papiers (repli execCommand si l'API n'est pas disponible)
async function igCopier(el) {
  const t = el.dataset.copier;
  try { await navigator.clipboard.writeText(t); }
  catch (_) { const a = document.createElement("textarea"); a.value = t; document.body.appendChild(a); a.select(); try { document.execCommand("copy"); } catch (_) {} a.remove(); }
  el.classList.add("copie"); el.dataset.ok = tr("commun.copie"); setTimeout(() => el.classList.remove("copie"), 1100);
}

// v0.8 : molette sur la rangée des stories : défilement horizontal
document.addEventListener("wheel", (e) => {
  const r = e.target.closest?.(".ig-stories"); if (!r || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;
  if (r.scrollWidth <= r.clientWidth) return;
  e.preventDefault(); r.scrollLeft += e.deltaY;
}, { passive: false });
