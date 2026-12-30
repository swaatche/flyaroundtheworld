"""Sponsor principal (§5.1), partenaires techniques (§5.2)."""
import random

from .config import SPONSORS, TOLERANCES

CLAUSES = {
    "delai": lambda p: {"type": "delai", "titre": "Délai",
                        "texte": f"Chaque étape fixe atteinte avec au plus {p['marge_retard']} jours de retard sur le planning.",
                        "marge": p["marge_retard"]},
    "securite": lambda p: {"type": "securite", "titre": "Sécurité",
                           "texte": f"Aucun atterrissage au-delà de {p.get('fpm', 300)} fpm ni facteur de charge > 3,5 G sur un segment.",
                           "fpm": p.get("fpm", 300), "g": 3.5},
    "audace": lambda p: {"type": "audace", "titre": "Audace",
                         "texte": "Au moins un itinéraire Audacieux toutes les 5 étapes fixes.", "tranche": 5},
    "publications": lambda p: {"type": "publications", "titre": "Publications",
                               "texte": "Au moins une publication sponsorisée par segment.", "n": 1},
    "image": lambda p: {"type": "image", "titre": "Image",
                        "texte": "Pas de vol de nuit (décollage ou atterrissage soleil sous l'horizon civil).", },
}


def offres_sponsors(data, crs, seed, seuil_fpm=300):
    rng = random.Random(seed)
    persos = rng.sample(list(data["personnalites"]), 3)
    out = []
    for i, code in enumerate(persos):
        p = data["personnalites"][code]
        nom = rng.choice(data["marques"][code])
        out.append({
            "id": f"s{i}", "nom": nom, "personnalite": code, "personnalite_nom": p["nom"], "texte": p["texte"],
            "avance": int(round(SPONSORS["avance_crs"] * crs * p["mod"], -1)),
            "versement": int(round(SPONSORS["versement_crs"] * crs * p["mod"], -1)),
            "prime_finale": int(round(SPONSORS["prime_finale_crs"] * crs * p["mod"], -1)),
            "penalite": p["penalite"],
            "clauses": [dict(CLAUSES[c](dict(p, fpm=seuil_fpm)), violations=0) for c in p["clauses"]],
        })
    return out


def offres_partenaires(data, deja, crs, avion, seed, nb=2):
    rng = random.Random(seed)
    libres = [c for c in data["partenaires"] if c not in deja]
    rng.shuffle(libres)
    out = []
    for cat in libres[:nb]:
        d = data["partenaires"][cat]
        out.append({
            "id": f"p-{cat}-{seed % 10000}", "categorie": cat, "categorie_nom": d["nom"],
            "nom": rng.choice(d["marques"]),
            "texte": d["texte"].format(n=d.get("n", 0), fpm=d.get("fpm", 0), rpm=avion.get("rpm_max", 2700), h=d.get("h", 0)),
            "params": {"n": d.get("n"), "fpm": d.get("fpm"), "rpm": avion.get("rpm_max", 2700), "h": d.get("h")},
            "paiement": int(round(SPONSORS["partenaire_crs"] * crs, -1)),
            "duree": SPONSORS["partenaire_duree_segments"],
        })
    return out


# Comment chaque jalon est jugé : sur tout le segment, à l'arrivée à l'étape fixe, et payé au prorata de ce qui est tenu.
JUGEMENTS = {
    "moteur": "Jugé leg par leg : paiement au prorata des legs du segment volés sans surrégime.",
    "pneumatiques": "Série d'atterrissages consécutifs, poursuivie d'un segment à l'autre : le segment est payé au prorata de la meilleure série atteinte pendant ses atterrissages (2 sur {n} : moitié du paiement).",
    "carburant": "Jugé sur le segment : paiement complet sous l'estimation, puis dégressif (rien au-delà de 25 % de dépassement).",
    "huile": "Jugé sur le segment : paiement au prorata des heures dans la plage ; les heures au-delà de l'objectif sont reportées sur le segment suivant.",
    "avionique": "Jugé sur le segment : paiement au prorata des approches stabilisées ; celles au-delà de l'objectif sont reportées sur le segment suivant.",
    "equipement": "Jugé sur le segment : paiement au prorata des heures en conditions extrêmes ; les heures au-delà de l'objectif sont reportées sur le segment suivant.",
}
DEPASSEMENT_CARBURANT_MAX = 0.25


def jugement(p):
    return JUGEMENTS.get(p["categorie"], "").format(n=(p.get("params") or {}).get("n") or 0) + " Versé à l'étape fixe."


def serie_pneus(p, suivi):
    """Série d'atterrissages doux consécutifs : elle se poursuit d'un segment à l'autre. Le segment est jugé sur la
    meilleure série atteinte pendant ses atterrissages (report du segment précédent compris)."""
    seuil = (p.get("params") or {}).get("fpm", 0) * TOLERANCES["fpm"]
    ok = lambda vz: abs(vz) < seuil
    debut = p.get("debut_segment", 0)
    avant = [vz for sg, vz in suivi.get("touchers_avant", []) if sg >= debut]   # rien d'avant la signature du contrat
    cur = 0
    for vz in avant:
        cur = cur + 1 if ok(vz) else 0
    report, best, puces = cur, 0, []
    for vz in suivi["touchers"]:
        cur = cur + 1 if ok(vz) else 0
        best = max(best, cur)
        puces.append({"fpm": round(abs(vz)), "ok": ok(vz)})
    tient = all(x["ok"] for x in puces)    # la série reportée n'est vivante que si aucun atterrissage du segment ne l'a cassée
    return {"en_cours": cur, "meilleure": best, "reportes": report if tient and report else 0, "puces": puces,
            "puces_avant": [{"fpm": round(abs(v)), "ok": ok(v)} for v in avant[-report:]] if report else []}


# Jalons à compteur : ce qui dépasse l'objectif du segment est reporté sur le suivant (rien n'est perdu à l'étape fixe).
# catégorie : (clé du suivi de segment, clé du leg en cours, unité, diviseur)
QUANTITES = {"huile": ("huile_ok_s", "temps_huile_ok_s", "h dans la plage", 3600),
             "avionique": ("approches", None, "approches stabilisées", 1),
             "equipement": ("extreme_s", "temps_extreme_s", "h en conditions extrêmes", 3600)}


def quantite_jalon(p, suivi, leg=None, ae=None):
    """(total, cible, report) d'un jalon à compteur : segment + leg en cours + avance reportée."""
    cle, cle_leg, _, div = QUANTITES[p["categorie"]]
    pr = p.get("params") or {}
    cible = pr.get("n") if p["categorie"] == "avionique" else pr.get("h")
    v = suivi.get(cle, 0) + ((ae or {}).get(cle_leg, 0) if leg and cle_leg else 0)
    rep = p.get("report", 0)
    return v / div + rep, cible, rep


def part_jalon(p, suivi, estime_l, leg=None, ae=None):
    """Part du jalon tenue sur le segment (0 à 1) et son détail lisible. leg / ae : leg en cours (suivi en direct)."""
    cat, pr = p["categorie"], p.get("params") or {}
    if cat == "moteur":
        legs = suivi["legs"] + (1 if leg else 0)
        mauvais = suivi.get("legs_surregime", 1 if suivi.get("surregime") else 0) + (1 if leg and leg.get("surregime") else 0)
        if legs == 0:
            return 1.0, "aucun leg volé pour l'instant"
        return (legs - mauvais) / legs, f"{legs - mauvais} / {legs} leg(s) sans surrégime (max {pr['rpm']} tr/min)"
    if cat == "pneumatiques":
        sr = serie_pneus(p, suivi)
        detail = (f"série de {pr['n']} atteinte ({sr['en_cours']} d'affilée sous {pr['fpm']} fpm)" if sr["en_cours"] >= pr["n"]
                  else f"série en cours {sr['en_cours']} / {pr['n']} sous {pr['fpm']} fpm")
        if sr["reportes"]:
            detail += f" (dont {sr['reportes']} avant ce segment)"
        if not sr["puces"]:
            detail += " · aucun atterrissage encore sur ce segment"
        elif sr["meilleure"] > sr["en_cours"]:
            detail += f" · meilleure du segment {sr['meilleure']}"
        return min(1.0, sr["meilleure"] / pr["n"]), detail
    if cat == "carburant":
        conso = suivi["carburant_l"]
        if not estime_l:
            return 0.0, "estimation indisponible"
        exces = max(0.0, conso / estime_l - 1)
        return max(0.0, 1 - exces / DEPASSEMENT_CARBURANT_MAX), None
    if cat in QUANTITES:
        tot, cible, rep = quantite_jalon(p, suivi, leg, ae)
        unite = QUANTITES[cat][2]
        f = (lambda x: f"{x:.1f}".replace(".", ",")) if cat != "avionique" else (lambda x: str(int(x)))
        detail = f"{f(tot)} / {cible} {unite}" + (f" (dont {f(rep)} reporté{'s' if rep >= 2 else ''} du segment précédent)" if rep > 0 else "")
        if tot > cible:
            detail += f" · {f(tot - cible)} d'avance pour le segment suivant"
        return min(1.0, tot / cible), detail
    return 0.0, None


def jalon_partenaire(p, suivi, estime_l):
    """Le jalon du partenaire est-il entièrement tenu sur le segment écoulé ?"""
    return part_jalon(p, suivi, estime_l)[0] >= 1.0
