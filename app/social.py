"""Réseau social (§7) : captures liées à la télémétrie, attrait, likes, followers, notoriété."""
import math
import os
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import SOCIAL
from .geo import elevation_soleil, haversine_nm


class JournalTelemetrie:
    """Relevés récents (horloge murale) pour associer une capture d'écran à la télémétrie."""

    def __init__(self, taille=4000):
        self.releves = deque(maxlen=taille)
        self._dernier = 0.0

    def ajouter(self, tel, horloge_campagne_iso, phase, pays):
        now = time.time()
        if now - self._dernier < 2:
            return
        self._dernier = now
        self.releves.append({"t": now, "lat": tel.lat, "lon": tel.lon, "alt_ft": tel.alt_ft,
                             "hauteur_sol_ft": tel.hauteur_sol_ft, "au_sol": tel.au_sol, "vs_kt": tel.vs_kt,
                             "horloge": horloge_campagne_iso, "phase": phase, "pays": pays,
                             "vent_kt": getattr(tel, "vent_kt", None), "visibilite_m": getattr(tel, "visibilite_m", None),
                             "precip": getattr(tel, "precip", None), "temp_c": getattr(tel, "temp_c", None)})

    def chercher(self, t):
        best = None
        for r in reversed(self.releves):
            d = abs(r["t"] - t)
            if best is None or d < best[0]:
                best = (d, r)
            if r["t"] < t - 600:
                break
        if best and best[0] <= SOCIAL["fenetre_capture_s"]:
            return best[1]
        return None


class SurveillantCaptures:
    """Surveille un dossier de captures d'écran (polling)."""

    def __init__(self):
        self.dossier = None
        self.vus = set()
        self.depuis = time.time()
        self.etat = {"existe": False, "images_jour": 0, "lecture": None, "erreur": None}

    def regler(self, dossier):
        self.dossier = Path(dossier) if dossier else None
        self.vus = set()
        # Images du jour : tout ce qui a été pris depuis minuit (heure du PC) est proposé, pas seulement les nouvelles.
        maintenant = datetime.now()
        self.depuis = maintenant.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()

    def _fichiers(self):
        """Images du dossier et de ses sous-dossiers directs (certaines versions de MSFS rangent par sous-dossier)."""
        for e in os.scandir(self.dossier):
            if e.is_dir():
                try:
                    yield from (f for f in os.scandir(e.path) if f.is_file())
                except OSError:
                    continue
            elif e.is_file():
                yield e

    def nouvelles(self):
        self.etat = {"existe": bool(self.dossier and self.dossier.is_dir()), "images_jour": 0,
                     "lecture": datetime.now().strftime("%H:%M:%S"), "erreur": None}
        if not self.etat["existe"]:
            return []
        out = []
        try:
            for e in self._fichiers():
                if not e.name.lower().endswith(SOCIAL["extensions"]):
                    continue
                st = e.stat()
                if st.st_mtime < self.depuis:   # date de modification = moment de la prise de vue
                    continue
                self.etat["images_jour"] += 1
                if e.path in self.vus or time.time() - st.st_mtime < 1.5:
                    continue  # déjà vue, ou fichier en cours d'écriture
                self.vus.add(e.path)
                out.append((e.path, st.st_mtime))
        except OSError as err:
            self.etat["erreur"] = str(err)
            return []
        return out


def lumiere(elev):
    if elev < -6:
        return "nuit", 1.3
    if elev < 0:
        return "aube / crépuscule", 1.5
    if elev < 10:
        return "heure dorée", 1.5
    return "plein jour", 1.0


def attrait(capture, posts, horloge_iso, contexte_etape):
    """Facteurs d'attrait (§7.3), sans météo pour l'instant."""
    m = capture["meta"]
    facteurs = {}
    meme_pays = [p for p in posts if p.get("pays") == m["pays"] and p["type"] != "resume"]
    proches = [p for p in posts[-15:] if p.get("lat") is not None
               and haversine_nm(p["lat"], p["lon"], m["lat"], m["lon"]) < 15]
    facteurs["lieu"] = 1.5 if not meme_pays else (0.7 if proches else 1.0)
    dt = datetime.fromisoformat(m["horloge"])
    elev = elevation_soleil(m["lat"], m["lon"], dt)
    libelle, f = lumiere(elev)
    facteurs["lumiere"] = f
    facteurs["phase"] = 1.3 if not m["au_sol"] else 1.0
    facteurs["contexte"] = 1.3 if contexte_etape else 1.0
    age_h = (datetime.fromisoformat(horloge_iso) - dt).total_seconds() / 3600
    # Publication possible jusqu'à minuit (heure locale) le jour de la prise de vue ; plus c'est rapide, mieux c'est.
    facteurs["fraicheur"] = 1.3 if age_h <= 1 else 1.15 if age_h <= 3 else 1.0
    recents = [p for p in posts[-3:] if p["type"] != "resume"]
    pareil = any(p.get("au_sol") == m["au_sol"] and p.get("pays") == m["pays"] for p in recents)
    facteurs["nouveaute"] = 0.85 if pareil else 1.1
    total = 1.0
    for v in facteurs.values():
        total *= v
    return round(total, 2), facteurs, libelle, round(elev, 1)


def saturation(posts, horloge_iso, sponsorise):
    now = datetime.fromisoformat(horloge_iso)
    jour = [p for p in posts if p["type"] != "resume" and now - datetime.fromisoformat(p["horloge"]) < timedelta(hours=24)]
    recents = [p for p in posts if p["type"] != "resume"][-6:] + ([{"type": "sponsorise"}] if sponsorise else [])
    part_sp = sum(1 for p in recents if p["type"] == "sponsorise" or p.get("partenariat")) / max(1, len(recents))
    return round(min(0.6, 0.12 * len(jour) + (0.3 * part_sp if part_sp > 1 / 3 else 0.1 * part_sp)), 2)


def resultat(followers, attrait_total, sat, sponsorise, portee_externe=0):
    """Likes cohérents avec la taille du compte : abonnés (fort taux sur un petit compte, ~4 % sur un gros)
    + découverte par des non-abonnés (profil public), qui seule recrute de nouveaux abonnés."""
    a = attrait_total * (0.8 if sponsorise else 1.0)
    f = max(0, followers)
    taux = SOCIAL["taux_grand_compte"] + (SOCIAL["taux_petit_compte"] - SOCIAL["taux_grand_compte"]) / (1 + f / SOCIAL["taille_petit_compte"])
    abonnes = min(f, f * taux * a * (1 - sat))
    decouverte = (SOCIAL["decouverte_base"] + SOCIAL["decouverte_racine"] * f ** 0.5) * a * (1 - sat / 2) + portee_externe
    likes = int(round(abonnes + decouverte))
    return likes, int(round(decouverte * SOCIAL["conversion"]))


def engagement(posts, followers, n=6):
    recents = posts[-n:]
    if not recents or followers <= 0:
        return 0.0
    return min(1.0, sum(p["likes"] for p in recents) / len(recents) / followers)


BONUS_NOTORIETE_MAX = 20.0   # records, objectifs, presse : bonus plafonné
ENGAGEMENT_PLEIN = 500       # en dessous, l'engagement (proches, famille) ne compte qu'en proportion


def notoriete(followers, eng, bonus=0.0):
    poids_eng = min(1.0, max(0, followers) / ENGAGEMENT_PLEIN)
    b = max(-10.0, min(BONUS_NOTORIETE_MAX, bonus))
    return round(max(0.0, min(100.0, 15 * math.log10(max(1, followers)) - 25 + 30 * min(eng, 0.5) * poids_eng + b)), 1)


def maintenant_utc():
    return datetime.now(timezone.utc)
