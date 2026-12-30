"""Météo jouée : lecture des METAR, no-go justifié, déroutement justifié, remise de gaz."""
from app import meteo as met
from app.geo import haversine_nm


METAR_IFR = {"icaoId": "EGNJ", "lat": 53.57, "lon": -0.35, "rawOb": "EGNJ 260950Z 24012KT 2000 BR OVC006 08/07 Q1012",
             "wdir": 240, "wspd": 12, "visib": 1.24, "clouds": [{"cover": "OVC", "base": 600}]}
METAR_VFR = {"icaoId": "EGNJ", "lat": 53.57, "lon": -0.35, "rawOb": "EGNJ 260950Z 24008KT 9999 FEW035 12/07 Q1018",
             "wdir": 240, "wspd": 8, "visib": "10+", "clouds": [{"cover": "FEW", "base": 3500}]}


def test_categories_de_vol():
    assert met.categorie(10, None) == "VFR"
    assert met.categorie(5, None) == "MVFR"
    assert met.categorie(10, 2500) == "MVFR"
    assert met.categorie(2, None) == "IFR"
    assert met.categorie(10, 800) == "IFR"
    assert met.categorie(0.5, None) == "LIFR"


def test_analyse_metar():
    d = met.analyser(METAR_IFR, "EGNJ")
    assert d["categorie"] == "IFR" and d["defavorable"] and d["plafond_ft"] == 600
    v = met.analyser(METAR_VFR, "EGNJ")
    assert v["categorie"] == "VFR" and not v["defavorable"] and v["visi_plus"]
    vent = met.analyser(dict(METAR_VFR, wspd=28), "EGNJ")
    assert vent["defavorable"] and "vent 28 kt" in vent["raisons"]


def test_station_la_plus_proche_si_le_terrain_n_a_pas_de_metar():
    met._cache.clear()
    appels = []

    def faux(q):
        appels.append(q)
        if q.startswith("ids="):
            return []
        return [dict(METAR_VFR, icaoId="LOIN", lat=54.4, lon=0.5), dict(METAR_IFR, icaoId="PRES", lat=53.6, lon=-0.3)]

    d = met.obtenir("XXXX", 53.6, -0.35, telecharger=faux)
    assert d["station"] == "PRES" and d["icao"] == "XXXX" and d["distance_nm"] < 5
    assert appels[0] == "ids=XXXX" and appels[1].startswith("bbox=")


def test_pas_d_internet():
    met._cache.clear()

    def panne(q):
        raise OSError("hors ligne")

    assert met.obtenir("EGNJ", 53.5, -0.3, telecharger=panne) is None


def test_meteo_simulee_stable():
    a = met.simulee("EGNJ", 53.5, -0.3, "2026-10-26-0")
    b = met.simulee("EGNJ", 53.5, -0.3, "2026-10-26-0")
    assert a == {**b, "obtenu": a["obtenu"]} and a["source"] == "simulee"


# ------------------------------------------------------------------ dans le jeu
def _defavorable(icao):
    return dict(met.analyser(METAR_IFR, icao), icao=icao)


def test_nogo_meteo_decale_au_lendemain(partie):
    m, b = partie
    dest = m.prochaine_escale()["icao"]
    assert m.etat_nogo()["possible"] is False
    m.enregistrer_meteo(dest, _defavorable(dest))
    e = m.etat_nogo()
    assert e["possible"] and e["icao"] == dest and e["role"] == "destination"
    jour0 = m.heure_locale().date()
    subi0 = m.c["segment"].get("retard_subi_j", 0)
    m.nogo_meteo()
    assert m.heure_locale().date() > jour0
    assert m.c["segment"]["retard_subi_j"] == subi0 + 1
    assert m.nogo_du_jour()
    m.c["nogo"]["consomme"] = True          # un leg clôturé après le no-go : plus de météo libre pour le suivant
    assert not m.nogo_du_jour()
    m.c["nogo"].pop("consomme")
    # le lendemain, la préparation accepte une météo réglée à la main
    assert b.preparer(dest)
    ctrl = next(x for x in m.controles if x["id"] == "meteo")
    assert "à la main" in ctrl["libelle"]


def test_nogo_refuse_par_beau_temps(partie):
    import pytest
    m, b = partie
    dest = m.prochaine_escale()["icao"]
    m.enregistrer_meteo(dest, met.analyser(METAR_VFR, dest))
    with pytest.raises(Exception):
        m.nogo_meteo()


def test_deroutement_justifie_par_la_meteo(partie):
    m, b = partie
    pe = m.prochaine_escale()
    dans = {e["icao"] for e in m.option_choisie()["etapes"]}
    ailleurs = next(ad for ad, d in m.cat.aerodromes.within(pe["lat"], pe["lon"], 40)
                    if ad.icao not in dans and ad.icao != pe["icao"] and ad.icao != m.c["position"]["icao"])
    assert b.preparer(pe["icao"])
    from test_regressions import espion_serieux
    trace = espion_serieux(m)
    # la météo de destination se dégrade en route : déroutement
    b.voler(ailleurs.icao, pendant=lambda banc, reste: m.meteo_recente(pe["icao"]) or m.enregistrer_meteo(pe["icao"], _defavorable(pe["icao"])))
    assert m.c["legs"][-1]["deroute"]
    j = " | ".join(x["texte"] for x in m.c["journal"][-20:])
    assert "justifiée par la météo" in j
    assert not [t for t in trace if t[1] == "_cloturer" and t[0] < 0]


def test_remise_de_gaz_recompensee(partie):
    m, b = partie
    dest = m.prochaine_escale()["icao"]
    ad = m.cat.aerodromes.get(dest)
    assert b.preparer(dest)
    from test_regressions import espion_serieux
    trace = espion_serieux(m)
    etat = {"fait": False}

    def remise(banc, reste):
        if not etat["fait"] and reste < 1.5 and banc.m.c["leg"]["secondes_air"] > 200:
            etat["fait"] = True
            s = banc.sim
            s.lat, s.lon = ad.lat + 0.005, ad.lon
            s.alt_ft, s.vz_fpm = 150.0, -400.0
            banc.tick(2)
            s.alt_ft, s.vz_fpm = 750.0, 700.0
            banc.tick(2)

    b.voler(dest, pendant=remise, pas_s=10)
    assert etat["fait"]
    j = " | ".join(x["texte"] for x in m.c["journal"][-30:])
    assert f"Remise de gaz à {dest}" in j
    assert [t[0] for t in trace if t[1] == "_remise_de_gaz"] == [1]


# ------------------------------------------------------------------ vol IFR et TAF
def test_taf_conditions_prevues_a_l_arrivee():
    taf = {"icaoId": "EGNJ", "rawTAF": "TAF EGNJ", "fcsts": [
        {"timeFrom": 0, "timeTo": 100, "visib": "6+", "clouds": [{"cover": "SCT", "base": 3000}]},
        {"timeFrom": 50, "timeTo": 100, "fcstChange": "TEMPO", "visib": 2, "clouds": [{"cover": "BKN", "base": 800}]},
        {"timeFrom": 100, "timeTo": 200, "fcstChange": "FM", "visib": 1.5, "clouds": [{"cover": "OVC", "base": 400}]}]}
    assert met.analyser_taf(taf, 10)["categorie"] == "VFR" and not met.analyser_taf(taf, 10)["tempo"]
    t = met.analyser_taf(taf, 60)
    assert t["categorie"] == "VFR" and t["tempo"] == "IFR" and t["tempo_imc"]
    assert met.analyser_taf(taf, 150)["imc"]


def _imc(icao, taf_seul=False):
    d = dict(met.analyser(METAR_VFR if taf_seul else METAR_IFR, icao), icao=icao)
    if taf_seul:
        d["taf"] = {"categorie": "IFR", "imc": True, "tempo": None, "tempo_imc": False}
    return d


def test_vol_ifr_seulement_vers_une_piste_equipee(partie):
    m, b = partie
    dest = m.prochaine_escale()["icao"]
    ok, lib, det, bloq = m.controle_ifr(dest)
    assert ok                                                   # pas de donnée : pas de blocage
    m.enregistrer_meteo(dest, _imc(dest))
    equipe = m.approche_ifr(dest) is not None
    ok, lib, det, bloq = m.controle_ifr(dest)
    assert ok == equipe and bloq
    # forcer les deux cas
    from app.systemes import meteo_jeu
    meteo_jeu.approches()[dest] = [2, 1]
    assert m.controle_ifr(dest)[0] and "IFR" in m.controle_ifr(dest)[1]
    meteo_jeu.approches().pop(dest)
    ok, lib, det, bloq = m.controle_ifr(dest)
    assert not ok and bloq and "no-go" in det
    meteo_jeu._approches = None


def test_taf_imc_a_l_arrivee_compte_aussi(partie):
    from app.systemes import meteo_jeu
    m, b = partie
    dest = m.prochaine_escale()["icao"]
    meteo_jeu.approches().pop(dest, None)
    m.enregistrer_meteo(dest, _imc(dest, taf_seul=True))       # METAR VFR, mais IFR prévu à l'arrivée
    assert not m.controle_ifr(dest)[0]
    assert m.etat_nogo()["possible"] and any("TAF" in r for r in m.etat_nogo()["raisons"])
    meteo_jeu._approches = None                                  # rechargement propre pour les autres tests


def test_apres_nogo_la_meteo_manuelle_debloque(partie):
    from app.systemes import meteo_jeu
    m, b = partie
    dest = m.prochaine_escale()["icao"]
    meteo_jeu.approches().pop(dest, None)
    m.enregistrer_meteo(dest, _imc(dest))
    m.nogo_meteo()
    assert m.controle_ifr(dest)[0]
    meteo_jeu._approches = None
