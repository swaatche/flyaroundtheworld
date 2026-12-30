"""Sauvegarde ironman : un seul fichier de campagne, réécrit de façon atomique à chaque changement.
Copies de secours (saves/secours/) : une à chaque leg terminé ou étape fixe atteinte, et au moins toutes les 15 min
de jeu actif ; les 5 plus récentes sont gardées. Elles servent en cas de fichier abîmé ou de bug bloquant."""
import json
import os
import shutil
import time
from datetime import datetime
from pathlib import Path

NB_SECOURS = 5
SECOURS_MIN_S = 15 * 60


class Store:
    def __init__(self, dossier: Path):
        self.dossier = Path(dossier)
        self.dossier.mkdir(parents=True, exist_ok=True)
        self.f_campagne = self.dossier / "campagne.json"
        self.f_historique = self.dossier / "historique.json"
        self.d_secours = self.dossier / "secours"
        self._cle_secours = None
        self._t_secours = 0.0

    def _ecrire(self, path: Path, data):
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)

    def charger(self):
        if not self.f_campagne.exists():
            return None
        return json.loads(self.f_campagne.read_text(encoding="utf-8"))

    def sauver(self, campagne):
        self._ecrire(self.f_campagne, campagne)
        try:
            self._secours_auto(campagne)
        except OSError:
            pass   # une copie de secours ratée ne doit jamais bloquer la sauvegarde

    # ------------------------------------------------------------ copies de secours
    def _secours_auto(self, campagne):
        cle = (campagne.get("id"), len(campagne.get("legs", [])), campagne.get("etape_suivante"), campagne.get("statut"))
        if self._cle_secours is None:   # premier passage : se caler sur la dernière copie existante
            self._cle_secours = cle if self.liste_secours() else None
            self._t_secours = time.monotonic()
        if cle != self._cle_secours or time.monotonic() - self._t_secours > SECOURS_MIN_S:
            self.copie_secours()
            self._cle_secours, self._t_secours = cle, time.monotonic()

    def copie_secours(self, suffixe=""):
        if not self.f_campagne.exists():
            return None
        self.d_secours.mkdir(exist_ok=True)
        nom = f"campagne-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}{suffixe}.json"
        shutil.copy2(self.f_campagne, self.d_secours / nom)
        for f in sorted(self.d_secours.glob("campagne-*.json"))[:-NB_SECOURS]:
            f.unlink(missing_ok=True)
        return nom

    def liste_secours(self):
        """Copies de secours, la plus récente en premier, avec un résumé lisible."""
        if not self.d_secours.is_dir():
            return []
        out = []
        for f in sorted(self.d_secours.glob("campagne-*.json"), reverse=True):
            try:
                c = json.loads(f.read_text(encoding="utf-8"))
                pos = (c.get("position") or {}).get("icao", "?")
                out.append({"nom": f.name, "enregistree": datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec="seconds"),
                            "horloge": c.get("horloge_utc"), "position": pos, "legs": len(c.get("legs", [])),
                            "etape": c.get("etape_suivante"), "tresorerie": round(c.get("tresorerie", 0)), "lisible": True})
            except (OSError, ValueError):
                out.append({"nom": f.name, "lisible": False})
        return out

    def restaurer_secours(self, nom):
        f = self.d_secours / Path(nom).name
        if not f.exists() or not f.name.startswith("campagne-"):
            raise FileNotFoundError(nom)
        json.loads(f.read_text(encoding="utf-8"))   # refuse une copie illisible
        if self.f_campagne.exists():   # la partie actuelle est gardée elle aussi, au cas où
            self.copie_secours("-avant-restauration")
        shutil.copy2(f, self.f_campagne)
        self._cle_secours = None

    def historique(self):
        if not self.f_historique.exists():
            return []
        return json.loads(self.f_historique.read_text(encoding="utf-8"))

    def effacer_historique(self):
        self._ecrire(self.f_historique, [])

    def archiver(self, entree):
        h = self.historique()
        h = [e for e in h if e.get("id") != entree.get("id")] + [entree]
        self._ecrire(self.f_historique, h)
