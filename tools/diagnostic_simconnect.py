"""Diagnostic SimConnect : à lancer avec MSFS ouvert et un avion chargé.

    python tools/diagnostic_simconnect.py            # lecture de toutes les variables
    python tools/diagnostic_simconnect.py --ecrire   # teste aussi l'écriture carburant et heure

Affiche chaque variable lue, les réservoirs de l'avion reconnu, et vérifie que l'écriture
du carburant et de l'heure est bien prise en compte par le sim.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import DATA_DIR  # noqa: E402
from app.data import LITRES_PAR_GALLON, load_json, match_aircraft  # noqa: E402
from app.sim.simconnect_backend import VARS, SimConnectBackend  # noqa: E402

TOUS_RESERVOIRS = [
    "FUEL TANK LEFT MAIN QUANTITY", "FUEL TANK RIGHT MAIN QUANTITY", "FUEL TANK CENTER QUANTITY",
    "FUEL TANK LEFT AUX QUANTITY", "FUEL TANK RIGHT AUX QUANTITY", "FUEL TANK LEFT TIP QUANTITY",
    "FUEL TANK RIGHT TIP QUANTITY", "FUEL TANK CENTER2 QUANTITY", "FUEL TANK EXTERNAL1 QUANTITY",
]


def main():
    b = SimConnectBackend()
    if not b.connecter():
        print("MSFS introuvable. Lance le sim et charge un vol.")
        return
    b.set_reservoirs_suivis(TOUS_RESERVOIRS)
    time.sleep(1)
    print("\n== Variables ==")
    for k in VARS:
        print(f"  {k:18} {VARS[k][0].decode():34} -> {b._val(k)!r}")
    t = b.lire()
    if t is None:
        print("Lecture complète impossible (variables critiques muettes).")
        return
    avions = load_json(DATA_DIR / "avions.json")
    reconnus = [a["nom"] for a in avions if match_aircraft(a, t.titre, t.modele)]
    cible = next((a for a in avions if a["nom"] in reconnus), None)
    if cible:   # suivre les réservoirs de la fiche (nécessaire pour l'association du système modulaire)
        b.set_reservoirs_suivis([r["simvar"] for r in cible["reservoirs"]])
        t = b.lire() or t
    print(f"\n== Carburant : système {'MODULAIRE (FUELSYSTEM TANK …)' if b._moderne else 'hérité (FUEL TANK …)'} ==")
    for nom, var in b.reservoirs_detectes.items():
        print(f"  {nom:34} -> {var}")
    print("\n== Réservoirs (gallons / litres) ==")
    for name, gal in t.reservoirs_gal.items():
        print(f"  {name:34} {gal:7.2f} gal  {gal * LITRES_PAR_GALLON:7.1f} L")
    print("\n== Chargement (stations) ==")
    n = b._val("payload_n")
    print(f"  Nombre de stations : {n!r}")
    if isinstance(n, (int, float)):
        for i in range(1, int(n) + 1):
            nom = b._mk((f"PAYLOAD STATION NAME:{i}".encode(), b"String"), settable=False).value
            if isinstance(nom, bytes):
                nom = nom.decode("utf-8", errors="replace").strip("\x00 ")
            poids = b._mk((f"PAYLOAD STATION WEIGHT:{i}".encode(), b"Pounds"), settable=False).value
            print(f"  {i:2} {str(nom):30} {poids!r} lb")
    print(f"  Somme lue : {t.chargement_lb!r} lb · masse totale {t.masse_totale_lb!r} lb · masse max {t.masse_max_lb!r} lb")
    try:
        u = b._mk((b"UNITS OF MEASURE", b"Enum"), settable=False).value
        print(f"  UNITS OF MEASURE : {u!r} (0 impérial, 1 métrique/pieds, 2 métrique/mètres)")
    except Exception as e:
        print(f"  UNITS OF MEASURE : illisible ({e})")
    print(f"\nTitre : {t.titre!r}  Modèle ATC : {t.modele!r}")
    print("Avion(s) reconnu(s) :", reconnus or "aucun — ajouter un mot-clé dans data/avions.json")

    if "--ecrire" in sys.argv:
        print("\n== Test d'écriture ==")
        tanks = [r["simvar"] for r in cible["reservoirs"]] if cible else ["FUEL TANK LEFT MAIN QUANTITY"]
        for s in tanks:
            b.regler_reservoir(s, 5.0)
        heure = (int(t.zulu_s // 3600) + 3) % 24
        b.regler_heure(t.zulu_annee, max(1, t.zulu_jour_annee), heure)
        time.sleep(2)
        t2 = b.lire()
        for s in tanks:
            print(f"  {s}: demandé 5.00 gal, lu {t2.reservoirs_gal.get(s)}")
        print(f"  Heure zulu demandée {heure} h, lue {t2.zulu_s / 3600:.2f} h ; jour {t2.zulu_jour_annee}, mois {t2.zulu_mois}")
    b.fermer()


if __name__ == "__main__":
    main()
