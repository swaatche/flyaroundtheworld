"""§9.5 Maladie : le joueur choisit comment se soigner.

Quand la maladie tombe, le décollage est bloqué jusqu'au choix d'un traitement :
- repos seul : partout, durée ×1,3, risque d'aggravation chaque jour (grave non soignée : santé −5 par jour) ;
- médecin local : terrain avec hébergement ou village à distance de marche, durée ×1, soins payés ;
- hôpital : étapes fixes et terrains équipés (piste en dur + carburant), durée ×0,6, soins ×2 ;
- évacuation sanitaire : maladie grave sans hôpital sur place, ≈ 1,5 CRS (couverte par l'assurance santé), + 1 jour ;
- repartir malade : légère ou sérieuse, la maladie ne s'écoule que la nuit à mi-vitesse ; en vol fatigue ×1,5, santé −2/h,
  15 % d'aggravation par jour.
Modificateurs de durée : Confort/Premium ×0,8, kit sanitaire (infectieux) ×0,8, alimentation < 30 ×1,3, nuit dans l'avion ×1,5.
"""
import math
import random

from ..config import AVATAR

ORDRE_GRAVITE = ["légère", "sérieuse", "grave"]
SOINS_J = {"légère": 0, "sérieuse": 120, "grave": 400}          # € par jour de soins (avant coût de la vie)
PERTE_SANTE = {"légère": 10, "sérieuse": 25, "grave": 45}
JOURS_GRAVITE = {"légère": (1, 2), "sérieuse": (3, 7), "grave": (7, 21)}
FACTEUR = {"repos": 1.3, "medecin": 1.0, "hopital": 0.6, "evacuation": 0.6}
AGGRAVATION = {"repos": 0.08, "vol": 0.15}                      # par jour
EVACUATION_CRS = 1.5
VOL_FATIGUE, VOL_SANTE_H = 1.5, 2.0
NOMS = {"repos": "Repos seul", "medecin": "Médecin local", "hopital": "Hôpital", "evacuation": "Évacuation sanitaire",
        "vol": "Repartir malade"}


class MaladieMixin:
    # ------------------------------------------------------------ lieux
    def hopital_ici(self, ad=None):
        ad = ad or self.aerodrome_actuel()
        if ad is None:
            return False
        if ad.icao in {e["icao"] for e in self.c["route"]["etapes"]}:
            return True
        return bool(ad.dur and ad.carburant is not None)

    def _hopital_proche(self):
        ad = self.aerodrome_actuel()
        if ad is None:
            return None
        for a, d in sorted(self.cat.aerodromes.within(ad.lat, ad.lon, 400), key=lambda x: x[1]):
            if a.icao != ad.icao and self.hopital_ici(a):
                return {"icao": a.icao, "nom": a.nom, "nm": round(d)}
        return None

    def _medecin_ici(self):
        return self.logement_disponible() or self.village_proche() is not None

    # ------------------------------------------------------------ durées et coûts
    def _facteur_duree(self, mode):
        p, m = self.pil, self.pil["maladie"]
        f = FACTEUR[mode]
        if mode in ("repos", "medecin"):
            if self.logement_disponible() and p["standing"] in ("confort", "premium"):
                f *= 0.8
            if self.standing_nuit().get("nom") == "Dans l'avion":
                f *= 1.5
        if m["type"] == "infectieux" and self.ae["consommables"].get("kit_sanitaire", 0) > 0:
            f *= 0.8
        if p["alimentation"] < 30:
            f *= 1.3
        return f

    def _cout_soins(self, mode, jours):
        m = self.pil["maladie"]
        base = SOINS_J[m["gravite"]] * jours * self.pays_info_ici()["cout_vie"] * self.diff["cout_vie"]
        if mode == "hopital":
            return round(max(base * 2, 80 * jours * self.pays_info_ici()["cout_vie"]))   # même une maladie légère se paie à l'hôpital
        if mode == "evacuation":
            return round(base * 2 + EVACUATION_CRS * self.c["crs_ref"])
        if mode == "medecin":
            return round(max(base, 40 * self.pays_info_ici()["cout_vie"]))               # consultation au minimum
        return 0

    def options_soin(self):
        """Traitements possibles pour la maladie en cours : disponibilité, durée, coût, risque."""
        m = self.pil.get("maladie") if self.c else None
        if not m:
            return []
        reste = m.get("restant", m["jours"])
        assure = self.bu["assurance"].get("sante")
        out = []
        for mode in ("repos", "medecin", "hopital", "evacuation", "vol"):
            dispo, raison = True, None
            if mode == "medecin" and not self._medecin_ici():
                dispo, raison = False, "ni hébergement ni village à distance de marche"
            elif mode == "hopital" and not self.hopital_ici():
                h = self._hopital_proche()
                dispo, raison = False, (f"hôpital le plus proche : {h['icao']} ({h['nm']} NM)" if h else "aucun hôpital à portée")
            elif mode == "evacuation" and (m["gravite"] != "grave" or self.hopital_ici()):
                dispo, raison = False, ("réservée aux maladies graves" if m["gravite"] != "grave" else "hôpital sur place")
            elif mode == "vol" and m["gravite"] == "grave":
                dispo, raison = False, "vol interdit avec une maladie grave"
            jours = None if mode == "vol" else max(1, math.ceil(reste * self._facteur_duree(mode)))
            cout = 0 if mode == "vol" else self._cout_soins(mode, jours)
            couvert = bool(assure and cout and mode != "repos")
            if dispo and cout and not couvert and self.c["tresorerie"] - cout < self.plafond_decouvert():
                dispo, raison = False, "fonds insuffisants"
            out.append({"id": mode, "nom": NOMS[mode], "dispo": dispo, "raison": raison, "jours": jours + (1 if mode == "evacuation" else 0) if jours else None,
                        "cout": cout, "couvert": couvert, "risque": AGGRAVATION.get(mode, 0)})
        return out

    # ------------------------------------------------------------ choix du joueur
    def soigner(self, mode):
        self._exiger("sol")
        m = self.pil.get("maladie")
        if not m:
            raise self.Erreur("Le pilote n'est pas malade.")
        opt = next((o for o in self.options_soin() if o["id"] == mode), None)
        if opt is None:
            raise self.Erreur("Traitement inconnu.")
        if not opt["dispo"]:
            raise self.Erreur(f"{opt['nom']} impossible : {opt['raison']}.")
        m["choix"] = False
        m["soin"] = mode
        if mode == "vol":
            self._journal(f"Le pilote repart malade ({m['nom']}) : fatigue accrue en vol, risque d'aggravation.", "alerte")
            self.sauver()
            return
        if opt["cout"]:
            if opt["couvert"]:
                self._journal(f"{opt['nom']} : {opt['cout']} € pris en charge par l'assurance santé.")
            else:
                if mode == "medecin":   # médecin local : réglé sur place (liquide si le terrain l'exige)
                    self._payer_sur_place(f"{opt['nom']} : {m['nom']}", opt["cout"], "sante")
                else:                   # hôpital, évacuation : facturés, jamais bloqués faute de liquide
                    self._mouvement(f"{opt['nom']} : {m['nom']}", -opt["cout"], "sante")
        if m["type"] == "infectieux" and mode != "vol":
            self._consommer("kit_sanitaire")
        if mode == "evacuation":
            self._journal(f"Évacuation sanitaire vers l'hôpital le plus proche ({m['nom']}).", "alerte")
        self._arret_maladie(mode, opt["jours"])

    def _arret_maladie(self, mode, jours):
        """Jours d'arrêt en ellipse. Repos seul : la maladie peut s'aggraver ; devenue grave, le joueur choisit à nouveau."""
        m = self.pil["maladie"]
        debut = self.heure_locale()
        fait = 0
        for _ in range(jours):
            if not self.active:
                return
            self._avancer(24 * 3600)
            fait += 1
            if mode in ("hopital", "evacuation"):
                self._g("fatigue", -40)
                self.pil["alimentation"] = max(self.pil["alimentation"], 60.0)
            else:
                self._nuit_malade()
            if mode == "repos":
                if m["gravite"] == "grave":
                    self._g("sante", -5)
                if self._aggraver(AGGRAVATION["repos"]) and m["gravite"] == "grave":
                    m["choix"], m["soin"] = True, None    # devenue grave : nouveau choix (hôpital, évacuation…)
                    break
        self.c.setdefault("periodes", []).append({"debut": debut.date().isoformat(), "fin": self.heure_locale().date().isoformat(),
                                                  "type": "maladie", "texte": f"{NOMS[mode]} : {m['nom']}"})
        if self.c.get("segment"):
            self.c["segment"]["retard_subi_j"] = self.c["segment"].get("retard_subi_j", 0) + fait
        if self.active and not m.get("choix"):
            self._guerison()
        self.sauver()

    def _aggraver(self, p):
        m = self.pil["maladie"]
        if m["gravite"] == "grave" or random.random() >= p:
            return False
        nouvelle = ORDRE_GRAVITE[ORDRE_GRAVITE.index(m["gravite"]) + 1]
        lo, hi = JOURS_GRAVITE[nouvelle]
        m["gravite"] = nouvelle
        m["restant"] = m.get("restant", m["jours"]) + random.randint(lo, hi) // 2
        m["jours"] += random.randint(lo, hi) // 2
        self._g("sante", -(PERTE_SANTE[nouvelle] - PERTE_SANTE[ORDRE_GRAVITE[ORDRE_GRAVITE.index(nouvelle) - 1]]))
        self._moral(-5)
        self._notifier(f"{m['nom']} s'aggrave : maladie {nouvelle}.", "Pilote", "alerte")
        return True

    def _guerison(self):
        m = self.pil["maladie"]
        self.pil["maladie"] = None
        self._g("sante", 10 + 3 * m["jours"])
        self._contexte("maladie")
        self._journal(f"Guéri : {m['nom']}.", "succes")

    # ------------------------------------------------------------ maladie sans arrêt (repartir malade, choix en attente)
    def _maladie_nuit(self):
        """Nuit ordinaire d'un pilote malade qui n'est pas en arrêt : la maladie avance (mi-vitesse s'il vole)."""
        m = self.pil.get("maladie")
        if not m:
            return
        en_vol = m.get("soin") == "vol"
        m["restant"] = round(m.get("restant", m["jours"]) - (0.5 if en_vol else 1 / FACTEUR["repos"]), 2)
        if self._aggraver(AGGRAVATION["vol" if en_vol else "repos"]) and m["gravite"] == "grave":
            m["choix"], m["soin"] = True, None
            return
        if m["gravite"] == "grave":
            self._g("sante", -5)
        if m["restant"] <= 0:
            self._guerison()

    def _maladie_en_vol(self, heures):
        """Fin de leg d'un pilote malade : fatigue ×1,5 (appliquée en plus), santé −2 par heure de vol."""
        m = self.pil.get("maladie")
        if not m:
            return
        self._g("fatigue", (VOL_FATIGUE - 1) * AVATAR["fatigue_par_heure_vol"] * heures)
        self._g("sante", -VOL_SANTE_H * heures)
