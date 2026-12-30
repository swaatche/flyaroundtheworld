"""Copie allégée de web/ pour l'exe : python tools/preparer_web_exe.py dossier_cible

Les photos des stars (PNG 1024 px, environ 1,3 Mo chacune) sont converties en JPEG de 800 px au plus (qualité 82),
largement assez pour l'écran Altigram. Les originaux de web/ ne sont pas modifiés. L'ancien web/app.js (inutilisé) est omis.
"""
import shutil
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
TAILLE_MAX = 800
QUALITE = 82


def main(cible):
    src, dst = ROOT / "web", Path(cible)
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("app.js", "*.tmp"))
    avant = apres = 0
    for f in sorted((dst / "stars").rglob("*")):
        if f.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            continue
        avant += f.stat().st_size
        with Image.open(f) as im:
            im = im.convert("RGB")
            im.thumbnail((TAILLE_MAX, TAILLE_MAX))
            jpg = f.with_suffix(".jpg")
            tmp = f.with_suffix(".jpg.tmp")
            im.save(tmp, "JPEG", quality=QUALITE, optimize=True, progressive=True)
        f.unlink()
        tmp.replace(jpg)
        apres += jpg.stat().st_size
    print(f"Photos des stars : {avant / 1e6:.0f} Mo -> {apres / 1e6:.0f} Mo")


if __name__ == "__main__":
    main(sys.argv[1])
