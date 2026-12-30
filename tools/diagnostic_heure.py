"""Diagnostic du réglage de l'heure dans MSFS (heures ET minutes) : à lancer avec MSFS ouvert, un avion au sol,
l'appli Fly Around the World fermée.

    python tools/diagnostic_heure.py

Essaie une à une plusieurs façons de régler les minutes (MSFS 2024 en ignore certaines) et affiche, pour chacune,
l'heure UTC lue dans le sim avant et après. Copier tout le texte affiché et l'envoyer : la méthode qui marche
sera retenue par l'appli.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.sim.simconnect_backend import SimConnectBackend  # noqa: E402

ATTENTE_S = 3


def heure(b):
    z = b._val("zulu_s")
    return None if z is None else int(z // 60) % 1440


def fmt(m):
    return "??:??" if m is None else f"{m // 60:02d}:{m % 60:02d}"


def local_min(b):
    """Minutes depuis minuit, heure locale du sim (LOCAL TIME), pour CLOCK_MINUTES_SET « minutes depuis minuit »."""
    try:
        from SimConnect.RequestList import Request
        r = Request((b"LOCAL TIME", b"Seconds"), b.sm, _time=0)
        v = r.value
        return None if v is None else int(v // 60) % 1440
    except Exception:
        return None


def essai(b, nom, envois):
    avant = heure(b)
    cible = (avant + 17) % 1440 if avant is not None else None
    for ev, val in envois(cible):
        b._event(ev)(int(val))
        time.sleep(1.0)
    time.sleep(ATTENTE_S)
    apres = heure(b)
    ok = apres is not None and cible is not None and abs(apres - cible) <= 1
    print(f"  {nom:58} avant {fmt(avant)}  visé {fmt(cible)}  après {fmt(apres)}  {'OK' if ok else '—'}")
    return ok


def main():
    b = SimConnectBackend()
    if not b.connecter():
        print("MSFS introuvable. Lance le sim et charge un vol.")
        return
    time.sleep(2)
    print(f"Heure UTC lue dans le sim : {fmt(heure(b))} · heure locale du sim : {fmt(local_min(b))}")
    print("\nChaque essai vise l'heure actuelle + 17 min :")
    resultats = {
        "A": essai(b, "A. ZULU_MINUTES_SET seul", lambda c: [("ZULU_MINUTES_SET", c % 60)]),
        "B": essai(b, "B. ZULU_HOURS_SET puis ZULU_MINUTES_SET", lambda c: [("ZULU_HOURS_SET", c // 60), ("ZULU_MINUTES_SET", c % 60)]),
        "C": essai(b, "C. ZULU_MINUTES_SET puis ZULU_HOURS_SET", lambda c: [("ZULU_MINUTES_SET", c % 60), ("ZULU_HOURS_SET", c // 60)]),
        "D": essai(b, "D. CLOCK_MINUTES_SET (minutes de l'heure)", lambda c: [("CLOCK_MINUTES_SET", c % 60)]),
    }
    lm = local_min(b)
    z = heure(b)
    if lm is not None and z is not None:
        decal = (lm - z) % 1440
        resultats["E"] = essai(b, "E. CLOCK_MINUTES_SET (minutes depuis minuit, heure locale)",
                               lambda c: [("CLOCK_MINUTES_SET", (c + decal) % 1440)])
        resultats["F"] = essai(b, "F. CLOCK_MINUTES_SET (minutes depuis minuit, UTC)", lambda c: [("CLOCK_MINUTES_SET", c)])
    print("\nMéthodes qui marchent :", ", ".join(k for k, v in resultats.items() if v) or "aucune")
    print("Copier ce texte et l'envoyer.")


if __name__ == "__main__":
    main()
