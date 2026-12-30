"""Serveur FastAPI : API d'actions, WebSocket d'état, fichiers du front."""
import asyncio
import contextlib
import logging
import os
import re
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import social as soc
from .campaign import ErreurAction, MoteurCampagne
from .config import DATA_DIR, FIGE, SAVE_DIR, USER_DIR, VERSION, WEB_DIR, aerodromes_file
from . import i18n
from .data import load_catalogue, match_aircraft
from .geographie import SCHENGEN, donnees as geo_donnees, public as geo_public
from .fiche_avion import construire_fiche, enregistrer as enregistrer_avions, valider_fiche

log = logging.getLogger("tdm")


class Apercu(BaseModel):
    depart: str
    avion: str
    difficulte: str = "standard"
    boucle: list[list[float]] | None = None
    exclus: list[str] = []
    continent: str | None = None   # v0.10 : tour de continent (sinon tour du monde)
    etapes: int | None = None      # v0.10 : nombre d'étapes fixes voulu pour un tour de continent


class NouvelleCampagne(Apercu):
    sponsor_id: str
    pilote_nom: str = ""


class Valeur(BaseModel):
    id: str | None = None
    valeur: float | None = None
    actif: bool | None = None
    texte: str | None = None
    mode: str | None = None


class Rituel(BaseModel):
    destination: str | None = None
    meteo_live: bool = False


class Publication(BaseModel):
    capture_id: str
    legende: str = ""
    sponsorise: bool = False


class ProfilIG(BaseModel):
    nom: str
    pseudo: str
    bio: str = ""
    lien: str = ""
    avatar: str | None = None


class CmdMock(BaseModel):
    action: str
    icao: str | None = None
    valeur: str | float | None = None


def _svg_capture(cap):
    m = cap["meta"]
    lum = m.get("lumiere", "plein jour")
    ciel = {"nuit": ("#0b1430", "#1d2a55"), "aube / crépuscule": ("#3b2a5a", "#e07a4a"),
            "heure dorée": ("#f0a64a", "#f7d38a"), "plein jour": ("#4f8fc9", "#a9d1ee")}.get(lum, ("#4f8fc9", "#a9d1ee"))
    if m.get("meteo_dramatique"):
        ciel = ("#3a4048", "#6b737c")
    sol = "#2f4a2f" if m["au_sol"] else "#3a5a7a"
    horizon = 300 if m["au_sol"] else 360
    texte = f"{m['pays']} · {'au sol' if m['au_sol'] else str(round(m['alt_ft'])) + ' ft'} · {lum}"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 600" width="600" height="600">
<defs><linearGradient id="c" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{ciel[0]}"/><stop offset="1" stop-color="{ciel[1]}"/></linearGradient></defs>
<rect width="600" height="600" fill="url(#c)"/><rect y="{horizon}" width="600" height="{600 - horizon}" fill="{sol}"/>
<text x="24" y="570" font-family="sans-serif" font-size="22" fill="#fff" opacity=".85">Capture simulée — {texte}</text></svg>"""


def creer_app(mock=False):
    from .store import Store

    cat = load_catalogue(DATA_DIR, aerodromes_file())
    log.info("%d aérodromes chargés depuis %s (%d rejetés)", len(cat.aerodromes), cat.source_aerodromes, cat.rejetes)
    moteur = MoteurCampagne(cat, Store(SAVE_DIR))
    journal_tel = soc.JournalTelemetrie()
    surveillant = soc.SurveillantCaptures()
    if moteur.c:
        surveillant.regler(moteur.c["social"].get("dossier_captures"))
    if mock:
        from .sim.mock_backend import MockBackend
        sim = MockBackend()
        if moteur.c:
            p = moteur.c["position"]
            sim.lat, sim.lon = p["lat"], p["lon"]
    else:
        from .sim.simconnect_backend import SimConnectBackend
        sim = SimConnectBackend()

    clients: set[WebSocket] = set()
    etat = {"suivis": None, "n": 0, "connecte": False}

    def suivre_reservoirs():
        voulu = tuple(moteur.reservoirs_suivis()) if moteur.c else ()
        if voulu != etat["suivis"]:
            sim.set_reservoirs_suivis(list(voulu))
            etat["suivis"] = voulu
            if mock and moteur.c:
                av = moteur.avion()
                sim.conso_l_h, sim.croisiere_kt = av["conso_l_h"], av["vitesse_kt"]

    def pays_ici(tel):
        ad, _ = cat.aerodromes.nearest(tel.lat, tel.lon, 200)
        return ad.pays if ad else "??"

    def releve(tel):
        return {"lat": tel.lat, "lon": tel.lon, "alt_ft": tel.alt_ft, "hauteur_sol_ft": tel.hauteur_sol_ft, "au_sol": tel.au_sol,
                "vs_kt": tel.vs_kt, "phase": moteur.c["phase"], "pays": pays_ici(tel), "vent_kt": tel.vent_kt,
                "visibilite_m": tel.visibilite_m, "precip": tel.precip, "temp_c": tel.temp_c,
                "horloge": moteur.horloge_actuelle().isoformat(timespec="seconds")}

    async def executer(cmds):
        for cmd in cmds:
            try:
                if cmd[0] == "reservoir":
                    await asyncio.to_thread(sim.regler_reservoir, cmd[1], cmd[2])
                elif cmd[0] == "heure":
                    await asyncio.to_thread(sim.regler_heure, cmd[1], cmd[2], cmd[3], *(cmd[4:6]))
                elif cmd[0] == "minutes":   # correction des minutes seules (MSFS 2024 perd parfois les minutes)
                    await asyncio.to_thread(sim.evenement, "ZULU_MINUTES_SET", cmd[1])
                elif cmd[0] == "evenement":
                    await asyncio.to_thread(sim.evenement, cmd[1], cmd[2])
            except Exception as e:
                log.warning("Commande %s échouée : %s", cmd, e)

    async def boucle():
        while True:
            try:
                suivre_reservoirs()
                tel = await asyncio.to_thread(sim.lire)
                connecte = sim.connecte and tel is not None
                if connecte and not etat["connecte"]:
                    moteur.sim_reconnecte()
                etat["connecte"] = connecte
                await executer(moteur.tick(tel))
                etat["n"] += 1
                if tel is not None and moteur.active and etat["n"] % 4 == 0:
                    journal_tel.ajouter(tel, moteur.horloge_actuelle().isoformat(timespec="seconds"), moteur.c["phase"], pays_ici(tel))
                if etat["n"] % 8 == 0 and moteur.active:
                    for path, mtime in await asyncio.to_thread(surveillant.nouvelles):
                        moteur.ajouter_capture(path, journal_tel.chercher(mtime))
                if etat["n"] % 2 == 0 and clients:
                    snap = moteur.instantane()
                    snap["sim"] = {"nom": sim.nom, "connecte": connecte, "mock": mock, "avion": tel.titre if tel else None}
                    snap["captures_etat"] = surveillant.etat
                    morts = []
                    for ws in list(clients):
                        try:
                            await ws.send_json(snap)
                        except Exception:
                            morts.append(ws)
                    for ws in morts:
                        clients.discard(ws)
            except Exception:
                log.exception("Erreur dans la boucle")
            await asyncio.sleep(0.25)

    @contextlib.asynccontextmanager
    async def lifespan(app):
        task = asyncio.create_task(boucle())
        yield
        task.cancel()
        moteur.sauver()
        sim.fermer()

    app = FastAPI(title="Fly Around the World MSFS", lifespan=lifespan)

    @app.middleware("http")
    async def sans_cache(request, call_next):
        """Page et scripts toujours relus : après une mise à jour, le navigateur ne garde pas l'ancienne interface."""
        rep = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/web/"):
            rep.headers["Cache-Control"] = "no-cache"
        return rep

    def action(fn, *a, **kw):
        try:
            r = fn(*a, **kw)
        except ErreurAction as e:
            raise HTTPException(400, str(e))
        return {"ok": True, "resultat": r}

    def lire(fn, *a, **kw):
        try:
            return fn(*a, **kw)
        except ErreurAction as e:
            raise HTTPException(400, str(e))

    # ---------------------------------------------------------------- lancement
    # v0.8 : nom de lieu court d'un terrain (tableau des départs) : ville proche, sinon localité, sinon nom du terrain épuré
    _PREFIXES = re.compile(r"^(a[ée]rodrome|a[ée]roport|airport|airfield|aeroporto|aeropuerto|flugplatz|flughafen|piste d'atterrissage|piste|"
                           r"base a[ée]rienne|h[ée]liport|altiport|landing strip|airstrip)\s+(de la |de l'|des |du |de |d'|of )?", re.I)

    _GENERIQUE = re.compile(r"a[ée]rodrome|a[ée]roport|airport|airfield|aeroporto|aeropuerto|flugplatz|flughafen|piste|base|h[ée]liport|"
                            r"altiport|strip|field|ulm|terrain|club|private|priv[ée]|ranch|farm|ferme", re.I)
    _SUFFIXES = re.compile(r"\s+(international|intl|regional|r[ée]gional|municipal|county)\b.*$", re.I)

    @app.get("/api/lieux")
    def lieux(icaos: str = ""):
        from .systemes.ravitaillement import localites
        out = {}
        for icao in [x for x in icaos.upper().split(",") if x][:60]:
            ad = cat.aerodromes.get(icao)
            if ad is None:
                continue
            nom = (ad.nom or "").strip()
            if nom and not _GENERIQUE.search(nom):   # le nom du terrain est déjà un lieu (« Norwich », « Goose Bay »)
                lieu = _SUFFIXES.sub("", nom).strip() or nom
            else:
                v = ad.ville or localites().get(icao) or ad.bourg
                lieu = v[0] if v else (_PREFIXES.sub("", nom).strip() or nom or icao)
            out[icao] = {"lieu": lieu, "lon": round(ad.lon, 4)}   # lon : heure locale (fuseau solaire) des arrivées
        return out

    @app.get("/api/meteo")
    def meteo_terrain(icao: str):
        """METAR du terrain (ou de la station la plus proche), enregistré pour justifier un no-go ou un déroutement."""
        from . import meteo as met
        ad = cat.aerodromes.get((icao or "").upper())
        if ad is None or not moteur.active:
            return {}
        loc = moteur.heure_locale()
        demi = f"{loc.date()}-{loc.hour // 12}"
        d = met.obtenir(ad.icao, ad.lat, ad.lon, simulation=mock, jour_demi=demi)
        pos = moteur.c["position"]
        if d is not None and ad.icao != pos["icao"]:
            # TAF à l'heure d'arrivée estimée (météo réelle : en temps réel, comme celle du sim)
            import time as _t
            from .geo import haversine_nm as _hav
            eta = _t.time() + (_hav(pos["lat"], pos["lon"], ad.lat, ad.lon) / moteur.avion()["vitesse_kt"] + 0.25) * 3600
            d = dict(d, taf=met.prevision(ad.icao, eta, simulation=mock, jour_demi=demi, lat=ad.lat, lon=ad.lon))
        if d:
            moteur.enregistrer_meteo(ad.icao, d)
        return d or {}

    @app.get("/api/secours")
    def secours_liste():
        return moteur.store.liste_secours()

    @app.post("/api/secours/restaurer")
    def secours_restaurer(p: CmdMock):
        try:
            moteur.store.restaurer_secours(p.valeur or "")
        except (FileNotFoundError, ValueError):
            raise HTTPException(400, "Copie de secours introuvable ou illisible.")
        moteur.recharger()
        if moteur.c:
            surveillant.regler(moteur.c["social"].get("dossier_captures"))
        return {"ok": True}

    @app.post("/api/historique/effacer")
    def effacer_historique():
        moteur.store.effacer_historique()
        return {"ok": True}

    @app.post("/api/quitter")
    def quitter():
        """Sauvegarde la campagne puis arrête proprement le serveur (la fermeture du simulateur se fait à l'arrêt)."""
        moteur.sauver()
        log.info("Arrêt demandé depuis l'interface : campagne sauvegardée.")
        arret = getattr(app.state, "arreter", None) or (lambda: os._exit(0))
        threading.Timer(0.5, arret).start()   # laisse partir la réponse avant l'arrêt
        return {"ok": True}

    # ---------------------------------------------------------------- v0.10 : mises à jour (releases GitHub)
    @app.get("/api/maj")
    def maj_verifier(force: bool = False):
        from . import maj
        return maj.verifier(force)

    @app.post("/api/maj/installer")
    def maj_installer():
        from . import maj
        moteur.sauver()
        arret = getattr(app.state, "arreter", None) or (lambda: os._exit(0))
        try:
            return maj.installer(lambda: threading.Timer(1.0, arret).start())
        except Exception as e:
            raise HTTPException(400, str(e))

    @app.get("/api/meta")
    def meta():
        return {"avions": [a for a in cat.avions.values() if not a.get("retire")], "nb_aerodromes": len(cat.aerodromes), "source_aerodromes": cat.source_aerodromes,
                "rejetes": cat.rejetes, "mock": mock, "historique": moteur.store.historique(), "difficultes": moteur.difficultes,
                "version": VERSION, "exe": FIGE, "langue": i18n.langue(), "langues": i18n.LANGUES, "textes": i18n.textes(), "dossier_parties": str(SAVE_DIR),
                "descriptions_sponsors": moteur.sp_data.get("descriptions", {}),
                "douane": {"schengen": sorted(SCHENGEN), "territoires": geo_donnees().get("territoires_douaniers", [])}}

    # ---------------------------------------------------------------- import d'un avion depuis le sim
    import_avion = {"fiche": None}

    @app.get("/api/avion_sim")
    async def avion_sim():
        brut = await asyncio.to_thread(sim.lire_fiche)
        if not brut:
            raise HTTPException(400, "Simulateur non connecté : charger l'avion dans MSFS puis réessayer.")
        r = construire_fiche(brut, cat.avions.keys())
        import_avion["fiche"] = r["fiche"]
        connu = next((a for a in cat.avions.values() if not a.get("retire") and match_aircraft(a, brut.get("titre"), brut.get("modele"))), None)
        r["deja_connu"] = connu["nom"] if connu else None
        return r

    class FicheAvion(BaseModel):
        modifs: dict = {}

    @app.post("/api/avion_sim")
    def avion_sim_ajouter(p: FicheAvion):
        if not import_avion["fiche"]:
            raise HTTPException(400, "Lire d'abord l'avion chargé dans le simulateur.")
        try:
            f = valider_fiche(import_avion["fiche"], p.modifs, cat.avions.keys())
        except (ValueError, TypeError) as e:
            raise HTTPException(400, str(e))
        cat.avions[f["id"]] = f
        enregistrer_avions(cat.chemin_avions, cat.avions)
        import_avion["fiche"] = None
        log.info("Avion ajouté depuis le sim : %s (%s)", f["nom"], f["id"])
        return {"ok": True, "avion": f}

    class ModifAvion(BaseModel):
        id: str
        modifs: dict = {}

    @app.post("/api/avion/modifier")
    def avion_modifier(p: ModifAvion):
        av = cat.avions.get(p.id)
        if av is None or av.get("retire"):
            raise HTTPException(400, "Avion inconnu.")
        if moteur.active and moteur.c.get("avion_id") == p.id:
            raise HTTPException(400, "Avion utilisé par le tour en cours : fiche figée jusqu'à la fin du tour.")
        try:
            f = valider_fiche(av, p.modifs, nouvelle=False)
        except (ValueError, TypeError) as e:
            raise HTTPException(400, str(e))
        cat.avions[p.id] = f
        enregistrer_avions(cat.chemin_avions, cat.avions)
        log.info("Fiche avion modifiée : %s", p.id)
        return {"ok": True, "avion": f}

    # ---------------------------------------------------------------- images des followers stars (web/stars/<id>/)
    EXT_IMG = (".jpg", ".jpeg", ".png", ".webp")

    @app.get("/api/stars/images")
    def stars_images():
        """Par star : photo de profil (profil.jpg) et photos de sa page (01.jpg, 02.jpg…), avec horodatage anti-cache."""
        racine = WEB_DIR / "stars"
        out = {}
        if not racine.is_dir():
            return out
        for d in sorted(racine.iterdir()):
            if not d.is_dir():
                continue
            fichiers = sorted(f for f in d.iterdir() if f.is_file() and f.suffix.lower() in EXT_IMG)
            url = lambda f: f"/web/stars/{d.name}/{f.name}?v={int(f.stat().st_mtime)}"
            profil = next((url(f) for f in fichiers if f.stem.lower() == "profil"), None)
            photos = [url(f) for f in fichiers if f.stem.isdigit()]
            if profil or photos:
                out[d.name] = {"profil": profil, "photos": photos}
        return out

    @app.get("/api/sponsors/images")
    def sponsors_images():
        """Par sponsor (dossier web/sponsors/<nom-en-minuscules-avec-tirets>) : logo et signature, pour les courriers."""
        racine = WEB_DIR / "sponsors"
        out = {}
        if not racine.is_dir():
            return out
        for d in sorted(racine.iterdir()):
            if not d.is_dir():
                continue
            imgs = {f.stem.lower(): f"/web/sponsors/{d.name}/{f.name}?v={int(f.stat().st_mtime)}"
                    for f in d.iterdir() if f.is_file() and f.suffix.lower() in EXT_IMG + (".svg",)}
            out[d.name] = {"logo": imgs.get("logo"), "signature": imgs.get("signature")}
        return out

    # ---------------------------------------------------------------- v0.8 : photo de fond du panneau selon l'état
    # Une image par état (sol, rituel, vol, fin) dans web/fonds/<etat>.jpg|png|webp : un fichier déposé là remplace la photo
    # d'exemple. Sinon la photo d'exemple (Wikimedia Commons, licences libres : voir web/fonds/LISEZMOI.txt) est téléchargée
    # une fois puis gardée en cache (web/fonds en mode développement, %APPDATA%/FlyAroundTheWorld/fonds avec l'exe).
    FONDS_SOURCES = {
        "sol": "Civil_Air_Patrol_Cessna_172_on_flight_line.jpg",
        "rituel": "CAP_Pilot_Checks_Oil.JPG",
        "vol": "Instrument_Panel_of_a_Cessna_in_Tasmania,_jjron,_9.4.2005.jpg",
        "fin": "Cessna_182P.jpg",
    }
    fonds_cache = (USER_DIR / "fonds") if FIGE else (WEB_DIR / "fonds")
    fonds_verrou = threading.Lock()

    @app.get("/api/fond/{etat}")
    def fond(etat: str):
        if etat not in FONDS_SOURCES:
            raise HTTPException(404, "état inconnu")
        for d in (WEB_DIR / "fonds", fonds_cache):
            for ext in EXT_IMG:
                f = d / f"{etat}{ext}"
                if f.is_file():
                    return FileResponse(f, headers={"Cache-Control": "no-cache"})
        with fonds_verrou:
            cible = fonds_cache / f"{etat}.jpg"
            if not cible.is_file():
                import urllib.parse, urllib.request
                url = "https://commons.wikimedia.org/wiki/Special:FilePath/" + urllib.parse.quote(FONDS_SOURCES[etat]) + "?width=1280"
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": f"FlyAroundTheWorld/{VERSION} (MSFS companion app)"})
                    with urllib.request.urlopen(req, timeout=15) as r:
                        octets = r.read()
                    if len(octets) < 2000:
                        raise ValueError("réponse trop courte")
                    fonds_cache.mkdir(parents=True, exist_ok=True)
                    cible.write_bytes(octets)
                except Exception as e:   # hors ligne : pas de fond, le panneau reste uni
                    logging.getLogger(__name__).info("fond %s indisponible : %s", etat, e)
                    raise HTTPException(404, "fond indisponible")
        return FileResponse(cible, headers={"Cache-Control": "no-cache"})

    @app.get("/api/geographie")
    def geographie():
        return geo_public()

    durs_cache = [[a.icao, round(a.lat, 4), round(a.lon, 4), a.nom] for a in cat.aerodromes.by_icao.values() if a.dur]

    tous_cache = [[round(a.lat, 3), round(a.lon, 3)] for a in cat.aerodromes.by_icao.values()]

    @app.get("/api/aerodromes_tous")
    def aerodromes_tous():
        return tous_cache

    @app.get("/api/aerodromes_durs")
    def aerodromes_durs():
        return durs_cache

    @app.get("/api/pays")
    def pays(continent: str | None = None):
        return lire(moteur.pays_depart, continent or None)

    @app.get("/api/continents")
    def continents():
        return moteur.continents()

    @app.post("/api/apercu")
    def apercu(p: Apercu):
        return lire(moteur.apercu, p.depart.upper(), p.avion, p.difficulte, p.boucle, p.exclus, p.continent, p.etapes)

    @app.post("/api/campagne")
    def nouvelle(p: NouvelleCampagne):
        r = action(moteur.nouvelle, p.avion, p.depart.upper(), p.difficulte, p.sponsor_id, p.pilote_nom, p.boucle, p.exclus, p.continent)
        surveillant.regler(moteur.c["social"].get("dossier_captures"))
        if mock:
            pos = moteur.c["position"]
            sim.cmd("teleporter", lat=pos["lat"], lon=pos["lon"])
        return r

    @app.get("/api/route")
    def route():
        return moteur.c["route"] if moteur.c else None

    @app.get("/api/deroutements")
    def deroutements(lat: float | None = None, lon: float | None = None):
        return moteur.deroutements(lat, lon)

    @app.get("/api/destinations")
    def destinations():
        return moteur.destinations()

    @app.get("/api/comptes")
    def comptes():
        c = moteur.c
        return {"comptes": c["comptes"], "tresorerie": c["tresorerie"]} if c else {"comptes": [], "tresorerie": 0}

    @app.get("/api/passeport")
    def passeport():
        return moteur.passeport() if moteur.active else None

    @app.get("/api/calendrier")
    def calendrier(attente: int = 0):
        return moteur.calendrier(max(0, min(30, attente)))

    # ---------------------------------------------------------------- actions
    ACTIONS = {
        "abandon": lambda v: moteur.abandonner(),
        "itineraire": lambda v: moteur.choisir_itineraire(v.id),
        "partenaire": lambda v: moteur.signer_partenaire(v.id),
        "sponsor": lambda v: moteur.signer_sponsor(v.id),
        "carburant": lambda v: moteur.acheter_carburant(v.valeur),
        "repos": lambda v: moteur.se_reposer(int(v.valeur or 1)),
        "meteo/nogo": lambda v: moteur.nogo_meteo(),
        "avion/convoi": lambda v: moteur.affreter_convoi(),
        "avion/jerricans": lambda v: moteur.acheter_jerricans(int(v.valeur or 0)),
        "avion/jerricans_verser": lambda v: moteur.verser_jerricans(v.valeur),
        "avion/jerricans_abandon": lambda v: moteur.abandonner_jerricans_vides(),
        "pilote/village": lambda v: moteur.aller_au_village(int(v.valeur if v.valeur is not None else 6)),
        "pilote/auberge": lambda v: moteur.regler_nuit_village(v.actif),
        "pilote/soin": lambda v: moteur.soigner(v.id),
        "avion/changer": lambda v: moteur.changer_avion(v.id),
        "pause": lambda v: moteur.pause(int(v.valeur or 2)),
        "standing": lambda v: moteur.regler_standing(v.id),
        "rituel/annuler": lambda v: moteur.annuler_rituel(),
        "rituel/meteo": lambda v: moteur.declarer_meteo_live(v.actif),
        "rituel/chargement": lambda v: moteur.declarer_chargement(v.actif),
        "pilote/masse": lambda v: moteur.regler_masse_pilote(v.valeur),
        "reglages/unite_masse": lambda v: moteur.regler_unite_masse(v.id),
        "reglages/unite_carburant": lambda v: moteur.regler_unite_carburant(v.id),
        "attendre": lambda v: moteur.attendre_blocage(),
        "avion/inspection": lambda v: moteur.inspection(bool(v.actif)),
        "avion/reparer": lambda v: moteur.reparer(v.id, v.mode or "atelier"),
        "avion/entretien": lambda v: moteur.remise_en_etat(v.id),
        "avion/huile": lambda v: moteur.faire_huile(),
        "avion/acheter": lambda v: moteur.acheter_equipement(v.id),
        "avion/vendre": lambda v: moteur.vendre_equipement(v.id),
        "bureau/pret": lambda v: moteur.demander_pret(v.valeur),
        "bureau/sauvetage": lambda v: moteur.accepter_sauvetage() if v.actif else moteur.refuser_sauvetage(),
        "bureau/assurance": lambda v: moteur.regler_assurance(v.id, v.actif),
        "bureau/permis": lambda v: moteur.demander_permis(v.id, bool(v.actif)),
        "bureau/dedouanement": lambda v: moteur.demander_dedouanement(v.id),
        "passeport/presenter": lambda v: moteur.presenter_passeport(),
        "liquide/retrait": lambda v: moteur.retirer_liquide(v.valeur or 0),
        "liquide/change": lambda v: moteur.changer_liquide(),
        "sim/heure": lambda v: moteur.recaler_heure_sim(),
        "bureau/permis/attendre": lambda v: moteur.attendre_permis(v.id),
        "bureau/replanifier": lambda v: moteur.replanifier(),
        "bureau/renegocier": lambda v: moteur.renegocier(),
        "bureau/faillite": lambda v: moteur.declarer_faillite(),
        "social/dm/lire": lambda v: moteur.lire_dm(v.id),
        "courrier/lire": lambda v: moteur.lire_courrier(v.id),
        "social/suivre": lambda v: moteur.suivre_star(v.id),
        "social/supprimer": lambda v: moteur.supprimer_publication(v.id),
        "social/dm/aimer": lambda v: moteur.aimer_dm(v.id, v.texte),
        "social/dossier": lambda v: (moteur.regler_dossier_captures(v.texte or ""), surveillant.regler(v.texte or "")),
    }

    @app.post("/api/action/{nom:path}")
    def faire(nom: str, v: Valeur):
        if nom not in ACTIONS:
            raise HTTPException(404, "Action inconnue.")
        if nom == "social/dossier" and v.texte and not Path(v.texte.strip().strip('"')).is_dir():
            raise HTTPException(400, "Dossier introuvable.")
        if nom == "social/dossier":
            v.texte = (v.texte or "").strip().strip('"')
        return action(ACTIONS[nom], v)

    @app.post("/api/rituel")
    def rituel(p: Rituel):
        return action(moteur.demarrer_rituel, (p.destination or "").upper() or None, p.meteo_live)

    @app.post("/api/interruption")
    def interruption():
        r = action(moteur.declarer_interruption)
        if mock:
            pos = moteur.c["position"]
            sim.cmd("teleporter", lat=pos["lat"], lon=pos["lon"])
        return r

    @app.get("/api/social/apercu")
    def social_apercu(capture_id: str, sponsorise: bool = False, legende: str = ""):
        return lire(moteur.apercu_publication, capture_id, sponsorise, legende)

    @app.post("/api/social/choisir_dossier")
    def choisir_dossier():
        """Ouvre le sélecteur de dossier natif (le serveur tourne sur le PC du joueur) et surveille le dossier choisi."""
        import subprocess, sys
        actuel = (moteur.c or {}).get("social", {}).get("dossier_captures") or ""
        chemin = None
        try:
            if sys.platform.startswith("win"):
                ps = ("Add-Type -AssemblyName System.Windows.Forms;"
                      "$o=New-Object System.Windows.Forms.Form -Property @{TopMost=$true;ShowInTaskbar=$false};"
                      "$f=New-Object System.Windows.Forms.FolderBrowserDialog;"
                      "$f.Description='Dossier des captures MSFS';$f.ShowNewFolderButton=$false;"
                      f"$f.SelectedPath='{actuel.replace(chr(39), chr(39) * 2)}';"
                      "if($f.ShowDialog($o) -eq 'OK'){[Console]::OutputEncoding=[Text.Encoding]::UTF8;Write-Output $f.SelectedPath}")
                r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", ps], capture_output=True, timeout=600,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                chemin = r.stdout.decode("utf-8", errors="replace").strip() or None
            else:
                import tkinter
                from tkinter import filedialog
                root = tkinter.Tk(); root.withdraw(); root.attributes("-topmost", True)
                chemin = filedialog.askdirectory(initialdir=actuel or None, title="Dossier des captures MSFS") or None
                root.destroy()
        except Exception as e:  # pas d'interface graphique disponible
            raise HTTPException(500, f"Sélecteur de dossier indisponible : {e}")
        if not chemin:
            return {"ok": True, "resultat": None}   # annulé
        if not Path(chemin).is_dir():
            raise HTTPException(400, "Dossier introuvable.")
        r = action(moteur.regler_dossier_captures, chemin)
        surveillant.regler(chemin)
        return {"ok": True, "resultat": chemin}

    @app.post("/api/social/ouvrir_dossier")
    def ouvrir_dossier():
        """Ouvre le dossier des captures dans l'explorateur du PC (le serveur tourne sur la même machine)."""
        import os, subprocess, sys
        d = (moteur.c or {}).get("social", {}).get("dossier_captures") if moteur.c else None
        if not d or not Path(d).is_dir():
            raise HTTPException(400, "Dossier des captures non défini ou introuvable.")
        try:
            if sys.platform.startswith("win"):
                subprocess.Popen(["explorer", os.path.normpath(d)])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", d])
            else:
                subprocess.Popen(["xdg-open", d])
        except Exception as e:  # pas d'explorateur disponible
            raise HTTPException(500, f"Ouverture impossible : {e}")
        return {"ok": True}

    @app.post("/api/social/profil")
    def profil(p: ProfilIG):
        return action(moteur.modifier_profil, p.nom, p.pseudo, p.bio, p.lien, p.avatar)

    @app.post("/api/social/publier")
    def publier(p: Publication):
        return action(moteur.publier, p.capture_id, p.legende, p.sponsorise)

    @app.get("/api/social/export")
    def social_export():
        """Publications Altigram en une page HTML autonome (téléchargement)."""
        if not moteur.c:
            raise HTTPException(400, "Aucune campagne.")
        from .export_altigram import generer
        nom = re.sub(r"[^a-z0-9._-]", "", moteur.profil_ig()["pseudo"].lower()) or "altigram"
        return Response(generer(moteur, _svg_capture), media_type="text/html; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="altigram-{nom}.html"'})

    @app.get("/api/captures/{cid}/image")
    def capture_image(cid: str):
        cap = moteur.capture(cid)
        if cap is None:
            raise HTTPException(404)
        if cap.get("fichier") and Path(cap["fichier"]).exists():
            return FileResponse(cap["fichier"])
        return Response(_svg_capture(cap), media_type="image/svg+xml")

    # ---------------------------------------------------------------- bouchon
    @app.post("/api/mock")
    def cmd_mock(p: CmdMock):
        if not mock:
            raise HTTPException(400, "Mode bouchon inactif.")
        tel = moteur.tel
        if p.action == "capture":
            if tel is None or not moteur.active:
                raise HTTPException(400, "Pas de télémétrie.")
            moteur.ajouter_capture(None, releve(tel), virtuelle=True)
            return {"ok": True}
        if p.action == "panne":
            if not moteur.active or moteur.c["phase"] != "vol":
                raise HTTPException(400, "Uniquement en vol.")
            sys_ = str(p.valeur or "electrique")
            cmds = moteur._declencher_panne(sys_, tel)
            for c in cmds:
                sim.evenement(c[1], c[2])
            return {"ok": True}
        if p.action == "followers":
            moteur.c["social"]["followers"] += int(p.valeur or 500)
            moteur._stars_verifier()
            moteur.sauver()
            return {"ok": True}
        if p.action == "chargement_conforme":
            if not moteur.active:
                raise HTTPException(400, "Pas de campagne.")
            sim.cmd("chargement", valeur=moteur.chargement_attendu()["total_kg"] + float(p.valeur or 0))
            return {"ok": True}
        if p.action == "maladie":
            moteur.tomber_malade("infectieux", "légère")
            moteur.sauver()
            return {"ok": True}
        kw = {}
        if p.icao:
            ad = cat.aerodromes.get(p.icao)
            if ad is None:
                raise HTTPException(400, "Aérodrome inconnu.")
            kw = {"lat": ad.lat, "lon": ad.lon}
        if p.valeur is not None:
            kw["valeur"] = p.valeur
        sim.cmd(p.action, **kw)
        return {"ok": True}

    @app.websocket("/ws")
    async def ws(websocket: WebSocket):
        await websocket.accept()
        clients.add(websocket)
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            clients.discard(websocket)

    @app.get("/")
    def index():
        return FileResponse(WEB_DIR / "index.html")

    app.mount("/web", StaticFiles(directory=WEB_DIR), name="web")
    return app
