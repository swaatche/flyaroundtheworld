"""Import d'un avion depuis le simulateur : fiche pré-remplie à partir des variables SimConnect,
valeurs par défaut par catégorie pour ce que le sim ne donne pas, puis calibrage de la consommation en vol."""
import json
import re
from pathlib import Path

from .config import RESERVE_MIN
from .data import LITRES_PAR_GALLON

# Valeurs par défaut par catégorie (ce que le simulateur ne fournit pas).
CATEGORIES = {
    "piston":    {"nom": "Piston essence", "carburant": "AVGAS", "conso_par_lb": 0.0145, "valeur": 150_000, "maintenance": 70,
                  "huile_l": 7.6, "huile_conso": 0.06, "huile_temp_f": [100, 245], "cht_max_f": 500},
    "diesel":    {"nom": "Piston diesel (Jet A)", "carburant": "JETA", "conso_par_lb": 0.0105, "valeur": 450_000, "maintenance": 120,
                  "huile_l": 6.0, "huile_conso": 0.05, "huile_temp_f": [120, 284], "cht_max_f": 9999},
    "turboprop": {"nom": "Turbopropulseur", "carburant": "JETA", "conso_par_lb": 0.031, "valeur": 3_000_000, "maintenance": 450,
                  "huile_l": 12.0, "huile_conso": 0.03, "huile_temp_f": [32, 250], "cht_max_f": 9999},
    "jet":       {"nom": "Réacteur", "carburant": "JETA", "conso_par_lb": 0.037, "valeur": 8_000_000, "maintenance": 900,
                  "huile_l": 10.0, "huile_conso": 0.02, "huile_temp_f": [32, 300], "cht_max_f": 9999},
}
MULTI_MOTEURS = {"valeur": 2.2, "maintenance": 1.8}
SYSTEMES = ["moteur", "electrique", "instruments", "commandes", "avionique", "freins"]
SEUIL_JETA_LB_GAL = 6.4          # AVGAS ≈ 6,0 lb/gal, Jet A ≈ 6,7 lb/gal


def _num(v, d=None):
    return float(v) if isinstance(v, (int, float)) and v == v else d


def categorie(brut):
    t = int(_num(brut.get("type_moteur"), 0))
    jeta = _num(brut.get("lb_par_gal"), 6.0) >= SEUIL_JETA_LB_GAL
    if t == 1:
        return "jet"
    if t == 5:
        return "turboprop"
    return "diesel" if jeta else "piston"


def _slug(texte):
    s = re.sub(r"[^a-z0-9]+", "_", texte.lower()).strip("_")
    return s[:24] or "avion"


def mots_cles_proposes(titre, modele):
    out = []
    m = (modele or "").strip()
    if m and m.upper() != "MOCK" and ":" not in m and " " not in m and len(m) <= 8:
        out.append(m.lower())
    mots = [w for w in re.split(r"\s+", titre or "") if w]
    if mots:
        out.append(" ".join(mots[:3]).lower())
    return list(dict.fromkeys(out)) or [(titre or "avion").lower()]


def portee_nm(fiche):
    cap = sum(r["capacite_l"] for r in fiche["reservoirs"])
    return max(0.0, (cap / fiche["conso_l_h"] - RESERVE_MIN / 60) * fiche["vitesse_kt"])


def records_ref(fiche):
    v, conso = fiche["vitesse_kt"], fiche["conso_l_h"]
    return {"segment_rapide_h": round(530 / max(v, 60), 1), "leg_long_nm": int(portee_nm(fiche) * 0.85 // 10 * 10),
            "efficacite_l_100nm": round(conso / v * 100 * 0.8), "altitude_ft": int(fiche.get("croisiere_alt_ft", 8000) * 1.4 // 500 * 500)}


def _plafond_defaut(cat_id, alt_croisiere):
    if cat_id == "jet":
        return 41000
    if cat_id == "turboprop":
        return 30000
    base = (alt_croisiere or 8000) * 1.6
    return int(max(12000, min(25000, base)) // 500 * 500)


def construire_fiche(brut, ids_existants=()):
    """Transforme les valeurs brutes du sim en fiche avion au format de data/avions.json.
    `origines` indique pour chaque champ : « sim », « calcul » ou « défaut »."""
    cat_id = categorie(brut)
    cat = CATEGORIES[cat_id]
    nb = max(1, int(_num(brut.get("nb_moteurs"), 1)))
    titre = str(brut.get("titre") or "Avion inconnu")
    org = {}

    def pris(cle, v, origine):
        org[cle] = origine
        return v

    reservoirs = [{"id": f"r{i + 1}", "nom": r.get("nom", f"Réservoir {i + 1}"), "simvar": r["simvar"],
                   "capacite_l": round(r["capacite_gal"] * LITRES_PAR_GALLON, 1)} for i, r in enumerate(brut.get("reservoirs") or [])]
    org["reservoirs"] = "sim" if reservoirs else "défaut"
    if not reservoirs:
        tot = _num(brut.get("capacite_totale_gal"), 50.0) * LITRES_PAR_GALLON
        reservoirs = [{"id": "r1", "nom": "Principal", "simvar": "FUEL TANK CENTER QUANTITY", "capacite_l": round(tot, 1)}]

    mtow = _num(brut.get("masse_max_lb"))
    vit = _num(brut.get("croisiere_kt"))
    vs0 = _num(brut.get("vs0_kt"))
    alt = _num(brut.get("croisiere_alt_ft"))
    rpm = _num(brut.get("rpm_max"))
    conso = mtow * cat["conso_par_lb"] if mtow else 35.0 * nb
    base = _slug(brut.get("modele") if str(brut.get("modele") or "").isalnum() and brut.get("modele") != "MOCK" else titre)
    aid, n = base, 2
    while aid in ids_existants:
        aid, n = f"{base}_{n}", n + 1

    fiche = {
        "id": aid,
        "nom": pris("nom", titre, "sim"),
        "mots_cles": pris("mots_cles", mots_cles_proposes(titre, brut.get("modele")), "sim"),
        "exclure": [],
        "carburant": pris("carburant", cat["carburant"], "sim" if brut.get("lb_par_gal") else "défaut"),
        "reservoirs": reservoirs,
        "conso_l_h": pris("conso_l_h", round(conso), "calcul"),
        "conso_source": "estimée",
        "vitesse_kt": pris("vitesse_kt", round(vit) if vit and vit > 30 else 120, "sim" if vit and vit > 30 else "défaut"),
        "croisiere_alt_ft": pris("croisiere_alt_ft", round(alt) if alt and alt > 500 else 8000, "sim" if alt and alt > 500 else "défaut"),
        "cout_horaire_maintenance": pris("cout_horaire_maintenance", round(cat["maintenance"] * (MULTI_MOTEURS["maintenance"] if nb > 1 else 1)), "défaut"),
        "conso_huile_l_h": pris("conso_huile_l_h", round(cat["huile_conso"] * nb, 2), "défaut"),
        "systemes": list(SYSTEMES),
        "pannes_natives": True,
        "valeur": pris("valeur", round(cat["valeur"] * (MULTI_MOTEURS["valeur"] if nb > 1 else 1), -3), "défaut"),
        "rpm_max": pris("rpm_max", round(rpm) if rpm and rpm > 0 else 2700, "sim" if rpm and rpm > 0 else "défaut"),
        "huile_capacite_l": pris("huile_capacite_l", cat["huile_l"], "défaut"),
        "vfe_kt": pris("vfe_kt", round(vs0 * 1.9) if vs0 and vs0 > 20 else 100, "calcul" if vs0 and vs0 > 20 else "défaut"),
        "huile_temp_f": list(cat["huile_temp_f"]),
        "cht_max_f": cat["cht_max_f"],
        "train_rentrant": pris("train_rentrant", bool(_num(brut.get("train_rentrant"), 0)), "sim"),
        "convoyage_possible": False,
        "plafond_ft": pris("plafond_ft", _plafond_defaut(cat_id, alt), "calcul"),
        "pressurise": pris("pressurise", cat_id in ("turboprop", "jet"), "défaut"),
        "importe_du_sim": True,
        "categorie": cat_id,
        "nb_moteurs": nb,
    }
    if nb > 1:
        fiche["bimoteur"] = True
    for cle, src in (("vne_kt", "vne_kt"), ("vs0_kt", "vs0_kt"), ("vs1_kt", "vs1_kt"), ("masse_vide_lb", "masse_vide_lb"), ("masse_max_lb", "masse_max_lb")):
        v = _num(brut.get(src))
        if v and v > 0:
            fiche[cle] = round(v)
    fiche["records_ref"] = records_ref(fiche)
    return {"fiche": fiche, "origines": org, "categorie_nom": cat["nom"], "portee_nm": round(portee_nm(fiche))}


# Champs modifiables dans le formulaire, avec bornes de bon sens.
CHAMPS_EDITABLES = {
    "nom": str, "carburant": str, "conso_l_h": float, "vitesse_kt": float, "croisiere_alt_ft": float, "valeur": float,
    "cout_horaire_maintenance": float, "huile_capacite_l": float, "conso_huile_l_h": float, "vfe_kt": float, "vno_kt": float, "rpm_max": float,
    "plafond_ft": float,
}


def valider_fiche(fiche, modifs, ids_existants=(), nouvelle=True):
    f = json.loads(json.dumps(fiche))
    for k, typ in CHAMPS_EDITABLES.items():
        if k in modifs and modifs[k] not in (None, ""):
            f[k] = typ(modifs[k]) if typ is str else round(float(modifs[k]), 2)
    if "mots_cles" in modifs:
        mc = modifs["mots_cles"]
        mc = [m.strip().lower() for m in (mc.split(",") if isinstance(mc, str) else mc) if m and m.strip()]
        if mc:
            f["mots_cles"] = mc
    if "conso_l_h" in modifs and modifs["conso_l_h"] not in (None, "") and float(modifs["conso_l_h"]) != float(fiche["conso_l_h"]):
        f["conso_source"] = "saisie"
    if "pressurise" in modifs:
        f["pressurise"] = modifs["pressurise"] in (True, "true", "oui", "1", 1)
    if "conso_verrouillee" in modifs:
        f["conso_verrouillee"] = bool(modifs["conso_verrouillee"])
    if f["carburant"] not in ("AVGAS", "JETA", "UL91"):
        raise ValueError("Carburant inconnu (AVGAS, UL91 ou JETA).")
    if not (1 <= f["conso_l_h"] <= 5000) or not (40 <= f["vitesse_kt"] <= 600):
        raise ValueError("Consommation ou vitesse hors limites.")
    if nouvelle and f["id"] in ids_existants:
        raise ValueError("Cet avion existe déjà.")
    if nouvelle or f.get("importe_du_sim"):
        f["records_ref"] = records_ref(f)
    return f


def enregistrer(chemin: Path, avions: dict):
    """Réécrit data/avions.json (les avions retirés sont conservés)."""
    chemin = Path(chemin)
    tmp = chemin.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(list(avions.values()), ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(chemin)


# ---------------------------------------------------------------- calibrage de la consommation en vol
CALIBRAGE = {"vz_max_fpm": 250, "hauteur_min_ft": 1500, "duree_min_s": 900, "poids_max": 5}


def calibrage_pret(cal):
    return cal and cal["s"] >= CALIBRAGE["duree_min_s"] and cal["l"] > 0


def appliquer_calibrage(avion, cal):
    """Moyenne pondérée entre l'estimation courante et la mesure ; renvoie (ancienne, nouvelle) conso en L/h."""
    mesure = cal["l"] / (cal["s"] / 3600)
    n = avion.get("calibrages", 0)
    ancienne = avion["conso_l_h"]
    if avion.get("conso_source") == "estimée" or n == 0:
        nouvelle = mesure
    else:
        w = min(n, CALIBRAGE["poids_max"])
        nouvelle = (ancienne * w + mesure) / (w + 1)
    avion["conso_l_h"] = round(nouvelle, 1)
    avion["conso_source"] = "mesurée"
    avion["calibrages"] = n + 1
    avion["records_ref"] = records_ref(avion)
    return ancienne, avion["conso_l_h"]
