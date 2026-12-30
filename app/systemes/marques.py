"""Comptes de marques : elles suivent le pilote à l'approche de leur région et commandent des photos (briefs)
à publier avec leur hashtag. Données : data/marques.json."""
import random
import re
import unicodedata
from datetime import timedelta

from ..geo import haversine_nm, interpolate_gc


def _sans_accents(t):
    return unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()


def _dans_boites(lat, lon, zone):
    if "lat_min" in zone and lat < zone["lat_min"]:
        return False
    if "lat_max" in zone and lat > zone["lat_max"]:
        return False
    if "lon_min" in zone and lon < zone["lon_min"]:
        return False
    if "lon_max" in zone and lon > zone["lon_max"]:
        return False
    if zone.get("boites") and not any(a <= lat <= b and c <= lon <= d for a, b, c, d in zone["boites"]):
        return False
    return True


def zone_ok(zone, lat, lon, pays):
    if zone.get("pays") and pays not in zone["pays"]:
        return False
    return _dans_boites(lat, lon, zone)


def conditions_ok(cond, meta):
    """Raison de refus (texte) ou None si la photo remplit les conditions du brief."""
    au_sol = bool(meta.get("au_sol", True))
    if cond.get("en_vol") and (au_sol or meta.get("sans_telemetrie")):
        return "il faut une photo en vol"
    if cond.get("au_sol") and not au_sol:
        return "il faut une photo au sol"
    if cond.get("lumiere") and meta.get("lumiere") not in cond["lumiere"]:
        return f"lumière attendue : {', '.join(cond['lumiere'])}"
    if cond.get("agl_max") is not None and (au_sol or (meta.get("hauteur_sol_ft") or 99999) > cond["agl_max"]):
        return f"il faut voler à moins de {cond['agl_max']} ft du sol"
    if cond.get("temp_max") is not None and (meta.get("temp_c") is None or meta["temp_c"] > cond["temp_max"]):
        return f"il faut une température de {cond['temp_max']} °C ou moins"
    if cond.get("terrain_sommaire") and not meta.get("terrain_sommaire"):
        return "il faut être posé sur une piste sommaire"
    if cond.get("meteo_dramatique") and not meta.get("meteo_dramatique"):
        return "il faut une météo dramatique"
    return None


class MarquesMixin:
    # ------------------------------------------------------------ état
    def _marques_etat(self):
        etat = self.c.setdefault("marques", {})
        if not getattr(self, "_marques_migre", False):   # demandes renommées dans marques.json : on oublie les identifiants inconnus
            for m in self.marques_data["marques"]:
                st = etat.get(m["id"])
                if not st:
                    continue
                ids = [b["id"] for b in m["briefs"]]
                st["faits"] = [f for f in st["faits"] if f["id"] in ids]
                if st["actif"] and st["actif"]["id"] not in ids:
                    st["actif"] = None
                if not st["actif"]:
                    st["brief"] = len(st["faits"])
            self._marques_migre = True
        return etat

    def _dans_region_marque(self, m):
        """La marque est opportuniste : elle ne se manifeste que si le pilote est posé dans sa région d'influence."""
        r = m.get("region")
        if not r:
            return True
        ad = self.aerodrome_actuel()
        return bool(ad) and zone_ok(r, ad.lat, ad.lon, ad.pays)

    def _recommandee_par(self, m):
        """Star qui recommande la marque (presentee_par) : elle doit suivre le pilote avec une affinité ≥ 20."""
        sid = m.get("presentee_par")
        st = (self.c.get("stars") or {}).get(sid) if sid else None
        if not st or not st.get("abonne") or st.get("desinteresse") or st.get("affinite", 0) < 20:
            return None
        return next((s for s in self.stars_data if s["id"] == sid), None)

    def _cachet_marque(self, b, recommande=False):
        """Cachet indexé sur le CRS, la générosité de la difficulté et la notoriété (une marque paie mieux un compte connu)."""
        n = self.marques_data.get("notoriete_cachet", {"base": 0.8, "par_point": 0.01})
        f = n["base"] + n["par_point"] * self.c["jauges"]["notoriete"]
        if recommande:
            f *= 1 + self.marques_data.get("bonus_recommandation", 0.2)
        crs = b.get("cachet_crs", 0.18) * self.c["crs_ref"] * self.diff["generosite"]
        return int(round(crs * f, -1))

    def _conflit_exclusivite(self, famille):
        """Nom du sponsor principal du même secteur que la marque (exclusivité), sinon None."""
        sp = self.c.get("sponsor")
        if not famille or not sp or not sp.get("actif"):
            return None
        return sp["nom"] if self.sp_data.get("secteurs", {}).get(sp["nom"]) == famille else None

    def _marque(self, mid):
        return next((m for m in self.marques_data["marques"] if m["id"] == mid), None)

    def _fenetres_brief(self, brief):
        """Indices des segments de la route (étape i-1 → i) qui passent dans la zone du brief."""
        z = brief["zone"]
        et = self.c["route"]["etapes"]
        out = []
        for i in range(1, len(et)):
            a, b = et[i - 1], et[i]
            if z.get("pays") and not ({a["pays"], b["pays"]} & set(z["pays"])):
                continue
            d = haversine_nm(a["lat"], a["lon"], b["lat"], b["lon"])
            n = max(1, int(d // 20))
            if any(_dans_boites(*interpolate_gc(a["lat"], a["lon"], b["lat"], b["lon"], k / n), z) for k in range(n + 1)):
                out.append(i)
        return out

    # ------------------------------------------------------------ déclencheurs
    def _marques_verifier(self):
        if not self.active:
            return
        self._marques_locales_verifier()
        etat = self._marques_etat()
        approche = self.marques_data.get("approche_etapes", 2)
        i_cour = self.c["etape_suivante"]   # segment en cours : étape i_cour-1 → i_cour
        today = self.heure_locale().date().isoformat()
        for m in self.marques_data["marques"]:
            st = etat.setdefault(m["id"], {"abonne": False, "depuis": None, "brief": 0, "actif": None, "faits": [], "suivi": False})
            # échéance dépassée
            if st["actif"] and st["actif"]["echeance"] < today:
                b = m["briefs"][st["brief"]]
                st["faits"].append({"id": b["id"], "statut": "expire"})
                st["actif"], st["brief"] = None, st["brief"] + 1
                self._jauge("serieux", -1)
                self._notifier("« Dommage, la fenêtre est passée pour cette photo. Une autre fois peut-être. »", m["nom"], "star", m["id"])
            if st["actif"] or st["brief"] >= len(m["briefs"]):
                continue
            b = m["briefs"][st["brief"]]
            fen = self._fenetres_brief(b)
            if fen and i_cour > max(fen):
                st["faits"].append({"id": b["id"], "statut": "manque"})   # région déjà dépassée : brief jamais émis
                st["brief"] += 1
                continue
            if not fen or i_cour < min(fen) - approche:
                continue
            if not st["abonne"] and (self.c["social"]["followers"] < self.marques_data.get("seuil_followers", 0) or not self._dans_region_marque(m)):
                continue
            premier = not st["abonne"]   # premier contact : la marque se présente et propose la collab
            if not st["abonne"]:
                st["abonne"], st["depuis"] = True, self.c["horloge_utc"]
                self.c["social"]["followers"] += 1
                self._notifier(f"{m['nom']} (@{m['pseudo']}) s'est abonné(e) au compte.", m["nom"], "abonnement", m["id"])
                self._moral(2)
            fin = (self.heure_locale().date() + timedelta(days=b.get("echeance_j", 10))).isoformat()
            reco = self._recommandee_par(m) if premier else None
            cachet = self._cachet_marque(b, recommande=bool(reco))
            st["actif"] = {"id": b["id"], "echeance": fin, "emis": self.c["horloge_utc"], "cachet": cachet}
            texte = b.get("texte_premier", b["texte"]) if premier else b["texte"]
            if reco:   # la recommandation s'insère après la première phrase
                coupe = min([i for i in (texte.find(". "), texte.find("! ")) if i > 0] or [len(texte)])
                texte = texte[:coupe + 1] + f" {reco['nom']} nous a beaucoup parlé de vous !" + texte[coupe + 1:]
            excl = self._conflit_exclusivite(m.get("famille"))
            suite = f"cachet {cachet} €, avant le {fin[8:10]}/{fin[5:7]}" + (f" ; attention, exclusivité de {excl} : publier pour cette marque serait une violation du contrat" if excl else "")
            self._notifier(f"« {texte} » ({suite})", m["nom"], "star", m["id"])

    # ------------------------------------------------------------ publication
    def briefs_pour_capture(self, cap, legende=None):
        """Briefs actifs et leur statut pour une capture (aperçu de publication)."""
        out = []
        meta = cap["meta"]
        for m in self.marques_data["marques"]:
            st = self._marques_etat().get(m["id"])
            if not st or not st["actif"]:
                continue
            b = m["briefs"][st["brief"]]
            raison = None if zone_ok(b["zone"], meta["lat"], meta["lon"], meta.get("pays")) else "photo hors de la zone demandée"
            raison = raison or conditions_ok(b.get("conditions", {}), meta)
            out.append({"marque": m["nom"], "marque_id": m["id"], "titre": b["titre"], "hashtag": m["hashtag"],
                        "cachet_eur": st["actif"].get("cachet") or self._cachet_marque(b), "exclusivite": self._conflit_exclusivite(m.get("famille")),
                        "echeance": st["actif"]["echeance"], "ok": raison is None, "raison": raison,
                        "hashtag_present": legende is not None and _sans_accents(m["hashtag"]) in _sans_accents(legende)})
        return out

    def hashtag_partenariat(self, legende):
        """La légende contient-elle le hashtag d'une marque (régionale ou locale) qui suit le pilote ? → partenariat rémunéré."""
        l = _sans_accents(legende)
        if not l:
            return None
        for m in self.marques_data["marques"]:
            st = self._marques_etat().get(m["id"])
            if st and st["abonne"] and _sans_accents(m["hashtag"]) in l:
                return m["nom"]
        for ml in (self.c.get("marques_locales") or {}).values():
            if ml["statut"] == "actif" and _sans_accents(ml["hashtag"]) in l:
                return ml["nom"]
        return None

    def _marques_publication(self, post, cap):
        """Hashtag d'une marque dans la légende : brief validé si la photo convient (cachet + partage)."""
        self._marques_locales_publication(post)
        if not cap:
            return
        for bi in self.briefs_pour_capture(cap, post.get("legende", "")):
            if not bi["hashtag_present"]:
                continue
            m = self._marque(bi["marque_id"])
            st = self._marques_etat()[m["id"]]
            if not bi["ok"]:
                self._notifier(f"« Merci pour le {m['hashtag']} ! Mais pour notre demande, {bi['raison']}. La proposition tient jusqu'au {bi['echeance'][8:10]}/{bi['echeance'][5:7]}. »",
                               m["nom"], "star", m["id"])
                continue
            b = m["briefs"][st["brief"]]
            cachet = st["actif"].get("cachet") or self._cachet_marque(b)
            self._mouvement(f"Cachet {m['nom']} : {b['titre']}", cachet, "marques")
            excl = self._conflit_exclusivite(m.get("famille"))
            if excl:
                self._violation_exclusivite(excl, m["nom"])
            # portée du repartage : croît avec la racine de l'audience de la marque (un gros compte ne transfère qu'une petite part)
            portee = int(self.marques_data.get("partage_portee", 0.6) * m["audience"] ** 0.5 * min(1.5, max(0.5, post.get("attrait", 1))) * random.uniform(0.8, 1.2))
            nouveaux = int(portee * self.marques_data.get("partage_conversion", 0.1))
            post["likes"] += portee
            post["nouveaux"] += nouveaux
            post["commentaires"] = post.get("commentaires", 0) + int(portee * random.uniform(0.03, 0.06))
            post.setdefault("partage_par", []).append(m["nom"])
            post["marque"] = m["nom"]
            self.c["social"]["followers"] += nouveaux
            st["faits"].append({"id": b["id"], "statut": "reussi", "post": post["id"]})
            st["actif"], st["brief"] = None, st["brief"] + 1
            self._jauge("serieux", 1)
            self._moral(2)
            self._notifier(f"« Parfait, c'est exactement ce qu'on voulait ! Cachet de {cachet} € versé, et on partage. » (+{portee} likes, +{nouveaux} followers)",
                           m["nom"], "star", m["id"])
        self._marques_verifier()

    # ------------------------------------------------------------ vue Altigram
    def vue_marques(self):
        out = []
        for m in self.marques_data["marques"]:
            st = self._marques_etat().get(m["id"])
            if not st or not st["abonne"]:
                continue
            actif = None
            if st["actif"]:
                b = m["briefs"][st["brief"]]
                actif = {"titre": b["titre"], "echeance": st["actif"]["echeance"], "cachet_eur": st["actif"].get("cachet") or self._cachet_marque(b), "texte": b["texte"]}
            dm = self._dm(m["id"])
            out.append({"id": m["id"], "nom": m["nom"], "pseudo": m["pseudo"], "bio": m["bio"], "couleur": m["couleur"], "origine": m["origine"],
                        "profil": m["secteur"], "verifie": True, "proche": False, "marque": True, "hashtag": m["hashtag"], "suivi": st.get("suivi", False),
                        "dm": dm[-40:], "dm_non_lus": sum(1 for x in dm if x["horloge"] > self.c["social"].get("dm_lus", {}).get(m["id"], "")),
                        "audience": m["audience"], "affinite": None, "desinteresse": False, "partages": sum(1 for f in st["faits"] if f["statut"] == "reussi"),
                        "depuis": st.get("depuis"), "rival": None, "porte": "", "messages": [n for n in self.c.get("notifications", []) if n.get("star") == m["id"]][-12:],
                        "brief": actif, "briefs_faits": [{"titre": next((b["titre"] for b in m["briefs"] if b["id"] == f["id"]), f["id"]), "statut": f["statut"]} for f in st["faits"]],
                        "defi": None})
        return out + self.vue_marques_locales()

    # ------------------------------------------------------------ exclusivité du sponsor principal
    def _violation_exclusivite(self, sponsor, marque):
        sp = self.c["sponsor"]
        sp["violations_total"] = sp.get("violations_total", 0) + 1
        self._jauge("serieux", -4)
        self._notifier(f"{sponsor} a vu votre publication pour {marque} : c'est contraire à l'exclusivité du contrat (violation n° {sp['violations_total']}).",
                       sponsor, "alerte")

    # ------------------------------------------------------------ marques locales (ex-événement « sponsor local »)
    TYPES_LOCAUX = [("Café", "cafe"), ("Boulangerie", "boulangerie"), ("Hôtel", "hotel"), ("Restaurant", "resto"), ("Garage", "garage"), ("Épicerie", "epicerie")]

    def creer_marque_locale(self, ad, prime, fin_iso):
        """Un commerce proche de l'aérodrome propose une petite prime contre une publication avec son hashtag (2 jours)."""
        loc = self.c.setdefault("marques_locales", {})
        ville = (ad.nom or ad.icao).split(" ")[0].split("/")[0].strip(",") or ad.icao
        typ, slug = random.choice(self.TYPES_LOCAUX)
        mid = f"loc-{ad.icao.lower()}-{len(loc)}"
        tag = "#" + "".join(w.capitalize() for w in re.split(r"[\s\-'’]+", _sans_accents(f"{typ} {ville}")) if w)
        loc[mid] = {"id": mid, "nom": f"{typ} {ville}", "pseudo": f"{slug}.{_sans_accents(ville).replace(' ', '')}", "hashtag": tag, "icao": ad.icao,
                    "pays": ad.pays, "prime": prime, "fin": fin_iso, "statut": "actif", "depuis": self.c["horloge_utc"],
                    "audience": random.randint(180, 2400), "couleur": random.choice(["#8a5a44", "#5a7a4a", "#4a6a8a", "#8a7a3a", "#7a4a6a"])}
        self.c["social"]["followers"] += 1
        self._notifier(f"{typ} {ville} (@{loc[mid]['pseudo']}) s'est abonné(e) au compte.", f"{typ} {ville}", "abonnement", mid)
        self._notifier(f"« Bonjour ! Ici {typ.lower()} {ville}, juste à côté de l'aérodrome. On a vu passer votre avion et toute l'équipe est fan de votre tour du monde ! "
                       f"Un petit coup de pouce nous ferait très plaisir : une photo publiée avec {tag} en légende ? » (cachet {prime} €, dans les 2 jours)",
                       f"{typ} {ville}", "star", mid)
        return loc[mid]

    def _marques_locales_publication(self, post):
        for ml in (self.c.get("marques_locales") or {}).values():
            if ml["statut"] != "actif" or _sans_accents(ml["hashtag"]) not in _sans_accents(post.get("legende", "")):
                continue
            if post["horloge"] > ml["fin"]:
                continue
            ml["statut"] = "reussi"
            post["marque"] = ml["nom"]
            self._mouvement(f"Cachet {ml['nom']} (commerce local)", ml["prime"], "marques")
            self._notifier("« Merci infiniment, c'est parfait ! Le cachet est versé. Bon vent pour la suite ! »", ml["nom"], "star", ml["id"])

    def _marques_locales_verifier(self):
        now = self.c["horloge_utc"]
        for ml in (self.c.get("marques_locales") or {}).values():
            if ml["statut"] == "actif" and now > ml["fin"]:
                ml["statut"] = "expire"
                self._notifier("« Dommage, une autre fois peut-être ! »", ml["nom"], "star", ml["id"])

    def vue_marques_locales(self):
        out = []
        for ml in (self.c.get("marques_locales") or {}).values():
            dm = self._dm(ml["id"])
            out.append({"id": ml["id"], "nom": ml["nom"], "pseudo": ml["pseudo"], "bio": f"Commerce local · {ml['icao']}", "couleur": ml["couleur"],
                        "origine": ml["icao"], "profil": "Commerce local", "verifie": False, "proche": False, "marque": True, "locale": True,
                        "hashtag": ml["hashtag"], "suivi": ml.get("suivi", False), "dm": dm[-40:],
                        "dm_non_lus": sum(1 for x in dm if x["horloge"] > self.c["social"].get("dm_lus", {}).get(ml["id"], "")),
                        "audience": ml["audience"], "affinite": None, "desinteresse": False, "partages": 0, "depuis": ml["depuis"], "rival": None,
                        "porte": "", "messages": [n for n in self.c.get("notifications", []) if n.get("star") == ml["id"]][-12:],
                        "brief": None, "briefs_faits": [], "defi": None})
        return out
