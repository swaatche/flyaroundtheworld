"""Changement d'avion proposé par le sponsor à l'étape fixe (avion du sponsor : ni revente ni location)."""
import pytest

from banc import segment_complet


def test_proposition_a_l_etape_fixe_avant_l_itineraire(catalogue, tmp_path, horloge):
    from conftest import nouvelle_partie
    m, b = nouvelle_partie(catalogue, tmp_path / "saves", horloge, itineraire=None)
    m.c["jauges"]["serieux"] = 60
    fl = m.flotte_sponsor()
    assert fl["ouverte"], fl["raison"]
    ids = {a["id"] for a in fl["avions"]}
    vmax = catalogue.avion("c400")["vitesse_kt"]
    assert "c400" not in ids                                   # avion actuel
    assert all(catalogue.avion(i)["vitesse_kt"] <= vmax for i in ids)


def test_conditions_serieux_et_consignes(catalogue, tmp_path, horloge):
    from conftest import nouvelle_partie
    m, b = nouvelle_partie(catalogue, tmp_path / "saves", horloge, itineraire=None)
    m.c["jauges"]["serieux"] = 40
    assert not m.flotte_sponsor()["ouverte"] and "sérieux" in m.flotte_sponsor()["raison"]
    m.c["jauges"]["serieux"] = 70
    m.c["sponsor"]["violations_derniere"] = 1
    assert "consignes" in m.flotte_sponsor()["raison"]


def test_pas_de_changement_une_fois_l_itineraire_engage(partie):
    m, b = partie
    m.c["jauges"]["serieux"] = 70
    assert not m.flotte_sponsor()["ouverte"]
    with pytest.raises(Exception):
        m.changer_avion("c172")


def test_limite_seulement_par_la_traversee_du_segment(catalogue, tmp_path, horloge):
    from conftest import nouvelle_partie
    m, b = nouvelle_partie(catalogue, tmp_path / "saves", horloge, itineraire=None)
    m.c["jauges"]["serieux"] = 70
    c172 = next(a for a in m.flotte_sponsor()["avions"] if a["id"] == "c172")
    assert c172["dispo"]                                       # segment côtier : escales tous les 100 NM
    assert any("traversée" in x for x in c172["alertes"])      # mais une longue traversée l'attend plus loin
    m.c["route"]["etapes"][m.c["etape_suivante"]]["saut_max_nm"] = 700
    c172 = next(a for a in m.flotte_sponsor()["avions"] if a["id"] == "c172")
    assert not c172["dispo"] and "traversée de 700 NM" in c172["raison"]


def test_changement_impose_si_l_avion_ne_peut_pas_faire_le_segment(catalogue, tmp_path, horloge):
    from conftest import nouvelle_partie
    m, b = nouvelle_partie(catalogue, tmp_path / "saves", horloge, avion="c172", itineraire=None)
    m.c["jauges"]["serieux"] = 10                              # même sans les conditions habituelles
    m.c["route"]["etapes"][m.c["etape_suivante"]]["saut_max_nm"] = 700
    assert m.changement_impose()
    fl = m.flotte_sponsor()
    assert fl["ouverte"] and fl["impose"]
    with pytest.raises(Exception, match="impose"):
        m.choisir_itineraire(m.c["segment"]["options"][0]["id"])
    m.changer_avion(next(a["id"] for a in fl["avions"] if a["dispo"]))
    assert not m.changement_impose()


def test_changer_puis_retrouver_son_avion(catalogue, tmp_path, horloge):
    from conftest import nouvelle_partie, engager
    m, b = nouvelle_partie(catalogue, tmp_path / "saves", horloge, itineraire=None)
    m.c["jauges"]["serieux"] = 70
    m.ae["usure"]["moteur"] = 42.0
    m.acheter_equipement("provisions")
    opts_avant = [o["distance_nm"] for o in m.c["segment"]["options"]]
    cible = next(a for a in m.flotte_sponsor()["avions"] if a["dispo"])
    m.changer_avion(cible["id"])
    assert m.c["avion_id"] == cible["id"]
    assert abs(m.carburant_total() - sum(r["capacite_l"] for r in m.avion()["reservoirs"])) < 0.1   # livré pleins faits
    assert m.ae["consommables"].get("provisions", 0) > 0                                            # suivent le pilote
    assert m.ae["usure"]["moteur"] < 20                                                             # appareil de flotte
    assert m.c["segment"]["options"] and m.c["segment"]["crs"] > 0
    assert not m.flotte_sponsor()["ouverte"]                                                        # une fois par étape
    # étape suivante : on reprend le C400, dans l'état où il a été laissé
    b.sim.titre = m.avion()["nom"]                        # le joueur charge le nouvel avion dans le sim
    b.sim.avion = m.avion()
    engager(m)
    assert segment_complet(b)
    m.c["jauges"]["serieux"] = 70
    m.c["sponsor"]["violations_derniere"] = 0
    if m.flotte_sponsor()["ouverte"]:
        m.changer_avion("c400")
        assert m.ae["usure"]["moteur"] >= 42.0
