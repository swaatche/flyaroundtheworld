"""Lancement : python run.py [--mock] [--port 8765] [--sans-navigateur]

--mock            : simulateur bouchon, pour tester sans MSFS (et sans Windows).
--sans-navigateur : ne pas ouvrir la page automatiquement.
"""
import argparse
import logging
import threading
import webbrowser

import uvicorn

from app.server import creer_app

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--mock", action="store_true", help="simulateur bouchon")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--sans-navigateur", action="store_true", help="ne pas ouvrir le navigateur")
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    app = creer_app(mock=a.mock)
    url = f"http://localhost:{a.port}"
    print(f"\n  Fly Around the World : {url}   (Ctrl+C pour arrêter)\n")
    if not a.sans_navigateur:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    serveur = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=a.port, log_level="warning"))
    app.state.arreter = lambda: setattr(serveur, "should_exit", True)   # bouton « Quitter » de l'interface
    serveur.run()
    print("\n  Fly Around the World : partie sauvegardée, serveur arrêté.\n")
