"""Ravitaillement : carburant annoncé à l'avance, convoi de secours, nuit dans l'avion."""
import pytest


def _terrain(m, condition, autour=None, rayon=200):
    lat, lon = autour or (m.c["position"]["lat"], m.c["position"]["lon"])
    return next(ad for ad, d in m.cat.aerodromes.within(lat, lon, rayon) if condition(ad))


def _poser(m, ad, liquide=True):
    m.c["position"] = {"icao": ad.icao, "lat": ad.lat, "lon": ad.lon}
    if liquide:   # liquide en poche dans la devise du pays (villages, terrains sans carte)
        d = m.devise_pays(ad.pays)
        m.c.setdefault("liquide", {})[d] = 10000 / m.taux(d)


def test_disponibilite_stable_et_annoncee(partie):
    m, b = partie
    vue = m.instantane()["campagne"]["carburant_escales"]
    o = m.option_choisie()
    assert all(e["icao"] in vue for e in o["etapes"])
    for icao, d in vue.items():
        d = {k: v for k, v in d.items() if k != "liquide"}   # liquide à prévoir : ajouté pour l'affichage
        assert m.carburant_dispo(icao) == d     # même réponse à chaque appel pendant le segment
        assert set(d) == {"dispo", "raison", "connu"}


def test_terrain_equipe_presque_toujours_ravitaille(partie):
    m, b = partie
    type_c = m.avion()["carburant"]
    equipes = [ad for ad, d in m.cat.aerodromes.within(51, 4, 400) if ad.carburant and type_c in ad.carburant][:300]
    dispo = sum(m.carburant_dispo(ad.icao)["dispo"] for ad in equipes)
    assert dispo / len(equipes) > 0.9


def test_terrain_inconnu_parfois_sans_carburant(partie):
    m, b = partie
    inconnus = [ad for ad, d in m.cat.aerodromes.within(51, 4, 400) if ad.carburant is None][:300]
    taux = sum(m.carburant_dispo(ad.icao)["dispo"] for ad in inconnus) / len(inconnus)
    assert 0.3 < taux < 0.85


def test_plein_refuse_sans_carburant_puis_convoi(partie, monkeypatch):
    m, b = partie
    ad = _terrain(m, lambda a: a.carburant is None and not m.carburant_dispo(a.icao)["dispo"])
    _poser(m, ad)
    m.c["carburant_l"] = {k: 5.0 for k in m.c["carburant_l"]}
    with pytest.raises(Exception, match="convoi"):
        m.acheter_carburant(200)
    d = m.devis_convoi()
    assert d and d["possible"] and 1 <= d["jours"] <= 3 and d["cout"] > 0
    jour0, treso0 = m.heure_locale().date(), m.c["tresorerie"]
    m.affreter_convoi()
    cap = sum(r["capacite_l"] for r in m.avion()["reservoirs"])
    assert abs(m.carburant_total() - cap) < 0.1
    assert (m.heure_locale().date() - jour0).days >= d["jours"]
    assert m.c["tresorerie"] <= treso0 - d["cout"] + 0.01


def test_pas_de_convoi_ou_le_carburant_est_disponible(partie):
    m, b = partie
    ad = _terrain(m, lambda a: a.carburant and m.carburant_dispo(a.icao)["dispo"])
    _poser(m, ad)
    assert m.devis_convoi() is None


def test_nuit_dans_l_avion_sans_hebergement(partie):
    m, b = partie
    ad = _terrain(m, lambda a: a.carburant is None and not a.dur)
    _poser(m, ad)
    assert not m.logement_disponible()
    assert m.standing_nuit()["nom"] == "Dans l'avion"
    m.ae["consommables"]["provisions"] = 2
    n0 = len(m.c["comptes"])
    m.se_reposer(1)
    assert m.ae["consommables"]["provisions"] == 1
    assert not any(x["libelle"].startswith("Nuit à") for x in m.c["comptes"][n0:])   # pas d'hébergement payé
    assert m.pil["alimentation"] >= 40
    v = m.instantane()["campagne"]
    assert v["logement"] is False and v["nuit_avion"]["nom"] == "Dans l'avion"


def test_nuit_dans_l_avion_sans_provisions(partie):
    m, b = partie
    ad = _terrain(m, lambda a: a.carburant is None and not a.dur)
    _poser(m, ad)
    m.ae["consommables"]["provisions"] = 0
    m.pil["alimentation"] = 60
    m.se_reposer(1)
    assert m.pil["alimentation"] < 60
    assert "ventre vide" in " ".join(j["texte"] for j in m.c["journal"][-5:]) or "faim" in " ".join(j["texte"] for j in m.c["journal"][-5:])


def test_etapes_fixes_toujours_ravitaillees(partie):
    m, b = partie
    for e in m.c["route"]["etapes"]:
        ad = m.cat.aerodromes.get(e["icao"])
        if ad and (ad.carburant is None or m.avion()["carburant"] in ad.carburant):
            assert m.carburant_dispo(e["icao"])["dispo"], e["icao"]


def test_attente_sans_hebergement_ni_provisions_affame(partie):
    """Plusieurs nuits dans l'avion sans provisions : aucune solution de repli, le pilote s'affaiblit (risque de mort assumé)."""
    m, b = partie
    ad = _terrain(m, lambda a: a.carburant is None and not a.dur)
    _poser(m, ad)
    m.ae["consommables"]["provisions"] = 0
    m.pil["alimentation"], m.pil["sante"] = 60, 80
    n0 = len(m.c["comptes"])
    m._ellipse(8, "greve", "Grève")
    assert m.pil["alimentation"] < 20 and m.pil["sante"] < 80
    assert not any(x["categorie"] == "vie" for x in m.c["comptes"][n0:])   # rien d'acheté « par magie »


def test_le_convoi_apporte_les_vivres(partie):
    m, b = partie
    ad = _terrain(m, lambda a: a.carburant is None and not a.dur and not m.carburant_dispo(a.icao)["dispo"])
    _poser(m, ad)
    m.c["carburant_l"] = {k: 5.0 for k in m.c["carburant_l"]}
    m.ae["consommables"]["provisions"] = 0
    m.pil["alimentation"] = 60
    m.affreter_convoi()
    assert m.pil["alimentation"] >= 40


# ------------------------------------------------------------------ village à distance de marche
def _terrain_village(m, cond):
    from app.systemes.ravitaillement import localites
    for icao, (nom, km) in localites().items():
        ad = m.cat.aerodromes.get(icao)
        if ad and not m.logement_disponible(ad) and cond(km):
            return ad
    raise AssertionError("aucun terrain")


def test_aller_au_village(partie):
    m, b = partie
    ad = _terrain_village(m, lambda km: 5 <= km <= 15)
    _poser(m, ad)
    m._avancer(((9 - m.heure_locale().hour) % 24) * 3600)   # 9 h locales : magasins ouverts à l'arrivée
    v = m.village_proche()
    assert v and not v["auberge"] and v["ouvert"] and abs(v["heures"] - (2 * v["km"] / 4 + 1)) < 0.01
    m.ae["consommables"]["provisions"] = 0
    m.pil["alimentation"], m.pil["fatigue"] = 10, 20
    t0, treso0 = m.horloge(), m.c["tresorerie"]
    m.aller_au_village(6)
    assert (m.horloge() - t0).total_seconds() >= v["heures"] * 3600 - 1
    assert m.ae["consommables"]["provisions"] == 6 and m.pil["alimentation"] >= 60 and m.pil["fatigue"] > 20
    assert m.c["tresorerie"] < treso0
    with pytest.raises(Exception, match="auberge"):
        m.regler_nuit_village(True)


def test_pas_de_village_pas_de_marche(partie):
    from app.systemes.ravitaillement import localites
    m, b = partie
    ad = _terrain(m, lambda a: a.carburant is None and not a.dur and a.icao not in localites(), rayon=400)
    _poser(m, ad)
    assert m.village_proche() is None
    with pytest.raises(Exception, match="village"):
        m.aller_au_village(6)


def test_auberge_du_village_ou_nuit_dans_l_avion(partie):
    m, b = partie
    ad = _terrain_village(m, lambda km: 1.0 <= km <= 3)
    _poser(m, ad)
    v = m.village_proche()
    assert v["auberge"]
    m.ae["consommables"]["provisions"] = 0
    # dans l'avion : pas de temps perdu, mais ventre vide
    m.pil["alimentation"] = 60
    m.se_reposer(1)
    h_avion = m.heure_locale().hour
    assert m.pil["alimentation"] < 60
    # à l'auberge : nuit payée, repas compris, marche aller-retour
    m.regler_nuit_village(True)
    assert m.standing_nuit()["nom"] == "Auberge du village"
    n0 = len(m.c["comptes"])
    m.se_reposer(1)
    assert any(x["libelle"].startswith("Nuit à") for x in m.c["comptes"][n0:])
    assert m.pil["alimentation"] >= 45
    assert m.ae["consommables"]["provisions"] == 0
    assert m.heure_locale().hour * 60 + m.heure_locale().minute > h_avion * 60 + 2 * v["km"] / 4 * 60 - 1


def test_village_magasins_fermes_puis_courses_au_reveil_a_l_auberge(partie):
    """Magasins fermés le soir : pas de courses. Nuit à l'auberge (standing + repos), puis courses le matin sans marche."""
    import pytest
    from app.campaign import ErreurAction
    m, b = partie
    ad = _terrain_village(m, lambda km: 1 <= km <= 3)
    _poser(m, ad)
    loc = m.heure_locale()
    m._avancer(((22 - loc.hour) % 24) * 3600)           # 22 h locales
    v = m.village_proche()
    assert not v["ouvert"] and v["auberge"]
    with pytest.raises(ErreurAction):
        m.aller_au_village(6)
    m.regler_nuit_village(True)
    m.se_reposer(1)
    v = m.village_proche()
    assert v["sur_place"] and v["ouvert"] and v["heures"] == 1.0
    m.ae["consommables"]["provisions"] = 0
    n0 = len(m.c["comptes"])
    m.aller_au_village(6)
    assert m.ae["consommables"]["provisions"] == 6
    assert any(x["libelle"].startswith("Vivres au village") for x in m.c["comptes"][n0:])
    assert not m.village_proche()["sur_place"]


def test_paiement_en_liquide(partie):
    """Terrain sans carte : paiement en liquide dans la devise du pays ; sans liquide, achat refusé et nuit dans l'avion."""
    import pytest
    from app.campaign import ErreurAction
    m, b = partie
    ad = next(a for a, _ in m.cat.aerodromes.within(52, 0, 300) if m.liquide_exige(a.icao) and a.dur and a.carburant is not None
              and m.carburant_dispo(a.icao)["dispo"])
    _poser(m, ad, liquide=False)
    m.c["liquide"] = {}
    m.c["carburant_l"] = {k: 5.0 for k in m.c["carburant_l"]}
    avant = m.carburant_total()
    with pytest.raises(ErreurAction):
        m.acheter_carburant(avant + 50)
    assert m.carburant_total() == avant                       # rien n'a changé
    d = m.devise_pays(ad.pays)
    m.c["liquide"] = {d: 1000 / m.taux(d)}
    tres = m.c["tresorerie"]
    m.acheter_carburant(avant + 50)
    assert m.carburant_total() > avant and m.c["liquide"][d] < 1000 / m.taux(d) and m.c["tresorerie"] < tres
    m.c["liquide"] = {}
    m._nuit()                                                  # sans liquide : nuit dans l'avion, rien de payé
    assert not any("Nuit à" in x["libelle"] for x in m.c["comptes"][-3:])


def test_retrait_et_change(partie):
    m, b = partie
    ad = m.aerodrome_actuel()                                  # étape fixe de départ : distributeur et change
    d = m.devise_ici()
    tres = m.c["tresorerie"]
    m.retirer_liquide(200)
    assert abs(m.c["liquide"][d] * m.taux(d) - 200) < 0.05
    assert round(tres - m.c["tresorerie"], 2) == round(200 * 0.02 + 3, 2)   # seuls les frais sortent de la trésorerie
    m.c["liquide"]["GBP"] = 100.0
    v = m.valeur_liquide_eur()
    tres = m.c["tresorerie"]
    m.changer_liquide()
    assert "GBP" not in m.c["liquide"] and m.valeur_liquide_eur() < v and m.c["tresorerie"] < tres


def test_auberge_plusieurs_nuits_une_seule_marche(partie):
    m, b = partie
    ad = _terrain_village(m, lambda km: 1 <= km <= 3)
    _poser(m, ad)
    m.regler_nuit_village(True)
    n0 = len(m.c["journal"])
    m.se_reposer(3)
    marches = [x for x in m.c["journal"][n0:] if "de marche" in x["texte"]]
    assert len(marches) == 2 and "y aller" in marches[0]["texte"] and "rentrer" in marches[1]["texte"]
