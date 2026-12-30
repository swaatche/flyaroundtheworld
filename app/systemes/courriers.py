"""Courriers officiels du sponsor principal : engagement, suites des rendez-vous (sponsor, presse), avertissements,
avenant, résiliation. Plus sérieux que les messages des marques sur Altigram ; classés dans l'onglet Sponsors."""
import json
import re
import unicodedata
import uuid
import zlib
from datetime import date
from pathlib import Path

from ..config import SPONSORS

_DATA = Path(__file__).resolve().parents[2] / "data" / "courriers.json"
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def slug_sponsor(nom):
    """Nom de dossier des images d'un sponsor (web/sponsors/<slug>/logo.png, signature.png)."""
    t = unicodedata.normalize("NFD", nom).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def _date_longue(iso):
    d = date.fromisoformat(iso[:10])
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"


def _eur(v):
    return f"{round(v):,} €".replace(",", " ")


class CourriersMixin:
    _courriers_cache = None

    @property
    def courriers_data(self):
        if CourriersMixin._courriers_cache is None:
            CourriersMixin._courriers_cache = json.loads(_DATA.read_text(encoding="utf-8"))
        return CourriersMixin._courriers_cache

    def _signataire(self, nom):
        d = self.courriers_data
        s = d["signataires"].get(nom)
        if s:
            return s
        h = zlib.crc32(nom.encode("utf-8"))
        return {"nom": d["noms_secours"][h % len(d["noms_secours"])], "fonction": d["fonctions_secours"][(h >> 5) % len(d["fonctions_secours"])]}

    def _courrier(self, modele, sp=None, extra=None, **v):
        """Rédige et classe un courrier officiel du sponsor (sp : contrat concerné, sponsor principal par défaut)."""
        sp = sp or self.c.get("sponsor")
        if not sp:
            return None
        d = self.courriers_data
        m = d["modeles"][modele]
        ad = self.aerodrome_actuel()
        v = {"pilote": self.c.get("pilote_nom") or "", "sponsor": sp["nom"], "lieu": ad.nom if ad else "", "icao": ad.icao if ad else "",
             "max": SPONSORS["violations_resiliation"], "versement": _eur(sp.get("versement", 0)), "prime": _eur(sp.get("prime_finale", 0)),
             "avance": _eur(sp.get("avance", 0))} | v
        fmt = lambda t: t.format(**v)
        corps = [fmt(p) for p in m["corps"]] + [fmt(m[k]) for k in (extra or []) if k in m]
        f = d["formules"].get(sp.get("personnalite"), d["formules"]["prudent"])
        sig = self._signataire(sp["nom"])
        heure = self.horloge_actuelle().isoformat(timespec="seconds")
        lettre = {"id": uuid.uuid4().hex[:10], "modele": modele, "horloge": heure, "sponsor": sp["nom"], "dossier": slug_sponsor(sp["nom"]),
                  "lieu_date": f"{ad.nom if ad else ''}, le {_date_longue(self.heure_locale().date().isoformat())}".lstrip(", "),
                  "destinataire": self.c.get("pilote_nom") or "", "objet": fmt(m["objet"]), "appel": fmt(f["appel"]), "corps": corps,
                  "cloture": fmt(f["cloture"]), "signataire": sig["nom"], "fonction": sig["fonction"], "lu": False}
        self.c.setdefault("courriers", []).append(lettre)
        self.c["courriers"] = self.c["courriers"][-80:]
        self._notifier(f"Courrier officiel : {lettre['objet']}.", sp["nom"], "courrier")
        return lettre

    def lire_courrier(self, cid):
        for l in self.c.get("courriers", []):
            if l["id"] == cid:
                l["lu"] = True
        self.sauver()

    # ------------------------------------------------------------ moments du contrat
    def _courrier_engagement(self):
        sp = self.c.get("sponsor")
        if not sp:
            return
        cl = [f"{x['titre'].lower()} — {x['texte'][0].lower()}{x['texte'][1:].rstrip('.')}" for x in sp.get("clauses", [])]
        self._courrier("engagement", sp, clauses=" ; ".join(cl) or "aucune exigence particulière")

    def _courrier_rdv(self, r, ok, cachet=0):
        sp = self.c.get("sponsor")
        if not sp or not sp.get("actif"):
            return
        v = {"lieu": r.get("lieu") or r["icao"], "icao": r["icao"], "date_rdv": _date_longue(r["date"]), "titre": r["titre"]}
        if r["type"] == "sponsor":
            if ok:
                n = sp.get("violations_total", 0)
                ton = "bon" if n == 0 else "moyen" if n < SPONSORS["violations_resiliation"] - 1 else "mauvais"
                self._courrier("rencontre", sp, [ton], montant=_eur(cachet), n=n, **v)
            else:
                self._courrier("rencontre_manquee", sp, **v)
        elif r["type"] == "presse" and ok:
            self._courrier("presse", sp, **v)

    def _courrier_avertissement(self, violees):
        sp = self.c["sponsor"]
        n, mx = sp["violations_total"], SPONSORS["violations_resiliation"]
        if not sp["actif"]:
            return   # la lettre de résiliation suit
        self._courrier("avertissement", sp, ["dernier"] if n == mx - 1 else [],
                       clauses="; ".join(f"« {c['titre']} » ({c['texte'][0].lower()}{c['texte'][1:].rstrip('.')})" for c in violees) + ".", n=n)

    def _courrier_resiliation(self):
        sp = self.c["sponsor"]
        self._courrier("resiliation", sp, n=sp["violations_total"])

    def _courrier_renegociation(self, ok, hausse=0):
        self._courrier("renegociation_ok" if ok else "renegociation_refus", hausse=round(hausse * 100))
