"""§6 Bibliothèque d'objectifs (fichier de données), attribution, évaluation · §5.3 records · §4.2 spécialisations."""
import random
from datetime import date, datetime, timedelta

from ..config import TOLERANCES
from ..i18n import t
from ..geo import elevation_soleil, haversine_nm

CIBLE_DIFF = {"prudent": 1.5, "direct": 2.5, "audacieux": 3.8}
# Fourchette de difficulté imposée par profil d'itinéraire (§2.3, §6.4). Les défis de stars y échappent.
PLAGE_DIFF = {"prudent": (1, 2), "direct": (2, 3), "audacieux": (3, 5)}
NIVEAU = {"decouverte": 0, "standard": 1, "expedition": 2, "pionnier": 3}
MARQUEURS = {"equateur": "l'équateur", "cercle_polaire": "le cercle polaire", "ligne_date": "la ligne de changement de date"}
TAGS_CAT = {"precision": "Précision", "endurance": "Endurance", "chrono": "Endurance", "science": "Science", "media": "Média",
            "photo": "Média", "escale": "Brousse", "technique": "Précision", "protocolaire": "Média"}



# « à l'aéroport de X », « à la piste d'atterrissage de Y », « à Z » : nom d'aérodrome intégré dans une phrase
_ARTICLES = {"aéroport": "l'", "aérodrome": "l'", "aéro": "l'", "héliport": "l'", "hydrobase": "l'", "altiport": "l'",
             "piste": "la ", "base": "la ", "station": "la "}


def lieu_a(nom):
    nom = (nom or "").strip()
    premier = nom.split(" ")[0].split("'")[0].lower() if nom else ""
    if premier == "comté":
        return f"à l'aérodrome du {nom[0].lower()}{nom[1:]}"
    art = _ARTICLES.get(premier)
    if art is None:
        return f"à {nom}"
    return f"à {art}{nom[0].lower()}{nom[1:]}"

class ObjectifsMixin:
    # ------------------------------------------------------------ attribution
    def _leg_designe(self, opt):
        return 2 if opt["legs"] >= 2 else 1

    def _resoudre(self, tpl, opt, seg, spec=None, rng=random):
        spec = spec or {}
        cond = dict(tpl["condition"], **{k: v for k, v in spec.items() if k in ("fpm", "n", "jours", "minutes", "pct", "max_ft", "cible", "leg")})
        t = cond["type"]
        B = seg["vers"]
        stops = opt["etapes"][:-1]
        v = {"B": B, "fpm": cond.get("fpm"), "n": cond.get("n"), "pct": cond.get("pct"), "minutes": cond.get("minutes"),
             "jours": cond.get("jours"), "max_ft": cond.get("max_ft")}
        if t == "escale":
            cands = ([e for e in stops if e["icao"] == cond["cible"]] if cond.get("cible")
                     else [e for e in stops if (e["carburant"] if cond["selection"] == "carburant" else not e["dur"])])
            if not cands:
                return None
            x = rng.choice(cands)
            cond["cible"] = x["icao"]
            v.update(cible=x["icao"], cible_nom=x["nom"], cible_a=lieu_a(x["nom"]))
        elif t == "endurance":
            n = opt["jours"] + cond.get("marge_j", 0)
            lim = (date.fromisoformat(seg["debut_local"]) + timedelta(days=n - 1)).isoformat()
            cond["date_limite"] = lim
            v.update(jours=n, date=f"{lim[8:10]}/{lim[5:7]}")
        elif t == "fenetre_arrivee":
            h = rng.choice([9, 10, 14, 15])
            cond["h1"], cond["h2"] = h, h + 2
            # v0.8 : l'équipe TV vient le jour annoncé de l'étape (planning public), comme la presse et les fans
            cond["date"] = self._date_fenetre(seg, cond)
            v.update(h1=h, h2=h + 2, date_tv=f"{cond['date'][8:10]}/{cond['date'][5:7]}" if cond["date"] else "")
        elif t == "sobriete":
            cond["litres"] = round(opt["carburant_estime_l"] * cond.get("facteur", 0.95))
            v["litres"] = cond["litres"]
        elif t in ("sondage", "vent_niveau", "chrono"):
            if opt["legs"] < 2 and t != "chrono":
                return None
            cond["leg"] = cond.get("leg") or self._leg_designe(opt)
            v["leg"] = cond["leg"]
            # Le leg désigné est rattaché à son tronçon : sauter son escale d arrivée fait échouer l objectif ; sauter son escale de départ est toléré.
            cond["de"] = seg["de"] if cond["leg"] == 1 else opt["etapes"][cond["leg"] - 2]["icao"]
            cond["vers"] = opt["etapes"][cond["leg"] - 1]["icao"]
            if t == "chrono":
                leg_nm = opt["etapes"][cond["leg"] - 1]["leg_nm"]
                cond["minutes"] = round(leg_nm / self.avion()["vitesse_kt"] * 60 * cond.get("marge", 1.1) + 8)
                cond["leg_nm"] = leg_nm
                v["minutes"] = cond["minutes"]
            if t == "sondage" and cond["max_ft"] > 10000 and not self.a_equipement("oxygene"):
                return None
        elif t == "marqueur":
            if not opt["marqueurs"]:
                return None
            cond["marqueur"] = opt["marqueurs"][0]
            v["marqueur"] = MARQUEURS[cond["marqueur"]]
        elif t == "likes_cumules":
            cond["n"] = max(cond.get("minimum", 100), round(self.c["social"]["followers"] * cond.get("facteur_followers", 0.5), -1))
            v["n"] = cond["n"]
        elif t == "photos_sous_etapes" and len(stops) > 6:
            return None
        elif t == "photo_star":
            pass
        titre = spec.get("titre") or tpl["titre"]
        texte = spec.get("texte") or tpl["texte"]
        fmt = {k: ("" if val is None else val) for k, val in v.items()}
        gen = self.diff["generosite"]
        bonus = 1.0
        rel = self.c.get("relations", {})
        if tpl["categorie"] == "media" and (rel.get("media") or self.c["social"]["followers"] >= 10000):
            bonus *= 1.15
        if opt["id"] == "audacieux" and any(cl["type"] == "audace" for cl in (self.c["sponsor"] or {}).get("clauses", [])):
            bonus *= 1.15
        crs = seg["crs"]
        return {"id": tpl["id"], "categorie": tpl["categorie"], "famille": tpl["famille"],
                "emetteur": spec.get("emetteur") or tpl["emetteur"], "star": spec.get("star"),
                "titre": titre.format(**fmt),
                "texte": texte.format(**fmt) + (f" Tronçon {cond['de']} → {cond['vers']}." if cond.get("vers") else ""), "condition": cond, "portee": tpl.get("portee", "itineraire"),
                "chronometre": tpl.get("chronometre", False), "difficulte": tpl["difficulte"],
                "recompense_eur": int(round(crs * tpl["recompense_crs"] * gen * bonus * (1.15 if spec.get("star") else 1), -1)),
                "recompense_notoriete": tpl.get("notoriete", 1), "recompense_serieux": tpl.get("serieux", 0),
                "echec": tpl.get("echec", {"serieux": -3, "moral": -5})}

    def _date_fenetre(self, seg, cond):
        """Jour de l'équipe TV : celui noté dans l'objectif, sinon la date annoncée de l'étape fixe du segment."""
        if cond.get("date"):
            return cond["date"]
        pl = self.c.get("planning") or []
        i = seg.get("index") if seg else None
        return pl[i]["date"] if i is not None and i < len(pl) else None

    def _eligible(self, tpl, opt):
        el = tpl.get("eligibilite", {})
        if el.get("profils") and opt["id"] not in el["profils"]:
            return False
        if el.get("marqueur") and not opt["marqueurs"]:
            return False
        if el.get("followers_min") and self.c["social"]["followers"] < el["followers_min"]:
            return False
        # v0.8 : au-dessus des terres seulement (repères au sol), pas sur un itinéraire avec une traversée maritime
        if el.get("traversee_max_nm") is not None and (opt.get("traversee_nm") or 0) > el["traversee_max_nm"]:
            return False
        return True

    def _poids(self, tpl, opt):
        w = 1.0
        tags = self.c.get("tags", {})
        tag = TAGS_CAT.get(tpl["categorie"])
        if tag:
            w *= 1 + 0.15 * min(5, tags.get(tag, 0))
        rel = self.c.get("relations", {})
        for k in ("media", "science", "protocolaire"):
            if rel.get(k) and tpl["categorie"] == k:
                w *= 2
        if tpl["categorie"] == "media" and self.c["social"]["followers"] >= 10000:
            w *= 1.5
        sp = self.c.get("sponsor") or {}
        types = [cl["type"] for cl in sp.get("clauses", [])] if sp.get("actif") else []
        if "publications" in types and tpl["condition"]["type"] == "posts_sponsorises":
            w *= 3
        if "securite" in types and tpl["categorie"] == "precision":
            w *= 2
        if "delai" in types and tpl["categorie"] == "endurance":
            w *= 2
        cible = CIBLE_DIFF[opt["id"]] + 0.3 * NIVEAU.get(self.c["difficulte"], 1)
        return w / (1 + abs(tpl["difficulte"] - cible))

    def _attribuer_objectifs(self, seg):
        lib = {t["id"]: t for t in self.objectifs_data}
        rng = random.Random(f"{self.c['id']}-{seg['index']}-obj")
        pris = set()
        # 1. défis de stars
        for s, st, d in self.defis_en_attente():
            spec = d["spec"]
            if spec.get("lieux") not in (None, "etape"):
                # défi à lieu réel : seulement sur l'itinéraire qui passe par le lieu choisi à l'ouverture du segment
                lieu = d.get("lieu") if (d.get("lieu") or {}).get("seg") == seg["index"] else None
                o = next((o for o in seg["options"] if lieu and lieu["icao"] in (o.get("lieux") or []) and not o.get("objectif")), None)
                obj = self._objectif_lieu(s, d, lieu, o, seg, lib, rng) if o else None
                if not obj:
                    d["propose"] = False
                    continue
                obj["citation"] = lieu["message"]   # la phrase d'incitation envoyée sur Altigram
                o["objectif"] = obj
                pris.add(obj["categorie"])
                d["propose"] = True
                d["echeance"] = max(d["echeance"], (date.fromisoformat(o["arrivee_estimee"]) + timedelta(days=2)).isoformat())
                cle = f"{seg['index']}-{lieu['icao']}"
                if d.get("annonce") != cle:   # l'influenceur annonce le lieu une seule fois par segment
                    d["annonce"] = cle
                    self._message_star(s["id"], f"« {lieu['message']} »", 2)
                continue
            base = spec["base"]
            tpl = lib.get(base) or {"id": "photo_star", "categorie": "photo", "famille": "actif", "emetteur": s["nom"], "titre": "", "texte": "",
                                     "condition": {"type": "photo_star", **d["spec"].get("conditions", {})}, "difficulte": 3,
                                     "recompense_crs": 0.30, "notoriete": 4}
            opts = [o for o in seg["options"] if not o.get("objectif") and (base not in lib or self._eligible(tpl, o))] or \
                   [o for o in seg["options"] if not o.get("objectif")]
            for o in opts:
                obj = self._resoudre(tpl, o, seg, dict(spec, emetteur=s["nom"], star=s["id"]), rng)
                if obj:
                    if d.get("message"):
                        obj["citation"] = d["message"]
                    o["objectif"] = obj
                    pris.add(obj["categorie"])
                    d["propose"] = True
                    break
        # 2. le reste, par éligibilité, poids, variété
        for o in seg["options"]:
            if o.get("objectif"):
                continue
            lo, hi = PLAGE_DIFF.get(o["id"], (1, 5))
            elig = [t for t in self.objectifs_data if t["categorie"] not in pris and self._eligible(t, o)]
            dans = [t for t in elig if lo <= t["difficulte"] <= hi]
            # Repli seulement si la fourchette est vide (variété épuisée) : le plus proche de la fourchette
            if not dans and elig:
                ecart = lambda t: max(lo - t["difficulte"], t["difficulte"] - hi, 0)
                m = min(ecart(t) for t in elig)
                dans = [t for t in elig if ecart(t) == m]
            cands = [(tpl, self._poids(tpl, o)) for tpl in dans]
            obj = None
            while cands and not obj:
                tpl = rng.choices([c[0] for c in cands], weights=[c[1] for c in cands])[0]
                obj = self._resoudre(tpl, o, seg, rng=rng)
                cands = [c for c in cands if c[0]["id"] != tpl["id"]]
            if not obj:
                obj = {"id": "aucun", "categorie": "aucun", "famille": "passif", "emetteur": "—", "titre": "Pas d'objectif particulier",
                       "texte": "Rejoindre l'étape fixe.", "condition": {"type": "aucun"}, "portee": "itineraire", "difficulte": 1,
                       "chronometre": False, "recompense_eur": 0, "recompense_notoriete": 0, "recompense_serieux": 0, "echec": {}}
            o["objectif"] = obj
            pris.add(obj["categorie"])

    def _objectif_lieu(self, s, d, lieu, o, seg, lib, rng):
        """Objectif d'un défi à lieu : la condition d'origine du défi, plus l'escale au lieu (ou une photo en vol du site)."""
        spec, H = d["spec"], lieu["icao"]
        base = spec["base"]
        if base == "escale_lieu":   # le lieu est le défi lui-même (escale)
            tpl = {"id": "escale_lieu", "categorie": "protocolaire", "famille": "actif", "emetteur": s["nom"], "titre": "", "texte": "",
                   "condition": {"type": "escale", "selection": "lieu"}, "portee": "itineraire", "difficulte": 2,
                   "recompense_crs": 0.32, "notoriete": 3, "serieux": 2}
        else:
            tpl = lib.get(base) or {"id": "photo_star", "categorie": "photo", "famille": "actif", "emetteur": s["nom"], "titre": "", "texte": "",
                                    "condition": {"type": "photo_star", **spec.get("conditions", {})}, "difficulte": 3,
                                    "recompense_crs": 0.30, "notoriete": 4}
        ty = tpl["condition"]["type"]
        extra = {"emetteur": s["nom"], "star": s["id"]}
        if ty == "escale":
            extra["cible"] = H
        if ty in ("sondage", "vent_niveau", "chrono"):   # le leg désigné est celui qui mène au lieu
            extra["leg"] = next((k + 1 for k, e in enumerate(o["etapes"]) if e["icao"] == H), None)
        if base == "escale_lieu":
            extra["texte"] = ""   # l'accroche du lieu dit tout
        obj = self._resoudre(tpl, o, seg, dict(spec, **extra), rng)
        if not obj:
            return None
        site = lieu.get("site")
        if ty == "photo_star" and site:
            obj["condition"]["site"] = site   # la photo du défi doit être prise au-dessus du site
        obj["condition"]["lieu"] = {"icao": H, "nom": lieu["nom"], "site": site, "arrivee": lieu["arrivee"]}
        obj["titre"] = f"{obj['titre']} · {lieu['nom']}"
        ajout = (t("lieu.texte_site", accroche=lieu["accroche"], icao=H, rayon=site["rayon_nm"]) if site
                 else t("lieu.texte_escale", accroche=lieu["accroche"], icao=H))
        obj["texte"] = (obj["texte"] + " " + ajout).strip()
        return obj

    def _lieu_atteint(self, obj, ad=None, post=None):
        """Escale faite au lieu (ad) ou photo en vol publiée au-dessus du site (post) : noté, et l'influenceur réagit."""
        lieu = (obj or {}).get("condition", {}).get("lieu")
        if not lieu or obj.get("lieu_fait") or obj.get("statut") == "echoue":
            return
        if lieu.get("site"):
            si = lieu["site"]
            if post is None or post.get("capture_au_sol") or haversine_nm(post["lat"], post["lon"], si["lat"], si["lon"]) > si["rayon_nm"]:
                return
        elif ad is None or ad.icao != lieu["icao"]:
            return
        obj["lieu_fait"] = True
        if obj.get("star"):
            self._message_star(obj["star"], f"« {lieu['arrivee']} »", 2)

    def _injecter_defi_si_possible(self):
        seg = self.c.get("segment")
        if not seg or seg.get("choix") or self.c["phase"] != "sol":
            return
        self._regenerer_options_lieux(seg)
        for o in seg["options"]:
            o.pop("objectif", None)
        self._attribuer_objectifs(seg)

    # ------------------------------------------------------------ suivi
    def _obj(self):
        seg = self.c.get("segment")
        return seg.get("objectif") if seg else None

    def _echouer(self, obj, detail):
        if obj and obj["statut"] in ("en_cours", "differe"):
            obj["statut"], obj["detail"] = "echoue", detail
            self._journal(f"Objectif manqué : {obj['titre']} ({detail}).", "alerte")
            self._moral(-4)
            if obj.get("star"):
                self._resultat_defi(obj["star"], False)

    def _obj_toucher(self, vz, ad_icao):
        obj = self._obj()
        if obj and obj["statut"] == "en_cours" and obj["condition"]["type"] == "touchers_max" and abs(vz) > obj["condition"]["fpm"] * TOLERANCES["fpm"]:
            self._echouer(obj, f"toucher à {abs(vz):.0f} fpm")

    def _obj_triche(self, code):
        obj = self._obj()
        if obj and obj["statut"] == "en_cours":
            self._echouer(obj, f"anti-triche : {code}")
        self._jauge("serieux", -5)
        self.bu["exclusion_assurance"] = True

    def _obj_fin_leg(self, leg, ad, deroute_injustifie, interrompu):
        seg = self.c.get("segment")
        obj = self._obj()
        if ad is not None:
            self._lieu_atteint(obj, ad=ad)   # escale au lieu d'un défi d'influenceur
        if not seg or not obj or obj["statut"] != "en_cours":
            return
        cond = obj["condition"]
        n = seg["suivi"]["legs"]  # déjà incrémenté
        if cond["type"] == "escale" and ad.icao == cond.get("cible"):
            obj["statut"], obj["detail"] = "reussi", f"Escale faite à {ad.icao}."
            self._journal(f"Objectif rempli : {obj['titre']}.", "succes")
        if deroute_injustifie:
            self._echouer(obj, "déroutement non justifié")
            return
        if obj["portee"] == "leg" and cond.get("vers"):
            opt = self.option_choisie()
            etapes = [e["icao"] for e in opt["etapes"]] if opt else []
            if ad.icao == cond["vers"]:
                # arrivée à l'escale de l'objectif : on évalue ce leg, même s'il part d'avant (escale de départ du
                # tronçon sautée) — tolérance : sauter l'escale précédente ne fait pas perdre l'objectif
                if leg["de"] != cond["de"]:
                    self._journal(f"Objectif : {cond['de']} sautée, le leg {leg['de']} → {ad.icao} compte pour le tronçon.")
            elif ad.icao in etapes and cond["vers"] in etapes and etapes.index(ad.icao) >= etapes.index(cond["vers"]):
                self._echouer(obj, f"tronçon {cond['de']} → {cond['vers']} sauté")
                return
            else:
                return  # déroutement ou leg avant le tronçon : rien à évaluer
        if obj["portee"] == "leg" and (cond.get("vers") or n == cond.get("leg")):
            if interrompu:
                self._echouer(obj, "vol interrompu")
                return
            c_eval = cond
            if cond["type"] == "chrono" and cond.get("vers") and leg["de"] != cond.get("de") and leg["distance_nm"] > 0:
                # escale de départ sautée : leg plus long, le temps accordé est recalculé sur la distance réellement volée
                c_eval = dict(cond, minutes=round(leg["distance_nm"] / self.avion()["vitesse_kt"] * 60 * cond.get("marge", 1.1) + 8))
            ok, detail = self._eval_leg(c_eval, leg)
            if ok:
                obj["statut"], obj["detail"] = "reussi", detail
                self._journal(f"Objectif rempli : {obj['titre']}.", "succes")
            else:
                self._echouer(obj, detail)

    def _eval_leg(self, cond, leg):
        alts = leg.get("altis", [])
        t = cond["type"]
        if t == "chrono":
            ok = leg["secondes_sim"] <= cond["minutes"] * 60 * TOLERANCES["pct"] and leg["taux_max"] <= 1.01
            return ok, f"{leg['secondes_sim'] / 60:.0f} min" + ("" if leg["taux_max"] <= 1.01 else ", accélération utilisée")
        if t == "sondage":
            manquants = []
            for p in range(cond["palier"], cond["max_ft"] + 1, cond["palier"]):
                if not self._tenue(alts, lambda a, p=p: abs(a - p) <= 200, cond.get("tenue_s", 60), TOLERANCES["palier_trou_s"]):
                    manquants.append(p)
            return (not manquants), ("Tous les paliers tenus." if not manquants else f"Paliers manqués : {', '.join(str(x) for x in manquants)} ft")
        if t == "vent_niveau":
            best = self._plus_long_palier(alts, max(cond.get("tol_ft", 100), TOLERANCES["vent_tol_ft"]))
            return best >= cond["minutes"] * 60, f"Palier le plus long : {best / 60:.0f} min"
        return False, ""

    @staticmethod
    def _tenue(alts, pred, duree, trou_s=0):
        """Condition tenue `duree` secondes d'affilée ; une sortie de moins de `trou_s` secondes ne remet pas à zéro."""
        debut = hors = None
        for t, a, sol in alts:
            if not sol and pred(a):
                debut = t if debut is None else debut
                hors = None
                if t - debut >= duree:
                    return True
            elif debut is not None:
                hors = t if hors is None else hors
                if sol or t - hors >= trou_s:
                    debut = hors = None
        return False

    @staticmethod
    def _plus_long_palier(alts, tol):
        pts = [(t, a) for t, a, sol in alts if not sol]
        # écarts brefs ignorés : filtre médian sur 3 relevés (un relevé toutes les 5 s, soit moins de 10 s hors palier)
        if len(pts) >= 3:
            pts = [pts[0]] + [(pts[i][0], sorted((pts[i - 1][1], pts[i][1], pts[i + 1][1]))[1]) for i in range(1, len(pts) - 1)] + [pts[-1]]
        best = 0.0
        for i in range(len(pts)):
            lo = hi = pts[i][1]
            for j in range(i, len(pts)):
                lo, hi = min(lo, pts[j][1]), max(hi, pts[j][1])
                if hi - lo > 2 * tol:
                    break
                best = max(best, pts[j][0] - pts[i][0])
        return best

    def _eval_etape(self, seg, dernier_toucher):
        """Évaluation finale à l'arrivée sur l'étape fixe."""
        obj = seg.get("objectif")
        if not obj or obj["statut"] != "en_cours":
            return obj
        s = seg["suivi"]
        cond = obj["condition"]
        t = cond["type"]
        loc = self.heure_locale()
        posts = s.get("posts", [])
        opt = self.option_choisie()
        r = None
        if t == "escale":
            r = (False, f"pas d'escale à {cond['cible']}")
        elif t == "touchers_max":
            r = (True, f"{len(s['touchers'])} touchers sous {cond['fpm']} fpm")
        elif t == "toucher_etape_max":
            r = (dernier_toucher is not None and abs(dernier_toucher) <= cond["fpm"] * TOLERANCES["fpm"], f"toucher à {abs(dernier_toucher or 0):.0f} fpm")
        elif t == "endurance":
            r = (loc.date().isoformat() <= cond["date_limite"], f"arrivée le {loc.strftime('%d/%m')}")
        elif t == "fenetre_arrivee":
            mn, tol = loc.hour * 60 + loc.minute, TOLERANCES["fenetre_min"]
            jour = self._date_fenetre(seg, cond)
            bon_jour = not jour or loc.date().isoformat() == jour
            r = (bon_jour and cond["h1"] * 60 - tol <= mn < cond["h2"] * 60 + tol,
                 f"arrivée le {loc.strftime('%d/%m')} à {loc.strftime('%H:%M')} locale" + ("" if bon_jour else f" (équipe TV attendue le {jour[8:10]}/{jour[5:7]})"))
        elif t == "sobriete":
            r = (s["carburant_l"] <= cond["litres"] * TOLERANCES["pct"], f"{self.fmt_vol(s['carburant_l'])} consommés")
        elif t == "regime_eco":
            moy = s["rpm_somme"] / s["rpm_t"] if s.get("rpm_t") else 0
            pct = 100 * moy / self.avion()["rpm_max"] if moy else 0
            r = (s.get("rpm_t", 0) > 600 and pct <= cond["pct"], f"régime moyen {pct:.0f} %")
        elif t == "vol_main":
            pa = s.get("pa_s", 0.0)
            r = (pa <= cond.get("tolerance_s", 60), "aucun usage du pilote automatique" if pa < 1 else f"pilote automatique utilisé {pa / 60:.0f} min")
        elif t == "marqueur":
            r = (cond["marqueur"] in s["marqueurs"], "franchi" if cond["marqueur"] in s["marqueurs"] else "non franchi")
        elif t == "photos_vol":
            n = sum(1 for p in posts if not p["au_sol"])
            r = (n >= cond["n"], f"{n} photo(s) en vol")
        elif t == "posts_sponsorises":
            n = sum(1 for p in posts if p["sponsorise"])
            r = (n >= cond["n"], f"{n} publication(s) sponsorisée(s)")
        elif t == "likes_cumules":
            n = sum(p["likes"] for p in posts)
            r = (n >= cond["n"], f"{n} likes")
        elif t == "photos_sous_etapes":
            manquent = [e["icao"] for e in (opt["etapes"][:-1] if opt else [])
                        if not any(p["au_sol"] and haversine_nm(p["lat"], p["lon"], e["lat"], e["lon"]) < 3 for p in posts)]
            r = (not manquent, "toutes les sous-étapes" if not manquent else f"manque : {', '.join(manquent)}")
        elif t == "photo_star":
            ok = any(self._photo_star_ok(cond, p) for p in posts)
            r = (ok, "photo conforme publiée" if ok else "aucune photo conforme")
        elif t in ("protocolaire", "photo_arrivee"):
            obj["statut"], obj["detail"] = "differe", "évalué au départ de l'étape"
            obj["arrivee"] = {"date": loc.date().isoformat(), "horloge": self.c["horloge_utc"]}
            self.c["objectif_differe"] = {"obj": obj, "seg_index": seg["index"], "crs": seg["crs"]}
            return obj
        elif t == "aucun":
            obj["statut"] = "sans_objet"
            return obj
        if r is None:
            return obj
        if r[0]:
            obj["statut"], obj["detail"] = "reussi", r[1]
        else:
            self._echouer(obj, r[1])
        return obj

    # ------------------------------------------------------------ progression affichée en direct
    def progres_objectif(self):
        """Où en est l'objectif du segment engagé : {texte, n, cible, alerte}. None sans objectif en cours."""
        seg = self.c.get("segment") if self.c else None
        obj = seg.get("objectif") if seg and seg.get("choix") else None
        if not obj or obj["statut"] != "en_cours":
            return None
        s, cond = seg["suivi"], obj["condition"]
        t = cond["type"]
        posts = s.get("posts", [])
        leg = self.c.get("leg") if self.c["phase"] == "vol" else None
        out = lambda texte, n=None, cible=None, alerte=False: {"texte": texte, "n": n, "cible": cible, "alerte": alerte}
        if t == "photos_vol":
            n = sum(1 for x in posts if not x["au_sol"])
            return out(f"{n} / {cond['n']} photo(s) en vol publiée(s)", n, cond["n"])
        if t == "posts_sponsorises":
            n = sum(1 for x in posts if x["sponsorise"])
            return out(f"{n} / {cond['n']} publication(s) sponsorisée(s)", n, cond["n"])
        if t == "likes_cumules":
            n = sum(x["likes"] for x in posts)
            return out(f"{n} / {cond['n']} likes sur le segment", n, cond["n"])
        if t == "photos_sous_etapes":
            opt = self.option_choisie()
            etapes = opt["etapes"][:-1] if opt else []
            faites = [e["icao"] for e in etapes if any(x["au_sol"] and haversine_nm(x["lat"], x["lon"], e["lat"], e["lon"]) < 3 for x in posts)]
            manquent = [e["icao"] for e in etapes if e["icao"] not in faites]
            return out(f"{len(faites)} / {len(etapes)} sous-étape(s) photographiée(s)" + (f" · reste : {', '.join(manquent)}" if manquent else ""),
                       len(faites), len(etapes))
        if t == "photo_star":
            ok = any(self._photo_star_ok(cond, x) for x in posts)
            return out("photo conforme publiée" if ok else "aucune photo conforme pour l'instant", int(ok), 1)
        if t == "touchers_max":
            n = len(s["touchers"])
            pire = max((abs(v) for v in s["touchers"]), default=0)
            return out(f"{n} atterrissage(s) sous {cond['fpm']} fpm" + (f" · le plus ferme : {pire} fpm" if n else ""))
        if t == "toucher_etape_max":
            return out(f"jugé au toucher à {seg['vers']} : moins de {cond['fpm']} fpm")
        if t == "endurance":
            reste = (date.fromisoformat(cond["date_limite"]) - self.heure_locale(self.horloge_actuelle()).date()).days
            return out(f"arrivée au plus tard le {cond['date_limite'][8:10]}/{cond['date_limite'][5:7]}"
                       + (f" · encore {reste} jour(s)" if reste > 0 else " · c'est aujourd'hui" if reste == 0 else " · délai dépassé"), alerte=reste < 0)
        if t == "fenetre_arrivee":
            jour = self._date_fenetre(seg, cond)
            return out(f"arrivée à {seg['vers']}" + (f" le {jour[8:10]}/{jour[5:7]}" if jour else "")
                       + f" entre {cond['h1']} h et {cond['h2']} h locales · il est {self.heure_locale(self.horloge_actuelle()).strftime('%H:%M')}")
        if t == "sobriete":
            n = round(s["carburant_l"] + (max(0.0, leg["carburant_debut_l"] - self.carburant_total()) if leg else 0))
            return out(f"{self.fmt_vol(n)} consommés sur {self.fmt_vol(cond['litres'])} permis", n, cond["litres"], n > cond["litres"] * TOLERANCES["pct"])
        if t == "regime_eco":
            moy = s["rpm_somme"] / s["rpm_t"] if s.get("rpm_t") else 0
            pct = round(100 * moy / self.avion()["rpm_max"]) if moy else None
            return out(f"régime moyen {pct} % (au plus {cond['pct']} %)" if pct else f"régime moyen au plus {cond['pct']} % · pas encore mesuré",
                       alerte=bool(pct and pct > cond["pct"]))
        if t == "vol_main":
            pa = s.get("pa_s", 0.0)
            tol = cond.get("tolerance_s", 60)
            return out("aucun usage du pilote automatique en croisière" if pa < 1 else f"pilote automatique : {pa / 60:.1f} min sur {tol / 60:.0f} toléré(es)",
                       alerte=pa > tol)
        if t == "marqueur":
            ok = cond["marqueur"] in s["marqueurs"]
            return out(f"{MARQUEURS.get(cond['marqueur'], cond['marqueur'])} : {'franchi' if ok else 'pas encore franchi'}", int(ok), 1)
        if t == "escale":
            return out(f"escale à faire à {cond['cible']}", 0, 1)
        if t in ("chrono", "sondage", "vent_niveau"):
            troncon = f"leg {cond['leg']} ({cond.get('de', '?')} → {cond.get('vers', '?')})"
            if not (leg and leg.get("prevu") == cond.get("vers")):
                return out(f"jugé sur le {troncon}")
            if t == "chrono":
                m = leg["secondes_sim"] / 60
                return out(f"{m:.0f} / {cond['minutes']} min écoulées", round(m), cond["minutes"], m > cond["minutes"] * TOLERANCES["pct"])
            if t == "vent_niveau":
                m = self._plus_long_palier(leg.get("altis", []), max(cond.get("tol_ft", 100), TOLERANCES["vent_tol_ft"])) / 60
                return out(f"plus long palier stable : {m:.0f} / {cond['minutes']} min", round(m), cond["minutes"])
            tenus = [x for x in range(cond["palier"], cond["max_ft"] + 1, cond["palier"])
                     if self._tenue(leg.get("altis", []), lambda a, x=x: abs(a - x) <= 200, cond.get("tenue_s", 60), TOLERANCES["palier_trou_s"])]
            total = len(range(cond["palier"], cond["max_ft"] + 1, cond["palier"]))
            return out(f"{len(tenus)} / {total} paliers tenus" + (f" ({', '.join(str(x) for x in tenus)} ft)" if tenus else ""), len(tenus), total)
        if t == "protocolaire":
            return out(f"rester {cond['jours']} jour(s) à {seg['vers']} après l'arrivée")
        if t == "photo_arrivee":
            return out(f"photo au sol à {seg['vers']} avant d'en repartir")
        return None

    def _photo_star_ok(self, cond, p):
        if cond.get("en_vol") and p["au_sol"]:
            return False
        if cond.get("agl_max") is not None and (p.get("agl_ft") or 0) > cond["agl_max"]:
            return False
        if cond.get("soleil_max") is not None and p.get("soleil", 90) > cond["soleil_max"]:
            return False
        if cond.get("soleil_min") is not None and p.get("soleil", -90) < cond["soleil_min"]:
            return False
        si = cond.get("site")
        if si and haversine_nm(p["lat"], p["lon"], si["lat"], si["lon"]) > si["rayon_nm"]:
            return False
        return True

    def _eval_differe(self):
        d = self.c.get("objectif_differe")
        if not d:
            return
        obj = d["obj"]
        cond = obj["condition"]
        if cond["type"] == "protocolaire":
            ok = (self.heure_locale().date() - date.fromisoformat(obj["arrivee"]["date"])).days >= cond["jours"]
            detail = f"séjour de {(self.heure_locale().date() - date.fromisoformat(obj['arrivee']['date'])).days} jour(s)"
        else:
            B = self.c["position"]
            ok = any(p["capture_au_sol"] and p.get("capture_horloge", "") >= obj["arrivee"]["horloge"]
                     and haversine_nm(p["lat"], p["lon"], B["lat"], B["lon"]) < 3 for p in self.c["social"]["posts"] if p["type"] != "resume")
            detail = "photo publiée" if ok else "pas de photo d'arrivée"
        obj["statut"], obj["detail"] = ("reussi" if ok else "echoue"), detail
        self._recompenser(obj, d["crs"])
        seg_hist = next((s for s in self.c["segments"] if s["index"] == d["seg_index"]), None)
        if seg_hist:
            seg_hist["objectif"] = obj
        self.c["objectif_differe"] = None

    def _recompenser(self, obj, crs):
        if not obj:
            return
        lieu = obj.get("condition", {}).get("lieu")
        if lieu and obj["statut"] == "reussi" and not obj.get("lieu_fait"):   # condition tenue, mais pas au lieu du défi
            obj["statut"] = "en_cours"
            self._echouer(obj, t("lieu.manque_site", nom=lieu["nom"]) if lieu.get("site") else t("lieu.manque_escale", icao=lieu["icao"]))
        if obj["statut"] == "reussi":
            self._mouvement(f"Objectif réussi : {obj['titre']}", obj["recompense_eur"], "objectifs")
            self.c["jauges"]["bonus_notoriete"] = round(self.c["jauges"]["bonus_notoriete"] + obj["recompense_notoriete"] * 0.5, 1)
            if obj.get("recompense_serieux"):
                self._jauge("serieux", obj["recompense_serieux"])
            self._moral(5)
            self._g("stress", -8)   # v0.10 : objectif réussi, le pilote souffle
            tag = TAGS_CAT.get(obj["categorie"])
            if tag:
                self.c["tags"][tag] = self.c["tags"].get(tag, 0) + 1
            if obj.get("star"):
                self._resultat_defi(obj["star"], True)
            self._journal(f"Objectif réussi : +{obj['recompense_eur']} €.", "succes")
        elif obj["statut"] == "echoue":
            e = obj.get("echec", {})
            self._jauge("serieux", e.get("serieux", -3))
            self._moral(e.get("moral", -5))

    # ------------------------------------------------------------ records
    def _record_prime_ok(self, cle, rec, valeur, mieux):
        """Prime de record personnel : amélioration d'au moins 5 % sur le dernier record primé, une fois par segment."""
        r = self.c["records"][cle]
        base = rec.get("val_prime", rec["val"])
        gain = 1.0 if not base else ((base - valeur) / abs(base) if mieux == "min" else (valeur - base) / abs(base))
        seg = (self.c.get("segment") or {}).get("index")
        if gain < 0.05 or rec.get("seg_prime") == seg:
            r["val_prime"], r["seg_prime"] = base, rec.get("seg_prime")
            return False
        r["val_prime"], r["seg_prime"] = valeur, seg
        return True

    def _record(self, cle, valeur, mieux, libelle, unite):
        c = self.c
        rec = c["records"].get(cle)
        ref = self.avion().get("records_ref", {}).get(cle)
        nouveau = rec is None or (valeur < rec["val"] if mieux == "min" else valeur > rec["val"])
        if not nouveau:
            return
        c["records"][cle] = {"val": round(valeur, 1), "horloge": c["horloge_utc"], "n": (rec or {}).get("n", 0) + 1}
        if ref is not None and (valeur < ref if mieux == "min" else valeur > ref) and not (rec and (rec["val"] < ref if mieux == "min" else rec["val"] > ref)):
            prime = round(0.3 * c["crs_ref"] * self.diff["generosite"], -1)
            self._mouvement(f"Record de référence {self.avion()['nom']} : {libelle}", prime, "records")
            c["jauges"]["bonus_notoriete"] += 3
            self._contexte("record")
            self._notifier(f"Record battu ({libelle} : {valeur:.1f} {unite}, référence {ref} {unite}) : +{prime} €.", "Comité", "succes")
            self._stars_evenement("record")
        elif rec is not None and c["records"][cle]["n"] >= 3 and self._record_prime_ok(cle, rec, valeur, mieux):
            prime = round(0.05 * c["crs_ref"], -1)
            self._mouvement(f"Record personnel : {libelle}", prime, "records")
            c["jauges"]["bonus_notoriete"] += 0.5
            self._journal(f"Record personnel : {libelle} {valeur:.1f} {unite}.", "succes")
