"""Textes traduits : toute clé utilisée existe en français ; repli sur le français puis sur la clé."""
import json
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent


def test_cles_utilisees_presentes_en_francais():
    r = subprocess.run([sys.executable, str(RACINE / "tools" / "i18n_verif.py"), "--strict"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_memes_valeurs_variables_en_anglais():
    import re
    fr = json.loads((RACINE / "data/i18n/fr.json").read_text(encoding="utf-8"))
    en = json.loads((RACINE / "data/i18n/en.json").read_text(encoding="utf-8"))
    for k, v in en.items():
        if not k.startswith("_"):
            assert set(re.findall(r"\{(\w+)\}", v)) == set(re.findall(r"\{(\w+)\}", fr[k])), k


def test_repli(monkeypatch):
    from app import i18n
    monkeypatch.setattr(i18n, "_langue", "en")
    assert i18n.t("vol.en_pause") == "paused"
    monkeypatch.setitem(i18n._cache, "en", {})
    assert i18n.t("vol.en_pause") == "en pause"          # absente en anglais : français
    assert i18n.t("cle.inexistante") == "cle.inexistante"
    assert "BIFM" in i18n.t("imprevu.piste.texte", icao="BIFM", duree="3 h")
