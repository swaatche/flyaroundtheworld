"""Interface commune aux backends simulateur."""
from dataclasses import asdict, dataclass, field


@dataclass
class Telemetry:
    titre: str = ""
    modele: str = ""
    lat: float = 0.0
    lon: float = 0.0
    alt_ft: float = 0.0
    hauteur_sol_ft: float = 0.0
    au_sol: bool = True
    vs_kt: float = 0.0               # vitesse sol (kt)
    ias_kt: float = 0.0
    vz_fpm: float = 0.0              # vitesse verticale
    g: float = 1.0
    moteur: bool = False
    rpm: float = 0.0
    temps_abs_s: float = 0.0         # ABSOLUTE TIME : avance avec l'accélération du sim
    taux_sim: float = 1.0
    slew: bool = False
    pause: bool = False              # simulateur en pause (événements « Paused / Unpaused » de SimConnect)
    crash: bool = False
    zulu_s: float = 0.0
    zulu_jour_annee: int = 0
    zulu_mois: int = 0
    zulu_annee: int = 0
    reservoirs_gal: dict = field(default_factory=dict)   # simvar -> gallons
    touchdown_vz_fpm: float | None = None
    toucher_vs_fpm: float | None = None   # vitesse verticale au dernier instant en l'air, échantillonnée vite (≈ 30 ms) en courte finale
    huile_temp_f: float | None = None
    cht_f: float | None = None
    map_inhg: float | None = None    # pression d'admission (moteurs à pistons)
    rpm_max_sim: float | None = None  # régime maximal de l'avion chargé (MAX RATED ENGINE RPM)
    volets_survitesse: bool | None = None   # FLAP SPEED EXCEEDED : volets sortis au-delà de leur vitesse limite
    survitesse: bool | None = None          # OVERSPEED WARNING : vitesse au-delà de la VNE
    volets_index: int | None = None
    volets_positions: int | None = None
    pa_actif: bool = False
    temp_c: float | None = None
    vent_kt: float | None = None
    visibilite_m: float | None = None
    precip: int | None = None
    cap_deg: float | None = None      # cap vrai de l'avion (orientation de l'icône sur la carte)
    chargement_lb: float | None = None   # somme des stations de chargement (pilote, passagers, bagages)
    masse_totale_lb: float | None = None
    masse_max_lb: float | None = None
    carburant_source: str = ""       # variables lues pour les réservoirs (« total », « quantite », « herite ») : un total
                                     # n'est comparable qu'à un autre total lu de la même façon

    def to_dict(self):
        return asdict(self)


class SimBackend:
    nom = "abstrait"

    @property
    def connecte(self) -> bool:
        raise NotImplementedError

    def connecter(self) -> bool:
        raise NotImplementedError

    def set_reservoirs_suivis(self, simvars: list[str]):
        """Réservoirs à lire (dépend de l'avion de campagne)."""
        raise NotImplementedError

    def lire(self) -> Telemetry | None:
        raise NotImplementedError

    def lire_fiche(self) -> dict | None:
        """Caractéristiques brutes de l'avion chargé (voir fiche_avion.construire_fiche)."""
        return None

    def regler_reservoir(self, simvar: str, gallons: float):
        raise NotImplementedError

    def regler_heure(self, annee: int, jour_annee: int, heure_zulu: int, minute_zulu: int | None = None, secondes_zero: bool = False):
        raise NotImplementedError

    def evenement(self, nom: str, valeur: int = 0):
        """Événement SimConnect (pannes natives, FLAPS_SET, AUTOPILOT_OFF…)."""
        raise NotImplementedError

    def fermer(self):
        pass
