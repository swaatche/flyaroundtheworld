"""Vérifie les textes traduits : clés utilisées dans le code (t("…") en Python, tr("…") en JS) absentes de fr.json, clés
inutilisées, et couverture de chaque autre langue.

    python tools/i18n_verif.py            # rapport
    python tools/i18n_verif.py --strict   # code de sortie 1 si une clé utilisée manque en français
"""
import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
MOTIF = re.compile(r"""\b(?:t|tr)\(\s*["']([a-z0-9_]+(?:\.[a-z0-9_]+)+)["']""")
MOTIF_LIBRE = re.compile(r"""["'`]([a-z0-9_]+(?:\.[a-z0-9_]+)+)["'`]""")   # clé passée à une fonction intermédiaire
MOTIF_DYN = re.compile(r"""\b(?:t|tr)\(\s*f?[`"']([a-z0-9_.]*)\{""")   # clé construite (f"imprevu.{id}.titre") : préfixe seul


def cles_code():
    fixes, prefixes, libres = set(), set(), set()
    for f in list((RACINE / "app").rglob("*.py")) + list((RACINE / "web" / "js").glob("*.js")):
        s = f.read_text(encoding="utf-8")
        fixes.update(MOTIF.findall(s))
        prefixes.update(p for p in MOTIF_DYN.findall(s) if p)
        libres.update(MOTIF_LIBRE.findall(s))
    return fixes, prefixes, libres


def lire(lang):
    d = json.loads((RACINE / "data" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
    return {k: v for k, v in d.items() if not k.startswith("_")}


def rapport():
    fr = lire("fr")
    fixes, prefixes, libres = cles_code()
    manquantes = sorted(k for k in fixes if k not in fr)
    inutiles = sorted(k for k in fr if k not in fixes and k not in libres and not any(k.startswith(p) for p in prefixes))
    print(f"fr.json : {len(fr)} textes · utilisés dans le code : {len(fixes)} clés fixes, {len(prefixes)} préfixes dynamiques")
    for k in manquantes:
        print(f"  MANQUANTE en français : {k}")
    for k in inutiles:
        print(f"  inutilisée : {k}")
    for f in sorted((RACINE / "data" / "i18n").glob("*.json")):
        if f.stem == "fr":
            continue
        d = lire(f.stem)
        absentes = [k for k in fr if k not in d]
        print(f"{f.stem}.json : {len(fr) - len(absentes)}/{len(fr)} traduits" + (f" · à traduire : {', '.join(absentes[:10])}{' …' if len(absentes) > 10 else ''}" if absentes else ""))
        for k in sorted(set(d) - set(fr)):
            print(f"  en trop (absente de fr.json) : {k}")
    return manquantes


if __name__ == "__main__":
    m = rapport()
    sys.exit(1 if m and "--strict" in sys.argv else 0)
