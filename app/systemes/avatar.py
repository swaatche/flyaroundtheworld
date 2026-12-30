"""§9 L'avatar : santé, moral, fatigue, alimentation, standing, maladies, mort."""
import random
from datetime import timedelta

from ..config import AVATAR, ECONOMIE, TEMPS
from ..i18n import t
from ..saisons import risque_climatique

STANDINGS = {
    "spartiate": {"nom": "Spartiate", "texte": "Dortoir, camping, bivouac", "cout": 0.4, "recup": 35, "alim": 55, "moral": -2, "maladie": 2.0},
    "economique": {"nom": "Économique", "texte": "Hôtel bas de gamme", "cout": 1.0, "recup": 55, "alim": 70, "moral": 0, "maladie": 1.5},
    "confort": {"nom": "Confort", "texte": "Bon hôtel, bons repas", "cout": 2.0, "recup": 70, "alim": 85, "moral": 2, "maladie": 1.0},
    "premium": {"nom": "Premium", "texte": "Le meilleur disponible", "cout": 4.0, "recup": 85, "alim": 95, "moral": 4, "maladie": 0.6},
}
NUIT_AVION_RECUP = 30
VOL_FATIGUE_MALADE, VOL_SANTE_MALADE_H = 1.5, 2.0   # repartir malade (cf. maladie.py)
RATION_VOL_H = 2.0   # une ration n'est mangée en vol que sur un leg de plus de 2 h
GRAVITES = [("légère", 0.70, (1, 2), 0, 10, 5), ("sérieuse", 0.25, (3, 7), 120, 25, 10), ("grave", 0.05, (7, 21), 400, 45, 15)]
MALADIES = {"infectieux_fort": ["Fièvre tropicale", "Dengue", "Infection intestinale", "Paludisme"],
            "infectieux": ["Gastro-entérite", "Grippe", "Angine"],
            "froid": ["Coup de froid", "Hypothermie légère", "Bronchite"],
            "chaud": ["Coup de chaleur", "Déshydratation"]}


MAIN_FATIGUE = 1.25   # v0.8 : fatigue ×1,25 en croisière sans pilote automatique (vol à la main)
METEO_FATIGUE = 1.2
# v0.10 : stress du pilote — monte avec les vols durs (météo, nuit, pannes, atterrissages fermes, retard, clauses manquées),
# baisse avec les nuits (selon le standing), les jours de repos, les pauses et les objectifs réussis.
STRESS = {"depart": 20.0, "seuil": 60, "fort": 80, "fatigue_x": 1.15, "recup_x": 0.85}   # fatigue ×1,2 pendant la météo difficile (vent fort sous 3 000 ft sol, pluie, neige)


class AvatarMixin:
    @property
    def pil(self):
        p = self.c["pilote"]
        p.setdefault("stress", STRESS["depart"])   # parties d'avant la 0.10
        return p

    def _pilote_neuf(self):
        return {"fatigue": AVATAR["fatigue_depart"], "moral": 70.0, "sante": 95.0, "alimentation": 80.0, "standing": "economique",
                "maladie": None, "stress": STRESS["depart"], "service_h": 0.0, "service_jour": None, "jours_fatigue_haute": 0, "nuit_offerte": False}

    def _g(self, nom, delta):
        self.pil[nom] = round(max(0.0, min(100.0, self.pil[nom] + delta)), 4)   # 4 décimales : les petits incréments du suivi en direct ne doivent pas se perdre
        if nom == "sante" and self.pil["sante"] <= 0 and self.active:
            self._mort()

    def _moral(self, delta):
        self._g("moral", delta)

    def _stress(self, delta, cause=None):
        avant = self.pil["stress"]
        self._g("stress", delta)
        if cause and delta > 0:
            self._journal(f"Stress +{delta:.0f} : {cause}.")
        if avant < STRESS["fort"] <= self.pil["stress"]:
            self._journal(f"Stress {self.pil['stress']:.0f} : le pilote est à bout de nerfs. Nuits moins réparatrices, fatigue plus rapide en vol.", "alerte")

    def apte(self):
        p = self.pil
        if p["fatigue"] >= AVATAR["interdit"]:
            return False, f"Fatigue {p['fatigue']:.0f} : repos obligatoire."
        if p["sante"] < 30:
            return False, f"Santé {p['sante']:.0f} : soins ou repos nécessaires."
        if p["maladie"] and p["maladie"].get("soin") != "vol":
            return False, f"Malade : {p['maladie']['nom']}. Choisir un traitement (onglet Pilote)."
        return True, ""

    def regler_standing(self, standing):
        self._exiger()
        if standing not in STANDINGS:
            raise self.Erreur("Standing inconnu.")
        self.pil["standing"] = standing
        self._journal(f"Standing : {STANDINGS[standing]['nom']} (à partir de la prochaine nuit).")
        self.sauver()

    # ------------------------------------------------------------ service, vol
    def _service(self, heures):
        p = self.pil
        jour = self.heure_locale().date().isoformat()
        if p["service_jour"] != jour:
            p["service_jour"], p["service_h"] = jour, 0.0
        avant = p["service_h"]
        p["service_h"] += heures
        if avant <= TEMPS["service_max_h"] < p["service_h"]:
            self._g("fatigue", 10)
            self._moral(-5)
            self._journal(f"Temps de service dépassé ({p['service_h']:.1f} h aujourd'hui) : fatigue et moral en baisse.", "alerte")

    def facteurs_fatigue(self, heures, nuit, meteo_difficile, altitude_max):
        """Fatigue d'un leg de cette durée et multiplicateurs actifs : (fatigue, [(libellé, ×)])."""
        p = self.pil
        # sans escale, la fatigue s'emballe : x1,6 entre 3 et 4 h, x2 au-delà de 4 h
        h_eff = min(heures, 3.0) + 1.6 * max(0.0, min(heures, 4.0) - 3.0) + 2.0 * max(0.0, heures - 4.0)
        f = AVATAR["fatigue_par_heure_vol"] * h_eff * (1 + 0.1 * heures)
        mult = []
        if heures > 3:
            mult.append(("vol de plus de 3 h sans escale", None))
        if nuit:
            mult.append(("vol de nuit", 1.3))
        if meteo_difficile:
            mult.append(("météo difficile", METEO_FATIGUE))
        if p["alimentation"] < 20:
            mult.append(("pilote affamé", 1.5))
        if altitude_max > 10000 and not self.a_equipement("oxygene"):
            mult.append(("au-dessus de 10 000 ft sans oxygène", 1.4))
        if p.get("stress", 0) >= STRESS["seuil"]:
            mult.append(("pilote stressé", STRESS["fatigue_x"]))
        for _, m in mult:
            f *= m or 1
        return f, mult

    # ------------------------------------------------------------ météo difficile : fatigue ×1,2 seulement pendant qu'elle dure
    def _fatigue_meteo_init(self, leg):
        """Leg commencé avant ce suivi : la part météo déjà appliquée (×1,2 sur tout le leg) est gardée telle quelle."""
        if "fatigue_meteo" in leg:
            return
        ap = leg.get("applique") or {}
        f_sans, _ = self.facteurs_fatigue(leg.get("secondes_sim", 0) / 3600, leg.get("nuit"), False, leg.get("alt_max", 0))
        deja = leg.get("meteo_difficile") and not self.pil.get("maladie")
        leg["fatigue_meteo"] = max(0.0, ap.get("fatigue", 0.0) - f_sans) if deja else 0.0

    def _fatigue_meteo(self, leg, dt):
        """Pendant dt secondes de météo difficile : 20 % de la fatigue gagnée sur ce laps de temps, en plus."""
        self._fatigue_meteo_init(leg)
        h1 = leg["secondes_sim"] / 3600
        h0 = max(0.0, h1 - dt / 3600)
        f1, _ = self.facteurs_fatigue(h1, leg.get("nuit"), False, leg.get("alt_max", 0))
        f0, _ = self.facteurs_fatigue(h0, leg.get("nuit"), False, leg.get("alt_max", 0))
        leg["fatigue_meteo"] += (METEO_FATIGUE - 1) * max(0.0, f1 - f0)

    def _fatigue_main(self, leg, dt):
        """Pendant dt secondes de croisière à la main : 25 % de la fatigue gagnée sur ce laps de temps, en plus."""
        h1 = leg["secondes_sim"] / 3600
        h0 = max(0.0, h1 - dt / 3600)
        f1, _ = self.facteurs_fatigue(h1, leg.get("nuit"), False, leg.get("alt_max", 0))
        f0, _ = self.facteurs_fatigue(h0, leg.get("nuit"), False, leg.get("alt_max", 0))
        leg["fatigue_main"] = leg.get("fatigue_main", 0.0) + (MAIN_FATIGUE - 1) * max(0.0, f1 - f0)

    def tendances_pilote(self):
        """Ce qui fait bouger les jauges du pilote en ce moment, pour des flèches sans valeur :
        {jauge: {sens: +1 hausse | -1 baisse, niveau: 1 faible · 2 moyen · 3 fort, causes: [texte]}} (jauges immobiles absentes)."""
        p, c = self.pil, self.c
        out = {}

        def pousse(jauge, sens, niveau, cause):
            t = out.setdefault(jauge, {"sens": sens, "niveau": 0, "causes": []})
            t["niveau"] = max(t["niveau"], niveau)
            t["causes"].append(cause)

        leg = c.get("leg") if c["phase"] == "vol" else None
        m = p.get("maladie")
        if leg:
            h = leg["secondes_sim"] / 3600
            # rythme actuel de la fatigue (par heure) : base, emballement des longs legs, multiplicateurs
            _, mult = self.facteurs_fatigue(h, leg["nuit"], leg.get("meteo_active", False), leg["alt_max"])
            k = 1.0
            for _, x in mult:
                k *= x or 1
            long = 2.0 if h > 4 else 1.6 if h > 3 else 1.0
            malade = 1.5 if m and m.get("soin") == "vol" else 1.0
            rythme = AVATAR["fatigue_par_heure_vol"] * (1 + 0.2 * h) * long * k * malade
            niveau = 1 if rythme < 13 else 2 if rythme < 20 else 3
            pousse("fatigue", 1, niveau, "Vol en cours : la fatigue monte en direct, de plus en plus vite avec la durée du leg.")
            facteurs = out["fatigue"].setdefault("facteurs", [])   # affichés en clair dans le panneau de vol
            for lib, x in mult:
                if lib == "météo difficile" and (leg.get("meteo_actuelles") or leg.get("meteo_causes")):
                    lib = "météo difficile (" + ", ".join(leg.get("meteo_actuelles") or leg["meteo_causes"]) + ")"
                    if leg.get("meteo_reste_s", 0) > 0:   # condition passée : la pénalité s'éteint dans quelques minutes
                        lib += f" · encore {max(1, round(leg['meteo_reste_s'] / 60))} min"
                facteurs.append({"texte": lib, "x": x or long})
                pousse("fatigue", 1, niveau, f"{lib[0].upper()}{lib[1:]} : " + (f"fatigue ×{str(x).replace('.', ',')}." if x else "la fatigue s'emballe (×1,6 entre 3 et 4 h, ×2 au-delà)."))
            if leg.get("main_active"):
                pousse("fatigue", 1, niveau, "Vol à la main (sans pilote automatique) en croisière : fatigue ×1,25.")
                facteurs.append({"texte": "vol à la main", "x": MAIN_FATIGUE})
            if malade > 1:
                pousse("fatigue", 1, niveau, "Pilote malade : fatigue ×1,5 en vol.")
                facteurs.append({"texte": "pilote malade", "x": 1.5})
            ap = leg.get("applique") or {}
            if not (ap.get("ration") or (self.ae["consommables"].get("provisions", 0) > 0 and h <= RATION_VOL_H)):
                pousse("alimentation", -1, 2 if h > 3 else 1, "Vol en cours : le pilote a faim" + (" ; après 3 h, la faim va deux fois plus vite." if h > 3 else "."))
                pousse("alimentation", -1, 2 if h > 3 else 1, "Sur un leg de plus de 2 h, une ration est mangée en vol s'il reste des provisions à bord."
                       if self.ae["consommables"].get("provisions", 0) > 0 else "Aucune provision à bord : pas de ration en vol.")
            if malade > 1:
                pousse("sante", -1, 1, "Vol malade : santé −2 par heure de vol.")
        if leg and leg.get("meteo_active"):
            pousse("stress", 1, 2, "Météo difficile en vol : stress à l'arrivée du leg.")
        if leg and leg.get("panne"):
            pousse("stress", 1, 2, "Panne pendant ce leg : stress à l'arrivée.")
        r = self.retard_actuel() if c.get("planning") else 0
        if r >= 1:
            pousse("stress", 1, 2 if r >= 2 else 1, f"{r} jour{'s' if r > 1 else ''} de retard sur le planning : le stress monte chaque jour.")
        if p.get("stress", 0) >= STRESS["fort"]:
            pousse("fatigue", 1, 1, "Stress très élevé : nuits moins réparatrices (×0,85).")
        if p["alimentation"] < 20:
            pousse("sante", -1, 1, "Pilote affamé (alimentation sous 20) : la santé baisse chaque nuit et ne récupère pas.")
        if m and not (m.get("soin") == "vol" and leg):
            pousse("sante", -1, 2 if m["gravite"] == "grave" else 1, f"Malade ({m['nom']}, {m['gravite']})" + (" : santé −5 par jour tant qu'elle n'est pas soignée." if m["gravite"] == "grave" else " : se soigner depuis l'onglet Pilote."))
        return out

    def _pilote_vol(self, heures, leg, fin=False):
        """Jauges du pilote en vol, en direct : à chaque relevé, on applique la part acquise depuis le relevé précédent
        (même calcul qu'en fin de leg, donc même total à l'arrivée). Fatigue (durée, nuit, météo, faim, altitude, maladie),
        alimentation (ration mangée en vol sur un leg de plus de 2 h s'il reste des provisions), santé (vol malade)."""
        ap = leg.setdefault("applique", {"fatigue": 0.0, "alimentation": 0.0, "sante": 0.0, "ration": False})
        provisions = self.ae["consommables"].get("provisions", 0) > 0
        if heures > RATION_VOL_H and not ap["ration"] and self._consommer("provisions"):
            ap["ration"] = True   # long leg : une ration mangée en vol, la faim accumulée est compensée
        self._fatigue_meteo_init(leg)
        f, _ = self.facteurs_fatigue(heures, leg.get("nuit"), False, leg.get("alt_max", 0))
        f += leg["fatigue_meteo"]   # météo difficile : comptée seulement pendant qu'elle a duré
        f += leg.get("fatigue_main", 0.0)   # vol à la main en croisière : compté seulement pendant qu'il a duré
        malade = bool(self.pil.get("maladie"))
        cibles = {"fatigue": f + ((VOL_FATIGUE_MALADE - 1) * AVATAR["fatigue_par_heure_vol"] * heures if malade else 0),
                  "sante": -VOL_SANTE_MALADE_H * heures if malade else 0.0}
        faim = -8 * min(heures, 3.0) - 16 * max(0.0, heures - 3.0)   # long vol : faim deux fois plus vite
        # avec des provisions à bord, la faim n'est comptée qu'à l'arrivée d'un leg court (moins de 2 h)
        cibles["alimentation"] = 0.0 if ap["ration"] or (provisions and not fin and heures <= RATION_VOL_H) else faim
        for k, v in cibles.items():
            d = v - ap[k]
            if abs(d) > 1e-9:
                self._g(k, d)
                ap[k] = v

    def _avatar_fin_leg(self, heures, nuit, meteo_difficile, altitude_max, leg=None):
        p = self.pil
        leg = leg if leg is not None else {}
        leg.update(nuit=nuit, meteo_difficile=meteo_difficile, alt_max=altitude_max)
        self._pilote_vol(heures, leg, fin=True)   # reste à appliquer (tout, si le suivi en direct n'a pas tourné)
        if heures > 3:
            self._journal(f"Vol de {heures:.1f} h sans escale : fatigue {p['fatigue']:.0f}.", "alerte" if p["fatigue"] >= AVATAR["alerte"] else "info")
        if p["fatigue"] > 80:
            p["lendemain_difficile"] = True   # arrivé épuisé : la nuit suivante récupère moins
        # stress du leg : météo, nuit, longue durée, panne
        d, causes = 0.0, []
        for ok, v, lib in ((meteo_difficile, 4, "météo difficile"), (nuit, 2, "vol de nuit"), (heures > 3, 3, "leg de plus de 3 h"), (leg.get("panne"), 4, "panne en vol")):
            if ok:
                d += v; causes.append(lib)
        if d:
            self._stress(d, ", ".join(causes))
        self._service(heures)

    def pause(self, heures=2):
        """Pause en escale : le temps passe, le pilote souffle et mange si l'escale le permet."""
        self._exiger("sol")
        heures = max(1, min(6, int(heures)))
        ad = self.aerodrome_actuel()
        self._avancer(heures * 3600)
        self._g("fatigue", -4 * heures)
        repas = round(12 * self.pays_info_ici()["cout_vie"], 2)
        sur_place = bool(ad and ad.carburant is not None) and self.peut_payer_sur_place(repas)   # sans liquide : pas de repas acheté
        if sur_place or self._consommer("provisions"):
            self._g("alimentation", 12 * heures)
            if sur_place:
                self._payer_sur_place(f"Repas à {ad.icao}", repas, "vie")
        self._moral(1)
        self._g("stress", -1.5 * heures)
        self._journal(f"Pause de {heures} h à {ad.icao if ad else '?'} : fatigue {self.pil['fatigue']:.0f}, alimentation {self.pil['alimentation']:.0f}.")
        self.sauver()

    # ------------------------------------------------------------ nuits
    def se_reposer(self, nuits=1):
        self._exiger("sol")
        nuits = max(1, min(14, int(nuits)))
        bilan = []
        for k in range(nuits):
            if not self.active:
                break
            loc = self.heure_locale()
            reveil = loc.replace(hour=TEMPS["heure_reveil"], minute=0, second=0, microsecond=0)
            while reveil < loc + timedelta(hours=TEMPS["nuit_min_h"]):
                reveil += timedelta(days=1)
            self._avancer((reveil - loc).total_seconds())
            bilan.append(self._nuit(aller=k == 0, retour=k == nuits - 1))   # auberge : une seule marche aller et retour
            if k >= 1:
                self._g("stress", -6)   # journée sans voler
            if k >= 1 or nuits > 1:
                self.c["jours_repos_volontaire"] = self.c.get("jours_repos_volontaire", 0) + (1 if k >= 1 else 0)
        self._journal(f"{nuits} nuit(s) de repos. Fatigue {self.pil['fatigue']:.0f}, santé {self.pil['sante']:.0f}.")
        self.sauver()
        return bilan

    def _nuit(self, aller=True, retour=True):
        p = self.pil
        st = self.standing_nuit()   # sans logement sur place : nuit dans l'avion
        sans_logement = not self.logement_disponible()
        auberge = sans_logement and st.get("auberge")     # auberge du village : payée, repas compris, marche aller-retour
        ad = self.aerodrome_actuel()
        pays = self.pays_info_ici()
        cout = round(ECONOMIE["base_hebergement"] * pays["cout_vie"] * st["cout"] * self.diff["cout_vie"], 2)
        if (not sans_logement or auberge) and not p.get("nuit_offerte") and not self.peut_payer_sur_place(cout, force=bool(auberge)):
            # liquide uniquement ici et pas assez en poche : pas d'hôtel ni d'auberge, nuit dans l'avion
            from .ravitaillement import NUIT_AVION
            self._notifier(t("liquide.nuit_avion", icao=ad.icao if ad else "?", devise=self.devise_ici()), t("liquide.source"), "alerte")
            st, sans_logement, auberge = NUIT_AVION, True, False
        if p.get("nuit_offerte"):
            p["nuit_offerte"] = False
            self._journal("Nuit offerte par l'aéroclub.", "succes")
        elif not sans_logement or auberge:
            self._payer_sur_place(f"Nuit à {ad.icao if ad else '?'} ({st['nom']})", cout, "vie", force=bool(auberge))
        if sans_logement and not auberge:
            if self._consommer("provisions"):
                alim_cible = st["alim"]
                self._journal(f"Nuit dans l'avion à {ad.icao if ad else '?'} (pas d'hébergement) : repas pris sur les provisions.")
            else:
                alim_cible = 15
                self._journal(f"Nuit dans l'avion à {ad.icao if ad else '?'} sans provisions : le pilote a faim.", "alerte")
        else:
            alim_cible = st["alim"]
        p["alimentation"] = max(p["alimentation"], alim_cible) if alim_cible > p["alimentation"] else round((p["alimentation"] + alim_cible) / 2, 1)
        recup = st["recup"] * (1.0 if p["alimentation"] >= 50 else 0.7) * (0.7 if p["moral"] < 30 else 1.0) * (0.8 if p["sante"] < 50 else 1.0)
        if p.pop("lendemain_difficile", False):
            recup *= 0.8
            self._journal("Arrivé épuisé la veille : nuit moins réparatrice.", "alerte")
        if p["stress"] >= STRESS["fort"]:
            recup *= STRESS["recup_x"]
        self._g("fatigue", -recup)
        self._moral(st["moral"] - (2 if p["stress"] >= STRESS["seuil"] else 0))
        self._g("stress", -st["recup"] / 6)   # spartiate −6 … premium −14
        if not p["maladie"] and p["alimentation"] >= 20:   # affamé : la nuit ne répare rien
            self._g("sante", 5 if st["cout"] >= 2 else 3)
        if p["fatigue"] > 80:
            p["jours_fatigue_haute"] += 1
            if p["jours_fatigue_haute"] >= 2:
                self._g("sante", -3)
        else:
            p["jours_fatigue_haute"] = 0
        p.pop("matin_village", None)
        if auberge:
            v = self.village_proche()
            # marche le premier soir vers le village et le dernier matin vers l'avion (rien entre deux nuits à l'auberge)
            h = round((int(aller) + int(retour)) * v["km"] / 4.0, 2) if v else 0
            if v:
                p["matin_village"] = ad.icao if ad else None   # au réveil : déjà au village, courses possibles sans marche
            if h:
                self._avancer(h * 3600)
                self._journal(f"Nuit à l'auberge de {v['nom']} : {int(h)} h {round((h % 1) * 60):02d} de marche"
                              + (" aller-retour." if aller and retour else " pour y aller." if aller else " pour rentrer à l'avion."))
        if p["maladie"]:
            self._maladie_nuit()
            return None
        return self._tirage_maladie()

    def _nuit_malade(self):
        """Nuit d'arrêt maladie : à l'hébergement du terrain ; sans hébergement, à l'auberge du village tout proche
        s'il y en a une, sinon dans l'avion sur les provisions (ou le ventre vide)."""
        from .ravitaillement import AUBERGE
        pays = self.pays_info_ici()
        p = self.pil
        if self.logement_disponible():
            st = STANDINGS[p["standing"]]
            lieu = "Hébergement (arrêt maladie)"
        else:
            v = self.village_proche()
            st = AUBERGE if (v and v["auberge"]) else None
            lieu = f"Auberge de {v['nom']} (arrêt maladie)" if st else None
        cout = round(ECONOMIE["base_hebergement"] * pays["cout_vie"] * st["cout"] * self.diff["cout_vie"], 2) if st else 0
        if st and not self.peut_payer_sur_place(cout, force=not self.logement_disponible()):
            st = None   # pas assez de liquide : nuit dans l'avion
        if st:
            self._payer_sur_place(lieu, cout, "vie", force=not self.logement_disponible())
            p["alimentation"] = max(p["alimentation"], st["alim"])
            self._g("fatigue", -st["recup"] * 0.6)
            return
        if self._consommer("provisions"):
            p["alimentation"] = max(p["alimentation"], 50.0)
        else:
            p["alimentation"] = min(p["alimentation"], 15.0)
            self._journal("Malade dans l'avion sans provisions : le pilote a faim.", "alerte")
        self._g("fatigue", -NUIT_AVION_RECUP * 0.6)

    def _tirage_maladie(self):
        p = self.pil
        if p["maladie"]:
            return None
        pos = self.c["position"]
        pays = self.pays_info_ici()
        st = self.standing_nuit()
        inf = pays.get("risque_infectieux", 0.05)
        if inf > 0.05 and self._consommer("kit_sanitaire"):
            inf *= 0.5
        clim = risque_climatique(pos["lat"], pos["lon"], self.horloge().month)
        if self.a_equipement("kit_froid") or self.a_equipement("kit_desert"):
            clim *= 0.5
        mult = st["maladie"] * (1.5 if p["fatigue"] > 70 else 1.0) * (1.3 if p["alimentation"] < 30 else 1.0) * self.diff["maladie"]
        for type_, r in (("infectieux", inf), ("climatique", clim)):
            if random.random() < r * mult * 0.35:
                return self.tomber_malade(type_)
        return None

    def tomber_malade(self, type_="infectieux", gravite=None):
        tirage = random.random()
        acc = 0
        g = GRAVITES[0]
        for cand in GRAVITES:
            acc += cand[1]
            if tirage <= acc:
                g = cand
                break
        if gravite:
            g = next(x for x in GRAVITES if x[0] == gravite)
        nom, _, (jmin, jmax), soins_j, perte_sante, perte_moral = g
        jours = random.randint(jmin, jmax)
        if type_ == "infectieux":
            liste = MALADIES["infectieux_fort"] if self.pays_info_ici().get("risque_infectieux", 0) >= 0.08 else MALADIES["infectieux"]
        else:
            liste = MALADIES["froid"] if abs(self.c["position"]["lat"]) > 45 else MALADIES["chaud"]
        m = {"nom": random.choice(liste), "gravite": nom, "jours": jours, "restant": jours, "type": type_, "choix": True, "soin": None}
        self.pil["maladie"] = m
        self._g("sante", -perte_sante)
        self._moral(-perte_moral)
        self._notifier(f"Malade : {m['nom']} ({nom}), environ {jours} jour(s). Choisir un traitement (onglet Pilote).", "Pilote", "alerte")
        self._marquer_dramatique()
        self._stars_evenement("maladie")
        return m

    def _avatar_jour(self):
        """Effets quotidiens (changement de date de campagne)."""
        p = self.pil
        if p["alimentation"] < 20:
            self._g("sante", -5)
        self._g("alimentation", -6)
        retard = self.retard_actuel() if self.c.get("planning") else 0
        if retard >= 2:
            self._stress(3, f"{retard} jours de retard sur le planning")
        elif retard == 1:
            self._g("stress", 1)

    def _mort(self):
        self._notifier("Le pilote n'a pas survécu. Ses followers rendent hommage à son tour du monde.", "Pilote", "alerte")
        self._stars_evenement("mort")
        self._terminer("morte", "Mort du pilote (santé à zéro)")
