"""Géodésie simple sur sphère, en milles nautiques."""
import math

R_NM = 3440.065


def haversine_nm(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R_NM * math.asin(min(1.0, math.sqrt(a)))


def norm_lon(lon):
    return ((lon + 180.0) % 360.0) - 180.0


def interpolate_gc(lat1, lon1, lat2, lon2, f):
    """Point à la fraction f du grand cercle (gère l'antiméridien)."""
    p1, l1, p2, l2 = map(math.radians, (lat1, lon1, lat2, lon2))
    d = 2 * math.asin(math.sqrt(
        math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin((l2 - l1) / 2) ** 2))
    if d < 1e-12:
        return lat1, lon1
    a = math.sin((1 - f) * d) / math.sin(d)
    b = math.sin(f * d) / math.sin(d)
    x = a * math.cos(p1) * math.cos(l1) + b * math.cos(p2) * math.cos(l2)
    y = a * math.cos(p1) * math.sin(l1) + b * math.cos(p2) * math.sin(l2)
    z = a * math.sin(p1) + b * math.sin(p2)
    return math.degrees(math.atan2(z, math.hypot(x, y))), math.degrees(math.atan2(y, x))


def densify(points, step_nm):
    """Liste de (lat, lon, distance cumulée) tous les ~step_nm le long des grands cercles."""
    out = [(points[0][0], points[0][1], 0.0)]
    cum = 0.0
    for (la1, lo1), (la2, lo2) in zip(points, points[1:]):
        d = haversine_nm(la1, lo1, la2, lo2)
        n = max(1, int(math.ceil(d / step_nm)))
        for i in range(1, n + 1):
            lat, lon = interpolate_gc(la1, lo1, la2, lo2, i / n)
            out.append((lat, lon, cum + d * i / n))
        cum += d
    return out


def unwrapped_lon_delta(points):
    """Somme des variations de longitude (≈ ±360 pour un tour complet)."""
    total = 0.0
    for (_, a), (_, b) in zip(points, points[1:]):
        total += norm_lon(b - a)
    return total


def solar_offset_h(lon):
    """Décalage horaire approximatif (fuseau solaire), en heures entières."""
    return max(-12, min(12, int(round(norm_lon(lon) / 15.0))))


def bearing_deg(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def destination(lat, lon, brg_deg, dist_nm):
    d = dist_nm / R_NM
    b = math.radians(brg_deg)
    p1, l1 = math.radians(lat), math.radians(lon)
    p2 = math.asin(math.sin(p1) * math.cos(d) + math.cos(p1) * math.sin(d) * math.cos(b))
    l2 = l1 + math.atan2(math.sin(b) * math.sin(d) * math.cos(p1), math.cos(d) - math.sin(p1) * math.sin(p2))
    return math.degrees(p2), norm_lon(math.degrees(l2))


def elevation_soleil(lat, lon, dt_utc):
    """Élévation approximative du soleil (degrés) — précision ~1°, suffisante pour la lumière d'une photo."""
    j = dt_utc.timetuple().tm_yday
    h = dt_utc.hour + dt_utc.minute / 60 + dt_utc.second / 3600
    g = 2 * math.pi / 365 * (j - 1 + (h - 12) / 24)
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                    - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    tst = h * 60 + eqt + 4 * lon
    ha = math.radians(tst / 4 - 180)
    phi = math.radians(lat)
    cz = math.sin(phi) * math.sin(decl) + math.cos(phi) * math.cos(decl) * math.cos(ha)
    return math.degrees(math.asin(max(-1.0, min(1.0, cz))))
