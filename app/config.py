"""Réglages du prototype. Valeurs de premier jet, à recalibrer."""
import os
import sys
from pathlib import Path

VERSION = "0.10"
ROOT = Path(__file__).resolve().parent.parent
FIGE = getattr(sys, "frozen", False)   # lancé depuis l'exe (PyInstaller)
if FIGE:
    # exe : données et interface fournies dans le paquet ; partie et fiches avions modifiées dans %APPDATA%
    # (elles survivent aux mises à jour de l'exe)
    ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    USER_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "FlyAroundTheWorld"
else:
    USER_DIR = ROOT
DATA_DIR = ROOT / "data"
SAVE_DIR = USER_DIR / "saves"
WEB_DIR = ROOT / "web"


def avions_file() -> Path:
    """Fiches avions : l'appli les réécrit (valeurs reprises du sim, avions ajoutés). Avec l'exe, copie de travail dans
    %APPDATA%, créée à partir de celle du paquet au premier besoin."""
    if not FIGE:
        return DATA_DIR / "avions.json"
    perso = USER_DIR / "avions.json"
    if not perso.exists():
        USER_DIR.mkdir(parents=True, exist_ok=True)
        perso.write_bytes((DATA_DIR / "avions.json").read_bytes())
    return perso


def aerodromes_file() -> Path:
    """Base d'aérodromes : variable TDM_AERODROMES, sinon data/aerodromes.json, sinon l'échantillon."""
    env = os.environ.get("TDM_AERODROMES")
    if env:
        return Path(env)
    full = DATA_DIR / "aerodromes.json"
    return full if full.exists() else DATA_DIR / "aerodromes.sample.json"


# Économie minimale (en €, en attendant le CRS)
ECONOMIE = {
    "capital_depart": 3000.0,      # économies personnelles ; le sponsor verse une avance en plus
    "decouvert_max": -5000.0,        # plafond du découvert

    "frais_vol_interrompu": 300.0,
    "base_hebergement": 80.0,        # standing Économique × indice coût de la vie du pays
}

ROUTE = {
    "pas_nm": 500.0,
    "tolerance_min_nm": 400.0,
    "tolerance_max_nm": 550.0,
    "ecart_route_max_nm": 60.0,      # distance max d'une étape fixe au tracé
    "pas_densification_nm": 5.0,
    "segment_court_min_nm": 250.0,   # repli : étape plus courte que la tolérance
    "segment_long_max_nm": 1000.0,   # repli : traversée sans terrain dans la tolérance
}

RITUEL = {
    "rayon_aerodrome_nm": 2.0,
    "tolerance_carburant_l": 2.0,
}

ARRIVEE = {
    "rayon_aerodrome_nm": 3.0,
    "immobile_s": 3.0,               # au sol, moteur coupé, immobile depuis X s
    "vitesse_immobile_kt": 2.0,
}

AVATAR = {
    "fatigue_depart": 10.0,
    "fatigue_par_heure_vol": 10.0,
    "fatigue_preparation": 2.0,
    "recup_nuit": 55.0,
    "alerte": 70.0,
    "interdit": 90.0,
}

CHARGEMENT = {
    "pilote_kg": 80.0,               # masse du pilote par défaut (réglable dans l'onglet Pilote)
    "tolerance_sous_kg": 5.0,        # sous-chargé au-delà : départ bloqué
    "tolerance_sur_kg": 10.0,        # surchargé au-delà : pénalité au décollage
    "surcharge": {"serieux": -2, "usure": 1.2},
    "mtow": {"serieux": -5, "usure": 1.5},   # au-dessus de la masse maximale au décollage
}
KG_PAR_LB = 0.45359237

TEMPS = {
    "preparation_h": 1.0,
    "heure_reveil": 7,
    "nuit_min_h": 8.0,
    "heure_depart_campagne": 8,
}

TRICHE = {
    "saut_position_min_nm": 5.0,     # saut au-delà de max(ce seuil, 3 × distance attendue)
    "ajout_carburant_l": 4.0,     # hausse du total des réservoirs, maintenue ~3 s, pour parler de carburant ajouté
}

RESERVE_MIN = 45  # minutes de réserve pour le calcul de portée

# --- v0.2 ---
TEMPS["service_max_h"] = 8.0          # heures d'activité max par jour (vol + préparation)
TEMPS["heure_limite_depart"] = 15     # après cette heure locale, le planning repart le lendemain
ECONOMIE["notoriete_depart"] = 5.0
ECONOMIE["part_sponsor_crs"] = 0.5    # prime d'étape fixe = part × CRS (provisoire, en attendant le sponsor)
ITINERAIRES = {
    "leg_cible_nm": 100.0,
    "leg_min_nm": 40.0,               # aucun leg plus court (une escale collée à la précédente ou à l'arrivée ne sert à rien)
    "facteur_trace": 1.08,            # trajet réel / orthodromie pour les estimations
    "seuil_precision_fpm": 300,
    "facteurs_recompense": {"prudent": 0.30, "direct": 0.38, "audacieux": 0.45},
    "notoriete": {"prudent": 1, "direct": 2, "audacieux": 4},
}

SPONSORS = {
    "avance_crs": 1.5,
    "versement_crs": 0.7,            # simulation v0.5 (était 0,6)
    "prime_finale_crs": 5.0,
    "comite_crs": 0.12,              # simulation v0.5 (était 0,1)
    "partenaire_crs": 0.10,          # par partenaire et par segment, jalon tenu
    "partenaires_max": 3,
    "partenaire_duree_segments": 5,
    "violations_resiliation": 4,
}

SOCIAL = {
    "followers_depart": 0,
    # Likes d'une publication = abonnés qui likent + découverte (profil public : hashtags, lieux, explorer)
    "taux_petit_compte": 0.5,        # part des abonnés qui likent sur un tout petit compte (famille, proches)…
    "taux_grand_compte": 0.04,       # … qui tombe vers ~4 % pour un grand compte
    "taille_petit_compte": 50,       # nombre d'abonnés autour duquel le taux décroît
    "decouverte_base": 3,            # likes de non-abonnés même à 0 abonné
    "decouverte_racine": 2.0,        # + 2 × √abonnés (la portée publique grandit avec le compte)
    "conversion": 0.35,              # part des likes « découverte » (non-abonnés) qui deviennent abonnés
    "decote_veille": 0.7,            # photo publiée le lendemain de la prise de vue (souvenir) ; expirée ensuite
    "posts_max_par_jour": 6,        # limite dure ; la saturation (12 % par post sur 24 h) freine bien avant
    "jours_sans_post_erosion": 3,
    "erosion_par_jour": 0.02,
    "dons_par_follower_engage": 0.22,   # simulation v0.5 : à 0,3 les dons dépassaient le sponsor en fin de tour, à 0,15 trop serré
    "perte_escale_sautee": 0.015,    # part des followers perdue par escale annoncée puis sautée
    "notoriete_escale_sautee": 0.5,  # points de notoriété (bonus) perdus par escale sautée
    "fenetre_capture_s": 45,         # écart max entre la capture et un relevé de télémétrie
    "extensions": (".png", ".jpg", ".jpeg", ".bmp", ".webp"),
}

# Entretien (remise en état, révision moteur) : prix selon l'usure retirée. Forfait de main-d'œuvre + part
# proportionnelle (usure_pleine points retirés = prix de référence plein) ; majoration au-delà du seuil d'usure.
ENTRETIEN = {"forfait": 0.3, "usure_pleine": 85.0, "seuil_majoration": 70.0, "majoration": 1.25,
             # révision moteur : référence en part de la valeur de l'avion, forfait plus léger, refusée sous un seuil d'usure
             "moteur_part_valeur": 0.011, "moteur_forfait": 0.15, "moteur_usure_min": 15.0}

STANDINGS = {
    "spartiate": {"nom": "Spartiate", "cout": 0.5, "recup": 40, "moral": -3},
    "economique": {"nom": "Économique", "cout": 1.0, "recup": 55, "moral": 0},
    "confort": {"nom": "Confort", "cout": 2.2, "recup": 70, "moral": 3},
}

# Contraintes géographiques (data/geographie.json) : sanctions
GEOGRAPHIE = {
    "amende_zone_eur": 900,       # pénétration d'une zone interdite (× coût de la vie du pays survolé)
    "serieux_zone": -8,
    "amende_douane_eur": 450,     # premier atterrissage dans un pays hors aéroport douanier
    "serieux_douane": -5,
}


# Tolérances des défis techniques (clauses, jalons, objectifs). L'usure n'en a aucune.
TOLERANCES = {
    "fpm": 1.10,              # seuils de toucher : +10 % (300 fpm → 330)
    "g_lissage": 2,           # facteur de charge : pic lissé sur ~0,5 s (moyenne de 2 relevés)
    "nuit_min": 15,           # vol de nuit : 15 min de marge autour du crépuscule civil
    "approche_hors_s": 5,     # approche stabilisée : 5 s hors plage tolérées dans la dernière minute
    "palier_trou_s": 10,      # sondage / relevé de vent : écarts d'altitude de moins de 10 s ignorés
    "vent_tol_ft": 150,       # relevé de vent : palier à ±150 ft
    "pct": 1.03,              # sobriété, chrono : +3 %
    "fenetre_min": 10,        # arrivée filmée : 10 min avant ou après la fenêtre
}
