"""Simulateur bouchon : un avion fictif pilotable depuis le panneau de dev, pour coder sans MSFS."""
import math
import random
import time
from datetime import datetime, timedelta, timezone

from ..geo import bearing_deg, haversine_nm, interpolate_gc
from .base import SimBackend, Telemetry


class MockBackend(SimBackend):
    nom = "Bouchon (sans MSFS)"

    def __init__(self):
        self.titre = "Cessna 152 Asobo"
        self.lat, self.lon = 50.8172, 3.2047
        self.alt_ft = self.sol_ft = 0.0
        self.au_sol = True
        self.moteur = False
        self.vs_kt = 0.0
        self.vz = 0.0
        self.g = 1.0
        self.taux = 1.0
        self.slew = False
        self.crash = False
        self.conso_l_h = 23.0
        self.croisiere_kt = 95.0
        self.tanks = {}
        self.zulu = datetime.now(timezone.utc).replace(microsecond=0)
        self.abs_s = 63_000_000_000.0
        self.vol = None          # {dest_lat, dest_lon, phase, depart}
        self.touchdown = None
        self._t = time.monotonic()
        self.temp_c, self.vent_kt, self.visibilite_m, self.precip = 15.0, 8.0, 20000.0, 2
        self.chargement_lb, self.masse_vide_lb, self.masse_max_lb = 0.0, 1650.0, 2550.0
        self.evenements_recus = []

    @property
    def connecte(self):
        return True

    def connecter(self):
        return True

    def set_reservoirs_suivis(self, simvars):
        for s in simvars:
            self.tanks.setdefault(s, 0.0)
        for s in list(self.tanks):
            if s not in simvars:
                del self.tanks[s]

    # --- commandes du panneau de dev ---
    def cmd(self, action, **kw):
        if action == "moteur_on":
            if sum(self.tanks.values()) > 0:
                self.moteur = True
        elif action == "moteur_off":
            self.moteur = False
            self.vol = None
            self.vs_kt = 0.0
        elif action == "voler_vers":
            if self.moteur and self.au_sol:
                self.vol = {"lat": kw["lat"], "lon": kw["lon"], "phase": "roulage", "t": 0.0,
                            "lat0": self.lat, "lon0": self.lon,
                            "dist": haversine_nm(self.lat, self.lon, kw["lat"], kw["lon"])}
        elif action == "taux":
            self.taux = float(kw.get("valeur", 1))
        elif action == "titre":
            self.titre = kw.get("valeur", "")
        elif action == "crash":
            self.crash = True
            self.moteur = False
            self.vol = None
        elif action == "teleporter":
            self.lat, self.lon = kw["lat"], kw["lon"]
            self.crash = False
            self.au_sol, self.alt_ft, self.vs_kt = True, 0.0, 0.0
        elif action == "slew":
            self.slew = not self.slew
        elif action == "meteo":
            mauvais = self.precip == 2
            self.precip, self.vent_kt, self.visibilite_m = (4, 30.0, 2500.0) if mauvais else (2, 8.0, 20000.0)
        elif action == "chargement":   # kg
            self.chargement_lb = float(kw.get("valeur", 0)) / 0.45359237
        elif action == "ajout_carb":   # test : carburant ajouté hors appli (menu du sim)
            for k in self.tanks:
                self.tanks[k] += 5.0
        elif action == "toucher_dur":
            self.toucher_force = -900.0

    # --- dynamique très simplifiée ---
    def _step(self):
        now = time.monotonic()
        dt_reel = min(1.0, now - self._t)
        self._t = now
        dt = dt_reel * self.taux
        self.abs_s += dt
        self.zulu += timedelta(seconds=dt)
        self.g = 1.0 + random.uniform(-0.03, 0.03)
        self.touchdown = None
        if self.moteur:
            self._bruler(dt)
        v = self.vol
        if not v:
            return
        v["t"] += dt
        if v["phase"] == "roulage":
            self.vs_kt = 12
            if v["t"] > 60:
                v["phase"] = "montee"
                self.au_sol = False
        elif v["phase"] in ("montee", "croisiere", "descente"):
            restant = haversine_nm(self.lat, self.lon, v["lat"], v["lon"])
            self.vs_kt = self.croisiere_kt
            avance = self.vs_kt * dt / 3600.0
            if restant <= avance + 0.05:
                self.lat, self.lon = v["lat"], v["lon"]
            else:
                self.cap = bearing_deg(self.lat, self.lon, v["lat"], v["lon"])
                self.lat, self.lon = interpolate_gc(self.lat, self.lon, v["lat"], v["lon"], avance / restant)
            cible = 4500.0 if restant > 15 else max(0.0, restant / 15 * 4500)
            self.vz = max(-600.0, min(600.0, (cible - self.alt_ft) * 2))
            self.alt_ft = max(0.0, self.alt_ft + self.vz * dt / 60)
            if restant < 0.3 or (restant < 3 and self.alt_ft < 20):
                v["phase"] = "roulage_arrivee"
                v["t"] = 0.0
                self.au_sol = True
                self.alt_ft = 0.0
                self.touchdown = getattr(self, "toucher_force", None) or -random.uniform(120, 520)
                self.toucher_force = None
                self.vz = 0.0
                self.g = 1.0 + abs(self.touchdown) / 1000
        elif v["phase"] == "roulage_arrivee":
            self.vs_kt = 10 if v["t"] < 40 else 0
            if v["t"] >= 40:
                self.vol = None

    def _bruler(self, dt):
        brule_gal = self.conso_l_h * dt / 3600 / 3.785411784
        total = sum(self.tanks.values())
        if total <= 0:
            self.moteur = False
            return
        for k in self.tanks:
            self.tanks[k] = max(0.0, self.tanks[k] - brule_gal * self.tanks[k] / total)

    def lire(self):
        self._step()
        z = self.zulu
        return Telemetry(
            titre=self.titre, modele="MOCK", lat=self.lat, lon=self.lon, alt_ft=self.alt_ft,
            hauteur_sol_ft=self.alt_ft, au_sol=self.au_sol, vs_kt=self.vs_kt, ias_kt=self.vs_kt,
            vz_fpm=self.vz, g=self.g, moteur=self.moteur, rpm=2300 if self.moteur else 0,
            temps_abs_s=self.abs_s, taux_sim=self.taux, slew=self.slew, crash=self.crash,
            zulu_s=z.hour * 3600 + z.minute * 60 + z.second, zulu_jour_annee=z.timetuple().tm_yday,
            zulu_mois=z.month, zulu_annee=z.year, reservoirs_gal=dict(self.tanks),
            touchdown_vz_fpm=self.touchdown, cap_deg=getattr(self, "cap", 0.0),
            huile_temp_f=190.0 if self.moteur else 60.0, cht_f=380.0 if self.moteur else 60.0,
            volets_index=0, volets_positions=4, pa_actif=False,
            temp_c=self.temp_c - self.alt_ft / 1000 * 2, vent_kt=self.vent_kt, visibilite_m=self.visibilite_m, precip=self.precip,
            chargement_lb=self.chargement_lb, masse_max_lb=self.masse_max_lb,
            masse_totale_lb=self.masse_vide_lb + self.chargement_lb + sum(self.tanks.values()) * 6.0,
        )

    def lire_fiche(self):
        return {"titre": self.titre, "modele": "MOCK", "type_atc": "MOCK", "nb_moteurs": 1, "type_moteur": 0,
                "lb_par_gal": 6.0, "croisiere_kt": 140.0, "croisiere_alt_ft": 9000.0, "montee_kt": 90.0,
                "vs0_kt": 50.0, "vs1_kt": 56.0, "vne_kt": 190.0, "rpm_max": 2700.0, "train_rentrant": 1,
                "masse_vide_lb": 1950.0, "masse_max_lb": 3100.0, "fuel_moderne": 1, "capacite_totale_gal": 88.0,
                "reservoirs": [{"simvar": "FUELSYSTEM TANK QUANTITY:1", "capacite_gal": 44.0, "nom": "Réservoir 1"},
                               {"simvar": "FUELSYSTEM TANK QUANTITY:2", "capacite_gal": 44.0, "nom": "Réservoir 2"}]}

    def regler_reservoir(self, simvar, gallons):
        self.tanks[simvar] = float(gallons)

    def evenement(self, nom, valeur=0):
        self.evenements_recus.append((nom, valeur))
        if nom == "TOGGLE_ENGINE1_FAILURE":
            self.moteur_en_panne = not getattr(self, "moteur_en_panne", False)

    def regler_heure(self, annee, jour_annee, heure_zulu, minute_zulu=None, secondes_zero=False):
        if annee is None or jour_annee is None:
            base = self.zulu.replace(hour=0, minute=0, second=0)
        else:
            base = datetime(int(annee), 1, 1, tzinfo=timezone.utc) + timedelta(days=int(jour_annee) - 1)
        self.zulu = base.replace(hour=int(heure_zulu), minute=int(minute_zulu) if minute_zulu is not None else self.zulu.minute, second=0)
