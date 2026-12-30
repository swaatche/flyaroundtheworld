"""Génération des 2–3 itinéraires d'un segment (§2.3) et de leurs objectifs (§6)."""
import math
import random
from datetime import datetime, timedelta

from .config import ITINERAIRES, RESERVE_MIN
from .geo import bearing_deg, destination, haversine_nm, interpolate_gc
from .geographie import ALTITUDE_OXYGENE_FT, analyser_leg, donnees as geo_donnees, douane_requise, leg_bloque, plafond, pressurise
from .planning import jours_pour_legs
from .saisons import SAISONS, saisons

PROFILS = {
    "prudent": {
        "nom": "Prudent", "cote": 1, "amplitude": (0.12, 50), "legs_delta": 1,
        "texte": "Escales avec carburant, legs courts. Plus de taxes et d'arrêts.",
    },
    "direct": {
        "nom": "Direct", "cote": 0, "amplitude": (0.0, 0), "legs_delta": -1,
        "texte": "Le plus court : escales réduites au minimum selon l'autonomie de l'avion, arrivée le jour même. Longue journée de vol.",
    },
    "audacieux": {
        "nom": "Audacieux", "cote": -1, "amplitude": (0.22, 100), "legs_delta": 0,
        "texte": "Détour par des terrains isolés ou sommaires. Plus risqué, fort potentiel photo.",
    },
}


def _score(profil, ad, d):
    fuel_inconnu = ad.carburant is None
    # VFR : les escales peuvent être de tout type (herbe, gravier, terre, asphalte).
    if profil == "prudent":
        return d + (50 if fuel_inconnu else 0)
    if profil == "direct":
        return d
    return d + (25 if ad.dur else 0) - (8 if fuel_inconnu else 0)


def leg_max_autorise(avion):
    portee = (sum(r["capacite_l"] for r in avion["reservoirs"]) / avion["conso_l_h"] - RESERVE_MIN / 60) * avion["vitesse_kt"]
    return max(120.0, min(0.8 * portee, 2.5 * ITINERAIRES["leg_cible_nm"]))


class Contraintes:
    """Contrôle d'un leg A→B : douane à l'entrée d'un pays, zones interdites, relief au-dessus du plafond (avec cache)."""

    def __init__(self, avion, arrivee, pays_evites=()):
        self.avion, self.B, self._cache = avion, arrivee, {}
        self.pays_evites = set(pays_evites)

    def raison(self, p, ad):
        cle = (p.icao, ad.icao)
        if cle not in self._cache:
            r = None
            if ad is not self.B and ad.pays in self.pays_evites:
                r = "escale dans un pays à permis long, hors des étapes de la route"
            elif ad is not self.B and douane_requise(p.pays, ad.pays) and not ad.douane:
                r = "aéroport non douanier à l'entrée du pays"
            else:
                r = leg_bloque((p.lat, p.lon), (ad.lat, ad.lon), self.avion)
            self._cache[cle] = r
        return self._cache[cle]

    def ok(self, p, ad):
        return self.raison(p, ad) is None

    def choisir(self, p, candidats, cle):
        """Meilleur candidat (selon cle) dont le leg depuis p respecte les contraintes ; à défaut le meilleur tout court."""
        tri = sorted(candidats, key=cle)
        return next((c for c in tri if self.ok(p, c)), tri[0] if tri else None)


MARGE_DIRECT = 0.9   # part de l'autonomie (réserve déjà déduite) utilisée par un leg direct : marge vent


def _sous_etapes_direct(db, A, B, portee_pleine, ctr):
    """Direct : le moins d'escales possible. Chaque escale est la plus proche de B parmi les terrains
    atteignables (de préférence avec carburant, pour refaire le plein) ; aucune si B est à portée."""
    lmax = MARGE_DIRECT * portee_pleine
    stops, prev, used = [], A, {A.icao, B.icao}
    for _ in range(12):
        if haversine_nm(prev.lat, prev.lon, B.lat, B.lon) <= lmax and ctr.ok(prev, B):
            break
        d_prev = haversine_nm(prev.lat, prev.lon, B.lat, B.lon)
        cands = [ad for ad, _ in db.within(prev.lat, prev.lon, lmax, lambda a: a.icao not in used and a.pays != "??")
                 if haversine_nm(ad.lat, ad.lon, B.lat, B.lon) < d_prev - 20]
        if not cands:
            break
        cands = [a for a in cands if haversine_nm(a.lat, a.lon, B.lat, B.lon) >= ITINERAIRES["leg_min_nm"]] or cands
        ad = ctr.choisir(prev, cands, lambda c: haversine_nm(c.lat, c.lon, B.lat, B.lon) + (80 if c.carburant is None else 0))
        stops.append(ad)
        used.add(ad.icao)
        prev = ad
    return _fusionner_courts(A, stops, B, lmax, ctr)


def _sous_etapes(db, A, B, profil, avion, ctr):
    p = PROFILS[profil]
    D = haversine_nm(A.lat, A.lon, B.lat, B.lon)
    n = max(1, round(D * ITINERAIRES["facteur_trace"] / ITINERAIRES["leg_cible_nm"]) + p["legs_delta"])
    frac, maxi = p["amplitude"]
    amp = min(frac * D, maxi)
    lmax = leg_max_autorise(avion)
    lmax_secours = MARGE_DIRECT * (sum(r["capacite_l"] for r in avion["reservoirs"]) / avion["conso_l_h"] - RESERVE_MIN / 60) * avion["vitesse_kt"]
    used = {A.icao, B.icao}
    stops, prev = [], A

    lmin = ITINERAIRES["leg_min_nm"]

    def progresse(ad):
        d_prev = haversine_nm(prev.lat, prev.lon, ad.lat, ad.lon)
        return (ad.icao not in used and ad.pays != "??"
                and haversine_nm(ad.lat, ad.lon, B.lat, B.lon) < haversine_nm(prev.lat, prev.lon, B.lat, B.lon) - 20
                and lmin <= d_prev <= lmax
                and haversine_nm(ad.lat, ad.lon, B.lat, B.lon) >= lmin)

    for j in range(1, n):
        f = j / n
        la, lo = interpolate_gc(A.lat, A.lon, B.lat, B.lon, f)
        if amp > 0:
            brg = bearing_deg(la, lo, B.lat, B.lon)
            la, lo = destination(la, lo, brg + 90 * p["cote"], amp * math.sin(math.pi * f))
        choix = None
        for rayon in (40, 80):
            cands = db.within(la, lo, rayon, progresse)
            ok = [(ad, d) for ad, d in cands if ctr.ok(prev, ad)]
            if ok:
                choix = min(ok, key=lambda x: _score(profil, x[0], x[1]))[0]
                break
        if choix is None:
            # Repli (mer, désert, relief, zone interdite) : terrain atteignable depuis l'escale précédente, le plus proche de la cible
            cands = [ad for ad, _ in db.within(prev.lat, prev.lon, lmax, progresse)]
            choix = ctr.choisir(prev, cands, lambda c: haversine_nm(c.lat, c.lon, la, lo) + _score(profil, c, 0) / 2)
        if choix:
            stops.append(choix)
            used.add(choix.icao)
            prev = choix
    # Dernier leg trop long : on chaîne des escales qui rapprochent le plus de B
    garde = 0
    while (haversine_nm(prev.lat, prev.lon, B.lat, B.lon) > lmax or not ctr.ok(prev, B)) and garde < 10:
        garde += 1
        cands = db.within(prev.lat, prev.lon, lmax, progresse)
        if not cands and lmax < lmax_secours:
            lmax = lmax_secours   # zone sans terrain (Labrador, océan) : legs plus longs, dans l'autonomie
            cands = db.within(prev.lat, prev.lon, lmax, progresse)
        if not cands:
            break
        bloque_b = haversine_nm(prev.lat, prev.lon, B.lat, B.lon) <= lmax
        ad = ctr.choisir(prev, [c for c, _ in cands], lambda c: haversine_nm(c.lat, c.lon, B.lat, B.lon) + _score(profil, c, 0) / 2)
        if bloque_b and not ctr.ok(prev, ad):
            break   # aucun détour possible : on garde le leg direct (alerte)
        stops.append(ad)
        used.add(ad.icao)
        prev = ad
    return _fusionner_courts(A, stops, B, lmax, ctr)


def _fusionner_courts(A, stops, B, lmax, ctr=None):
    """Retire les escales qui créent un leg plus court que le minimum, si le leg fusionné reste faisable."""
    lmin = ITINERAIRES["leg_min_nm"]
    pts = [A] + list(stops) + [B]
    k = 1
    while k < len(pts) - 1:
        court = (haversine_nm(pts[k - 1].lat, pts[k - 1].lon, pts[k].lat, pts[k].lon) < lmin
                 or haversine_nm(pts[k].lat, pts[k].lon, pts[k + 1].lat, pts[k + 1].lon) < lmin)
        if (court and haversine_nm(pts[k - 1].lat, pts[k - 1].lon, pts[k + 1].lat, pts[k + 1].lon) <= lmax
                and (ctr is None or ctr.ok(pts[k - 1], pts[k + 1]))):
            del pts[k]
        else:
            k += 1
    return pts[1:]


def _traversee_max(db, pts):
    """Plus longue portion d'un leg sans aérodrome à moins de 25 NM (≈ traversée d'eau)."""
    best = 0.0
    for (la1, lo1), (la2, lo2) in zip(pts, pts[1:]):
        d = haversine_nm(la1, lo1, la2, lo2)
        n = max(1, int(d // 10))
        run = 0.0
        for k in range(1, n):
            la, lo = interpolate_gc(la1, lo1, la2, lo2, k / n)
            if db.within(la, lo, 25):
                run = 0.0
            else:
                run += d / n
                best = max(best, run)
    return best


def _risques(profil, stops, legs_nm, A, tags_saison=(), traversee=0, geo=None):
    lats = [A.lat] + [s.lat for s in stops]
    lat_moy = sum(abs(x) for x in lats) / len(lats)
    meteo = 4 if lat_moy >= 60 else 3 if lat_moy >= 45 or lat_moy < 23.5 else 2
    inter = stops[:-1] or stops
    terrain = 1 + round(4 * sum(1 for s in inter if not s.dur) / len(inter))
    if geo and geo["massifs"]:
        terrain += 1 if max(m["plancher_ft"] for m in geo["massifs"]) < ALTITUDE_OXYGENE_FT else 2
    if geo and geo["desert_nm"] > 50:
        terrain += 1
    leg_max = max(legs_nm)
    eau = 1 if traversee < 20 else 2 if traversee < 50 else 3 if traversee < 100 else 4 if traversee < 180 else 5
    eau = max(eau, 1 if leg_max < 150 else 2 if leg_max < 250 else 3)
    meteo += max([SAISONS[t]["meteo"] for t in tags_saison] or [0])
    logistique = 1 + round(4 * sum(1 for s in stops if s.carburant is None) / len(stops))
    sante = 3 if lat_moy < 23.5 else 1
    bonus = 1 if profil == "audacieux" else 0
    c = lambda v: max(1, min(5, v))
    return {"meteo": c(meteo + bonus), "terrain": c(terrain), "eau": c(eau),
            "logistique": c(logistique), "sante": c(sante + bonus)}


def _ft(v):
    return f"{int(v):,}".replace(",", "\u202f")


def _geographie(A, stops, avion, ctr):
    """Massifs franchis, zones interdites à contourner, désert, douanes : exigences d'équipement et alertes."""
    pts = [A] + list(stops)
    massifs, zones, alertes, exige, douanes = {}, {}, [], [], []
    desert = 0.0
    for p, q in zip(pts, pts[1:]):
        a = analyser_leg((p.lat, p.lon), (q.lat, q.lon))
        for m in a["massifs"]:
            massifs[m["id"]] = m
        for z in a["zones"]:
            zones.setdefault(z["id"], (z, p.icao, q.icao))
        desert = max(desert, a["desert_nm"])
        if douane_requise(p.pays, q.pays):
            douanes.append(q.icao)
            if not q.douane and q is not ctr.B:
                alertes.append(f"{q.icao} n'est pas un aéroport douanier : entrée dans le pays non autorisée (amende à l'arrivée).")
    pl = plafond(avion)
    for m in sorted(massifs.values(), key=lambda m: -m["plancher_ft"]):
        if m["plancher_ft"] + 500 > pl:
            alertes.append(f"{m['nom']} : franchissement vers {_ft(m['plancher_ft'])} ft, au-dessus du plafond ({_ft(pl)} ft). Contournement par les vallées obligatoire.")
        elif m["plancher_ft"] > ALTITUDE_OXYGENE_FT and not pressurise(avion):
            if "oxygene" not in exige:
                exige.append("oxygene")
            alertes.append(f"{m['nom']} : franchissement vers {_ft(m['plancher_ft'])} ft, oxygène exigé.")
        else:
            alertes.append(f"{m['nom']} : franchissement vers {_ft(m['plancher_ft'])} ft.")
    for z, de, vers in zones.values():
        alertes.append(f"Leg {de} → {vers} : contourner {z['nom']} ({z['motif']}). Pénétration = amende et sérieux en baisse.")
    if desert > geo_donnees().get("deserts_seuil_nm", 100):
        exige.append("kit_desert")
        alertes.append(f"Survol désertique d'environ {desert:.0f} NM sans interruption : kit désert exigé.")
    return {"massifs": [{"id": m["id"], "nom": m["nom"], "plancher_ft": m["plancher_ft"]} for m in massifs.values()],
            "zones": [{"id": z["id"], "nom": z["nom"], "motif": z["motif"], "de": de, "vers": vers} for z, de, vers in zones.values()],
            "desert_nm": round(desert), "exige": exige, "alertes": alertes, "douanes": douanes}


def _franchissements(points):
    """Marqueurs géographiques franchis par une suite de points."""
    out = []
    for (la1, lo1), (la2, lo2) in zip(points, points[1:]):
        if la1 * la2 < 0 and "equateur" not in out:
            out.append("equateur")
        for cercle in (66.5627, -66.5627):
            if (la1 - cercle) * (la2 - cercle) < 0 and "cercle_polaire" not in out:
                out.append("cercle_polaire")
        if abs(lo1 - lo2) > 180 and "ligne_date" not in out:
            out.append("ligne_date")
    return out


DETOUR_DOUANE_MAX = 1.3   # escale douanière de remplacement : tronçon allongé de 30 % au plus (pas de retour en arrière)


def _douanes_corrigees(db, A, B, stops, portee):
    """Entrée dans un pays par une escale non douanière : remplacée par l'aéroport douanier le plus proche du même pays,
    atteignable depuis l'escale précédente et jusqu'à la suivante. Aucun remplaçant : None (itinéraire retiré)."""
    lmax = MARGE_DIRECT * portee
    out, prev = [], A
    for i, s in enumerate(stops):
        if s is not B and douane_requise(prev.pays, s.pays) and not s.douane:
            nxt = stops[i + 1] if i + 1 < len(stops) else B
            pris = {x.icao for x in out} | {x.icao for x in stops[i + 1:]} | {A.icao}
            # pas d'aller-retour : le remplaçant doit rapprocher de la destination et ne pas trop allonger le tronçon
            direct = haversine_nm(prev.lat, prev.lon, nxt.lat, nxt.lon)
            d_prev_B = haversine_nm(prev.lat, prev.lon, B.lat, B.lon)
            cands = [a for a, _ in db.within(s.lat, s.lon, 150)
                     if a.douane and a.pays == s.pays and a.icao not in pris
                     and haversine_nm(prev.lat, prev.lon, a.lat, a.lon) <= lmax and haversine_nm(a.lat, a.lon, nxt.lat, nxt.lon) <= lmax
                     and haversine_nm(a.lat, a.lon, B.lat, B.lon) < d_prev_B
                     and haversine_nm(prev.lat, prev.lon, a.lat, a.lon) + haversine_nm(a.lat, a.lon, nxt.lat, nxt.lon) <= DETOUR_DOUANE_MAX * direct + 20]
            if not cands:
                return None
            s = min(cands, key=lambda a: haversine_nm(s.lat, s.lon, a.lat, a.lon))
        out.append(s)
        prev = s
    return out


DETOUR_LIEU = 1.3   # lieu d'un défi d'influenceur : au plus 30 % de distance en plus que la ligne droite


def detour_lieu(db, A, B, icao):
    """Rapport (A→lieu→B) / (A→B) si le terrain est utilisable comme escale du segment (pas une étape, legs ≥ minimum), sinon None."""
    h = db.get(icao)
    if h is None or icao in (A.icao, B.icao):
        return None
    D = haversine_nm(A.lat, A.lon, B.lat, B.lon)
    d1, d2 = haversine_nm(A.lat, A.lon, h.lat, h.lon), haversine_nm(h.lat, h.lon, B.lat, B.lon)
    lmin = ITINERAIRES["leg_min_nm"]
    r = (d1 + d2) / max(D, 1)
    return r if d1 >= lmin and d2 >= lmin and r <= DETOUR_LIEU else None


def generer(cat, A, B, avion, crs_segment, debut_local: datetime, seed, _corriger_douanes=True, imposees=()):
    """imposees : escales des lieux de défis (au plus 2) ; la 1re passe dans l'itinéraire Prudent, la 2e dans l'Audacieux.
    Chaque itinéraire indique dans « lieux » les escales imposées qu'il contient."""
    rng = random.Random(seed)
    portee_pleine = (sum(r["capacite_l"] for r in avion["reservoirs"]) / avion["conso_l_h"] - RESERVE_MIN / 60) * avion["vitesse_kt"]
    options, vus = [], set()
    # pays à permis long (Chine, Iran, Russie…) : pas d'escale chez eux sauf si l'étape de départ ou d'arrivée y est déjà
    longs = {code for code, info in cat.pays.items() if isinstance(info, dict) and (info.get("formalite") or {}).get("type") == "permis_long"}
    ctr = Contraintes(avion, B, longs - {A.pays, B.pays})
    imposees = [x for x in (imposees or []) if cat.aerodromes.get(x) is not None][:2]
    par_profil = dict(zip(("prudent", "audacieux"), imposees))
    for profil in ("prudent", "direct", "audacieux"):
        stops = (_sous_etapes_direct(cat.aerodromes, A, B, portee_pleine, ctr) if profil == "direct"
                 else _sous_etapes(cat.aerodromes, A, B, profil, avion, ctr))
        if profil in par_profil:
            # l'itinéraire passe par le lieu du défi : A → H puis H → B, chacun avec ses escales habituelles
            H = cat.aerodromes.get(par_profil[profil])
            via = (_sous_etapes(cat.aerodromes, A, H, profil, avion, Contraintes(avion, H, longs - {A.pays, B.pays}))
                   + _sous_etapes(cat.aerodromes, H, B, profil, avion, ctr))
            pts_v = [A] + via
            if via and via[-1] is B and max(haversine_nm(a.lat, a.lon, b.lat, b.lon) for a, b in zip(pts_v, pts_v[1:])) <= portee_pleine:
                stops = via
        if _corriger_douanes:
            stops = _douanes_corrigees(cat.aerodromes, A, B, stops, portee_pleine)
            if stops is None:
                continue   # un itinéraire proposé ne mène pas à une entrée irrégulière dans un pays
        lieux = [s.icao for s in stops[:-1] if s.icao in imposees]
        cle = tuple(s.icao for s in stops)
        if cle in vus:
            continue
        vus.add(cle)
        pts = [(A.lat, A.lon)] + [(s.lat, s.lon) for s in stops]
        legs = [haversine_nm(a[0], a[1], b[0], b[1]) for a, b in zip(pts, pts[1:])]
        dist = sum(legs)
        # Direct : départ et arrivée le même jour, quitte à dépasser le temps de service (fatigue)
        jours = 1 if profil == "direct" else jours_pour_legs(legs, avion["vitesse_kt"])
        arrivee = debut_local.date() + timedelta(days=jours - 1)
        alertes = []
        if max(legs) > portee_pleine:
            alertes.append(f"Leg de {max(legs):.0f} NM au-delà de l'autonomie pleins faits ({portee_pleine:.0f} NM) : infaisable sans réservoir de convoyage.")
        elif max(legs) > 0.8 * portee_pleine:
            alertes.append(f"Leg de {max(legs):.0f} NM proche de l'autonomie ({portee_pleine:.0f} NM pleins faits).")
        sans_fuel = [s.icao for s in stops if s.carburant is None]
        if len(sans_fuel) >= max(2, len(stops) // 2):
            alertes.append("Carburant non garanti sur plusieurs escales : prévoir large.")
        traversee = _traversee_max(cat.aerodromes, pts)
        mois = debut_local.month
        tags_saison = sorted({t for s in stops for t in saisons(s.lat, s.lon, mois)})
        exige = ["kit_maritime"] if traversee > 80 else []
        if traversee > 80:
            alertes.append(f"Traversée d'eau d'environ {traversee:.0f} NM : kit de survie maritime exigé.")
        geo = _geographie(A, stops, avion, ctr)
        exige += geo["exige"]
        alertes += geo["alertes"]
        for t in tags_saison:
            alertes.append(f"Saison défavorable : {SAISONS[t]['nom'].lower()}.")
        options.append({
            "id": profil, "nom": PROFILS[profil]["nom"], "texte": PROFILS[profil]["texte"],
            "etapes": [dict(s.public(), leg_nm=round(l, 1)) for s, l in zip(stops, legs)],
            "trace": [[round(a, 4), round(b, 4)] for a, b in pts],
            "distance_nm": round(dist, 1), "legs": len(legs), "leg_max_nm": round(max(legs), 1),
            "direct_nm": round(haversine_nm(A.lat, A.lon, B.lat, B.lon), 1),
            "types_pistes": sorted({("dur" if s.dur else "sommaire") for s in stops[:-1]}),
            "heures_vol": round(dist / avion["vitesse_kt"], 1), "jours": jours,
            "arrivee_estimee": arrivee.isoformat(),
            "carburant_estime_l": round(dist / avion["vitesse_kt"] * avion["conso_l_h"]),
            "risques": _risques(profil, stops, legs, A, tags_saison, traversee, geo),
            "traversee_nm": round(traversee), "exige": exige, "saisons": tags_saison,
            "pays": sorted({s.pays for s in stops if s.pays != "??"}),
            "marqueurs": _franchissements(pts),
            "massifs": geo["massifs"], "zones_contournees": geo["zones"], "desert_nm": geo["desert_nm"],
            "douanes": geo["douanes"],
            "alertes": alertes,
            "lieux": lieux,
            "_stops": stops,
        })

    if not options and _corriger_douanes:
        return generer(cat, A, B, avion, crs_segment, debut_local, seed, _corriger_douanes=False, imposees=imposees)   # aucun : alerte douane conservée
    for opt in options:
        del opt["_stops"]
    return options
