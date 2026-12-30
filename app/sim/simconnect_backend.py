"""Backend MSFS 2024 via Python-SimConnect (pip install SimConnect). Windows uniquement.

Toutes les variables lues sont déclarées dans VARS : (nom SimConnect, unité).
Lancer tools/diagnostic_simconnect.py pour vérifier chaque variable sur ton poste.
"""
import logging
import threading
import time

from .base import SimBackend, Telemetry

log = logging.getLogger("tdm.simconnect")

VARS = {
    "titre": (b"TITLE", b"String"),
    "modele": (b"ATC MODEL", b"String"),
    "lat": (b"PLANE LATITUDE", b"Degrees"),
    "lon": (b"PLANE LONGITUDE", b"Degrees"),
    "alt_ft": (b"PLANE ALTITUDE", b"Feet"),
    "hauteur_sol_ft": (b"PLANE ALT ABOVE GROUND", b"Feet"),
    "au_sol": (b"SIM ON GROUND", b"Bool"),
    "vs_kt": (b"GROUND VELOCITY", b"Knots"),
    "ias_kt": (b"AIRSPEED INDICATED", b"Knots"),
    "vz_fpm": (b"VERTICAL SPEED", b"Feet per minute"),
    "g": (b"G FORCE", b"GForce"),
    "moteur": (b"GENERAL ENG COMBUSTION:1", b"Bool"),
    "rpm": (b"GENERAL ENG RPM:1", b"Rpm"),
    "map_inhg": (b"RECIP ENG MANIFOLD PRESSURE:1", b"inHg"),
    "rpm_max_sim": (b"MAX RATED ENGINE RPM", b"Rpm"),            # limite du moteur selon l'avion chargé dans le sim
    "volets_survitesse": (b"FLAP SPEED EXCEEDED", b"Bool"),       # le sim juge lui-même la vitesse max volets sortis
    "survitesse": (b"OVERSPEED WARNING", b"Bool"),               # vitesse au-delà de la VNE (trait rouge), jugée par le sim
    "temps_abs_s": (b"ABSOLUTE TIME", b"Seconds"),
    "taux_sim": (b"SIMULATION RATE", b"Number"),
    "slew": (b"IS SLEW ACTIVE", b"Bool"),
    "crash_flag": (b"CRASH FLAG", b"Enum"),
    "crash_seq": (b"CRASH SEQUENCE", b"Enum"),
    "zulu_s": (b"ZULU TIME", b"Seconds"),
    "zulu_jour_annee": (b"ZULU DAY OF YEAR", b"Number"),
    "zulu_mois": (b"ZULU MONTH OF YEAR", b"Number"),
    "zulu_annee": (b"ZULU YEAR", b"Number"),
    "touchdown_fps": (b"PLANE TOUCHDOWN NORMAL VELOCITY", b"Feet per second"),
    "huile_temp_f": (b"GENERAL ENG OIL TEMPERATURE:1", b"Fahrenheit"),
    "cht_f": (b"RECIP ENG CYLINDER HEAD TEMPERATURE:1", b"Fahrenheit"),
    "volets_index": (b"FLAPS HANDLE INDEX", b"Number"),
    "volets_positions": (b"FLAPS NUM HANDLE POSITIONS", b"Number"),
    "pa_actif": (b"AUTOPILOT MASTER", b"Bool"),
    "temp_c": (b"AMBIENT TEMPERATURE", b"Celsius"),
    "vent_kt": (b"AMBIENT WIND VELOCITY", b"Knots"),
    "visibilite_m": (b"AMBIENT VISIBILITY", b"Meters"),
    "precip": (b"AMBIENT PRECIP STATE", b"Mask"),
    "fuel_moderne": (b"NEW FUEL SYSTEM", b"Bool"),
    "cap_deg": (b"PLANE HEADING DEGREES TRUE", b"Degrees"),
    "payload_n": (b"PAYLOAD STATION COUNT", b"Number"),
    "masse_totale_lb": (b"TOTAL WEIGHT", b"Pounds"),
    "masse_max_lb": (b"MAX GROSS WEIGHT", b"Pounds"),
}
STATIONS_MAX = 20
# Variables qui changent lentement : relues toutes les 5 s au lieu de 4 à 5 fois par seconde (chaque variable est
# une requête distincte au sim ; moins de requêtes = moins de charge pour MSFS).
LENTES = {"titre", "modele", "zulu_jour_annee", "zulu_mois", "zulu_annee", "huile_temp_f", "cht_f", "temp_c", "vent_kt",
          "visibilite_m", "precip", "fuel_moderne", "payload_n", "masse_totale_lb", "masse_max_lb", "rpm_max_sim",
          "volets_positions", "pa_actif"}
PERIODE_LENTE_MS = 5000
PERIODE_RESERVOIRS_MS = 1000
# MSFS 2024 : les avions à système carburant modulaire ([FUEL_SYSTEM]) ignorent les variables
# « FUEL TANK … QUANTITY » (réservées au [FUEL] hérité). On bascule alors sur
# « FUELSYSTEM TANK QUANTITY:n » (gallons, réglable), n = réservoirs de capacité > 0, dans l'ordre.
INDEX_MAX_RESERVOIRS = 8
# Fiche technique lue une fois, à la demande (« Ajouter l'avion chargé »).
VARS_FICHE = {
    "titre": (b"TITLE", b"String"),
    "modele": (b"ATC MODEL", b"String"),
    "type_atc": (b"ATC TYPE", b"String"),
    "nb_moteurs": (b"NUMBER OF ENGINES", b"Number"),
    "type_moteur": (b"ENGINE TYPE", b"Enum"),            # 0 piston, 1 réacteur, 5 turbopropulseur
    "lb_par_gal": (b"FUEL WEIGHT PER GALLON", b"Pounds"),
    "croisiere_kt": (b"DESIGN CRUISE SPEED", b"Knots"),
    "croisiere_alt_ft": (b"DESIGN CRUISE ALT", b"Feet"),
    "montee_kt": (b"DESIGN CLIMB SPEED", b"Knots"),
    "vs0_kt": (b"DESIGN SPEED VS0", b"Knots"),
    "vs1_kt": (b"DESIGN SPEED VS1", b"Knots"),
    "vne_kt": (b"AIRSPEED BARBER POLE", b"Knots"),
    "rpm_max": (b"MAX RATED ENGINE RPM", b"Rpm"),
    "train_rentrant": (b"IS GEAR RETRACTABLE", b"Bool"),
    "masse_vide_lb": (b"EMPTY WEIGHT", b"Pounds"),
    "masse_max_lb": (b"MAX GROSS WEIGHT", b"Pounds"),
    "fuel_moderne": (b"NEW FUEL SYSTEM", b"Bool"),
    "capacite_totale_gal": (b"FUEL TOTAL CAPACITY", b"Gallons"),
}
# Réservoirs du système carburant hérité, dans l'ordre d'affichage.
RESERVOIRS_HERITES = ["LEFT MAIN", "RIGHT MAIN", "CENTER", "CENTER2", "CENTER3", "LEFT AUX", "RIGHT AUX",
                      "LEFT TIP", "RIGHT TIP", "EXTERNAL1", "EXTERNAL2"]
# Variables critiques : si elles ne répondent pas, la lecture est considérée comme ratée.
CRITIQUES = ("lat", "lon", "au_sol")


class SimConnectBackend(SimBackend):
    nom = "MSFS (SimConnect)"

    def __init__(self, periode_ms=200):
        self.periode_ms = periode_ms
        self.sm = None
        self._req = {}
        self._tanks = {}
        self._events = {}
        self._dernier_essai = 0.0
        self._ok = False
        self._echecs = 0
        self._moderne = None          # None = pas encore détecté
        self._carte_moderne = {}      # nom hérité -> Request FUELSYSTEM TANK QUANTITY:n (écriture)
        self._lecture_moderne = {}    # nom hérité -> Request FUELSYSTEM TANK TOTAL QUANTITY:n (lecture)
        self.reservoirs_detectes = {}  # pour le diagnostic : nom hérité -> "FUELSYSTEM TANK QUANTITY:n"
        self._verrou = threading.Lock()
        self._stations = {}           # index -> Request PAYLOAD STATION WEIGHT:i
        # Taux de chute au toucher : la boucle principale (≈ 4 lectures/s) rate l'instant du contact et lit souvent la
        # vitesse verticale d'avant l'arrondi. Un fil dédié échantillonne vite sous 150 ft et garde la dernière valeur en l'air.
        self._hf = {}
        self._hf_air = None           # (vz, instant) dernier échantillon en l'air
        self._hf_toucher = None       # (vz, instant) taux retenu au dernier contact
        self._etat_vol = (True, 9999.0)   # (au sol, hauteur) d'après la dernière lecture principale
        self._fil_hf = None

    @property
    def connecte(self):
        return self._ok

    def connecter(self):
        if self._ok:
            return True
        if time.time() - self._dernier_essai < 5:
            return False
        self._dernier_essai = time.time()
        try:
            from SimConnect import SimConnect
            from SimConnect.RequestList import Request
            self._Request = Request
            self.sm = SimConnect()
        except Exception as e:  # sim fermé, DLL absente…
            log.debug("Connexion impossible : %s", e)
            self.sm = None
            return False
        self._req = {k: self._mk(d, settable=False, periode=PERIODE_LENTE_MS if k in LENTES else None) for k, d in VARS.items()}
        self._tanks = {name: self._mk((name.encode(), b"Gallons"), settable=True, periode=PERIODE_RESERVOIRS_MS) for name in self._tanks}
        self._events = {}
        self._stations = {}
        self._moderne, self._carte_moderne, self.reservoirs_detectes = None, {}, {}
        self._hf = {"vz": self._Request((b"VERTICAL SPEED", b"Feet per minute"), self.sm, 0, None, False, 10),
                    "sol": self._Request((b"SIM ON GROUND", b"Bool"), self.sm, 0, None, False, 10)}
        self._pause_ex = 0
        self._abonner_pause()
        self._ok = True
        if self._fil_hf is None:
            self._fil_hf = threading.Thread(target=self._boucle_toucher, daemon=True, name="toucher-hf")
            self._fil_hf.start()
        log.info("Connecté à MSFS")
        return True

    def _abonner_pause(self):
        """État de pause du sim : événement système « Pause_EX1 » (0 = en marche ; sinon pause complète, active ou
        menu), plus fiable que « Paused / Unpaused » de la bibliothèque, souvent jamais reçus. L'identifiant
        EVENT_SIM_PAUSED est réutilisé pour cet abonnement."""
        sm = self.sm
        try:
            E = sm.dll.EventID
            sm.dll.UnsubscribeFromSystemEvent(sm.hSimConnect, E.EVENT_SIM_PAUSED)
            sm.dll.SubscribeToSystemEvent(sm.hSimConnect, E.EVENT_SIM_PAUSED, b"Pause_EX1")
            orig = sm.handle_id_event

            def recevoir(evt):
                if evt.uEventID == E.EVENT_SIM_PAUSED:
                    self._pause_ex = int(evt.dwData)
                    return
                orig(evt)
            sm.handle_id_event = recevoir
        except Exception as e:
            log.warning("Abonnement à la pause du sim impossible : %s", e)

    def _mk(self, deff, settable, periode=None):
        return self._Request(deff, self.sm, periode or self.periode_ms, None, settable, 10)

    def set_reservoirs_suivis(self, simvars):
        if self.sm is None:
            self._tanks = {s: None for s in simvars}
        else:
            self._tanks = {s: self._mk((s.encode(), b"Gallons"), settable=True, periode=PERIODE_RESERVOIRS_MS) for s in simvars}
        self._moderne, self._carte_moderne = None, {}

    def _detecter_carburant(self, moderne):
        """Associe les noms hérités de la fiche avion aux réservoirs du système modulaire."""
        self._moderne = bool(moderne)
        self._carte_moderne, self._lecture_moderne, self.reservoirs_detectes = {}, {}, {}
        if not self._moderne:
            log.info("Système carburant hérité : variables FUEL TANK … QUANTITY")
            return
        index = []
        for i in range(1, INDEX_MAX_RESERVOIRS + 1):
            cap = self._mk((f"FUELSYSTEM TANK CAPACITY:{i}".encode(), b"Gallons"), settable=False).value
            if isinstance(cap, (int, float)) and cap > 0.5:
                index.append(i)
        for nom, i in zip(self._tanks, index):
            self._carte_moderne[nom] = self._mk((f"FUELSYSTEM TANK QUANTITY:{i}".encode(), b"Gallons"), settable=True, periode=PERIODE_RESERVOIRS_MS)
            # Écrire QUANTITY règle le contenu total du réservoir (carburant inutilisable compris), mais relire QUANTITY
            # ne rend que le carburant utilisable : on relit donc TOTAL QUANTITY pour comparer ce qui a été imposé.
            self._lecture_moderne[nom] = self._mk((f"FUELSYSTEM TANK TOTAL QUANTITY:{i}".encode(), b"Gallons"), settable=False, periode=PERIODE_RESERVOIRS_MS)
            self.reservoirs_detectes[nom] = f"FUELSYSTEM TANK QUANTITY:{i}"
        # source de lecture fixée une fois pour toutes : TOTAL QUANTITY si elle répond pour tous les réservoirs,
        # sinon QUANTITY (alterner entre les deux ferait varier le total lu de l'inutilisable → fausses alertes)
        try:
            ok_total = all(isinstance(r.value, (int, float)) for r in self._lecture_moderne.values())
        except Exception:
            ok_total = False
        if not ok_total:
            self._lecture_moderne = {}
        log.info("Système carburant modulaire : %s (lecture %s)", self.reservoirs_detectes or "aucun réservoir détecté",
                 "TOTAL QUANTITY" if self._lecture_moderne else "QUANTITY")

    def _boucle_toucher(self):
        while True:
            au_sol, hauteur = self._etat_vol
            if not self._ok or not self._hf or au_sol or hauteur > 150:
                if hauteur > 150:
                    self._hf_air = None
                time.sleep(0.1)   # au sol : la boucle principale récupère le dernier échantillon en l'air (voir _lire)
                continue
            try:
                with self._verrou:
                    vz, sol = self._hf["vz"].value, self._hf["sol"].value
            except Exception:
                time.sleep(0.2)
                continue
            t = time.monotonic()
            if isinstance(sol, (int, float)) and sol:
                if self._hf_air and t - self._hf_air[1] < 1.0:
                    self._hf_toucher = self._hf_air
                self._hf_air = None
                self._etat_vol = (True, 0.0)
            elif isinstance(vz, (int, float)):
                self._hf_air = (float(vz), t)
            time.sleep(0.03)

    def _req_reservoir(self, nom):
        if self._moderne and nom in self._carte_moderne:
            return self._carte_moderne[nom]
        return self._tanks.get(nom)

    def _val(self, key):
        try:
            v = self._req[key].value
        except Exception as e:
            log.debug("Lecture %s : %s", key, e)
            return None
        if isinstance(v, bytes):
            v = v.decode("utf-8", errors="replace").strip("\x00 ")
        return v

    def lire(self):
        with self._verrou:
            return self._lire()

    def lire_fiche(self):
        """Caractéristiques de l'avion chargé (valeurs brutes), ou None si le sim n'est pas connecté."""
        with self._verrou:
            if not self._ok or self.sm is None:
                return None

            def lire1(deff):
                try:
                    v = self._mk(deff, settable=False).value
                except Exception as e:
                    log.debug("Fiche %s : %s", deff[0], e)
                    return None
                if isinstance(v, bytes):
                    v = v.decode("utf-8", errors="replace").strip("\x00 ")
                return v

            brut = {k: lire1(d) for k, d in VARS_FICHE.items()}
            reservoirs = []
            if brut.get("fuel_moderne"):
                for i in range(1, INDEX_MAX_RESERVOIRS + 1):
                    cap = lire1((f"FUELSYSTEM TANK CAPACITY:{i}".encode(), b"Gallons"))
                    if isinstance(cap, (int, float)) and cap > 0.5:
                        reservoirs.append({"simvar": f"FUELSYSTEM TANK QUANTITY:{i}", "capacite_gal": float(cap), "nom": f"Réservoir {i}"})
            else:
                for nom in RESERVOIRS_HERITES:
                    cap = lire1((f"FUEL TANK {nom} CAPACITY".encode(), b"Gallons"))
                    if isinstance(cap, (int, float)) and cap > 0.5:
                        reservoirs.append({"simvar": f"FUEL TANK {nom} QUANTITY", "capacite_gal": float(cap), "nom": nom.title()})
            brut["reservoirs"] = reservoirs
            return brut

    def _lire(self):
        if not self._ok and not self.connecter():
            return None
        try:
            vals = {k: self._val(k) for k in VARS}
            if any(vals[k] is None for k in CRITIQUES):
                self._echecs += 1
                if self._echecs >= 20:   # ≈ 5 s sans réponse : on considère le sim fermé
                    log.warning("MSFS ne répond plus")
                    self._perdre()
                return None
            self._echecs = 0
            if vals.get("titre") != getattr(self, "_titre", None):   # avion changé : nouvelle détection
                self._titre, self._moderne = vals.get("titre"), None
            if self._moderne is None and vals.get("fuel_moderne") is not None:
                self._detecter_carburant(vals["fuel_moderne"])
            tanks = {}
            for name in self._tanks:
                req = (self._lecture_moderne.get(name) if self._moderne else None) or self._req_reservoir(name)
                v = req.value if req is not None else None
                if v is not None:
                    tanks[name] = float(v)
        except OSError as e:
            log.warning("SimConnect perdu : %s", e)
            self._perdre()
            return None

        def f(k, d=0.0):
            v = vals.get(k)
            return float(v) if isinstance(v, (int, float)) else d

        def opt(k):
            v = vals.get(k)
            return float(v) if isinstance(v, (int, float)) else None

        chargement = None
        n = vals.get("payload_n")
        if isinstance(n, (int, float)) and n > 0:
            total = 0.0
            for i in range(1, min(int(n), STATIONS_MAX) + 1):
                if i not in self._stations:
                    self._stations[i] = self._mk((f"PAYLOAD STATION WEIGHT:{i}".encode(), b"Pounds"), settable=False, periode=PERIODE_LENTE_MS)
                try:
                    v = self._stations[i].value
                except Exception:
                    v = None
                if not isinstance(v, (int, float)):
                    total = None
                    break
                total += float(v)
            chargement = total
        td = vals.get("touchdown_fps")
        sol = bool(f("au_sol"))
        # Contact vu d'abord par la boucle principale (le fil rapide attendait le verrou) : on retient quand même le
        # dernier échantillon rapide pris en l'air, s'il est récent. Sans ça, la mesure « finale » était perdue.
        if sol and not self._etat_vol[0] and self._hf_air and time.monotonic() - self._hf_air[1] < 1.5:
            self._hf_toucher = self._hf_air
        if sol:
            self._hf_air = None
        self._etat_vol = (sol, f("hauteur_sol_ft", 9999.0))
        hf = self._hf_toucher if self._hf_toucher and time.monotonic() - self._hf_toucher[1] < 10 else None
        return Telemetry(
            titre=str(vals.get("titre") or ""),
            modele=str(vals.get("modele") or ""),
            lat=f("lat"), lon=f("lon"), alt_ft=f("alt_ft"), hauteur_sol_ft=f("hauteur_sol_ft"),
            au_sol=bool(f("au_sol")), vs_kt=f("vs_kt"), ias_kt=f("ias_kt"), vz_fpm=f("vz_fpm"),
            g=f("g", 1.0), moteur=bool(f("moteur")), rpm=f("rpm"),
            temps_abs_s=f("temps_abs_s"), taux_sim=f("taux_sim", 1.0), slew=bool(f("slew")),
            pause=bool(getattr(self, "_pause_ex", 0)) or bool(getattr(self.sm, "paused", False)),
            crash=f("crash_flag") > 0 or f("crash_seq") in (1, 11),
            zulu_s=f("zulu_s"), zulu_jour_annee=int(f("zulu_jour_annee")),
            zulu_mois=int(f("zulu_mois")), zulu_annee=int(f("zulu_annee")),
            reservoirs_gal=tanks,
            carburant_source=("total" if self._lecture_moderne else "quantite") if self._moderne else ("herite" if self._moderne is False else ""),
            touchdown_vz_fpm=-abs(float(td)) * 60 if isinstance(td, (int, float)) and td else None,
            toucher_vs_fpm=hf[0] if hf else None,
            huile_temp_f=opt("huile_temp_f"), cht_f=opt("cht_f"), map_inhg=opt("map_inhg"),
            rpm_max_sim=opt("rpm_max_sim"), volets_survitesse=(bool(opt("volets_survitesse")) if opt("volets_survitesse") is not None else None), survitesse=(bool(opt("survitesse")) if opt("survitesse") is not None else None),
            volets_index=int(opt("volets_index")) if opt("volets_index") is not None else None,
            volets_positions=int(opt("volets_positions")) if opt("volets_positions") is not None else None,
            pa_actif=bool(opt("pa_actif") or 0), temp_c=opt("temp_c"), vent_kt=opt("vent_kt"),
            cap_deg=opt("cap_deg"), visibilite_m=opt("visibilite_m"), precip=int(opt("precip")) if opt("precip") is not None else None,
            chargement_lb=chargement, masse_totale_lb=opt("masse_totale_lb"), masse_max_lb=opt("masse_max_lb"),
        )

    def _event(self, name):
        if name not in self._events:
            from SimConnect.EventList import Event
            self._events[name] = Event(name.encode(), self.sm)
        return self._events[name]

    def regler_reservoir(self, simvar, gallons):
        req = self._req_reservoir(simvar)
        if req is None:
            req = self._tanks[simvar] = self._mk((simvar.encode(), b"Gallons"), settable=True)
        req.value = float(gallons)

    def evenement(self, nom, valeur=0):
        """Pannes natives (TOGGLE_*), FLAPS_SET, AUTOPILOT_OFF. À valider sous MSFS 2024 (§8.5)."""
        self._event(nom)(int(valeur))

    def regler_heure(self, annee, jour_annee, heure_zulu, minute_zulu=None, secondes_zero=False):
        # SDK MSFS 2024 : ZULU_YEAR_SET / ZULU_DAY_SET / ZULU_HOURS_SET existent, mais plusieurs rapports
        # (devsupport, forums) signalent un réglage erratique sous 2024. Le moteur limite donc les essais
        # et laisse le joueur régler l'heure à la main si le sim ne suit pas.
        # Diagnostic MSFS 2024 (tools/diagnostic_heure.py) : chaque réglage passe, à condition de laisser le sim
        # appliquer le précédent ; envoyés coup sur coup, les minutes étaient perdues. Appelé dans un thread : l'attente
        # ne bloque pas la boucle.
        # année seulement si elle diffère ; jour de l'année (donc le mois), heure, minutes, puis secondes remises à zéro
        # (il n'existe pas de réglage des secondes : l'appli arrondit la minute en conséquence)
        if annee is not None:
            self._event("ZULU_YEAR_SET")(int(annee))
            time.sleep(0.5)
        if jour_annee is not None:
            self._event("ZULU_DAY_SET")(int(jour_annee))
            time.sleep(0.5)
        self._event("ZULU_HOURS_SET")(int(heure_zulu))
        if minute_zulu is not None:
            time.sleep(1.0)
            self._event("ZULU_MINUTES_SET")(int(minute_zulu))
        if secondes_zero:
            time.sleep(0.5)
            self._event("CLOCK_SECONDS_ZERO")(0)

    def _perdre(self):
        self._ok = False
        try:
            if self.sm:
                self.sm.exit()
        except Exception:
            pass
        self.sm = None

    def fermer(self):
        self._perdre()
