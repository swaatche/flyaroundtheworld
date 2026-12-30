"""Changement d'avion : l'avion appartient au sponsor principal.

Pas de revente ni de location. Si les consignes du sponsor sont respectées (aucune clause violée à l'étape) et que le
sérieux est suffisant, il propose, à chaque étape fixe, de changer d'appareil parmi sa flotte : avions de la sélection
dont la vitesse de croisière ne dépasse pas celle du Cessna 400. Seule limite : l'autonomie face au plus long saut
inévitable du segment à venir (traversée d'eau, désert). Si l'avion actuel ne peut pas faire ce segment, le sponsor
impose un appareil capable, sans condition (il ne laisse pas son pilote dans une impasse). Le changement se fait avant le premier leg du segment ;
les itinéraires du segment sont recalculés pour le nouvel avion. Un appareil déjà piloté est rendu dans l'état où il a été
laissé (usure, pannes, équipement installé). L'avion livré a les réservoirs pleins.
"""
import copy
import random

from ..itineraires import generer as generer_itineraires
from ..planning import crs as calc_crs

SERIEUX_MIN = 50
VITESSE_REF = "c400"          # vitesse de croisière maximale de la flotte du sponsor
VITESSE_DEFAUT_KT = 200
MARGE_AUTONOMIE = 0.9         # le plus long saut inévitable du segment doit tenir dans 90 % de l'autonomie pleins faits


class FlotteMixin:
    def _vitesse_max_flotte(self):
        ref = self.cat.avions.get(VITESSE_REF)
        return ref["vitesse_kt"] if ref else VITESSE_DEFAUT_KT

    def _sauts_restants(self):
        """Plus long saut inévitable de chaque étape restante (calculé au lancement du tour, ou recalculé)."""
        from ..route import saut_inevitable
        etapes = self.c["route"]["etapes"]
        out = []
        for k in range(max(1, self.c["etape_suivante"]), len(etapes)):
            e = etapes[k]
            s = e.get("saut_max_nm")
            if s is None:
                a, b = self.cat.aerodromes.get(etapes[k - 1]["icao"]), self.cat.aerodromes.get(e["icao"])
                s = saut_inevitable(self.cat.aerodromes, a, b)[0] if a and b else 0
            out.append((s, k))
        return out

    def flotte_sponsor(self):
        """Proposition du sponsor à l'étape fixe : {ouverte, raison, avions[]} (chaque avion : dispo et raison)."""
        c = self.c
        if not c:
            return None
        sp = c.get("sponsor")
        seg = c.get("segment")
        raison = None
        if not (sp and sp.get("actif")):
            raison = "pas de sponsor principal"
        elif c["phase"] != "sol" or not seg or seg.get("choix") or seg["suivi"]["legs"] > 0:
            raison = "proposé à l'étape fixe, avant de choisir l'itinéraire"
        elif c["position"]["icao"] != c["route"]["etapes"][c["etape_suivante"] - 1]["icao"]:
            raison = "proposé seulement à une étape fixe"
        elif self.changement_impose():
            raison = None                                       # avion incapable du segment : proposé sans condition
        elif sp.get("violations_derniere", 0) > 0:
            raison = "consignes du sponsor non respectées à cette étape"
        elif c["jauges"]["serieux"] < SERIEUX_MIN:
            raison = f"sérieux insuffisant ({c['jauges']['serieux']:.0f} / {SERIEUX_MIN})"
        elif c.get("changement_avion_etape") == c["etape_suivante"] - 1:
            raison = "déjà changé à cette étape"
        vmax = self._vitesse_max_flotte()
        sauts = self._sauts_restants()
        prochain = sauts[0] if sauts else (0, None)               # segment à venir
        avions = []
        for aid, av in self.cat.avions.items():
            if aid == c["avion_id"] or av.get("retire") or av["vitesse_kt"] > vmax:
                continue
            portee = self.portee_pleine(av)
            dispo, motif, alertes = raison is None, None, []
            if prochain[0] > MARGE_AUTONOMIE * portee:
                dispo, motif = False, f"autonomie {portee:.0f} NM insuffisante pour ce segment (traversée de {prochain[0]:.0f} NM)"
            else:
                apres = next(((s, k) for s, k in sauts[1:] if s > MARGE_AUTONOMIE * portee), None)
                if apres:
                    alertes.append(f"traversée de {apres[0]:.0f} NM avant l'étape {apres[1]} : appareil à changer d'ici là")
            if av["carburant"] != self.avion()["carburant"]:
                alertes.append(f"carburant {av['carburant']} (au lieu de {self.avion()['carburant']}) : disponibilité différente aux escales")
            deja = aid in c.get("flotte", {})
            avions.append({"id": aid, "nom": av["nom"], "vitesse_kt": av["vitesse_kt"], "portee_nm": round(portee), "carburant": av["carburant"],
                           "conso_l_h": av["conso_l_h"], "dispo": dispo, "raison": motif, "alertes": alertes, "deja_pilote": deja})
        avions.sort(key=lambda a: a["vitesse_kt"])
        return {"ouverte": raison is None, "raison": raison, "serieux_min": SERIEUX_MIN, "vitesse_max_kt": vmax, "avions": avions,
                "impose": raison is None and self.changement_impose(), "traversee_nm": prochain[0]}

    def changement_impose(self):
        """L'avion actuel ne peut pas faire le segment à venir (saut inévitable trop long) : changement obligatoire."""
        c = self.c
        seg = c.get("segment") if c else None
        if not seg or seg.get("choix") or seg["suivi"]["legs"] > 0 or not (c.get("sponsor") or {}).get("actif"):
            return False
        sauts = self._sauts_restants()
        if not sauts or sauts[0][0] <= MARGE_AUTONOMIE * self.portee_pleine():
            return False
        vmax = self._vitesse_max_flotte()
        return any(aid != c["avion_id"] and not av.get("retire") and av["vitesse_kt"] <= vmax
                   and sauts[0][0] <= MARGE_AUTONOMIE * self.portee_pleine(av) for aid, av in self.cat.avions.items())

    def changer_avion(self, avion_id):
        self._exiger("sol")
        fl = self.flotte_sponsor()
        if not fl["ouverte"]:
            raise self.Erreur(f"Changement d'avion impossible : {fl['raison']}.")
        cible = next((a for a in fl["avions"] if a["id"] == avion_id), None)
        if cible is None:
            raise self.Erreur("Cet avion ne fait pas partie de la flotte proposée.")
        if not cible["dispo"]:
            raise self.Erreur(f"{cible['nom']} : {cible['raison']}.")
        c = self.c
        ancien = self.avion()
        ae = c["avion_etat"]
        flotte = c.setdefault("flotte", {})
        # l'appareil rendu garde son état (usure, pannes, équipement installé) ; consommables et jerricans suivent le pilote
        consommables, jerricans = ae.get("consommables", {}), ae.get("jerricans")
        flotte[c["avion_id"]] = {"avion_etat": {k: v for k, v in copy.deepcopy(ae).items() if k not in ("consommables", "jerricans")},
                                 "rendu": c["horloge_utc"]}
        stock = flotte.pop(avion_id, None)
        c["avion_id"] = avion_id
        if stock:
            nouvel = stock["avion_etat"]
        else:
            nouvel = self._etat_avion_neuf()
            nouvel["usure"] = {s: round(random.uniform(5, 15), 1) for s in nouvel["usure"]}   # appareil de flotte, pas neuf
        nouvel["consommables"] = consommables
        if jerricans:
            if self.avion()["carburant"] != ancien["carburant"] and jerricans.get("litres"):
                self._journal(f"Jerricans : {self.fmt_vol(jerricans['litres'])} de {ancien['carburant']} inutilisables avec le nouvel avion, laissés sur place.", "alerte")
                jerricans = dict(jerricans, litres=0.0)
            nouvel["jerricans"] = jerricans
        nouvel["sim_appliquees"] = []
        c["avion_etat"] = nouvel
        c["carburant_l"] = {r["id"]: float(r["capacite_l"]) for r in self.avion()["reservoirs"]}   # livré pleins faits
        c["changement_avion_etape"] = c["etape_suivante"] - 1
        c.setdefault("avions_pilotes", [])
        if avion_id not in c["avions_pilotes"]:
            c["avions_pilotes"].append(avion_id)
        self._regenerer_segment()
        sp = c["sponsor"]
        self._journal(f"{sp['nom']} confie un {self.avion()['nom']} (à la place du {ancien['nom']}) : réservoirs pleins, "
                      "itinéraires recalculés. Le charger dans le simulateur pour le prochain leg.", "succes")
        self._notifier(f"Nouvel appareil : {self.avion()['nom']}.", sp["nom"], "info")
        self._contexte("avion")
        self.sauver()

    def _regenerer_segment(self):
        """Segment pas encore entamé : itinéraires, coût de référence et objectifs recalculés pour l'avion actuel."""
        c = self.c
        seg = c["segment"]
        i = seg["index"]
        etapes = c["route"]["etapes"]
        A, B = self.cat.aerodromes.get(etapes[i - 1]["icao"]), self.cat.aerodromes.get(etapes[i]["icao"])
        av = self.avion()
        from datetime import date, datetime
        debut = datetime.combine(date.fromisoformat(seg["debut_local"]), self.heure_locale().time())
        seg["crs"] = calc_crs(av, self.cat.pays_info(A.pays))
        from ..campaign import _seed
        seg["options"] = generer_itineraires(self.cat, A, B, av, seg["crs"], debut, _seed(c["id"], i))
        self._attribuer_objectifs(seg)
