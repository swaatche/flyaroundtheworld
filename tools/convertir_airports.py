"""Convertit airport.json (export Little Navmap / MSFS) en data/aerodromes.json compact.

    python tools/convertir_airports.py                 # lit ../airport.json
    python tools/convertir_airports.py chemin/airport.json [chemin/villes.json]

- Équipements (catégorie du terrain, services) : ifr (approche aux instruments), ils (piste équipée d'un ILS), tour (fréquence tour), portes
  (portes et passerelles), feux (balisage de piste), wx (station météo : ATIS, AWOS ou ASOS).
- ville : la localité de 2 000 habitants ou plus la plus proche à 15 km au plus [nom, km] (hébergement), d'après
  villes.json = [[nom, lat, lon, population], …] (GeoNames cities1000, CC BY 4.0).
- Pays : déduit du préfixe OACI de l'ident ; idents non OACI (S50, 71PN…) -> pays du voisin le plus proche.
- Exclus : terrains militaires ou fermés, héliports et plateformes (aucune piste), hydrobases (pistes d'eau seules).
- Carburant : has_avgas/has_jetfuel = 1 -> disponible ; 0 -> inconnu (achat autorisé),
  car la base MSFS est très incomplète sur ce point (Wick EGPC indiqué sans carburant).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "airport.json"
CIBLE = ROOT / "data" / "aerodromes.json"
VILLES = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "data" / "villes.json"
VILLE_POP_MIN, VILLE_MAX_KM = 2000, 15.0

PREFIXES = {
    # Europe
    "EB": "BE", "ED": "DE", "ET": "DE", "EE": "EE", "EF": "FI", "EG": "GB", "EH": "NL", "EI": "IE",
    "EK": "DK", "EL": "LU", "EN": "NO", "EP": "PL", "ES": "SE", "EV": "LV", "EY": "LT", "BI": "IS",
    "BG": "GL", "BK": "XK", "LA": "AL", "LB": "BG", "LC": "CY", "LD": "HR", "LE": "ES", "LF": "FR",
    "LG": "GR", "LH": "HU", "LI": "IT", "LJ": "SI", "LK": "CZ", "LL": "IL", "LM": "MT", "LN": "MC",
    "LO": "AT", "LP": "PT", "LQ": "BA", "LR": "RO", "LS": "CH", "LT": "TR", "LU": "MD", "LW": "MK",
    "LX": "GI", "LY": "RS", "LZ": "SK", "GC": "ES", "GE": "ES",
    # Ex-URSS
    "UK": "UA", "UM": "BY", "UB": "AZ", "UD": "AM", "UG": "GE", "UA": "KZ", "UC": "KG", "UT": "UZ",
    # Moyen-Orient
    "OA": "AF", "OB": "BH", "OE": "SA", "OI": "IR", "OJ": "JO", "OK": "KW", "OL": "LB", "OM": "AE",
    "OO": "OM", "OP": "PK", "OR": "IQ", "OS": "SY", "OT": "QA", "OY": "YE",
    # Asie, Océanie
    "VA": "IN", "VE": "IN", "VI": "IN", "VO": "IN", "VC": "LK", "VD": "KH", "VG": "BD", "VH": "HK",
    "VL": "LA", "VM": "MO", "VN": "NP", "VQ": "BT", "VR": "MV", "VT": "TH", "VV": "VN", "VY": "MM",
    "WA": "ID", "WI": "ID", "WR": "ID", "WB": "MY", "WM": "MY", "WS": "SG", "RP": "PH", "RJ": "JP",
    "RO": "JP", "RK": "KR", "RC": "TW", "ZK": "KP", "ZM": "MN", "NZ": "NZ", "NF": "FJ", "NT": "PF",
    "NW": "NC", "NV": "VU", "AY": "PG", "AG": "SB", "PH": "US", "PA": "US", "PG": "GU",
    # Amériques
    "MM": "MX", "MG": "GT", "MH": "HN", "MN": "NI", "MR": "CR", "MP": "PA", "MS": "SV", "MZ": "BZ",
    "MK": "JM", "MD": "DO", "MT": "HT", "MU": "CU", "MY": "BS", "TJ": "PR", "SA": "AR", "SB": "BR",
    "SD": "BR", "SI": "BR", "SJ": "BR", "SN": "BR", "SS": "BR", "SW": "BR", "SC": "CL", "SE": "EC",
    "SG": "PY", "SK": "CO", "SL": "BO", "SM": "SR", "SO": "GF", "SP": "PE", "SU": "UY", "SV": "VE",
    "SY": "GY",
    # Afrique
    "FA": "ZA", "FB": "BW", "FC": "CG", "FD": "SZ", "FE": "CF", "FG": "GQ", "FI": "MU", "FK": "CM",
    "FL": "ZM", "FM": "MG", "FN": "AO", "FO": "GA", "FQ": "MZ", "FS": "SC", "FT": "TD", "FV": "ZW",
    "FW": "MW", "FX": "LS", "FY": "NA", "FZ": "CD", "DA": "DZ", "DB": "BJ", "DF": "BF", "DG": "GH",
    "DI": "CI", "DN": "NG", "DR": "NE", "DT": "TN", "DX": "TG", "GA": "ML", "GB": "GM", "GF": "SL",
    "GG": "GW", "GL": "LR", "GM": "MA", "GO": "SN", "GQ": "MR", "GU": "GN", "GV": "CV", "HA": "ET",
    "HB": "BI", "HC": "SO", "HD": "DJ", "HE": "EG", "HH": "ER", "HK": "KE", "HL": "LY", "HR": "RW",
    "HS": "SD", "HT": "TZ", "HU": "UG",
}
PREMIERE_LETTRE = {"K": "US", "C": "CA", "Y": "AU", "Z": "CN", "U": "RU"}
SPECIAUX = {"EKVG": "FO", "FMEE": "RE", "FMEP": "RE", "UKHB": "RU"}


def pays(ident, region):
    """Pays d'après l'ident OACI (4 lettres). Le champ region n'est pas fiable : pour les terrains
    américains il contient le code d'État (VA = Virginie, pas l'Inde). Idents non OACI -> voisin."""
    if ident in SPECIAUX:
        return SPECIAUX[ident]
    if len(ident) == 4 and ident.isalpha():
        if ident[:2] in PREFIXES:
            return PREFIXES[ident[:2]]
        if ident[0] in PREMIERE_LETTRE:
            return PREMIERE_LETTRE[ident[0]]
    return "??"


# Ex-URSS : beaucoup de terrains russes de la base MSFS portent un préfixe d'une autre république (UA, UK, UM, UB…).
# Le pays du préfixe n'est retenu que si le terrain est bien sur son territoire (boîte lat/lon) ; sinon : Russie.
BOITES_EX_URSS = {
    "UA": (44.0, 52.5, 22.0, 40.3), "BY": (51.2, 56.2, 23.1, 32.8), "GE": (41.0, 43.6, 40.0, 46.8),
    "AZ": (38.3, 41.95, 44.7, 50.5), "KZ": (40.5, 55.5, 46.4, 87.4), "KG": (39.1, 43.3, 69.2, 80.3),
    "AM": (38.8, 41.3, 43.4, 46.7), "UZ": (37.1, 45.6, 55.9, 73.2), "MD": (45.4, 48.5, 26.6, 30.2),
}


def corriger_ex_urss(items):
    """Terrain hors du territoire de son préfixe ex-URSS : république voisine qui le contient, sinon Russie."""
    n = 0
    for e in items:
        b = BOITES_EX_URSS.get(e["pays"])
        if not b:
            continue
        dedans = lambda bb: bb[0] <= e["lat"] <= bb[1] and bb[2] <= e["lon"] <= bb[3]
        if dedans(b):
            continue
        e["pays"] = next((p for p, bb in BOITES_EX_URSS.items() if dedans(bb)), "RU")
        n += 1
    return n


def villes_proches(items):
    """Ville de VILLE_POP_MIN habitants ou plus la plus proche, à VILLE_MAX_KM au plus : e["ville"] = [nom, km]."""
    import math
    if not VILLES.exists():
        print(f"{VILLES} absent : pas de villes (hébergement des terrains légers indéterminé)")
        return
    grille = {}
    for nom, la, lo, pop in json.loads(VILLES.read_text(encoding="utf-8")):
        grille.setdefault((math.floor(la * 4), math.floor(lo * 4)), []).append((nom, la, lo, pop))
    n = 0
    for e in items:
        cy, cx = math.floor(e["lat"] * 4), math.floor(e["lon"] * 4)
        ville = bourg = None
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                for nom, la, lo, pop in grille.get((cy + dy, cx + dx), ()):
                    dla = math.radians(la - e["lat"]); dlo = math.radians(lo - e["lon"])
                    h = math.sin(dla / 2) ** 2 + math.cos(math.radians(e["lat"])) * math.cos(math.radians(la)) * math.sin(dlo / 2) ** 2
                    km = 2 * 6371 * math.asin(math.sqrt(h))
                    if km > VILLE_MAX_KM:
                        continue
                    if pop >= VILLE_POP_MIN and (ville is None or km < ville[1]):
                        ville = (nom, km)
                    if bourg is None or km < bourg[1]:
                        bourg = (nom, km)
        if ville:
            e["ville"] = [ville[0], round(ville[1], 1)]
            n += 1
        elif bourg:
            e["bourg"] = [bourg[0], round(bourg[1], 1)]   # localité de 1 000 habitants ou plus : village, pas d'hôtel
    print(f"{n} terrains à moins de {VILLE_MAX_KM:.0f} km d'une ville de {VILLE_POP_MIN} habitants ou plus")


def completer_pays(items, rayon_cellules=2):
    """Pays inconnu (idents FAA type S50) -> pays du terrain connu le plus proche."""
    import math
    grille = {}
    for e in items:
        if e["pays"] != "??":
            grille.setdefault((math.floor(e["lat"]), math.floor(e["lon"])), []).append(e)
    for e in items:
        if e["pays"] != "??":
            continue
        cy, cx = math.floor(e["lat"]), math.floor(e["lon"])
        best = None
        for dy in range(-rayon_cellules, rayon_cellules + 1):
            for dx in range(-rayon_cellules, rayon_cellules + 1):
                for v in grille.get((cy + dy, cx + dx), ()):
                    d = (v["lat"] - e["lat"]) ** 2 + ((v["lon"] - e["lon"]) * math.cos(math.radians(e["lat"]))) ** 2
                    if best is None or d < best[0]:
                        best = (d, v["pays"])
        if best:
            e["pays"] = best[1]


def main():
    print(f"Lecture de {SOURCE} …")
    brut = json.loads(SOURCE.read_text(encoding="utf-8"))
    out, exclus = [], 0
    for a in brut:
        ident = (a.get("ident") or a.get("icao") or "").strip().upper()
        sans_piste = not a.get("num_runways")
        eau_seule = bool(a.get("num_runways")) and a.get("num_runway_water") == a.get("num_runways")
        if (not ident or a.get("laty") is None or a.get("lonx") is None or a.get("is_military") or a.get("is_closed")
                or sans_piste or eau_seule):
            exclus += 1
            continue
        e = {
            "icao": ident,
            "nom": a.get("name") or ident,
            "lat": round(a["laty"], 5),
            "lon": round(a["lonx"], 5),
            "pays": pays(ident, a.get("region")),
            "piste_dur": (a.get("num_runway_hard") or 0) > 0,
            "piste_m": round((a.get("longest_runway_length") or 0) * 0.3048),
            "altitude": round(a.get("altitude") or 0),
        }
        fuel = [f for f, k in (("AVGAS", "has_avgas"), ("JETA", "has_jetfuel")) if a.get(k)]
        if fuel:
            e["carburant"] = fuel
        # équipements : seulement s'ils existent (fichier compact)
        if a.get("num_approach"):
            e["ifr"] = 1
        if a.get("num_runway_end_ils"):
            e["ils"] = 1
        if a.get("tower_frequency"):
            e["tour"] = 1
        portes = (a.get("num_parking_gate") or 0) + (a.get("num_jetway") or 0)
        if portes:
            e["portes"] = portes
        if a.get("num_runway_light"):
            e["feux"] = 1
        if a.get("atis_frequency") or a.get("awos_frequency") or a.get("asos_frequency"):
            e["wx"] = 1
        out.append(e)
    villes_proches(out)
    completer_pays(out)
    corriger_ex_urss(out)
    CIBLE.write_text(json.dumps({"aerodromes": out}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    durs = sum(1 for e in out if e["piste_dur"])
    inconnus = sum(1 for e in out if e["pays"] == "??")
    print(f"{len(out)} aérodromes écrits ({durs} pistes en dur), {exclus} exclus, {inconnus} sans pays -> {CIBLE}")


if __name__ == "__main__":
    main()
