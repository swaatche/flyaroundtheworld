"""§5.4 difficultés financières · §10 assurance · §11 permis · §3.4 retard et replanification."""
import math
import random
from datetime import date, timedelta

from ..config import GEOGRAPHIE

JOURS_AVANT_FAILLITE = 3   # jours de campagne sous le plafond du découvert avant de pouvoir déclarer faillite

REVENUS = ("sponsor", "partenaires", "marques", "objectifs", "comite", "public", "records", "sauvetage")
FORMALITES = {"aucune": "Aucune", "simple": "Déclaration", "permis": "Permis", "permis_long": "Permis long"}
DEDOUANEMENT = {"eur": 180, "preavis_h": 2}   # dédouanement sur demande : surtaxe (× coût de la vie), prévenir 2 h avant l'arrivée
MARGE_PERMIS_J = 5         # un permis est affiché dès que l'entrée dans le pays est à moins de « délai réel + 5 jours »


class BureauMixin:
    @property
    def bu(self):
        return self.c["bureau"]

    def _bureau_neuf(self):
        return {"prets": [], "assurance": {"avion": False, "sante": False}, "permis": {}, "sauvetage": None,
                "offre_sauvetage": None, "sauvetage_utilise": False, "jours_sous_plafond": 0, "replanifications": 0,
                "exclusion_assurance": False}

    # ------------------------------------------------------------ trésorerie
    def plafond_decouvert(self):
        return -1.5 * self.c.get("crs_ref", 1000)

    def capacite_pret(self):
        restant = sum(p["restant"] for p in self.bu["prets"])
        maxi = (2 if self.pil["moral"] < 30 else 3) * self.c["crs_ref"]
        return max(0, round(maxi - restant))

    def demander_pret(self, montant):
        self._exiger()
        montant = round(float(montant))
        if montant <= 0 or montant > self.capacite_pret():
            raise self.Erreur(f"Montant possible : jusqu'à {self.capacite_pret()} €.")
        self.bu["prets"].append({"montant": montant, "restant": round(montant * 1.10), "date": self.c["horloge_utc"]})
        self.c["tresorerie"] = round(self.c["tresorerie"] + montant, 2)
        self.c["comptes"].append({"horloge": self.c["horloge_utc"], "libelle": "Prêt bancaire (10 %)", "montant": montant, "categorie": "pret"})
        self._journal(f"Prêt de {montant} € accordé, remboursé sur les primes futures (30 % de chaque versement).")
        self.sauver()

    def _retenue_pret(self, montant):
        """Prélève 30 % d'un revenu pour rembourser les prêts. Retourne la retenue."""
        reste = 0.3 * montant
        retenu = 0.0
        for p in self.bu["prets"]:
            if reste <= 0:
                break
            x = min(p["restant"], reste)
            p["restant"] = round(p["restant"] - x, 2)
            reste -= x
            retenu += x
        self.bu["prets"] = [p for p in self.bu["prets"] if p["restant"] > 0.5]
        return round(retenu, 2)

    def accepter_sauvetage(self):
        self._exiger()
        o = self.bu.get("offre_sauvetage")
        if not o:
            raise self.Erreur("Aucune offre de sauvetage.")
        self.bu["sauvetage"] = dict(o, segments_restants=o["duree"], violations=0)
        self.bu["offre_sauvetage"] = None
        self.bu["sauvetage_utilise"] = True
        self.c["tresorerie"] = round(self.c["tresorerie"] + o["montant"], 2)
        self.c["comptes"].append({"horloge": self.c["horloge_utc"], "libelle": f"Sponsor de sauvetage {o['nom']}", "montant": o["montant"], "categorie": "sauvetage"})
        self._jauge("serieux", -3)
        self._journal(f"Sauvetage par {o['nom']} : +{o['montant']} €. Clauses dures pendant {o['duree']} segments.", "alerte")
        self.sauver()

    def refuser_sauvetage(self):
        self.bu["offre_sauvetage"] = None
        self.bu["sauvetage_utilise"] = True
        self.sauver()

    def _finances_jour(self):
        c = self.c
        if c["tresorerie"] < 0:
            interets = round(-c["tresorerie"] * 0.001, 2)
            if interets >= 0.5:
                self._mouvement("Intérêts du découvert", -interets, "finances")
        a = self.bu["assurance"]
        if a.get("avion"):
            self._mouvement("Assurance avion (jour)", -self.prime_assurance("avion"), "assurance")
        if a.get("sante"):
            self._mouvement("Assurance santé (jour)", -self.prime_assurance("sante"), "assurance")
        # sauvetage proposé
        if (c["tresorerie"] < -1.0 * c["crs_ref"] and not self.bu["sauvetage_utilise"] and not self.bu["offre_sauvetage"]):
            d = self.sp_data["sauvetage"]
            self.bu["offre_sauvetage"] = {"nom": random.choice(d["marques"]), "montant": round(d["montant_crs"] * c["crs_ref"], -1),
                                         "penalite": round(d["penalite_crs"] * c["crs_ref"], -1), "duree": d["duree_segments"],
                                         "clauses": ["Chaque étape fixe avec au plus 1 jour de retard.", "Aucun atterrissage au-delà de 250 fpm."]}
            self._notifier("Un sponsor de sauvetage fait une offre (onglet Bureau).", "Bureau", "alerte")
        # faillite : jamais automatique, c'est le joueur qui la déclare (onglet Bureau) une fois le seuil atteint
        if c["tresorerie"] < self.plafond_decouvert():
            self.bu["jours_sous_plafond"] += 1
            j = self.bu["jours_sous_plafond"]
            if j == JOURS_AVANT_FAILLITE:
                self._notifier(f"Trésorerie sous le plafond du découvert depuis {j} jours : la faillite peut être déclarée (onglet Bureau). "
                               "Prêt, sauvetage ou vente d'équipement restent possibles.", "Bureau", "alerte")
            elif j < JOURS_AVANT_FAILLITE:
                self._notifier(f"Trésorerie sous le plafond du découvert ({self.plafond_decouvert():.0f} €) depuis {j} jour(s). "
                               "Prêt, sauvetage ou vente d'équipement.", "Bureau", "alerte")
        else:
            self.bu["jours_sous_plafond"] = 0

    def faillite_possible(self):
        """Seuil : trésorerie sous le plafond du découvert (−1,5 CRS) depuis JOURS_AVANT_FAILLITE jours de campagne."""
        return bool(self.active and self.c["tresorerie"] < self.plafond_decouvert() and self.bu["jours_sous_plafond"] >= JOURS_AVANT_FAILLITE)

    def declarer_faillite(self):
        if not self.faillite_possible():
            raise self.Erreur(f"Faillite possible seulement après {JOURS_AVANT_FAILLITE} jours sous le plafond du découvert.")
        self._terminer("faillite", "Faillite déclarée (trésorerie sous le plafond du découvert)")
        self.sauver()

    # ------------------------------------------------------------ assurance
    def prime_assurance(self, type_):
        c = self.c
        acc = c["stats"]["accidents"]
        mult = self.diff["assurance"] * (1.5 - c["jauges"]["serieux"] / 100) * (1 + 0.5 * acc)
        if type_ == "avion":
            return round(self.avion()["valeur"] * 0.0005 * mult, 2)
        return round(5 * self.pays_info_ici()["cout_vie"] * mult, 2)

    def regler_assurance(self, type_, actif):
        self._exiger("sol")
        etapes = self.c["route"]["etapes"]
        if self.c["position"]["icao"] != etapes[self.c["etape_suivante"] - 1]["icao"]:
            raise self.Erreur("Souscription et résiliation aux étapes fixes uniquement.")
        self.bu["assurance"][type_] = bool(actif)
        self._journal(f"Assurance {type_} {'souscrite' if actif else 'résiliée'}.")
        self.sauver()

    def _assurance_couvre_reparation(self, sys, cout):
        if not self.bu["assurance"].get("avion") or self.bu.get("exclusion_assurance"):
            return 0
        est = self.c["avion_etat"]["estimations"].get(sys)
        if est and est["val"] >= 80:
            self._journal("Assurance : exclusion (usure signalée par inspection et non traitée).", "alerte")
            return 0
        return max(0, cout - 300)

    # ------------------------------------------------------------ permis
    def formalite(self, code):
        return self.cat.pays_info(code).get("formalite", {"type": "permis", "cout": 200, "delai_j": 5, "refus": 0.04})

    def etat_permis(self, code):
        f = self.formalite(code)
        if f["type"] == "aucune":
            return "inutile"
        p = self.bu["permis"].get(code)
        return p["etat"] if p else "absent"

    def demander_permis(self, code, urgent=False):
        self._exiger("sol")
        f = self.formalite(code)
        if f["type"] == "aucune":
            raise self.Erreur("Aucune formalité pour ce pays.")
        if self.etat_permis(code) in ("obtenu", "demande"):
            raise self.Erreur("Déjà obtenu ou en cours.")
        cout = f["cout"] * (3 if urgent else 1)
        delai = self.delai_effectif(code, urgent)
        # jours entiers : l'urgence arrondit à l'inférieur (déclaration d'1 jour en urgent = obtenue sur-le-champ),
        # sinon arrondi au plus proche (0,5 → 1)
        jours = max(0, int(delai) if urgent else int(delai + 0.5))
        obtention = (self.heure_locale().date() + timedelta(days=jours)).isoformat()
        self._mouvement(f"Permis {self.cat.pays_info(code).get('nom', code)}" + (" (urgent)" if urgent else ""), -cout, "permis")
        self.bu["permis"][code] = {"etat": "demande", "date_demande": self.heure_locale().date().isoformat(), "date_obtention": obtention,
                                   "urgent": urgent, "type": f["type"]}
        if jours == 0:
            self._permis_echeance(code)   # résultat immédiat (obtenu ou refusé)
        self._journal(f"Demande de permis pour {self.cat.pays_info(code).get('nom', code)} : obtention prévue le {obtention[8:10]}/{obtention[5:7]}.")
        self.sauver()

    def _pays_etapes_restantes(self):
        return {e["pays"] for e in self.c["route"]["etapes"][self.c["etape_suivante"]:]}

    def _pays_inevitables(self):
        """Pays impossibles à éviter : ceux des étapes fixes restantes, ceux de l'itinéraire engagé (engagement définitif),
        et, avant le choix, ceux que traversent toutes les options du segment."""
        codes = self._pays_etapes_restantes()
        seg = self.c.get("segment")
        if seg:
            opt = self.option_choisie()
            if opt:
                codes |= {e["pays"] for e in opt["etapes"]}
            elif seg.get("options"):
                codes |= set.intersection(*[{e["pays"] for e in o["etapes"]} for o in seg["options"]])
        return codes

    def _pays_inevitable(self, code):
        return code in self._pays_inevitables()

    def _permis_echeance(self, code):
        p = self.bu["permis"][code]
        f = self.formalite(code)
        refus = f.get("refus", 0) * (1.5 if self.c["jauges"]["serieux"] < 30 else 1)
        inevitable = self._pays_inevitable(code)
        if random.random() < refus and inevitable and not p.get("complement"):
            # pays impossible à éviter (étape fixe, itinéraire engagé, ou tous les itinéraires du segment y passent) : pas de refus sec, un complément de dossier qui rallonge le délai
            jours = max(2, round(f["delai_j"] / 2))
            p["complement"] = True
            p["date_obtention"] = (self.heure_locale().date() + timedelta(days=jours)).isoformat()
            self._notifier(f"Permis {self.cat.pays_info(code).get('nom', code)} : dossier incomplet, complément demandé. "
                           f"Nouvelle date d'obtention le {p['date_obtention'][8:10]}/{p['date_obtention'][5:7]}.", "Bureau", "alerte")
            return
        if random.random() < refus and not inevitable:
            p["etat"] = "refuse"
            self._notifier(f"Permis refusé pour {self.cat.pays_info(code).get('nom', code)}. Redemander, ou choisir un itinéraire qui évite le pays.", "Bureau", "alerte")
        else:
            p["etat"] = "obtenu"
            self._notifier(f"Permis obtenu : {self.cat.pays_info(code).get('nom', code)}.", "Bureau", "succes")

    def _permis_jour(self, d):
        for code, p in self.bu["permis"].items():
            if p["etat"] == "demande" and p["date_obtention"] <= d.isoformat():
                self._permis_echeance(code)

    def attendre_permis(self, code):
        self._exiger("sol")
        p = self.bu["permis"].get(code)
        if not p or p["etat"] != "demande":
            raise self.Erreur("Aucune demande en cours pour ce pays.")
        jours = (date.fromisoformat(p["date_obtention"]) - self.heure_locale().date()).days
        if jours > 0:
            self._ellipse(jours, "permis", f"Attente du permis {self.cat.pays_info(code).get('nom', code)}")
        self.sauver()

    def delai_effectif(self, code, urgent=False):
        f = self.formalite(code)
        return f["delai_j"] / (2 if urgent else 1) * (1.5 if self.c["jauges"]["serieux"] < 30 else 1)

    def pays_requis(self):
        """Formalités à prévoir : pays de l'itinéraire (engagé ou proposé) et des étapes fixes dont l'arrivée projetée tombe
        avant « aujourd'hui + délai réel + marge ». Chaque pays porte sa date d'entrée prévue et l'échéance de la demande."""
        auj = self.heure_locale().date()
        entree = {}                                                        # pays → date d'entrée projetée (la plus proche)
        opt = self.option_choisie()
        seg = self.c.get("segment")
        proche = (auj + timedelta(days=1)).isoformat()
        ad = self.aerodrome_actuel()
        pays_ici = ad.pays if ad else None
        if opt:
            # itinéraire engagé : seulement les escales encore à faire ; le pays où l'on se trouve déjà ne compte pas
            # tant qu'on n'en est pas sorti (un pays quitté puis retrouvé plus loin compte de nouveau)
            suivi = seg["suivi"]
            faites = set(suivi.get("visites", [])) | set(suivi.get("sautees", []))
            pos = self.c["position"]["icao"]
            ks = [k for k, e in enumerate(opt["etapes"]) if e["icao"] == pos]
            restantes = opt["etapes"][ks[-1] + 1:] if ks else [e for e in opt["etapes"] if e["icao"] not in faites]
            encore_ici = True
            for e in restantes:
                if encore_ici and e["pays"] == pays_ici:
                    continue
                encore_ici = False
                entree.setdefault(e["pays"], proche)
        else:
            for e in [x for o in (seg or {}).get("options", []) for x in o["etapes"]]:
                if e["pays"] != pays_ici:
                    entree.setdefault(e["pays"], proche)
        proj = {p["index"]: p["date"] for p in self.projection()} if self.active else {}
        for e in self.c["route"]["etapes"][self.c["etape_suivante"]:]:
            if e["pays"] == pays_ici and e["pays"] not in entree:
                continue                                                   # étape fixe dans le pays où l'on est déjà
            d = max(proj.get(e["index"]) or self.c["planning"][e["index"]]["date"], auj.isoformat())
            if e["pays"] not in entree or d < entree[e["pays"]]:
                entree[e["pays"]] = d
        out = []
        for code, d in sorted(entree.items(), key=lambda x: x[1]):
            if code == "??":
                continue
            f = self.formalite(code)
            delai = self.delai_effectif(code)
            jours = (date.fromisoformat(d) - auj).days
            if jours > delai + MARGE_PERMIS_J and code not in {x["pays"] for x in (restantes if opt else [])}:
                continue                                                   # trop loin : sera affiché à temps
            etat = self.etat_permis(code)
            echeance = (date.fromisoformat(d) - timedelta(days=math.ceil(delai))).isoformat()
            reste = (date.fromisoformat(echeance) - auj).days
            urgence = None
            if etat in ("absent", "refuse"):
                urgence = "tard" if reste < 0 else "bientot" if reste <= 2 else "ok"
            out.append({"code": code, "nom": self.cat.pays_info(code).get("nom", code), "type": f["type"], "type_nom": FORMALITES[f["type"]],
                        "cout": f["cout"], "delai_j": f["delai_j"], "delai_reel_j": round(delai, 1), "etat": etat, "detail": self.bu["permis"].get(code),
                        "entree": d, "echeance": echeance, "urgence": urgence})
        return out

    # ------------------------------------------------------------ retard et replanification
    def replanifier(self):
        self._exiger("sol")
        c = self.c
        etapes = c["route"]["etapes"]
        if c["position"]["icao"] != etapes[c["etape_suivante"] - 1]["icao"]:
            raise self.Erreur("Replanification possible uniquement à une étape fixe.")
        if self.bu["replanifications"] >= 3:
            raise self.Erreur("Plus de replanification possible (3 par tour).")
        retard = self.retard_actuel()
        if retard <= 0:
            raise self.Erreur("Pas de retard à absorber.")
        n = self.bu["replanifications"] + 1
        i = c["etape_suivante"]
        for pl in c["planning"][i:]:
            pl["date"] = (date.fromisoformat(pl["date"]) + timedelta(days=retard)).isoformat()
        self.bu["replanifications"] = n
        self._jauge("serieux", -5 * n)
        perte = int(c["social"]["followers"] * 0.02 * n)
        c["social"]["followers"] -= perte
        sp = c["sponsor"]
        if sp and sp["actif"]:
            avant = sp.get("prime_finale", 0)
            self._ajuster_jalons(1 - 0.10 * n)
            self._journal(f"Avenant avec {sp['nom']} : primes de jalon à venir −{10 * n} % (−{avant - sp['prime_finale']} €).", "alerte")
        self._journal(f"Nouveau planning annoncé (+{retard} j). Sérieux −{5 * n}, −{perte} followers.", "alerte")
        self.sauver()

    # ------------------------------------------------------------ §5.1 renégociation du sponsor principal
    def etat_renegociation(self):
        """Une seule fois, à mi-parcours ou au-delà, à une étape fixe, si la notoriété a beaucoup monté (§5.1, §9.3)."""
        c = self.c
        sp = c.get("sponsor")
        if not sp or not sp.get("actif"):
            return None
        total = len(c["route"]["etapes"]) - 1
        faites = c["etape_suivante"] - 1
        if sp.get("notoriete_signature") is None:   # sponsor de départ / ancienne sauvegarde : référence = maintenant
            sp["notoriete_signature"] = c["jauges"]["notoriete"]
        gain_not = c["jauges"]["notoriete"] - sp["notoriete_signature"]
        hausse = round(min(0.4, max(0.0, gain_not) / 50), 2)
        conditions = [
            ("Pas encore renégocié", not sp.get("renegocie")),
            (f"Mi-parcours atteint ({faites}/{(total + 1) // 2} étapes)", faites >= (total + 1) // 2),
            (f"Notoriété +20 depuis la signature (+{gain_not:.0f})", gain_not >= 20),
            ("Moral ≥ 30", self.pil["moral"] >= 30),
            ("À une étape fixe, au sol", c["phase"] == "sol" and self.a_etape_fixe()),
        ]
        refus = round(max(0.0, min(0.6, (60 - c["jauges"]["serieux"]) / 100)), 2)
        return {"possible": all(ok for _, ok in conditions), "conditions": [{"libelle": l, "ok": ok} for l, ok in conditions],
                "hausse": hausse, "risque_refus": refus}

    def renegocier(self):
        self._exiger("sol")
        e = self.etat_renegociation()
        if not e or not e["possible"]:
            raise self.Erreur("Renégociation impossible pour l'instant.")
        sp = self.c["sponsor"]
        sp["renegocie"] = True
        if random.random() < e["risque_refus"]:
            self._moral(-3)
            self._notifier(f"{sp['nom']} refuse de revoir le contrat (sérieux jugé insuffisant).", sp["nom"], "alerte")
            self._courrier_renegociation(False)
        else:
            h = e["hausse"]
            sp["versement"] = int(round(sp["versement"] * (1 + h), -1))
            self._ajuster_jalons(1 + h)
            self._moral(4)
            self._notifier(f"Contrat revu avec {sp['nom']} : versements et primes de jalon +{round(h * 100)} %.", sp["nom"], "succes")
            self._courrier_renegociation(True, h)
        self.sauver()

    def _effets_retard(self, retard_brut, seg):
        """§3.4 : effets du retard à l'arrivée d'une étape fixe. Retourne (facteur versement, facteur likes résumé)."""
        subi = seg.get("retard_subi_j", 0) if seg else 0
        visible = seg and seg["suivi"].get("posts", []) and subi > 0
        retard = max(0, retard_brut - (subi if visible else subi * 0.5))
        s = self.c["social"]
        if retard <= 1:
            return 1.0, 1.0, retard
        if retard <= 3:
            self._jauge("serieux", -2)
            self._notifier(f"Le sponsor s'impatiente : {retard:.0f} jours de retard.", "Sponsor", "alerte")
            return 1.0, 0.8, retard
        if retard <= 7:
            perte = int(s["followers"] * 0.03)
            s["followers"] -= perte
            self._jauge("serieux", -3)
            self._notifier(f"Retard de {retard:.0f} jours : versement réduit, −{perte} followers.", "Sponsor", "alerte")
            return 0.75, 0.6, retard
        perte = int(s["followers"] * 0.06)
        s["followers"] -= perte
        self._jauge("serieux", -5)
        if self.c["sponsor"] and self.c["sponsor"]["actif"]:
            self.c["sponsor"]["violations_total"] += 1
        self._notifier(f"« On n'y croit plus » : {retard:.0f} jours de retard. Versement suspendu, −{perte} followers.", "Sponsor", "alerte")
        return 0.0, 0.4, retard

    # ------------------------------------------------------------ dédouanement sur demande
    def _prix_dedouanement(self, ad):
        return round(DEDOUANEMENT["eur"] * self.cat.pays_info(ad.pays).get("cout_vie", 1.0))

    def dedouanements(self):
        """Terrains sans douane où un dédouanement sur demande a du sens : escales encore à faire de l'itinéraire engagé,
        hors du pays actuel et hors étapes fixes (toujours régulières), plus ceux déjà demandés."""
        c = self.c
        demandes = self.bu.setdefault("dedouanements", {})
        fixes = {e["icao"] for e in c["route"]["etapes"]}
        ad_ici = self.aerodrome_actuel()
        pays_ici = ad_ici.pays if ad_ici else None
        cands = []
        opt = self.option_choisie()
        if opt:
            seg = c["segment"]
            ks = [k for k, e in enumerate(opt["etapes"]) if e["icao"] == c["position"]["icao"]]
            faites = set(seg["suivi"].get("visites", []))
            for e in (opt["etapes"][ks[-1] + 1:] if ks else [x for x in opt["etapes"] if x["icao"] not in faites]):
                if e["icao"] not in fixes and not e.get("douane") and e["pays"] != pays_ici:
                    cands.append(e["icao"])
        maintenant = self.horloge_actuelle().isoformat(timespec="seconds")
        out = []
        for icao in dict.fromkeys(cands + list(demandes)):
            ad = self.cat.aerodromes.get(icao)
            if ad is None:
                continue
            d = demandes.get(icao)
            if d and d.get("utilise"):
                continue
            out.append({"icao": icao, "nom": ad.nom, "pays": self.cat.pays_info(ad.pays).get("nom", ad.pays), "prix": self._prix_dedouanement(ad),
                        "amende": round(GEOGRAPHIE["amende_douane_eur"] * self.cat.pays_info(ad.pays).get("cout_vie", 1.0)),
                        "demande": d, "actif": bool(d and d["actif_le"] <= maintenant),
                        "actif_local": self._heure_locale_txt(d["actif_le"], ad) if d else None})
        return out

    def _heure_locale_txt(self, iso_utc, ad):
        from datetime import datetime
        loc = self.heure_locale(datetime.fromisoformat(iso_utc), ad.lon)
        return loc.strftime("%d/%m %H:%M")

    def demander_dedouanement(self, icao):
        """Dédouanement sur demande à un terrain sans douane : prévenir 2 h avant l'arrivée (au sol ou en vol, par radio),
        surtaxe payée tout de suite. Valable pour une entrée dans le pays par ce terrain, à partir de l'heure d'activation."""
        self._exiger("sol", "rituel", "vol")
        icao = (icao or "").strip().upper()
        ad = self.cat.aerodromes.get(icao)
        if ad is None:
            raise self.Erreur(f"Terrain {icao} inconnu.")
        if ad.douane:
            raise self.Erreur(f"{icao} est déjà un aéroport douanier.")
        if icao in {e["icao"] for e in self.c["route"]["etapes"]}:
            raise self.Erreur(f"{icao} est une étape fixe : l'entrée y est toujours régulière.")
        demandes = self.bu.setdefault("dedouanements", {})
        if icao in demandes and not demandes[icao].get("utilise"):
            raise self.Erreur(f"Dédouanement déjà demandé à {icao}.")
        prix = self._prix_dedouanement(ad)
        if self.c["tresorerie"] - prix < self.plafond_decouvert():
            raise self.Erreur("Fonds insuffisants pour la surtaxe de dédouanement.")
        actif = (self.horloge_actuelle() + timedelta(hours=DEDOUANEMENT["preavis_h"])).isoformat(timespec="seconds")
        self._mouvement(f"Dédouanement sur demande à {icao} (surtaxe)", -prix, "taxes")
        demandes[icao] = {"date_demande": self.horloge_actuelle().isoformat(timespec="seconds"), "actif_le": actif, "prix": prix, "utilise": False}
        self._journal(f"Dédouanement sur demande à {icao} ({ad.nom}) : autorités douanières prévenues, entrée autorisée par ce terrain à partir de {self._heure_locale_txt(actif, ad)} (heure locale).", "succes")
        self.sauver()

    def vue_bureau(self):
        c = self.c
        return {"plafond": round(self.plafond_decouvert()), "capacite_pret": self.capacite_pret(), "prets": self.bu["prets"],
                "assurance": self.bu["assurance"], "primes": {"avion": self.prime_assurance("avion"), "sante": self.prime_assurance("sante")},
                "sauvetage": self.bu["sauvetage"], "offre_sauvetage": self.bu["offre_sauvetage"], "jours_sous_plafond": self.bu["jours_sous_plafond"],
                "jours_avant_faillite": JOURS_AVANT_FAILLITE, "faillite_possible": self.faillite_possible(),
                "replanifications": self.bu["replanifications"], "permis": self.pays_requis(), "dedouanements": self.dedouanements(),
                "dedouanement_preavis_h": DEDOUANEMENT["preavis_h"],
                "a_etape_fixe": c["position"]["icao"] == c["route"]["etapes"][min(c["etape_suivante"], len(c["route"]["etapes"])) - 1]["icao"]}
