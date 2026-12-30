"""Ravitaillement en escale : carburant (disponibilité annoncée à l'avance, convoi de secours) et logement.

Carburant : un terrain qui vend le carburant de l'avion en a, sauf « pénurie annoncée » (rare). Un terrain dont la
base ne dit rien (« carburant non garanti ») en a selon la région et l'isolement. Le tirage est fixé pour le segment
(même terrain, même segment = même réponse) : il est donc affiché à l'avance, dans le choix de l'itinéraire et la
liste des escales. À sec sur un terrain sans carburant : affréter un convoi (1 à 3 jours selon l'isolement).

Logement : les terrains isolés (piste sommaire, sans carburant connu) n'ont pas d'hébergement : nuit dans l'avion,
repas pris sur les provisions achetées à l'avance.
"""
import json
import math
import random
from datetime import timedelta

from ..config import DATA_DIR, ECONOMIE
from ..geo import haversine_nm
from ..i18n import t

P_INCONNU = {"europe": 0.7, "nordique": 0.7, "amn": 0.7, "caraibes": 0.5, "golfe": 0.5, "levant": 0.5, "asie_est": 0.55, "asie_se": 0.45}
P_INCONNU_DEFAUT = 0.35
P_PENURIE_ANNONCEE = 0.04
NUIT_AVION = {"nom": "Dans l'avion", "texte": "Pas d'hébergement : duvet dans la cabine, repas sur les provisions", "cout": 0.0,
              "recup": 30, "alim": 50, "moral": -3, "maladie": 1.3}
# Village à distance de marche (data/localites.json, GeoNames) : ravitaillement à pied ; tout près, auberge possible
MARCHE_KMH = 4.0
ACHATS_VILLAGE_H = 1.0
AUBERGE_MAX_KM = 3.0
MAGASINS_H = (7, 20)            # achats au village de 7 h à 20 h
RATION_VILLAGE_EUR = 10.0       # une ration au village (avant coût de la vie)
AUBERGE = {"nom": "Auberge du village", "texte": "Chambre simple au village, repas compris ; marche aller et retour", "cout": 0.4,
           "recup": 35, "alim": 55, "moral": -2, "maladie": 2.0, "auberge": True}
_localites = None


def localites():
    global _localites
    if _localites is None:
        try:
            _localites = json.loads((DATA_DIR / "localites.json").read_text(encoding="utf-8")).get("localites", {})
        except (OSError, ValueError):
            _localites = {}
    return _localites


CONVOI_FORFAIT_JOUR = 180       # € par jour d'acheminement (avant coût de la vie du pays)
CONVOI_MAJORATION = 1.6         # carburant livré : prix du pays × 1,6


class RavitaillementMixin:
    # ------------------------------------------------------------ carburant
    def carburant_dispo(self, icao):
        """{dispo, raison, connu} pour le carburant de l'avion à ce terrain, pendant le segment en cours."""
        ad = self.cat.aerodromes.get(icao)
        if ad is None:
            return {"dispo": False, "raison": "terrain inconnu", "connu": False}
        type_c = self.avion()["carburant"]
        if icao in {e["icao"] for e in self.c["route"]["etapes"]}:
            return {"dispo": True, "raison": None, "connu": True}     # étapes fixes : toujours ravitaillées, quel que soit le carburant
        if self.pays_info_ici_code(ad.pays).get("carburant", {}).get(type_c) is None:
            return {"dispo": False, "raison": f"pas de {type_c} dans ce pays", "connu": True}
        seg = (self.c.get("segment") or {}).get("index", 0)
        rng = random.Random(f"{self.c['id']}|carbu|{icao}|{seg}")
        fixe = False
        if ad.carburant is not None:
            if type_c not in ad.carburant:
                return {"dispo": False, "raison": f"ne vend pas de {type_c}", "connu": True}
            if not fixe and rng.random() < P_PENURIE_ANNONCEE:
                return {"dispo": False, "raison": "pénurie de carburant annoncée", "connu": True}
            return {"dispo": True, "raison": None, "connu": True}
        if fixe:
            return {"dispo": True, "raison": None, "connu": True}
        groupe = self.pays_info_ici_code(ad.pays).get("groupe")
        p = P_INCONNU.get(groupe, P_INCONNU_DEFAUT)
        if not ad.dur:
            p *= 0.5                      # piste de brousse : carburant rare
        elif ad.tour or ad.ifr:
            p = min(0.95, p * 1.3)        # terrain équipé : carburant plus probable
        if rng.random() < p:
            return {"dispo": True, "raison": None, "connu": False}
        return {"dispo": False, "raison": "pas de carburant sur ce terrain", "connu": False}

    def pays_info_ici_code(self, code):
        return self.cat.pays_info(code)

    def carburant_escales(self):
        """Disponibilité du carburant pour tous les terrains du segment (affichée à l'avance)."""
        seg = self.c.get("segment")
        icaos = {self.c["position"]["icao"]}
        for o in (seg or {}).get("options", []):
            icaos.update(e["icao"] for e in o["etapes"])
        out = {}
        for i in icaos:
            d = dict(self.carburant_dispo(i))
            if self.liquide_exige(i):   # terrain où la carte n'est pas acceptée : liquide à prévoir
                d["liquide"] = self.besoin_liquide(i)
            out[i] = d
        return out

    def _isolement_jours(self, ad):
        """1 à 3 jours d'acheminement selon la distance au terrain équipé le plus proche."""
        type_c = self.avion()["carburant"]
        proche = None
        for a, d in self.cat.aerodromes.within(ad.lat, ad.lon, 300):
            if a.icao != ad.icao and a.carburant is not None and type_c in a.carburant:
                proche = d if proche is None else min(proche, d)
        if proche is None or proche > 150:
            return 3
        return 1 if proche < 50 else 2

    def devis_convoi(self):
        ad = self.aerodrome_actuel()
        if ad is None or self.c["phase"] != "sol":
            return None
        if self.carburant_dispo(ad.icao)["dispo"]:
            return None
        av = self.avion()
        prix = self.pays_info_ici()["carburant"].get(av["carburant"]) or self.cat.pays_info("_default")["carburant"].get(av["carburant"], 2.5)
        cap = sum(r["capacite_l"] for r in av["reservoirs"])
        litres = round(max(0.0, cap - self.carburant_total()), 1)
        jours = self._isolement_jours(ad)
        cout = round(CONVOI_FORFAIT_JOUR * jours * self.pays_info_ici().get("cout_vie", 1.0) + litres * prix * CONVOI_MAJORATION)
        return {"jours": jours, "litres": litres, "cout": cout, "possible": litres > 1}

    def affreter_convoi(self):
        self._exiger("sol")
        d = self.devis_convoi()
        if not d or not d["possible"]:
            raise self.Erreur("Convoi inutile : du carburant est disponible ici, ou les réservoirs sont pleins.")
        ad = self.aerodrome_actuel()
        self._mouvement(f"Convoi de carburant affrété jusqu'à {ad.icao} ({d['litres']:.0f} L)", -d["cout"], "carburant")
        self._journal(f"Convoi de carburant affrété : livraison à {ad.icao} dans {d['jours']} jour(s), vivres compris pour l'attente.", "alerte")
        if not self.logement_disponible():   # le convoi apporte aussi de quoi manger pendant l'attente
            cons = self.ae["consommables"]
            cons["provisions"] = cons.get("provisions", 0) + d["jours"]
        self.se_reposer(d["jours"])   # attente sur place (nuits comprises) ; le retard n'est pas « subi »
        caps = {r["id"]: r["capacite_l"] for r in self.avion()["reservoirs"]}
        self.c["carburant_l"] = {k: float(v) for k, v in caps.items()}
        self._journal(f"Carburant livré à {ad.icao} : réservoirs pleins.", "succes")
        self.sauver()

    # ------------------------------------------------------------ logement
    def logement_disponible(self, ad=None):
        """Hébergement : aéroport international ; terrain régional ou léger près d'une ville (2 000 habitants à 15 km) ;
        jamais sur une piste de brousse (le village voisin, s'il y en a un). Étapes : toujours."""
        ad = ad or self.aerodrome_actuel()
        if ad is None or (self.c and ad.icao in {e["icao"] for e in self.c["route"]["etapes"]}):
            return True
        cat = ad.categorie
        return cat == "international" or (cat in ("regional", "leger") and bool(ad.ville))

    def standing_nuit(self):
        """Hébergement de la nuit : le standing choisi ; sans logement sur le terrain, l'avion ou l'auberge du village."""
        from .avatar import STANDINGS
        if self.logement_disponible():
            return STANDINGS[self.pil["standing"]]
        v = self.village_proche()
        return AUBERGE if (self.pil.get("nuit_village") and v and v["auberge"]) else NUIT_AVION

    # ------------------------------------------------------------ village à distance de marche
    def village_proche(self, icao=None):
        """Localité à 15 km au plus d'un terrain sans hébergement : {nom, km, heures (aller-retour + achats), auberge}."""
        icao = icao or (self.c["position"]["icao"] if self.c else None)
        ad = self.cat.aerodromes.get(icao) if icao else None
        if ad is None or self.logement_disponible(ad):
            return None
        v = localites().get(icao) or ad.ville or ad.bourg   # localité de 500 habitants (GeoNames) ou ville/bourg de la base
        if not v:
            return None
        nom, km = v
        out = {"nom": nom, "km": km, "heures": round(2 * km / MARCHE_KMH + ACHATS_VILLAGE_H, 2), "auberge": km <= AUBERGE_MAX_KM,
               "prix_ration": round(RATION_VILLAGE_EUR * self.cat.pays_info(ad.pays).get("cout_vie", 1.0), 2)}
        if icao == self.c["position"]["icao"]:
            # au réveil après une nuit à l'auberge : déjà au village, courses sans marche supplémentaire
            sur_place = self.pil.get("matin_village") == icao
            out["sur_place"] = sur_place
            out["ouvert"] = self._magasins_ouverts(self.heure_locale() + timedelta(hours=0 if sur_place else km / MARCHE_KMH))
            if sur_place:
                out["heures"] = ACHATS_VILLAGE_H
            out["prix_nuit"] = round(ECONOMIE["base_hebergement"] * self.pays_info_ici()["cout_vie"] * AUBERGE["cout"] * self.diff["cout_vie"], 2)
        return out

    @staticmethod
    def _magasins_ouverts(t):
        return MAGASINS_H[0] <= t.hour + t.minute / 60 < MAGASINS_H[1] - ACHATS_VILLAGE_H

    def aller_au_village(self, rations=6):
        """Courses au village : repas sur place et rations achetées, magasins ouverts de 7 h à 20 h. La nuit à l'auberge
        se choisit avec le standing et se prend avec le repos ; au réveil, les courses se font sans marche en plus."""
        self._exiger("sol")
        v = self.village_proche()
        if not v:
            raise self.Erreur("Aucun village à distance de marche (15 km) de ce terrain.")
        if not v["ouvert"]:
            raise self.Erreur(f"Magasins du village fermés (ouverts de {MAGASINS_H[0]} h à {MAGASINS_H[1]} h).")
        rations = max(0, min(12, int(rations)))
        prix = round(rations * v["prix_ration"], 2)
        if rations and self.c["tresorerie"] - prix < self.plafond_decouvert():
            raise self.Erreur("Fonds insuffisants pour ces rations.")
        if not self.peut_payer_sur_place(prix, force=True):
            raise self.Erreur(t("liquide.village", devise=self.devise_ici()))   # commerces du village : liquide uniquement
        p = self.pil
        p.pop("matin_village", None)
        self._avancer(v["heures"] * 3600)
        self._service(v["heures"])
        self._g("fatigue", 2.5 * v["heures"])
        p["alimentation"] = max(p["alimentation"], 60.0)          # repas pris au village
        if rations:
            self._payer_sur_place(f"Vivres au village de {v['nom']} ({rations} rations)", prix, "vie", force=True)
            cons = self.ae["consommables"]
            cons["provisions"] = cons.get("provisions", 0) + rations
        if v["sur_place"]:
            self._journal(f"Courses à {v['nom']} avant de rentrer de l'auberge" + (f" : {rations} rations" if rations else "") + ".", "info")
        else:
            hh, mm = int(v["heures"]), round((v["heures"] % 1) * 60)
            self._journal(f"Marche jusqu'à {v['nom']} ({v['km']:.1f} km) : repas sur place" + (f", {rations} rations rapportées" if rations else "")
                          + f". {hh} h{mm:02d} aller-retour.", "info")
        self.sauver()

    def regler_nuit_village(self, actif):
        v = self.village_proche()
        if actif and not (v and v["auberge"]):
            raise self.Erreur(f"Pas d'auberge accessible : le village doit être à {AUBERGE_MAX_KM:.0f} km au plus.")
        self.pil["nuit_village"] = bool(actif)
        self.sauver()


# ------------------------------------------------------------ jerricans
JERRICAN_L = 20.0
JERRICAN_VIDE_KG = 1.5
JERRICAN_PRIX_EUR = 15.0        # le bidon (avant coût de la vie)
DENSITE = {"AVGAS": 0.72, "UL91": 0.72, "JETA": 0.80}
VERSER_MIN_PAR_BIDON = 15
VERSER_FATIGUE_PAR_BIDON = 1.5


class JerricansMixin:
    """Carburant emporté en bidons de 20 L : acheté là où le carburant de l'avion est vendu, versé sur n'importe quel
    aérodrome où l'avion est posé. La seule limite est la masse (vérifiée avec le chargement au rituel de départ)."""

    def jerricans(self):
        j = self.ae.setdefault("jerricans", {"n": 0, "litres": 0.0})
        return j

    def masse_jerricans_kg(self):
        j = self.jerricans()
        return round(j["litres"] * DENSITE.get(self.avion()["carburant"], 0.72) + j["n"] * JERRICAN_VIDE_KG, 1)

    def _prix_carburant_local(self):
        ad = self.aerodrome_actuel()
        type_c = self.avion()["carburant"]
        if ad is not None and not self.carburant_dispo(ad.icao)["dispo"]:
            raise self.Erreur(f"Pas de {type_c} à {ad.icao} : impossible de remplir des jerricans ici.")
        prix = self.pays_info_ici()["carburant"].get(type_c)
        if prix is None and ad is not None and ad.icao in {e["icao"] for e in self.c["route"]["etapes"]}:
            prix = self.cat.pays_info("_default")["carburant"].get(type_c, 3.0) * 1.3
        if prix is None:
            raise self.Erreur(f"{type_c} indisponible dans ce pays.")
        return self.prix_carburant_ici(prix)

    def acheter_jerricans(self, nouveaux=0):
        """Ajoute `nouveaux` bidons et remplit tous les bidons à bord."""
        self._exiger("sol")
        nouveaux = max(0, min(40, int(nouveaux)))
        j = self.jerricans()
        n = j["n"] + nouveaux
        litres = round(n * JERRICAN_L - j["litres"], 1)
        if litres <= 0.05 and not nouveaux:
            raise self.Erreur("Aucun bidon à remplir : en ajouter.")
        prix = self._prix_carburant_local()
        limite = self.limite_carburant_ici()
        if limite is not None:
            if limite <= 0:
                raise self.Erreur("Pénurie de carburant ici aujourd'hui : attendre demain.")
            litres = min(litres, limite)
        cout_bidons = round(nouveaux * JERRICAN_PRIX_EUR * self.pays_info_ici().get("cout_vie", 1.0) ** 0.5, 2)
        cout = round(litres * prix + cout_bidons, 2)
        if self.c["tresorerie"] - cout < self.plafond_decouvert():
            raise self.Erreur(f"Fonds insuffisants : {cout:.0f} €.")
        type_c = self.avion()["carburant"]
        self._payer_sur_place(f"Jerricans : {self.fmt_vol(litres)} {type_c}" + (f" + {nouveaux} bidon(s)" if nouveaux else ""), cout, "carburant")
        j["n"], j["litres"] = n, round(j["litres"] + litres, 1)
        self._journal(f"Jerricans à bord : {n} bidon(s), {self.fmt_vol(j['litres'])} ({self.fmt_masse(self.masse_jerricans_kg())} à charger dans le sim).")
        self.sauver()

    def verser_jerricans(self, litres=None):
        """Transvase des bidons vers les réservoirs : 15 min et un peu de fatigue par bidon."""
        self._exiger("sol")
        j = self.jerricans()
        if j["litres"] <= 0.05:
            raise self.Erreur("Les jerricans sont vides.")
        caps = {r["id"]: r["capacite_l"] for r in self.avion()["reservoirs"]}
        place = {k: caps[k] - self.c["carburant_l"][k] for k in caps}
        tot_place = sum(place.values())
        v = min(j["litres"], tot_place, float(litres) if litres else j["litres"])
        if v <= 0.05:
            raise self.Erreur("Réservoirs pleins.")
        for k in caps:
            self.c["carburant_l"][k] = round(self.c["carburant_l"][k] + v * place[k] / tot_place, 2)
        j["litres"] = round(j["litres"] - v, 1)
        bidons = math.ceil(v / JERRICAN_L - 1e-6)
        minutes = bidons * VERSER_MIN_PAR_BIDON
        self._avancer(minutes * 60)
        self._service(minutes / 60)
        self._g("fatigue", VERSER_FATIGUE_PAR_BIDON * bidons)
        self._journal(f"{self.fmt_vol(v)} versés des jerricans dans les réservoirs ({bidons} bidon(s), {minutes} min).")
        self.sauver()

    def abandonner_jerricans_vides(self):
        self._exiger("sol")
        j = self.jerricans()
        pleins = math.ceil(j["litres"] / JERRICAN_L - 1e-6)
        vides = j["n"] - pleins
        if vides <= 0:
            raise self.Erreur("Aucun bidon vide.")
        j["n"] = pleins
        self._journal(f"{vides} bidon(s) vide(s) laissé(s) sur place.")
        self.sauver()
