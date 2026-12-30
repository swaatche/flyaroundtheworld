"""§13 Événements aléatoires."""
import random
from datetime import date, timedelta

from ..config import TEMPS


# Rendez-vous datés sur les escales et étapes de l'itinéraire engagé : être posé au bon endroit le bon jour.
TYPES_RDV = {
    "fans": {"icone": "🎉", "nom": "Fans", "titres": ["Rassemblement de fans", "Accueil du fan-club local", "Rencontre avec des passionnés d'aviation"]},
    "presse": {"icone": "🎤", "nom": "Presse", "titres": ["Interview pour la presse locale", "Reportage d'une télévision régionale", "Conférence de presse"]},
    "sponsor": {"icone": "🤝", "nom": "Sponsor", "titres": ["Soirée partenaires de {sp}", "Rencontre clients avec {sp}", "Séance photo pour {sp}"]},
}
P_RDV_ESCALE, P_RDV_ETAPE, MAX_RDV_SEGMENT = 0.15, 0.45, 2
DUREE_RDV_H = {"sponsor": 3.0, "presse": 2.0, "fans": 1.0}   # temps passé sur place (± 25 %, au quart d'heure)


class EvenementsMixin:
    # ------------------------------------------------------------ rendez-vous datés (fans, presse, sponsor)
    def _generer_rendezvous(self, seg, opt):
        """Itinéraire engagé : ses rendez-vous (les mêmes que ceux annoncés au choix) sont enregistrés et notifiés."""
        c = self.c
        rdvs = c.setdefault("rendezvous", [])
        for r in self._tirer_rendezvous(seg, opt):
            rdvs.append(r)
            d = r["date"]
            self._notifier(f"{r['icone']} Rendez-vous le {d[8:10]}/{d[5:7]} à {r['icao']} : {r['titre']}. "
                           f"Être posé sur place ce jour-là (≈ {DUREE_RDV_H[r['type']]:.0f} h sur place) ; le rater (escale sautée, retard) sera mal vécu.",
                           TYPES_RDV[r["type"]]["nom"], "evenement")
        c["rendezvous"] = rdvs[-60:]

    def rdv_options(self):
        """Avant le choix : rendez-vous prévus sur chaque itinéraire proposé (tirage déterministe, identique à l'engagement)."""
        seg = self.c.get("segment")
        if not seg or seg.get("choix"):
            return {}
        return {o["id"]: self._tirer_rendezvous(seg, o) for o in seg.get("options", [])}

    def _tirer_rendezvous(self, seg, opt):
        c = self.c
        rng = random.Random(f"{c['id']}|rdv|{seg['index']}|{opt['id']}")
        loc = self.heure_locale()
        base = loc.date() + timedelta(days=1 if loc.hour >= TEMPS["heure_limite_depart"] else 0)
        n, jours = max(1, len(opt["etapes"])), max(1, int(opt.get("jours") or 1))
        plan = {p["index"]: p["date"] for p in c.get("planning", [])}
        sp = c.get("sponsor") if (c.get("sponsor") or {}).get("actif") else None
        out = []
        choisis = []
        for k, e in enumerate(opt["etapes"], 1):
            fixe = e["icao"] == seg["vers"]
            if rng.random() < (P_RDV_ETAPE if fixe else P_RDV_ESCALE):
                ad_e = self.cat.aerodromes.get(e["icao"])
                if not fixe and ad_e is not None and not (ad_e.dur and self.logement_disponible(ad_e)):
                    continue   # fans, presse ou soirée partenaires : pas sur une piste isolée
                prevu = (base + timedelta(days=int((k - 1) * jours / n))).isoformat()   # arrivée estimée à cette escale
                d = max(plan.get(seg["index"]) or prevu, prevu) if fixe else prevu   # en retard : jamais de date déjà passée
                if not self._rdv_atteignable(opt, k, d):
                    continue
                choisis.append((e, d, fixe))
        for e, d, fixe in choisis[-MAX_RDV_SEGMENT:]:
            types = ["fans", "presse"] + (["sponsor", "sponsor"] if sp else [])
            t = rng.choice(types)
            titre = rng.choice(TYPES_RDV[t]["titres"]).format(sp=sp["nom"] if sp else "")
            out.append({"id": f"rdv-{seg['index']}-{e['icao']}", "type": t, "icone": TYPES_RDV[t]["icone"], "titre": titre,
                        "icao": e["icao"], "lieu": e["nom"], "date": d, "segment": seg["index"], "etape_fixe": fixe, "statut": "prevu"})
        return out

    def _rdv_atteignable(self, opt, k, d):
        """Pas de rendez-vous derrière une frontière dont le permis ne sera pas obtenu à temps."""
        for e in opt["etapes"][:k]:
            ad = self.cat.aerodromes.get(e["icao"])
            if ad is None:
                continue
            etat = self.etat_permis(ad.pays)
            if etat in ("inutile", "obtenu"):
                continue
            p = self.bu["permis"].get(ad.pays)
            if etat != "demande" or not p or p["date_obtention"] > d:
                return False
        return True

    def _rdv_prevus(self, icao=None):
        return [r for r in self.c.get("rendezvous", []) if r["statut"] == "prevu" and (icao is None or r["icao"] == icao)]

    def _rdv_presence(self, icao, jour_iso):
        """Le pilote est posé à icao le jour jour_iso : rendez-vous honorés. Retourne le temps qu'ils prennent (h),
        que l'appelant fait passer une fois l'arrivée traitée (l'heure d'arrivée compte pour le planning)."""
        heures = 0.0
        for r in self._rdv_prevus(icao):
            if r["date"] == jour_iso:
                h = round(DUREE_RDV_H.get(r["type"], 1.0) * random.uniform(0.75, 1.25) * 4) / 4
                r["duree_h"] = h
                heures += h
                self._rdv_resultat(r, True)
        return heures

    def _rdv_temps_passe(self, heures, icao):
        if heures <= 0 or not self.active:
            return
        self._avancer(heures * 3600)
        self._g("fatigue", 1.5 * heures)   # mondanités : on ne se repose pas
        hh, mm = int(heures), round((heures % 1) * 60)
        self._journal(f"Rendez-vous à {icao} : {hh} h{mm:02d} passées sur place.", "info")

    def _rdv_verifier_jour(self, d):
        """Nouveau jour : présent sur place le jour J → honoré ; jour J passé → manqué."""
        jour = d.isoformat()
        pos = (self.c.get("position") or {}).get("icao")
        for r in self._rdv_prevus():
            if r["date"] == jour and r["icao"] == pos and self.c.get("phase") != "vol":
                self._rdv_resultat(r, True)
            elif r["date"] < jour:
                self._rdv_resultat(r, False, "retard" if r["icao"] != pos else "absent")

    def _rdv_escales_sautees(self, icaos):
        for r in self._rdv_prevus():
            if r["icao"] in icaos:
                self._rdv_resultat(r, False, "escale sautée")

    def _rdv_reporter_meteo(self, jour=None, motif="météo"):
        """No-go météo : les rendez-vous prévus ce jour-là sont reportés au lendemain (raison valable, sans conséquence)."""
        jour = jour or self.heure_locale().date().isoformat()
        demain = (date.fromisoformat(jour) + timedelta(days=1)).isoformat()
        seg = self.c.get("segment") or {}
        obj = seg.get("objectif") or {}
        cond = obj.get("condition") or {}
        if obj.get("statut") == "en_cours" and cond.get("type") == "fenetre_arrivee" and cond.get("date") == jour:
            cond["date"] = demain   # v0.8 : l'équipe TV décale son direct avec le reste du programme
        for r in self._rdv_prevus():
            if r["date"] == jour:
                r["date"] = demain
                r["reports"] = r.get("reports", 0) + 1
                self._notifier(f"{r['icone']} {r['titre']} à {r['icao']} : rendez-vous reporté au {demain[8:10]}/{demain[5:7]} pour cause de {motif}, sans conséquence.",
                               TYPES_RDV[r["type"]]["nom"], "info")

    def _rdv_resultat(self, r, ok, raison=""):
        c = self.c
        soc = c["social"]
        k = 0.8 + c["jauges"]["notoriete"] / 100
        r["statut"] = "honore" if ok else "manque"
        r["raison"] = raison
        if ok:
            if r["type"] == "fans":
                gain = max(10, round(soc["followers"] * 0.04))
                soc["followers"] += gain
                self._moral(5)
                bilan = f"+{gain} followers"
            elif r["type"] == "presse":
                c["jauges"]["bonus_notoriete"] = round(c["jauges"]["bonus_notoriete"] + 1.5, 2)
                gain = max(5, round(soc["followers"] * 0.02))
                soc["followers"] += gain
                bilan = f"notoriété +1,5, +{gain} followers"
            else:
                cachet = int(round(0.1 * c["crs_ref"] * self.diff["generosite"] * k, -1))
                self._mouvement(f"Rendez-vous sponsor : {r['titre']}", cachet, "sponsor")
                self._jauge("serieux", 2)
                bilan = f"+{cachet} €, sérieux +2"
                r["cachet"] = cachet
            r["bilan"] = bilan
            self._notifier(f"{r['icone']} {r['titre']} à {r['icao']} : rendez-vous honoré ({bilan}).", TYPES_RDV[r["type"]]["nom"], "succes")
        else:
            if r["type"] == "fans":
                perte = min(soc["followers"], max(3, round(soc["followers"] * 0.02)))
                soc["followers"] -= perte
                self._moral(-3)
                bilan = f"−{perte} followers"
            elif r["type"] == "presse":
                c["jauges"]["bonus_notoriete"] = round(c["jauges"]["bonus_notoriete"] - 1.5, 2)
                self._jauge("serieux", -1)
                bilan = "notoriété −1,5, sérieux −1"
            else:
                self._jauge("serieux", -3)
                self._moral(-2)
                bilan = "sérieux −3"
            r["bilan"] = bilan
            self._notifier(f"{r['icone']} {r['titre']} à {r['icao']} manqué ({raison}) : {bilan}.", TYPES_RDV[r["type"]]["nom"], "alerte")
        self._courrier_rdv(r, ok, r.get("cachet", 0))   # le contact avec le sponsor se concrétise par un courrier officiel
        self._recalculer_notoriete()

    def _evt_actif(self, eid, icao=None):
        now = self.horloge_actuelle().isoformat()
        for e in self.c.get("evenements", []):
            if e["id"] == eid and e["fin"] > now and (icao is None or e.get("icao") == icao):
                return e
        return None

    def blocage_actif(self):
        now = self.horloge_actuelle().isoformat()
        for e in self.c.get("evenements", []):
            if e.get("bloquant") and e["fin"] > now:
                return e
        return None

    def attendre_blocage(self):
        self._exiger("sol")
        b = self.blocage_actif()
        if not b:
            raise self.Erreur("Aucun blocage en cours.")
        from datetime import datetime
        jours = max(1, (datetime.fromisoformat(b["fin"]) - self.horloge()).days + 1)
        self._ellipse(jours, "greve", b["titre"])
        self.sauver()

    def _tirer_evenement(self, ad):
        lib = self.evenements_data
        if random.random() >= lib["probabilite_par_arrivee"]:
            return
        poids = []
        for e in lib["liste"]:
            w = e["poids"]
            if e["id"] == "intox" and self.pil["standing"] == "spartiate":
                w *= 2
            if e["id"] == "admin" and not any(p["etat"] == "demande" for p in self.bu["permis"].values()):
                w = 0
            if e["id"] == "piece":
                w = 0  # tiré lors des maintenances lourdes
            # cohérence avec le terrain : rien qui suppose ce qu'il n'a pas
            carbu, infra = self.carburant_dispo(ad.icao)["dispo"], self.logement_disponible(ad)
            if e["id"] in ("penurie", "prix_fort") and not carbu:
                w = 0  # pas de carburant sur ce terrain : ni pénurie ni prix fort
            if e["id"] == "greve" and not (carbu and ad.dur):
                w = 0  # grève du contrôle et du carburant : seulement là où il y a du personnel et du carburant
            if e["id"] in ("aeroclub", "sponsor_local") and not (infra and ad.dur):
                w = 0  # aéroclub qui héberge, commerce local : pas sur une piste isolée
            poids.append(w)
        if not sum(poids):
            return
        e = random.choices(lib["liste"], weights=poids)[0]
        self._appliquer_evenement(e, ad)

    def _appliquer_evenement(self, e, ad):
        c = self.c
        demain = (self.horloge_actuelle() + timedelta(hours=24)).isoformat(timespec="seconds")
        vals = {"icao": ad.icao}
        rec = {"id": e["id"], "titre": e["titre"], "icao": ad.icao, "debut": self.horloge_actuelle().isoformat(timespec="seconds"), "fin": demain}
        if e["id"] in ("presse", "aeroclub", "intox"):
            rec["fin"] = rec["debut"]   # événement ponctuel : pas de durée
        if e["id"] == "penurie":
            vals["litres"] = rec["litres"] = random.choice([0, 20, 40])
        elif e["id"] == "prix_fort":
            pass
        elif e["id"] == "greve":
            j = random.randint(1, 2)
            vals["jours"] = j
            rec["fin"] = (self.horloge_actuelle() + timedelta(days=j)).isoformat(timespec="seconds")
            rec["bloquant"] = True
        elif e["id"] == "ferme":
            texte = self._fermeture(ad)
            if not texte:
                return
            vals.update(texte)
        elif e["id"] == "admin":
            en_cours = [(k, p) for k, p in self.bu["permis"].items() if p["etat"] == "demande"]
            code, p = random.choice(en_cours)
            j = random.randint(3, 7)
            from datetime import date
            p["date_obtention"] = (date.fromisoformat(p["date_obtention"]) + timedelta(days=j)).isoformat()
            vals.update(pays=self.cat.pays_info(code).get("nom", code), jours=j)
        elif e["id"] == "aeroclub":
            self.pil["nuit_offerte"] = True
            self._moral(5)
        elif e["id"] == "presse":
            gain = max(20, int(c["social"]["followers"] * 0.05))
            c["social"]["followers"] += gain
            c["jauges"]["bonus_notoriete"] += 1
            vals["followers"] = gain
        elif e["id"] == "sponsor_local":
            # commerce local : marque opportuniste dans Altigram (message + hashtag, 2 jours), plus de notification d'événement
            prime = round(0.1 * c["crs_ref"] * self.diff["generosite"] * (0.8 + c["jauges"]["notoriete"] / 100), -1)
            fin = (self.horloge_actuelle() + timedelta(days=2)).isoformat(timespec="seconds")
            ml = self.creer_marque_locale(ad, prime, fin)
            rec.update(prime=prime, fin=fin, marque_locale=ml["id"])
            c.setdefault("evenements", []).append(rec)
            c["evenements"] = c["evenements"][-40:]
            return
        elif e["id"] == "intox":
            # piste isolée sans hébergement : on y mange ses provisions, pas un repas sur place
            texte = e["texte"] if self.logement_disponible(ad) else "Provisions avariées à {icao} : malade (légère)."
            self._notifier(texte.format(**vals), "Événement", "alerte")
            c.setdefault("evenements", []).append(rec)
            self.tomber_malade("infectieux", "légère")
            return
        c.setdefault("evenements", []).append(rec)
        c["evenements"] = c["evenements"][-40:]
        self._notifier(e["texte"].format(**{**{"litres": 0, "jours": 1, "cible": "", "remplacement": "", "pays": "", "followers": 0, "prime": 0}, **vals}),
                       "Événement", "evenement")

    def _fermeture(self, ad):
        """Ferme la prochaine escale prévue, ou remplace l'étape fixe par un aérodrome proche."""
        c = self.c
        pe = self.prochaine_escale()
        if not pe:
            return None
        etapes = c["route"]["etapes"]
        i = c["etape_suivante"]
        if pe["icao"] == etapes[i]["icao"]:
            old = self.cat.aerodromes.get(pe["icao"])
            # remplaçant dans le même pays (pas de frontière ni de permis en plus), avec carburant connu (une étape fixe
            # est toujours ravitaillée) et douane si l'étape d'origine en avait une
            from ..geographie import douane_requise
            dep = self.aerodrome_actuel()
            besoin_douane = bool(dep and douane_requise(dep.pays, old.pays))
            alt = [a for a, d in self.cat.aerodromes.within(old.lat, old.lon, 60, lambda a: a.dur and a.icao != old.icao and a.pays == old.pays
                                                                  and a.carburant is not None and (not besoin_douane or a.douane))]
            if not alt:
                return None
            n = alt[0]
            etapes[i].update({"icao": n.icao, "nom": n.nom, "lat": n.lat, "lon": n.lon, "pays": n.pays})
            c["planning"][i]["icao"] = n.icao
            seg = c["segment"]
            seg["vers"], seg["vers_nom"] = n.icao, n.nom
            for o in seg["options"]:
                o["etapes"][-1].update(n.public())
                o["trace"][-1] = [n.lat, n.lon]
            return {"cible": f"L'étape fixe {old.icao}", "remplacement": f"Étape de remplacement : {n.icao} ({n.nom})."}
        c.setdefault("fermes", []).append(pe["icao"])
        return {"cible": f"{pe['icao']} ({pe['nom']})", "remplacement": "Autre escale à choisir, ou escale à sauter."}

    def prix_carburant_ici(self, prix):
        return prix * (2 if self._evt_actif("prix_fort", self.c["position"]["icao"]) else 1)

    def limite_carburant_ici(self):
        e = self._evt_actif("penurie", self.c["position"]["icao"])
        return e["litres"] if e else None
