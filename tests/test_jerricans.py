"""Jerricans : carburant emporté en bidons, versé sur n'importe quel aérodrome ; seule limite, la masse."""
import pytest


def _terrain(m, condition, rayon=300):
    return next(ad for ad, d in m.cat.aerodromes.within(m.c["position"]["lat"], m.c["position"]["lon"], rayon) if condition(ad))


def _poser(m, ad):
    m.c["position"] = {"icao": ad.icao, "lat": ad.lat, "lon": ad.lon}


def test_acheter_remplir_et_masse(partie):
    m, b = partie
    t0 = m.c["tresorerie"]
    charge0 = m.chargement_attendu()["total_kg"]
    m.acheter_jerricans(4)
    j = m.jerricans()
    assert j["n"] == 4 and abs(j["litres"] - 80) < 0.1 and m.c["tresorerie"] < t0
    assert abs(m.chargement_attendu()["total_kg"] - charge0 - m.masse_jerricans_kg()) < 0.2
    assert 60 < m.masse_jerricans_kg() < 65             # 80 L d'AVGAS (≈ 58 kg) + 4 bidons


def test_verser_sur_une_piste_sans_carburant_coute_temps_et_fatigue(partie):
    m, b = partie
    m.acheter_jerricans(3)
    ad = _terrain(m, lambda a: a.carburant is None and not m.carburant_dispo(a.icao)["dispo"])
    _poser(m, ad)
    m.c["carburant_l"] = {k: 5.0 for k in m.c["carburant_l"]}
    with pytest.raises(Exception):
        m.acheter_jerricans(1)                          # pas de carburant ici pour les remplir
    tot0, h0, f0 = m.carburant_total(), m.horloge(), m.pil["fatigue"]
    m.verser_jerricans()
    assert abs(m.carburant_total() - tot0 - 60) < 0.2
    assert (m.horloge() - h0).total_seconds() >= 3 * 15 * 60
    assert m.pil["fatigue"] > f0
    assert m.jerricans()["litres"] < 0.1
    m.abandonner_jerricans_vides()
    assert m.jerricans()["n"] == 0 and m.masse_jerricans_kg() == 0


def test_verser_limite_par_la_place_dans_les_reservoirs(partie):
    m, b = partie
    m.acheter_jerricans(2)
    cap = sum(r["capacite_l"] for r in m.avion()["reservoirs"])
    m.c["carburant_l"] = {r["id"]: r["capacite_l"] for r in m.avion()["reservoirs"]}
    with pytest.raises(Exception, match="pleins"):
        m.verser_jerricans()
    k = next(iter(m.c["carburant_l"]))
    m.c["carburant_l"][k] -= 10
    m.verser_jerricans()
    assert abs(m.carburant_total() - cap) < 0.1 and abs(m.jerricans()["litres"] - 30) < 0.1
