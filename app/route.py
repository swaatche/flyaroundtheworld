"""Le tour : boucle de référence, départ, étapes fixes accrochées environ tous les 500 NM."""
import re
from .config import ROUTE
from .geo import densify, haversine_nm, unwrapped_lon_delta


_CACHE_SAUT = {}


def saut_inevitable(db, a, b):
    """Plus long saut inévitable entre deux aérodromes : chemin de terrain en terrain (tout type) qui minimise
    le plus grand leg (chemin minimax), dans une ellipse autour du segment. Retourne (saut_nm, de, vers)."""
    cle = (a.icao, b.icao)
    if cle in _CACHE_SAUT:
        return _CACHE_SAUT[cle]
    import heapq
    import math
    D = haversine_nm(a.lat, a.lon, b.lat, b.lon)
    mid_lat, mid_lon = (a.lat + b.lat) / 2, a.lon + ((b.lon - a.lon + 540) % 360 - 180) / 2
    rayon = D * 0.65 + 60
    cellules = {}
    for ad, _ in db.within(mid_lat, mid_lon, rayon):
        if haversine_nm(a.lat, a.lon, ad.lat, ad.lon) + haversine_nm(ad.lat, ad.lon, b.lat, b.lon) > D * 1.3 + 60:
            continue
        k = (math.floor(ad.lat / 0.75), math.floor(ad.lon * max(0.2, math.cos(math.radians(ad.lat))) / 0.75))
        cellules.setdefault(k, ad)
    noeuds = [a] + [x for x in cellules.values() if x.icao not in (a.icao, b.icao)] + [b]
    coords = [(math.radians(n.lat), math.radians(n.lon)) for n in noeuds]

    def dist(i, j):
        (p1, l1), (p2, l2) = coords[i], coords[j]
        dl = (l2 - l1 + math.pi) % (2 * math.pi) - math.pi
        x = dl * math.cos((p1 + p2) / 2)
        return 3440.065 * math.hypot(x, p2 - p1)

    n = len(noeuds)
    best = [math.inf] * n
    prec = [-1] * n
    best[0] = 0.0
    tas = [(0.0, 0)]
    fait = [False] * n
    while tas:
        m, i = heapq.heappop(tas)
        if fait[i]:
            continue
        fait[i] = True
        if i == n - 1:
            break
        for j in range(n):
            if not fait[j]:
                c = max(m, dist(i, j))
                if c < best[j]:
                    best[j], prec[j] = c, i
                    heapq.heappush(tas, (c, j))
    j, saut = n - 1, (0.0, a.icao, b.icao)
    while prec[j] >= 0:
        d = dist(prec[j], j)
        if d > saut[0]:
            saut = (d, noeuds[prec[j]].icao, noeuds[j].icao)
        j = prec[j]
    res = (round(saut[0]), saut[1], saut[2])
    _CACHE_SAUT[cle] = res
    return res


def boucle_depuis(points, lat, lon):
    """Insère le départ là où il allonge le moins la boucle, puis la fait commencer et finir au départ."""
    n = len(points)
    best_i, best_cout = 0, None
    for i in range(n):
        a, b = points[i], points[(i + 1) % n]
        cout = (haversine_nm(a[0], a[1], lat, lon) + haversine_nm(lat, lon, b[0], b[1])
                - haversine_nm(a[0], a[1], b[0], b[1]))
        if best_cout is None or cout < best_cout:
            best_i, best_cout = i, cout
    suite = [points[(best_i + 1 + k) % n] for k in range(n)]
    # supprime un point de référence quasi confondu avec le départ
    suite = [p for p in suite if haversine_nm(p[0], p[1], lat, lon) > 30]
    return [(lat, lon)] + suite + [(lat, lon)]


def pays_du_trace(points, db, pas_nm=20.0, ecart_nm=60.0, max_par_pays=25):
    """Pays traversés par la boucle de référence, dans l'ordre, avec les aérodromes de départ possibles
    (piste en dur, à moins de ecart_nm du tracé)."""
    boucle = list(points) + [points[0]]
    dense = densify(boucle, pas_nm)
    ordre, cands = [], {}
    for lat, lon, s in dense:
        for ad, d in db.within(lat, lon, ecart_nm, lambda a: a.dur and a.pays != "??"):
            lst = cands.setdefault(ad.pays, {})
            if ad.pays not in ordre:
                ordre.append(ad.pays)
            if ad.icao not in lst or d < lst[ad.icao][1]:
                lst[ad.icao] = (ad, d, s)
    out = []
    for code in ordre:
        ads = sorted(cands[code].values(), key=lambda t: (t[0].carburant is None, t[1]))[:max_par_pays]
        ads.sort(key=lambda t: t[2])
        out.append({"code": code, "aerodromes": [dict(a.public(), ecart_nm=round(d, 1)) for a, d, _ in ads]})
    return out


def build_route(points, db, depart, boucle=None, portee_nm=None, exclus=(), tour_du_globe=True):
    """points : boucle de référence [(lat, lon)], ou boucle éditée (boucle=[[lat, lon(, 1)]...] depuis le départ).
    Un 3e élément à 1 marque une étape imposée par le joueur (aérodrome à piste en dur).
    Retourne les étapes fixes, le tracé d'étape en étape, les segments éditables et les validations."""
    if boucle:
        brut = [(float(p[0]), float(p[1]), bool(p[2]) if len(p) > 2 else False) for p in boucle[1:]]
        pts = [(depart.lat, depart.lon)] + [(a, b) for a, b, _ in brut] + [(depart.lat, depart.lon)]
        forces_v = [False] + [f for _, _, f in brut] + [False]
    else:
        pts = boucle_depuis(points, depart.lat, depart.lon)
        forces_v = [False] * len(pts)
    dense = densify(pts, ROUTE["pas_densification_nm"])
    total = dense[-1][2]
    warnings = []

    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + haversine_nm(a[0], a[1], b[0], b[1]))
    # étapes imposées : aérodrome à piste en dur le plus proche du sommet
    imposees = []
    for k, f in enumerate(forces_v):
        if f:
            ad, _ = db.nearest(pts[k][0], pts[k][1], 30, lambda a: a.dur)
            if ad:
                imposees.append((cum[k], ad, k))

    def stage(ad, s, impose=False, vertex=None):
        return {"icao": ad.icao, "nom": ad.nom, "lat": ad.lat, "lon": ad.lon, "pays": ad.pays, "le_long_nm": round(s, 1),
                "impose": impose, "sommet": vertex}

    stages = [stage(depart, 0.0)]
    s_prev = 0.0
    used = {depart.icao} | set(exclus or ())
    pas, tmin, tmax = ROUTE["pas_nm"], ROUTE["tolerance_min_nm"], ROUTE["tolerance_max_nm"]
    ecart = ROUTE["ecart_route_max_nm"]
    complet = True

    def project(ad, window):
        best = None
        for lat, lon, s in window:
            d = haversine_nm(lat, lon, ad.lat, ad.lon)
            if best is None or d < best[1]:
                best = (s, d)
        return best

    while True:
        prochaine = next((x for x in imposees if x[0] > s_prev + 1 and x[1].icao not in used), None)
        if prochaine and prochaine[0] <= s_prev + tmax:
            s_f, ad, k = prochaine
            stages.append(stage(ad, s_f, True, k))
            used.add(ad.icao)
            s_prev = s_f
            continue
        if total - s_prev <= tmax or haversine_nm(stages[-1]["lat"], stages[-1]["lon"], depart.lat, depart.lon) <= tmax and total - s_prev < 2 * tmax:
            stages.append(stage(depart, total))
            break
        limite = (prochaine[0] - 150) if prochaine else s_prev + ROUTE["segment_long_max_nm"]
        window = [p for p in dense if s_prev + 50 <= p[2] <= min(limite, s_prev + ROUTE["segment_long_max_nm"])]
        cands = {}
        for lat, lon, _ in window[::4]:
            for ad, _d in db.within(lat, lon, ecart + 10, lambda a: a.dur):
                if ad.icao not in used:
                    cands[ad.icao] = ad
        scored = []
        prec = stages[-1]
        for ad in cands.values():
            s, xt = project(ad, window)
            direct = haversine_nm(prec["lat"], prec["lon"], ad.lat, ad.lon)
            proche_arrivee = len(stages) > 2 and haversine_nm(ad.lat, ad.lon, depart.lat, depart.lon) < 200
            if xt <= ecart and direct >= ROUTE["segment_court_min_nm"] and s > s_prev and not proche_arrivee:
                scored.append((ad, s, xt, direct))
        in_tol = [c for c in scored if tmin <= c[3] <= tmax]
        if in_tol:
            ad, s, _, _ = min(in_tol, key=lambda c: abs(c[3] - pas) + 2 * c[2] + (40 if c[0].carburant is None else 0))
        else:
            before = [c for c in scored if c[3] < tmin]
            after = [c for c in scored if c[3] > tmax]
            if before:
                ad, s, _, _ = max(before, key=lambda c: c[3])
            elif after:
                ad, s, _, _ = min(after, key=lambda c: c[3])
            elif prochaine:
                s_f, ad, k = prochaine
                stages.append(stage(ad, s_f, True, k))
                used.add(ad.icao)
                s_prev = s_f
                continue
            else:
                warnings.append(f"Aucun aérodrome à piste en dur après {stages[-1]['icao']} "
                                f"(≈ {s_prev:.0f} NM) : base incomplète ou portion sans terrain.")
                complet = False
                break
        stages.append(stage(ad, s))
        used.add(ad.icao)
        s_prev = s

    for i in range(1, len(stages)):
        a, b = stages[i - 1], stages[i]
        b["depuis_prec_nm"] = round(haversine_nm(a["lat"], a["lon"], b["lat"], b["lon"]), 1)
        if b["depuis_prec_nm"] > tmax + 60:
            warnings.append(f"Étape {i} ({b['icao']}) longue : {b['depuis_prec_nm']:.0f} NM.")
    stages[0]["depuis_prec_nm"] = 0.0
    for i, st in enumerate(stages):
        st["index"] = i

    # Le tour réel va d'étape en étape
    reel = densify([(e["lat"], e["lon"]) for e in stages], 20.0)
    total_reel = reel[-1][2]
    delta = unwrapped_lon_delta([(la, lo) for la, lo, _ in reel])
    boucle_ok = abs(abs(delta) - 360.0) < 30.0

    # Segments éditables : sommets de la boucle de référence situés entre deux étapes
    segments = []
    for i in range(1, len(stages)):
        sa, sb = stages[i - 1]["le_long_nm"], stages[i]["le_long_nm"]
        k1 = next((k for k in range(1, len(cum)) if cum[k] > sa + 0.5), len(cum) - 1)
        k2 = next((k for k in range(1, len(cum)) if cum[k] >= sb - 0.5), len(cum) - 1)
        segments.append({"segment": i, "debut": k1, "fin": max(k1, k2)})

    # Plus long saut inévitable de chaque segment (les legs passent par n'importe quel terrain en chemin)
    trous = []
    stages[0]["saut_max_nm"] = 0
    for i in range(1, len(stages)):
        A = db.get(stages[i - 1]["icao"]) or depart
        Bd = db.get(stages[i]["icao"]) or depart
        saut, de, vers = saut_inevitable(db, A, Bd)
        stages[i]["saut_max_nm"], stages[i]["saut_de"], stages[i]["saut_vers"] = saut, de, vers
        if portee_nm and saut > 0.8 * portee_nm:
            trous.append({"segment": i, "longueur_nm": saut, "de": de, "vers": vers, "lat": stages[i]["lat"], "lon": stages[i]["lon"]})
    validations = []
    if tour_du_globe and not boucle_ok:   # v0.10 : un tour de continent n'a pas à faire le tour du globe
        validations.append({"niveau": "bloquant", "texte": f"Le tour doit faire le tour du globe (Δ longitude {delta:.0f}°)."})
    if not complet:
        validations.append({"niveau": "bloquant", "texte": "Le tour n'a pas pu être bouclé avec des étapes à piste en dur."})
    for t in trous:
        pct = round(100 * t["longueur_nm"] / portee_nm) if portee_nm else 0
        quoi = f"Un leg de {t['longueur_nm']} NM sans piste intermédiaire ({t['de']} → {t['vers']})"
        if t["longueur_nm"] > portee_nm:
            validations.append({"niveau": "bloquant", "texte": f"{quoi} : au-delà de ton autonomie ({portee_nm:.0f} NM).", "etape": t["segment"]})
        else:
            validations.append({"niveau": "alerte", "texte": f"{quoi} : {pct} % de ton autonomie ({portee_nm:.0f} NM), peu de marge.", "etape": t["segment"]})
    for w in warnings:   # v0.10 : les « étapes longues » ne sont plus signalées (une étape se découpe en legs) ; restent les autres avertissements
        if re.match(r"Étape \d+ \(.*\) longue", w):
            continue
        m = re.match(r"Étape (\d+)", w)
        validations.append({"niveau": "alerte", "texte": w, **({"etape": int(m.group(1))} if m else {})})

    return {
        "etapes": stages,
        "trace": [[round(la, 4), round(lo, 4)] for la, lo, _ in reel],
        "points": [[round(a, 4), round(b, 4)] + ([1] if f else []) for (a, b), f in zip(pts[:-1], forces_v[:-1])],
        "segments": segments,
        "trous": trous,
        "validations": validations,
        "valide": not any(v["niveau"] == "bloquant" for v in validations),
        "total_nm": round(total_reel, 1),
        "boucle_ok": boucle_ok,
        "complet": complet,
        "avertissements": warnings,
    }
