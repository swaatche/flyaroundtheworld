def test_un_leg_complet(partie):
    m, b = partie
    dest = m.prochaine_escale()["icao"]
    assert b.preparer(dest), [x for x in m.controles if not x["ok"]]
    assert m.c["phase"] == "rituel" and m.c["rituel"]["pret"]
    phase = b.voler(dest, vz_toucher=-180)
    assert phase == "sol", m.c["journal"][-5:]
    assert m.c["position"]["icao"] == dest
    assert len(m.c["legs"]) == 1
    leg = m.c["legs"][0]
    assert leg["vers"] == dest and leg["carburant_l"] > 0
    assert not leg["alertes"], leg["alertes"]
