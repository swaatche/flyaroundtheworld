"""v0.10 : mises à jour depuis GitHub (releases de swaatche/flyaroundtheworld).

Vérification : dernière release publiée (tag « v0.11 »…) comparée à VERSION.
Installation (exe uniquement) : le zip de la release est téléchargé et décompressé dans un dossier temporaire ;
un script lancé à part attend la fermeture de l'appli, copie les nouveaux fichiers sur le dossier de l'exe puis la relance.
La partie et les fiches avions sont dans %APPDATA%\\FlyAroundTheWorld : elles ne sont jamais touchées.
"""
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

from .config import FIGE, VERSION

DEPOT = "swaatche/flyaroundtheworld"
API = f"https://api.github.com/repos/{DEPOT}/releases/latest"
PAGE = f"https://github.com/{DEPOT}/releases/latest"
log = logging.getLogger("maj")
_cache = {"t": 0.0, "r": None}


def _version(txt):
    """« v0.11 » → (0, 11) ; « 0.10 » → (0, 10)."""
    return tuple(int(x) for x in re.findall(r"\d+", txt or "")) or (0,)


def _get(url, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": f"FlyAroundTheWorld/{VERSION}", "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(req, timeout=timeout)


def verifier(force=False):
    """{installee, disponible, version, notes, date, page, zip, taille, exe} ; erreur réseau → {erreur}."""
    if not force and _cache["r"] and time.time() - _cache["t"] < 600:
        return _cache["r"]
    try:
        with _get(API) as r:
            rel = json.load(r)
    except Exception as e:   # hors ligne, dépôt sans release, limite de l'API…
        log.info("Vérification de mise à jour impossible : %s", e)
        return {"installee": VERSION, "disponible": False, "erreur": "Impossible de joindre GitHub (connexion, ou aucune version publiée).", "page": PAGE, "exe": FIGE}
    tag = rel.get("tag_name", "")
    zips = [a for a in rel.get("assets", []) if a.get("name", "").lower().endswith(".zip")]
    asset = next((a for a in zips if "flyaroundtheworld" in a["name"].lower()), zips[0] if zips else None)
    res = {"installee": VERSION, "version": tag.lstrip("vV"), "disponible": _version(tag) > _version(VERSION),
           "notes": rel.get("body") or "", "date": (rel.get("published_at") or "")[:10], "page": rel.get("html_url") or PAGE,
           "zip": asset["browser_download_url"] if asset else None, "taille": asset.get("size") if asset else None, "exe": FIGE}
    _cache.update(t=time.time(), r=res)
    return res


def installer(arreter):
    """Télécharge la release, prépare le remplacement et ferme l'appli (qui sera relancée par le script).
    arreter : fonction qui sauvegarde et arrête le serveur."""
    info = verifier(force=True)
    if not info.get("disponible"):
        raise RuntimeError("Aucune mise à jour à installer.")
    if not FIGE:
        raise RuntimeError("Mise à jour automatique réservée à la version exe : télécharger la nouvelle version depuis GitHub.")
    if not info.get("zip"):
        raise RuntimeError("La version publiée ne contient pas de fichier zip.")
    dossier_app = Path(sys.executable).parent
    tmp = Path(tempfile.mkdtemp(prefix="fatw_maj_"))
    zip_path = tmp / "maj.zip"
    log.info("Téléchargement de la version %s…", info["version"])
    with _get(info["zip"], timeout=60) as r, open(zip_path, "wb") as f:
        while True:
            bloc = r.read(1 << 20)
            if not bloc:
                break
            f.write(bloc)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(tmp / "nouveau")
    exe_nom = Path(sys.executable).name
    trouves = list((tmp / "nouveau").rglob(exe_nom))
    if not trouves:
        raise RuntimeError(f"{exe_nom} introuvable dans le zip de la version {info['version']}.")
    source = trouves[0].parent
    script = tmp / "maj.bat"
    script.write_text(f"""@echo off
chcp 65001 >nul
title Fly Around the World - mise a jour {info['version']}
echo Mise a jour vers la version {info['version']} : attente de la fermeture de l'appli...
:attente
tasklist /fi "PID eq {os.getpid()}" | find "{os.getpid()}" >nul
if not errorlevel 1 (
  timeout /t 1 /nobreak >nul
  goto attente
)
echo Copie des nouveaux fichiers...
robocopy "{source}" "{dossier_app}" /E /R:3 /W:1 /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
  echo La copie a echoue. Telecharger la version a la main : {info['page']}
  pause
  exit /b 1
)
echo Relance de l'appli...
start "" "{dossier_app / exe_nom}"
rmdir /s /q "{tmp / 'nouveau'}" >nul 2>nul
del "{zip_path}" >nul 2>nul
""", encoding="utf-8")
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    subprocess.Popen(["cmd", "/c", str(script)], creationflags=flags, close_fds=True)
    log.info("Mise à jour prête : fermeture de l'appli pour remplacement.")
    arreter()
    return {"ok": True, "version": info["version"]}
