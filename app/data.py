"""Chargement des données : avions, pays, aérodromes.

Le chargeur d'aérodromes accepte plusieurs formats (liste, dict par code, dict avec une clé
contenant la liste) et plusieurs noms de champs. Adapter CHAMPS si la base utilise d'autres noms.
"""
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from .geo import haversine_nm, norm_lon
from .geographie import appliquer_douanes, corriger_pays, est_douane_heuristique, zone_ici

LITRES_PAR_GALLON = 3.785411784

CHAMPS = {
    "icao": ["icao", "oaci", "ident", "gps_code", "code", "id"],
    "nom": ["nom", "name", "libelle"],
    "lat": ["lat", "latitude", "latitude_deg", "lat_deg"],
    "lon": ["lon", "lng", "long", "longitude", "longitude_deg", "lon_deg"],
    "pays": ["pays", "country", "iso_country", "country_code", "code_pays"],
    "altitude": ["altitude", "elevation", "elevation_ft", "alt", "altitude_ft"],
    "dur": ["piste_dur", "dur", "hard", "hard_runway", "paved"],
    "surface": ["surface", "revetement", "runway_surface"],
    "pistes": ["pistes", "runways"],
    "carburant": ["carburant", "carburants", "fuel", "fuels", "fuel_types"],
    "piste_m": ["piste_m", "longueur_piste_m", "runway_length_m"],
    "douane": ["douane", "customs", "aeroport_douanier"],
}
CLES_LISTE = ["aerodromes", "aérodromes", "airports", "aeroports", "aéroports", "items", "data"]

SURFACES_DURES = ("asph", "conc", "bitu", "pem", "paved", "hard", "tarmac", "dur", "béton",
                  "beton", "goudron", "enrob", "asp", "con", "bit")


def _pick(raw, key):
    for k in CHAMPS[key]:
        if k in raw and raw[k] not in (None, ""):
            return raw[k]
        ku = k.upper()
        if ku in raw and raw[ku] not in (None, ""):
            return raw[ku]
    return None


def _is_hard_surface(s):
    s = str(s).lower()
    return any(s.startswith(h) or h in s for h in SURFACES_DURES) and "grav" not in s and "gras" not in s


def _parse_fuel(v):
    if v is None:
        return None
    if isinstance(v, dict):
        v = [k for k, ok in v.items() if ok]
    if isinstance(v, str):
        v = [v]
    out = set()
    for f in v:
        f = str(f).lower().replace(" ", "").replace("-", "")
        if "avgas" in f or "100ll" in f:
            out.add("AVGAS")
        if "ul91" in f or "mogas" in f or "ul" == f:
            out.add("UL91")
        if "jet" in f:
            out.add("JETA")
        if f in ("oui", "yes", "true", "1"):
            out.update({"AVGAS"})
    return out


@dataclass
class Aerodrome:
    icao: str
    nom: str
    lat: float
    lon: float
    pays: str
    dur: bool
    carburant: set | None = None     # None = inconnu
    altitude_ft: float | None = None
    piste_m: float | None = None
    douane: bool = False
    ifr: bool = False                # approche aux instruments (ILS, GPS/RNP, VOR…)
    ils: bool = False                # au moins une piste équipée d'un ILS
    tour: bool = False               # fréquence tour (contrôle)
    portes: int = 0                  # portes et passerelles (vols de ligne)
    feux: bool = False               # balisage de piste
    meteo: bool = False              # station météo (ATIS, AWOS, ASOS)
    ville: tuple | None = None       # ville de 2 000 habitants ou plus à 15 km au plus : (nom, km)
    bourg: tuple | None = None       # sinon localité de 1 000 habitants ou plus : (nom, km)

    @property
    def categorie(self):
        """international (dur, ILS, tour, portes) · regional (dur, approche aux instruments ou balisage) · leger (dur sans
        approche ni balisage) · brousse (sommaire)."""
        if not self.dur:
            return "brousse"
        if self.ils and self.tour and self.portes:
            return "international"
        if self.ifr or self.feux:
            return "regional"
        return "leger"

    def public(self):
        return {
            "icao": self.icao, "nom": self.nom, "lat": self.lat, "lon": self.lon, "pays": self.pays,
            "dur": self.dur, "altitude_ft": self.altitude_ft, "douane": self.douane,
            "carburant": sorted(self.carburant) if self.carburant is not None else None,
        }

    def vend(self, type_carburant):
        return self.carburant is None or type_carburant in self.carburant


def normalize_aerodrome(raw, icao_hint=None):
    icao = _pick(raw, "icao") or icao_hint
    lat, lon = _pick(raw, "lat"), _pick(raw, "lon")
    if icao is None or lat is None or lon is None:
        return None
    dur = _pick(raw, "dur")
    if dur is None:
        surf = _pick(raw, "surface")
        if surf is not None:
            dur = _is_hard_surface(surf)
        else:
            pistes = _pick(raw, "pistes") or []
            dur = any(_is_hard_surface(_pick(p, "surface") or "") for p in pistes if isinstance(p, dict))
    if isinstance(dur, str):
        dur = dur.strip().lower() in ("1", "true", "oui", "yes", "o", "y")
    alt = _pick(raw, "altitude")
    piste = _pick(raw, "piste_m")
    piste = float(piste) if isinstance(piste, (int, float)) or (isinstance(piste, str) and piste.replace(".", "", 1).isdigit()) else None
    nom = str(_pick(raw, "nom") or icao)
    douane = _pick(raw, "douane")
    ifr, ils, tour = bool(raw.get("ifr")), bool(raw.get("ils")), bool(raw.get("tour"))
    # douane : terrain en dur avec tour de contrôle (ou nommé « international »)
    douane = (str(douane).strip().lower() in ("1", "true", "oui", "yes")) if douane is not None else est_douane_heuristique(nom, bool(dur), tour)
    tup = lambda v: (str(v[0]), float(v[1])) if isinstance(v, (list, tuple)) and len(v) >= 2 else None
    return Aerodrome(
        icao=str(icao).upper().strip(),
        nom=str(_pick(raw, "nom") or icao),
        lat=float(lat), lon=float(lon),
        pays=str(_pick(raw, "pays") or "??").upper()[:2],
        dur=bool(dur),
        carburant=_parse_fuel(_pick(raw, "carburant")),
        altitude_ft=float(alt) if alt not in (None, "") else None,
        piste_m=piste, douane=douane, ifr=ifr, ils=ils, tour=tour, portes=int(raw.get("portes") or 0), feux=bool(raw.get("feux")),
        meteo=bool(raw.get("wx")), ville=tup(raw.get("ville")), bourg=tup(raw.get("bourg")),
    )


class AerodromeDB:
    """Base en mémoire avec index par cellules de 1°."""

    def __init__(self, items):
        self.by_icao = {a.icao: a for a in items}
        self.grid = {}
        for a in items:
            self.grid.setdefault((math.floor(a.lat), math.floor(a.lon)), []).append(a)

    def __len__(self):
        return len(self.by_icao)

    def get(self, icao):
        return self.by_icao.get((icao or "").upper())

    def within(self, lat, lon, radius_nm, predicate=None):
        """Liste de (aérodrome, distance) dans le rayon, triée par distance."""
        dlat = radius_nm / 60.0 + 1
        coslat = max(0.05, math.cos(math.radians(min(89.0, abs(lat)))))
        dlon = min(180.0, radius_nm / (60.0 * coslat) + 1)
        res = []
        seen = set()
        for cy in range(math.floor(lat - dlat), math.floor(lat + dlat) + 1):
            if cy < -90 or cy > 89:
                continue
            for cx in range(math.floor(lon - dlon), math.floor(lon + dlon) + 1):
                key = (cy, math.floor(norm_lon(cx + 0.5)))
                if key in seen:
                    continue
                seen.add(key)
                for a in self.grid.get(key, ()):
                    if predicate and not predicate(a):
                        continue
                    d = haversine_nm(lat, lon, a.lat, a.lon)
                    if d <= radius_nm:
                        res.append((a, d))
        res.sort(key=lambda t: t[1])
        return res

    def nearest(self, lat, lon, max_nm=300, predicate=None):
        r = 25.0
        while r <= max_nm:
            found = self.within(lat, lon, r, predicate)
            if found:
                return found[0]
            r *= 2
        found = self.within(lat, lon, max_nm, predicate)
        return found[0] if found else (None, None)


# Espaces aériens fermés aux vols privés : aucun aérodrome utilisable (FlyZolo les a contournés)
PAYS_EXCLUS = {"KP"}


def load_aerodromes(path: Path):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    entries = []
    if isinstance(raw, dict):
        lst = next((raw[k] for k in CLES_LISTE if k in raw and isinstance(raw[k], list)), None)
        if lst is not None:
            entries = [(e, None) for e in lst]
        else:
            entries = [(v, k) for k, v in raw.items() if isinstance(v, dict)]
    elif isinstance(raw, list):
        entries = [(e, None) for e in raw]
    items, rejected = [], 0
    for e, hint in entries:
        a = normalize_aerodrome(e, hint) if isinstance(e, dict) else None
        if a:
            a.pays = corriger_pays(a.icao, a.pays)
        if a and (a.pays in PAYS_EXCLUS or zone_ici(a.lat, a.lon, 0)):   # pays fermés, zones interdites (data/geographie.json)
            rejected += 1
            continue
        if a:
            items.append(a)
        else:
            rejected += 1
    return AerodromeDB(items), rejected


def load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


@dataclass
class Catalogue:
    avions: dict
    pays: dict
    aerodromes: AerodromeDB
    route_points: list
    route_brute: list = None
    rejetes: int = 0
    source_aerodromes: str = ""
    chemin_avions: Path = None
    continents: dict = None   # v0.10 : boucles des tours de continent (data/continents.json)

    def pays_info(self, code):
        base = dict(self.pays.get("_default", {}))
        base.update(self.pays.get(code, {}))
        base.setdefault("carburant", {})
        return base

    def avion(self, avion_id):
        return self.avions[avion_id]

    def points_route(self, portee_nm=None):
        """Boucle de référence ; pour un avion de faible autonomie, les variantes courtes sont insérées."""
        out = []
        for p in self.route_brute or []:
            v = p.get("variante")
            if v and portee_nm is not None and portee_nm < v["si_portee_inf"]:
                out += [(q["lat"], q["lon"]) for q in v["via"]]
            out.append((p["lat"], p["lon"]))
        return out or list(self.route_points)

    def variantes_actives(self, portee_nm):
        return [p["variante"]["raison"] for p in self.route_brute or []
                if p.get("variante") and portee_nm is not None and portee_nm < p["variante"]["si_portee_inf"]]


def load_catalogue(data_dir: Path, aerodromes_path: Path) -> Catalogue:
    from .config import DATA_DIR, avions_file
    f_avions = avions_file() if Path(data_dir) == DATA_DIR else Path(data_dir) / "avions.json"
    avions = {a["id"]: a for a in load_json(f_avions)}
    pays = load_json(data_dir / "pays.json")
    route = load_json(data_dir / "route_flyzolo.json")
    db, rejected = load_aerodromes(aerodromes_path)
    appliquer_douanes(db)
    f_cont = Path(data_dir) / "continents.json"
    continents = {k: v for k, v in load_json(f_cont).items() if not k.startswith("_")} if f_cont.exists() else {}
    return Catalogue(avions=avions, pays=pays, aerodromes=db, continents=continents,
                     route_points=[(p["lat"], p["lon"]) for p in route["points"]], route_brute=route["points"],
                     rejetes=rejected, source_aerodromes=str(aerodromes_path.name),
                     chemin_avions=f_avions)


def match_aircraft(avion, *texts):
    """Vrai si un des mots-clés de l'avion apparaît dans le titre ou le modèle chargé."""
    hay = " ".join(t for t in texts if t).lower()
    if not hay:
        return False
    if any(x.lower() in hay for x in avion.get("exclure", [])):
        return False
    return any(k.lower() in hay for k in avion["mots_cles"])
