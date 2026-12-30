"use strict";
// v0.9 : disposition de l'écran. La carte n'est plus affichée en permanence :
//   grande  — partage l'écran avec la zone de travail (choix de l'itinéraire, vol, lancement du tour, calendrier) ;
//   mini    — vignette flottante en bas à droite, la zone de travail prend toute la largeur (au sol, préparation, gestion) ;
//   cachee  — rien (bouton « Carte » du rail pour la rappeler).
// Le mode suit la situation ; un choix du joueur (agrandir, réduire, masquer) vaut jusqu'au prochain changement de situation.
S.carteChoix = null;
function contexteCarte() {
  const c = S.snap?.campagne;
  const lanc = !c || (c.statut !== "en_cours" && S.forceNouvelle);
  if (lanc) return { cle: "lancement", auto: "grande", fixe: true };
  if (S.onglet === "calendrier") return { cle: "calendrier", auto: "grande", fixe: true };   // le calendrier occupe la grande zone
  if (c.statut === "en_cours" && c.phase === "vol") return { cle: "vol", auto: "grande" };
  if (S.onglet === "itineraire" && c.segment && !c.segment.choix) return { cle: "choix-" + c.segment.index, auto: "grande" };
  return { cle: "travail-" + c.phase, auto: "mini" };
}
function majDisposition() {
  const ctx = contexteCarte();
  const mode = !ctx.fixe && S.carteChoix && S.carteChoix.cle === ctx.cle ? S.carteChoix.mode : ctx.auto;
  if (document.body.dataset.carte === mode) return;
  const avant = document.body.dataset.carte;
  document.body.dataset.carte = mode;
  S.sigContenu = "";   // le contenu passe du panneau étroit au mur de tuiles (ou l'inverse) : à reconstruire
  const rail = $("#b-carte-rail");
  rail.classList.toggle("actif", mode === "grande");
  rail.querySelector("span").textContent = mode === "grande" ? "Réduire" : "Carte";
  $("#b-reduire").hidden = !!ctx.fixe;
  rail.disabled = !!ctx.fixe;   // lancement, calendrier : la grande zone est imposée
  if (mode !== "cachee") requestAnimationFrame(() => { carte.invalidateSize(); if (avant && S.snap?.campagne) cadrer(); });
}
function choisirCarte(mode) {
  S.carteChoix = { cle: contexteCarte().cle, mode };
  sonUI("section");
  majDisposition();
}
$("#carte-agrandir").onclick = () => choisirCarte("grande");
$("#carte-masquer").onclick = (e) => { e.stopPropagation(); choisirCarte("cachee"); };
$("#b-reduire").onclick = () => choisirCarte("mini");
$("#b-carte-rail").onclick = () => choisirCarte(document.body.dataset.carte === "grande" ? "mini" : "grande");


// v0.10 : vignette redimensionnable (poignée en haut à gauche, la vignette reste ancrée en bas à droite) ; la molette zoome dedans
(function () {
  const poi = $("#carte-poignee"); if (!poi) return;
  const appliquer = (l, h) => {
    l = Math.round(Math.max(220, Math.min(window.innerWidth * 0.7, l))); h = Math.round(Math.max(150, Math.min(window.innerHeight * 0.75, h)));
    document.documentElement.style.setProperty("--mini-l", l + "px"); document.documentElement.style.setProperty("--mini-h", h + "px");
    return [l, h];
  };
  try { const t = JSON.parse(localStorage.getItem("atw-mini") || "null"); if (t) appliquer(t[0], t[1]); } catch (e) { /* */ }
  poi.onpointerdown = (e) => {
    e.preventDefault(); e.stopPropagation();
    poi.setPointerCapture(e.pointerId); document.body.classList.add("redim");
    const r = $("#scene").getBoundingClientRect();
    let taille = [r.width, r.height];
    const move = (ev) => { taille = appliquer(r.right - ev.clientX, r.bottom - ev.clientY); carte.invalidateSize(); };
    const up = () => {
      document.body.classList.remove("redim");
      poi.removeEventListener("pointermove", move); poi.removeEventListener("pointerup", up);
      try { localStorage.setItem("atw-mini", JSON.stringify(taille)); } catch (er) { /* */ }
      carte.invalidateSize();
    };
    poi.addEventListener("pointermove", move); poi.addEventListener("pointerup", up);
  };
  poi.ondblclick = () => { appliquer(260, 170); try { localStorage.removeItem("atw-mini"); } catch (e) { /* */ } carte.invalidateSize(); };
})();
