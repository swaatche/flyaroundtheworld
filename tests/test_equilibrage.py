"""Réglages issus de la simulation d'équilibrage : partages des stars, rendez-vous atteignables, table des pays."""
from datetime import timedelta


def test_une_star_ne_partage_pas_chaque_publication(partie):
    m, b = partie
    from app.systemes.stars import PARTAGE_DELAI_J
    s = next(x for x in m.stars_data if x.get("partage") is not False and x.get("audience"))
    st = m.c["stars"][s["id"]]
    st.update(affinite=100, abonne=True, desinteresse=False)
    m._match_domaine = lambda *a: True
    partages = 0
    for _ in range(30):
        post = {"likes": 0, "nouveaux": 0, "attrait": 1}
        partages += s["nom"] in m._stars_publication(post, None)
    assert partages == 1          # même heure de campagne : un seul partage
    assert PARTAGE_DELAI_J >= 3


def test_rendez_vous_jamais_dans_le_passe_ni_derriere_un_permis(partie):
    m, b = partie
    seg = m.c["segment"]
    auj = m.heure_locale().date().isoformat()
    # en retard sur le planning : la date prévue de l'étape est déjà passée
    m.c["planning"][seg["index"]]["date"] = (m.heure_locale().date() - timedelta(days=5)).isoformat()
    for o in seg["options"]:
        for r in m._tirer_rendezvous(seg, o):
            assert r["date"] >= auj
            for e in o["etapes"]:
                ad = m.cat.aerodromes.get(e["icao"])
                if m.etat_permis(ad.pays) in ("absent", "refuse"):
                    k = [x["icao"] for x in o["etapes"]].index(e["icao"])
                    assert [x["icao"] for x in o["etapes"]].index(r["icao"]) < k


def test_pays_de_la_route_dans_la_table(catalogue):
    """Les pays des étapes fixes ont leurs prix et formalités (pas de « Inconnu »)."""
    manquants = set()
    for lat, lon in catalogue.points_route():   # couloir de 350 NM autour de la route de référence
        manquants |= {ad.pays for ad, _ in catalogue.aerodromes.within(lat, lon, 350) if ad.pays not in catalogue.pays}
    manquants -= {"??", "AU"}   # code inconnu de la base ; Australie hors route (aérodrome isolé à la marge)
    assert not manquants, manquants


def test_terrains_russes_a_prefixe_d_une_autre_republique(catalogue):
    """Base MSFS : des terrains russes portent un préfixe ex-URSS (UA = Kazakhstan…). Leur pays suit la géographie."""
    assert catalogue.aerodromes.get("UARS").pays == "RU"      # Arsen'yev, Primorié
    assert catalogue.aerodromes.get("UKHB").pays == "RU"


def test_pas_d_escale_dans_un_pays_a_permis_long_hors_route(catalogue):
    """UHKD → UEMR (Extrême-Orient russe) : aucun itinéraire ne fait escale en Chine."""
    from datetime import datetime
    from app.itineraires import generer
    A, B = catalogue.aerodromes.get("UHKD"), catalogue.aerodromes.get("UEMR")
    opts = generer(catalogue, A, B, catalogue.avion("c400"), 1200, datetime(2027, 1, 13, 8), 1)
    assert opts and all(e["pays"] != "CN" for o in opts for e in o["etapes"])


def test_permis_d_un_pays_d_etape_jamais_refuse_sec(partie, monkeypatch):
    """Pays d'une étape fixe : un tirage de refus devient un complément de dossier (délai rallongé), une seule fois."""
    import random as rnd
    m, b = partie
    code = next(e["pays"] for e in m.c["route"]["etapes"][m.c["etape_suivante"]:] if m.formalite(e["pays"])["type"] == "permis_long")
    monkeypatch.setattr(rnd, "random", lambda: 0.0)   # tous les tirages tombent sur « refus »
    m.bu["permis"].pop(code, None)
    m.demander_permis(code, False)
    p = m.bu["permis"][code]
    d0 = p["date_obtention"]
    m._permis_echeance(code)
    assert p["etat"] == "demande" and p["complement"] and p["date_obtention"] >= m.heure_locale().date().isoformat()
    m._permis_echeance(code)
    assert p["etat"] == "obtenu"
    assert d0


def test_permis_affiche_selon_le_delai_reel_avec_echeance(partie):
    """Un permis apparaît dès que l'entrée dans le pays est à moins de « délai réel + 10 jours », avec l'échéance de la demande."""
    from datetime import date, timedelta
    from app.systemes.bureau import MARGE_PERMIS_J
    m, b = partie
    auj = m.heure_locale().date()
    proj = {p["index"]: p["date"] for p in m.projection()}
    russie = min(proj[e["index"]] for e in m.c["route"]["etapes"][m.c["etape_suivante"]:] if e["pays"] == "RU")
    jours = (date.fromisoformat(russie) - auj).days
    assert jours > 21 + MARGE_PERMIS_J and "RU" not in {x["code"] for x in m.pays_requis()}   # trop loin au départ
    # plus tard dans le tour : l'entrée en Russie est projetée dans 25 jours → le permis apparaît, avec son échéance
    decale = jours - 25
    vraie = m.projection
    m.projection = lambda *a: [dict(p, date=(date.fromisoformat(p["date"]) - timedelta(days=decale)).isoformat()) for p in vraie(*a)]
    p = next(x for x in m.pays_requis() if x["code"] == "RU")
    assert p["urgence"] in ("ok", "bientot") and p["echeance"] < p["entree"]
    # sérieux bas : délai ×1,5, l'échéance avance
    m.c["jauges"]["serieux"] = 10
    p2 = next(x for x in m.pays_requis() if x["code"] == "RU")
    assert p2["delai_reel_j"] > p["delai_reel_j"] and p2["echeance"] < p["echeance"]


def test_permis_d_un_pays_de_l_itineraire_engage_jamais_refuse_sec(partie, monkeypatch):
    """Itinéraire engagé (définitif) : ses pays sont impossibles à éviter, donc complément de dossier plutôt que refus."""
    import random as rnd
    m, b = partie
    m.option_choisie()["etapes"][0]["pays"] = "XX"
    m.cat.pays["XX"] = {"nom": "Testland", "formalite": {"type": "permis", "cout": 100, "delai_j": 4, "refus": 1.0}}
    monkeypatch.setattr(rnd, "random", lambda: 0.0)
    m.demander_permis("XX", False)
    m._permis_echeance("XX")
    assert m.bu["permis"]["XX"]["etat"] == "demande" and m.bu["permis"]["XX"]["complement"]


def test_etape_fixe_toujours_ravitaillee_quel_que_soit_le_carburant(partie):
    m, b = partie
    icao = m.c["route"]["etapes"][1]["icao"]
    ad = m.cat.aerodromes.get(icao)
    ancien = ad.carburant
    try:
        object.__setattr__(ad, "carburant", {"JETA"}) if hasattr(ad, "__dataclass_fields__") else setattr(ad, "carburant", {"JETA"})
        assert m.carburant_dispo(icao)["dispo"]
    finally:
        object.__setattr__(ad, "carburant", ancien) if hasattr(ad, "__dataclass_fields__") else setattr(ad, "carburant", ancien)
