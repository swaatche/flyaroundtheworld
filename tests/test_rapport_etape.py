"""Rapport d'étape fixe : bilan complet du segment, rattaché au dernier leg."""
from banc import segment_complet


def test_rapport_a_l_arrivee_de_l_etape(partie):
    m, b = partie
    i = m.c["etape_suivante"]
    assert segment_complet(b), " | ".join(j["texte"] for j in m.c["journal"][-15:])
    raps = m.c["rapports_etape"]
    assert len(raps) == 1
    r = raps[0]
    assert r["index"] == i and r["vers"] == m.c["position"]["icao"]
    assert r["dernier_leg"] == m.c["legs"][-1]["numero"]
    assert r["nb_legs"] == len([l for l in m.c["legs"] if l["segment"] == i])
    cats = {x["categorie"] for x in r["recettes"]}
    assert "Sponsor principal" in cats and "Comité" in cats
    total = round(sum(x["montant"] for x in r["recettes"]) + sum(x["montant"] for x in r["depenses"]), 2)
    assert abs(total - r["bilan_eur"]) < 0.02
    assert set(r["delta"]) == {"followers", "notoriete", "serieux"} and r["delta"]["followers"] is not None
    assert m.instantane()["campagne"]["rapports_etape"][-1]["index"] == i
