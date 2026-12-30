import copy
import shutil
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from app.config import DATA_DIR, aerodromes_file  # noqa: E402
from app.data import load_catalogue  # noqa: E402

from banc import Banc, installer_horloge  # noqa: E402


@pytest.fixture(scope="session")
def catalogue_base():
    return load_catalogue(DATA_DIR, aerodromes_file())


@pytest.fixture
def catalogue(catalogue_base, tmp_path):
    """Catalogue partagé, mais les fiches avions sont copiées et enregistrées dans un dossier temporaire
    (le calibrage de consommation et les limites lues dans le sim réécrivent avions.json)."""
    cat = copy.copy(catalogue_base)
    cat.avions = copy.deepcopy(catalogue_base.avions)
    cat.chemin_avions = tmp_path / "avions.json"
    shutil.copy(DATA_DIR / "avions.json", cat.chemin_avions)
    return cat


@pytest.fixture
def horloge():
    return installer_horloge()


def nouvelle_partie(catalogue, dossier, horloge, avion="c400", depart="EBKT", difficulte="standard", itineraire="prudent"):
    from app.campaign import MoteurCampagne
    from app.store import Store
    m = MoteurCampagne(catalogue, Store(Path(dossier)))
    m.nouvelle(avion, depart, difficulte, "s0", "Testeur")
    if itineraire:
        engager(m, itineraire)
    b = Banc(m, horloge)
    b.aligner()
    b.plein()
    return m, b


def engager(m, prefere="prudent"):
    """Engage l'itinéraire voulu (ou le premier), en achetant l'équipement qu'il exige."""
    opts = m.c["segment"]["options"]
    o = next((x for x in opts if x["id"] == prefere), opts[0])
    for e in o.get("exige", []):
        if not m.a_equipement(e):
            m.acheter_equipement(e)
    m.choisir_itineraire(o["id"])
    return o


@pytest.fixture
def partie(catalogue, tmp_path, horloge):
    return nouvelle_partie(catalogue, tmp_path / "saves", horloge)


@pytest.fixture(autouse=True)
def _sans_aleas(monkeypatch):
    """Tests reproductibles : pas d'imprévu au départ ni de fausse alerte de symptôme (testés à part, explicitement)."""
    import app.systemes.imprevus as im
    import app.systemes.symptomes as sy
    monkeypatch.setattr(im, "P_LOGISTIQUE", 0.0)
    monkeypatch.setattr(im, "P_SOMMAIRE", 0.0)
    monkeypatch.setattr(im, "COEF_TERRITOIRE", 0.0)
    monkeypatch.setattr(sy, "FAUSSE_ALERTE_H", 0.0)
