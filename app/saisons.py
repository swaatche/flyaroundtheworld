"""Saisons et climat le long de la route (§2.4, §3.3, §9.5) — zones approximatives."""

SAISONS = {
    "hiver_arctique": {"nom": "Hiver arctique", "couleur": "#7fb7e6", "meteo": 2, "climat": "froid"},
    "mousson": {"nom": "Mousson", "couleur": "#4fc1b5", "meteo": 2, "climat": "humide"},
    "cyclones": {"nom": "Saison des cyclones", "couleur": "#d9534f", "meteo": 2, "climat": "humide"},
    "chaleur": {"nom": "Chaleur extrême", "couleur": "#e0903c", "meteo": 1, "climat": "chaud"},
}


def saisons(lat, lon, mois):
    out = []
    if (lat > 55 and mois in (11, 12, 1, 2, 3)) or (lat < -55 and mois in (5, 6, 7, 8, 9)):
        out.append("hiver_arctique")
    if 5 < lat < 30 and 60 < lon < 110 and mois in (6, 7, 8, 9):
        out.append("mousson")
    if ((10 < lat < 35 and -100 < lon < -50 and mois in (6, 7, 8, 9, 10, 11))
            or (5 < lat < 35 and 105 < lon < 160 and mois in (7, 8, 9, 10, 11))
            or (5 < lat < 25 and 80 < lon < 100 and mois in (5, 10, 11))):
        out.append("cyclones")
    if (15 < lat < 35 and -15 < lon < 75 and mois in (5, 6, 7, 8, 9)):
        out.append("chaleur")
    return out


def environnement(lat, lon, mois):
    """Facteurs d'environnement pour l'usure : froid, sable, humidité."""
    env = set()
    if abs(lat) > 60 or "hiver_arctique" in saisons(lat, lon, mois):
        env.add("froid")
    if 15 < lat < 35 and -15 < lon < 60:
        env.add("sable")
    if abs(lat) < 23.5 or "mousson" in saisons(lat, lon, mois):
        env.add("humidite")
    return env


def risque_climatique(lat, lon, mois):
    """Probabilité de base par nuit d'un problème climatique (froid / chaleur)."""
    s = saisons(lat, lon, mois)
    r = 0.005
    if "hiver_arctique" in s:
        r += 0.05
    elif abs(lat) > 60:
        r += 0.02
    if "chaleur" in s:
        r += 0.04
    return r


def zone_lat(lat):
    a = abs(lat)
    return "polaire" if a >= 60 else "tropical" if a < 23.5 else "tempere"
