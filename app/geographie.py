"""Contraintes géographiques : massifs (plafond de l'avion, oxygène), zones interdites, déserts (kit désert),
aéroports douaniers à l'entrée d'un pays. Données : data/geographie.json (zones approximatives)."""
import json
import math
import re
from functools import lru_cache

from .config import DATA_DIR
from .geo import haversine_nm, interpolate_gc

# Pas de douane entre pays de l'espace Schengen (vols intra-Schengen).
SCHENGEN = {"AT", "BE", "BG", "HR", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IS", "IT", "LV", "LI", "LT", "LU", "MT",
            "NL", "NO", "PL", "PT", "RO", "SK", "SI", "ES", "SE", "CH"}
PISTE_DOUANE_M = 2000
ALTITUDE_OXYGENE_FT = 10000
MARGE_PLAFOND_FT = 500
PAS_NM = 10


PLANCHER_PLANIF_FT = 6000   # zones dont le plancher est plus haut : ignorées pour le tracé (survol dessous possible)
CELLULE_DEG = 1.0


@lru_cache(maxsize=1)
def donnees():
    d = json.loads((DATA_DIR / "geographie.json").read_text(encoding="utf-8"))
    for nom in d.get("fichiers_zones", []):
        chemin = DATA_DIR / nom
        if chemin.exists():
            d["zones_interdites"] += json.loads(chemin.read_text(encoding="utf-8"))["zones"]
    for z in d["massifs"] + d["zones_interdites"] + d["deserts"]:
        polys = z.get("polys") or ([z["poly"]] if "poly" in z else [])
        if polys:
            z["_anneaux"] = [(_bbox(p), p) for p in polys]
            bb = [b for b, _ in z["_anneaux"]]
            z["_bbox"] = (min(b[0] for b in bb), max(b[1] for b in bb), min(b[2] for b in bb), max(b[3] for b in bb))
        elif "centre" in z:
            r = z["rayon_nm"] / 60.0
            z["_bbox"] = (z["centre"][0] - r, z["centre"][0] + r, z["centre"][1] - 2 * r, z["centre"][1] + 2 * r)
    # index spatial des zones interdites (cellules de 1°), marge incluse
    idx = {}
    for z in d["zones_interdites"]:
        m = z.get("marge_nm", 0) / 60.0 + 0.5
        a, b, c, e = z["_bbox"]
        for i in range(math.floor(a - m), math.floor(b + m) + 1):
            for j in range(math.floor(c - 2 * m), math.floor(e + 2 * m) + 1):
                idx.setdefault((i, j), []).append(z)
    d["_index_zones"] = idx
    return d


def _zones_proches(lat, lon):
    return donnees()["_index_zones"].get((math.floor(lat), math.floor(lon)), ())


def _altitude_ok(z, alt_ft):
    return alt_ft is None or z.get("plancher_ft", 0) <= alt_ft <= z.get("plafond_ft", 99999)


def _bbox(poly):
    ys = [p[0] for p in poly]
    xs = [p[1] for p in poly]
    return (min(ys), max(ys), min(xs), max(xs))


def _dans_poly(lat, lon, poly):
    dedans = False
    j = len(poly) - 1
    for i in range(len(poly)):
        yi, xi = poly[i]
        yj, xj = poly[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi:
            dedans = not dedans
        j = i
    return dedans


def dans_zone(z, lat, lon):
    if "centre" in z:
        return haversine_nm(lat, lon, z["centre"][0], z["centre"][1]) <= z["rayon_nm"]
    m = z.get("marge_nm", 0) / 60.0          # marge (espace aérien territorial) en degrés de latitude
    mx = m / max(0.2, math.cos(math.radians(lat)))
    a, b, c, d = z["_bbox"]
    if not (a - m <= lat <= b + m and c - mx <= lon <= d + mx):
        return False
    for bb, p in z["_anneaux"]:
        if not (bb[0] - m <= lat <= bb[1] + m and bb[2] - mx <= lon <= bb[3] + mx):
            continue
        if _dans_poly(lat, lon, p) or (m and _distance_deg(lat, lon, p) <= m):
            return True
    return False


def _distance_deg(lat, lon, poly):
    """Distance minimale (en degrés de latitude équivalents) du point au contour."""
    k = math.cos(math.radians(lat))
    best = 1e9
    for (y1, x1), (y2, x2) in zip(poly, poly[1:] + poly[:1]):
        ax, ay, bx, by = (x1 - lon) * k, y1 - lat, (x2 - lon) * k, y2 - lat
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, -(ax * dx + ay * dy) / ((dx * dx + dy * dy) or 1e-12)))
        best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def _echantillons(p1, p2):
    d = haversine_nm(p1[0], p1[1], p2[0], p2[1])
    n = max(1, int(d // PAS_NM))
    return [interpolate_gc(p1[0], p1[1], p2[0], p2[1], k / n) for k in range(n + 1)], d / n


def analyser_leg(p1, p2):
    """Massifs et zones interdites traversés, plus longue portion désertique continue (NM)."""
    d = donnees()
    pts, pas = _echantillons(p1, p2)
    massifs, zones = {}, {}
    run = best = 0.0
    for la, lo in pts:
        for m in d["massifs"]:
            if dans_zone(m, la, lo):
                massifs[m["id"]] = m
        for z in _zones_proches(la, lo):
            if z.get("plancher_ft", 0) <= PLANCHER_PLANIF_FT and z.get("groupe", z["id"]) not in zones and dans_zone(z, la, lo):
                zones[z.get("groupe", z["id"])] = z
        if any(dans_zone(s, la, lo) for s in d["deserts"]):
            run += pas
            best = max(best, run)
        else:
            run = 0.0
    return {"massifs": list(massifs.values()), "zones": list(zones.values()), "desert_nm": best}


def plafond(avion):
    return avion.get("plafond_ft") or (avion.get("records_ref") or {}).get("altitude_ft") or 12000


def pressurise(avion):
    return bool(avion.get("pressurise"))


def leg_bloque(p1, p2, avion):
    """Raison pour laquelle un leg en ligne droite est à éviter (zone interdite, relief au-dessus du plafond), ou None."""
    a = analyser_leg(p1, p2)
    if a["zones"]:
        return f"zone interdite : {a['zones'][0]['nom']}"
    trop_haut = [m for m in a["massifs"] if m["plancher_ft"] + MARGE_PLAFOND_FT > plafond(avion)]
    if trop_haut:
        return f"relief au-dessus du plafond : {trop_haut[0]['nom']}"
    return None


def zone_ici(lat, lon, alt_ft=None):
    """Zone interdite au point (et à l'altitude, si donnée : plancher ≤ altitude ≤ plafond)."""
    return next((z for z in _zones_proches(lat, lon) if _altitude_ok(z, alt_ft) and dans_zone(z, lat, lon)), None)


# ---------------------------------------------------------------- douanes
def est_douane_heuristique(nom, dur, tour):
    """Douane : terrain en dur avec tour de contrôle, ou nommé « international ». Les points d'entrée sans tour
    (terrains AFIS : Groenland, Islande…) sont ajoutés par data/geographie.json."""
    return bool(dur and (tour or "international" in (nom or "").lower()))


def corriger_pays(icao, pays):
    """Pays corrigé d'après l'indicatif OACI (data/geographie.json, corrections_pays)."""
    cp = donnees().get("corrections_pays", {})
    if icao in cp.get("codes", {}):
        return cp["codes"][icao]
    if len(icao) == 4 and icao.isalpha():
        return cp.get("prefixes", {}).get(icao[:2], pays)
    return pays


def douane_requise(pays_depart, pays_arrivee):
    if not pays_depart or not pays_arrivee or pays_depart == pays_arrivee or "??" in (pays_depart, pays_arrivee):
        return False
    if any(pays_depart in t and pays_arrivee in t for t in donnees().get("territoires_douaniers", [])):
        return False
    return not (pays_depart in SCHENGEN and pays_arrivee in SCHENGEN)


def appliquer_douanes(db, icaos_fixes=()):
    """Marque les aéroports douaniers : heuristique + liste de data/geographie.json + étapes fixes du tour."""
    reg = donnees().get("douanes", {})
    for ic in list(reg.get("ajouter", [])) + list(icaos_fixes):
        ad = db.get(ic)
        if ad:
            ad.douane = True
    for ic in reg.get("retirer", []):
        ad = db.get(ic)
        if ad:
            ad.douane = False
    # tout pays doit garder au moins un point d'entrée : le meilleur terrain en dur
    meilleurs, avec = {}, set()
    for ad in db.by_icao.values():
        if ad.douane:
            avec.add(ad.pays)
        elif ad.dur:
            score = (ad.tour, ad.ils, ad.ifr, ad.feux, ad.piste_m or 0)
            if ad.pays not in meilleurs or score > meilleurs[ad.pays][0]:
                meilleurs[ad.pays] = (score, ad)
    for pays, (_, ad) in meilleurs.items():
        if pays not in avec:
            ad.douane = True


def public():
    d = donnees()
    nettoie = lambda z: {k: v for k, v in z.items() if not k.startswith("_")}
    return {"massifs": [nettoie(z) for z in d["massifs"]], "zones_interdites": [nettoie(z) for z in d["zones_interdites"]
                                                                          if z.get("plancher_ft", 0) <= PLANCHER_PLANIF_FT],
            "deserts": [nettoie(z) for z in d["deserts"]], "deserts_seuil_nm": d.get("deserts_seuil_nm", 100)}
