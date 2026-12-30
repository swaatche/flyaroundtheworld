"""Banc d'essai : fait voler le moteur de campagne sans MSFS ni attente réelle.

Un faux simulateur produit la télémétrie (position, carburant, heure…) et applique les commandes renvoyées par le
moteur (réglage des réservoirs, de l'heure). L'horloge « temps réel » du moteur (time.monotonic) est remplacée par
une horloge pilotée, pour franchir instantanément les délais (immobilisation à l'arrivée, délais de grâce…).
"""
import time as _time_reel
from datetime import timedelta

from app import campaign as campagne_mod
from app.config import KG_PAR_LB
from app.data import LITRES_PAR_GALLON
from app.geo import haversine_nm, interpolate_gc
from app.sim.base import Telemetry


class Horloge:
    """Remplace le module time dans campaign.py : monotonic() avance seulement quand le banc le décide."""
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t

    def time(self):
        return _time_reel.time()

    def sleep(self, s):
        self.t += s


class FauxSim:
    def __init__(self, avion):
        self.avion = avion
        self.titre = avion["nom"]
        self.lat = self.lon = 0.0
        self.alt_ft = 0.0
        self.au_sol, self.moteur = True, False
        self.vs_kt, self.vz_fpm, self.g, self.rpm = 0.0, 0.0, 1.0, 0.0
        self.taux = 1.0
        self.zulu = None            # datetime UTC
        self.abs_s = 63_000_000_000.0
        self.tanks = {r["simvar"]: 0.0 for r in avion["reservoirs"]}
        self.chargement_lb = 0.0
        self.touchdown = None
        self.volets = 0
        self.ias_kt = 0.0
        self.volets_survitesse = None
        self.map_inhg = None
        self.evenements = []

    def tel(self):
        z = self.zulu
        return Telemetry(
            titre=self.titre, modele=self.titre, lat=self.lat, lon=self.lon, alt_ft=self.alt_ft,
            hauteur_sol_ft=0.0 if self.au_sol else self.alt_ft, au_sol=self.au_sol, vs_kt=self.vs_kt, ias_kt=self.ias_kt or self.vs_kt,
            vz_fpm=self.vz_fpm, g=self.g, moteur=self.moteur, rpm=self.rpm, temps_abs_s=self.abs_s, taux_sim=self.taux,
            zulu_s=z.hour * 3600 + z.minute * 60 + z.second, zulu_jour_annee=z.timetuple().tm_yday, zulu_mois=z.month, zulu_annee=z.year,
            reservoirs_gal=dict(self.tanks), touchdown_vz_fpm=self.touchdown, chargement_lb=self.chargement_lb,
            temp_c=15.0, vent_kt=8.0, visibilite_m=20000.0, precip=0, volets_index=self.volets,
            volets_survitesse=self.volets_survitesse, map_inhg=self.map_inhg, carburant_source="total",
        )

    def executer(self, cmds):
        for c in cmds or []:
            if c[0] == "reservoir":
                self.tanks[c[1]] = float(c[2])
            elif c[0] == "heure":
                pass   # l'heure est alignée par le banc
            else:
                self.evenements.append(c)

    def litres(self):
        return sum(self.tanks.values()) * LITRES_PAR_GALLON

    def bruler(self, litres):
        tot = self.litres()
        if tot <= 0:
            return
        k = max(0.0, (tot - litres) / tot)
        for s in self.tanks:
            self.tanks[s] *= k


class Banc:
    def __init__(self, moteur, horloge):
        self.m = moteur
        self.h = horloge
        self.sim = FauxSim(moteur.avion())

    # ------------------------------------------------------------ boucle
    def tick(self, n=1, dt=1.0):
        cmds = []
        for _ in range(n):
            self.sim.abs_s += dt * self.sim.taux
            self.sim.zulu += timedelta(seconds=dt * self.sim.taux)
            self.h.t += dt
            cmds = self.m.tick(self.sim.tel())
            self.sim.executer(cmds)
        return cmds

    def aligner(self):
        """Avion du sim posé à la position de la campagne, heure du sim = heure de l'appli."""
        pos = self.m.c["position"]
        self.sim.lat, self.sim.lon = pos["lat"], pos["lon"]
        self.sim.au_sol, self.sim.alt_ft, self.sim.vs_kt = True, 0.0, 0.0
        self.sim.zulu = self.m.horloge_actuelle().replace(microsecond=0)

    # ------------------------------------------------------------ actions
    def plein(self, litres=None):
        cap = sum(r["capacite_l"] for r in self.m.avion()["reservoirs"])
        self.m.acheter_carburant(cap if litres is None else litres)

    def preparer(self, dest=None):
        if self.m.c.get("controle_passeport"):   # frontière franchie au leg précédent : passeport présenté
            self.m.presenter_passeport()
        self.m.demarrer_rituel(dest, True)
        self.aligner()
        self.sim.chargement_lb = self.m.chargement_attendu()["total_kg"] / KG_PAR_LB
        for _ in range(12):            # l'appli règle les réservoirs toutes les 3 s
            self.tick(4)
            if self.m.c["rituel"] and self.m.c["rituel"]["pret"]:
                return True
        return False

    def voler(self, icao, vz_toucher=-150.0, vitesse_kt=None, pas_s=30.0, taux=1.0, pendant=None):
        """Décollage, croisière en grand cercle, toucher à vz_toucher, arrêt et coupure moteur."""
        av = self.m.avion()
        ad = self.m.cat.aerodromes.get(icao)
        v = vitesse_kt or av["vitesse_kt"]
        s = self.sim
        s.moteur, s.rpm = True, 2300.0
        self.tick(2)                     # mise en route : début du leg
        s.au_sol, s.vs_kt, s.alt_ft, s.vz_fpm = False, v, 500.0, 500.0
        s.taux = taux
        self.tick(1)
        while True:
            reste = haversine_nm(s.lat, s.lon, ad.lat, ad.lon)
            pas_nm = v * pas_s * taux / 3600.0
            if reste <= pas_nm:
                s.lat, s.lon = ad.lat, ad.lon
            else:
                s.lat, s.lon = interpolate_gc(s.lat, s.lon, ad.lat, ad.lon, pas_nm / reste)
            s.alt_ft = 3000.0 if reste > 10 else max(50.0, reste / 10 * 3000)
            s.vz_fpm = 0.0 if reste > 10 else -500.0
            s.bruler(av["conso_l_h"] * pas_s * taux / 3600.0)
            if pendant:
                pendant(self, reste)
            self.tick(1, dt=pas_s)
            if reste <= pas_nm:
                break
        # toucher
        s.taux = 1.0
        s.vz_fpm = vz_toucher
        self.tick(1)
        s.au_sol, s.alt_ft, s.touchdown, s.vz_fpm = True, 0.0, vz_toucher, 0.0
        self.tick(1)
        s.vs_kt, s.moteur, s.rpm = 0.0, False, 0.0
        self.tick(6)                     # immobile, moteur coupé : clôture du leg
        s.touchdown = None
        return self.m.c["phase"]

    def leg(self, icao=None, **kw):
        """Préparation + vol jusqu'à icao (prochaine escale par défaut)."""
        icao = icao or (self.m.prochaine_escale() or {}).get("icao")
        assert self.preparer(icao), [x for x in self.m.controles if not x["ok"]]
        return self.voler(icao, **kw)


def soigner_si_malade(m):
    while m.active and m.pil.get("maladie") and m.pil["maladie"].get("choix"):
        ops = {o["id"]: o for o in m.options_soin()}
        m.soigner(next(k for k in ("medecin", "hopital", "evacuation", "repos") if ops[k]["dispo"]))


def segment_complet(banc, max_legs=15):
    """Vole toutes les escales du segment jusqu'à l'étape fixe (repos et plein quand il le faut)."""
    m = banc.m
    i0 = m.c["etape_suivante"]
    for _ in range(max_legs):
        if m.c["etape_suivante"] != i0 or not m.active:
            return True
        if m.blocage_actif():
            m.attendre_blocage()
        soigner_si_malade(m)
        if m.pil["fatigue"] > 50 or not m.apte()[0]:
            m.se_reposer(1)
            soigner_si_malade(m)                      # une maladie peut tomber pendant la nuit
        pe = m.prochaine_escale()
        if not pe:
            return False
        ad = m.cat.aerodromes.get(pe["icao"])
        besoin = haversine_nm(m.c["position"]["lat"], m.c["position"]["lon"], ad.lat, ad.lon) / m.avion()["vitesse_kt"] * m.avion()["conso_l_h"] * 1.6
        if m.carburant_total() < besoin:
            try:
                banc.plein()
            except Exception:
                pass
        banc.leg(pe["icao"])
    return m.c["etape_suivante"] != i0


def installer_horloge():
    h = Horloge()
    campagne_mod.time = h
    return h
