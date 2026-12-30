"""Estimations de durée, CRS, planning prévisionnel et projection."""
import math
from datetime import datetime, timedelta

from .config import ECONOMIE, ITINERAIRES, TEMPS


def jours_pour_legs(legs_nm, vitesse_kt):
    """Nombre de jours de campagne pour enchaîner ces legs (préparation 1 h + vol, service max par jour)."""
    jours, charge = 1, 0.0
    for d in legs_nm:
        h = d / vitesse_kt + TEMPS["preparation_h"] + 0.2  # roulage, montée
        if charge > 0 and charge + h > TEMPS["service_max_h"]:
            jours += 1
            charge = 0.0
        charge += h
    return jours


def legs_standard(distance_nm):
    n = max(1, round(distance_nm / ITINERAIRES["leg_cible_nm"]))
    return [distance_nm / n] * n


def estimer_segment(distance_orthodromique, avion):
    d = distance_orthodromique * ITINERAIRES["facteur_trace"]
    legs = legs_standard(d)
    return {"distance_nm": d, "legs": len(legs), "heures_vol": d / avion["vitesse_kt"],
            "jours": jours_pour_legs(legs, avion["vitesse_kt"])}


def crs(avion, pays_info):
    """Coût de Référence de Segment (§4.3), version minimale : carburant, maintenance, huile, taxes, vie."""
    heures = 500 * 1.15 / avion["vitesse_kt"]
    prix = pays_info["carburant"].get(avion["carburant"], 3.0)
    carburant = heures * avion["conso_l_h"] * prix
    maintenance = heures * avion.get("cout_horaire_maintenance", 50)
    huile = heures * avion.get("conso_huile_l_h", 0.05) * 25
    taxes = 5 * pays_info.get("taxe_atterrissage", 30)
    jours = jours_pour_legs(legs_standard(500 * 1.15), avion["vitesse_kt"])
    vie = jours * ECONOMIE["base_hebergement"] * pays_info.get("cout_vie", 1.0)
    return round(carburant + maintenance + huile + taxes + vie)


def planning_initial(etapes, avion, depart_dt):
    """Date prévue d'arrivée à chaque étape fixe (le jour de départ compte comme jour 1)."""
    out = [{"index": 0, "icao": etapes[0]["icao"], "date": depart_dt.date().isoformat()}]
    jour = depart_dt.date()
    for e in etapes[1:]:
        est = estimer_segment(e["depuis_prec_nm"], avion)
        arrivee = jour + timedelta(days=est["jours"] - 1)
        out.append({"index": e["index"], "icao": e["icao"], "date": arrivee.isoformat()})
        jour = arrivee + timedelta(days=1)
    return out


def projection(etapes, avion, index_suivante, legs_restants_nm, maintenant_local: datetime, meme_jour=False):
    """Dates projetées pour les étapes restantes, à partir de la position et de l'heure actuelles."""
    jour = maintenant_local.date()
    if maintenant_local.hour >= TEMPS["heure_limite_depart"]:
        jour += timedelta(days=1)
    out = []
    for i in range(index_suivante, len(etapes)):
        if i == index_suivante:
            legs = legs_restants_nm or [0.0]
            n = 1 if meme_jour else jours_pour_legs(legs, avion["vitesse_kt"])
        else:
            n = estimer_segment(etapes[i]["depuis_prec_nm"], avion)["jours"]
        arrivee = jour + timedelta(days=n - 1)
        out.append({"index": i, "icao": etapes[i]["icao"], "date": arrivee.isoformat()})
        jour = arrivee + timedelta(days=1)
    return out


def ecart_jours(date_a, date_b):
    """date_a - date_b en jours (ISO)."""
    return (datetime.fromisoformat(date_a) - datetime.fromisoformat(date_b)).days


def etat_retard(jours):
    if jours <= 1:
        return "ok"
    if jours <= 3:
        return "serre"
    return "compromis"
