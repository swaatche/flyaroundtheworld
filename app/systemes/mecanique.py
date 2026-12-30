"""§8 Usure, huile, pannes, réparations, inspection, révision · §12 Équipement."""
import random
from datetime import datetime, timedelta

from ..config import CHARGEMENT, ENTRETIEN, KG_PAR_LB
from ..i18n import t
from ..saisons import environnement

PANNES = {
    "moteur": [{"cle": "moteur", "nom": "Panne moteur", "event": "TOGGLE_ENGINE1_FAILURE", "gravite": 3}],
    "electrique": [{"cle": "electrique", "nom": "Panne électrique (alternateur)", "event": "TOGGLE_ELECTRICAL_FAILURE", "gravite": 2}],
    "instruments": [{"cle": "pitot", "nom": "Pitot bouché", "event": "TOGGLE_PITOT_BLOCKAGE", "gravite": 1},
                    {"cle": "vide", "nom": "Panne du circuit de vide (gyros)", "event": "TOGGLE_VACUUM_FAILURE", "gravite": 2}],
    "commandes": [{"cle": "volets", "nom": "Volets bloqués", "simulee": "volets", "gravite": 1}],
    "avionique": [{"cle": "pa", "nom": "Pilote automatique hors service", "simulee": "pa", "gravite": 1}],
    "freins": [{"cle": "frein_g", "nom": "Panne de frein gauche", "event": "TOGGLE_LEFT_BRAKE_FAILURE", "gravite": 1},
               {"cle": "frein_d", "nom": "Panne de frein droit", "event": "TOGGLE_RIGHT_BRAKE_FAILURE", "gravite": 1},
               {"cle": "freins", "nom": "Freins hors service", "event": "TOGGLE_TOTAL_BRAKE_FAILURE", "gravite": 2}],
    "hydraulique": [{"cle": "hydraulique", "nom": "Panne hydraulique", "event": "TOGGLE_HYDRAULIC_FAILURE", "gravite": 2}],
}
NOMS_SYSTEMES = {"moteur": "Moteur", "electrique": "Électrique", "instruments": "Instruments", "commandes": "Commandes",
                 "avionique": "Avionique", "freins": "Train / freins", "hydraulique": "Hydraulique"}
# inspection rapide = tour de l'avion : seulement ce qui se voit de l'extérieur (gouvernes et volets, train et freins,
# traces de fuite hydraulique). Moteur, électrique, instruments et avionique demandent l'atelier.
INSPECTION_VISUELLE = ("commandes", "freins", "hydraulique")
USURE_HEURE = {"moteur": 0.25, "electrique": 0.15, "instruments": 0.12, "commandes": 0.10, "avionique": 0.12, "freins": 0.05, "hydraulique": 0.1}
BAREME = {"moteur": 1800, "electrique": 600, "instruments": 450, "commandes": 500, "avionique": 700, "freins": 400, "hydraulique": 650}
BASE_PANNE_H = 0.004
VENT_AGITE_KT = 25      # air agité : vent fort…
SECOUSSE_G = 0.3        # …ou facteur de charge qui s'écarte de 1 g (turbulence, manœuvre)


def courbe(u):
    return 0.25 + 0.75 * u / 50 if u < 50 else 1 + ((u - 50) / 50) ** 2 * 9


def atelier(ad):
    """Type d'atelier, déduit de la base : complet / basique / aucun."""
    if ad is None:
        return "aucun"
    return {"international": "complet", "regional": "complet", "leger": "basique"}.get(ad.categorie, "aucun")


class MecaniqueMixin:
    # ------------------------------------------------------------ état
    def _etat_avion_neuf(self):
        av = self.avion()
        syst = list(av["systemes"]) + (["hydraulique"] if av.get("train_rentrant") else [])
        return {"usure": {s: 2.0 for s in syst}, "huile_l": av["huile_capacite_l"], "pannes": [], "estimations": {},
                "equipement": [], "consommables": {}, "pannes_leg": 0, "sim_appliquees": [], "heures": 0.0,
                "volets_bloques": None, "temps_huile_ok_s": 0.0, "temps_extreme_s": 0.0}

    @property
    def ae(self):
        return self.c["avion_etat"]

    def a_equipement(self, eid):
        if eid == "oxygene" and self.c and self.avion().get("pressurise"):
            return True   # cabine pressurisée : pas besoin d'oxygène portable
        return eid in self.ae["equipement"] or self.ae["consommables"].get(eid, 0) > 0

    def _consommer(self, eid):
        n = self.ae["consommables"].get(eid, 0)
        if n > 0:
            self.ae["consommables"][eid] = n - 1
            if n - 1 == 0:
                self._journal(f"{self.equipements[eid]['nom']} épuisé.", "alerte")
            return True
        return False

    def sim_reconnecte(self):
        if self.c:
            self.ae["sim_appliquees"] = []

    # ------------------------------------------------------------ usure en vol
    def _env_mult(self, sys, lat, lon):
        env = environnement(lat, lon, self.horloge().month)
        m = 1.0
        if "froid" in env and sys in ("moteur", "electrique"):
            m *= 1.15 if self.a_equipement("kit_froid") else 1.3
        if "sable" in env and sys == "moteur":
            m *= 1.2 if self.a_equipement("kit_desert") else 1.5
        if "humidite" in env and sys in ("electrique", "instruments"):
            m *= 1.2
        return m

    # ------------------------------------------------------------ chargement (fait par le joueur dans MSFS, vérifié au rituel)
    def masse_pilote_kg(self):
        return float(self.c["pilote"].get("masse_kg", CHARGEMENT["pilote_kg"]))

    def chargement_attendu(self):
        det = [{"nom": "Pilote", "kg": self.masse_pilote_kg()}]
        for eid in self.ae["equipement"]:
            e = self.equipements.get(eid, {})
            if e.get("masse_kg"):
                det.append({"nom": e["nom"], "kg": float(e["masse_kg"])})
        for eid, n in self.ae["consommables"].items():
            e = self.equipements.get(eid, {})
            if n > 0 and e.get("masse_kg_unite"):
                det.append({"nom": f"{e['nom']} ×{n}", "kg": round(n * e["masse_kg_unite"], 1)})
        j = self.ae.get("jerricans") or {}
        if j.get("n"):
            det.append({"nom": f"Jerricans ×{j['n']} ({self.fmt_vol(j['litres'])})", "kg": self.masse_jerricans_kg()})
        return {"total_kg": round(sum(x["kg"] for x in det), 1), "detail": det}

    def unite_masse(self):
        return self.c.get("unite_masse", "kg")

    def fmt_masse(self, kg):
        return f"{kg / KG_PAR_LB:.0f} lb" if self.unite_masse() == "lb" else f"{kg:.0f} kg"

    # carburant et huile : stockés en litres, affichés en litres ou en gallons US (huile : quarts US)
    def unite_carburant(self):
        return self.c.get("unite_carburant", "L")

    def fmt_vol(self, litres, dec=0):
        return f"{litres / 3.785411784:.{dec}f} gal" if self.unite_carburant() == "gal" else f"{litres:.{dec}f} L"

    def fmt_huile(self, litres):
        return f"{litres / 0.946352946:.1f} qt" if self.unite_carburant() == "gal" else f"{litres:.1f} L"

    def regler_unite_carburant(self, unite):
        if unite not in ("L", "gal"):
            raise self.Erreur("Unité inconnue.")
        self.c["unite_carburant"] = unite
        self.sauver()

    def regler_unite_masse(self, unite):
        if unite not in ("kg", "lb"):
            raise self.Erreur("Unité inconnue.")
        self.c["unite_masse"] = unite
        self.sauver()

    def regler_masse_pilote(self, kg):
        kg = float(kg)
        if self.unite_masse() == "lb":
            kg *= KG_PAR_LB
        if not 40 <= kg <= 150:
            raise self.Erreur("Masse du pilote entre 40 et 150 kg.")
        self.c["pilote"]["masse_kg"] = round(kg, 1)
        self.sauver()

    def declarer_chargement(self, actif):
        """Validation manuelle quand les stations de chargement ne sont pas lisibles dans le sim."""
        self._exiger("rituel")
        self.c["rituel"]["chargement_ok"] = bool(actif)
        self.sauver()

    def _penalite_chargement(self, tel):
        """Au décollage : surcharge au-delà de la tolérance ou masse maximale dépassée → sérieux et usure du leg."""
        f = 1.0
        att = self.chargement_attendu()["total_kg"]
        if tel.chargement_lb is not None:
            ecart = tel.chargement_lb * KG_PAR_LB - att
            if ecart > CHARGEMENT["tolerance_sur_kg"]:
                f = CHARGEMENT["surcharge"]["usure"]
                self._jauge("serieux", CHARGEMENT["surcharge"]["serieux"])
                self._journal(f"Décollage en surcharge : {self.fmt_masse(ecart)} de plus que le chargement prévu.", "alerte")
        if tel.masse_totale_lb and tel.masse_max_lb and tel.masse_totale_lb > tel.masse_max_lb + 1:
            f = max(f, CHARGEMENT["mtow"]["usure"])
            self._jauge("serieux", CHARGEMENT["mtow"]["serieux"])
            self._journal(f"Décollage au-dessus de la masse maximale ({self.fmt_masse(tel.masse_totale_lb * KG_PAR_LB)} "
                          f"pour {self.fmt_masse(tel.masse_max_lb * KG_PAR_LB)}).", "alerte")
        return f

    def _user(self, sys, delta):
        if sys in self.ae["usure"]:
            self.ae["usure"][sys] = round(min(100.0, self.ae["usure"][sys] + delta), 6)   # 6 décimales : les petits incréments de chaque tick ne doivent pas être perdus

    def _meca_tick_vol(self, tel, dt):
        """Usure, huile et tirage de pannes, appelé à chaque tick de vol (dt en secondes sim)."""
        if dt <= 0 or dt > 120:
            return []
        av = self.avion()
        ae = self.ae
        h = dt / 3600
        abus = 1.5 if self.c["pilote"]["fatigue"] > 70 else 1.0
        huile_bas = ae["huile_l"] < 0.6 * av["huile_capacite_l"]
        en_vol = not tel.au_sol
        abus_actifs = []   # ce qui use l'avion en ce moment : compté à chaque tick, sans délai, et affiché en vol
        leg = self.c.get("leg")
        if leg is not None:
            leg["abus"] = abus_actifs
        if tel.moteur:
            ae["heures"] += h
            for s in ae["usure"]:
                if s == "freins":
                    continue
                m = self._env_mult(s, tel.lat, tel.lon)
                if s == "moteur" and huile_bas:
                    m *= 2
                if s == "moteur":
                    m *= (self.c.get("leg") or {}).get("usure_charge", 1.0)   # surcharge
                self._user(s, USURE_HEURE[s] * h * m)
            # abus
            rmax = tel.rpm_max_sim or av.get("rpm_max", 99999)
            if tel.rpm > rmax:
                self._user("moteur", 0.5 / 60 * dt * abus)
                abus_actifs.append(f"surrégime : {tel.rpm:.0f} tr/min (max {rmax:.0f})")
            # pression d'admission au-delà du trait rouge (moteurs suralimentés : map_max_inhg dans la fiche avion)
            if tel.map_inhg is not None and av.get("map_max_inhg") and tel.map_inhg > av["map_max_inhg"] + 0.5:
                self._user("moteur", 0.5 / 60 * dt * abus)
                abus_actifs.append(f"pression d'admission {tel.map_inhg:.1f} inHg (max {av['map_max_inhg']})")
            lo, hi = av.get("huile_temp_f", [100, 245])
            if tel.huile_temp_f is not None:
                if tel.huile_temp_f > hi or (en_vol and tel.huile_temp_f < lo):
                    self._user("moteur", 0.2 / 60 * dt * abus)
                    abus_actifs.append(f"température d'huile hors plage ({tel.huile_temp_f:.0f} °F, plage {lo}–{hi})")
                elif en_vol:
                    ae["temps_huile_ok_s"] = ae.get("temps_huile_ok_s", 0) + dt
            if tel.cht_f is not None and tel.cht_f > av.get("cht_max_f", 500):
                self._user("moteur", 0.3 / 60 * dt * abus)
                abus_actifs.append(f"culasses trop chaudes ({tel.cht_f:.0f} °F)")
            # volets sortis hors de l'arc blanc (VFE de la fiche), dès le premier dépassement ; ou survitesse jugée par le sim
            hors_arc = bool(tel.volets_index and en_vol and tel.ias_kt > av.get("vfe_kt", 999))
            if hors_arc or tel.volets_survitesse:
                self._user("commandes", 1.0 / 60 * dt * abus)
                abus_actifs.append(f"volets sortis hors de l'arc blanc ({tel.ias_kt:.0f} kt, max {av.get('vfe_kt', 0):.0f} kt)"
                                   if hors_arc else "volets en survitesse")
            # survitesse (au-delà de la VNE, trait rouge) : efforts sur les gouvernes, usés au rythme d'un surrégime ; sans alerte
            vne = av.get("vne_kt")
            sv = getattr(tel, "survitesse", None)
            if en_vol and (sv or (sv is None and vne and tel.ias_kt > vne)):
                self._user("commandes", 0.5 / 60 * dt * abus)
            # arc jaune (entre Vno et Vne) en air agité (vent fort, ou secousses de plus de 0,3 g) : efforts sur la structure
            # et les gouvernes, moitié moins qu'en survitesse ; sans alerte. Vno : fiche de l'avion (pas de variable du sim).
            vno = av.get("vno_kt")
            agite = (getattr(tel, "vent_kt", None) or 0) >= VENT_AGITE_KT or abs((getattr(tel, "g", None) or 1.0) - 1.0) >= SECOUSSE_G
            if en_vol and vno and tel.ias_kt > vno and not (sv or (sv is None and vne and tel.ias_kt > vne)) and agite:
                self._user("commandes", 0.25 / 60 * dt * abus)
            if tel.temp_c is not None and (tel.temp_c < 0 or tel.temp_c > 32) and en_vol:
                ae["temps_extreme_s"] = ae.get("temps_extreme_s", 0) + dt
            # huile
            conso = av.get("conso_huile_l_h", 0.05) * (1 + max(0.0, ((tel.huile_temp_f or 0) - hi) / 50)) * (1 + ae["usure"].get("moteur", 0) / 100)
            ae["huile_l"] = max(0.0, ae["huile_l"] - conso * h)
        # pannes : tirage continu, équivalent à un tirage toutes les N minutes
        cmds = []
        if en_vol and ae["pannes_leg"] < self.diff["pannes_par_leg"]:
            for s, u in ae["usure"].items():
                if any(p["systeme"] == s for p in ae["pannes"]) or ((leg or {}).get("couve") or {}).get("sys") == s:
                    continue
                p_h = BASE_PANNE_H * self.diff["pannes"] * courbe(u) * self._env_mult(s, tel.lat, tel.lon)
                if s == "moteur" and huile_bas:
                    p_h *= 3
                if random.random() < p_h * h:
                    cmds += self._amorcer_panne(s, tel)   # panne immédiate, ou défaut qui couve (symptômes)
                    break
        if en_vol:
            cmds += self._suivre_symptomes(tel, dt)
        # pannes simulées par l'appli
        for p in ae["pannes"]:
            if p.get("simulee") == "volets" and tel.volets_index is not None:
                if ae.get("volets_bloques") is None:
                    ae["volets_bloques"] = tel.volets_index
                if tel.volets_index != ae["volets_bloques"] and tel.volets_positions:
                    val = int(16383 * ae["volets_bloques"] / max(1, tel.volets_positions - 1))
                    cmds.append(("evenement", "FLAPS_SET", val))
            if p.get("simulee") == "pa" and tel.pa_actif:
                cmds.append(("evenement", "AUTOPILOT_OFF", 0))
        return cmds

    def _declencher_panne(self, sys, tel):
        choix = PANNES.get(sys, [])
        if not choix:
            return []
        modele = random.choice(choix)
        if modele["cle"] == "moteur" and self.avion().get("bimoteur"):
            modele = dict(modele, nom="Panne du moteur gauche")
        p = dict(modele, systeme=sys, depuis=self.horloge_actuelle().isoformat(timespec="seconds"),
                 id=f"{modele['cle']}-{random.randint(1000, 9999)}", leg=self.c["leg"]["numero"] if self.c.get("leg") else None)
        self.ae["pannes"].append(p)
        self.ae["pannes_leg"] += 1
        if self.c.get("leg"):
            self.c["leg"]["panne"] = True
        self._journal(f"PANNE : {p['nom']} ({NOMS_SYSTEMES[sys]}, usure {self.ae['usure'][sys]:.0f} %).", "alerte")
        self._g("stress", 8)   # v0.10 : une panne en vol secoue le pilote
        self._notifier(f"Panne en vol : {p['nom']}. Atterrissage conseillé dès que possible.", "Avion", "alerte")
        self._moral(-4)
        return self._sync_pannes()

    def _sync_pannes(self):
        """Commandes pour aligner les pannes natives du sim sur l'état de la campagne (événements bascule)."""
        cmds = []
        actives = {p["cle"]: p for p in self.ae["pannes"] if p.get("event")}
        appliquees = set(self.ae["sim_appliquees"])
        for cle, p in actives.items():
            if cle not in appliquees:
                cmds.append(("evenement", p["event"], 0))
                self.ae["sim_appliquees"].append(cle)
        for cle in list(appliquees):
            if cle not in actives:
                ev = next((m["event"] for lst in PANNES.values() for m in lst if m["cle"] == cle and m.get("event")), None)
                if ev:
                    cmds.append(("evenement", ev, 0))
                self.ae["sim_appliquees"].remove(cle)
        return cmds

    def _meca_toucher(self, vz, sommaire):
        fc = (self.c.get("leg") or {}).get("usure_charge", 1.0)   # surcharge : train plus sollicité
        if abs(vz) > self.diff["seuil_dur_fpm"]:
            self._user("freins", 3.0 * fc)
            self._user("commandes", 1.0)
        if sommaire:
            self._user("freins", 1.5 * fc)
        self._user("freins", 0.3 * fc)

    # ------------------------------------------------------------ actions au sol
    def _ad_ici(self):
        return self.aerodrome_actuel()

    def inspection(self, complete=False):
        self._exiger("sol")
        ad = self._ad_ici()
        if complete:
            est = self.ae["estimations"]
            if all(est.get(s) and est[s].get("exact") and abs(est[s].get("u_ref", -1) - u) < 0.05 for s, u in self.ae["usure"].items()):  # noqa
                raise self.Erreur("Rien n'a changé depuis la dernière inspection complète : les valeurs affichées sont exactes.")
            if ad is None or not ad.dur:
                raise self.Erreur("Inspection complète impossible : il faut un atelier, sur un aérodrome à piste en dur.")
            cout = self.prix_inspection_complete()
            self._payer_sur_place("Inspection complète", cout, "maintenance")
            self._avancer(3 * 3600)
        else:
            self._avancer(1800)
        for s, u in self.ae["usure"].items():
            if not complete and s not in INSPECTION_VISUELLE:
                continue   # invisible lors du tour de l'avion
            prec = self.ae["estimations"].get(s)
            if prec and abs(prec.get("u_ref", -1) - u) < 0.05 and (prec["exact"] or not complete):
                continue   # rien n'a changé depuis la dernière inspection : même résultat (une valeur exacte reste exacte)
            if complete:
                val = u
            else:   # estimation à ±15 %, mais toujours la même pour un même état d'usure (pas de tirage à chaque fois)
                bruit = random.Random(f"{self.c['id']}|{self.c.get('cellule', 1)}|{s}|{round(u, 1)}").uniform(-15, 15)
                val = max(0, min(100, round((u + bruit) / 10) * 10))
            self.ae["estimations"][s] = {"val": round(val, 1), "exact": complete, "date": self.c["horloge_utc"], "u_ref": round(u, 3)}
        self._mesurer_huile()   # jauge d'huile : mesure exacte, à toute inspection
        self._echantillon_usure(force=True)
        self._journal(f"Inspection {'complète' if complete else 'rapide'} effectuée.")
        self.sauver()

    def prix_inspection_complete(self):
        return round(150 * self.pays_info_ici()["cout_vie"] * self.diff["cout_vie"])

    def devis_reparation(self, panne_id, mode):
        p = next((x for x in self.ae["pannes"] if x["id"] == panne_id), None)
        if p is None:
            raise self.Erreur("Panne introuvable.")
        at = atelier(self._ad_ici())
        if mode == "fortune":
            return {"cout": 0, "heures": 2, "jours": 0, "atelier": at, "possible": self.a_equipement("kit_pieces")}
        if at == "aucun":
            return {"possible": False, "atelier": at}
        mo = self.pays_info_ici()["cout_vie"]
        dispo = 1.0 if at == "complet" else 1.4
        cout = round(BAREME[p["systeme"]] * p["gravite"] * mo * dispo * self.diff["cout_vie"])
        lourde = p["gravite"] >= 3
        jours = (1 if at == "complet" else 3) if lourde else 0
        heures = 0 if lourde else p["gravite"] * (3 if at == "complet" else 8)
        return {"cout": cout, "heures": heures, "jours": jours, "atelier": at, "possible": True}

    def reparer(self, panne_id, mode="atelier"):
        self._exiger("sol")
        d = self.devis_reparation(panne_id, mode)
        if not d["possible"]:
            raise self.Erreur("Réparation impossible ici (pas d'atelier, ni kit de pièces).")
        p = next(x for x in self.ae["pannes"] if x["id"] == panne_id)
        sys = p["systeme"]
        if mode == "fortune":
            self._consommer("kit_pieces")
            self.ae["usure"][sys] = max(self.ae["usure"][sys], 60.0)
            self._journal(f"Réparation de fortune : {p['nom']} (usure laissée haute).")
        else:
            cout = d["cout"]
            couvert = self._assurance_couvre_reparation(sys, cout)
            self._payer_sur_place(f"Réparation {p['nom']} ({d['atelier']})" + (" — assurance" if couvert else ""), cout - couvert, "maintenance")
            if d["jours"]:
                if random.random() < 0.25:
                    sup = random.randint(1, 4)
                    d["jours"] += sup
                    self._notifier(f"Pièce introuvable : maintenance prolongée de {sup} jour(s).", "Événement", "alerte")
                self._ellipse(d["jours"], "maintenance", f"Maintenance lourde : {p['nom']}")
            else:
                self._avancer(d["heures"] * 3600)
            u = self.ae["usure"][sys]   # réparation : l'usure ne remonte jamais
            self.ae["usure"][sys] = min(u, 15.0 if d["atelier"] == "complet" else max(u - 25, 40.0))
            self._journal(f"Réparation en atelier {d['atelier']} : {p['nom']}.")
        self.ae["pannes"].remove(p)
        self._defaut_repare(sys)
        self._contexte("panne")
        self._marquer_dramatique()
        self.sauver()

    def _usure_apres_entretien(self, sys, u, at):
        """Usure après l'entretien : jamais plus haute qu'avant (un système peu usé ne remonte pas au niveau type)."""
        if sys == "moteur":
            return min(u, 5.0)
        return min(u, 15.0 if at == "complet" else max(u - 20, 30.0))

    def seuil_entretien(self, sys, at):
        """En dessous, l'entretien n'apporte rien : refusé (« rien à faire »)."""
        if sys == "moteur":
            return ENTRETIEN["moteur_usure_min"]
        return 20.0 if at == "complet" else 35.0

    def cout_entretien(self, sys, u, at=None):
        """Prix d'un entretien selon l'usure : forfait de main-d'œuvre (30 % du prix de référence) + 70 % au prorata de
        l'usure retirée (85 points = prix plein) ; +25 % au-delà de 70 % d'usure (pièces à changer plutôt qu'à régler)."""
        at = at or atelier(self._ad_ici())
        moteur = sys == "moteur"
        ref = (ENTRETIEN["moteur_part_valeur"] * self.avion()["valeur"]) if moteur else BAREME[sys] * 0.6
        retire = max(0.0, u - self._usure_apres_entretien(sys, u, at))
        forfait = ENTRETIEN["moteur_forfait"] if moteur else ENTRETIEN["forfait"]
        f = forfait + (1 - forfait) * min(1.2, retire / ENTRETIEN["usure_pleine"])
        if u > ENTRETIEN["seuil_majoration"]:
            f *= ENTRETIEN["majoration"]
        return round(ref * f * self.pays_info_ici()["cout_vie"] * self.diff["cout_vie"])

    def devis_entretien(self, sys):
        """Devis affiché avant l'entretien : d'après l'usure connue (inspection), sinon fourchette (le mécanicien
        facture l'usure réellement constatée)."""
        at = atelier(self._ad_ici()) if self.c["phase"] == "sol" else "aucun"
        if at == "aucun" or (sys == "moteur" and at != "complet"):
            return None
        est = self.ae["estimations"].get(sys)
        umin = self.seuil_entretien(sys, at)
        if est:
            if est["val"] < umin and est.get("exact"):
                return {"inutile": True, "seuil": round(umin), "moteur": sys == "moteur"}
            return {"cout": self.cout_entretien(sys, max(est["val"], umin), at), "exact": bool(est.get("exact")), "connu": True}
        return {"min": self.cout_entretien(sys, umin, at), "max": self.cout_entretien(sys, 100, at), "connu": False}

    def remise_en_etat(self, sys):
        self._exiger("sol")
        at = atelier(self._ad_ici())
        if at == "aucun":
            raise self.Erreur("Pas d'atelier ici.")
        if sys == "moteur" and at != "complet":
            raise self.Erreur("La révision moteur exige un atelier complet.")
        u0 = self.ae["usure"][sys]
        if u0 < self.seuil_entretien(sys, at):
            # le mécanicien constate l'état : rien à faire, rien de facturé (l'usure devient connue)
            self.ae["estimations"][sys] = {"val": round(u0, 1), "exact": True, "date": self.c["horloge_utc"], "u_ref": round(u0, 3)}
            self.sauver()
            raise self.Erreur(t("entretien.moteur_inutile" if sys == "moteur" else "entretien.inutile",
                                seuil=round(self.seuil_entretien(sys, at)), usure=round(u0)))
        cout = self.cout_entretien(sys, u0, at)
        if sys == "moteur":
            self._payer_sur_place("Révision moteur", cout, "maintenance")
            self._ellipse(2, "maintenance", "Révision moteur")
            self.ae["usure"]["moteur"] = 5.0
        else:
            self._payer_sur_place(f"Remise en état {NOMS_SYSTEMES[sys]}", cout, "maintenance")
            self._avancer(4 * 3600)
            self.ae["usure"][sys] = self._usure_apres_entretien(sys, u0, at)
        self._defaut_repare(sys)
        # le mécanicien vient de remettre le système en état : son usure est connue exactement
        u = self.ae["usure"][sys]
        self.ae["estimations"][sys] = {"val": round(u, 1), "exact": True, "date": self.c["horloge_utc"], "u_ref": round(u, 3)}
        self._journal(f"Entretien : {NOMS_SYSTEMES[sys]} remis en état (usure {u:.0f} %).")
        self.sauver()

    def faire_huile(self):
        self._exiger("sol")
        av = self.avion()
        manque = round(av["huile_capacite_l"] - self.ae["huile_l"], 2)
        if manque <= 0.05:
            raise self.Erreur("Niveau d'huile déjà plein.")
        prix = self.pays_info_ici().get("prix_huile", 30)
        self._payer_sur_place(f"Huile {self.fmt_huile(manque)}", round(manque * prix, 2), "maintenance")
        self.ae["huile_l"] = av["huile_capacite_l"]
        self._mesurer_huile()
        self.sauver()

    def _mesurer_huile(self):
        """Niveau d'huile relevé (jauge) : affiché jusqu'au relevé suivant ; le niveau réel baisse en arrière-plan."""
        self.ae["huile_mesure"] = {"l": round(self.ae["huile_l"], 2), "date": self.c["horloge_utc"]}

    def huile_affichee(self):
        if not self.ae.get("huile_mesure"):   # avion neuf ou ancienne partie : niveau connu à partir de maintenant
            self._mesurer_huile()
        return self.ae["huile_mesure"]["l"]

    # ------------------------------------------------------------ équipement
    def peut_acheter_equipement(self):
        etapes = self.c["route"]["etapes"]
        a_etape_fixe = self.c["position"]["icao"] == etapes[self.c["etape_suivante"] - 1]["icao"]
        return a_etape_fixe or atelier(self._ad_ici()) == "complet"

    def equipement_modifiable(self):
        """Achat et revente : au sol ou pendant la préparation du leg, tant que le moteur n'est pas lancé."""
        tel = getattr(self, "tel", None)
        return self.c["phase"] in ("sol", "rituel") and not (tel is not None and tel.moteur)

    def _exiger_equipement(self):
        self._exiger("sol", "rituel")
        if not self.equipement_modifiable():
            raise self.Erreur("Moteur en marche : achat et revente d'équipement impossibles.")

    def _chargement_a_revoir(self):
        """Masse embarquée modifiée pendant la préparation : le chargement du sim doit être refait et recontrôlé."""
        rit = self.c.get("rituel")
        if rit:
            rit["chargement_ok"] = False

    def acheter_equipement(self, eid):
        self._exiger_equipement()
        e = self.equipements.get(eid)
        if e is None:
            raise self.Erreur("Équipement inconnu.")
        if e.get("condition") and not self.avion().get(e["condition"]):
            raise self.Erreur("Indisponible pour cet avion : la capacité réelle dans le sim ne changerait pas.")
        if not self.peut_acheter_equipement():
            raise self.Erreur("Achat possible aux étapes fixes ou aux escales équipées (atelier complet).")
        if "consommable" not in e and eid in self.ae["equipement"]:
            raise self.Erreur("Déjà à bord.")
        prix = round(e["prix"] * self.pays_info_ici()["cout_vie"] ** 0.5)
        if self.c["tresorerie"] - prix < self.plafond_decouvert():
            raise self.Erreur("Fonds insuffisants.")
        self._mouvement(f"Achat : {e['nom']}", -prix, "equipement")
        if "consommable" in e:
            self.ae["consommables"][eid] = self.ae["consommables"].get(eid, 0) + e["consommable"]
        else:
            self.ae["equipement"].append(eid)
        self.ae.setdefault("valeurs", {})[eid] = prix
        self._chargement_a_revoir()
        self.sauver()

    def vendre_equipement(self, eid):
        self._exiger_equipement()
        if eid not in self.ae["equipement"]:
            raise self.Erreur("Pas à bord.")
        prix = round(self.ae.get("valeurs", {}).get(eid, self.equipements[eid]["prix"]) * 0.5)
        self.ae["equipement"].remove(eid)
        self._mouvement(f"Revente : {self.equipements[eid]['nom']}", prix, "equipement")
        self._chargement_a_revoir()
        self.sauver()

    # ------------------------------------------------------------ suivi de l'usure en direct
    def _suivi_usure(self):
        """Estimation tenue à jour : valeur de la dernière inspection + usure accumulée depuis (connue de l'appli).
        L'incertitude de l'inspection rapide reste : on ne voit que ce qui a été inspecté."""
        out = {}
        for s, e in self.ae["estimations"].items():
            u = self.ae["usure"].get(s)
            if u is None:
                continue
            delta = max(0.0, u - e.get("u_ref", u))
            out[s] = {"val": round(min(100.0, e["val"] + delta), 1), "exact": e["exact"], "depuis": round(delta, 2)}
        return out

    def _echantillon_usure(self, force=False):
        """Vitesse d'usure (% par heure de vol) de chaque système, toutes les 10 s de temps sim en vol : le graphique montre
        ce qui s'use en ce moment (volets en survitesse, surrégime…), pas l'état d'usure. force : nouvelle référence seulement."""
        t = self.horloge_actuelle()
        u = {k: v for k, v in self.ae["usure"].items()}
        prec = self.c.get("usure_prec")
        if force or not prec:
            self.c["usure_prec"] = {"t": t.isoformat(timespec="seconds"), "u": u}
            return
        dt = (t - datetime.fromisoformat(prec["t"])).total_seconds()
        if 0 <= dt < 10:
            return
        self.c["usure_prec"] = {"t": t.isoformat(timespec="seconds"), "u": u}
        if dt < 0 or dt > 120 or self.c.get("phase") != "vol":
            return   # temps sauté (nuit, entretien, nouveau leg) : nouvelle référence, pas de point
        h = self.c.setdefault("usure_taux", [])
        v = {k: round(max(0.0, (u[k] - prec["u"].get(k, u[k])) * 3600 / dt), 2) for k in u}
        h.append({"t": t.isoformat(timespec="seconds"), "v": v})
        self.c["usure_taux"] = h[-360:]   # environ la dernière heure de vol

    def vue_mecanique(self):
        ae = self.ae
        av = self.avion()
        return {
            "systemes": [{"id": s, "nom": NOMS_SYSTEMES[s], "defaut": s in ae.get("defauts", []), "estimation": ae["estimations"].get(s),
                          "panne": next((p for p in ae["pannes"] if p["systeme"] == s), None), "devis": self.devis_entretien(s)} for s in ae["usure"]],
            # affichage : derniers relevés (inspection), pas l'état réel suivi en arrière-plan
            "huile_l": round(self.huile_affichee(), 2), "huile_capacite_l": av["huile_capacite_l"],
            "huile_bas": self.huile_affichee() < 0.6 * av["huile_capacite_l"], "huile_date": (ae.get("huile_mesure") or {}).get("date"),
            "pannes": [dict(p, devis_atelier=self._devis_safe(p["id"], "atelier"), devis_fortune=self._devis_safe(p["id"], "fortune")) for p in ae["pannes"]],
            "atelier": atelier(self._ad_ici()) if self.c["phase"] == "sol" else None,
            "equipement": ae["equipement"], "consommables": ae["consommables"],
            "jerricans": dict(ae.get("jerricans") or {"n": 0, "litres": 0.0}, masse_kg=self.masse_jerricans_kg()),
            "catalogue": self.equipements, "achat_possible": self.equipement_modifiable() and self.peut_acheter_equipement(),
            "equipement_modifiable": self.equipement_modifiable(),
            "heures": round(ae["heures"], 1), "usure_taux": self.c.get("usure_taux", [])[-360:],
            "inspection_complete": {"possible": self.c["phase"] == "sol" and bool(self._ad_ici() and self._ad_ici().dur),
                                    "prix": self.prix_inspection_complete()},
            "chargement": dict(self.chargement_attendu(), unite=self.unite_masse(), masse_pilote_kg=self.masse_pilote_kg()),
        }

    def _devis_safe(self, pid, mode):
        try:
            return self.devis_reparation(pid, mode)
        except Exception:
            return None
