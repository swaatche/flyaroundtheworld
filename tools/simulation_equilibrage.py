"""Simulation d'équilibrage : un pilote automatique raisonnable fait le tour complet avec le vrai moteur de jeu.

    python tools/simulation_equilibrage.py [--avion c400] [--difficulte standard] [--depart EBKT] [--parties 3] [--itineraire prudent]

Le pilote : engage l'itinéraire voulu (ou le premier faisable), demande les permis à l'avance, fait le plein quand
il le faut (convoi si à sec), se repose quand la fatigue monte, publie une photo par leg, entretient l'avion aux
étapes avec atelier. Les atterrissages sont tirés entre 80 et 260 fpm. Le résultat : trésorerie, notoriété,
followers et retard à chaque étape fixe, pour voir si l'économie tient sur tout le tour.
"""
import argparse
import os
import random
import statistics
import sys
import tempfile
from pathlib import Path

if os.environ.get("PYTHONHASHSEED") != "0":   # ordre des ensembles stable : parties reproductibles
    os.environ["PYTHONHASHSEED"] = "0"
    os.execv(sys.executable, [sys.executable] + sys.argv)

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "tests"))

from app.campaign import ErreurAction, MoteurCampagne  # noqa: E402
from app.config import DATA_DIR, aerodromes_file  # noqa: E402
from app.data import load_catalogue  # noqa: E402
from app.geo import haversine_nm  # noqa: E402
from app.store import Store  # noqa: E402
from banc import Banc, installer_horloge  # noqa: E402


PROFILS = {"passif": 0.0, "moyen": 0.55, "applique": 0.75, "excellent": 0.9}


class Pilote:
    def __init__(self, m, banc, prefere, rng):
        self.m, self.b, self.prefere, self.rng = m, banc, prefere, rng
        self.erreurs = []
        self.prets = 0

    def essayer(self, f, *a):
        try:
            return f(*a)
        except ErreurAction as e:
            self.erreurs.append(str(e))
            return None

    # ------------------------------------------------------------ décisions au sol
    def engager(self):
        m = self.m
        seg = m.c["segment"]
        if not seg or seg["choix"]:
            return
        opts = sorted(seg["options"], key=lambda o: (o["id"] != self.prefere, o["distance_nm"]))
        for o in opts:
            if any(l > m.portee_pleine() for l in [e["leg_nm"] for e in o["etapes"]]):
                continue
            for e in o.get("exige", []):
                if not m.a_equipement(e):
                    self.essayer(m.acheter_equipement, e)
            if self.essayer(m.choisir_itineraire, o["id"]) is not None or seg["choix"]:
                return
        self.essayer(m.choisir_itineraire, opts[0]["id"])

    def partenaires(self):
        m = self.m
        for o in list(m.c.get("offres_partenaires", [])):
            if o["categorie"] in ("moteur", "pneumatiques", "carburant", "huile"):
                self.essayer(m.signer_partenaire, o["id"])

    def attendre_rdv(self):
        """Rendez-vous ici à une date future : rester sur place jusqu'au jour J (au plus 2 nuits)."""
        m = self.m
        auj = m.heure_locale().date().isoformat()
        for r in m._rdv_prevus(m.c["position"]["icao"]):
            n = 0
            while r["statut"] == "prevu" and r["date"] > m.heure_locale().date().isoformat() and n < 2 and m.active:
                self.essayer(m.se_reposer, 1)
                n += 1
        return auj

    def permis(self):
        m = self.m
        for p in m.pays_requis():
            if p["etat"] in ("absent", "refuse") and p["type"] != "aucune":
                self.essayer(m.demander_permis, p["code"], False)

    def entretien(self):
        m = self.m
        ad = m.aerodrome_actuel()
        if not (ad and ad.dur) or m.c["tresorerie"] < 1500:
            return
        if m.c["position"]["icao"] not in {e["icao"] for e in m.c["route"]["etapes"]}:
            return
        self.essayer(m.inspection, True)
        for s, est in list(m.ae["estimations"].items()):
            if est["val"] > 55:
                self.essayer(m.remise_en_etat, s)
        if m.ae["huile_l"] < 0.8 * m.avion()["huile_capacite_l"]:
            self.essayer(m.faire_huile)
        for p in list(m.ae["pannes"]):
            self.essayer(m.reparer, p["id"], "atelier")
        if m.ae["consommables"].get("provisions", 0) < 6:
            self.essayer(m.acheter_equipement, "provisions")

    def carburant(self, dest):
        m = self.m
        ad = m.cat.aerodromes.get(dest)
        pos = m.c["position"]
        besoin = haversine_nm(pos["lat"], pos["lon"], ad.lat, ad.lon) / m.avion()["vitesse_kt"] * m.avion()["conso_l_h"] * 1.5 + 25
        if m.carburant_total() >= besoin:
            return True
        cap = sum(r["capacite_l"] for r in m.avion()["reservoirs"])
        if m.devis_convoi():
            self.financer(m.devis_convoi()["cout"])
            self.essayer(m.affreter_convoi)
            return m.carburant_total() >= besoin * 0.8
        prix = (m.pays_info_ici()["carburant"].get(m.avion()["carburant"]) or 3.0) * 1.2
        self.financer((cap - m.carburant_total()) * prix)
        self.essayer(m.acheter_carburant, cap)
        if m.carburant_total() < besoin and self.erreurs and "aujourd'hui" in self.erreurs[-1]:
            self.essayer(m.se_reposer, 1)      # pénurie du jour (événement) : attendre le lendemain
            self.essayer(m.acheter_carburant, cap)
        return m.carburant_total() >= besoin * 0.8

    def financer(self, montant):
        """Fonds insuffisants : prêt bancaire (comme un joueur prudent le ferait)."""
        m = self.m
        manque = montant - (m.c["tresorerie"] - m.plafond_decouvert() * 0.5)
        if manque > 0 and m.capacite_pret() > 0:
            self.essayer(m.demander_pret, min(m.capacite_pret(), max(500, manque * 1.5)))
            self.prets += 1

    def publier(self):
        m = self.m
        if not m.c["social"]["captures"]:
            return
        jour = m.horloge_actuelle().date().isoformat()
        if sum(1 for p in m.c["social"]["posts"] if p["type"] != "resume" and p["horloge"][:10] == jour) >= 4:
            return
        cap = m.c["social"]["captures"][-1]
        sponso = bool(m.c.get("sponsor") and m.c["sponsor"].get("actif")) and self.rng.random() < 0.6
        self.essayer(m.publier, cap["id"], "Escale du tour du monde", sponso)

    # ------------------------------------------------------------ un leg
    def leg(self):
        m, b = self.m, self.b
        if m.blocage_actif():
            self.essayer(m.attendre_blocage)
        self.partenaires()
        seg = m.c["segment"]
        if seg and not seg["choix"] and m.retard_actuel() >= 4 and m.bu["replanifications"] < 3:
            self.essayer(m.replanifier)
        self.attendre_rdv()
        if m.changement_impose():                 # traversée trop longue pour l'avion : appareil imposé par le sponsor
            av = next(x for x in m.flotte_sponsor()["avions"] if x["dispo"])
            self.essayer(m.changer_avion, av["id"])
            self.b.sim.titre, self.b.sim.avion = m.avion()["nom"], m.avion()
        self.engager()
        self.permis()
        if m.pil.get("maladie") and m.pil["maladie"].get("choix"):
            ops = {o["id"]: o for o in m.options_soin()}
            for mode in ("medecin", "hopital", "evacuation", "repos"):
                if ops.get(mode, {}).get("dispo"):
                    self.essayer(m.soigner, mode)
                    break
        if m.pil["fatigue"] > 45 or m.pil["alimentation"] < 30 or not m.apte()[0] or m.heure_locale().hour >= 16:
            self.essayer(m.se_reposer, 1)
            if m.pil["maladie"] or not m.apte()[0]:
                self.essayer(m.se_reposer, 2)
        if not m.active:
            return False
        pe = m.prochaine_escale()
        if not pe:
            return False
        if not self.carburant(pe["icao"]):
            self.erreurs.append(f"à sec à {m.c['position']['icao']}")
        # permis manquant pour la destination : attendre
        ad = m.cat.aerodromes.get(pe["icao"])
        ep = m.etat_permis(ad.pays)
        if ep == "demande":
            self.essayer(m.attendre_permis, ad.pays)
        elif ep in ("absent", "refuse"):
            self.essayer(m.demander_permis, ad.pays, True)
            if m.etat_permis(ad.pays) == "demande":
                self.essayer(m.attendre_permis, ad.pays)
        if not m.active:
            return False
        if not b.preparer(pe["icao"]):
            bloquants = [x["libelle"] + " : " + x["detail"] for x in m.controles if not x["ok"] and x["bloquant"]]
            self.erreurs.append("préparation bloquée : " + "; ".join(bloquants))
            if m.c["phase"] == "rituel":
                m.annuler_rituel()
            return False
        b.voler(pe["icao"], vz_toucher=-self.rng.uniform(80, 260), taux=4.0, pas_s=60)
        # une capture par leg (comme une photo prise en vol), publiée à l'arrivée
        m.ajouter_capture(None, {"lat": m.c["position"]["lat"], "lon": m.c["position"]["lon"], "alt_ft": 2500, "hauteur_sol_ft": 2500,
                                 "au_sol": False, "phase": "vol", "pays": ad.pays, "horloge": m.horloge_actuelle().isoformat()}, virtuelle=True)
        self.publier()
        return True


def une_partie(cat, args, graine, sortie=True):
    rng = random.Random(graine)
    random.seed(graine)
    import uuid
    uuid.uuid4 = lambda: uuid.UUID(int=random.getrandbits(128), version=4)   # parties reproductibles
    h = installer_horloge()
    with tempfile.TemporaryDirectory() as d:
        m = MoteurCampagne(cat, Store(Path(d)))
        m.nouvelle(args.avion, args.depart, args.difficulte, "s0", "Simulation")
        b = Banc(m, h)
        b.aligner()
        p = Pilote(m, b, args.itineraire, rng)
        serieux = {}
        orig = m._jauge

        def espion(nom, delta, _o=orig):
            if nom == "serieux" and delta:
                import inspect
                f = inspect.stack()[1].function
                if f in ("_verifier_zone", "_verifier_douane"):   # évités par un joueur attentif (comptés à part)
                    return _o(nom, delta)
                serieux[f] = round(serieux.get(f, 0) + delta, 1)
            return _o(nom, delta)
        m._jauge = espion
        tout_journal = []
        orig_j = m._journal

        def journal(texte, niveau="info", _o=orig_j):
            tout_journal.append((m.horloge_actuelle().isoformat()[:16], m.c["position"]["icao"], texte))
            return _o(texte, niveau)
        m._journal = journal
        orig_n = m._notifier

        def notifier(texte, source="Système", type_="info", star=None, _o=orig_n):
            tout_journal.append((m.horloge_actuelle().isoformat()[:16], m.c["position"]["icao"], f"{source} : {texte}"))
            return _o(texte, source, type_, star)
        m._notifier = notifier
        # Profil du joueur : un vrai joueur vise ses objectifs ; le pilote automatique ne sait pas les piloter.
        # Leur réussite est donc tirée selon le profil (passif 0 %, moyen 55 %, appliqué 75 %, excellent 90 %).
        p_obj = PROFILS[args.profil]
        orig_rec = m._recompenser

        def recompenser(obj, crs, _o=orig_rec):
            if obj and obj["statut"] in ("reussi", "echoue"):
                obj["statut"] = "reussi" if rng.random() < p_obj else "echoue"
            return _o(obj, crs)
        m._recompenser = recompenser
        # Un joueur attentif contourne les zones interdites et lit l'alerte douane : on compte, sans pénaliser.
        evites = {"zone": 0, "douane": 0}
        orig_zone, orig_douane = m._verifier_zone, m._verifier_douane

        def zone(leg, tel, _o=orig_zone):
            avant = len(m.c["comptes"])
            sauve = (m.c["tresorerie"], m.c["jauges"]["serieux"])
            _o(leg, tel)
            if len(m.c["comptes"]) > avant:
                evites["zone"] += 1
                m.c["comptes"] = m.c["comptes"][:avant]
                m.c["tresorerie"], m.c["jauges"]["serieux"] = sauve

        def douane(leg, ad, _o=orig_douane):
            avant = len(m.c["comptes"])
            sauve = (m.c["tresorerie"], m.c["jauges"]["serieux"])
            _o(leg, ad)
            if len(m.c["comptes"]) > avant:
                evites["douane"] += 1
                m.c["comptes"] = m.c["comptes"][:avant]
                m.c["tresorerie"], m.c["jauges"]["serieux"] = sauve
        m._verifier_zone, m._verifier_douane = zone, douane
        lignes = []
        n_etapes = len(m.c["route"]["etapes"]) - 1
        echecs = 0
        while m.active and m.c["etape_suivante"] <= min(n_etapes, args.max_etapes) and len(m.c["legs"]) < 600:
            i = m.c["etape_suivante"]
            if p.leg():
                echecs = 0
            else:
                echecs += 1
                if echecs > 4:
                    break
            if m.c["etape_suivante"] != i or not m.active:
                p.entretien()
                c = m.c
                lignes.append({"etape": i, "jour": (m.horloge().date() - m.horloge().date()).days, "date": c["etapes_atteintes"][-1]["date"] if c["etapes_atteintes"] else "",
                               "treso": round(c["tresorerie"]), "noto": round(c["jauges"]["notoriete"], 1), "serieux": round(c["jauges"]["serieux"]),
                               "followers": c["social"]["followers"], "retard": m.retard_actuel() if m.active else 0, "legs": len(c["legs"]),
                               "prets": sum(x.get("restant", 0) for x in c["bureau"]["prets"])})
                if sortie:
                    l = lignes[-1]
                    print(f"  étape {l['etape']:>2} · {l['date']} · trésorerie {l['treso']:>7} € · notoriété {l['noto']:>5} · sérieux {l['serieux']:>3} · "
                          f"followers {l['followers']:>6} · retard {l['retard']:>3} j · legs {l['legs']}", flush=True)
        statut = m.c["statut"] + (f" ({m.c.get('fin', {}).get('cause', '')})" if not m.active else "")
        if args.journal:
            for h_, pos, t in tout_journal:
                if args.journal.lower() in t.lower() or args.journal == pos or h_.startswith(args.journal):
                    print("    ", h_, pos, t[:150])
        return {"statut": statut, "lignes": lignes, "erreurs": p.erreurs, "comptes": list(m.c["comptes"]), "n_etapes": n_etapes,
                "serieux": serieux, "crs": m.c["crs_ref"], "prets": p.prets, "evites": evites}


def resume_comptes(comptes):
    rec, dep = {}, {}
    for x in comptes:
        cible = rec if x["montant"] > 0 else dep
        cible[x["categorie"]] = cible.get(x["categorie"], 0) + x["montant"]
    return rec, dep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--avion", default="c400")
    ap.add_argument("--difficulte", default="standard")
    ap.add_argument("--depart", default="EBKT")
    ap.add_argument("--itineraire", default="prudent")
    ap.add_argument("--parties", type=int, default=1)
    ap.add_argument("--profil", default="applique", choices=list(PROFILS))
    ap.add_argument("--max-etapes", type=int, default=99)
    ap.add_argument("--journal", default="", help="affiche les lignes du journal contenant ce texte")
    ap.add_argument("--detail", default="", help="catégorie de comptes à détailler (ex. vie)")
    args = ap.parse_args()
    cat = load_catalogue(DATA_DIR, aerodromes_file())
    cat.chemin_avions = Path(tempfile.gettempdir()) / "avions-simulation.json"
    finales = []
    for k in range(args.parties):
        print(f"Partie {k + 1} ({args.avion}, {args.difficulte}, départ {args.depart}, itinéraire {args.itineraire}, joueur {args.profil})")
        r = une_partie(cat, args, 1000 + k)
        rec, dep = resume_comptes(r["comptes"])
        print(f"  → {r['statut']} après {len(r['lignes'])}/{r['n_etapes']} étapes")
        print("  recettes : " + ", ".join(f"{c} {v:,.0f}".replace(",", " ") for c, v in sorted(rec.items(), key=lambda x: -x[1])))
        print("  dépenses : " + ", ".join(f"{c} {v:,.0f}".replace(",", " ") for c, v in sorted(dep.items(), key=lambda x: x[1])))
        if args.detail:
            det = {}
            for x in r["comptes"]:
                if x["categorie"] == args.detail:
                    lib = "".join(ch for ch in x["libelle"] if not ch.isdigit())[:50]
                    det[lib] = det.get(lib, [0, 0])
                    det[lib][0] += x["montant"]
                    det[lib][1] += 1
            for lib, (v, n) in sorted(det.items(), key=lambda x: x[1][0]):
                print(f"    {args.detail} · {lib} : {v:,.0f} € ({n}×)".replace(",", " "))
        print(f"  CRS de référence {r['crs']} € · prêts demandés {r['prets']} · évités (zone/douane) {r['evites']}")
        print("  sérieux par cause : " + ", ".join(f"{k} {v:+}" for k, v in sorted(r["serieux"].items(), key=lambda x: x[1])))
        err = {}
        for e in r["erreurs"]:
            err[e[:70]] = err.get(e[:70], 0) + 1
        if err:
            print("  incidents du pilote automatique : " + "; ".join(f"{k} ×{v}" for k, v in sorted(err.items(), key=lambda x: -x[1])[:8]))
        finales.append(r)
    if len(finales) > 1:
        print("Bilan : " + ", ".join(f"{r['statut']} à l'étape {len(r['lignes'])}" for r in finales))
        tre = [r["lignes"][-1]["treso"] for r in finales if r["lignes"]]
        print(f"Trésorerie finale : médiane {statistics.median(tre):,.0f} € (min {min(tre):,.0f}, max {max(tre):,.0f})".replace(",", " "))


if __name__ == "__main__":
    main()
