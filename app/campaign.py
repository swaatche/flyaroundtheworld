"""Moteur de campagne v0.3 — orchestre tous les systèmes du document de conception.

L'état complet de la campagne est un dict JSON (self.c), sauvegardé à chaque changement (ironman).
Le moteur ne parle jamais directement au sim : tick() renvoie une liste de commandes à exécuter.
Le temps est interne : il n'avance que par les actions (vol, préparation, nuits, ellipses).
"""
import json
import logging
import math
import random
import time
import re
import unicodedata
import uuid
from collections import deque
from datetime import date, datetime, timedelta, timezone

from . import social as soc
from .config import TOLERANCES, ARRIVEE, AVATAR, CHARGEMENT, KG_PAR_LB, DATA_DIR, ECONOMIE, GEOGRAPHIE, ITINERAIRES, RESERVE_MIN, RITUEL, SOCIAL, SPONSORS, TEMPS, TRICHE
from .data import LITRES_PAR_GALLON, match_aircraft
from .fiche_avion import CALIBRAGE, appliquer_calibrage, calibrage_pret, enregistrer as enregistrer_avions
from .i18n import t
from .geo import elevation_soleil, haversine_nm, solar_offset_h, bearing_deg
from .geographie import ALTITUDE_OXYGENE_FT, MARGE_PLAFOND_FT, analyser_leg, douane_requise, plafond as plafond_avion, zone_ici
from .itineraires import _franchissements, detour_lieu, generer as generer_itineraires
from .planning import crs as calc_crs, ecart_jours, estimer_segment, etat_retard, planning_initial, projection
from .route import build_route
from .saisons import SAISONS, saisons
from .sponsors import jugement as jugement_jalon, part_jalon, serie_pneus, quantite_jalon, QUANTITES, offres_partenaires, offres_sponsors
from .systemes.avatar import STANDINGS, AvatarMixin
from .systemes.bureau import REVENUS, BureauMixin
from .systemes.evenements import EvenementsMixin
from .systemes.mecanique import MecaniqueMixin, atelier, NOMS_SYSTEMES
from .systemes.objectifs import ObjectifsMixin
from .systemes.marques import MarquesMixin
from .systemes.stars import StarsMixin
from .systemes.courriers import CourriersMixin
from .systemes.meteo_jeu import MeteoMixin
from .systemes.rapport_etape import RapportEtapeMixin
from .systemes.ravitaillement import AUBERGE, NUIT_AVION, JerricansMixin, RavitaillementMixin
from .systemes.maladie import MaladieMixin
from .systemes.flotte import FlotteMixin
from .systemes.imprevus import ImprevusMixin
from .systemes.passeport import PasseportMixin
from .systemes.symptomes import SymptomesMixin
from .systemes.liquide import LiquideMixin

AIR_MIN_S = 4.0   # secondes en l'air avant qu'un décollage (et donc un toucher) compte
PALIERS_FOLLOWERS = [500, 1000, 5000, 10000, 50000, 100000, 500000, 1000000]

log = logging.getLogger("tdm.campagne")


class ErreurAction(Exception):
    pass


def _iso(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def _dt(s):
    return datetime.fromisoformat(s)


def _seed(*parts):
    return abs(hash("|".join(str(p) for p in parts))) % (2 ** 31)


def _charger(nom):
    return json.loads((DATA_DIR / nom).read_text(encoding="utf-8"))


SEUIL_SAUVETAGE_FPM = 250   # clause dure du sponsor de sauvetage
REPRISE_VIDANGE = 0.8   # part du prix local remboursée quand on retire du carburant
MOIS_NOMS = {1: "janvier", 2: "février", 3: "mars", 4: "avril", 5: "mai", 6: "juin", 7: "juillet", 8: "août",
             9: "septembre", 10: "octobre", 11: "novembre", 12: "décembre"}


SURREGIME_TOLERANCE_S = 30   # surrégime toléré 30 s d'affilée avant de compter pour les contrats (l'usure, elle, compte tout de suite)
RITUEL_TOLERANCE_HEURE_MIN = 60   # heure du sim au départ : réglée à la minute par l'appli, une heure d'écart tolérée
JALONS_PRIME = (0.25, 0.5, 0.75, 1.0)   # primes du sponsor : 25, 50, 75 % du tour et arrivée
METEO_DIFFICILE = {"vent_kt": 25, "hauteur_ft": 3000, "remanence_s": 300}   # fatigue ×1,2 tant que dure le vent fort sous 3 000 ft sol ou les précipitations (+5 min)


class MoteurCampagne(MecaniqueMixin, AvatarMixin, BureauMixin, StarsMixin, MarquesMixin, CourriersMixin, MeteoMixin, RapportEtapeMixin, RavitaillementMixin, JerricansMixin, MaladieMixin, FlotteMixin, EvenementsMixin, ObjectifsMixin, ImprevusMixin, PasseportMixin, SymptomesMixin, LiquideMixin):
    Erreur = ErreurAction
    VERSION = 3

    def __init__(self, catalogue, store):
        self.cat = catalogue
        self.store = store
        self.sp_data = _charger("sponsors.json")
        self.objectifs_data = _charger("objectifs.json")["objectifs"]
        _st = _charger("stars.json")
        self.stars_data, self.stars_reac_gen = _st["stars"], _st.get("reactions_generiques", {})
        self.marques_data = _charger("marques.json")
        self.lieux_stars = {k: v for k, v in _charger("lieux.json").items() if not k.startswith("_")}   # lieux réels des défis d'influenceurs
        self.evenements_data = _charger("evenements.json")
        self.equipements = {k: v for k, v in _charger("equipement.json").items() if not k.startswith("_")}
        self.difficultes = {k: v for k, v in _charger("difficulte.json").items() if not k.startswith("_")}
        self._charger()

    def recharger(self):
        """Relit le fichier de campagne (après restauration d'une copie de secours)."""
        self._charger()

    def _charger(self):
        self.c = self.store.charger()
        if self.c is not None and self.c.get("version") != self.VERSION:
            self.c = None  # sauvegarde d'une version précédente : incompatible
        if self.c is not None:
            if self.c.get("phase") == "vol" and self.c.get("leg"):
                self.c["leg"]["reprise"] = True   # serveur relancé en plein vol : le premier relevé recale le suivi
            self._reparer_legs_fantomes()
            self._reparer_fausse_alerte_carburant()
            self._corriger_douanes_itineraire()
            self._jalons_prime()
            self._courriers_primes_jalon()
            self._reparer_rdv_nogo()
            self._reparer_sanction_recalage()
            self._reparer_rapports_etape()
            self._reparer_entretien_inutile()
            self._migrer_defis_lieux()
            self._migrer_touchers_avant()
            sg = self.c.get("segment")
            if sg and not sg.get("choix") and self.c.get("phase") == "sol" and not sg.get("lieux_essaye") and self._defis_a_lieu():
                self._injecter_defi_si_possible()   # défi à lieu en attente : un itinéraire par ce lieu, si le chemin s'y prête
            # rapports d'étape : une lettre reçue à l'arrivée de l'étape précédente (même heure que le départ du segment) en est retirée
            debuts = {e["index"]: e["horloge"] for e in self.c.get("etapes_atteintes", [])}
            heures_l = {l["id"]: l["horloge"] for l in self.c.get("courriers", [])}
            for r in self.c.get("rapports_etape", []):
                d = debuts.get(r["index"] - 1)
                if d and r.get("courriers"):
                    r["courriers"] = [x for x in r["courriers"] if heures_l.get(x["id"], "9") > d]
            for l in self.c.get("courriers", []):   # ancien objet, ambigu : l'avertissement signale un manquement
                if l.get("objet") == "Respect des clauses du contrat":
                    l["objet"] = "Manquement aux clauses du contrat"
            n = self.c.get("nogo")
            if n and "depart" not in n:   # ancien format : le no-go a déjà servi au leg qui l'a suivi
                n["consomme"] = True
            try:   # pénurie, prix fort ou grève du carburant tirés sur un terrain sans carburant (contradictoire) : retirés
                self.c["evenements"] = [e for e in self.c.get("evenements", []) if not (
                    e.get("id") in ("penurie", "prix_fort", "greve") and not self.carburant_dispo(e.get("icao"))["dispo"])]
            except Exception as ex:
                log.warning("Nettoyage des événements carburant : %s", ex)
            for sg in self.c.get("segments", []):   # tracés des segments déjà faits : escales sautées prises en compte
                t = self._trace_reelle(sg["index"], sg["de"])
                if t:
                    sg["trace"] = t
            pl = self.c.get("pilote") or {}
            if pl.get("service_jour") != self.heure_locale().date().isoformat():
                pl["service_h"] = 0.0   # compteur d'activité resté sur un jour précédent
            # demandes de permis dont la date est déjà là (ex. déclaration urgente faite avant la correction) : résultat tout de suite
            auj = self.heure_locale().date().isoformat()
            for code, pm in list(self.bu.get("permis", {}).items()):
                if pm.get("etat") == "demande" and pm.get("date_obtention", "9999") <= auj:
                    self._permis_echeance(code)
            obj = (self.c.get("segment") or {}).get("objectif")
            if obj and obj.get("statut") in ("reussi", "echoue", "sans_objet") and self.c.get("phase") == "sol" and not self.c.get("leg"):
                obj["archive"] = True   # objectif terminé avant la mise à jour : replié tout de suite
            if "courriers" not in self.c and (self.c.get("sponsor") or {}).get("actif"):
                self._courrier_engagement()   # campagne commencée avant les courriers : la lettre d'engagement arrive
        self.tel = None
        self._cache_geo = (None,)
        self.controles = []
        self._derniere_sauvegarde = 0.0
        self._immobile_depuis = None
        self._g_recents = deque(maxlen=20)
        self._dernier_reglage = 0.0
        self._derniere_alt = 0.0

    # ================================================================== utilitaires
    @property
    def active(self):
        return self.c is not None and self.c["statut"] == "en_cours"

    @property
    def diff(self):
        return self.difficultes[self.c["difficulte"]] if self.c else self.difficultes["standard"]

    def avion(self):
        return self.cat.avion(self.c["avion_id"])

    def _exiger(self, *phases):
        if not self.active:
            raise ErreurAction("Aucune campagne en cours.")
        if phases and self.c["phase"] not in phases:
            raise ErreurAction(f"Action impossible en phase « {self.c['phase']} ».")

    def horloge(self):
        return _dt(self.c["horloge_utc"])

    def _atterrissage_nuit(self, ad):
        """Posé de nuit (soleil à plus de 6° sous l'horizon) sur une piste sans balisage : imprudence, sérieux en baisse."""
        if ad.feux or ad.icao in {e["icao"] for e in self.c["route"]["etapes"]}:
            return
        if elevation_soleil(ad.lat, ad.lon, self.horloge_actuelle()) < -6:
            self._jauge("serieux", -3)
            self._moral(-2)
            self._journal(t("terrain.nuit_sans_balisage", icao=ad.icao), "alerte")

    def horloge_actuelle(self):
        h = self.horloge()
        if self.c and self.c.get("leg"):
            h += timedelta(seconds=self.c["leg"]["secondes_sim"])
        return h

    def _avancer(self, secondes):
        avant = self.heure_locale().date()
        self.c["horloge_utc"] = _iso(self.horloge() + timedelta(seconds=secondes))
        apres = self.heure_locale().date()
        d = avant + timedelta(days=1)
        while d <= apres and self.active:
            self._nouveau_jour(d)
            d += timedelta(days=1)
        if secondes > 0:
            self._controle_temps_passe()   # passeport non présenté avant de laisser passer du temps : infraction

    def _ellipse(self, jours, type_, texte, nuits=True):
        """Période bloquée passée en ellipse : l'horloge avance de N jours, retard « subi »."""
        debut = self.heure_locale()
        fin = (debut + timedelta(days=jours)).replace(hour=TEMPS["heure_reveil"], minute=0, second=0, microsecond=0)
        for _ in range(jours):
            if not self.active:
                return
            self._avancer(24 * 3600)
            if nuits and type_ != "maladie":
                self._nuit()
            elif type_ == "maladie":
                self._nuit_malade()
        loc = self.heure_locale()
        if loc < fin:
            self._avancer((fin - loc).total_seconds())
        self.c.setdefault("periodes", []).append({"debut": debut.date().isoformat(), "fin": self.heure_locale().date().isoformat(),
                                                  "type": type_, "texte": texte})
        if self.c.get("segment"):
            self.c["segment"]["retard_subi_j"] = self.c["segment"].get("retard_subi_j", 0) + jours
        self._journal(f"{texte} : {jours} jour(s).", "alerte")

    def decalage_local(self, lon=None):
        return solar_offset_h(self.c["position"]["lon"] if lon is None else lon)

    def heure_locale(self, dt=None, lon=None):
        return (dt or self.horloge()) + timedelta(hours=self.decalage_local(lon))

    def pays_info_ici(self):
        ad = self.aerodrome_actuel()
        code = ad.pays if ad else "??"
        return {**self.cat.pays_info(code), "code": code}

    def _journal(self, texte, niveau="info"):
        self.c["journal"].append({"horloge": _iso(self.horloge_actuelle()), "niveau": niveau, "texte": texte})
        self.c["journal"] = self.c["journal"][-300:]

    def _notifier(self, texte, source="Système", type_="info", star=None):
        self.c.setdefault("notifications", []).append({"horloge": _iso(self.horloge_actuelle()), "source": source, "texte": texte,
                                                       "type": type_, "star": star})
        self.c["notifications"] = self.c["notifications"][-150:]
        self._journal(f"{source} : {texte}", "alerte" if type_ == "alerte" else "succes" if type_ == "succes" else "info")

    def _contexte(self, type_):
        self.c.setdefault("contextes", []).append({"type": type_, "horloge": _iso(self.horloge_actuelle())})
        self.c["contextes"] = self.c["contextes"][-20:]

    def contextes_actifs(self):
        now = self.horloge_actuelle()
        return sorted({x["type"] for x in self.c.get("contextes", []) if now - _dt(x["horloge"]) < timedelta(hours=48)})

    def _marquer_dramatique(self):
        self.c["dramatique"] = True

    def _mouvement(self, libelle, montant, categorie="divers"):
        if abs(montant) < 0.005:
            return
        c = self.c
        retenu = 0.0
        if montant > 0 and categorie in REVENUS and c["bureau"]["prets"]:
            retenu = self._retenue_pret(montant)
        c["tresorerie"] = round(c["tresorerie"] + montant - retenu, 2)
        # segment en cours noté sur chaque mouvement : les versements faits à l'arrivée d'une étape fixe appartiennent au
        # segment qui s'achève, même s'ils ont la même heure que le début du suivant
        sg = (c.get("segment") or {}).get("index")
        c["comptes"].append({"horloge": c["horloge_utc"], "libelle": libelle, "montant": round(montant, 2), "categorie": categorie, "seg": sg})
        if retenu:
            c["comptes"].append({"horloge": c["horloge_utc"], "libelle": "Remboursement de prêt (30 %)", "montant": -retenu, "categorie": "pret", "seg": sg})
        c["comptes"] = c["comptes"][-600:]

    def _jauge(self, nom, delta):
        j = self.c["jauges"]
        j[nom] = round(max(0.0, min(100.0, j[nom] + delta)), 1)

    def sauver(self):
        if self.c is not None:
            self.store.sauver(self.c)
            self._derniere_sauvegarde = time.monotonic()

    def aerodrome_actuel(self):
        return self.cat.aerodromes.get(self.c["position"]["icao"])

    def _carburant_live(self):
        """Contenu des réservoirs lu dans le sim, en direct (préparation et vol), si tous les réservoirs répondent."""
        tel = self.tel
        if tel is None or not self.c or self.c.get("phase") not in ("vol", "rituel"):
            return None
        lus = self._litres_sim(tel)
        return {k: round(v * 2) / 2 for k, v in lus.items()} if len(lus) == len(self.avion()["reservoirs"]) else None

    def carburant_total(self):
        return sum(self.c["carburant_l"].values())

    def portee_nm(self, litres=None):
        av = self.avion()
        litres = self.carburant_total() if litres is None else litres
        return max(0.0, (litres / av["conso_l_h"] - RESERVE_MIN / 60) * av["vitesse_kt"])

    def portee_pleine(self, avion=None):
        av = avion or self.avion()
        return (sum(r["capacite_l"] for r in av["reservoirs"]) / av["conso_l_h"] - RESERVE_MIN / 60) * av["vitesse_kt"]

    def reservoirs_suivis(self):
        return [r["simvar"] for r in self.avion()["reservoirs"]] if self.c else []

    def a_etape_fixe(self):
        etapes = self.c["route"]["etapes"]
        return self.c["position"]["icao"] == etapes[min(self.c["etape_suivante"], len(etapes)) - 1]["icao"]

    # ================================================================== lancement : vision globale du tour
    def continents(self):
        """v0.10 : tours de continent proposés au lancement : [{id, nom, centre, zoom}]."""
        return [{"id": k, "nom": v["nom"], "centre": v.get("centre"), "zoom": v.get("zoom", 3)} for k, v in (self.cat.continents or {}).items()]

    def _points_continent(self, continent):
        cont = (self.cat.continents or {}).get(continent)
        if not cont:
            raise ErreurAction("Continent inconnu.")
        return [tuple(p) for p in cont["points"]]

    def pays_depart(self, continent=None):
        cache = self.__dict__.setdefault("_pays_caches", {})
        if continent not in cache:
            from .route import pays_du_trace
            pts = self._points_continent(continent) if continent else self.cat.route_points
            cache[continent] = pays_du_trace(pts, self.cat.aerodromes)
            for p in cache[continent]:
                p["nom"] = self.cat.pays_info(p["code"]).get("nom", p["code"])
        return cache[continent]

    def _debut_campagne(self, dep):
        today = date.today()
        loc = datetime(today.year, today.month, today.day, TEMPS["heure_depart_campagne"], tzinfo=timezone.utc)
        return loc - timedelta(hours=solar_offset_h(dep.lon))

    # v0.10 : tour de continent à la taille voulue (nombre d'étapes fixes)
    @staticmethod
    def _longueur_boucle(pts):
        return sum(haversine_nm(a[0], a[1], b[0], b[1]) for a, b in zip(pts, pts[1:] + pts[:1]))

    def _raccourci_couvert(self, a, b, pas=40.0, rayon=110.0):
        """Le raccourci a → b reste au-dessus de terres équipées : une piste en dur à moins de `rayon` NM tous les `pas` NM."""
        from .geo import densify
        for lat, lon, _ in densify([a, b], pas):
            if not self.cat.aerodromes.nearest(lat, lon, rayon, lambda x: x.dur)[0]:
                return False
        return True

    def _chaine_simplifiee(self, pts):
        """Boucles de plus en plus courtes : retire à chaque pas le point dont l'absence raccourcit le moins le tour,
        sans créer de traversée maritime ou désertique (raccourci couvert de pistes)."""
        cur = list(pts); out = [(list(cur), self._longueur_boucle(cur))]
        while len(cur) > 3:
            n = len(cur)
            def perte(i):
                a, p, b = cur[i - 1], cur[i], cur[(i + 1) % n]
                return haversine_nm(a[0], a[1], p[0], p[1]) + haversine_nm(p[0], p[1], b[0], b[1]) - haversine_nm(a[0], a[1], b[0], b[1])
            i = next((i for i in sorted(range(n), key=perte) if self._raccourci_couvert(cur[i - 1], cur[(i + 1) % n])), None)
            if i is None:
                break
            cur.pop(i)
            out.append((list(cur), self._longueur_boucle(cur)))
        return out

    def _taille_continent(self, continent, dep, portee):
        """{defaut, min, max} et les chaînes de simplification, en cache par continent, départ et autonomie."""
        cache = self.__dict__.setdefault("_tailles_cont", {})
        cle = (continent, dep.icao, round(portee))
        if cle not in cache:
            cont = self.cat.continents[continent]
            base = self._points_continent(continent)
            maxi = [tuple(p) for p in cont.get("points_max") or cont["points"]]
            def n(pts, valide=False):
                r = build_route(pts, self.cat.aerodromes, dep, portee_nm=portee, tour_du_globe=False)
                return (len(r["etapes"]) - 1, r["valide"]) if valide else len(r["etapes"]) - 1
            ch_b, ch_m = self._chaine_simplifiee(base), self._chaine_simplifiee(maxi)
            n_def = n(base)
            # la boucle la plus courte encore valide (autonomie) fixe le minimum ; au-delà, la chaîne est coupée
            k = len(ch_b) - 1
            while k > 0:
                nb, ok = n(ch_b[k][0], True)
                if ok:
                    break
                k -= 1
            ch_b = ch_b[:k + 1]
            cache[cle] = {"defaut": n_def, "min": min(n_def, n(ch_b[-1][0])), "max": max(n_def, n(maxi)),
                          "base": ch_b, "maxi": ch_m, "nm_etape": ch_b[0][1] / max(1, n_def), "n": n}
        return cache[cle]

    def _points_continent_taille(self, continent, cible, dep, portee):
        t = self._taille_continent(continent, dep, portee)
        cible = max(t["min"], min(t["max"], int(cible)))
        if cible == t["defaut"]:
            return self._points_continent(continent)
        chaine = t["base"] if cible < t["defaut"] else t["maxi"]
        vise = cible * t["nm_etape"]
        i = min(range(len(chaine)), key=lambda k: abs(chaine[k][1] - vise))
        meilleur, vus = None, {}
        for _ in range(8):   # quelques constructions pour tomber sur le nombre exact
            if i in vus:
                break
            vus[i] = t["n"](chaine[i][0])
            if meilleur is None or abs(vus[i] - cible) < abs(vus[meilleur] - cible):
                meilleur = i
            if vus[i] == cible:
                break
            i = max(0, min(len(chaine) - 1, i + (1 if vus[i] > cible else -1)))   # plus loin dans la chaîne = boucle plus courte
        return chaine[meilleur][0]

    def apercu(self, depart_icao, avion_id, difficulte="standard", boucle=None, exclus=(), continent=None, etapes=None):
        dep = self.cat.aerodromes.get(depart_icao)
        if dep is None or not dep.dur:
            raise ErreurAction("Départ : aérodrome inconnu ou sans piste en dur.")
        if avion_id not in self.cat.avions or self.cat.avions[avion_id].get("retire"):
            raise ErreurAction("Avion inconnu.")
        av = self.cat.avion(avion_id)
        diff = self.difficultes.get(difficulte, self.difficultes["standard"])
        portee = self.portee_pleine(av)
        if continent and etapes and not boucle:
            pts = self._points_continent_taille(continent, etapes, dep, portee)
        else:
            pts = self._points_continent(continent) if continent else self.cat.points_route(portee)
        route = build_route(pts, self.cat.aerodromes, dep, boucle=boucle, portee_nm=portee, exclus=exclus, tour_du_globe=not continent)
        route["continent"] = continent
        if not boucle and not continent:
            for r in self.cat.variantes_actives(portee):
                route["validations"].insert(0, {"niveau": "info", "texte": f"Variante courte autonomie : {r}."})
        debut = self._debut_campagne(dep)
        pl = planning_initial(route["etapes"], av, debut + timedelta(hours=solar_offset_h(dep.lon)))
        k = calc_crs(av, self.cat.pays_info(dep.pays))
        offres = offres_sponsors(self.sp_data, k * diff["generosite"], _seed(dep.icao, avion_id, date.today()), diff["seuil_dur_fpm"])
        # bandeau de saison et formalités par étape
        infos = []
        for e, p in zip(route["etapes"], pl):
            mois = int(p["date"][5:7])
            f = self.cat.pays_info(e["pays"]).get("formalite", {})
            infos.append({"index": e["index"], "date": p["date"], "saisons": saisons(e["lat"], e["lon"], mois),
                          "formalite": f.get("type", "permis")})
        pays_longs = sorted({(e["pays"], self.cat.pays_info(e["pays"]).get("nom", e["pays"])) for e, i in zip(route["etapes"], infos)
                             if i["formalite"] == "permis_long"})
        return {"route": route, "planning": pl, "crs": k, "sponsors": offres, "infos_etapes": infos,
                "saisons": SAISONS, "pays_permis_long": [{"code": c, "nom": n} for c, n in pays_longs],
                "capital": round(diff["capital_crs"] * k), "heritage": self.heritage_disponible(), "portee_pleine": round(self.portee_pleine(av)),
                "duree_jours": ecart_jours(pl[-1]["date"], pl[0]["date"]) + 1,
                "taille": {k: v for k, v in self._taille_continent(continent, dep, portee).items() if k in ("defaut", "min", "max")} if continent else None}

    def heritage_disponible(self):
        """Dernier tour bouclé dont l'héritage (solde final) n'a pas encore servi : {id, pilote, montant} ou None."""
        for e in reversed(self.store.historique()):
            if e.get("statut") == "bouclée" and e.get("heritage") and not e.get("heritage_utilise"):
                return {"id": e["id"], "pilote": e.get("pilote", ""), "montant": e["heritage"]}
        return None

    def nouvelle(self, avion_id, depart_icao, difficulte, sponsor_id, pilote_nom, boucle=None, exclus=(), continent=None):
        if self.active:
            raise ErreurAction("Une campagne est déjà en cours (ironman : abandonner d'abord).")
        ap = self.apercu(depart_icao, avion_id, difficulte, boucle, exclus, continent)
        if not ap["route"]["valide"]:
            raise ErreurAction("Le tracé n'est pas valide : " + "; ".join(v["texte"] for v in ap["route"]["validations"] if v["niveau"] == "bloquant"))
        sp = next((s for s in ap["sponsors"] if s["id"] == sponsor_id), None)
        if sp is None:
            raise ErreurAction("Un sponsor principal doit être choisi.")
        dep = self.cat.aerodromes.get(depart_icao)
        horloge = self._debut_campagne(dep)
        nom = (pilote_nom or "").strip()[:30] or "Pilote"
        prev = self.c["social"].get("dossier_captures", "") if self.c else ""
        self.c = {
            "version": self.VERSION, "id": uuid.uuid4().hex[:8], "statut": "en_cours", "difficulte": difficulte, "continent": continent,
            "pilote_nom": nom, "pseudo": "@" + re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", nom.lower()).encode("ascii", "ignore").decode())[:20] + "_autourdumonde",
            "date_depart_reelle": date.today().isoformat(), "horloge_utc": _iso(horloge), "avion_id": avion_id, "cellule": 1,
            "route": ap["route"], "planning": ap["planning"], "crs_ref": ap["crs"], "etape_suivante": 1,
            "etapes_atteintes": [{"index": 0, "icao": dep.icao, "horloge": _iso(horloge), "date": self.heure_locale(horloge, dep.lon).date().isoformat()}],
            "position": {"icao": dep.icao, "lat": dep.lat, "lon": dep.lon},
            "carburant_l": {r["id"]: 0.0 for r in self.cat.avion(avion_id)["reservoirs"]},
            "tresorerie": 0.0, "comptes": [],
            "jauges": {"notoriete": 0.0, "serieux": 50.0, "bonus_notoriete": 0.0, "engagement": 0.0},
            "sponsor": dict(sp, actif=True, versements=0, violations_total=0, notoriete_signature=None, renegocie=False), "partenaires": [], "offres_partenaires": [],
            "offres_sponsors": [],
            "social": {"followers": SOCIAL["followers_depart"], "posts": [], "captures": [], "dernier_post": None,
                       "dossier_captures": prev, "paliers": []},
            "segment": None, "segments": [], "phase": "sol", "rituel": None, "leg": None, "legs": [],
            "stats": {"distance_nm": 0.0, "heures_vol": 0.0, "atterrissages": 0, "accidents": 0},
            "journal": [], "notifications": [], "contextes": [], "periodes": [], "evenements": [],
            "records": {}, "tags": {}, "relations": {}, "dramatique": False, "objectif_differe": None,
        }
        self.c["pilote"] = self._pilote_neuf()
        self.c["avion_etat"] = self._etat_avion_neuf()
        self.c["bureau"] = self._bureau_neuf()
        self.c["stars"] = self._stars_neuves()
        self._recalculer_notoriete()
        self._mouvement("Économies personnelles", ap["capital"], "depart")
        h = self.heritage_disponible()
        if h:
            self._mouvement(f"Héritage du tour précédent ({h['pilote']}, bouclé)", h["montant"], "depart")
            hist = self.store.historique()
            for e in hist:
                if e.get("id") == h["id"]:
                    e["heritage_utilise"] = True
            self.store._ecrire(self.store.f_historique, hist)
        self._mouvement(f"Avance du sponsor {sp['nom']}", sp["avance"], "sponsor")
        self._journal(f"{nom} part de {dep.icao} ({dep.nom}) avec un {self.avion()['nom']}. Sponsor principal : {sp['nom']}.", "succes")
        self._ouvrir_segment(1)
        self._formalites_avant_depart(dep)
        self._stars_verifier()
        self._courrier_engagement()
        self.sauver()

    def _formalites_avant_depart(self, dep):
        """Pays du premier segment : formalités réglées avant le départ (impossible de les anticiper en jeu)."""
        seg = self.c.get("segment") or {}
        codes = [e["pays"] for o in seg.get("options", []) for e in o["etapes"]] + [self.c["route"]["etapes"][1]["pays"]]
        faits = []
        for code in dict.fromkeys(codes):
            if code in ("??", dep.pays) or self.etat_permis(code) != "absent":
                continue
            f = self.formalite(code)
            nom = self.cat.pays_info(code).get("nom", code)
            self._mouvement(f"Permis {nom} (préparé avant le départ)", -f["cout"], "permis")
            today = self.heure_locale().date().isoformat()
            self.bu["permis"][code] = {"etat": "obtenu", "date_demande": today, "date_obtention": today, "urgent": False, "type": f["type"]}
            faits.append(nom)
        if faits:
            self._journal(f"Formalités réglées avant le départ : {', '.join(faits)}.", "succes")

    def abandonner(self):
        self._exiger()
        self._terminer("abandonnée", "Abandon")

    def _terminer(self, statut, cause):
        c = self.c
        if c["statut"] != "en_cours":
            return
        c["statut"] = statut
        c["phase"] = "terminee"
        self._journal(f"Fin de campagne : {cause}.", "alerte" if statut != "bouclée" else "succes")
        self.store.archiver({
            "id": c["id"], "pilote": c["pilote_nom"], "avion": self.avion()["nom"], "cellules": c["cellule"], "difficulte": c["difficulte"],
            "depart_reel": c["date_depart_reelle"], "fin_reelle": date.today().isoformat(), "horloge_fin": c["horloge_utc"],
            "distance_nm": round(c["stats"]["distance_nm"], 1), "heures_vol": round(c["stats"]["heures_vol"], 1),
            "etapes": len(c["etapes_atteintes"]) - 1, "etapes_total": len(c["route"]["etapes"]) - 1, "legs": len(c["legs"]),
            "tresorerie": c["tresorerie"], "followers": c["social"]["followers"], "notoriete": c["jauges"]["notoriete"],
            "records": c["records"], "cause": cause, "statut": statut,
            # héritage du tour suivant : le solde final (prime d'arrivée comprise) d'un tour bouclé
            "heritage": max(0, round(c["tresorerie"])) if statut == "bouclée" else 0, "heritage_utilise": False,
        })
        self.sauver()

    # ================================================================== segments : vision par étape
    def _ouvrir_segment(self, i):
        c = self.c
        etapes = c["route"]["etapes"]
        A = self.cat.aerodromes.get(etapes[i - 1]["icao"])
        B = self.cat.aerodromes.get(etapes[i]["icao"])
        av = self.avion()
        k = calc_crs(av, self.cat.pays_info(A.pays))
        debut_local = self.heure_locale()
        if debut_local.hour >= TEMPS["heure_limite_depart"]:
            debut_local = (debut_local + timedelta(days=1)).replace(hour=TEMPS["heure_reveil"], minute=0)
        options = generer_itineraires(self.cat, A, B, av, k, debut_local, _seed(c["id"], i), imposees=self._choisir_lieux(i, A, B))
        self._lieux_en_chemin(i, options)
        prec = (c.get("segment") or {}).get("suivi") or {}
        # série de pneus poursuivie : [segment, vz] des derniers atterrissages
        touchers_avant = (prec.get("touchers_avant", []) + [[(c.get("segment") or {}).get("index", 0), v] for v in prec.get("touchers", [])])[-12:]
        seg = {"index": i, "de": A.icao, "vers": B.icao, "vers_nom": B.nom, "crs": k, "debut": c["horloge_utc"], "bilan_debut": self._bilan_instantane(),
               "debut_local": debut_local.date().isoformat(), "options": options, "choix": None, "objectif": None, "retard_subi_j": 0,
               "suivi": {"touchers": [], "touchers_avant": touchers_avant, "g_max": 1.0, "carburant_l": 0.0, "visites": [], "marqueurs": [], "surregime": False,
                         "nuit": False, "posts_sponsorises": 0, "legs": 0, "legs_surregime": 0, "posts": [], "rpm_somme": 0.0, "rpm_t": 0.0,
                         "huile_ok_s": 0.0, "extreme_s": 0.0, "approches": 0, "heures": 0.0, "triche": False}}
        c["segment"] = seg
        self._attribuer_objectifs(seg)
        # offres de partenaires (relation de star prioritaire)
        maxi = 1 if self.pil["moral"] < 30 else SPONSORS["partenaires_max"]
        deja = [p["categorie"] for p in c["partenaires"]]
        c["offres_partenaires"] = []
        no = self.sp_data.get("notoriete_offres", {})
        f_part = 1 + no.get("partenaire_par_point", 0.005) * c["jauges"]["notoriete"]   # un compte connu vaut plus cher
        f_spon = 1 + no.get("sponsor_par_point", 0.004) * max(0.0, c["jauges"]["notoriete"] - no.get("sponsor_seuil", 20))
        if len(deja) < maxi:
            offres = offres_partenaires(self.sp_data, deja, k * self.diff["generosite"] * f_part, av, _seed(c["id"], "p", i), nb=min(2, maxi - len(deja)))
            rel = c["relations"].pop("partenaire", None)
            if rel and rel not in deja and rel in self.sp_data["partenaires"]:
                prio = offres_partenaires(self.sp_data, [x for x in self.sp_data["partenaires"] if x != rel], k * 1.2 * f_part, av, _seed(c["id"], "r", i), nb=1)
                offres = prio + [o for o in offres if o["categorie"] != rel][:1]
            c["offres_partenaires"] = offres
        # sponsors (si plus de sponsor principal : après accident ou résiliation)
        c["offres_sponsors"] = []
        if not (c["sponsor"] and c["sponsor"]["actif"]):
            facteur = (0.5 + c["jauges"]["serieux"] / 100) * self.diff["generosite"] * (0.85 if self.pil["moral"] < 30 else 1) * f_spon
            offres = offres_sponsors(self.sp_data, k * facteur, _seed(c["id"], "s", i), self.diff["seuil_dur_fpm"])[:2]
            rel = c["relations"].pop("sponsor", None)
            if rel:
                offres = [o for o in offres_sponsors(self.sp_data, k * facteur * 1.1, _seed(c["id"], "rs", i), self.diff["seuil_dur_fpm"]) if o["personnalite"] == rel][:1] + offres[:1]
            c["offres_sponsors"] = offres

    def option_choisie(self):
        seg = self.c.get("segment") if self.c else None
        if not seg or not seg["choix"]:
            return None
        return next(o for o in seg["options"] if o["id"] == seg["choix"])

    def choisir_itineraire(self, option_id):
        self._exiger("sol")
        if self.changement_impose():
            raise ErreurAction("Traversée trop longue pour cet avion : le sponsor impose un autre appareil (onglet Avion) avant de partir.")
        seg = self.c["segment"]
        if seg is None:
            raise ErreurAction("Pas de segment en cours.")
        if seg["choix"]:
            raise ErreurAction("Itinéraire déjà engagé : le choix est définitif jusqu'à l'étape fixe.")
        opt = next((o for o in seg["options"] if o["id"] == option_id), None)
        if opt is None:
            raise ErreurAction("Itinéraire inconnu.")
        manque = [self.equipements[e]["nom"] for e in opt.get("exige", []) if not self.a_equipement(e)]
        if manque:
            raise ErreurAction(f"Équipement exigé pour cet itinéraire : {', '.join(manque)} (onglet Avion).")
        seg["choix"] = option_id
        seg["estime_l"] = opt["carburant_estime_l"]
        seg["objectif"] = dict(opt["objectif"], statut="en_cours", detail="")
        self._generer_rendezvous(seg, opt)
        if seg["objectif"].get("star"):
            self.c["stars"][seg["objectif"]["star"]]["defi"]["engage"] = True
        c = self.c
        self._journal(f"Itinéraire {opt['nom']} engagé vers {seg['vers']} : {opt['legs']} legs, {opt['distance_nm']:.0f} NM. "
                      f"Objectif : {opt['objectif']['titre']}.", "succes")
        manquants = [p for p in self.pays_requis() if p["code"] in opt["pays"] and p["etat"] in ("absent", "refuse")]
        if manquants:
            self._notifier("Permis à demander pour : " + ", ".join(f"{p['nom']} ({p['delai_j']} j)" for p in manquants), "Bureau", "alerte")
        self.sauver()

    def _penalite_escales_sautees(self, opt, icao_arrivee, suivi, justifie):
        """Escales annoncées puis sautées : les followers qui y attendaient sont déçus (followers et notoriété en baisse).
        Pas de pénalité si le saut est justifié (panne, terrain fermé, interruption)."""
        etapes = [e["icao"] for e in opt["etapes"]]
        k_arr = etapes.index(icao_arrivee)
        k_der = max([etapes.index(v) for v in suivi["visites"] if v in etapes] or [-1])
        sautees = [x for x in etapes[k_der + 1:k_arr] if x not in suivi.get("sautees", [])]
        if not sautees:
            return
        suivi.setdefault("sautees", []).extend(sautees)
        self._rdv_escales_sautees(sautees)
        if justifie:
            self._journal(f"Escale(s) sautée(s) : {', '.join(sautees)} (justifié, sans conséquence).")
            return
        soc = self.c["social"]
        perte = min(soc["followers"], sum(max(1, round(soc["followers"] * SOCIAL["perte_escale_sautee"])) for _ in sautees)) if soc["followers"] else 0
        soc["followers"] -= perte
        self.c["jauges"]["bonus_notoriete"] = round(self.c["jauges"]["bonus_notoriete"] - SOCIAL["notoriete_escale_sautee"] * len(sautees), 2)
        self._moral(-1 * len(sautees))
        self._recalculer_notoriete()
        lieux = ", ".join(sautees)
        self._notifier(f"Des followers attendaient le passage à {lieux} : escale{'s' if len(sautees) > 1 else ''} sautée{'s' if len(sautees) > 1 else ''}, "
                       f"déception (−{perte} followers, notoriété en baisse).", "Réseau", "alerte")

    def _leg_designe_en_cours(self, obj, depart_icao):
        """Le leg qui part de depart_icao est-il le leg désigné de l'objectif ? (tronçon, ou numéro pour les anciennes sauvegardes)"""
        cond = obj["condition"]
        if cond.get("de"):
            return depart_icao == cond["de"]
        s = self.c["segment"]["suivi"] if self.c.get("segment") else None
        return cond.get("leg") == (s["legs"] + 1 if s else 0)

    def prochaine_escale(self):
        opt = self.option_choisie()
        if not opt:
            return None
        visites = self.c["segment"]["suivi"]["visites"]
        fermes = self.c.get("fermes", [])
        idx_last = -1
        for k, e in enumerate(opt["etapes"]):
            if e["icao"] in visites:
                idx_last = k
        for e in opt["etapes"][idx_last + 1:]:
            if e["icao"] != self.c["position"]["icao"] and e["icao"] not in fermes:
                return e
        return None

    # ================================================================== sponsors et partenaires
    def signer_partenaire(self, offre_id):
        self._exiger("sol")
        c = self.c
        if c["segment"] and c["segment"]["suivi"]["legs"] > 0:
            raise ErreurAction("Les partenaires se signent à l'étape fixe, avant le premier leg du segment.")
        o = next((x for x in c["offres_partenaires"] if x["id"] == offre_id), None)
        if o is None:
            raise ErreurAction("Offre introuvable ou expirée.")
        if any(p["categorie"] == o["categorie"] for p in c["partenaires"]):
            raise ErreurAction("Catégorie déjà sous contrat (exclusivité).")
        if self.pil["moral"] < 30 and c["partenaires"]:
            raise ErreurAction("Moral trop bas : un seul partenaire possible.")
        c["partenaires"].append(dict(o, debut_segment=(c.get("segment") or {}).get("index", 0), segments_restants=o["duree"], jalons_tenus=0, jalons_partiels=0, jalons_rates=0))
        c["offres_partenaires"] = [x for x in c["offres_partenaires"] if x["id"] != offre_id]
        self._journal(f"Contrat signé avec {o['nom']} ({o['categorie_nom']}).", "succes")
        self.sauver()

    def signer_sponsor(self, offre_id):
        self._exiger("sol")
        c = self.c
        o = next((x for x in c["offres_sponsors"] if x["id"] == offre_id), None)
        if o is None:
            raise ErreurAction("Offre introuvable.")
        c["sponsor"] = dict(o, actif=True, versements=0, violations_total=0, notoriete_signature=c["jauges"]["notoriete"], renegocie=False)
        c["offres_sponsors"] = []
        self._mouvement(f"Avance du sponsor {o['nom']}", o["avance"], "sponsor")
        self._journal(f"Nouveau sponsor principal : {o['nom']}.", "succes")
        self._courrier_engagement()
        self.sauver()

    def _evaluer_clauses(self, seg, i, retard):
        c = self.c
        sp = c["sponsor"]
        violees = []
        suivi = seg["suivi"]
        for cl in sp["clauses"]:
            ok = True
            if cl["type"] == "delai":
                ok = retard <= cl["marge"] + self.diff["tolerance_delai_j"]
            elif cl["type"] == "securite":
                ok = all(abs(v) <= cl["fpm"] * TOLERANCES["fpm"] for v in suivi["touchers"]) and suivi["g_max"] <= cl["g"]
            elif cl["type"] == "audace":
                if i % cl["tranche"] == 0:
                    fenetre = [s for s in c["segments"] if s["index"] > i - cl["tranche"]] + [{"choix": seg["choix"]}]
                    ok = any(s["choix"] == "audacieux" for s in fenetre)
            elif cl["type"] == "publications":
                ok = suivi["posts_sponsorises"] >= cl["n"]
            elif cl["type"] == "image":
                ok = not suivi["nuit"]
            if not ok:
                cl["violations"] += 1
                violees.append(cl)
                self._stress(5, f"clause « {cl.get('titre', cl['type'])} » non tenue")
        return violees

    def suivi_engagements(self):
        """Clauses du sponsor principal et jalons des partenaires, en direct sur le segment en cours.
        Chaque ligne : {qui, titre, texte, etat (ok | en_cours | menace | manque), n, cible}."""
        c = self.c
        seg = c.get("segment") if c else None
        if not seg or not seg.get("choix"):
            return []
        s = seg["suivi"]
        out = []
        L = lambda qui, titre, texte, etat, n=None, cible=None, **x: out.append(
            {"qui": qui, "titre": titre, "texte": texte, "etat": etat, "n": n, "cible": cible, **x})
        sp = c.get("sponsor")
        if sp and sp.get("actif"):
            i = seg["index"]
            for cl in sp["clauses"]:
                t = cl["type"]
                if t == "delai":
                    r, m = self.retard_actuel(), cl["marge"] + self.diff["tolerance_delai_j"]
                    L(sp["nom"], "Délai", f"retard prévu à l'étape : {r} j (au plus {m} j)" if r else "à l'heure sur le planning",
                      "ok" if r == 0 else "menace" if r <= m else "manque")
                elif t == "securite":
                    pire = max((abs(v) for v in s["touchers"]), default=0)
                    ok = pire <= cl["fpm"] * TOLERANCES["fpm"] and s["g_max"] <= cl["g"]
                    det = (f"toucher le plus ferme {pire:.0f} fpm (au plus {cl['fpm']})" if pire else "aucun atterrissage pour l'instant") + \
                          f" · facteur de charge max {s['g_max']:.1f} G (au plus {cl['g']})".replace(".", ",")
                    L(sp["nom"], "Sécurité", det, "en_cours" if ok else "manque")
                elif t == "audace":
                    tr = cl["tranche"]
                    debut = i - (i - 1) % tr
                    fenetre = [x for x in c["segments"] if x["index"] >= debut] + [{"choix": seg["choix"]}]
                    fait = any(x["choix"] == "audacieux" for x in fenetre)
                    fin = debut + tr - 1
                    L(sp["nom"], "Audace", ("Audacieux choisi" if fait else "aucun Audacieux pour l'instant")
                      + f" · étapes {debut} à {fin} (contrôle à l'étape {fin})", "ok" if fait else "manque" if i == fin else "menace" if fin - i <= 1 else "en_cours")
                elif t == "publications":
                    n = s["posts_sponsorises"]
                    L(sp["nom"], "Publications", f"{n} / {cl['n']} publication(s) sponsorisée(s) sur le segment", "ok" if n >= cl["n"] else "en_cours", n, cl["n"])
                elif t == "image":
                    L(sp["nom"], "Image", "vol de nuit sur le segment" if s["nuit"] else "aucun vol de nuit", "manque" if s["nuit"] else "en_cours")
        leg = c.get("leg") if c["phase"] == "vol" else None
        titres = {"moteur": "Régime moteur", "pneumatiques": "Atterrissages", "carburant": "Consommation", "huile": "Température d'huile",
                  "avionique": "Approches stabilisées", "equipement": "Conditions extrêmes"}
        for p in c.get("partenaires", []):
            cat = p["categorie"]
            part, detail = part_jalon(p, s, seg.get("estime_l"), leg, self.ae)
            if cat == "carburant":
                est = seg.get("estime_l")
                n = s["carburant_l"] + (max(0.0, leg["carburant_debut_l"] - self.carburant_total()) if leg else 0)
                detail = f"{self.fmt_vol(n)} consommés / {self.fmt_vol(est)} estimés" if est else f"{self.fmt_vol(n)} consommés"
                part = 1.0 if not est else max(0.0, 1 - max(0.0, n / est - 1) / 0.25)
            if cat == "moteur":     # chaque leg propre fait remonter la part : jamais perdu d'avance
                etat = "en_cours" if part >= 1 else "menace"
            elif cat == "carburant":   # la consommation ne fait que monter
                etat = "en_cours" if part >= 1 else "menace" if part > 0 else "manque"
            else:
                etat = "ok" if part >= 1 else "en_cours"
            extra = {}
            if cat == "pneumatiques":
                sr = serie_pneus(p, s)
                extra = {"puces": sr["puces_avant"] + sr["puces"], "nb_avant": len(sr["puces_avant"]), "seuil": p["params"]["fpm"], "serie_n": p["params"]["n"]}
            L(p["nom"], titres.get(cat, p["categorie_nom"]), f"{detail} · à ce stade {round(p['paiement'] * part)} € sur {p['paiement']} €",
              etat, round(part * 100), 100, **extra)
        return out

    # ================================================================== actions au sol
    def acheter_carburant(self, cible_l):
        # Au sol, et aussi pendant la préparation du leg tant que le moteur n'est pas lancé :
        # le carburant ajouté est réappliqué aux réservoirs du sim par le rituel.
        self._exiger("sol", "rituel")
        if self.c["phase"] == "rituel" and (self.c["rituel"] or {}).get("pret"):
            raise ErreurAction("Moteur lancé : le plein n'est plus possible pour ce leg.")
        av = self.avion()
        ad = self.aerodrome_actuel()
        type_c = av["carburant"]
        if float(cible_l) < self.carburant_total() - 0.05:
            return self._vidanger(float(cible_l), ad, type_c)
        if ad is not None:
            dispo = self.carburant_dispo(ad.icao)
            if not dispo["dispo"]:
                raise ErreurAction(f"Pas de {type_c} à {ad.icao} : {dispo['raison']}. Repartir avec ce qui reste, ou affréter un convoi (onglet Avion).")
        prix = self.pays_info_ici()["carburant"].get(type_c)
        if prix is None and ad is not None and ad.icao in {e["icao"] for e in self.c["route"]["etapes"]}:
            prix = self.cat.pays_info("_default")["carburant"].get(type_c, 3.0) * 1.3   # étape fixe : acheminé, plus cher
        if prix is None:
            raise ErreurAction(f"{type_c} indisponible dans ce pays.")
        prix = self.prix_carburant_ici(prix)
        caps = {r["id"]: r["capacite_l"] for r in av["reservoirs"]}
        cible = min(float(cible_l), sum(caps.values()))
        ajout = round(cible - self.carburant_total(), 1)
        limite = self.limite_carburant_ici()
        if limite is not None:
            if limite <= 0:
                raise ErreurAction("Pénurie de carburant ici aujourd'hui : attendre demain ou repartir avec moins.")
            ajout = min(ajout, limite)
        if ajout <= 0.05:
            raise ErreurAction("Rien à ajouter (la vidange n'est pas gérée).")
        cout = round(ajout * prix, 2)
        if self.c["tresorerie"] - cout < self.plafond_decouvert():
            raise ErreurAction(f"Fonds insuffisants : {cout:.0f} € (plafond du découvert {self.plafond_decouvert():.0f} €). Le carburant doit être payé.")
        prix_aff = f"{prix * 3.785411784:.2f} €/gal" if self.unite_carburant() == "gal" else f"{prix:.2f} €/L"
        # payé d'abord (en liquide si le terrain l'exige : erreur sans rien changer s'il manque)
        self._payer_sur_place(f"Carburant {self.fmt_vol(ajout)} {type_c} à {ad.icao if ad else '?'} ({prix_aff})", cout, "carburant")
        place = {k: caps[k] - self.c["carburant_l"][k] for k in caps}
        tot_place = sum(place.values())
        for k in caps:
            self.c["carburant_l"][k] = round(self.c["carburant_l"][k] + ajout * place[k] / tot_place, 2)
        if limite is not None:
            for e in self.c["evenements"]:
                if e["id"] == "penurie" and e.get("icao") == ad.icao:
                    e["litres"] = max(0, e["litres"] - ajout)
        self.sauver()

    def _vidanger(self, cible, ad, type_c):
        """Retirer du carburant (trop mis) : repris à 80 % du prix local si l'aérodrome en vend, sinon perdu."""
        retrait = round(self.carburant_total() - max(0.0, cible), 1)
        tot = self.carburant_total()
        for k in self.c["carburant_l"]:
            self.c["carburant_l"][k] = round(max(0.0, self.c["carburant_l"][k] - retrait * self.c["carburant_l"][k] / tot), 2)
        prix = self.pays_info_ici()["carburant"].get(type_c)
        reprise = round(retrait * self.prix_carburant_ici(prix) * REPRISE_VIDANGE, 2) if prix is not None and (ad is None or ad.vend(type_c)) else 0.0
        self._avancer(15 * 60)
        if reprise > 0:
            self._mouvement(f"Vidange {self.fmt_vol(retrait)} {type_c} à {ad.icao if ad else '?'} (reprise à 80 %)", reprise, "carburant")
        else:
            self._journal(f"Vidange {self.fmt_vol(retrait)} {type_c} : pas de reprise ici, carburant perdu.")
        self.sauver()

    # ================================================================== réseau social
    def _recalculer_notoriete(self):
        s = self.c["social"]
        eng = soc.engagement(s["posts"], s["followers"])
        self.c["jauges"]["notoriete"] = soc.notoriete(s["followers"], eng, self.c["jauges"]["bonus_notoriete"])
        self.c["jauges"]["engagement"] = round(eng, 3)
        for p in PALIERS_FOLLOWERS:
            if s["followers"] >= p and p not in s.get("paliers", []):
                s.setdefault("paliers", []).append(p)
                self._moral(5)
                self._notifier(f"Palier franchi : {p:,} followers !".replace(",", " "), "Réseau", "succes")
                self._stars_verifier()

    def _lieu(self, lat, lon, pays):
        ad, d = self.cat.aerodromes.nearest(lat, lon, 30)
        nom_pays = self.cat.pays_info(pays).get("nom", pays)
        return f"{ad.nom}, {nom_pays}" if ad else nom_pays

    def regler_dossier_captures(self, dossier):
        if self.c is None:
            raise ErreurAction("Aucune campagne.")
        self.c["social"]["dossier_captures"] = dossier
        self.sauver()

    def ajouter_capture(self, fichier, releve, virtuelle=False):
        if not self.active:
            return None
        s = self.c["social"]
        if fichier and any(x.get("fichier") == fichier for x in s["captures"]):
            return None   # déjà connue (relance du serveur, nouvelle surveillance du dossier)
        sans_tel = releve is None
        if sans_tel:
            # Image du jour sans télémétrie correspondante (prise avant la surveillance ou sim déconnecté) :
            # acceptée, rattachée à la position actuelle, sans bonus de lieu ni de phase de vol.
            pos = self.c["position"]
            ad = self.aerodrome_actuel()
            releve = {"lat": pos["lat"], "lon": pos["lon"], "alt_ft": None, "hauteur_sol_ft": 0, "au_sol": True, "vs_kt": 0,
                      "horloge": _iso(self.horloge_actuelle()), "phase": self.c["phase"], "pays": ad.pays if ad else "??"}
        meta = {k: releve.get(k) for k in ("lat", "lon", "alt_ft", "hauteur_sol_ft", "au_sol", "vs_kt", "horloge", "phase", "pays",
                                            "vent_kt", "visibilite_m", "precip", "temp_c")}
        elev = elevation_soleil(meta["lat"], meta["lon"], _dt(meta["horloge"]))
        meta["lumiere"], _ = soc.lumiere(elev)
        meta["soleil"] = round(elev, 1)
        meta["meteo_dramatique"] = bool((releve.get("precip") or 0) > 2 or (releve.get("vent_kt") or 0) >= 25
                                        or (releve.get("visibilite_m") or 99999) < 3000)
        ad, d = self.cat.aerodromes.nearest(meta["lat"], meta["lon"], 5)
        meta["terrain_sommaire"] = bool(ad and not ad.dur and meta["au_sol"])
        meta["contextes"] = self.contextes_actifs()
        meta["sans_telemetrie"] = sans_tel
        cap = {"id": uuid.uuid4().hex[:10], "fichier": fichier, "virtuelle": virtuelle, "publiee": False, "meta": meta}
        s["captures"].append(cap)
        s["captures"] = s["captures"][-80:]
        self._journal(f"Nouvelle capture ({'sans télémétrie' if sans_tel else 'en vol' if not meta['au_sol'] else 'au sol'}, {meta['lumiere']}).")
        self.sauver()
        return cap

    def etat_capture(self, cap):
        """Délai de publication (heure locale du lieu de la photo) : le jour de la prise de vue, avec bonus de fraîcheur ;
        le lendemain encore, en souvenir (attrait ×0,7) ; ensuite, expirée."""
        prise = _dt(cap["meta"]["horloge"])
        lon = cap["meta"].get("lon")
        loc = self.heure_locale(prise, lon)
        minuit = datetime.combine(loc.date() + timedelta(days=1), datetime.min.time(), tzinfo=loc.tzinfo) - timedelta(hours=self.decalage_local(lon))
        fin = minuit + timedelta(days=1)
        now = self.horloge_actuelle()
        age_h = max(0.0, (now - prise).total_seconds() / 3600)
        veille = now >= minuit
        bonus = SOCIAL["decote_veille"] if veille else 1.3 if age_h <= 1 else 1.15 if age_h <= 3 else 1.0
        return {"expire": _iso(fin), "expiree": now >= fin, "reste_h": round(max(0.0, (fin - now).total_seconds() / 3600), 1),
                "age_h": round(age_h, 1), "bonus_fraicheur": bonus, "veille": veille}

    def capture(self, cid):
        return next((x for x in self.c["social"]["captures"] if x["id"] == cid), None) if self.c else None

    def apercu_publication(self, capture_id, sponsorise, legende=None):
        cap = self.capture(capture_id)
        if cap is None:
            raise ErreurAction("Capture introuvable.")
        s = self.c["social"]
        ctx = set(cap["meta"].get("contextes", [])) | set(self.contextes_actifs())
        a, facteurs, lum, elev = soc.attrait(cap, s["posts"], _iso(self.horloge_actuelle()), "etape" in ctx or self.a_etape_fixe())
        facteurs["meteo"] = 1.3 if cap["meta"].get("meteo_dramatique") else 1.0
        if cap["meta"].get("sans_telemetrie"):
            facteurs["lieu"] = min(facteurs.get("lieu", 1.0), 1.0)
            facteurs["verification"] = 0.8   # lieu et moment non vérifiés par la télémétrie
        if ctx & {"panne", "record", "maladie", "avion"}:
            facteurs["contexte"] = 1.4
        facteurs["fraicheur"] = self.etat_capture(cap)["bonus_fraicheur"]   # photo de la veille : souvenir, attrait ×0,7
        a = 1.0
        for v in facteurs.values():
            a *= v
        a = round(a, 2)
        remunere = bool(sponsorise or self.hashtag_partenariat(legende))   # sponsorisé ou partenariat rémunéré d'une marque
        sat = soc.saturation(s["posts"], _iso(self.horloge_actuelle()), remunere)
        likes, nouveaux = soc.resultat(s["followers"], a, sat, remunere)
        return {"attrait": a, "remunere": remunere, "facteurs": facteurs, "lumiere": lum, "soleil": elev, "saturation": sat, "likes": likes,
                "nouveaux": nouveaux, "contextes": sorted(ctx), "briefs": self.briefs_pour_capture(cap)}

    # ------------------------------------------------------------ profil Altigram
    def profil_ig(self):
        p = self.c["social"].setdefault("profil", {})
        return {"nom": self.c["pilote_nom"], "pseudo": self.c["pseudo"].lstrip("@"), "bio": p.get("bio", ""),
                "lien": p.get("lien", ""), "avatar": p.get("avatar"),
                "avatar_url": f"/api/captures/{p['avatar']}/image" if p.get("avatar") and self.capture(p["avatar"]) else None}

    def modifier_profil(self, nom, pseudo, bio, lien, avatar):
        c = self.c
        nom = (nom or "").strip()[:30]
        if not nom:
            raise ErreurAction("Le nom ne peut pas être vide.")
        pseudo = re.sub(r"[^a-z0-9._]", "", unicodedata.normalize("NFKD", (pseudo or "").lower()).encode("ascii", "ignore").decode())[:30]
        if len(pseudo) < 3:
            raise ErreurAction("Nom d'utilisateur : 3 caractères minimum (lettres, chiffres, point, tiret bas).")
        if avatar and self.capture(avatar) is None:
            raise ErreurAction("Photo introuvable.")
        c["pilote_nom"], c["pseudo"] = nom, "@" + pseudo
        prof = c["social"].setdefault("profil", {})
        prof.update({"bio": (bio or "").strip()[:150], "lien": (lien or "").strip()[:60], "avatar": avatar or None})
        self.sauver()
        return self.profil_ig()

    def supprimer_publication(self, post_id):
        """Supprime une publication du fil. Les abonnés gagnés restent ; la photo ne compte plus pour les objectifs."""
        self._exiger()
        s = self.c["social"]
        post = next((p for p in s["posts"] if p["id"] == post_id), None)
        if post is None:
            raise ErreurAction("Publication introuvable.")
        s["posts"].remove(post)
        seg = self.c.get("segment")
        if seg:
            avant = len(seg["suivi"]["posts"])
            seg["suivi"]["posts"] = [p for p in seg["suivi"]["posts"] if p.get("id") != post_id]
            if post["type"] == "sponsorise" and len(seg["suivi"]["posts"]) < avant:
                seg["suivi"]["posts_sponsorises"] = max(0, seg["suivi"]["posts_sponsorises"] - 1)
        self._recalculer_notoriete()
        self._journal("Publication supprimée du fil.")
        self.sauver()

    def publier(self, capture_id, legende, sponsorise):
        self._exiger()
        cap = self.capture(capture_id)
        if cap is None or cap["publiee"]:
            raise ErreurAction("Capture introuvable ou déjà publiée.")
        if self.etat_capture(cap)["expiree"]:
            raise ErreurAction(t("altigram.capture_expiree"))
        s = self.c["social"]
        h = self.horloge_actuelle()
        jour = [p for p in s["posts"] if p["type"] != "resume" and _dt(p["horloge"]).date() == h.date()]
        if len(jour) >= SOCIAL["posts_max_par_jour"]:
            raise ErreurAction(f"Maximum {SOCIAL['posts_max_par_jour']} publications par jour de campagne.")
        mention = None
        if sponsorise:
            noms = ([self.c["sponsor"]["nom"]] if self.c["sponsor"] and self.c["sponsor"]["actif"] else []) + [p["nom"] for p in self.c["partenaires"]]
            if not noms:
                raise ErreurAction("Aucun sponsor ou partenaire à mentionner.")
            mention = noms[0]
        partenariat = self.hashtag_partenariat(legende)   # hashtag d'une marque : partenariat rémunéré
        r = self.apercu_publication(capture_id, sponsorise, legende)
        m = cap["meta"]
        post = {"id": uuid.uuid4().hex[:10], "type": "sponsorise" if sponsorise else "photo", "horloge": _iso(h),
                "capture_id": cap["id"], "legende": (legende or "").strip()[:300], "mention": mention, "partenariat": partenariat,
                "likes": r["likes"], "nouveaux": r["nouveaux"], "attrait": r["attrait"], "facteurs": r["facteurs"],
                "lumiere": r["lumiere"], "pays": m["pays"], "lat": m["lat"], "lon": m["lon"], "au_sol": m["au_sol"],
                "capture_au_sol": m["au_sol"], "capture_horloge": m["horloge"], "contextes": r["contextes"],
                "agl_ft": m.get("hauteur_sol_ft"), "soleil": m.get("soleil"),
                "commentaires": int(r["likes"] * random.uniform(0.03, 0.07)), "lieu": self._lieu(m["lat"], m["lon"], m["pays"])}
        cap["publiee"] = True
        self._stars_evenement("premier_pas")   # Maman s'abonne avant tout le monde
        s["posts"].append(post)
        s["followers"] += r["nouveaux"]
        s["dernier_post"] = _iso(h)
        self._stars_publication(post, cap)
        self._marques_publication(post, cap)
        self._lieu_atteint(self._obj(), post=post)   # photo en vol au-dessus du site d'un défi d'influenceur
        self._stars_verifier()
        seg = self.c["segment"]
        if seg:
            if sponsorise:
                seg["suivi"]["posts_sponsorises"] += 1
            seg["suivi"]["posts"].append({k: post[k] for k in ("id", "au_sol", "lat", "lon", "likes", "agl_ft", "soleil")} | {"sponsorise": sponsorise})
        if r["attrait"] >= 2:
            self._moral(2)
        self._recalculer_notoriete()
        self._journal(f"Publication : {post['likes']} likes, +{post['nouveaux']} followers.", "succes")
        self.sauver()
        return post

    def _publier_resume(self, seg, i, retard, objectif, facteur_likes):
        s = self.c["social"]
        incidents = sum(1 for v in seg["suivi"]["touchers"] if abs(v) > self.diff["seuil_dur_fpm"])
        a = (1.0 + (0.4 if objectif and objectif["statut"] == "reussi" else 0) + (0.3 if retard <= 1 else 0)) * facteur_likes
        likes, nouveaux = soc.resultat(s["followers"], a, 0.0, False)
        opt = self.option_choisie()
        post = {"id": uuid.uuid4().hex[:10], "type": "resume", "horloge": self.c["horloge_utc"], "capture_id": None,
                "legende": f"Étape {i} atteinte : {seg['vers_nom']} ({seg['vers']})", "mention": None, "likes": likes, "nouveaux": nouveaux,
                "attrait": round(a, 2), "facteurs": {}, "pays": self.aerodrome_actuel().pays, "lat": self.c["position"]["lat"],
                "lon": self.c["position"]["lon"], "au_sol": True, "contextes": ["etape"],
                "stats": {"segment": f"{seg['de']} → {seg['vers']}", "itineraire": opt["nom"] if opt else "—", "legs": seg["suivi"]["legs"],
                          "carburant_l": round(seg["suivi"]["carburant_l"]), "heures": round(seg["suivi"]["heures"], 1),
                          "objectif": objectif["titre"] if objectif else "—", "objectif_statut": objectif["statut"] if objectif else "—",
                          "retard_j": retard, "incidents": incidents, "trace": opt["trace"] if opt else []}}
        post["commentaires"] = int(likes * random.uniform(0.04, 0.09))
        post["lieu"] = f"{seg['vers_nom']}, {self.pays_info_ici().get('nom', '')}"
        s["posts"].append(post)
        s["followers"] += nouveaux
        self._stars_publication(post, None)

    def _nouveau_jour(self, d):
        c = self.c
        s = c["social"]
        c["pilote"]["service_jour"], c["pilote"]["service_h"] = d.isoformat(), 0.0   # nouveau jour : compteur d'activité remis à zéro
        jours = (d - _dt(s["dernier_post"]).date()).days if s["dernier_post"] else (d - date.fromisoformat(c["planning"][0]["date"])).days
        if jours >= SOCIAL["jours_sans_post_erosion"]:
            perte = int(s["followers"] * SOCIAL["erosion_par_jour"])
            if perte > 0:
                s["followers"] -= perte
                self._journal(f"Pas de publication depuis {jours} jours : −{perte} followers.", "alerte")
                self._moral(-1)
        j = c["jauges"]
        j["bonus_notoriete"] = round(max(-10.0, min(soc.BONUS_NOTORIETE_MAX, j["bonus_notoriete"])), 2)   # plafond
        if jours >= SOCIAL["jours_sans_post_erosion"] and j["bonus_notoriete"] > 0:
            j["bonus_notoriete"] = round(max(0.0, j["bonus_notoriete"] - 0.3), 2)   # le public oublie sans nouvelles
        recents = [p for p in s["posts"] if p["type"] != "resume"][-9:]
        if len(recents) >= 6 and sum(1 for p in recents if p["type"] == "sponsorise" or p.get("partenariat")) > len(recents) / 3:
            s["followers"] -= int(s["followers"] * 0.01)
        self._rdv_verifier_jour(d)
        self._recalculer_notoriete()
        self._avatar_jour()
        self._finances_jour()
        self._permis_jour(d)

    # ================================================================== rituel de départ
    def demarrer_rituel(self, destination=None, meteo_live=False):
        self._exiger("sol")
        if self.c["etape_suivante"] >= len(self.c["route"]["etapes"]):
            raise ErreurAction("Fin du tracé disponible.")
        if not self.option_choisie():
            raise ErreurAction("L'itinéraire du segment doit d'abord être choisi (onglet Itinéraire).")
        b = self.blocage_actif()
        if b:
            raise ErreurAction(f"{b['titre']} : départs bloqués. Attendre (onglet Itinéraire).")
        cp = self.c.get("controle_passeport")
        if cp:
            raise ErreurAction(t("passeport.depart_bloque", pays=cp["pays"]))
        self._eval_differe()
        dest = destination
        if not dest:
            pe = self.prochaine_escale()
            dest = pe["icao"] if pe else None
        if dest and self.cat.aerodromes.get(dest) is None:
            raise ErreurAction("Destination inconnue.")
        if self._tirer_imprevu(dest):   # imprévu : départ reporté au lendemain (ou plus), pas de préparation aujourd'hui
            self.sauver()
            return
        if self.c["segment"]["suivi"]["legs"] == 0 and (self.c["offres_partenaires"] or self.c["offres_sponsors"]):
            self.c["offres_partenaires"], self.c["offres_sponsors"] = [], []
            self._journal("Offres non signées : expirées au départ de l'étape.")
        self.pil.pop("matin_village", None)   # départ : la matinée au village est passée
        self._avancer(TEMPS["preparation_h"] * 3600)
        self._service(TEMPS["preparation_h"])
        self._g("fatigue", AVATAR["fatigue_preparation"])
        self.c["rituel"] = {"destination": dest, "pret": False, "debut": self.c["horloge_utc"], "meteo_live": bool(meteo_live)}
        self.c["phase"] = "rituel"
        self._journal("Préparation au sol (1 h). Préparation du vol en cours.")
        self.sauver()

    def declarer_meteo_live(self, actif):
        self._exiger("rituel")
        self.c["rituel"]["meteo_live"] = bool(actif)
        self.sauver()

    def annuler_rituel(self):
        self._exiger("rituel")
        self.c["phase"] = "sol"
        self.c["rituel"] = None
        self.sauver()

    def _controles_geo(self, pos, ad):
        """Contrôles indicatifs du leg déclaré : douane, zones interdites, relief, désert (calculés une fois par destination)."""
        cle = (pos["icao"], ad.icao)
        if getattr(self, "_cache_geo", (None,))[0] != cle:
            dep = self.cat.aerodromes.get(pos["icao"])
            a = analyser_leg((pos["lat"], pos["lon"]), (ad.lat, ad.lon))
            out = []
            fixes = {e["icao"] for e in self.c["route"]["etapes"]}
            if dep and douane_requise(dep.pays, ad.pays):
                ok = ad.douane or ad.icao in fixes
                out.append(("douane", "Douane à l'arrivée", ok, "Aéroport douanier" if ok else "Pas de douane : entrée irrégulière (amende)"))
            for z in a["zones"]:
                out.append((f"zone_{z['id']}", f"Contourner {z['nom']}", False, f"{z['motif'].capitalize()} sur la ligne droite : amende si pénétration"))
            pl = plafond_avion(self.avion())
            for m in a["massifs"]:
                if m["plancher_ft"] + MARGE_PLAFOND_FT > pl:
                    out.append((f"relief_{m['id']}", f"Relief : {m['nom']}", False, f"≈ {m['plancher_ft']} ft, au-dessus du plafond ({pl} ft) : contourner"))
                elif m["plancher_ft"] > ALTITUDE_OXYGENE_FT:
                    ox = self.a_equipement("oxygene")
                    out.append((f"relief_{m['id']}", f"Relief : {m['nom']}", ox, f"≈ {m['plancher_ft']} ft" + ("" if ox else " : oxygène conseillé")))
            self._cache_geo = (cle, out)
        return self._cache_geo[1]

    def _heure_attendue(self):
        h = self.horloge()
        return h.year, h.timetuple().tm_yday, h.month, h.hour

    def _ecart_heure_depart(self, tel):
        """Écart (minutes, de −720 à +720) entre l'heure UTC du sim et celle du jeu, et le mois est-il le bon ?"""
        h = self.horloge_actuelle()
        sim_min = int(tel.zulu_s // 60) % 1440
        jeu_min = h.hour * 60 + h.minute
        return ((sim_min - jeu_min + 720) % 1440) - 720, tel.zulu_mois == h.month

    def _controler(self, tel):
        av = self.avion()
        pos = self.c["position"]
        out = []

        def add(cid, domaine, libelle, ok, detail="", bloquant=True, manuel=False):
            out.append({"id": cid, "domaine": domaine, "libelle": libelle, "ok": ok, "detail": detail, "bloquant": bloquant, "manuel": manuel})

        if tel is None:
            add("sim", "avion", "Simulateur non connecté", False, "En attente de MSFS")
            return out, False
        rit = self.c["rituel"]
        pret = rit["pret"]
        ok_av = match_aircraft(av, tel.titre, tel.modele)
        add("avion", "avion", "Bon avion", ok_av, f"Chargé : {tel.titre or '?'}" + ("" if ok_av else f" — attendu : {av['nom']}"))
        add("moteur", "avion", "Moteur coupé", (not tel.moteur) or pret, "Démarrage autorisé" if pret else "")
        ecarts = []
        for r in av["reservoirs"]:
            voulu = self.c["carburant_l"][r["id"]]
            lu = tel.reservoirs_gal.get(r["simvar"])
            lu_l = lu * LITRES_PAR_GALLON if lu is not None else None
            if lu_l is None or abs(lu_l - voulu) > RITUEL["tolerance_carburant_l"]:
                ecarts.append(f"{r['id']} {self.fmt_vol(voulu)} (sim {'?' if lu_l is None else self.fmt_vol(lu_l)})")
        add("carburant", "avion", "Carburant imposé", not ecarts or pret, "; ".join(ecarts) if ecarts and not pret else self.fmt_vol(self.carburant_total()))
        # chargement : fait par le joueur dans MSFS, vérifié ici (sous-chargé = bloquant, surchargé = pénalité au décollage)
        att = self.chargement_attendu()["total_kg"]
        if tel.chargement_lb is None:
            add("chargement", "avion", "Chargement conforme", bool(rit.get("chargement_ok")),
                f"Attendu {self.fmt_masse(att)} (détail : onglet Avion) — stations illisibles : charger dans MSFS puis cliquer", manuel=True)
        else:
            sim_kg = tel.chargement_lb * KG_PAR_LB
            ecart = sim_kg - att
            sous, sur = ecart < -CHARGEMENT["tolerance_sous_kg"], ecart > CHARGEMENT["tolerance_sur_kg"]
            add("chargement", "avion", "Chargement conforme", not sous and not sur,
                f"Attendu {self.fmt_masse(att)}, sim {self.fmt_masse(sim_kg)}"
                + (f" — il manque {self.fmt_masse(-ecart)} : compléter le chargement dans MSFS (détail : onglet Avion)" if sous
                   else f" — surcharge de {self.fmt_masse(ecart)} : pénalité au décollage" if sur else ""),
                bloquant=sous)
        if tel.masse_totale_lb and tel.masse_max_lb and tel.masse_totale_lb > tel.masse_max_lb + 1:
            add("mtow", "avion", "Masse au décollage", False,
                f"{self.fmt_masse(tel.masse_totale_lb * KG_PAR_LB)} pour {self.fmt_masse(tel.masse_max_lb * KG_PAR_LB)} maximum : pénalité au décollage",
                bloquant=False)
        if self.ae["pannes"]:
            add("pannes", "avion", "Pannes actives", True, ", ".join(p["nom"] for p in self.ae["pannes"]) + " — réappliquées dans le sim", bloquant=False)
        if self.huile_affichee() < 0.6 * av["huile_capacite_l"]:   # dernier relevé de la jauge (inspection)
            add("huile", "avion", "Niveau d'huile", False, f"{self.fmt_huile(self.huile_affichee())} au dernier relevé : bas, risque de panne moteur accru", bloquant=False)
        d = haversine_nm(tel.lat, tel.lon, pos["lat"], pos["lon"])
        add("aerodrome", "itineraire", f"Au sol à {pos['icao']}", tel.au_sol and d <= RITUEL["rayon_aerodrome_nm"], f"{d:.1f} NM" + ("" if tel.au_sol else ", en l'air"))
        an, jour, mois, heure = self._heure_attendue()
        ecart_min, bon_mois = self._ecart_heure_depart(tel)
        ok_h = bon_mois and abs(ecart_min) <= RITUEL_TOLERANCE_HEURE_MIN   # réglée à la minute, tolérance d'une heure
        essais = rit.get("essais_heure", 0)
        manuel = essais >= 2 and not ok_h
        hj = self.horloge()
        s_min = int(tel.zulu_s // 60) % 1440
        add("heure", "itineraire", "Mois et heure imposés", ok_h,
            f"Attendu : {MOIS_NOMS[mois]}, {hj.hour:02d}:{hj.minute:02d} UTC (à une heure près) · sim : {MOIS_NOMS.get(tel.zulu_mois, '?')}, {s_min // 60:02d}:{s_min % 60:02d} UTC"
            + (" — le sim n'a pas suivi : date et heure à régler à la main dans MSFS (menu Heure et météo)" if manuel else ""))
        if self.nogo_du_jour():   # après un no-go météo : météo réglée à la main permise, pour ne pas attendre en vrai
            add("meteo", "itineraire", "Météo live, ou réglée à la main (no-go de la veille)", rit.get("meteo_live", False),
                "Validé" if rit.get("meteo_live") else "Après le no-go, une météo clémente réglée à la main dans MSFS est permise : cliquer une fois réglée", manuel=True)
        else:
            add("meteo", "itineraire", "Météo réelle (live) activée dans MSFS", rit.get("meteo_live", False),
                "Validé" if rit.get("meteo_live") else "À valider manuellement : cliquer une fois la météo live activée", manuel=True)
        dest = rit["destination"]
        if dest:
            ok_ifr, lib_ifr, det_ifr, bloq_ifr = self.controle_ifr(dest)
            add("ifr", "itineraire", lib_ifr, ok_ifr, det_ifr, bloquant=bloq_ifr)
            ad = self.cat.aerodromes.get(dest)
            dist = haversine_nm(pos["lat"], pos["lon"], ad.lat, ad.lon)
            portee = self.portee_nm()
            av_ = self.avion()
            brute = self.carburant_total() / av_["conso_l_h"] * av_["vitesse_kt"]   # sans réserve : au-delà, l'avion n'arrive pas
            impossible = dist > brute
            add("portee", "itineraire", f"Autonomie vers {dest}", dist <= portee,
                f"{dist:.0f} NM / portée {portee:.0f} NM (réserve {RESERVE_MIN} min)"
                + (" — carburant insuffisant pour l'atteindre : départ possible, au risque de la panne sèche, ou ravitaillement "
                   "en route (arrêt sur un terrain avec carburant : déroutement sans pénalité)" if impossible else " — réserve entamée" if dist > portee else ""),
                bloquant=False)
            for cid, lib, ok, det in self._controles_geo(pos, ad):
                add(cid, "itineraire", lib, ok, det, bloquant=False)
            ep = self.etat_permis(ad.pays)
            nom_pays = self.cat.pays_info(ad.pays).get("nom", ad.pays)
            add("permis", "itineraire", f"Permis {nom_pays}", ep in ("inutile", "obtenu"),
                {"inutile": "Aucune formalité", "obtenu": "Valide", "demande": "Demande en cours", "absent": "À demander (onglet Bureau)", "refuse": "Refusé"}[ep])
        obj = self._obj()
        if obj and obj.get("chronometre") and self._leg_designe_en_cours(obj, pos["icao"]):
            add("chrono", "itineraire", "Objectif chronométré sur ce leg", True, "Accélération du temps interdite", bloquant=False)
        ok_apte, raison = self.apte()
        p = self.pil
        add("aptitude", "pilote", "Pilote apte", ok_apte, raison or f"Fatigue {p['fatigue']:.0f}, santé {p['sante']:.0f}" + (" — repos conseillé" if p["fatigue"] >= AVATAR["alerte"] else ""))
        return out, all(x["ok"] for x in out if x["bloquant"])

    def _commandes_reglage(self, tel):
        if tel is None or tel.moteur or self.c["rituel"]["pret"]:
            return []
        if time.monotonic() - self._dernier_reglage < 3:
            return []
        self._dernier_reglage = time.monotonic()
        cmds = []
        for r in self.avion()["reservoirs"]:
            voulu_gal = self.c["carburant_l"][r["id"]] / LITRES_PAR_GALLON
            lu = tel.reservoirs_gal.get(r["simvar"])
            if lu is None or abs(lu - voulu_gal) * LITRES_PAR_GALLON > RITUEL["tolerance_carburant_l"] / 2:
                cmds.append(("reservoir", r["simvar"], round(voulu_gal, 3)))
        an, jour, mois, heure = self._heure_attendue()
        ecart_min, bon_mois = self._ecart_heure_depart(tel)
        rit = self.c["rituel"]
        # l'appli règle l'heure à la minute près (au-delà de 2 min d'écart) ; le contrôle tolère une heure
        if (not bon_mois or abs(ecart_min) > 2) and rit.get("essais_heure", 0) < 2:
            # Réglage erratique signalé sous MSFS 2024 : deux essais au plus (espacés), puis réglage manuel.
            if time.monotonic() - rit.get("_t_heure", 0) >= 8:
                rit["essais_heure"] = rit.get("essais_heure", 0) + 1
                rit["_t_heure"] = time.monotonic()
                # date seulement si le mois est faux ; sinon l'heure et les minutes
                cmds.append(self._cmd_heure_complete(tel))
                self._suivi_minutes = {"jusqu": time.monotonic() + 40, "dernier": time.monotonic(), "essais": 0}
        return cmds + self._sync_pannes()

    # ================================================================== boucle
    def recaler_heure_sim(self):
        """Clic sur l'heure locale du bandeau : l'heure du simulateur est remise sur celle du jeu (à la minute)."""
        if not self.active:
            raise ErreurAction("Aucune campagne en cours.")
        self._recalage_heure = True

    def _cmd_heure_complete(self, tel, h=None):
        """Commande de réglage complet : année (si différente), jour de l'année (donc le mois), heure, minutes, secondes à
        zéro. Les secondes ne se règlent pas : à 30 s ou plus, on vise la minute suivante (écart d'une demi-minute au plus)."""
        h = h or self.horloge_actuelle()
        if h.second >= 30:
            h = h + timedelta(seconds=60 - h.second)
        an = h.year if (tel is None or tel.zulu_annee != h.year) else None
        return ("heure", an, h.timetuple().tm_yday, h.hour, h.minute, True)

    def _cmd_minutes(self, tel):
        """Après un réglage de l'heure : si l'heure est bonne mais pas les minutes, renvoie les minutes seules
        (MSFS 2024 les perd parfois quand elles suivent le réglage de l'heure). Trois essais au plus, toutes les 4 s."""
        sv = getattr(self, "_suivi_minutes", None)
        if not sv or tel is None or not tel.zulu_annee:
            return []
        if time.monotonic() > sv["jusqu"] or sv["essais"] >= 3:
            self._suivi_minutes = None
            return []
        ecart, _ = self._ecart_heure_depart(tel)
        if abs(ecart) <= 2:
            self._suivi_minutes = None
            return []
        if time.monotonic() - sv["dernier"] < 4:
            return []
        sv["dernier"], sv["essais"] = time.monotonic(), sv["essais"] + 1
        return [("minutes", self.horloge_actuelle().minute)]

    def _cmd_recalage(self, tel):
        motif = getattr(self, "_recalage_heure", False)
        if not motif or tel is None:
            return self._cmd_minutes(tel)
        self._recalage_heure = False
        h = self.horloge_actuelle()   # en vol, l'horloge du jeu avance avec le leg (horloge() reste à l'heure du départ)
        heure = h.hour
        self._suivi_minutes = {"jusqu": time.monotonic() + 40, "dernier": time.monotonic(), "essais": 0}
        leg = self.c.get("leg") if self.c["phase"] == "vol" else None
        if leg is not None:
            # recalage demandé par le joueur : l'heure du jeu devient la référence du contrôle, sans alerte pendant le réglage
            leg["heure_sim"] = {"ref": 0, "depuis": None, "sanction": False, "pause": time.time() + 40}
        quoi = "Reprise après la pause : heure" if motif == "pause" else "Heure"
        self._journal(f"{quoi} du simulateur recalée sur celle du jeu : {h.hour:02d}:{h.minute:02d} UTC.", "info")
        self.sauver()
        return [self._cmd_heure_complete(tel, h)]   # jour, heure, minutes, secondes

    def tick(self, tel):
        self.tel = tel
        self.controles = []
        if not self.active:
            return []
        pre = self._cmd_recalage(tel)
        phase = self.c["phase"]
        if phase == "rituel":
            return pre + self._tick_rituel(tel)
        if phase == "vol":
            cmds = self._tick_vol(tel)
            if self.active and self.c["phase"] == "vol" and time.monotonic() - self._derniere_sauvegarde > 10:
                self.sauver()
            return pre + cmds
        return pre

    def _tick_rituel(self, tel):
        cmds = self._commandes_reglage(tel)
        checks, ok = self._controler(tel)
        self.controles = checks
        rit = self.c["rituel"]
        if ok and not rit["pret"] and tel and not tel.moteur:
            rit["pret"] = True
            self._journal("Préparation du vol validée : démarrage moteur autorisé.", "succes")
            self.sauver()
        elif rit["pret"] and not ok:
            rit["pret"] = False
            self.sauver()
        if rit["pret"] and tel and tel.moteur:
            self._debut_leg(tel)
        return cmds

    # ================================================================== vol
    def _litres_sim(self, tel):
        out = {}
        for r in self.avion()["reservoirs"]:
            g = tel.reservoirs_gal.get(r["simvar"])
            if g is not None:
                out[r["id"]] = g * LITRES_PAR_GALLON
        return out

    def _debut_leg(self, tel):
        c = self.c
        pos = c["position"]
        obj = (c.get("segment") or {}).get("objectif")
        if obj and obj.get("statut") in ("reussi", "echoue", "sans_objet"):
            obj["archive"] = True   # objectif terminé : replié au leg suivant (il reste consultable)
        c["usure_taux"] = []          # graphique d'usure : temps réel du leg en cours, pas d'historique
        self._echantillon_usure(force=True)
        c["leg"] = {
            "numero": len(c["legs"]) + 1, "de": pos["icao"], "prevu": c["rituel"]["destination"], "debut": c["horloge_utc"],
            "secondes_sim": 0.0, "secondes_air": 0.0, "dernier_abs": tel.temps_abs_s, "dernier_lat": tel.lat, "dernier_lon": tel.lon,
            "distance_nm": 0.0, "carburant_debut_l": self.carburant_total(), "dernier_carburant_l": sum(self._litres_sim(tel).values()),
            "au_sol": tel.au_sol, "en_vol": not tel.au_sol, "derniere_vz": 0.0, "g_max": tel.g, "taux_max": tel.taux_sim, "alt_max": tel.alt_ft,
            "decollages": 0, "atterrissages": [], "alertes": [], "hors_aerodrome_signale": False, "panne": False, "nuit": False,
            "meteo_difficile": False, "altis": [], "vz_finale": [], "titre": tel.titre,
        }
        ad_p = self.cat.aerodromes.get(c["leg"]["prevu"]) if c["leg"]["prevu"] else None
        if ad_p:   # parti sans assez de carburant pour la destination : un arrêt pour ravitailler sera justifié
            av_ = self.avion()
            brute = self.carburant_total() / av_["conso_l_h"] * av_["vitesse_kt"]
            c["leg"]["court"] = haversine_nm(pos["lat"], pos["lon"], ad_p.lat, ad_p.lon) > brute
        c["leg"]["usure_charge"] = self._penalite_chargement(tel)
        c["leg"]["fatigue_debut"] = round(self.pil["fatigue"])
        c["leg"]["usure_debut"] = dict(self.ae["usure"])
        c["leg"]["tresorerie_debut"] = c["tresorerie"]
        c["leg"]["rituel"] = dict(c["rituel"])   # gardée : moteur coupé avant le décollage = préparation toujours valable
        c["phase"] = "vol"
        c["rituel"] = None
        self.ae["pannes_leg"] = 0
        self._immobile_depuis = None
        self._journal(f"Leg {c['leg']['numero']} : mise en route à {pos['icao']}.")
        self._stars_evenement("premier_pas")
        self.sauver()

    def _alerte_leg(self, code, texte):
        leg = self.c["leg"]
        if code not in [a["code"] for a in leg["alertes"]]:
            leg["alertes"].append({"code": code, "texte": texte})
            self._journal(texte, "alerte")
            self._obj_triche(code)
            if self.c.get("segment"):
                self.c["segment"]["suivi"]["triche"] = True

    def _verifier_zone(self, leg, tel):
        """Pénétration d'une zone interdite (data/geographie.json) : amende et sérieux, une fois par zone et par leg."""
        z = zone_ici(tel.lat, tel.lon, tel.alt_ft)
        cle = z.get("groupe", z["id"]) if z else None
        if z is None or cle in leg.setdefault("zones", []):
            return
        leg["zones"].append(cle)
        ad, _ = self.cat.aerodromes.nearest(tel.lat, tel.lon, 300)
        k = self.cat.pays_info(ad.pays).get("cout_vie", 1.0) if ad else 1.0
        montant = round(GEOGRAPHIE["amende_zone_eur"] * k)
        self._mouvement(f"Amende : pénétration de {z['nom']}", -montant, "taxes")
        self._jauge("serieux", GEOGRAPHIE["serieux_zone"])
        self._moral(-2)
        self._notifier(f"Avion intercepté dans {z['nom']} ({z['motif']}) : amende de {montant} €, crédibilité entamée.", "Autorités", "alerte")
        if self.c.get("segment"):
            self.c["segment"]["suivi"]["zone_interdite"] = True

    def _calibrer_conso(self, leg, tel, dt):
        """Avion importé du sim : mesure la consommation réelle en croisière stabilisée."""
        av = self.avion()
        if not av.get("importe_du_sim") or av.get("conso_verrouillee"):
            return
        litres = sum(self._litres_sim(tel).values())
        cal = self.c.setdefault("calibrage_conso", {"l": 0.0, "s": 0.0, "dernier_l": None})   # cumulé sur plusieurs legs
        stable = (dt is not None and 0 < dt < 30 and not tel.au_sol and tel.moteur and abs(tel.vz_fpm) < CALIBRAGE["vz_max_fpm"]
                  and tel.hauteur_sol_ft > CALIBRAGE["hauteur_min_ft"])
        if stable and cal["dernier_l"] is not None and 0 <= cal["dernier_l"] - litres < 5:
            cal["l"] += cal["dernier_l"] - litres
            cal["s"] += dt
        cal["dernier_l"] = litres
        if calibrage_pret(cal):
            ancienne, nouvelle = appliquer_calibrage(av, cal)
            self.c["calibrage_conso"] = {"l": 0.0, "s": 0.0, "dernier_l": litres}
            try:
                enregistrer_avions(self.cat.chemin_avions, self.cat.avions)
            except Exception as e:
                log.warning("Sauvegarde avions.json : %s", e)
            self._journal(f"Consommation mesurée en croisière : {self.fmt_vol(nouvelle)}/h (fiche : {self.fmt_vol(ancienne)}/h). Autonomie recalculée.", "info")

    def _debit_carburant(self, leg, tel, saut_temps):
        """Débit de carburant du moment (L/h), total et par réservoir (gauche et droit séparés : sélecteur, déséquilibre),
        lissé sur la dernière minute de temps sim : indicateurs du panneau de vol et des jauges de l'onglet Avion."""
        lus = self._litres_sim(tel)
        if not lus or len(lus) != len(self.avion()["reservoirs"]):
            return
        t = leg["secondes_sim"]
        h = [x for x in leg.get("carb_hist", []) if isinstance(x[1], dict) and 0 <= t - x[0] <= 60] if not saut_temps else []
        if not h or t - h[-1][0] >= 2:   # un point toutes les 2 s de temps sim suffit
            h.append([round(t, 1), {k: round(v, 3) for k, v in lus.items()}])
        leg["carb_hist"] = h
        t0, l0 = h[0]
        if not tel.moteur:
            leg["debit_l_h"], leg["debit_res"] = 0.0, {k: 0.0 for k in lus}
        elif t - t0 >= 15:
            par = {k: round(max(0.0, (l0.get(k, v) - v) / (t - t0) * 3600), 1) for k, v in lus.items()}
            leg["debit_res"] = par
            leg["debit_l_h"] = round(sum(par.values()), 1)

    def _verrou_carburant(self, leg, tel):
        """Le carburant ne s'ajoute que par l'appli : pendant un leg, le total des réservoirs ne peut que baisser.
        Une hausse durable (menu carburant du sim, EFB…) est annulée : les réservoirs sont ramenés au niveau précédent.
        Pas de sanction : l'ajout est simplement bloqué. Comparaisons faites seulement entre lectures complètes et de même
        source, après un délai de grâce en début de leg (le dernier réglage de l'appli peut arriver en retard)."""
        lus = self._litres_sim(tel)
        if len(lus) != len(self.avion()["reservoirs"]) or not lus:
            return []
        total = sum(lus.values())
        v = leg.setdefault("verrou_carb", {"src": None, "plafond": None, "hausse": 0, "attente": 0, "debut": leg["secondes_sim"]})
        if v["src"] != tel.carburant_source or v["plafond"] is None or leg["secondes_sim"] - v["debut"] < 30:
            v.update(src=tel.carburant_source, plafond=total, hausse=0)
            if v["src"] != tel.carburant_source:
                v["debut"] = leg["secondes_sim"]
            return []
        if v["attente"] > 0:   # une restauration vient d'être envoyée : laisser le sim l'appliquer
            v["attente"] -= 1
            return []
        if total <= v["plafond"] + TRICHE["ajout_carburant_l"]:
            v["plafond"], v["hausse"] = min(v["plafond"], total), 0
            return []
        v["hausse"] += 1
        if v["hausse"] < 12:   # ≈ 3 s de hausse continue (les jauges fluctuent un peu)
            return []
        if tel.carburant_source == "quantite":
            # lecture du seul carburant utilisable alors que l'écriture règle le contenu total : restaurer viderait
            # l'inutilisable. On se contente de ne pas compter la hausse.
            v["plafond"], v["hausse"] = total, 0
            log.info("Hausse de carburant non bloquée (lecture QUANTITY seule) : %.1f L", total)
            return []
        k = v["plafond"] / total
        cmds = [("reservoir", r["simvar"], round(lus[r["id"]] * k / LITRES_PAR_GALLON, 3)) for r in self.avion()["reservoirs"]]
        self._journal(f"Ajout de carburant hors appli bloqué : réservoirs ramenés à {self.fmt_vol(v['plafond'])}.", "alerte")
        v["hausse"], v["attente"] = 0, 20
        return cmds

    def _trace_reelle(self, index, de):
        """Tracé réellement volé sur un segment : départ puis chaque terrain où un leg s'est terminé (escales sautées,
        déroutements et vols interrompus compris)."""
        ad0 = self.cat.aerodromes.get(de)
        pts = [[ad0.lat, ad0.lon]] if ad0 else []
        for l in self.c.get("legs", []):
            if l.get("segment") == index:
                ad = self.cat.aerodromes.get(l.get("vers"))
                if ad:
                    pts.append([ad.lat, ad.lon])
        return pts if len(pts) > 1 else []

    def _ecart_heure_sim(self, tel):
        """Écart (s) entre l'heure UTC du sim et celle de l'appli, ramené entre −12 h et +12 h."""
        h = self.horloge_actuelle()
        app_s = h.hour * 3600 + h.minute * 60 + h.second
        return ((tel.zulu_s - app_s + 43200) % 86400) - 43200

    def _verifier_heure_sim(self, leg, tel):
        """Heure du sim modifiée en vol : alerte, 2 min (temps réel) pour la remettre, sinon sanction (objectif manqué,
        sérieux en baisse, mention au rapport). Pas de remise automatique : arriver de nuit sur un terrain non éclairé
        peut justifier un écart, à assumer. L'écart accepté au départ du leg sert de référence."""
        if not tel.zulu_annee:
            return
        e = self._ecart_heure_sim(tel)
        v = leg.setdefault("heure_sim", {"ref": e, "depuis": None, "sanction": False})
        if v.get("pause", 0) > time.time():   # recalage demandé par le joueur en cours d'application
            return
        derive = abs(e - v["ref"])
        if derive <= 1800:
            if v["depuis"] is not None:
                v["depuis"] = None
                self._journal("Heure du simulateur rétablie.", "succes")
            return
        if v["depuis"] is None:
            v["depuis"] = time.monotonic()
            h = (self.horloge_actuelle() + timedelta(seconds=v["ref"])).strftime("%H:%M")
            ecart = f"{(e - v['ref']) / 3600:+.1f}".replace(".", ",")
            self._notifier(f"Heure du simulateur modifiée ({ecart} h). Remettre {h} UTC dans MSFS sous 2 minutes, "
                           f"sinon : objectif manqué et sérieux en baisse.", "Contrôle", "alerte")
            return
        if not v["sanction"] and time.monotonic() - v["depuis"] > 120:
            v["sanction"] = True
            ecart = f"{(e - v['ref']) / 3600:+.1f}".replace(".", ",")
            leg["alertes"].append({"code": "heure", "texte": f"Heure du simulateur modifiée en vol ({ecart} h) et non rétablie."})
            self._journal("Heure du simulateur non rétablie : objectif manqué, sérieux −5.", "alerte")
            obj = self._obj()
            if obj and obj["statut"] == "en_cours":
                self._echouer(obj, "heure du simulateur modifiée en vol")
            self._jauge("serieux", -5)   # pas d'exclusion d'assurance pour cette triche

    def _limites_du_sim(self, tel):
        """Les limites viennent de l'avion chargé dans le sim : le régime maximal lu remplace celui de la fiche."""
        av = self.avion()
        v = tel.rpm_max_sim
        if v and v > 500 and abs(v - av.get("rpm_max", 0)) > 1:
            ancien = av.get("rpm_max")
            av["rpm_max"] = round(v)
            try:
                enregistrer_avions(self.cat.chemin_avions, self.cat.avions)
            except Exception as e:
                log.warning("Sauvegarde avions.json : %s", e)
            self._journal(f"Régime maximal repris du simulateur : {round(v)} tr/min (fiche : {ancien}).", "info")

    def _soleil_ici(self, tel):
        return elevation_soleil(tel.lat, tel.lon, self.horloge_actuelle())

    def _nuit_franche(self, tel, apres):
        """Nuit au sens des contrats : soleil sous l'horizon civil (−6°) maintenant ET encore 15 min plus tard (décollage)
        ou déjà 15 min plus tôt (atterrissage) : on tolère un quart d'heure autour du crépuscule."""
        h = self.horloge_actuelle()
        d = timedelta(minutes=TOLERANCES["nuit_min"])
        return elevation_soleil(tel.lat, tel.lon, h) < -6 and elevation_soleil(tel.lat, tel.lon, h + d if apres else h - d) < -6

    def _coords_leg(self):
        """Départ et destination annoncée du leg en cours : [lat, lon] (pour ETE, ETA et distances en vol)."""
        leg = self.c["leg"]
        out = {}
        for k, icao in (("de", leg.get("de")), ("vers", leg.get("prevu"))):
            ad = self.cat.aerodromes.get(icao) if icao else None
            out[k] = [ad.lat, ad.lon] if ad else None
        return out

    def _en_pause(self, leg, tel):
        """Pause du sim : signalée par SimConnect, ou avion figé en l'air (vitesse sol nulle, position immobile alors que
        l'horloge du sim avance : pause active). Indicateur leg["pause"] pour l'interface."""
        # avion figé en l'air : même position (à 5 m près) pendant 3 s d'horloge du sim. La vitesse sol lue n'est pas
        # fiable en pause active (elle garde sa valeur), seule la position compte
        ref = leg.get("fige_ref")
        bouge = ref is not None and not tel.au_sol and haversine_nm(ref[0], ref[1], tel.lat, tel.lon) > 0.003
        if tel.au_sol or ref is None or bouge or tel.temps_abs_s < ref[2]:
            leg["fige_ref"] = [tel.lat, tel.lon, tel.temps_abs_s]
            fige = False
        else:
            fige = tel.temps_abs_s - ref[2] >= 3
        pause = (bool(tel.pause) and not bouge) or fige   # un avion qui avance en l'air n'est pas en pause
        if pause and not leg.get("pause"):
            leg["pause_debut"] = time.time()
        elif not pause and leg.get("pause"):
            # fin de pause : l'horloge du sim a continué de tourner, pas celle du jeu. Au-delà d'une minute de pause,
            # l'heure du sim est recalée automatiquement sur celle du jeu (sans alerte « heure modifiée »)
            if time.time() - leg.pop("pause_debut", time.time()) > 60:
                self._recalage_heure = "pause"
        leg["pause"] = pause
        return pause

    def _reprise_vol(self, leg, tel):
        """Serveur relancé pendant un leg : le vol a continué dans le sim. Temps et distance de l'interruption comptés
        s'ils sont cohérents (vitesse plausible) ; sinon, saut de position. Aucune alerte de triche pour la seule relance."""
        dt = tel.temps_abs_s - leg["dernier_abs"]
        d = haversine_nm(leg["dernier_lat"], leg["dernier_lon"], tel.lat, tel.lon)
        vmax = max(tel.vs_kt, self.avion().get("vitesse_kt", 150)) * 1.5
        if 0 <= dt <= 6 * 3600 and d <= TRICHE["saut_position_min_nm"] + vmax * dt / 3600:
            leg["secondes_sim"] += dt
            leg["secondes_air"] += dt if not tel.au_sol else 0
            leg["distance_nm"] += d
            self._journal(f"Suivi du vol repris après relance du serveur : {dt / 60:.0f} min et {d:.0f} NM comptés pendant l'interruption.")
        elif dt < 0 or dt > 6 * 3600:
            self._journal("Suivi du vol repris après relance du serveur : heure du simulateur changée entre-temps, interruption non comptée.", "alerte")
        else:
            self._alerte_leg("saut", f"Saut de position incohérent pendant l'interruption du serveur ({d:.0f} NM en {dt / 60:.0f} min).")
        leg["dernier_abs"], leg["dernier_lat"], leg["dernier_lon"] = tel.temps_abs_s, tel.lat, tel.lon

    def _tick_vol(self, tel):
        leg = self.c["leg"]
        if tel is None:
            return []
        seg = self.c["segment"]
        s = seg["suivi"] if seg else None
        if leg.pop("reprise", False):
            self._reprise_vol(leg, tel)
        if self._en_pause(leg, tel):
            # simulateur en pause (menu ou pause active) : l'horloge absolue du sim peut continuer de tourner, mais rien
            # ne doit avancer dans le jeu (temps du leg, fatigue, usure…) : on recale simplement les références
            leg["dernier_abs"], leg["dernier_lat"], leg["dernier_lon"] = tel.temps_abs_s, tel.lat, tel.lon
            return self._verrou_carburant(leg, tel)   # le carburant reste verrouillé pendant la pause
        dt = tel.temps_abs_s - leg["dernier_abs"]
        saut_temps = dt < 0 or dt > 600
        if not saut_temps:
            leg["secondes_sim"] += dt
            if not tel.au_sol:
                leg["secondes_air"] += dt
        leg["dernier_abs"] = tel.temps_abs_s
        self._calibrer_conso(leg, tel, dt if not saut_temps else None)
        self._limites_du_sim(tel)
        self._verifier_heure_sim(leg, tel)
        self._remise_de_gaz(leg, tel)
        if not tel.au_sol:
            self._verifier_zone(leg, tel)

        d = haversine_nm(leg["dernier_lat"], leg["dernier_lon"], tel.lat, tel.lon)
        attendu = max(tel.vs_kt, 60.0) * max(dt, 1.0) / 3600.0 if not saut_temps else 0
        if d > max(TRICHE["saut_position_min_nm"], 3 * attendu):
            self._alerte_leg("saut", f"Saut de position incohérent ({d:.0f} NM).")
        else:
            leg["distance_nm"] += d
            if s:
                for m in _franchissements([(leg["dernier_lat"], leg["dernier_lon"]), (tel.lat, tel.lon)]):
                    if m not in s["marqueurs"]:
                        s["marqueurs"].append(m)
                        self._journal(f"Franchissement : {m.replace('_', ' ')}.", "succes")
                        self._stars_evenement("marqueur")
        leg["dernier_lat"], leg["dernier_lon"] = tel.lat, tel.lon

        if tel.slew:
            self._alerte_leg("slew", "Mode slew détecté.")
        if leg.get("titre") and tel.titre and tel.titre != leg["titre"]:
            self._alerte_leg("avion", "Avion changé en cours de leg.")
        leg["taux_max"] = max(leg["taux_max"], tel.taux_sim)
        obj = self._obj()
        if obj and obj.get("chronometre") and obj["statut"] == "en_cours" and self._leg_designe_en_cours(obj, leg["de"]) and tel.taux_sim > 1.01:
            self._echouer(obj, "accélération du temps pendant un objectif chronométré")
        cmds_carb = self._verrou_carburant(leg, tel)
        self._debit_carburant(leg, tel, saut_temps)
        if s is not None and "legs_surregime" not in s:
            s["legs_surregime"] = 1 if s.get("surregime") else 0   # anciennes parties : le surrégime déjà noté compte pour un leg
        # surrégime : l'usure compte tout de suite (mécanique) ; pour les contrats (jalon moteur, clauses), seulement
        # après SURREGIME_TOLERANCE_S secondes d'affilée au-delà du régime max
        rmax = tel.rpm_max_sim or self.avion().get("rpm_max", 99999)
        if tel.rpm > rmax:
            leg["surregime_run"] = leg.get("surregime_run", 0.0) + (dt if not saut_temps and dt > 0 else 0)
            leg["surregime_pic"] = max(leg.get("surregime_pic", 0), round(tel.rpm))
        else:
            leg["surregime_run"] = 0.0
        if s and leg.get("surregime_run", 0) >= SURREGIME_TOLERANCE_S:
            s["surregime_rpm"] = max(s.get("surregime_rpm", 0), leg.get("surregime_pic", round(tel.rpm)))
            if not leg.get("surregime"):
                leg["surregime"] = True
                self._journal(f"Surrégime prolongé ({SURREGIME_TOLERANCE_S} s au-delà de {rmax:.0f} tr/min, pic {leg.get('surregime_pic', round(tel.rpm))}) : compté pour les contrats.", "alerte")
            s["surregime"] = True
        if s and not saut_temps and not tel.au_sol and tel.hauteur_sol_ft > 1000 and tel.moteur:
            s["rpm_somme"] += tel.rpm * dt
            s["rpm_t"] += dt
        # v0.8 : pilote automatique. En croisière (plus de 1 000 ft sol), voler à la main fatigue davantage (×1,25 pendant
        # qu'on tient le manche) ; le temps passé sous pilote automatique est compté pour le défi « vol à la main ».
        croisiere = not tel.au_sol and tel.hauteur_sol_ft > 1000 and tel.moteur
        leg["main_active"] = bool(croisiere and not tel.pa_actif)
        if croisiere and not saut_temps and dt > 0:
            if tel.pa_actif:
                leg["pa_s"] = leg.get("pa_s", 0.0) + dt
                if s is not None:
                    s["pa_s"] = s.get("pa_s", 0.0) + dt
            else:
                self._fatigue_main(leg, dt)
        # météo difficile (fatigue ×1,2 sur le leg) : vent fort près du sol (sous 3 000 ft : rafales, travers, turbulence),
        # pluie ou neige à n'importe quelle altitude. Le vent de croisière ne compte pas.
        # meteo_causes : historique du leg (rapport) ; la fatigue, elle, ne compte que pendant les conditions difficiles
        # (et 5 min après : une averse qui va et vient ne fait pas clignoter la pénalité)
        causes = leg.setdefault("meteo_causes", [])
        actuelles = []
        # v0.8 : le vent fort ne compte que tant qu'on est sous 3 000 ft sol (aucun délai : au-dessus, il s'arrête tout de suite) ;
        # les précipitations gardent leur délai de 5 min (une averse qui va et vient ne fait pas clignoter la pénalité)
        vent = (tel.vent_kt or 0) >= METEO_DIFFICILE["vent_kt"] and tel.hauteur_sol_ft < METEO_DIFFICILE["hauteur_ft"]
        if vent:
            actuelles.append(f"vent fort sous {METEO_DIFFICILE['hauteur_ft']:,} ft sol".replace(",", " "))
        precip = None
        if (tel.precip or 0) > 2:
            precip = "neige" if int(tel.precip) & 8 else "pluie"
            actuelles.append(precip)
            leg["precip_vu_s"], leg["precip_nom"] = leg["secondes_sim"], precip
        for x in actuelles:
            if x not in causes:
                causes.append(x)
        precip_reste = (METEO_DIFFICILE["remanence_s"] - (leg["secondes_sim"] - leg["precip_vu_s"])) if "precip_vu_s" in leg else 0
        if precip is None and precip_reste > 0:
            actuelles.append(leg["precip_nom"])   # averse passée, pénalité encore quelques minutes
        if actuelles:
            leg["meteo_vu_s"] = leg["secondes_sim"]
        leg["meteo_actuelles"] = actuelles
        leg["meteo_difficile"] = bool(causes)
        leg["meteo_active"] = bool(actuelles)
        # précipitations passées, pénalité encore active : secondes restantes (affichées dans le panneau de vol)
        leg["meteo_reste_s"] = precip_reste if precip is None and precip_reste > 0 and not vent else 0
        if leg["meteo_active"] and not saut_temps and dt > 0:
            self._fatigue_meteo(leg, dt)
        leg["alt_max"] = max(leg["alt_max"], tel.alt_ft)
        if leg["secondes_sim"] - self._derniere_alt >= 5 or leg["secondes_sim"] < self._derniere_alt:
            self._derniere_alt = leg["secondes_sim"]
            leg["altis"].append([round(leg["secondes_sim"]), round(tel.alt_ft), tel.au_sol])
            leg["altis"] = leg["altis"][-1500:]
        if not tel.au_sol:
            leg["vz_finale"].append(tel.vz_fpm)
            leg["vz_finale"] = leg["vz_finale"][-60:]

        if not saut_temps and dt > 0:
            self._pilote_vol(leg["secondes_sim"] / 3600, leg)   # jauges du pilote en direct
        cmds = cmds_carb + self._meca_tick_vol(tel, dt if not saut_temps else 0)
        self._echantillon_usure()

        self._g_recents.append(tel.g)
        leg["g_max"] = max(leg["g_max"], tel.g)
        if not tel.au_sol:
            leg["derniere_vz"] = tel.vz_fpm
        # Indicateur « au sol » du sim : il clignote au roulage sur piste bosselée (gravier, herbe). Un décollage ne
        # compte qu'après AIR_MIN_S secondes en l'air ; un contact avant ce délai n'est pas un nouvel atterrissage.
        if leg["au_sol"] and not tel.au_sol:
            leg["air_depuis"] = tel.temps_abs_s
        if not tel.au_sol and not leg.get("en_vol") and tel.temps_abs_s - leg.get("air_depuis", tel.temps_abs_s) >= AIR_MIN_S:
            leg["en_vol"] = True
            leg["decollages"] += 1
            if self._nuit_franche(tel, apres=True):
                leg["nuit"] = True
                if s and not s["nuit"]:
                    s["nuit"] = True
                    self._journal("Décollage de nuit.", "alerte")
        if not leg["au_sol"] and tel.au_sol:
            if leg.get("en_vol", "inconnu") is not False:   # vrai vol (ou leg repris d'une ancienne version) : toucher
                leg["en_vol"] = False
                self._toucher(tel)
                if self.c.get("leg") is None:
                    return cmds
        leg["au_sol"] = tel.au_sol

        if tel.crash:
            self._accident()
            return cmds

        immobile = tel.au_sol and not tel.moteur and tel.vs_kt < ARRIVEE["vitesse_immobile_kt"]
        if not immobile:
            self._immobile_depuis = None
            return cmds
        if self._immobile_depuis is None:
            self._immobile_depuis = time.monotonic()
            return cmds
        if time.monotonic() - self._immobile_depuis < ARRIVEE["immobile_s"]:
            return cmds
        ad, _ = self.cat.aerodromes.nearest(tel.lat, tel.lon, ARRIVEE["rayon_aerodrome_nm"])
        if ad is None:
            if not leg["hors_aerodrome_signale"]:
                leg["hors_aerodrome_signale"] = True
                self._journal("Moteur coupé hors aérodrome : rejoindre un terrain ou déclarer un vol interrompu.", "alerte")
            return cmds
        self._cloturer(ad, "normal", tel)
        return cmds

    def _toucher(self, tel):
        leg = self.c["leg"]
        seg = self.c["segment"]
        # Mesure retenue : la vitesse normale au contact calculée par MSFS au moment exact du contact (PLANE TOUCHDOWN
        # NORMAL VELOCITY), la seule sans décalage de lecture. À défaut : le dernier échantillon rapide pris en l'air
        # (peut dater d'avant la fin de l'arrondi, donc un peu fort), puis la dernière lecture de la boucle principale.
        vz_vs = leg["derniere_vz"] if leg["vz_finale"] else 0.0
        vz_sim = tel.touchdown_vz_fpm
        vz_hf = tel.toucher_vs_fpm
        source = "sim" if vz_sim is not None else "hf" if vz_hf is not None else "boucle"
        vz = -abs(vz_sim if vz_sim is not None else vz_hf if vz_hf is not None else min(vz_vs, 0.0))
        # facteur de charge au toucher : pic lissé (moyenne glissante de 2 relevés ≈ 0,5 s), pour ignorer un sursaut du sim
        gs, n = list(self._g_recents), TOLERANCES["g_lissage"]
        g = max((sum(gs[i:i + n]) / n for i in range(len(gs) - n + 1)), default=(max(gs) if gs else tel.g))
        ad, _ = self.cat.aerodromes.nearest(tel.lat, tel.lon, 5)
        # impact hors aérodrome au-delà d'un seuil : accident (§8.7, à défaut de CRASH FLAG)
        if ad is None and (abs(vz) > 1500 or g > 4.5):
            self._accident()
            return
        leg["atterrissages"].append({"vz_fpm": round(vz), "g": round(g, 2), "icao": ad.icao if ad else None,
                                     "vz_vs": round(abs(min(vz_vs, 0.0))), "vz_sim": round(abs(vz_sim)) if vz_sim is not None else None,
                                     "vz_hf": round(abs(vz_hf)) if vz_hf is not None else None, "source": source})
        seuil = self.diff["seuil_dur_fpm"]
        detail = "" if source == "sim" else " (mesure de secours : contact non fourni par le sim)"
        txt = f"Toucher {abs(vz):.0f} fpm{detail}, {g:.2f} G" + (f" à {ad.icao}" if ad else " hors aérodrome")
        self._journal(txt + (" — atterrissage dur." if abs(vz) > seuil else "."), "alerte" if abs(vz) > seuil else "info")
        self._meca_toucher(vz, bool(ad and not ad.dur))
        if abs(vz) > seuil:
            self._stress(6, "atterrissage dur")
        elif abs(vz) > 0.7 * seuil:
            self._g("stress", 2)
        elif abs(vz) < 200:
            self._g("stress", -1)   # toucher doux : ça rassure
        # approche stabilisée : V/S jamais sous −1 000 fpm la dernière minute (5 s hors plage tolérées), toucher sous 330 fpm
        hors = sum(1 for v in leg["vz_finale"][-60:] if v < -1000)
        stabilise = len(leg["vz_finale"]) >= 30 and hors <= TOLERANCES["approche_hors_s"] and abs(vz) < 300 * TOLERANCES["fpm"]
        if seg:
            seg["suivi"]["touchers"].append(round(vz))
            seg["suivi"]["g_max"] = max(seg["suivi"]["g_max"], g)
            if stabilise:
                seg["suivi"]["approches"] += 1
            if self._nuit_franche(tel, apres=False):
                leg["nuit"] = True
                if not seg["suivi"]["nuit"]:
                    seg["suivi"]["nuit"] = True
                    self._journal("Atterrissage de nuit.", "alerte")
            seg["suivi"]["dernier_toucher"] = {"vz": round(vz), "icao": ad.icao if ad else None}
            self._obj_toucher(vz, ad.icao if ad else None)
        leg["vz_finale"] = []

    # ------------------------------------------------------------ primes de jalon du sponsor (25, 50, 75 et 100 % du tour)
    def _jalons_prime(self):
        """Primes du sponsor versées à 25, 50 et 75 % du tour (étapes fixes) et à l'arrivée ; créées à partir du montant
        total prévu au contrat (anciennes parties : la « prime finale »). La dernière, versée à l'arrivée, devient
        l'héritage du tour suivant avec le solde final."""
        c = self.c
        sp = c.get("sponsor")
        if not sp:
            return []
        if "jalons_prime" not in sp:
            n = len(c["route"]["etapes"]) - 1
            total = sp.get("prime_finale", 0)
            etapes = sorted({max(1, min(n, math.ceil(n * q))) for q in JALONS_PRIME})
            part = round(total / len(etapes), -1) if etapes else 0
            sp["jalons_prime"] = [{"etape": k, "pct": round(100 * k / n) if n else 100, "montant": part, "verse": None} for k in etapes]
            for j in sp["jalons_prime"]:
                if j["etape"] < c["etape_suivante"]:
                    j["verse"] = 0   # déjà dépassé avant l'arrivée des primes de jalon : rien de rétroactif
        return sp["jalons_prime"]

    def _reparer_sanction_recalage(self):
        """Correction unique : « heure modifiée en vol » déclenchée par le recalage demandé depuis le bandeau (avant correctif) :
        alerte retirée, sérieux rendu, objectif remis en cours s'il avait échoué pour cette raison."""
        c = self.c
        if c.get("repare_recalage"):
            return
        c["repare_recalage"] = True
        recalages = [j["horloge"] for j in c.get("journal", []) if j["texte"].startswith("Heure du simulateur recalée")]
        if not recalages:
            return
        for leg in [c.get("leg")] + c.get("legs", [])[-3:]:
            if not leg or not any(a.get("code") == "heure" for a in leg.get("alertes", [])):
                continue
            if not any(r >= leg.get("debut", "") for r in recalages):
                continue
            leg["alertes"] = [a for a in leg["alertes"] if a.get("code") != "heure"]
            self._jauge("serieux", 5)
            for seg in [c.get("segment")]:
                obj = (seg or {}).get("objectif")
                if obj and obj.get("statut") == "echoue" and obj.get("detail") == "heure du simulateur modifiée en vol":
                    obj["statut"], obj["detail"] = "en_cours", None
                    self._moral(4)
            if leg is c.get("leg"):
                leg["heure_sim"] = {"ref": 0, "depuis": None, "sanction": False, "pause": time.time() + 60}
            self._journal("Correction : alerte « heure modifiée en vol » due au recalage demandé depuis le bandeau, sanction annulée.", "info")

    def _reparer_entretien_inutile(self):
        """Correction unique : remise en état d'un système peu usé, qui faisait remonter son usure à 15 % (et facturait
        le forfait). Usure remise à son estimation précédente (≈ 10 %), montant remboursé."""
        c = self.c
        if c.get("repare_entretien_inutile"):
            return
        c["repare_entretien_inutile"] = True
        for m in list(c["comptes"]):
            lib = m.get("libelle", "")
            if not lib.startswith("Remise en état ") or m.get("horloge", "") > "2026-10-29":
                continue
            sys = next((k for k, n in NOMS_SYSTEMES.items() if lib == f"Remise en état {n}"), None)
            if sys and abs(self.ae["usure"].get(sys, 0) - 15.0) < 0.01:
                self.ae["usure"][sys] = 10.0
                self.ae["estimations"][sys] = {"val": 10.0, "exact": False, "date": c["horloge_utc"], "u_ref": 10.0}
                self._mouvement(f"Remboursement : remise en état {NOMS_SYSTEMES[sys]} inutile (usure déjà basse)", -m["montant"], "maintenance")
                self._journal(f"Correction : la remise en état {NOMS_SYSTEMES[sys]} avait fait remonter l'usure à 15 % ; usure ramenée à ≈ 10 % et {-m['montant']:.0f} € remboursés.", "info")

    def _reparer_rdv_nogo(self):
        """Correction unique : rendez-vous compté manqué à cause d'un no-go météo (avant que la règle n'existe) :
        reporté au lendemain du no-go, sanction rendue, courrier de reproche retiré."""
        c = self.c
        n = c.get("nogo") or {}
        if c.get("repare_rdv_nogo_v2") or not n.get("jour"):
            return
        c["repare_rdv_nogo_v2"] = True
        from datetime import date as _d
        veille = (_d.fromisoformat(n["jour"]) - timedelta(days=1)).isoformat()
        for r in c.get("rendezvous", []):
            if r["date"] == veille and (r.get("statut") == "excuse" or (r.get("statut") == "manque" and r.get("raison") in ("retard", "absent"))):
                if r.get("statut") == "manque":
                    if r["type"] == "sponsor":
                        self._jauge("serieux", 3)
                        self._moral(2)
                    elif r["type"] == "presse":
                        c["jauges"]["bonus_notoriete"] = round(c["jauges"]["bonus_notoriete"] + 1.5, 2)
                        self._jauge("serieux", 1)
                ad = self.cat.aerodromes.get(r["icao"])
                c["courriers"] = [l for l in c.get("courriers", []) if not (l.get("modele") == "rencontre_manquee" and ad and ad.nom in l.get("objet", ""))]
                r.update(statut="prevu", date=n["jour"], reports=r.get("reports", 0) + 1)
                for k in ("raison", "bilan"):
                    r.pop(k, None)
                self._journal(f"Correction : rendez-vous à {r['icao']} reporté au {n['jour'][8:10]}/{n['jour'][5:7]} pour cause de météo (no-go), sans conséquence.", "info")

    def _courriers_primes_jalon(self):
        """Courriers déjà reçus qui annonçaient une « prime à l'arrivée » : texte mis à jour (primes de jalon)."""
        for l in self.c.get("courriers", []):
            corps = l.get("corps") or []
            neuf = [re.sub(r"et une prime de ([^,]+?) à l'arrivée\.",
                           r"et des primes de jalon d'un total de \1, versées en quatre parts à 25, 50 et 75 % du tour puis à l'arrivée.", x)
                    .replace("Les versements par étape et la prime finale sont augmentés", "Les versements par étape et les primes de jalon à venir sont augmentés")
                    for x in corps]
            if neuf != corps:
                l["corps"] = neuf

    def _ajuster_jalons(self, facteur):
        """Avenant (replanification) ou renégociation : les primes de jalon pas encore versées changent d'autant."""
        for j in self._jalons_prime():
            if j["verse"] is None:
                j["montant"] = int(round(j["montant"] * facteur, -1))
        sp = self.c["sponsor"]
        sp["prime_finale"] = sum(j["montant"] for j in sp["jalons_prime"] if j["verse"] is None)

    def _verser_jalon(self, i, f_versement):
        sp = self.c.get("sponsor")
        if not (sp and sp.get("actif")):
            return
        for j in self._jalons_prime():
            if j["etape"] == i and j["verse"] is None:
                montant = round(j["montant"] * f_versement)
                j["verse"] = montant
                fin = i == len(self.c["route"]["etapes"]) - 1
                quoi = "d’arrivée" if fin else "de jalon ({} % du tour)".format(j["pct"])
                self._mouvement(f"Prime {quoi} {sp['nom']}" + (" — réduite (retard)" if f_versement < 1 else ""), montant, "sponsor")
                if not fin:
                    self._notifier(f"Prime de jalon : {j['pct']} % du tour atteint, {montant} € versés.", sp["nom"], "succes")
        sp["prime_finale"] = sum(j["montant"] for j in sp["jalons_prime"] if j["verse"] is None)

    def _corriger_douanes_itineraire(self):
        """Itinéraire engagé généré par une version qui ne vérifiait pas les douanes : une entrée dans un pays par une escale
        non douanière (encore à faire) est remplacée par l'aéroport douanier le plus proche du même pays, comme le fait
        désormais la génération. Escale portant un objectif ou un rendez-vous : laissée telle quelle."""
        from .itineraires import _douanes_corrigees
        from .geographie import douane_requise
        c = self.c
        seg = c.get("segment")
        opt = self.option_choisie() if seg and seg.get("choix") else None
        if not opt or seg["suivi"].get("douanes_verifiees"):
            return
        seg["suivi"]["douanes_verifiees"] = True
        db = self.cat.aerodromes
        A, B = db.get(seg["de"]), db.get(seg["vers"])
        pos = c["position"]["icao"]
        ks = [k for k, e in enumerate(opt["etapes"]) if e["icao"] == pos]
        k0 = ks[-1] + 1 if ks else (0 if pos == seg["de"] else None)
        if not A or not B or k0 is None:
            return
        depart = db.get(pos) or A
        reste = [db.get(e["icao"]) for e in opt["etapes"][k0:-1]]
        if any(x is None for x in reste):
            return
        av = self.avion()
        portee = (sum(r["capacite_l"] for r in av["reservoirs"]) / av["conso_l_h"] - RESERVE_MIN / 60) * av["vitesse_kt"]
        corr = _douanes_corrigees(db, depart, B, reste, portee)
        if not corr or [x.icao for x in corr] == [x.icao for x in reste]:
            return
        proteges = {r["icao"] for r in c.get("rendezvous", []) if r.get("statut") == "prevu"}
        cible = ((seg.get("objectif") or {}).get("condition") or {}).get("cible")
        changes = [(a.icao, b) for a, b in zip(reste, corr) if a.icao != b.icao]
        if any(a in proteges or a == cible for a, _ in changes):
            return
        nouvelles = opt["etapes"][:k0] + [b.public() for b in corr] + opt["etapes"][-1:]
        prev = A
        for e in nouvelles:
            e["leg_nm"] = round(haversine_nm(prev.lat, prev.lon, e["lat"], e["lon"]), 1)
            prev = db.get(e["icao"]) or prev
        opt["etapes"] = nouvelles
        opt["trace"] = [[A.lat, A.lon]] + [[e["lat"], e["lon"]] for e in nouvelles]
        opt["distance_nm"] = round(sum(e["leg_nm"] for e in nouvelles), 1)
        opt["leg_max_nm"] = max(e["leg_nm"] for e in nouvelles)
        pays, douanes = A.pays, []
        for e in nouvelles:
            if douane_requise(pays, e["pays"]):
                douanes.append(e["icao"])
            pays = e["pays"]
        opt["douanes"] = douanes
        for a, b in changes:
            self._journal(f"Itinéraire corrigé : {a} n'a pas de douane, l'entrée dans le pays se fait à {b.icao} ({b.nom}), aéroport douanier.", "info")
        self.sauver()

    def _reparer_fausse_alerte_carburant(self):
        """Réparation unique : fausse alerte « carburant ajouté pendant le vol » (lecture des réservoirs) et ses sanctions."""
        c = self.c
        if c.get("repare_alerte_carburant"):
            return
        c["repare_alerte_carburant"] = True
        seg = c.get("segment")
        touches = [l for l in c.get("legs", []) if any(a.get("code") == "carburant" for a in l.get("alertes", []))]
        if not touches:
            return
        for l in touches:
            l["alertes"] = [a for a in l["alertes"] if a.get("code") != "carburant"]
            self._jauge("serieux", 5)
        c["bureau"]["exclusion_assurance"] = False
        if seg:
            seg["suivi"]["triche"] = False
            obj = seg.get("objectif")
            if obj and obj.get("statut") == "echoue" and obj.get("detail") == "anti-triche : carburant":
                obj["statut"], obj["detail"] = "sans_objet", "annulé : fausse alerte carburant (corrigée)"
                self._moral(4)
        self._journal("Correction : fausse alerte « carburant ajouté pendant le vol » retirée (sérieux, assurance et objectif rétablis).")
        self.sauver()

    def _reparer_legs_fantomes(self):
        """Réparation unique : anciens « legs » sans décollage (moteur coupé au départ) comptés à tort, avec leur
        déroutement et l'objectif manqué qu'ils ont provoqué."""
        c = self.c
        if c.get("repare_legs_fantomes"):
            return
        c["repare_legs_fantomes"] = True
        fantomes = [l for l in c.get("legs", []) if l.get("mode") == "normal" and l["de"] == l["vers"]
                    and l.get("distance_nm", 0) < 3 and l.get("air_h", 0) == 0 and not l.get("atterrissages")]
        if not fantomes:
            return
        seg = c.get("segment")
        for l in fantomes:
            c["legs"].remove(l)
            if seg and l.get("segment") == seg["index"]:
                seg["suivi"]["legs"] = max(0, seg["suivi"]["legs"] - 1)
                obj = seg.get("objectif")
                if l.get("deroute"):
                    self._jauge("serieux", 2)
                if obj and obj.get("statut") == "echoue" and obj.get("detail") == "déroutement non justifié":
                    obj["statut"], obj["detail"] = "en_cours", ""
                    self._moral(4)
        for i, l in enumerate(c["legs"], 1):
            l["numero"] = i
        if c.get("leg"):
            c["leg"]["numero"] = len(c["legs"]) + 1
        self._journal(f"Correction : {len(fantomes)} mise(s) en route sans décollage retirée(s) des legs volés (objectif rétabli).")
        self.sauver()

    def _mise_en_route_annulee(self, leg, ad):
        """Moteur coupé sans avoir décollé, sur l'aérodrome de départ : pas un leg (ni taxe, ni déroutement, ni objectif)."""
        return ad.icao == leg["de"] and leg["distance_nm"] < 3 and leg["secondes_air"] < 30 and not leg["atterrissages"]

    def _cloturer(self, ad, mode, tel=None):
        c = self.c
        leg = c["leg"]
        av = self.avion()
        seg = c["segment"]
        heures = leg["secondes_sim"] / 3600.0
        self._avancer(leg["secondes_sim"])
        if mode == "normal" and self._mise_en_route_annulee(leg, ad):
            litres = self._litres_sim(tel) if tel is not None else {}
            if len(litres) == len(av["reservoirs"]):
                c["carburant_l"] = {k: round(v, 2) for k, v in litres.items()}
            rit = leg.get("rituel")
            if rit:   # la préparation reste valable : contrôles refaits sans repayer l'heure de préparation
                c["leg"], c["phase"], c["rituel"] = None, "rituel", dict(rit, pret=False)
                self._journal(f"Moteur coupé à {ad.icao} avant le décollage : préparation conservée, redémarrage possible.")
            else:
                c["leg"], c["phase"] = None, "sol"
                self._journal(f"Mise en route annulée à {ad.icao} (pas de décollage) : leg non compté.")
            self.sauver()
            return

        litres = self._litres_sim(tel) if (tel is not None and mode == "normal") else {}
        if len(litres) == len(av["reservoirs"]):
            c["carburant_l"] = {k: round(v, 2) for k, v in litres.items()}
        else:
            reste = max(0.0, leg["carburant_debut_l"] - av["conso_l_h"] * heures)
            tot = self.carburant_total() or 1
            c["carburant_l"] = {k: round(v / tot * reste, 2) for k, v in c["carburant_l"].items()}
        utilise = max(0.0, leg["carburant_debut_l"] - self.carburant_total())
        self._taxe_atterrissage(ad)   # en liquide là où la carte n'est pas acceptée, sinon facture majorée
        self._atterrissage_nuit(ad)
        self._avatar_fin_leg(heures, leg["nuit"], leg["meteo_difficile"], leg["alt_max"], leg)

        opt = self.option_choisie()
        dans_itineraire = bool(opt) and ad.icao in [e["icao"] for e in opt["etapes"]]
        deroute = leg["prevu"] is not None and leg["prevu"] != ad.icao and not dans_itineraire
        meteo_dest = mode == "normal" and leg["prevu"] not in (None, ad.icao) and self.meteo_defavorable(leg["prevu"])
        ravito = mode == "normal" and deroute and leg.get("court") and self.carburant_dispo(ad.icao)["dispo"]
        prudence = self._symptomes_arrivee(leg, deroute) if mode == "normal" else False   # symptômes en vol : se poser était prudent
        justifie = leg.get("panne") or mode != "normal" or leg["prevu"] in c.get("fermes", []) or meteo_dest or ravito or prudence
        if prudence and deroute:
            self._journal(f"Arrivée à {ad.icao} au lieu de {leg['prevu']} sur des signes de défaillance : décision prudente, sans pénalité.", "succes")
        if ravito:
            self._journal(f"Arrêt à {ad.icao} pour ravitailler (carburant insuffisant pour {leg['prevu']}) : déroutement justifié, sans pénalité.", "succes")
        if meteo_dest:
            self._journal(f"Arrivée à {ad.icao} au lieu de {leg['prevu']} : décision justifiée par la météo, sans pénalité.", "succes")
        if deroute and not justifie:
            self._jauge("serieux", -2)
        if mode == "normal":
            self._verifier_douane(leg, ad)
        if seg:
            s = seg["suivi"]
            s["carburant_l"] = round(s["carburant_l"] + utilise, 1)
            s["legs_surregime"] = s.get("legs_surregime", 0) + (1 if leg.get("surregime") else 0)
            s["legs"] += 1
            s["heures"] += heures
            s["huile_ok_s"] += self.ae.pop("temps_huile_ok_s", 0)
            s["extreme_s"] += self.ae.pop("temps_extreme_s", 0)
            if dans_itineraire and ad.icao not in s["visites"]:
                self._penalite_escales_sautees(opt, ad.icao, s, bool(justifie))
                s["visites"].append(ad.icao)
            self._obj_fin_leg(leg, ad, deroute and not justifie, mode == "interrompu")
        resume = {
            "numero": leg["numero"], "de": leg["de"], "vers": ad.icao, "prevu": leg["prevu"], "mode": mode,
            "deroute": deroute, "debut": leg["debut"], "fin": c["horloge_utc"], "segment": seg["index"] if seg else None,
            "duree_h": round(heures, 2), "air_h": round(leg["secondes_air"] / 3600, 2), "distance_nm": round(leg["distance_nm"], 1),
            "carburant_l": round(utilise, 1), "atterrissages": leg["atterrissages"], "g_max": round(leg["g_max"], 2),
            "taux_max": leg["taux_max"], "alertes": leg["alertes"], "alt_max": round(leg["alt_max"]), "panne": leg.get("panne", False),
        }
        c["legs"].append(resume)
        if c.get("nogo"):
            c["nogo"]["consomme"] = True   # la météo réglée à la main n'était permise que pour ce leg
        st = c["stats"]
        st["distance_nm"] += leg["distance_nm"]
        st["heures_vol"] += heures
        st["atterrissages"] += len(leg["atterrissages"])
        c["position"] = {"icao": ad.icao, "lat": ad.lat, "lon": ad.lon}
        c["leg"] = None
        c["phase"] = "sol"
        self._stars_verifier()   # ancrage régional : stars et marques se manifestent en se posant dans leur région
        if mode == "normal" and leg["distance_nm"] > 20:
            self._record("leg_long_nm", leg["distance_nm"], "max", "plus longue étape sans escale", "NM")
            self._record("altitude_ft", leg["alt_max"], "max", "plus haute altitude", "ft")
        if leg.get("panne") and mode == "normal":
            self._contexte("panne")
            self._marquer_dramatique()
            self._notifier("Panne surmontée : avion posé sain et sauf.", "Avion", "succes")
            self._stars_evenement("panne_surmontee")
        lib = {"normal": "Arrivée", "interrompu": "Vol interrompu, repositionné", "accident": "Accident"}[mode]
        self._journal(f"{lib} à {ad.icao} ({ad.nom}) : {heures:.1f} h, {leg['distance_nm']:.0f} NM"
                      + (f", dérouté (prévu {leg['prevu']})" if deroute else "") + ".")
        temps_rdv = 0.0
        if mode == "normal":
            temps_rdv = self._rdv_presence(ad.icao, self.heure_locale().date().isoformat())
            self._tirer_evenement(ad)
        obj = (seg or {}).get("objectif")
        obj_snap = {"titre": obj["titre"], "statut": obj["statut"], "detail": obj.get("detail", "")} if obj else None
        if self.active:
            self._verifier_etape(ad)
        self._rapport_leg(leg, ad, utilise, heures, obj_snap)
        if getattr(self, "_etape_atteinte", None):
            self._rapport_etape(self._etape_atteinte)
            self._etape_atteinte = None
        self._rdv_temps_passe(temps_rdv, ad.icao)
        if mode in ("normal", "interrompu") and self.active:
            self._controle_frontiere(leg, ad)   # en dernier : le temps déjà passé à l'arrivée ne compte pas comme infraction
        self.sauver()

    def _rapport_leg(self, leg, ad, utilise, heures, obj_snap):
        """Complète le résumé du leg (popup « Rapport de leg ») : finances, fatigue, usure, objectif."""
        c = self.c
        rap = c["legs"][-1] if c["legs"] and c["legs"][-1]["numero"] == leg["numero"] else None
        if rap is None:
            return
        rap["nom_arrivee"], rap["pays"] = ad.nom, ad.pays
        rap["finances"] = [{"libelle": m["libelle"], "montant": m["montant"]} for m in c["comptes"] if m["horloge"] >= leg["debut"]]
        rap["bilan_eur"] = round(c["tresorerie"] - leg.get("tresorerie_debut", c["tresorerie"]), 2)
        rap["fatigue"] = [leg.get("fatigue_debut"), round(self.pil["fatigue"])]
        rap["meteo_causes"] = leg.get("meteo_causes", [])
        avant = leg.get("usure_debut") or {}
        rap["usure"] = {s: round(u - avant.get(s, u), 2) for s, u in self.ae["usure"].items() if u - avant.get(s, u) >= 0.05}
        rap["vitesse_moy_kt"] = round(leg["distance_nm"] / (leg["secondes_air"] / 3600), 0) if leg["secondes_air"] > 60 else None
        rap["conso_l_h"] = round(utilise / heures, 1) if heures > 0.05 else None
        rap["carburant_restant_l"] = round(self.carburant_total(), 1)
        rap["objectif"] = obj_snap
        rap["seuil_dur_fpm"] = self.diff["seuil_dur_fpm"]
        rap["etape_fixe"] = ad.icao in {e["icao"] for e in c["route"]["etapes"]}

    def _verifier_douane(self, leg, ad):
        """Premier atterrissage dans un pays : aéroport douanier obligatoire (hors Schengen), étapes fixes exemptées."""
        dep = self.cat.aerodromes.get(leg["de"])
        fixes = {e["icao"] for e in self.c["route"]["etapes"]}
        if dep is None or ad.douane or ad.icao in fixes or not douane_requise(dep.pays, ad.pays):
            return
        d = self.bu.get("dedouanements", {}).get(ad.icao)
        trop_tot = ""
        if d and not d.get("utilise"):
            if len(d["actif_le"]) == 10 or d["actif_le"] <= self.horloge_actuelle().isoformat(timespec="seconds"):   # ancien format (date) : valable
                d["utilise"] = True
                self._journal(f"Dédouanement sur demande à {ad.icao} : entrée régulière dans le pays.", "succes")
                return
            trop_tot = f" (autorités douanières prévenues trop tard : entrée autorisée seulement à partir de {self._heure_locale_txt(d['actif_le'], ad)})"
        k = self.cat.pays_info(ad.pays).get("cout_vie", 1.0)
        montant = round(GEOGRAPHIE["amende_douane_eur"] * k)
        self._mouvement(f"Amende : entrée sans douane à {ad.icao}", -montant, "taxes")
        self._jauge("serieux", GEOGRAPHIE["serieux_douane"])
        self._notifier(f"{ad.icao} n'est pas un aéroport douanier : entrée irrégulière dans le pays, amende de {montant} €{trop_tot}.", "Autorités", "alerte")

    def _verifier_etape(self, ad):
        c = self.c
        etapes = c["route"]["etapes"]
        i = c["etape_suivante"]
        if i >= len(etapes) or etapes[i]["icao"] != ad.icao:
            return
        seg = c["segment"]
        loc = self.heure_locale()
        c["etapes_atteintes"].append({"index": i, "icao": ad.icao, "horloge": c["horloge_utc"], "date": loc.date().isoformat()})
        retard = ecart_jours(loc.date().isoformat(), c["planning"][i]["date"])
        self._etape_atteinte = {"i": i, "seg": seg, "retard": retard} if seg else None   # rapport d'étape, après celui du leg
        self._journal(f"Étape fixe {i} atteinte : {ad.nom}" + (f" ({retard:+d} j sur le planning)." if retard else " (à l'heure)."), "succes")
        self._contexte("etape")
        k = seg["crs"] if seg else c["crs_ref"]
        gen = self.diff["generosite"]

        obj = None
        if seg:
            dernier = seg["suivi"].get("dernier_toucher", {}).get("vz")
            obj = self._eval_etape(seg, dernier)
            if obj and obj["statut"] in ("reussi", "echoue"):
                self._recompenser(obj, k)
        f_versement, f_likes, retard_eff = self._effets_retard(retard, seg)

        sp = c["sponsor"]
        if sp and sp["actif"] and seg:
            violees = self._evaluer_clauses(seg, i, retard_eff)
            facteur = max(0.0, 1 - sp["penalite"] * len(violees)) * f_versement
            montant = round(sp["versement"] * facteur)
            self._mouvement(f"Versement {sp['nom']} (étape {i})" + (" — réduit" if facteur < 1 else ""), montant, "sponsor")
            for cl in violees:
                self._jauge("serieux", -5)
                self._notifier(f"Clause « {cl['titre']} » non respectée : versement réduit.", sp["nom"], "alerte")
            sp["versements"] += 1
            self._verser_jalon(i, f_versement)
            sp["violations_total"] += len(violees)
            sp["violations_derniere"] = len(violees)   # consignes respectées à cette étape : condition du changement d'avion
            if violees:
                self._moral(-3)
            elif f_versement == 1:
                self._moral(1)
            if sp["violations_total"] >= SPONSORS["violations_resiliation"]:
                sp["actif"] = False
                self._notifier(f"{sp['nom']} résilie le contrat.", sp["nom"], "alerte")
                self._courrier_resiliation()
            elif violees:
                self._courrier_avertissement(violees)
                self._moral(-10)
        sv = self.bu.get("sauvetage")
        if sv and seg:
            mauvais = retard_eff > 1 or any(abs(v) > SEUIL_SAUVETAGE_FPM for v in seg["suivi"]["touchers"])
            if mauvais:
                self._mouvement(f"Pénalité {sv['nom']}", -sv["penalite"], "sauvetage")
            sv["segments_restants"] -= 1
            if sv["segments_restants"] <= 0:
                self.bu["sauvetage"] = None
                self._journal(f"Fin du contrat de sauvetage {sv['nom']}.")

        for p in list(c["partenaires"]):
            if not seg:
                break
            part, detail = part_jalon(p, seg["suivi"], seg.get("estime_l"))
            montant = round(p["paiement"] * part)
            if p["categorie"] in QUANTITES:   # avance au-delà de l'objectif : reportée sur le segment suivant
                tot, cible, _ = quantite_jalon(p, seg["suivi"])
                p["report"] = round(max(0.0, tot - cible), 3)
            if part >= 1:
                p["jalons_tenus"] += 1
                self._mouvement(f"Partenaire {p['nom']} : jalon tenu", montant, "partenaires")
            elif montant > 0:
                p["jalons_partiels"] = p.get("jalons_partiels", 0) + 1
                self._mouvement(f"Partenaire {p['nom']} : jalon tenu à {part * 100:.0f} %" + (f" ({detail})" if detail else ""), montant, "partenaires")
            else:
                p["jalons_rates"] += 1
                self._journal(f"Jalon {p['nom']} non tenu sur ce segment" + (f" ({detail})." if detail else "."), "alerte")
            if part < 1:
                if p["categorie"] == "moteur" and self.ae["usure"].get("moteur", 0) > 75:
                    c["partenaires"].remove(p)
                    self._notifier(f"{p['nom']} rompt le contrat : usure moteur trop élevée.", p["nom"], "alerte")
                    continue
            p["segments_restants"] -= 1
            if p["segments_restants"] <= 0:
                c["partenaires"].remove(p)
                self._journal(f"Fin du contrat avec {p['nom']}.")

        prime = round(SPONSORS["comite_crs"] * k * gen * (0.5 + c["jauges"]["notoriete"] / 100))
        self._mouvement(f"Prime du comité (étape {i})", prime, "comite")
        s = c["social"]
        mult = 1.5 if c.get("dramatique") else 1.0
        dons = round(s["followers"] * c["jauges"].get("engagement", 0) * SOCIAL["dons_par_follower_engage"] * mult * gen)
        self._mouvement(f"Dons du public ({s['followers']} followers)" + (" — élan de solidarité" if mult > 1 else ""), dons, "public")
        c["dramatique"] = False
        if retard_eff <= 1:
            self._moral(4)
            self._stars_evenement("etape_heure")
        elif retard_eff > 3:
            self._moral(-4)
        if seg:
            self._publier_resume(seg, i, retard, obj, f_likes)
            opt = self.option_choisie()
            if opt and opt["id"] == "audacieux" and obj and obj["statut"] == "reussi":
                self._stars_evenement("audacieux_reussi")
            if seg["suivi"]["heures"] > 0:
                self._record("segment_rapide_h", seg["suivi"]["heures"], "min", "segment le plus rapide", "h")
                dist = sum(l["distance_nm"] for l in c["legs"] if l.get("segment") == seg["index"])
                if dist > 100 and seg["suivi"]["carburant_l"] > 0:
                    self._record("efficacite_l_100nm", seg["suivi"]["carburant_l"] / dist * 100, "min", "meilleure efficacité carburant", "L/100 NM")
            tags = c["tags"]
            if opt:
                if any(abs(e["lat"]) > 60 for e in opt["etapes"]):
                    tags["Grand froid"] = tags.get("Grand froid", 0) + 1
                if opt.get("exige"):
                    tags["Océanique"] = tags.get("Océanique", 0) + 1
                if any((e.get("altitude_ft") or 0) > 3000 for e in opt["etapes"]):
                    tags["Montagne"] = tags.get("Montagne", 0) + 1
            c["segments"].append({"index": i, "de": seg["de"], "vers": seg["vers"], "choix": seg["choix"], "objectif": obj,
                                  "retard": retard, "legs": seg["suivi"]["legs"], "carburant_l": seg["suivi"]["carburant_l"],
                                  "trace": self._trace_reelle(i, seg["de"]) or (self.option_choisie() or {}).get("trace", [])})
        self.bu["exclusion_assurance"] = False
        self._recalculer_notoriete()
        c["etape_suivante"] = i + 1
        if c["etape_suivante"] >= len(etapes):
            if c["route"]["complet"]:
                c["segment"] = None
                self._terminer("bouclée", "Tour bouclé")
            else:
                c["segment"] = None
            return
        self._ouvrir_segment(i + 1)
        self._stars_verifier()

    def declarer_interruption(self):
        self._exiger("vol")
        leg = self.c["leg"]
        ad, _ = self.cat.aerodromes.nearest(leg["dernier_lat"], leg["dernier_lon"], 600)
        if ad is None:
            raise ErreurAction("Aucun aérodrome connu à proximité de la dernière position.")
        self._mouvement("Frais de vol interrompu", -ECONOMIE["frais_vol_interrompu"], "divers")
        self._jauge("serieux", -2)
        self._cloturer(ad, "interrompu")

    def _accident(self):
        """§8.7 : avion détruit. L'avatar survit, nouvel avion du même modèle, contrats perdus."""
        c = self.c
        leg = c["leg"]
        ad, _ = self.cat.aerodromes.nearest(leg["dernier_lat"], leg["dernier_lon"], 600, lambda a: a.dur) if leg else (self.aerodrome_actuel(), 0)
        c["stats"]["accidents"] += 1
        av = self.avion()
        self._notifier("Accident : l'avion est détruit. Le pilote s'en sort indemne.", "Avion", "alerte")
        if ad is not None and leg:
            leg["secondes_sim"] = leg["secondes_sim"]
            self._cloturer(ad, "accident")
        if not self.active:
            return
        valeur = av["valeur"]
        if self.bu["assurance"].get("avion") and not self.bu.get("exclusion_assurance"):
            franchise = round(0.1 * valeur)
            self._mouvement(f"Franchise assurance (remplacement {av['nom']})", -franchise, "assurance")
        else:
            manque = valeur - max(0.0, c["tresorerie"] - self.plafond_decouvert())
            if manque > 0:
                self.bu["prets"].append({"montant": round(manque), "restant": round(manque * 1.10), "date": c["horloge_utc"], "force": True})
                c["tresorerie"] = round(c["tresorerie"] + manque, 2)
                c["comptes"].append({"horloge": c["horloge_utc"], "libelle": "Prêt obligatoire (rachat de l'avion)", "montant": round(manque), "categorie": "pret"})
            self._mouvement(f"Rachat d'un {av['nom']} neuf", -valeur, "avion")
        c["cellule"] += 1
        c["avion_etat"] = self._etat_avion_neuf()
        if c["sponsor"]:
            c["sponsor"]["actif"] = False
        c["partenaires"] = []
        if c["segment"] and c["segment"].get("objectif"):
            self._echouer(c["segment"]["objectif"], "accident")
        self._jauge("serieux", -25)
        self._moral(-30)
        self._marquer_dramatique()
        self._stars_evenement("accident")
        self._ellipse(random.randint(3, 5), "remplacement", "Remplacement de l'avion")
        self._contexte("avion")
        self._journal(f"Nouvel avion (cellule n° {c['cellule']}). Il faudra retrouver des sponsors aux prochaines étapes fixes.", "alerte")
        self.sauver()

    # ================================================================== vues
    def _legs_restants(self, depuis=None):
        c = self.c
        pos = depuis or c["position"]
        opt = self.option_choisie()
        if opt:
            pts = [(pos["lat"], pos["lon"])]
            pe = self.prochaine_escale()
            started = False
            for e in opt["etapes"]:
                if pe and e["icao"] == pe["icao"]:
                    started = True
                if started:
                    pts.append((e["lat"], e["lon"]))
            if len(pts) > 1:
                return [haversine_nm(a[0], a[1], b[0], b[1]) for a, b in zip(pts, pts[1:])]
        i = c["etape_suivante"]
        if i < len(c["route"]["etapes"]):
            e = c["route"]["etapes"][i]
            d = haversine_nm(pos["lat"], pos["lon"], e["lat"], e["lon"]) * ITINERAIRES["facteur_trace"]
            n = max(1, round(d / ITINERAIRES["leg_cible_nm"]))
            return [d / n] * n
        return []

    def projection(self, attente_j=0):
        c = self.c
        if not self.active:
            return []
        opt = self.option_choisie()
        return projection(c["route"]["etapes"], self.avion(), c["etape_suivante"], self._legs_restants(),
                          self.heure_locale() + timedelta(days=attente_j), meme_jour=bool(opt and opt["id"] == "direct"))

    def retard_actuel(self):
        pr = self.projection()
        if not pr:
            return 0
        i = pr[0]["index"]
        return max(0, ecart_jours(pr[0]["date"], self.c["planning"][i]["date"]))

    def soleil_jour(self):
        pos = self.c["position"]
        base = self.heure_locale().replace(hour=0, minute=0, second=0, microsecond=0)
        lever = coucher = None
        prev = None
        for m in range(0, 24 * 60, 10):
            loc = base + timedelta(minutes=m)
            el = elevation_soleil(pos["lat"], pos["lon"], loc - timedelta(hours=self.decalage_local()))
            if prev is not None:
                if prev < -0.833 <= el and lever is None:
                    lever = loc.strftime("%H:%M")
                if prev >= -0.833 > el:
                    coucher = loc.strftime("%H:%M")
            prev = el
        return {"lever": lever or "—", "coucher": coucher or "—"}

    # ================================================================== lieux réels des défis d'influenceurs
    def _defis_a_lieu(self):
        """Défis d'influenceurs en attente qui visent un lieu réel (hors étape fixe) : [(star, état, défi)]."""
        out = []
        for s in self.stars_data:
            st = (self.c.get("stars") or {}).get(s["id"]) or {}
            d = st.get("defi")
            if d and not d.get("engage") and d["spec"].get("lieux") not in (None, "etape"):
                out.append((s, st, d))
        return out

    def _choisir_lieux(self, seg_index, A, B):
        """Ouverture d'un segment : pour chaque défi en attente, le lieu de sa liste le moins détourné sur le chemin
        (2 défis au plus, escales distinctes, influenceurs les plus proches du pilote d'abord). Retourne les escales."""
        pris = []
        for s, st, d in sorted(self._defis_a_lieu(), key=lambda x: -x[1].get("affinite", 0)):
            d.pop("lieu", None)
            if len(pris) >= 2 or A is None or B is None:
                continue
            best = None
            for l in self.lieux_stars.get(d["spec"]["lieux"], []):
                r = None if l["icao"] in pris else detour_lieu(self.cat.aerodromes, A, B, l["icao"])
                if r is not None and (best is None or r < best[0]):
                    best = (r, l)
            if best:
                d["lieu"] = dict(best[1], seg=seg_index)
                pris.append(best[1]["icao"])
        return pris

    def _regenerer_options_lieux(self, seg):
        """Défi à lieu arrivé après l'ouverture du segment (ou partie d'une version précédente) : itinéraires recalculés
        une fois, pour passer par les lieux du chemin. Rien ne change si aucun lieu ne s'y trouve."""
        if seg.get("choix") or seg.get("lieux_essaye") or not self._defis_a_lieu():
            return
        seg["lieux_essaye"] = True
        A, B = self.cat.aerodromes.get(seg["de"]), self.cat.aerodromes.get(seg["vers"])
        imposees = self._choisir_lieux(seg["index"], A, B)
        if imposees:
            debut = datetime.combine(date.fromisoformat(seg["debut_local"]), datetime.min.time()).replace(hour=TEMPS["heure_reveil"])
            seg["options"] = generer_itineraires(self.cat, A, B, self.avion(), seg["crs"], debut, _seed(self.c["id"], seg["index"]), imposees=imposees)
        self._lieux_en_chemin(seg["index"], seg["options"])

    def _lieux_en_chemin(self, seg_index, options):
        """Un itinéraire passe déjà, sans détour imposé, par un lieu d'un défi encore sans lieu : le défi le vise."""
        for o in options:
            o.setdefault("lieux", [])
        ordre = {"prudent": 0, "audacieux": 1, "direct": 2}
        for s, st, d in sorted(self._defis_a_lieu(), key=lambda x: -x[1].get("affinite", 0)):
            if (d.get("lieu") or {}).get("seg") == seg_index:
                continue
            fiches = {l["icao"]: l for l in self.lieux_stars.get(d["spec"]["lieux"], [])}
            for o in sorted(options, key=lambda o: ordre.get(o["id"], 3)):
                icao = next((e["icao"] for e in o["etapes"][:-1] if e["icao"] in fiches), None)
                if icao and not o["lieux"]:
                    d["lieu"] = dict(fiches[icao], seg=seg_index)
                    o["lieux"].append(icao)
                    break

    def _migrer_touchers_avant(self):
        """Segment ouvert avant la série de pneus continue : les atterrissages des segments précédents la reprennent."""
        sg = self.c.get("segment")
        if not sg:
            return
        for p in self.c.get("partenaires", []):   # contrat signé au segment dont il porte le premier jalon
            p.setdefault("debut_segment", sg["index"] - (p.get("duree", 0) - p.get("segments_restants", 0)))
        if "touchers_avant" in sg["suivi"]:
            return
        av = [[l.get("segment", 0), x["vz_fpm"]] for l in self.c.get("legs", []) if l.get("segment", 0) < sg["index"]
              for x in l.get("atterrissages") or [] if x.get("vz_fpm") is not None]
        sg["suivi"]["touchers_avant"] = av[-12:]

    def _migrer_defis_lieux(self):
        """Défi tiré avant les lieux réels : il reprend la définition de l'arc (liste de lieux)."""
        for s in self.stars_data:
            d = (self.c.get("stars", {}).get(s["id"]) or {}).get("defi")
            arc = s.get("arc", [])
            e = arc[d["etape"]] if d and isinstance(d.get("etape"), int) and d["etape"] < len(arc) else None
            if d and not d.get("engage") and e and e.get("type") == "defi" and e["defi"].get("lieux") and d["spec"].get("lieux") != e["defi"]["lieux"]:
                d["spec"] = dict(e["defi"])

    def calendrier(self, attente_j=0):
        c = self.c
        if c is None:
            return None
        proj = {p["index"]: p["date"] for p in self.projection(attente_j)}
        reel = {e["index"]: e["date"] for e in c["etapes_atteintes"]}
        etapes = []
        for pl in c["planning"]:
            i = pl["index"]
            e = c["route"]["etapes"][i]
            d_eff = reel.get(i) or proj.get(i)
            ecart = ecart_jours(d_eff, pl["date"]) if d_eff else 0
            etapes.append({"index": i, "icao": e["icao"], "nom": e["nom"], "pays": e["pays"], "prevue": pl["date"], "reelle": reel.get(i),
                           "projetee": proj.get(i), "ecart": ecart, "etat": etat_retard(ecart - self.diff["tolerance_delai_j"]),
                           "saisons": saisons(e["lat"], e["lon"], int((d_eff or pl["date"])[5:7]))})
        legs = [{"date": self.heure_locale(_dt(l["fin"])).date().isoformat(), "de": l["de"], "vers": l["vers"], "duree_h": l["duree_h"],
                 "distance_nm": l["distance_nm"]} for l in c["legs"]]
        posts = [{"date": _dt(p["horloge"]).date().isoformat(), "type": p["type"], "likes": p["likes"]} for p in c["social"]["posts"]]
        echeances = []
        seg = c["segment"]
        obj = seg.get("objectif") if seg else None
        if obj and obj["statut"] == "en_cours":
            if obj["condition"].get("date_limite"):
                echeances.append({"date": obj["condition"]["date_limite"], "titre": obj["titre"], "type": "objectif"})
            if obj["condition"]["type"] == "fenetre_arrivee" and not obj.get("star") and seg["vers"] and self._date_fenetre(seg, obj["condition"]):
                echeances.append({"date": self._date_fenetre(seg, obj["condition"]), "titre": f"Fenêtre TV {obj['condition']['h1']} h–{obj['condition']['h2']} h à {seg['vers']}", "type": "objectif"})
        echeances += self._cal_objectifs(reel)
        for s, st, d in [(s, c["stars"][s["id"]], c["stars"][s["id"]].get("defi")) for s in self.stars_data]:
            # v0.8 : un défi lié à l'étape (« direct à l'arrivée »…) et déjà proposé : affiché le jour annoncé de l'étape,
            # pas à son échéance générique
            if d and d["spec"].get("lieux") == "etape" and d.get("propose"):
                objs = ([seg.get("objectif")] if seg and seg.get("choix") else [o.get("objectif") for o in (seg or {}).get("options", [])])
                ob = next((x for x in objs if x and x.get("star") == s["id"] and x.get("statut", "en_cours") == "en_cours"), None)
                if ob:
                    cond = ob["condition"]
                    jour = self._date_fenetre(seg, cond)
                    fen = f", {cond['h1']} h–{cond['h2']} h" if cond.get("type") == "fenetre_arrivee" else ""
                    engage = " (itinéraire engagé)" if seg.get("choix") else " (si l'itinéraire est choisi)"
                    if jour:
                        echeances.append({"date": jour, "titre": f"{ob['titre']} à {seg['vers']}{fen}{engage}", "type": "star"})
                continue
            if d and not (d["spec"].get("lieux") not in (None, "etape") and not d.get("propose")):
                echeances.append({"date": d["echeance"], "titre": f"Défi {s['nom']}", "type": "star"})
        sp = c["sponsor"]
        if sp and sp["actif"]:
            for cl in sp["clauses"]:
                if cl["type"] == "delai" and c["etape_suivante"] < len(c["planning"]):
                    pl = c["planning"][c["etape_suivante"]]
                    lim = (date.fromisoformat(pl["date"]) + timedelta(days=cl["marge"] + self.diff["tolerance_delai_j"])).isoformat()
                    echeances.append({"date": lim, "titre": f"Clause délai {sp['nom']} : étape {pl['index']} ({pl['icao']})", "type": "sponsor"})
        for p in self.pays_requis():
            if p["urgence"] in ("ok", "bientot"):
                echeances.append({"date": p["echeance"], "titre": f"Demander le permis {p['nom']} (entrée prévue le {p['entree'][8:10]}/{p['entree'][5:7]})", "type": "permis"})
        for code, p in self.bu["permis"].items():
            if p["etat"] == "demande":
                echeances.append({"date": p["date_obtention"], "titre": f"Permis {self.cat.pays_info(code).get('nom', code)} (prévu)", "type": "permis"})
        # rendez-vous annoncés aux followers (fans, presse, sponsor) encore à honorer
        for r in c.get("rendezvous", []):
            if r.get("statut") == "prevu":
                echeances.append({"date": r["date"], "titre": t("cal.rdv", icone=r.get("icone", ""), titre=r["titre"], icao=r["icao"]), "type": "rdv", "rdv": r.get("type")})
        # partenaires (sponsors secondaires) : jalon jugé à la prochaine étape fixe, fin de contrat
        i_suiv = c["etape_suivante"]
        for p in c.get("partenaires", []):
            if proj.get(i_suiv):
                echeances.append({"date": proj[i_suiv], "titre": t("cal.jalon_partenaire", nom=p["nom"], montant=p["paiement"], icao=c["planning"][i_suiv]["icao"]), "type": "partenaire"})
            i_fin = i_suiv + max(0, p.get("segments_restants", 0) - 1)
            if p.get("segments_restants", 0) > 1 and proj.get(i_fin):
                echeances.append({"date": proj[i_fin], "titre": t("cal.fin_partenaire", nom=p["nom"], icao=c["planning"][i_fin]["icao"]), "type": "partenaire"})
        echeances.sort(key=lambda e: e["date"] or "")
        recurrentes = []
        if self.bu["assurance"].get("avion"):
            recurrentes.append(f"Assurance avion : {self.prime_assurance('avion'):.0f} €/jour")
        if self.bu["assurance"].get("sante"):
            recurrentes.append(f"Assurance santé : {self.prime_assurance('sante'):.0f} €/jour")
        if c["tresorerie"] < 0:
            recurrentes.append(f"Intérêts du découvert : {-c['tresorerie'] * 0.001:.0f} €/jour")
        if self.bu["prets"]:
            recurrentes.append(f"Prêts : {sum(p['restant'] for p in self.bu['prets']):.0f} € restants (30 % des primes)")
        # événements ponctuels (presse, aéroclub, intoxication) : leur seul jour ; les autres : leur période de validité
        ponctuels = {"presse", "aeroclub", "intox"}
        locaux = {"penurie", "prix_fort", "ferme", "greve", "aeroclub", "sponsor_local"}
        evts = [{"debut": e["debut"][:10], "fin": e["debut"][:10] if e.get("id") in ponctuels else e["fin"][:10],
                 "titre": e["titre"], "icao": e.get("icao"), "local": e.get("id") in locaux} for e in c["evenements"]]
        return {"aujourdhui": self.heure_locale().date().isoformat(), "heure_locale": self.heure_locale().strftime("%H:%M"),
                "soleil": self.soleil_jour(), "depart": c["planning"][0]["date"], "fin_prevue": c["planning"][-1]["date"],
                "etapes": etapes, "legs": legs, "posts": posts, "echeances": echeances, "periodes": c["periodes"],
                "evenements": evts, "rendezvous": c.get("rendezvous", []), "recurrentes": recurrentes, "retard": self.retard_actuel(), "attente_j": attente_j,
                "saisons_def": SAISONS, "replanifications": self.bu["replanifications"], "a_etape_fixe": self.a_etape_fixe()}

    # ---------------------------------------------------------------- v0.8 : objectifs dans le calendrier
    def _cible_objectif(self, obj):
        cond = obj.get("condition") or {}
        return cond.get("cible") if isinstance(cond.get("cible"), str) else (cond.get("lieu") or {}).get("icao")

    def _date_objectif(self, seg, obj, reel):
        """Jour (heure locale du terrain) où l'objectif a été réussi ou manqué : date notée, sinon atterrissage sur la cible
        pendant le segment, sinon arrivée à l'étape fixe du segment."""
        if obj.get("date_fin"):
            return obj["date_fin"]
        cible = self._cible_objectif(obj)
        if cible:
            ad = self.cat.aerodromes.get(cible)
            leg = next((l for l in self.c["legs"] if l.get("segment") == seg["index"] and l["vers"] == cible), None)
            if leg:
                return self.heure_locale(_dt(leg["fin"]), ad.lon if ad else None).date().isoformat()
        return reel.get(seg["index"])

    def _cal_objectifs(self, reel):
        """Objectifs réussis (✓) ou manqués (✗) au jour où ils l'ont été ; objectif en cours lié à une escale de
        l'itinéraire choisi : à la date estimée de l'arrivée sur cette escale."""
        c = self.c; out = []
        segs = list(c.get("segments", [])) + ([c["segment"]] if c.get("segment") else [])
        vus = set()
        for seg in segs:
            obj = seg.get("objectif")
            if not obj or seg["index"] in vus:
                continue
            vus.add(seg["index"])
            if obj.get("statut") in ("reussi", "echoue"):
                d = self._date_objectif(seg, obj, reel)
                if seg is c.get("segment") and d and not obj.get("date_fin"):
                    obj["date_fin"] = d   # notée une fois pour toutes
                if d:
                    out.append({"date": d, "titre": f"🎯 {obj['titre']} {'✓' if obj['statut'] == 'reussi' else '✗'}", "type": "objectif",
                                "fait": obj["statut"] == "reussi"})
        # objectif en cours sur une escale : date estimée en enchaînant les legs de l'itinéraire (8 h d'activité par jour)
        seg = c.get("segment"); obj = (seg or {}).get("objectif")
        cible = self._cible_objectif(obj) if obj and obj.get("statut") == "en_cours" else None
        if cible and seg.get("choix") and not obj.get("condition", {}).get("date_limite"):
            opt = next((o for o in seg["options"] if o["id"] == seg["choix"]), None)
            etapes = opt["etapes"] if opt else []
            k = next((i for i, e in enumerate(etapes) if e["icao"] == cible), -1)
            if k >= 0 and cible not in seg["suivi"].get("visites", []):
                kpos = next((i for i, e in enumerate(etapes) if e["icao"] == c["position"]["icao"]), -1)
                vit = self.avion().get("vitesse_kt", 120) or 120
                maxi = TEMPS["service_max_h"]
                jour = self.heure_locale().date(); charge = c["pilote"].get("service_h", 0.0)
                for e in etapes[kpos + 1:k + 1]:
                    h = e.get("leg_nm", 0) / vit + 0.2 + TEMPS.get("preparation_h", 1.0)   # vol + préparation du leg
                    if charge > 0 and charge + h > maxi:
                        jour += timedelta(days=1); charge = 0.0
                    charge += h
                out.append({"date": jour.isoformat(), "titre": f"🎯 {obj['titre']} (escale {cible}, date estimée)", "type": "objectif"})
        return out

    def _migrer_fenetres_tv(self):
        """v0.8 : fenêtres TV tirées avant la 0.8 (sans jour) : jour annoncé de l'étape et texte complété."""
        seg = self.c.get("segment") or {}
        objs = [o.get("objectif") for o in seg.get("options", [])] + [seg.get("objectif")]
        for obj in objs:
            cond = (obj or {}).get("condition") or {}
            if cond.get("type") == "fenetre_arrivee" and not cond.get("date") and obj.get("statut", "en_cours") == "en_cours":
                cond["date"] = self._date_fenetre(seg, cond)
                if cond["date"]:
                    j = f"{cond['date'][8:10]}/{cond['date'][5:7]}"
                    obj["texte"] = f"Une équipe TV attend à {seg.get('vers')} le {j} : arriver ce jour-là entre {cond['h1']} h et {cond['h2']} h, heure locale."

    def deroutements(self, lat=None, lon=None, limite=15):
        """Terrains de déroutement autour de l'avion (position en vol, sinon l'aérodrome) : à portée du carburant restant
        (lu dans le sim en vol), rayon de 30 à 150 NM. Pour chacun : distance, cap, piste, carburant, approche IFR, météo."""
        if not self.active:
            return {"terrains": [], "portee_nm": 0}
        tel = self.tel
        if lat is None or lon is None:
            if self.c["phase"] == "vol" and tel is not None:
                lat, lon = tel.lat, tel.lon
            else:
                lat, lon = self.c["position"]["lat"], self.c["position"]["lon"]
        live = self._carburant_live()
        portee = self.portee_nm(sum(live.values()) if live else None)
        rayon = max(30.0, min(150.0, portee))
        ici = self.c["position"]["icao"] if self.c["phase"] != "vol" else None
        out = []
        for ad, d in sorted(self.cat.aerodromes.within(lat, lon, rayon), key=lambda x: x[1]):
            if ad.icao == ici or ad.icao in self.c.get("fermes", []):
                continue
            met = self.meteo_recente(ad.icao) or {}
            out.append({"icao": ad.icao, "nom": ad.nom, "lat": ad.lat, "lon": ad.lon, "distance_nm": round(d, 1),
                        "cap_deg": round(bearing_deg(lat, lon, ad.lat, ad.lon)), "dur": ad.dur, "piste_m": ad.piste_m,
                        "carburant": self.carburant_dispo(ad.icao)["dispo"], "ifr": self.approche_ifr(ad.icao),
                        "meteo": met.get("categorie"), "atteignable": d <= portee, "logement": self.logement_disponible(ad)})
            if len(out) >= limite:
                break
        return {"terrains": out, "portee_nm": round(portee), "centre": [lat, lon]}

    def destinations(self, limite=60):
        if not self.active:
            return []
        pos = self.c["position"]
        portee = self.portee_nm()
        opt = self.option_choisie()
        dans = {e["icao"] for e in opt["etapes"]} if opt else set()
        pe = self.prochaine_escale()
        rayon = max(150.0, portee + 50)
        if opt:
            # toutes les escales de l'itinéraire doivent figurer, même plus loin que l'étape fixe à vol d'oiseau
            rayon = max([rayon] + [haversine_nm(pos["lat"], pos["lon"], e["lat"], e["lon"]) + 5 for e in opt["etapes"]])
        res = []
        dep_ad = self.cat.aerodromes.get(pos["icao"])
        fixes = {e["icao"] for e in self.c["route"]["etapes"]}
        for ad, d in self.cat.aerodromes.within(pos["lat"], pos["lon"], rayon):
            if ad.icao == pos["icao"]:
                continue
            res.append({**ad.public(), "distance_nm": round(d, 1), "atteignable": d <= portee, "itineraire": ad.icao in dans,
                        "etape_fixe": bool(opt) and ad.icao == opt["etapes"][-1]["icao"],
                        "prochaine": bool(pe) and ad.icao == pe["icao"], "ferme": ad.icao in self.c.get("fermes", []),
                        "sans_douane": bool(dep_ad) and douane_requise(dep_ad.pays, ad.pays) and not ad.douane and ad.icao not in fixes})
        ordre = {e["icao"]: k for k, e in enumerate(opt["etapes"])} if opt else {}
        # escales encore prévues : sur l'itinéraire, pas encore visitées, au-delà de la prochaine escale (incluse)
        vues = set((self.c.get("segment") or {}).get("suivi", {}).get("visites", []))
        k_pe = ordre.get(pe["icao"], 0) if pe else 0
        for x in res:
            x["restante"] = x["itineraire"] and x["icao"] not in vues and ordre.get(x["icao"], -1) >= k_pe
        res.sort(key=lambda x: (not x["prochaine"], not x["itineraire"], ordre.get(x["icao"], 99), x["distance_nm"]))
        return res[:limite]

    def instantane(self):
        c = self.c
        tel = self.tel.to_dict() if self.tel else None
        if c is None:
            return {"campagne": None, "tel": tel}
        self._migrer_fenetres_tv()
        etapes = c["route"]["etapes"]
        i = c["etape_suivante"]
        prochaine = etapes[i] if i < len(etapes) else None
        pos = c["position"]
        ad = self.aerodrome_actuel()
        s = c["social"]
        vue = {k: c[k] for k in ("id", "statut", "difficulte", "phase", "tresorerie", "pilote", "jauges", "rituel", "position", "carburant_l",
                                 "stats", "etape_suivante", "cellule", "pilote_nom", "pseudo", "date_depart_reelle", "horloge_utc", "sponsor",
                                 "partenaires", "offres_partenaires", "offres_sponsors", "segment", "segments", "records", "tags")}
        caps = [dict(x, url=f"/api/captures/{x['id']}/image", delai=self.etat_capture(x)) for x in s["captures"]]
        posts = []
        for p in s["posts"][-45:]:
            q = dict(p)
            if p.get("capture_id"):
                q["url"] = f"/api/captures/{p['capture_id']}/image"
            posts.append(q)
        actif = self.active
        vue.update({
            "avion": self.avion(), "difficulte_def": self.diff,
            "heure_locale": self.heure_locale(self.horloge_actuelle()).strftime("%Y-%m-%d %H:%M"),
            "decalage_local": self.decalage_local(), "aerodrome": ad.public() if ad else None,
            "atelier": atelier(ad) if ad else "aucun", "pays": self.pays_info_ici(),
            "carburant_total_l": round(self.carburant_total(), 1), "carburant_live_l": self._carburant_live(), "portee_nm": round(self.portee_nm()),
            "portee_pleine_nm": round(self.portee_pleine()), "prochaine_etape": prochaine, "prochaine_escale": self.prochaine_escale() if actif else None,
            "distance_prochaine_nm": round(haversine_nm(pos["lat"], pos["lon"], prochaine["lat"], prochaine["lon"]), 1) if prochaine else None,
            "date_prevue_prochaine": c["planning"][i]["date"] if i < len(c["planning"]) else None, "nb_etapes": len(etapes) - 1,
            "etapes_atteintes": c["etapes_atteintes"], "legs": c["legs"][-25:], "comptes": c["comptes"][-80:], "journal": c["journal"][-80:],
            "notifications": c["notifications"][-40:], "leg": dict(c["leg"], altis=None, vz_finale=None, carb_hist=None, coords=self._coords_leg()) if c["leg"] else None,
            "controles": self.controles, "retard": self.retard_actuel() if actif else 0,
            "jour_campagne": (self.heure_locale().date() - date.fromisoformat(c["planning"][0]["date"])).days + 1,
            "a_etape_fixe": self.a_etape_fixe() if actif else False, "renegociation": self.etat_renegociation() if actif else None, "apte": self.apte()[0] if actif else True,
            "blocage": self.blocage_actif() if actif else None, "objectif_differe": c.get("objectif_differe"),
            "trace_segment": self._trace_reelle(c["segment"]["index"], c["segment"]["de"]) if actif and c.get("segment") and c["segment"].get("choix") else [],
            "social": {"followers": s["followers"], "posts": posts, "nb_posts": len(s["posts"]), "captures": caps,
                       "dossier_captures": s["dossier_captures"], "dernier_post": s["dernier_post"], "posts_max_par_jour": SOCIAL["posts_max_par_jour"],
                       "profil": self.profil_ig()},
            "standings": STANDINGS, "mecanique": self.vue_mecanique(), "unite_carburant": self.unite_carburant(), "rendezvous": c.get("rendezvous", [])[-30:], "rdv_options": self.rdv_options(), "nogo": self.etat_nogo() if actif else None, "controle_passeport": c.get("controle_passeport") if actif else None, "nogo_du_jour": self.nogo_du_jour() if actif else False,
            "meteo": c.get("meteo", {}), "rapports_etape": c.get("rapports_etape", [])[-12:],
            "carburant_escales": self.carburant_escales() if actif else {}, "logement": self.logement_disponible() if actif else True, "liquide": self.vue_liquide() if actif else None,
            "anticipation": self.anticipation() if actif else [], "services": self.services_escales() if actif else {},
            "convoi": self.devis_convoi() if actif else None, "nuit_avion": NUIT_AVION, "auberge": AUBERGE, "soins": self.options_soin() if actif else [], "tendances_pilote": self.tendances_pilote() if actif else {}, "passeport_resume": self.passeport_resume() if actif else None, "engagements": self.suivi_engagements() if actif else [], "jugements_partenaires": {p["id"]: jugement_jalon(p) for p in c.get("partenaires", []) + c.get("offres_partenaires", [])}, "objectif_progres": self.progres_objectif() if actif else None, "flotte": self.flotte_sponsor() if actif else None, "village": self.village_proche() if actif else None,
            "villages": {i: self.village_proche(i) for i in self.carburant_escales()} if actif else {},
            "approches": {i: self.approche_ifr(i) for i in set(self.carburant_escales()) | {(c.get("rituel") or {}).get("destination")} if i and self.approche_ifr(i)} if actif else {}, "courriers": c.get("courriers", [])[-60:], "bureau": self.vue_bureau(), "stars": self.vue_stars(),
            "seuils_fatigue": {"alerte": AVATAR["alerte"], "interdit": AVATAR["interdit"]}, "base_hebergement": ECONOMIE["base_hebergement"],
            "moteur_hors_rituel": bool(self.tel and self.tel.moteur and c["phase"] == "sol"),
        })
        return {"campagne": vue, "tel": tel}
