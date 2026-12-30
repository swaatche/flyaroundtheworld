"""Signes avant-coureurs de panne (couches 1 et 2).

Couche 1 — l'appli : quand le tirage de panne tombe (usure élevée), la panne n'arrive pas toujours d'un coup. Le plus
souvent, un défaut « couve » : une échéance de 10 à 30 min de vol est tirée et des symptômes apparaissent dans le
panneau de vol (sensations du pilote, volontairement imprécises), plus nets quand l'échéance approche.
- Se poser avant l'échéance : la panne est évitée, le déroutement est justifié (sans pénalité) et, le défaut étant réel,
  sérieux +1. Le défaut reste à bord tant que le système n'est pas réparé ou remis en état : il recouve au vol suivant,
  plus vite.
- Continuer : la panne se déclenche à l'échéance, dans le sim (événements de panne habituels).
- Rares fausses alertes : le phénomène disparaît de lui-même ; s'être posé reste une décision prudente (déroutement
  justifié) mais rien n'est trouvé au sol.

Couche 2 — le sim : pour le moteur, l'échéance avance selon la conduite réelle lue dans le sim (huile ou culasses
chaudes, régime proche du maximum, huile basse : plus vite ; puissance réduite : plus lentement).
Textes : data/i18n (symptome.<système>.<n>, symptome.<système>.fort.<n>).
"""
import random

from ..i18n import t
from .mecanique import NOMS_SYSTEMES

SYMPTOMES = {"moteur": 4, "electrique": 3, "instruments": 3, "commandes": 3, "avionique": 3, "freins": 2, "hydraulique": 3}
P_PREAVIS = 0.75                 # part des pannes annoncées par des symptômes (les autres tombent sans prévenir)
ECHEANCE_MIN = (10, 30)          # échéance d'un défaut qui couve, en minutes de vol
ECHEANCE_RECIDIVE_MIN = (5, 15)  # défaut connu, non réparé : il recouve plus vite
FAUSSE_ALERTE_H = 0.03           # par heure de vol, quand un système dépasse 40 % d'usure
FAUSSE_ALERTE_MIN = (6, 12)
SEUIL_FORT = 0.4                 # sous 40 % du temps restant : symptômes plus nets


class SymptomesMixin:
    # ------------------------------------------------------------ couche 1 : amorçage
    def _amorcer_panne(self, sys, tel):
        """Tirage de panne tombé : panne immédiate, ou défaut qui couve (symptômes, échéance)."""
        leg = self.c.get("leg")
        if leg is None or leg.get("couve") or random.random() >= P_PREAVIS:
            return self._declencher_panne(sys, tel)
        self._couver(leg, sys, ECHEANCE_MIN)
        return []

    def _couver(self, leg, sys, minutes, fausse=False):
        n = SYMPTOMES.get(sys, 1)
        duree = random.uniform(*minutes) * 60
        leg["couve"] = {"sys": sys, "reste_s": duree, "total_s": duree, "fausse": fausse, "fort": False,
                        "texte": t(f"symptome.{sys}.{random.randint(1, n)}"), "vu": True}
        leg["symptome_vu"] = True
        self._notifier(t("symptome.notif", texte=leg["couve"]["texte"]), t("symptome.source"), "alerte")

    # ------------------------------------------------------------ couche 2 : conduite moteur
    def _rythme_couve(self, sys, tel):
        """Vitesse à laquelle l'échéance approche (1 = normal). Moteur : selon la conduite lue dans le sim."""
        if sys != "moteur":
            return 1.0
        av = self.avion()
        r = 1.0
        hi = av.get("huile_temp_f", [100, 245])[1]
        if tel.huile_temp_f is not None and tel.huile_temp_f > 0.92 * hi:
            r *= 1.6
        if tel.cht_f is not None and tel.cht_f > 0.9 * av.get("cht_max_f", 500):
            r *= 1.6
        rmax = tel.rpm_max_sim or av.get("rpm_max") or 0
        if rmax and tel.rpm:
            if tel.rpm > 0.95 * rmax:
                r *= 1.5
            elif tel.rpm < 0.78 * rmax:
                r *= 0.5          # puissance réduite : le moteur souffre moins
        if self.ae["huile_l"] < 0.6 * av["huile_capacite_l"]:
            r *= 2.0
        return r

    # ------------------------------------------------------------ suivi à chaque tick de vol
    def _suivre_symptomes(self, tel, dt):
        leg = self.c.get("leg")
        if leg is None or dt <= 0 or tel.au_sol:
            return []
        ae = self.ae
        cv = leg.get("couve")
        if cv is None:
            # défaut connu non réparé : il recouve une fois par leg
            for sys in ae.get("defauts", []):
                if not leg.get("recidive") and not any(p["systeme"] == sys for p in ae["pannes"]):
                    leg["recidive"] = True
                    self._couver(leg, sys, ECHEANCE_RECIDIVE_MIN)
                    return []
            # rares fausses alertes sur un avion fatigué
            usure_max = max(ae["usure"].values() or [0])
            if usure_max > 40 and random.random() < FAUSSE_ALERTE_H * (usure_max / 60) * dt / 3600:
                sys = random.choice([s for s, u in ae["usure"].items() if u > 30] or list(ae["usure"]))
                self._couver(leg, sys, FAUSSE_ALERTE_MIN, fausse=True)
            return []
        cv["reste_s"] -= dt * self._rythme_couve(cv["sys"], tel)
        if not cv["fort"] and not cv["fausse"] and cv["reste_s"] < SEUIL_FORT * cv["total_s"]:
            cv["fort"] = True
            cv["texte"] = t(f"symptome.{cv['sys']}.fort.{random.randint(1, 2)}")
            self._notifier(t("symptome.notif_fort", texte=cv["texte"]), t("symptome.source"), "alerte")
        if cv["reste_s"] > 0:
            return []
        leg["couve"] = None
        if cv["fausse"]:
            self._journal(t("symptome.disparu", texte=cv["texte"]), "info")
            return []
        return self._declencher_panne(cv["sys"], tel)

    # ------------------------------------------------------------ à l'arrivée
    def _symptomes_arrivee(self, leg, deroute):
        """Posé alors qu'un défaut couvait : panne évitée. Renvoie True si un déroutement est justifié par la prudence."""
        cv = leg.get("couve")
        vu = leg.get("symptome_vu")
        if cv is not None:
            leg["couve"] = None
            if cv["fausse"]:
                self._journal(t("symptome.rien_trouve", systeme=NOMS_SYSTEMES[cv["sys"]]), "info")
            else:
                d = self.ae.setdefault("defauts", [])
                if cv["sys"] not in d:
                    d.append(cv["sys"])
                self._journal(t("symptome.evitee", systeme=NOMS_SYSTEMES[cv["sys"]]), "succes")
                if deroute:
                    self._jauge("serieux", 1)
        return bool(vu)

    def _defaut_repare(self, sys):
        d = self.ae.get("defauts", [])
        if sys in d:
            d.remove(sys)
