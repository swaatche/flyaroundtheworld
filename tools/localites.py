"""Localités proches des pistes sans hébergement → data/localites.json.

    python tools/localites.py chemin/cities500.txt [chemin/cities.json ...]

Source : GeoNames « cities500 » (localités de 500 habitants ou plus, licence CC BY 4.0), fichier TSV GeoNames
(cities500.txt) ou copie JSON de cities1000 (champs name, lat, lng) ; plusieurs sources possibles, réunies. Règle de jeu : un hameau de moins de 500 habitants n'a ni
commerce ni auberge, il est ignoré. Pour chaque piste sans hébergement (piste sommaire sans carburant connu),
la localité la plus proche si elle est à distance de marche (15 km au plus).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.geo import haversine_nm  # noqa: E402

MARCHE_MAX_KM = 15.0
POPULATION_MIN = 500


def lire(source):
    """(lat, lon, nom) des localités de POPULATION_MIN habitants ou plus."""
    p = Path(source)
    if p.suffix == ".json":
        for v in json.loads(p.read_text(encoding="utf-8")):
            yield float(v["lat"]), float(v["lng"]), v["name"]
        return
    with p.open(encoding="utf-8") as fh:
        for ligne in fh:
            x = ligne.rstrip("\n").split("\t")
            if len(x) > 14 and x[6] == "P" and int(x[14] or 0) >= POPULATION_MIN:
                yield float(x[4]), float(x[5]), x[1]


def main(*sources):
    grille = {}
    vus = set()
    for la, lo, nom in (x for src in sources for x in lire(src)):
        if (round(la, 2), round(lo, 2)) in vus:
            continue
        vus.add((round(la, 2), round(lo, 2)))
        grille.setdefault((int(la // 1), int(lo // 1)), []).append((la, lo, nom))
    ads = json.loads((ROOT / "data" / "aerodromes.json").read_text(encoding="utf-8"))["aerodromes"]
    out = {}
    for a in ads:
        if a.get("piste_dur") or a.get("carburant"):
            continue
        best = None
        for dl in (-1, 0, 1):
            for dn in (-1, 0, 1):
                for la, lo, nom in grille.get((int(a["lat"] // 1) + dl, int(a["lon"] // 1) + dn), []):
                    km = haversine_nm(a["lat"], a["lon"], la, lo) * 1.852
                    if best is None or km < best[0]:
                        best = (km, nom)
        if best and best[0] <= MARCHE_MAX_KM:
            out[a["icao"]] = [best[1], round(best[0], 1)]
    cible = ROOT / "data" / "localites.json"
    cible.write_text(json.dumps({"_source": "GeoNames cities500 (CC BY 4.0) : localité de 500 habitants ou plus la plus proche, à 15 km au plus",
                                 "localites": out}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(out)} pistes avec une localité à distance de marche → {cible}")


if __name__ == "__main__":
    main(*sys.argv[1:])
