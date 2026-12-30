"""Régressions des derniers correctifs : chaque test rejoue un scénario avec le banc d'essai."""
from datetime import timedelta

from app.data import LITRES_PAR_GALLON


def _journal(m, n=30):
    return " | ".join(j["texte"] for j in m.c["journal"][-n:])


def espion_serieux(m):
    """Enregistre chaque variation de sérieux avec la fonction qui l'a provoquée (le jeu a aussi des effets aléatoires)."""
    import inspect
    trace = []
    orig = m._jauge

    def jauge(nom, d):
        if nom == "serieux":
            trace.append((d, inspect.stack()[1].function))
        return orig(nom, d)

    m._jauge = jauge
    return trace


# ------------------------------------------------------------------ carburant
def test_ajout_de_carburant_en_vol_bloque_sans_sanction(partie):
    m, b = partie
    dest = m.prochaine_escale()["icao"]
    assert b.preparer(dest)
    trace = espion_serieux(m)
    etat = {"fait": False}

    def tricher(banc, reste):
        if not etat["fait"] and banc.m.c["phase"] == "vol" and banc.m.c["leg"]["secondes_sim"] > 120:
            etat["fait"] = True
            for s in banc.sim.tanks:
                banc.sim.tanks[s] += 10 / LITRES_PAR_GALLON
            avant = banc.sim.litres()
            banc.tick(14)                      # hausse maintenue : l'appli doit restaurer
            assert banc.sim.litres() < avant - 15, "réservoirs non ramenés au niveau précédent"

    b.voler(dest, pendant=tricher)
    assert etat["fait"]
    assert "Ajout de carburant hors appli bloqué" in _journal(m, 60)
    assert not m.c["legs"][-1]["alertes"]
    assert not [t for t in trace if t[1] in ("_obj_triche", "_verrou_carburant")]


def test_pas_de_fausse_alerte_quand_le_reglage_arrive_en_retard(partie):
    """Cause de la fausse alerte : la lecture de référence prise avant que le dernier réglage soit appliqué."""
    m, b = partie
    dest = m.prochaine_escale()["icao"]
    assert b.preparer(dest)
    voulu = dict(b.sim.tanks)
    for s in b.sim.tanks:                     # le sim relit encore l'ancienne valeur au démarrage
        b.sim.tanks[s] -= 3
    b.sim.moteur = True
    b.tick(3)
    assert m.c["phase"] == "vol"
    b.sim.tanks.update(voulu)                  # puis le réglage arrive
    b.tick(20)
    assert "bloqué" not in _journal(m)
    assert not m.c["leg"]["alertes"]


# ------------------------------------------------------------------ heure du sim modifiée en vol
def test_heure_modifiee_puis_retablie_sans_sanction(partie):
    m, b = partie
    dest = m.prochaine_escale()["icao"]
    assert b.preparer(dest)
    trace = espion_serieux(m)
    etat = {"n": 0}

    def changer_heure(banc, reste):
        etat["n"] += 1
        if etat["n"] == 3:
            banc.sim.zulu += timedelta(hours=3)
        if etat["n"] == 5:                      # 60 s plus tard : remise à l'heure
            banc.sim.zulu -= timedelta(hours=3)

    b.voler(dest, pendant=changer_heure)
    assert "Heure du simulateur rétablie" in _journal(m, 80)
    assert not any(a["code"] == "heure" for a in m.c["legs"][-1]["alertes"])
    assert not [t for t in trace if t[1] == "_verifier_heure_sim"]


def test_heure_non_retablie_sanctionnee(partie):
    m, b = partie
    dest = m.prochaine_escale()["icao"]
    assert b.preparer(dest)
    trace = espion_serieux(m)
    etat = {"n": 0}

    def changer_heure(banc, reste):
        etat["n"] += 1
        if etat["n"] == 3:
            banc.sim.zulu += timedelta(hours=3)

    b.voler(dest, pendant=changer_heure)
    leg = m.c["legs"][-1]
    assert any(a["code"] == "heure" for a in leg["alertes"])
    assert [t[0] for t in trace if t[1] == "_verifier_heure_sim"] == [-5]
    assert not m.bu.get("exclusion_assurance")


# ------------------------------------------------------------------ atterrissage : valeur du sim au contact
def test_taux_de_chute_du_sim_retenu(partie):
    m, b = partie
    b.leg(vz_toucher=-219)
    att = m.c["legs"][-1]["atterrissages"][-1]
    assert att["vz_fpm"] == -219 and att["source"] == "sim"
    assert "Toucher 219 fpm" in _journal(m, 40)


# ------------------------------------------------------------------ compteur d'activité
def test_activite_remise_a_zero_chaque_jour(partie):
    m, b = partie
    m.pil["service_h"] = 11.8
    m.pil["service_jour"] = m.heure_locale().date().isoformat()
    m._avancer(24 * 3600)
    assert m.pil["service_h"] == 0.0


# ------------------------------------------------------------------ permis
def test_declaration_urgente_immediate(partie):
    m, b = partie
    code = next(k for k in ("IS", "FO", "GL") if m.formalite(k)["delai_j"] == 1)
    m.demander_permis(code, urgent=True)
    assert m.bu["permis"][code]["etat"] in ("obtenu", "refuse")


def test_declaration_normale_le_lendemain(partie):
    m, b = partie
    m.demander_permis("IS", urgent=False)
    p = m.bu["permis"]["IS"]
    assert p["etat"] == "demande"
    m._avancer(24 * 3600)
    assert m.bu["permis"]["IS"]["etat"] in ("obtenu", "refuse")


# ------------------------------------------------------------------ rendez-vous et courriers
def test_lettre_d_engagement_a_la_signature(partie):
    m, b = partie
    assert any(l["modele"] == "engagement" for l in m.c.get("courriers", []))


def test_rendez_vous_annonces_identiques_a_l_engagement(catalogue, tmp_path, horloge):
    from conftest import nouvelle_partie
    m, b = nouvelle_partie(catalogue, tmp_path / "s", horloge, itineraire=None)
    annonces = m.rdv_options()
    for oid in annonces:
        pass
    from conftest import engager
    o = engager(m, "prudent")
    confirmes = [(r["icao"], r["type"], r["date"]) for r in m.c.get("rendezvous", []) if r["segment"] == m.c["segment"]["index"]]
    assert confirmes == [(r["icao"], r["type"], r["date"]) for r in annonces[o["id"]]]
    assert m.rdv_options() == {}


def test_rendez_vous_sponsor_honore_temps_et_courrier(partie):
    m, b = partie
    pe = m.prochaine_escale()
    jour = m.heure_locale().date().isoformat()
    m.c["rendezvous"] = []   # seulement celui du test (l'itinéraire engagé peut en avoir tiré un le même jour)
    m.c["rendezvous"].append({"id": "rdv-test", "type": "sponsor", "icone": "🤝", "titre": "Soirée test", "icao": pe["icao"],
                                             "lieu": pe["nom"], "date": jour, "segment": m.c["segment"]["index"], "etape_fixe": False, "statut": "prevu"})
    t0 = m.horloge()
    n_lettres = len(m.c.get("courriers", []))
    h = m._rdv_presence(pe["icao"], jour)
    assert 2.25 <= h <= 3.75
    m._rdv_temps_passe(h, pe["icao"])
    assert (m.horloge() - t0).total_seconds() >= 2.25 * 3600
    assert len(m.c["courriers"]) == n_lettres + 1 and m.c["courriers"][-1]["modele"] == "rencontre"


# ------------------------------------------------------------------ objectif replié au leg suivant
def test_objectif_termine_replie_au_leg_suivant(partie):
    m, b = partie
    obj = m.c["segment"]["objectif"]
    obj["statut"] = "reussi"
    assert not obj.get("archive")
    dest = m.prochaine_escale()["icao"]
    assert b.preparer(dest)
    b.sim.moteur = True
    b.tick(3)
    assert m.c["segment"]["objectif"]["archive"] is True


# ------------------------------------------------------------------ tracé réel d'un segment
def test_trace_reelle_suit_les_escales_volees(partie):
    m, b = partie
    m.c["legs"] = [{"segment": 1, "de": "EBKT", "vers": "EHBU"}, {"segment": 1, "de": "EHBU", "vers": "EGNJ"}]
    t = m._trace_reelle(1, "EBKT")
    assert len(t) == 3
    ehbu, egnj = m.cat.aerodromes.get("EHBU"), m.cat.aerodromes.get("EGNJ")
    assert t[1] == [ehbu.lat, ehbu.lon] and t[2] == [egnj.lat, egnj.lon]


# ------------------------------------------------------------------ escales proposées
def test_choix_des_escales_seulement_celles_encore_prevues(partie):
    m, b = partie
    b.leg()
    vues = set(m.c["segment"]["suivi"]["visites"])
    for d in m.destinations():
        if d["restante"]:
            assert d["itineraire"] and d["icao"] not in vues


# ------------------------------------------------------------------ inspections et usure
def test_inspection_rapide_seulement_visuelle(partie):
    m, b = partie
    m.inspection(complete=False)
    assert set(m.ae["estimations"]) <= {"commandes", "freins", "hydraulique"}


def test_volets_en_survitesse_font_monter_la_vitesse_d_usure(partie):
    m, b = partie
    dest = m.prochaine_escale()["icao"]
    assert b.preparer(dest)

    def volets(banc, reste):
        banc.sim.volets_survitesse = 5 < banc.m.c["leg"]["secondes_sim"] / 60 < 15

    b.voler(dest, pendant=volets, pas_s=20)
    taux = m.c["usure_taux"]
    pic = max(p["v"]["commandes"] for p in taux)
    fin = taux[-1]["v"]["commandes"]
    assert pic > 30, pic          # ≈ 60 %/h volets sortis trop vite
    assert fin < 5, fin           # redescend une fois rentrés


def test_regime_maximal_repris_du_sim(partie):
    m, b = partie
    dest = m.prochaine_escale()["icao"]
    assert b.preparer(dest)
    b.sim.moteur = True
    b.tick(3)
    from app.sim.base import Telemetry
    t = b.sim.tel()
    t.rpm_max_sim = 2575.0
    m._limites_du_sim(t)
    assert m.avion()["rpm_max"] == 2575


# ------------------------------------------------------------------ export Altigram
def test_export_html(partie):
    m, b = partie
    from app.export_altigram import generer
    m.c["social"]["posts"].append({"id": "p1", "type": "photo", "horloge": m.c["horloge_utc"], "capture_id": None,
                                   "legende": "Bonjour <le monde>", "likes": 12})
    h = generer(m, lambda cap: "<svg/>")
    assert h.startswith("<!doctype html>") and "Bonjour &lt;le monde&gt;" in h


# ------------------------------------------------------------------ sauvegardes de secours
def test_copies_de_secours_et_restauration(partie):
    m, b = partie
    st = m.store
    b.leg()
    b.leg()
    copies = st.liste_secours()
    assert 1 <= len(copies) <= 5 and all(c["lisible"] for c in copies)
    legs_avant = len(m.c["legs"])
    plus_ancienne = copies[-1]
    st.restaurer_secours(plus_ancienne["nom"])
    m.recharger()
    assert len(m.c["legs"]) == plus_ancienne["legs"] <= legs_avant
    assert any("avant-restauration" in c["nom"] for c in st.liste_secours())


def test_cinq_copies_au_plus(partie):
    m, b = partie
    for _ in range(8):
        m.store.copie_secours()
    assert len(m.store.liste_secours()) == 5


# ------------------------------------------------------------------ terrains de déroutement
def test_deroutements_autour_de_l_avion(partie):
    m, b = partie
    r = m.deroutements()
    t = r["terrains"]
    assert t and len(t) <= 15 and r["portee_nm"] > 0
    assert [x["distance_nm"] for x in t] == sorted(x["distance_nm"] for x in t)
    assert m.c["position"]["icao"] not in {x["icao"] for x in t}            # pas le terrain où l'on est
    x = t[0]
    assert set(x) >= {"icao", "distance_nm", "cap_deg", "dur", "carburant", "ifr", "atteignable", "logement"}
    # réservoirs presque vides : la plupart deviennent hors de portée
    m.c["carburant_l"] = {k: 0.5 for k in m.c["carburant_l"]}
    assert not any(x["atteignable"] for x in m.deroutements()["terrains"])


def test_volets_hors_arc_blanc_usent_sans_delai(partie):
    """Volets sortis au-delà de la VFE de la fiche : usure des commandes dès le premier tick, même si le sim ne signale rien."""
    from types import SimpleNamespace
    m = partie[0]
    av = m.avion()
    m.c["leg"] = {"abus": []}
    tel = SimpleNamespace(au_sol=False, moteur=True, lat=50.0, lon=4.0, rpm=2000, rpm_max_sim=None, map_inhg=None, huile_temp_f=180,
                          cht_f=None, volets_index=1, ias_kt=av["vfe_kt"] + 1, volets_survitesse=False, temp_c=15)
    avant = m.ae["usure"]["commandes"]
    m._meca_tick_vol(tel, 1.0)
    assert m.ae["usure"]["commandes"] > avant
    assert any("arc blanc" in a for a in m.c["leg"]["abus"])
    m.c["leg"] = None


def test_jalon_partenaire_au_prorata():
    """Un surrégime sur 1 leg de 6 ne coûte qu'un sixième du paiement du partenaire moteur."""
    from app.sponsors import part_jalon
    p = {"categorie": "moteur", "params": {"rpm": 2550}, "paiement": 120}
    suivi = {"legs": 6, "legs_surregime": 1, "surregime": True, "touchers": [], "carburant_l": 0}
    part, detail = part_jalon(p, suivi, None)
    assert abs(part - 5 / 6) < 1e-9 and "5 / 6" in detail
    p2 = {"categorie": "avionique", "params": {"n": 3}, "paiement": 120}
    assert part_jalon(p2, dict(suivi, approches=2), None)[0] == 2 / 3


def test_tendances_pilote_en_vol(partie):
    """En vol : fatigue en hausse, alimentation en baisse (flèches), niveau 1 à 3, avec les causes."""
    m = partie[0]
    m.c["phase"] = "vol"
    m.c["leg"] = {"secondes_sim": 3600 * 3.5, "nuit": True, "meteo_difficile": True, "alt_max": 5000, "meteo_causes": ["pluie"]}
    m.ae["consommables"]["provisions"] = 0
    t = m.tendances_pilote()
    assert t["fatigue"]["sens"] == 1 and 1 <= t["fatigue"]["niveau"] <= 3
    assert t["alimentation"]["sens"] == -1 and t["alimentation"]["niveau"] == 2
    assert any("Vol de nuit" in x for x in t["fatigue"]["causes"])
    m.c["phase"], m.c["leg"] = "sol", None
    assert "fatigue" not in m.tendances_pilote()


def test_relance_serveur_en_vol_sans_alerte(partie):
    """Serveur relancé 20 min plus tard en plein vol : le temps et la distance sont repris, aucune alerte de saut."""
    from types import SimpleNamespace
    m = partie[0]
    m.c["phase"] = "vol"
    m.c["leg"] = {"reprise": True, "dernier_abs": 1000.0, "dernier_lat": 50.0, "dernier_lon": 4.0, "secondes_sim": 600.0,
                  "secondes_air": 500.0, "distance_nm": 20.0, "alertes": []}
    tel = SimpleNamespace(temps_abs_s=1000.0 + 1200, lat=50.0, lon=4.0 + 50 / 38.6, vs_kt=150, au_sol=False)   # ≈ 50 NM en 20 min
    m._reprise_vol(m.c["leg"], tel)
    leg = m.c["leg"]
    assert not leg["alertes"] and leg["secondes_sim"] == 1800 and 65 < leg["distance_nm"] < 75
    m.c["phase"], m.c["leg"] = "sol", None


def test_jauges_pilote_en_direct_meme_total(partie):
    """Fatigue et alimentation appliquées en direct pendant le vol : même total à l'arrivée qu'en une fois."""
    m = partie[0]
    m.ae["consommables"]["provisions"] = 0
    m.pil["fatigue"], m.pil["alimentation"] = 10.0, 90.0
    leg = {"nuit": False, "meteo_difficile": False, "alt_max": 4000}
    for i in range(1, 151):                       # 2 h 30 de vol, relevé toutes les minutes
        m._pilote_vol(i / 60, leg)
    vivant = (m.pil["fatigue"], m.pil["alimentation"])
    m._avatar_fin_leg(2.5, False, False, 4000, leg)
    assert (round(m.pil["fatigue"], 6), round(m.pil["alimentation"], 6)) == (round(vivant[0], 6), round(vivant[1], 6))
    m.pil["fatigue"], m.pil["alimentation"] = 10.0, 90.0
    m._avatar_fin_leg(2.5, False, False, 4000, {})    # sans suivi en direct
    assert abs(m.pil["fatigue"] - vivant[0]) < 0.05 and abs(m.pil["alimentation"] - vivant[1]) < 0.05


def test_debit_carburant_en_vol(partie, monkeypatch):
    """Débit du moment lissé sur la dernière minute : 1 L perdu en 60 s = 60 L/h."""
    from types import SimpleNamespace
    m = partie[0]
    ids = [r["id"] for r in m.avion()["reservoirs"]]
    leg = {"secondes_sim": 0.0}
    tel = SimpleNamespace(moteur=True)
    for i in range(0, 61, 2):
        leg["secondes_sim"] = float(i)
        monkeypatch.setattr(m, "_litres_sim", lambda t, i=i: {k: (100 - i / 60) / len(ids) for k in ids})
        m._debit_carburant(leg, tel, False)
    assert abs(leg["debit_l_h"] - 60) < 0.5
    assert all(abs(v - 60 / len(ids)) < 0.5 for v in leg["debit_res"].values())   # réservoirs séparés


def test_primes_de_jalon_et_heritage(partie):
    """Prime du sponsor découpée en 4 jalons (25/50/75 % et arrivée) ; tour bouclé : héritage pour le tour suivant."""
    m = partie[0]
    sp = m.c["sponsor"]
    total = sp["prime_finale"]
    j = m._jalons_prime()
    assert len(j) == 4 and abs(sum(x["montant"] for x in j) - total) <= 40
    t0 = m.c["tresorerie"]
    m._verser_jalon(j[0]["etape"], 1.0)
    assert j[0]["verse"] == j[0]["montant"] and m.c["tresorerie"] == t0 + j[0]["montant"]
    m._ajuster_jalons(0.9)                       # avenant : les primes à venir baissent, pas celle déjà versée
    assert j[0]["verse"] == j[0]["montant"] and sp["prime_finale"] == sum(x["montant"] for x in j[1:])
    m.store.archiver({"id": "x1", "pilote": "Test", "statut": "bouclée", "heritage": 12345, "heritage_utilise": False})
    assert m.heritage_disponible() == {"id": "x1", "pilote": "Test", "montant": 12345}


def test_dedouanement_sur_demande(partie):
    """Dédouanement demandé au Bureau : surtaxe payée, douaniers présents 2 h plus tard."""
    m = partie[0]
    fixes = {e["icao"] for e in m.c["route"]["etapes"]}
    ad = next(a for a in m.cat.aerodromes.by_icao.values()
              if not a.douane and a.icao not in fixes and a.pays not in ("??", m.aerodrome_actuel().pays))
    t0 = m.c["tresorerie"]
    m.demander_dedouanement(ad.icao)
    d = m.bu["dedouanements"][ad.icao]
    assert m.c["tresorerie"] < t0 and d["actif_le"] > m.horloge_actuelle().isoformat(timespec="seconds")


def test_rdv_reporte_par_nogo(partie):
    """No-go météo : le rendez-vous du jour est reporté au lendemain, sans perte de sérieux."""
    m = partie[0]
    jour = m.heure_locale().date().isoformat()
    r = {"id": "rdv-x", "type": "sponsor", "icao": "XXXX", "date": jour, "statut": "prevu", "titre": "Test", "icone": "🤝"}
    m.c.setdefault("rendezvous", []).append(r)
    s0 = m.c["jauges"]["serieux"]
    m._rdv_reporter_meteo()
    assert r["statut"] == "prevu" and r["date"] > jour and m.c["jauges"]["serieux"] == s0


def test_heure_depart_minute_et_tolerance(partie):
    """Départ : écart mesuré à la minute (passage de minuit compris) ; une heure d'écart tolérée."""
    from types import SimpleNamespace
    m = partie[0]
    h = m.horloge()
    base = h.hour * 3600 + h.minute * 60
    for decal, attendu in ((45, True), (-59, True), (75, False)):
        tel = SimpleNamespace(zulu_s=(base + decal * 60) % 86400, zulu_mois=h.month)
        e, mois = m._ecart_heure_depart(tel)
        assert e == decal and mois and (abs(e) <= 60) == attendu


def test_tolerances_defis(partie):
    """Tolérances des défis : palier tenu malgré un écart bref, toucher à 320 fpm accepté pour un seuil de 300."""
    from app.config import TOLERANCES
    m = partie[0]
    alts = [[t, 4000 if t != 30 else 4400, False] for t in range(0, 125, 5)]   # un relevé hors palier à t = 30 s
    assert m._tenue(alts, lambda a: abs(a - 4000) <= 200, 90, TOLERANCES["palier_trou_s"])
    assert not m._tenue(alts, lambda a: abs(a - 4000) <= 200, 90, 0)
    assert 320 <= 300 * TOLERANCES["fpm"] < 340


def test_pause_sim_detectee():
    from types import SimpleNamespace
    from app.campaign import MoteurCampagne
    m = MoteurCampagne.__new__(MoteurCampagne)
    leg = {}
    t = lambda **k: SimpleNamespace(**{"pause": False, "au_sol": False, "vs_kt": 120.0, "temps_abs_s": 100.0, "lat": 45.0, "lon": 5.0, **k})
    assert not m._en_pause(leg, t())
    assert not m._en_pause(leg, t(temps_abs_s=101, lat=45.01))            # avance : en vol
    assert not m._en_pause(leg, t(temps_abs_s=102, lat=45.01))            # figé depuis 1 s : pas encore
    assert m._en_pause(leg, t(temps_abs_s=104.5, lat=45.01)) and leg["pause"]   # figé 3,5 s (vitesse lue non nulle)
    leg["pause_debut"] -= 120                                             # pause de 2 min : recalage de l'heure à la reprise
    assert not m._en_pause(leg, t(temps_abs_s=105, lat=45.02)) and m._recalage_heure == "pause"
    assert m._en_pause(leg, t(temps_abs_s=106, lat=45.02, pause=True))    # pause signalée par le sim
    assert not m._en_pause(leg, t(temps_abs_s=107, lat=45.03, pause=True))   # mais l'avion avance : ignorée


def test_imprevu_retard(partie):
    m, _ = partie
    h0 = m.horloge()
    ad = m.aerodrome_actuel()
    from app.systemes.imprevus import LOGISTIQUE, TERRITOIRE
    assert m._appliquer_imprevu(LOGISTIQUE[0], ad, ad.pays) is False
    assert (m.horloge() - h0).total_seconds() >= 3600
    assert not m.c.get("evenements") or all(e["id"] != "citerne" for e in m.c["evenements"])   # absent du calendrier
    j0 = m.heure_locale().date()
    assert m._appliquer_imprevu(TERRITOIRE[2], ad, ad.pays) is True
    assert m.heure_locale().date() > j0
    assert len(m.c["imprevus"]) == 2


def test_controle_passeport(partie):
    from types import SimpleNamespace
    m, _ = partie
    ad = next((a for a in m.cat.aerodromes.by_icao.values() if a.pays == "GB"), None)
    if ad is None:
        import pytest
        pytest.skip("pas d aérodrome britannique")
    leg = {"de": m.c["position"]["icao"]}
    m._controle_frontiere(leg, ad)
    cp = m.c["controle_passeport"]
    assert cp and cp["code"] == "GB" and not cp["infraction"]
    import pytest
    from app.campaign import ErreurAction
    with pytest.raises(ErreurAction):
        m.demarrer_rituel()
    tres = m.c["tresorerie"]
    m.pause(2)                                   # du temps passe sans présenter : infraction
    assert m.c["controle_passeport"]["infraction"]
    c = m.presenter_passeport()
    assert c["amende"] > 0 and m.c["tresorerie"] < tres
    assert m.c["controle_passeport"] is None and m.c["cachets"][-1]["code"] == "GB"


def test_equipement_pendant_la_preparation_pas_moteur_lance(partie):
    """Achat et revente d'équipement : possibles pendant la préparation du leg, refusés dès que le moteur tourne."""
    import pytest
    from app.campaign import ErreurAction
    m, b = partie
    b.preparer()
    assert m.c["phase"] == "rituel"
    assert m.vue_mecanique()["achat_possible"]            # étape fixe de départ, moteur coupé
    m.acheter_equipement("provisions")
    assert m.ae["consommables"].get("provisions", 0) > 0
    achetable = next(e for e, d in m.equipements.items() if "consommable" not in d and not d.get("condition") and e not in m.ae["equipement"])
    m.acheter_equipement(achetable)
    m.vendre_equipement(achetable)
    b.sim.moteur = True
    b.tick()
    assert not m.vue_mecanique()["equipement_modifiable"]
    with pytest.raises(ErreurAction):
        m.acheter_equipement("provisions")
    with pytest.raises(ErreurAction):
        m.vendre_equipement(achetable)



def test_symptomes_avant_panne(partie, monkeypatch):
    """Un défaut qui couve : symptômes, puis panne à l'échéance ; posé avant : panne évitée, défaut à réparer."""
    from types import SimpleNamespace
    import app.systemes.symptomes as sy
    m, _ = partie
    m.c["leg"] = {"numero": 1, "panne": False, "secondes_sim": 0}
    tel = SimpleNamespace(au_sol=False, huile_temp_f=180, cht_f=350, rpm=2400, rpm_max_sim=2700, lat=50.0, lon=3.0)
    monkeypatch.setattr(sy.random, "random", lambda: 0.1)          # < P_PREAVIS : la panne s'annonce
    assert m._amorcer_panne("moteur", tel) == []
    cv = m.c["leg"]["couve"]
    assert cv and cv["sys"] == "moteur" and not m.ae["pannes"]
    # conduite douce (régime réduit) : l'échéance recule moins vite
    lent = SimpleNamespace(**{**vars(tel), "rpm": 1900})
    assert m._rythme_couve("moteur", lent) < 1 < m._rythme_couve("moteur", SimpleNamespace(**{**vars(tel), "rpm": 2650}))
    m._suivre_symptomes(tel, cv["total_s"] * 0.7)
    assert m.c["leg"]["couve"]["fort"]
    m._suivre_symptomes(tel, cv["total_s"])                          # échéance atteinte en vol : panne
    assert m.c["leg"]["couve"] is None and any(p["systeme"] == "moteur" for p in m.ae["pannes"])
    # autre leg : posé avant l'échéance, dérouté
    m.ae["pannes"].clear()
    m.c["leg"] = {"numero": 2, "panne": False, "secondes_sim": 0}
    m._amorcer_panne("electrique", tel)
    ser = m.c["jauges"]["serieux"]
    assert m._symptomes_arrivee(m.c["leg"], deroute=True) is True
    assert "electrique" in m.ae["defauts"] and m.c["jauges"]["serieux"] > ser
    m._defaut_repare("electrique")
    assert "electrique" not in m.ae["defauts"]


def test_entretien_ne_fait_jamais_remonter_l_usure(partie):
    import pytest
    from app.campaign import ErreurAction
    m, _ = partie                                        # étape fixe de départ : atelier complet
    m.ae["usure"]["commandes"] = 9.0
    tres = m.c["tresorerie"]
    with pytest.raises(ErreurAction):
        m.remise_en_etat("commandes")                    # sous le seuil : rien à faire, rien facturé
    assert m.ae["usure"]["commandes"] == 9.0 and m.c["tresorerie"] == tres
    assert m.devis_entretien("commandes")["inutile"]     # usure désormais connue : « rien à faire »
    m.ae["usure"]["commandes"] = 40.0
    m.ae["estimations"].pop("commandes", None)
    m.remise_en_etat("commandes")
    assert m.ae["usure"]["commandes"] == 15.0 and m.c["tresorerie"] < tres


def test_clignotement_au_sol_pas_un_atterrissage(partie):
    """Roulage sur piste bosselée : l'indicateur « au sol » clignote, aucun toucher ni décollage n'est compté."""
    m, b = partie
    assert b.preparer()
    b.sim.moteur = True
    b.tick(3)
    assert m.c["phase"] == "vol"
    leg = m.c["leg"]
    for _ in range(3):
        b.sim.au_sol = False
        b.tick(1)
        b.sim.au_sol = True
        b.tick(1)
    assert leg["atterrissages"] == [] and leg["decollages"] == 0


def test_fatigue_meteo_seulement_pendant_les_conditions(partie):
    """Météo difficile 30 min sur un vol de 2 h : fatigue ×1,2 sur ces 30 min seulement, pas sur tout le leg."""
    m = partie[0]
    m.ae["consommables"]["provisions"] = 0
    base, _ = m.facteurs_fatigue(2.0, False, False, 4000)
    plein, _ = m.facteurs_fatigue(2.0, False, True, 4000)
    m.pil["fatigue"] = 10.0
    leg = {"nuit": False, "meteo_difficile": False, "alt_max": 4000, "secondes_sim": 0.0}
    for i in range(1, 121):                      # relevé toutes les minutes, météo difficile de la 10e à la 40e minute
        leg["secondes_sim"] = i * 60.0
        if 10 < i <= 40:
            leg["meteo_difficile"] = True
            m._fatigue_meteo(leg, 60.0)
        m._pilote_vol(i / 60, leg)
    gagne = m.pil["fatigue"] - 10.0
    assert base < gagne < plein
    assert abs(leg["fatigue_meteo"] - 0.2 * (m.facteurs_fatigue(40 / 60, False, False, 4000)[0] - m.facteurs_fatigue(10 / 60, False, False, 4000)[0])) < 1e-6


def _defi_lieu(m, sid, base, liste, **spec):
    st = m.c["stars"][sid]
    st["abonne"] = True
    st["defi"] = {"etape": 1, "spec": dict(base=base, lieux=liste, titre=f"Défi {sid}", **spec), "echeance": "2000-01-01",
                  "reussite": {}, "echec": {}, "propose": False}
    return st


def test_defi_lieu_sur_une_escale_jamais_une_etape(partie):
    """Défi d'influenceur à lieu : jamais l'étape fixe ; sinon l'itinéraire qui passe par le lieu porte le défi, et il attend."""
    m = partie[0]
    seg = m.c["segment"]
    st = _defi_lieu(m, "aldric", "escale_lieu", "test")
    fiche = {"nom": "Test", "accroche": "un fait avéré", "message": "Message test.", "arrivee": "Arrivée test."}
    A, B = m.cat.aerodromes.get(seg["de"]), m.cat.aerodromes.get(seg["vers"])
    m.lieux_stars = {"test": [dict(fiche, icao=seg["vers"])]}          # seule l'étape fixe : rien
    assert m._choisir_lieux(seg["index"], A, B) == []
    for o in seg["options"]:
        o.pop("objectif", None)
    m._attribuer_objectifs(seg)
    assert not any(o["objectif"].get("star") == "aldric" for o in seg["options"]) and st["defi"] is not None
    o = next(o for o in seg["options"] if len(o["etapes"]) > 1)
    esc = o["etapes"][0]["icao"]
    m.lieux_stars = {"test": [dict(fiche, icao=esc)]}
    st["defi"]["lieu"] = dict(fiche, icao=esc, seg=seg["index"])
    o["lieux"] = [esc]
    for x in seg["options"]:
        x.pop("objectif", None)
    m._attribuer_objectifs(seg)
    obj = o["objectif"]
    assert obj.get("star") == "aldric" and obj["condition"]["cible"] == esc and obj["condition"]["lieu"]["icao"] == esc


def test_defi_lieu_site_photo_obligatoire(partie):
    """Défi à site (photo) : condition d'origine tenue mais pas de photo au-dessus du site = échec à la récompense."""
    m = partie[0]
    seg = m.c["segment"]
    st = _defi_lieu(m, "lila", "photo_vol", "test", n=1)
    o = next(o for o in seg["options"] if len(o["etapes"]) > 1)
    e = o["etapes"][0]
    fiche = {"nom": "Site", "accroche": "un site", "message": "M.", "arrivee": "A.", "icao": e["icao"],
             "site": {"lat": e["lat"], "lon": e["lon"], "rayon_nm": 5}}
    st["defi"]["lieu"] = dict(fiche, seg=seg["index"])
    o["lieux"] = [e["icao"]]
    for x in seg["options"]:
        x.pop("objectif", None)
    m._attribuer_objectifs(seg)
    obj = o["objectif"]
    assert obj["condition"]["lieu"]["site"]
    obj["statut"] = "reussi"
    m._recompenser(obj, 1000)
    assert obj["statut"] == "echoue"
    obj2 = dict(obj, statut="en_cours", lieu_fait=False)
    m._lieu_atteint(obj2, post={"lat": e["lat"], "lon": e["lon"], "capture_au_sol": False})
    assert obj2["lieu_fait"]


def test_itineraire_passe_par_le_lieu(partie):
    """Un lieu de défi sur le chemin (détour faible) : l'itinéraire Prudent y fait escale."""
    from datetime import datetime
    from app.itineraires import generer, detour_lieu
    from app.geo import interpolate_gc
    m = partie[0]
    seg = m.c["segment"]
    A, B = m.cat.aerodromes.get(seg["de"]), m.cat.aerodromes.get(seg["vers"])
    la, lo = interpolate_gc(A.lat, A.lon, B.lat, B.lon, 0.5)
    proches = [ad for ad, _ in m.cat.aerodromes.within(la, lo, 40, lambda a: a.dur and a.icao not in (A.icao, B.icao))]
    if not proches:
        return
    h = proches[0].icao
    assert detour_lieu(m.cat.aerodromes, A, B, h) is not None
    opts = generer(m.cat, A, B, m.avion(), seg["crs"], datetime(2026, 6, 1, 8), 1, imposees=[h])
    p = next(o for o in opts if o["id"] == "prudent")
    assert h in p["lieux"] and h in [e["icao"] for e in p["etapes"]]


def test_serie_pneus_poursuivie_entre_segments():
    from app.sponsors import part_jalon
    p = {"categorie": "pneumatiques", "params": {"n": 4, "fpm": 250}, "debut_segment": 4}
    # 2 atterrissages doux au segment 4, un dur au segment 3 (avant le contrat : ignoré)
    suivi = {"touchers_avant": [[3, 600], [4, 80], [4, 120]], "touchers": [90, 100]}
    part, detail = part_jalon(p, suivi, None)
    assert part == 1.0 and "atteinte" in detail
    suivi = {"touchers_avant": [[4, 80], [4, 120]], "touchers": [400, 90]}
    part, detail = part_jalon(p, suivi, None)
    assert part == 0.25 and "dont" not in detail


def test_jalon_compteur_reporte_l_avance():
    from app.sponsors import part_jalon, quantite_jalon
    p = {"categorie": "huile", "params": {"h": 3}}
    suivi = {"huile_ok_s": 4.5 * 3600}
    assert part_jalon(p, suivi, None)[0] == 1.0
    tot, cible, _ = quantite_jalon(p, suivi)
    p["report"] = tot - cible
    part, detail = part_jalon(p, {"huile_ok_s": 0.5 * 3600}, None)
    assert abs(part - 2 / 3) < 1e-9 and "reporté" in detail


def test_moteur_coupe_avant_decollage_garde_la_preparation(partie):
    m, b = partie
    dest = (m.prochaine_escale() or {}).get("icao")
    assert b.preparer(dest)
    t0 = m.horloge()
    b.sim.moteur, b.sim.rpm = True, 2300.0
    b.tick(2)
    assert m.c["phase"] == "vol"
    b.sim.moteur, b.sim.rpm = False, 0.0
    b.tick(8)                                   # immobile, moteur coupé au départ
    assert m.c["phase"] == "rituel" and m.c["rituel"]["destination"] == dest
    b.tick(8)                                   # contrôles refaits : prêt à redémarrer, sans nouvelle heure de préparation
    assert m.c["rituel"]["pret"]
    assert (m.horloge() - t0).total_seconds() < 600
