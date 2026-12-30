"""Météo réelle des aérodromes : METAR d'aviationweather.gov (même source que la météo live de MSFS).

La station la plus proche est retenue quand le terrain n'émet pas de METAR. En mode bouchon (ou sans Internet),
une météo simulée, stable pour un terrain et une demi-journée donnés, la remplace. Les conditions sont jugées pour
un vol VFR d'avion léger : catégorie IFR/LIFR, ou vent fort, = défavorable (no-go justifiable).
"""
import json
import logging
import math
import random
import time
import urllib.request

log = logging.getLogger("tdm.meteo")

URL = "https://aviationweather.gov/api/data/metar?format=json&{q}"
URL_TAF = "https://aviationweather.gov/api/data/taf?format=json&{q}"
CACHE_S = 15 * 60
VENT_MAX_KT, RAFALES_MAX_KT = 25, 35
_cache = {}


def _telecharger(q, timeout=4.0, url=URL):
    req = urllib.request.Request(url.format(q=q), headers={"User-Agent": "AroundTheWorld-MSFS/0.4"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        txt = r.read().decode("utf-8", "replace").strip()
    return json.loads(txt) if txt else []


def _visibilite_sm(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("+", "").strip()
    try:
        if " " in s:   # « 1 1/2 »
            a, b = s.split(" ", 1)
            n, d = b.split("/")
            return float(a) + float(n) / float(d)
        if "/" in s:
            n, d = s.split("/")
            return float(n) / float(d)
        return float(s)
    except ValueError:
        return None


def _qnh_hpa(v):
    """Calage altimétrique (champ altim de l'API, en hPa ; certaines sources le donnent en inHg)."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    if 25 < v < 35:          # inHg
        v *= 33.8639
    return round(v) if 850 < v < 1100 else None


def _plafond_ft(nuages):
    bases = [n.get("base") for n in nuages or [] if n.get("cover") in ("BKN", "OVC", "OVX") and n.get("base") is not None]
    return min(bases) if bases else None


def categorie(visi_sm, plafond_ft):
    """Catégorie de vol (FAA) d'après la visibilité (milles terrestres) et le plafond (ft)."""
    v = visi_sm if visi_sm is not None else 99
    p = plafond_ft if plafond_ft is not None else 99999
    if v < 1 or p < 500:
        return "LIFR"
    if v < 3 or p < 1000:
        return "IFR"
    if v <= 5 or p <= 3000:
        return "MVFR"
    return "VFR"


def analyser(m, icao_demande, lat=None, lon=None):
    """METAR (dict de l'API) → résumé utilisé par l'appli."""
    visi = _visibilite_sm(m.get("visib"))
    plafond = _plafond_ft(m.get("clouds"))
    cat = m.get("fltCat") or categorie(visi, plafond)
    vent, raf = m.get("wspd") or 0, m.get("wgst") or 0
    raisons = []
    if cat in ("IFR", "LIFR"):
        raisons.append(f"conditions {cat}")
    if vent >= VENT_MAX_KT:
        raisons.append(f"vent {vent} kt")
    if raf >= RAFALES_MAX_KT:
        raisons.append(f"rafales {raf} kt")
    dist = None
    if lat is not None and m.get("lat") is not None:
        dist = round(_distance_nm(lat, lon, m["lat"], m["lon"]), 1)
    return {"icao": icao_demande, "station": m.get("icaoId"), "distance_nm": dist, "brut": m.get("rawOb", ""), "categorie": cat,
            "vent_dir": m.get("wdir"), "vent_kt": vent, "rafales_kt": raf or None,
            "visibilite_km": round(visi * 1.609, 1) if visi is not None else None, "visi_plus": str(m.get("visib", "")).endswith("+"),
            "plafond_ft": plafond, "qnh_hpa": _qnh_hpa(m.get("altim")), "defavorable": bool(raisons), "raisons": raisons, "source": "metar", "obtenu": time.time()}


def _distance_nm(la1, lo1, la2, lo2):
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = p2 - p1, math.radians(lo2 - lo1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 3440.065 * 2 * math.asin(math.sqrt(a))


def simulee(icao, lat, lon, jour_demi):
    """Météo fictive, stable pour un terrain et une demi-journée (mode bouchon, ou METAR indisponible)."""
    rng = random.Random(f"{icao}|{jour_demi}")
    tirage = rng.random()
    if tirage < 0.12:
        visi_sm, plafond, vent = rng.choice([1.5, 2.5]), rng.choice([400, 700, 900]), rng.randint(5, 18)
    elif tirage < 0.2:
        visi_sm, plafond, vent = rng.choice([6, 8, 10]), rng.choice([2500, 4000]), rng.randint(26, 34)
    elif tirage < 0.35:
        visi_sm, plafond, vent = rng.choice([4, 5]), rng.choice([1500, 2500]), rng.randint(5, 18)
    else:
        visi_sm, plafond, vent = 10, rng.choice([None, 3500, 5000]), rng.randint(0, 18)
    wdir = rng.randrange(10, 361, 10)
    qnh = rng.randint(985, 1032) if tirage >= 0.35 else rng.randint(975, 1012)
    m = {"icaoId": icao, "lat": lat, "lon": lon, "visib": "10+" if visi_sm >= 10 else visi_sm, "wspd": vent, "wdir": wdir, "altim": qnh,
         "clouds": [{"cover": "BKN", "base": plafond}] if plafond else [{"cover": "FEW", "base": 3000}]}
    nuages = f"BKN{plafond // 100:03d}" if plafond else "FEW030"
    m["rawOb"] = f"{icao} (simulée) {wdir:03d}{vent:02d}KT {'9999' if visi_sm >= 10 else int(visi_sm * 1609)} {nuages} Q{qnh}"
    d = analyser(m, icao, lat, lon)
    d["source"] = "simulee"
    return d


RAYONS_SECOURS_DEG = (1.0, 2.5, 5.0)   # cercles successifs (latitude) : ≈ 60, 150, 300 NM


def _plus_proche(telecharger, lat, lon):
    """Station de secours : la plus proche, en élargissant la recherche tant que rien n'est trouvé."""
    for d in RAYONS_SECOURS_DEG:
        dl = min(180.0, d / max(0.15, math.cos(math.radians(lat))))   # même rayon en longitude aux hautes latitudes
        res = [m for m in (telecharger(f"bbox={max(-90, lat - d):.2f},{lon - dl:.2f},{min(90, lat + d):.2f},{lon + dl:.2f}") or [])
               if m.get("lat") is not None]
        if res:
            return sorted(res, key=lambda m: _distance_nm(lat, lon, m["lat"], m["lon"]))[:1]
    return []


def obtenir(icao, lat, lon, simulation=False, jour_demi="", telecharger=_telecharger):
    """METAR du terrain, ou à défaut de la station la plus proche (jusqu'à ≈ 300 NM) ; None si rien d'exploitable."""
    if simulation:
        return simulee(icao, lat, lon, jour_demi)
    cle = icao
    c = _cache.get(cle)
    if c and time.time() - c["obtenu"] < CACHE_S:
        return c
    try:
        res = telecharger(f"ids={icao}") or _plus_proche(telecharger, lat, lon)
        if not res:
            return None
        out = analyser(res[0], icao, lat, lon)
        _cache[cle] = out
        return out
    except Exception as e:   # pas d'Internet, API indisponible ou modifiée : l'appli continue sans METAR
        log.info("METAR %s indisponible : %s", icao, e)
        return None


# ------------------------------------------------------------------ prévisions (TAF) à l'heure d'arrivée
IMC = ("IFR", "LIFR")
RANG = {"VFR": 0, "MVFR": 1, "IFR": 2, "LIFR": 3}
_cache_taf = {}


def _telecharger_taf(q, timeout=4.0):
    return _telecharger(q, timeout, URL_TAF)


def _cat_periode(p):
    return categorie(_visibilite_sm(p.get("visib")), _plafond_ft(p.get("clouds")))


def analyser_taf(taf, eta):
    """TAF (dict de l'API) → conditions prévues à l'instant eta (epoch) : catégorie de la période de base (FM/BECMG
    successifs), et catégorie d'une période TEMPO ou PROB qui couvre l'heure d'arrivée (risque)."""
    base, tempo = {}, None
    for f in sorted(taf.get("fcsts") or [], key=lambda f: f.get("timeFrom") or 0):
        de, a = f.get("timeFrom") or 0, f.get("timeTo") or 0
        chg = (f.get("fcstChange") or "").upper()
        if chg in ("TEMPO", "PROB") or f.get("probability"):
            if de <= eta < a:
                c = _cat_periode(f)
                if tempo is None or RANG[c] > RANG[tempo]:
                    tempo = c                                    # le pire risque temporaire
            continue
        if de <= eta:
            if chg == "BECMG":
                base = {**base, **{k: v for k, v in f.items() if v not in (None, [], "")}}
            else:
                base = dict(f)
    if not base:
        return None
    cat = _cat_periode(base)
    return {"categorie": cat, "imc": cat in IMC, "tempo": tempo, "tempo_imc": tempo in IMC, "brut": taf.get("rawTAF", ""),
            "station": taf.get("icaoId"), "eta": eta, "vent_kt": base.get("wspd"), "vent_dir": base.get("wdir"), "rafales_kt": base.get("wgst"), "plafond_ft": _plafond_ft(base.get("clouds")),
            "visibilite_km": round(_visibilite_sm(base.get("visib")) * 1.609, 1) if _visibilite_sm(base.get("visib")) is not None else None}


def taf_simule(icao, eta, jour_demi):
    """Prévision fictive à l'heure d'arrivée (mode bouchon) : proche de la météo simulée, parfois dégradée."""
    rng = random.Random(f"taf|{icao}|{jour_demi}|{int(eta // 3600)}")
    base = simulee(icao, 0, 0, jour_demi)
    cat = base["categorie"]
    if rng.random() < 0.15:
        cat = rng.choice(["MVFR", "IFR"])
    tempo = rng.choice([None, None, None, "IFR", "MVFR"])
    return {"categorie": cat, "imc": cat in IMC, "tempo": tempo, "tempo_imc": tempo in IMC, "brut": f"TAF {icao} (simulé)",
            "station": icao, "eta": eta, "vent_kt": base["vent_kt"], "vent_dir": base.get("vent_dir"), "rafales_kt": base.get("rafales_kt"), "plafond_ft": base["plafond_ft"], "visibilite_km": base["visibilite_km"]}


def prevision(icao, eta, simulation=False, jour_demi="", telecharger=_telecharger_taf, lat=None, lon=None):
    """Conditions prévues (TAF) au terrain à l'heure d'arrivée, à défaut celles de la station la plus proche ;
    None si rien d'exploitable ou sans Internet."""
    if simulation:
        return taf_simule(icao, eta, jour_demi)
    c = _cache_taf.get(icao)
    try:
        if not c or time.time() - c[0] > 30 * 60:
            res = telecharger(f"ids={icao}") or (_plus_proche(telecharger, lat, lon) if lat is not None else [])
            c = (time.time(), res[0] if res else None)
            _cache_taf[icao] = c
        if not c[1]:
            return None
        out = analyser_taf(c[1], eta)
        if out and out["station"] != icao and lat is not None and c[1].get("lat") is not None:
            out["distance_nm"] = round(_distance_nm(lat, lon, c[1]["lat"], c[1]["lon"]), 1)
        return out
    except Exception as e:
        log.info("TAF %s indisponible : %s", icao, e)
        return None
