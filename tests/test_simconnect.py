"""Backend SimConnect sans MSFS : une fausse bibliothèque Python-SimConnect enregistre les requêtes créées."""
import sys
import types


class FausseRequete:
    creees = []

    def __init__(self, deff, sm, time=10, dec=None, settable=False, attemps=10):
        self.deff, self.time, self.settable = deff, time, settable
        self.value = 0.0
        FausseRequete.creees.append(self)


def installer_fausse_lib(monkeypatch):
    sc = types.ModuleType("SimConnect")
    sc.SimConnect = lambda: object()
    rl = types.ModuleType("SimConnect.RequestList")
    rl.Request = FausseRequete
    monkeypatch.setitem(sys.modules, "SimConnect", sc)
    monkeypatch.setitem(sys.modules, "SimConnect.RequestList", rl)
    FausseRequete.creees = []


def test_variables_lentes_relues_moins_souvent(monkeypatch):
    installer_fausse_lib(monkeypatch)
    from app.sim.simconnect_backend import LENTES, PERIODE_LENTE_MS, SimConnectBackend, VARS
    b = SimConnectBackend(periode_ms=200)
    b._fil_hf = object()          # pas de fil de lecture rapide pendant le test
    assert b.connecter()
    periodes = {k: b._req[k].time for k in VARS}
    for k in VARS:
        assert periodes[k] == (PERIODE_LENTE_MS if k in LENTES else 200), k
    # position, vitesse, moteur et sol restent lus rapidement
    for k in ("lat", "lon", "alt_ft", "au_sol", "vz_fpm", "moteur", "zulu_s"):
        assert periodes[k] == 200
