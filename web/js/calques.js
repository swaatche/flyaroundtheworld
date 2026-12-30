"use strict";
// v0.10 : calques météo de la carte — radar (RainViewer), nuages (EUMETSAT), vents en altitude et nuages bas (Open-Meteo).
// Choix mémorisés dans le navigateur ; sélecteur en haut à droite de la carte (masqué dans la vignette).
const CALQUES = (() => {
  const pane = "meteo";
  // radar : dernière image disponible, rafraîchie toutes les 10 min
  const radar = L.layerGroup();
  let radarTuiles = null;
  async function majRadar() {
    try {
      const r = await (await fetch("https://api.rainviewer.com/public/weather-maps.json")).json();
      const im = (r.radar?.nowcast?.length ? r.radar.past : r.radar?.past || []).slice(-1)[0];
      if (!im) return;
      const t = L.tileLayer(`${r.host}${im.path}/256/{z}/{x}/{y}/2/1_1.png`, { pane, opacity: 0.7, maxNativeZoom: 7, maxZoom: 18,
        attribution: 'Weather radar &copy; <a href="https://www.rainviewer.com">RainViewer</a>' });
      radar.addLayer(t);
      if (radarTuiles) radar.removeLayer(radarTuiles);
      radarTuiles = t;
    } catch (e) { /* hors ligne : rien */ }
  }
  radar.on("add", () => { majRadar(); radar._t = setInterval(majRadar, 10 * 60000); });
  radar.on("remove", () => clearInterval(radar._t));

  // nuages : mosaïque infrarouge mondiale EUMETSAT (temps quasi réel)
  const nuagesIR = L.tileLayer.wms("https://view.eumetsat.int/geoserver/wms", {
    layers: "mumi:worldcloudmap_ir108", format: "image/png", transparent: true, version: "1.3.0", pane, opacity: 0.65,
    attribution: 'Clouds &copy; <a href="https://view.eumetsat.int">EUMETSAT</a>' });
  // vents en altitude et nuages bas : grille de points sur la vue, prévision de l'heure en cours (Open-Meteo)
  const NIVEAUX = { "850hPa": "FL050", "700hPa": "FL100", "500hPa": "FL180", "300hPa": "FL300" };
  let niveau = (() => { try { return localStorage.getItem("atw-vent-niveau") || "850hPa"; } catch (e) { return "850hPa"; } })();
  const vents = L.layerGroup([], { attribution: 'Winds aloft and low cloud: <a href="https://open-meteo.com">Open-Meteo</a>' });
  vents.getAttribution = () => 'Winds aloft and low cloud: <a href="https://open-meteo.com">Open-Meteo</a>';
  let minuteur = null, cle = "";
  async function majVents() {
    if (!carte.hasLayer(vents)) return;
    const b = carte.getBounds(), taille = carte.getSize();
    const nx = Math.max(3, Math.min(9, Math.round(taille.x / 110))), ny = Math.max(2, Math.min(7, Math.round(taille.y / 110)));
    const pts = [];
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      const lat = b.getSouth() + (j + 0.5) * (b.getNorth() - b.getSouth()) / ny;
      const lon = b.getWest() + (i + 0.5) * (b.getEast() - b.getWest()) / nx;
      if (Math.abs(lat) < 85) pts.push([+lat.toFixed(2), +(((lon + 540) % 360) - 180).toFixed(2), lat, lon]);
    }
    const k = niveau + pts.map((p) => p[0] + "," + p[1]).join(";");
    if (k === cle) return;
    cle = k;
    const v = `wind_speed_${niveau},wind_direction_${niveau},cloud_cover_low`;
    const url = `https://api.open-meteo.com/v1/forecast?latitude=${pts.map((p) => p[0]).join(",")}&longitude=${pts.map((p) => p[1]).join(",")}&current=${v}&wind_speed_unit=kn`;
    let rep;
    try { rep = await (await fetch(url)).json(); } catch (e) { cle = ""; return; }
    const liste = Array.isArray(rep) ? rep : [rep];
    vents.clearLayers();
    const dlat = (b.getNorth() - b.getSouth()) / ny, dlon = (b.getEast() - b.getWest()) / nx;
    liste.forEach((r, n) => {
      const c = r.current; const p = pts[n]; if (!c || !p) return;
      const bas = c.cloud_cover_low;
      // nuages bas : seulement en chiffre sous la flèche (plus de zones grisées)
      const vit = Math.round(c[`wind_speed_${niveau}`]), dir = c[`wind_direction_${niveau}`];
      if (vit == null || dir == null) return;
      const coul = vit >= 60 ? "#d9534f" : vit >= 35 ? "#e0903c" : vit >= 15 ? "#4f86d9" : "#6b7779";
      vents.addLayer(L.marker([p[2], p[3]], { pane, interactive: false, icon: L.divIcon({ className: "vent-pt", iconSize: [54, 54], iconAnchor: [27, 27],
        html: `<svg viewBox="0 0 54 54" style="transform:rotate(${dir + 180}deg)"><path d="M27 10 L27 40 M27 10 L21 19 M27 10 L33 19" stroke="${coul}" stroke-width="3" fill="none" stroke-linecap="round"/></svg>
          <span>${vit} kt${bas > 10 ? ` · ${Math.round(bas)} %` : ""}</span>` }) }));
    });
  }
  const majVentsDiff = () => { clearTimeout(vents._d); vents._d = setTimeout(majVents, 500); };
  vents.on("add", () => { cle = ""; majVents(); carte.on("moveend", majVentsDiff); minuteur = setInterval(() => { cle = ""; majVents(); }, 15 * 60000); ctrlNiveau.addTo(carte); });
  vents.on("remove", () => { carte.off("moveend", majVentsDiff); clearInterval(minuteur); vents.clearLayers(); ctrlNiveau.remove(); });
  const ctrlNiveau = L.control({ position: "topleft" });
  ctrlNiveau.onAdd = () => {
    const d = L.DomUtil.create("div", "leaflet-bar ctrl-niveau");
    d.innerHTML = `<span>Vents</span>` + Object.entries(NIVEAUX).map(([k, l]) => `<button data-n="${k}" class="${k === niveau ? "actif" : ""}">${l}</button>`).join("");
    L.DomEvent.disableClickPropagation(d);
    d.querySelectorAll("button").forEach((b) => (b.onclick = () => {
      niveau = b.dataset.n; try { localStorage.setItem("atw-vent-niveau", niveau); } catch (e) { /* */ }
      d.querySelectorAll("button").forEach((x) => x.classList.toggle("actif", x === b)); cle = ""; majVents();
    }));
    return d;
  };

  const liste = { "Radar météo (RainViewer)": radar, "Nuages infrarouge (EUMETSAT)": nuagesIR, "Vents en altitude et nuages bas": vents };
  const ctrl = L.control.layers(null, liste, { position: "topleft", collapsed: true }).addTo(carte);
  ctrl.getContainer().classList.add("ctrl-calques");
  let actifs = [];
  try { actifs = JSON.parse(localStorage.getItem("atw-calques") || "[]"); } catch (e) { /* */ }
  Object.entries(liste).forEach(([nom, l]) => { if (actifs.includes(nom)) l.addTo(carte); });
  const memo = () => { try { localStorage.setItem("atw-calques", JSON.stringify(Object.entries(liste).filter(([, l]) => carte.hasLayer(l)).map(([n]) => n))); } catch (e) { /* */ } };
  carte.on("overlayadd overlayremove", memo);
  return { liste, ctrl };
})();
