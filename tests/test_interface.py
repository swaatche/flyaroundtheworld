"""Interface : l'appli se charge sans erreur JavaScript et chaque onglet s'affiche (serveur en mode bouchon, navigateur sans tête).

Ignoré si Playwright ou Chromium ne sont pas installés.
"""
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
pw = pytest.importorskip("playwright.sync_api")

ONGLETS = ["itineraire", "avion", "pilote", "sponsors", "bureau", "reseau", "calendrier", "journal"]


def _port_libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture(scope="module")
def serveur(tmp_path_factory):
    """Copie de l'appli (avec la partie de saves/ si elle existe) servie en mode bouchon."""
    d = tmp_path_factory.mktemp("appli")
    for x in ("app", "web", "data", "run.py"):
        src = RACINE / x
        (shutil.copytree if src.is_dir() else shutil.copy)(src, d / x)
    (d / "saves").mkdir()
    for f in ("campagne.json", "historique.json"):
        if (RACINE / "saves" / f).exists():
            shutil.copy(RACINE / "saves" / f, d / "saves" / f)
    port = _port_libre()
    proc = subprocess.Popen([sys.executable, "run.py", "--mock", "--port", str(port), "--sans-navigateur"], cwd=d,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            break
        except OSError:
            time.sleep(0.2)
    else:
        proc.kill()
        pytest.fail("le serveur ne démarre pas : " + proc.stdout.read().decode(errors="replace")[-2000:])
    yield f"http://127.0.0.1:{port}", d
    proc.terminate()
    proc.wait(10)


def test_onglets_sans_erreur(serveur):
    url, d = serveur
    if not (d / "saves" / "campagne.json").exists():
        pytest.skip("pas de partie en cours à afficher")
    erreurs = []
    with pw.sync_playwright() as p:
        nav = p.chromium.launch()
        page = nav.new_page(viewport={"width": 1500, "height": 950})
        page.on("pageerror", lambda e: erreurs.append(f"pageerror: {e}"))
        page.on("console", lambda m: erreurs.append(f"console: {m.text}") if m.type == "error" else None)
        # tuiles de carte et autres ressources externes : réponse vide (tests hors ligne)
        page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url) else r.fulfill(status=200, body=b"", content_type="image/png"))
        page.goto(url)
        page.wait_for_function("() => typeof S !== 'undefined' && S.snap && S.snap.campagne", timeout=15000)
        page.wait_for_timeout(800)
        for o in ONGLETS:
            page.evaluate("(o) => allerOnglet(o)", o)
            page.wait_for_timeout(400)
            if o == "reseau":
                page.evaluate("() => allerOnglet(S.ongletAvantReseau || 'itineraire')")
                continue
            if o == "calendrier":
                assert page.locator("#calendrier").is_visible()
                continue
            contenu = page.evaluate("() => document.querySelector('#contenu').innerText")
            assert len(contenu.strip()) > 20, f"onglet {o} vide"
        # modales ajoutées récemment : rapport d'étape et sauvegardes de secours
        page.evaluate("() => ouvrirSecours()")
        page.wait_for_timeout(500)
        assert page.locator("#modale").is_visible()
        page.evaluate("() => { const r = (S.snap.campagne.rapports_etape || []).slice(-1)[0]; if (r) ouvrirRapportEtape(r); }")
        page.wait_for_timeout(400)
        nav.close()
    assert not erreurs, "\n".join(erreurs)


def test_aide_affinite_stars(partie):
    """Chaque star (hors proches) explique comment gagner son affinité, et l'objectif engagé a un avancement lisible."""
    m = partie[0]
    for s in m.stars_data:
        st = m.c["stars"][s["id"]]
        a = m._aide_affinite(s, st)
        if s.get("proche") or s.get("fidele"):
            assert a is None
            continue
        assert a["publier"], s["id"]          # chaque star dit ce qu'elle aime voir publié

    # clauses du sponsor et jalons des partenaires suivis en direct sur le segment engagé
    assert m.c["segment"]["choix"]
    eng = m.suivi_engagements()
    if m.c["sponsor"] and m.c["sponsor"]["actif"]:
        assert {e["titre"] for e in eng} >= {cl["titre"] for cl in m.c["sponsor"]["clauses"]}
    assert all(e["etat"] in ("ok", "en_cours", "menace", "manque") for e in eng)
