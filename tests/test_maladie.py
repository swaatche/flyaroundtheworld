"""Maladie : le joueur choisit le traitement (repos, médecin, hôpital, évacuation, repartir malade)."""
import pytest


def _terrain(m, condition, rayon=300):
    lat, lon = m.c["position"]["lat"], m.c["position"]["lon"]
    return next(ad for ad, d in m.cat.aerodromes.within(lat, lon, rayon) if condition(ad))


def _poser(m, ad):
    m.c["position"] = {"icao": ad.icao, "lat": ad.lat, "lon": ad.lon}


def _malade(m, gravite="sérieuse", type_="infectieux"):
    m.pil["sante"] = 90
    return m.tomber_malade(type_, gravite)


def test_la_maladie_attend_un_choix_et_bloque_le_decollage(partie):
    m, b = partie
    t0 = m.horloge()
    mal = _malade(m)
    assert mal["choix"] and m.horloge() == t0            # plus d'ellipse automatique
    ok, raison = m.apte()
    assert not ok and "traitement" in raison
    ids = {o["id"]: o for o in m.options_soin()}
    assert set(ids) == {"repos", "medecin", "hopital", "evacuation", "vol"}
    assert ids["repos"]["jours"] >= ids["medecin"]["jours"] >= ids["hopital"]["jours"]
    assert ids["hopital"]["cout"] > ids["medecin"]["cout"] > 0 and ids["repos"]["cout"] == 0
    assert not ids["evacuation"]["dispo"]                # réservée aux maladies graves


def test_hopital_aux_etapes_fixes_et_terrains_equipes(partie):
    m, b = partie
    assert m.hopital_ici(m.cat.aerodromes.get(m.c["route"]["etapes"][0]["icao"]))
    herbe = _terrain(m, lambda a: not a.dur and a.carburant is None)
    assert not m.hopital_ici(herbe)
    equipe = _terrain(m, lambda a: a.dur and a.carburant is not None and a.icao not in {e["icao"] for e in m.c["route"]["etapes"]})
    assert m.hopital_ici(equipe)


def test_soigne_a_l_hopital_plus_vite_et_plus_cher(partie):
    m, b = partie
    _malade(m)
    o = next(x for x in m.options_soin() if x["id"] == "hopital")
    jour0, treso0 = m.heure_locale().date(), m.c["tresorerie"]
    m.soigner("hopital")
    assert m.pil["maladie"] is None
    assert (m.heure_locale().date() - jour0).days == o["jours"]
    assert m.c["tresorerie"] <= treso0 - o["cout"] + 0.01


def test_repos_seul_peut_aggraver(partie, monkeypatch):
    import app.systemes.maladie as mal
    m, b = partie
    _malade(m, "sérieuse")
    monkeypatch.setattr(mal.random, "random", lambda: 0.0)     # aggravation au premier jour
    m.soigner("repos")
    mm = m.pil["maladie"]
    assert mm and mm["gravite"] == "grave" and mm["choix"]     # devenue grave : nouveau choix
    m.c["tresorerie"] = 50000                                 # l'hôpital pour une maladie grave coûte cher
    assert any(o["id"] == "hopital" and o["dispo"] for o in m.options_soin())


def test_evacuation_couverte_par_l_assurance(partie):
    m, b = partie
    _poser(m, _terrain(m, lambda a: not a.dur and a.carburant is None))
    m.bu["assurance"]["sante"] = True
    _malade(m, "grave")
    o = next(x for x in m.options_soin() if x["id"] == "evacuation")
    assert o["dispo"] and o["couvert"] and o["cout"] > m.c["crs_ref"]
    assert not next(x for x in m.options_soin() if x["id"] == "vol")["dispo"]   # grave : vol interdit
    treso0 = m.c["tresorerie"]
    m.soigner("evacuation")
    assert m.pil["maladie"] is None and m.c["tresorerie"] >= treso0 - 200     # seul le logement éventuel reste payé


def test_repartir_malade(partie, monkeypatch):
    import app.systemes.maladie as mal
    m, b = partie
    monkeypatch.setitem(mal.AGGRAVATION, "vol", 0.0)       # sans aggravation : guérison à mi-vitesse
    _malade(m, "légère")
    monkeypatch.setattr(m, "_tirage_maladie", lambda: None)   # pas de nouvelle maladie la nuit de la guérison
    m.soigner("vol")
    assert m.apte()[0]
    dest = m.prochaine_escale()["icao"]
    f0, s0 = m.pil["fatigue"], m.pil["sante"]
    b.leg(dest)
    assert m.pil["sante"] < s0
    for _ in range(6):
        if not m.pil["maladie"]:
            break
        m.se_reposer(1)
    assert m.pil["maladie"] is None                      # guérit la nuit, à mi-vitesse


def test_medecin_impossible_sans_hebergement_ni_village(partie):
    from app.systemes.ravitaillement import localites
    m, b = partie
    _poser(m, _terrain(m, lambda a: not a.dur and a.carburant is None and a.icao not in localites(), rayon=400))
    _malade(m)
    med = next(x for x in m.options_soin() if x["id"] == "medecin")
    assert not med["dispo"]
    with pytest.raises(Exception):
        m.soigner("medecin")
