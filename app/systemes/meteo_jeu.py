"""Météo jouée : METAR au départ et à destination, no-go justifié, prudence récompensée.

- No-go météo : conditions défavorables (METAR) au départ ou à la destination → le vol est décalé au lendemain dans
  le jeu (une nuit, retard « subi », donc en partie pardonné). Pour ne pas attendre en vrai, la météo du sim peut
  alors être réglée à la main pour ce vol : le contrôle « météo réelle » l'accepte.
- Déroutement ou escale sautée à cause de la météo de destination : justifié, sans pénalité.
- Remise de gaz (approche sous 200 ft près d'un terrain, puis remontée sans toucher) : décision prudente, sérieux +1.
"""
import json
from datetime import datetime, timedelta

from ..config import DATA_DIR

IMC = ("IFR", "LIFR")
_approches = None


def approches():
    """Terrains dotés d'une approche aux instruments (data/approches.json, tiré de la base MSFS) : {icao: [n, n_ils]}."""
    global _approches
    if _approches is None:
        try:
            _approches = json.loads((DATA_DIR / "approches.json").read_text(encoding="utf-8")).get("approches", {})
        except (OSError, ValueError):
            _approches = {}
    return _approches


VALIDITE_H = 6          # un METAR enregistré justifie une décision pendant 6 h de temps de jeu
REMISE_BAS_FT, REMISE_HAUT_FT = 200, 600


class MeteoMixin:
    # ------------------------------------------------------------ METAR enregistrés
    def enregistrer_meteo(self, icao, data):
        if not self.c or not data:
            return
        m = self.c.setdefault("meteo", {})
        m[icao] = dict(data, horloge=self.horloge_actuelle().isoformat(timespec="seconds"))
        if len(m) > 30:
            for k in sorted(m, key=lambda k: m[k]["horloge"])[:-30]:
                m.pop(k)

    def meteo_recente(self, icao):
        d = (self.c.get("meteo") or {}).get(icao) if self.c and icao else None
        if not d:
            return None
        age_h = (self.horloge_actuelle() - datetime.fromisoformat(d["horloge"])).total_seconds() / 3600
        return d if 0 <= age_h <= VALIDITE_H else None

    def meteo_defavorable(self, icao):
        d = self.meteo_recente(icao)
        return bool(d and (d.get("defavorable") or (d.get("taf") or {}).get("imc")))

    # ------------------------------------------------------------ vol IFR : seule condition, une piste d'arrivée équipée
    def approche_ifr(self, icao):
        a = approches().get(icao)
        return {"n": a[0], "ils": a[1]} if a else None

    def conditions_arrivee(self, icao):
        """IMC à l'arrivée ? METAR actuel ou TAF à l'heure d'arrivée en IFR/LIFR. None si aucune donnée récente."""
        d = self.meteo_recente(icao)
        if not d:
            return None
        taf = d.get("taf") or {}
        return {"imc": d.get("categorie") in IMC or bool(taf.get("imc")), "metar": d.get("categorie"), "taf": taf.get("categorie"),
                "tempo": taf.get("tempo") if taf.get("tempo_imc") else None}

    def controle_ifr(self, dest):
        """(ok, libellé, détail, bloquant) du contrôle « conditions à l'arrivée » du rituel de départ."""
        if self.nogo_du_jour():
            return True, "Conditions à l'arrivée", "Météo réglée à la main après le no-go", False
        ca = self.conditions_arrivee(dest)
        if ca is None:
            return True, "Conditions à l'arrivée", "Pas de METAR ni de TAF récents pour juger", False
        app = self.approche_ifr(dest)
        sources = f"METAR {ca['metar']}" + (f", TAF à l'arrivée {ca['taf']}" if ca["taf"] else "")
        if ca["imc"]:
            if app:
                return True, f"Vol IFR vers {dest}", f"{sources} : approche aux instruments disponible{' (ILS)' if app['ils'] else ''}", True
            return False, f"Conditions IFR à {dest}", f"{sources}, et aucune approche aux instruments : no-go, ou autre destination équipée IFR", True
        if ca["tempo"]:
            return True, "Conditions à l'arrivée", f"{sources} · risque temporaire {ca['tempo']}" + ("" if app else " : pas d'approche aux instruments, prévoir un dégagement"), False
        return True, "Conditions à l'arrivée", f"{sources} : vol à vue possible", False

    def _icao_destination(self):
        rit = self.c.get("rituel")
        if rit and rit.get("destination"):
            return rit["destination"]
        pe = self.prochaine_escale()
        return pe["icao"] if pe else None

    def etat_nogo(self):
        """No-go possible ? (au sol ou en préparation, conditions défavorables au départ ou à destination)."""
        if not self.c or self.c["phase"] not in ("sol", "rituel"):
            return None
        dep, dest = self.c["position"]["icao"], self._icao_destination()
        for icao, role in ((dep, "départ"), (dest, "destination")):
            d = self.meteo_recente(icao)
            taf = (d or {}).get("taf") or {}
            if d and (d.get("defavorable") or (role == "destination" and taf.get("imc"))):
                raisons = list(d.get("raisons", [])) + ([f"TAF {taf['categorie']} à l'arrivée"] if role == "destination" and taf.get("imc") else [])
                return {"possible": True, "icao": icao, "role": role, "raisons": raisons}
        return {"possible": False}

    def nogo_meteo(self):
        e = self.etat_nogo()
        if not e or not e["possible"]:
            raise self.Erreur("No-go météo impossible : aucune condition défavorable relevée au départ ou à destination.")
        if self.c["phase"] == "rituel":
            self.annuler_rituel()
        seg = self.c.get("segment")
        # rendez-vous prévus aujourd'hui : reportés d'un jour pour cause de météo, sans conséquence
        self._rdv_reporter_meteo()
        self.se_reposer(1)
        if seg:
            seg["retard_subi_j"] = seg.get("retard_subi_j", 0) + 1
        self.c["nogo"] = {"jour": self.heure_locale().date().isoformat(), "icao": e["icao"], "depart": self.c["position"]["icao"]}
        self._journal(f"No-go météo ({e['role']} {e['icao']} : {', '.join(e['raisons'])}) : vol décalé au lendemain, retard compté comme subi.", "info")
        self.sauver()

    def nogo_du_jour(self):
        """Météo réglée à la main permise : le jour du no-go, pour le seul leg qui suit, depuis le terrain où il a été
        décidé (le no-go est « consommé » dès qu'un leg est clôturé)."""
        n = self.c.get("nogo") if self.c else None
        return bool(n and not n.get("consomme") and n.get("jour") == self.heure_locale().date().isoformat()
                    and n.get("depart") == self.c["position"]["icao"])

    # ------------------------------------------------------------ prudence
    def _remise_de_gaz(self, leg, tel):
        """Approche basse près d'un terrain puis remontée sans toucher : remise de gaz."""
        if tel.au_sol:
            leg.pop("approche_basse", None)
            return
        h = tel.hauteur_sol_ft
        if "approche_basse" not in leg:
            if h < REMISE_BAS_FT and tel.vz_fpm < -150 and leg.get("secondes_air", 0) > 120:
                ad, _ = self.cat.aerodromes.nearest(tel.lat, tel.lon, 2)
                if ad:
                    leg["approche_basse"] = ad.icao
            return
        if h > REMISE_HAUT_FT:
            icao = leg.pop("approche_basse")
            leg["remises"] = leg.get("remises", 0) + 1
            bonus = leg["remises"] == 1
            if bonus:
                self._jauge("serieux", 1)
            self._journal(f"Remise de gaz à {icao} : décision prudente" + (" (sérieux +1)." if bonus else "."), "succes")
