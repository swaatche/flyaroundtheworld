"""Imprévus au départ : retards subis, rares et non annoncés (absents du calendrier).

Tirés au moment de préparer un leg. Deux familles :
- logistique : partout (camion-citerne en panne, piste bloquée, plan de vol égaré…) ;
- territoire à risque : selon le pays de départ ou d'arrivée (exercice militaire, troubles, autorisation suspendue…).
Textes : data/i18n (imprevu.<id>.titre / .texte). Le risque d'un pays suit sa difficulté administrative (taux de refus des permis, data/pays.json).

Retard de quelques heures : le temps passe à l'aérodrome, puis la préparation commence. Retard d'un jour ou plus :
nuit(s) sur place, retard « subi » (en partie pardonné), rendez-vous du jour reportés sans conséquence.
"""
import random

from ..i18n import t

P_LOGISTIQUE = 0.025          # par préparation de leg, partout
P_SOMMAIRE = 0.01             # en plus sur une piste sommaire
COEF_TERRITOIRE = 0.4         # × taux de refus des permis du pays le plus risqué (départ ou arrivée)
SEUIL_TERRITOIRE = 0.03       # en dessous : pas d'imprévu « territoire »
LEGS_ENTRE_DEUX = 4           # au moins 4 legs entre deux imprévus

LOGISTIQUE = [
    {"id": "citerne", "poids": 3, "cond": "carburant", "h": (2, 4)},
    {"id": "piste", "poids": 3, "h": (1, 3)},
    {"id": "plan_vol", "poids": 2, "cond": "infra", "h": (1, 2)},
    {"id": "papiers", "poids": 2, "cond": "infra", "h": (2, 3)},
    {"id": "handling", "poids": 1, "cond": "carburant", "j": (1, 1)},
]
TERRITOIRE = [
    {"id": "militaire", "poids": 3, "h": (3, 6)},
    {"id": "securite", "poids": 3, "cond": "infra", "h": (2, 4)},
    {"id": "troubles", "poids": 2, "j": (1, 1)},
    {"id": "autorisation", "poids": 1, "j": (1, 2)},
]


class ImprevusMixin:
    def _risque_pays(self, code):
        return float((self.cat.pays_info(code).get("formalite") or {}).get("refus", 0) or 0)

    def _tirer_imprevu(self, dest):
        """Imprévu au moment de préparer le leg vers dest. Renvoie True si le départ est reporté au lendemain ou plus."""
        c = self.c
        ad = self.aerodrome_actuel()
        if ad is None:
            return False
        if c.get("imprevu_essai") == len(c["legs"]):
            return False             # un seul tirage par leg (annuler puis relancer la préparation ne retire pas)
        c["imprevu_essai"] = len(c["legs"])
        dernier = c.get("imprevu_leg")
        if dernier is not None and len(c["legs"]) - dernier < LEGS_ENTRE_DEUX:
            return False
        ad_dest = self.cat.aerodromes.get(dest) if dest else None
        risques = [(self._risque_pays(ad.pays), ad.pays)] + ([(self._risque_pays(ad_dest.pays), ad_dest.pays)] if ad_dest else [])
        risque, pays_risque = max(risques)
        p_log = P_LOGISTIQUE + (0 if ad.dur else P_SOMMAIRE)
        p_ter = COEF_TERRITOIRE * risque if risque >= SEUIL_TERRITOIRE else 0.0
        r = random.random()
        if r < p_ter:
            liste = TERRITOIRE
        elif r < p_ter + p_log:
            liste = LOGISTIQUE
        else:
            return False
        # cohérence avec le terrain : pas de camion-citerne sans carburant, pas de bureau de piste sur une piste isolée
        ok = {None: True, "carburant": self.carburant_dispo(ad.icao)["dispo"], "infra": ad.dur and self.logement_disponible(ad)}
        liste = [x for x in liste if ok[x.get("cond")]]
        if not liste:
            return False
        e = random.choices(liste, weights=[x["poids"] for x in liste])[0]
        return self._appliquer_imprevu(e, ad, pays_risque)

    def _appliquer_imprevu(self, e, ad, pays_risque):
        c = self.c
        nom_pays = self.cat.pays_info(pays_risque).get("nom", pays_risque)
        vals = {"icao": ad.icao, "pays": nom_pays, "zone": f"{ad.icao} ({nom_pays})"}
        c["imprevu_leg"] = len(c["legs"])
        titre, texte = t(f"imprevu.{e['id']}.titre"), f"imprevu.{e['id']}.texte"
        trace = {"id": e["id"], "titre": titre, "icao": ad.icao, "horloge": self.horloge_actuelle().isoformat(timespec="seconds")}
        if "h" in e:
            h = random.randint(*e["h"])
            vals["duree"] = t("imprevu.duree_h", n=h)
            trace["heures"] = h
            self._notifier(t(texte, **vals), t("imprevu.source"), "alerte")
            self._avancer(h * 3600)
            self._service(h)             # attente à l'aérodrome : comptée dans le temps de service
            self._g("fatigue", h)
            self._moral(-1)
            reporte = False
        else:
            j = random.randint(*e["j"])
            vals["duree"] = t("imprevu.duree_jj" if j > 1 else "imprevu.duree_j", n=j)
            trace["jours"] = j
            self._notifier(t(texte, **vals), t("imprevu.source"), "alerte")
            for k in range(j):
                self._rdv_reporter_meteo(motif=titre.lower())
                self.se_reposer(1)
            seg = c.get("segment")
            if seg:
                seg["retard_subi_j"] = seg.get("retard_subi_j", 0) + j
            self._moral(-2)
            reporte = True
        c.setdefault("imprevus", []).append(trace)
        c["imprevus"] = c["imprevus"][-30:]
        return reporte
