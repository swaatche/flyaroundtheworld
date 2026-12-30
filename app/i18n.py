"""Textes de l'appli : une seule source par langue (data/i18n/<langue>.json), clés à points (« imprevu.citerne.titre »).

    from .i18n import t
    t("imprevu.piste.texte", icao="BIFM", duree="3 h")

Règles :
- le français (fr.json) est la référence : toute clé existe d'abord en français ;
- une clé absente de la langue choisie retombe sur le français, puis sur la clé elle-même (visible, donc repérable) ;
- valeurs variables entre accolades, à la manière de str.format : {icao}, {duree}…
- la langue se règle dans parametres.json (dossier utilisateur) : {"langue": "en"}.
Vérification des clés : python tools/i18n_verif.py
"""
import json
import logging

from .config import DATA_DIR, USER_DIR

log = logging.getLogger("tdm.i18n")
LANGUES = {"fr": "Français", "en": "English"}
DOSSIER = DATA_DIR / "i18n"
PARAMETRES = USER_DIR / "parametres.json"
_cache = {}
_cache_mt = {}
_langue = None
_manquantes = set()


def _lire(lang):
    """Textes d'une langue, relus si le fichier a changé (mise à jour sans relancer le serveur)."""
    f = DOSSIER / f"{lang}.json"
    try:
        mt = f.stat().st_mtime
    except OSError:
        mt = None
    if lang not in _cache or _cache_mt.get(lang) != mt:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            log.warning("Textes %s illisibles : %s", lang, e)
            d = {}
        _cache[lang], _cache_mt[lang] = {k: v for k, v in d.items() if not k.startswith("_")}, mt
    return _cache[lang]


def langue():
    global _langue
    if _langue is None:
        try:
            _langue = json.loads(PARAMETRES.read_text(encoding="utf-8")).get("langue", "fr")
        except (OSError, ValueError):
            _langue = "fr"
        if _langue not in LANGUES:
            _langue = "fr"
    return _langue


def changer_langue(lang):
    """Enregistre la langue dans parametres.json (les autres réglages sont conservés)."""
    global _langue
    if lang not in LANGUES:
        raise ValueError(f"Langue inconnue : {lang}")
    try:
        p = json.loads(PARAMETRES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        p = {}
    p["langue"] = lang
    PARAMETRES.parent.mkdir(parents=True, exist_ok=True)
    PARAMETRES.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
    _langue = lang


def textes(lang=None):
    """Dictionnaire complet pour l'interface : français, recouvert par la langue choisie."""
    lang = lang or langue()
    return {**_lire("fr"), **(_lire(lang) if lang != "fr" else {})}


def t(cle, **valeurs):
    lang = langue()
    s = (_lire(lang).get(cle) if lang != "fr" else None) or _lire("fr").get(cle)
    if s is None:
        if cle not in _manquantes:
            _manquantes.add(cle)
            log.warning("Texte manquant : %s", cle)
        return cle
    try:
        return s.format(**valeurs) if valeurs else s
    except (KeyError, IndexError, ValueError) as e:
        log.warning("Texte %s : valeur %s manquante", cle, e)
        return s
