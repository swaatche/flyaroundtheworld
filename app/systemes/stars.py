"""§7.5 Followers stars : arcs scriptés, défis, partages, réactions, rivalités, mises en relation."""
import random
from datetime import datetime, timedelta

from ..i18n import t

BONUS_LIKE_DM = 0.1   # aimer le message d'une star ou d'une marque : un peu de notoriété (relation entretenue)
PARTAGE_DELAI_J = 4    # une star partage au plus une publication tous les 4 jours de campagne

EVENEMENTS_NOMS = {"record": "un record battu", "accident": "un accident", "panne_surmontee": "une panne surmontée",
                   "maladie": "une maladie du pilote", "audacieux_reussi": "un itinéraire Audacieux réussi", "marqueur": "le franchissement d'un lieu mythique",
                   "etape_heure": "une étape fixe atteinte à l'heure", "mort": "la mort du pilote"}
CONTEXTES_NOMS = {"record": "un record", "precision": "un atterrissage de précision", "panne": "une panne", "etape": "une étape fixe"}


def gouts_photo(dom):
    """Ce qu'une star aime voir publié, en clair (mêmes règles que _match_domaine)."""
    if dom.get("resume_ponctuel"):
        return "les résumés d'étape publiés quand l'étape fixe est atteinte à l'heure (au plus 1 jour de retard)"
    if dom.get("resume_sans_incident"):
        return "les résumés d'étape d'un segment sans aucun incident"
    sujet = "les photos prises en vol" if dom.get("en_vol") else "les photos"
    precisions = []
    if dom.get("lumiere"):
        noms = {"heure dorée": "à l'heure dorée", "aube / crépuscule": "à l'aube ou au crépuscule", "nuit": "de nuit", "plein jour": "en plein jour"}
        l = [noms.get(x, x) for x in dom["lumiere"]]
        precisions.append(", ".join(l[:-1]) + " ou " + l[-1] if len(l) > 1 else l[0])
    if dom.get("meteo"):
        precisions.append("dans une météo dramatique (pluie forte, vent de 25 kt ou plus, visibilité sous 3 km)")
    if dom.get("sommaire"):
        precisions.append("sur des pistes sommaires (herbe, terre, gravier)")
    if dom.get("etape_fixe"):
        precisions.append("prises aux étapes fixes")
    if dom.get("attrait_min"):
        sujet = "les très belles photos"
        precisions.append("(attrait élevé : lieu nouveau, belle lumière, prise en vol, publiée vite)")
    if dom.get("contexte"):
        precisions.append("publiées dans les 48 h qui suivent " + " ou ".join(CONTEXTES_NOMS.get(x, x) for x in dom["contexte"]))
    return " ".join([sujet] + precisions)


class StarsMixin:
    def _stars_neuves(self):
        return {s["id"]: {"affinite": 5.0, "etape": 0, "defi": None, "desinteresse": False, "partages": 0, "abonne": False, "depuis": None}
                for s in self.stars_data}

    def star(self, sid):
        return next(s for s in self.stars_data if s["id"] == sid)

    def _affinite(self, sid, delta):
        st = self.c["stars"][sid]
        st["affinite"] = round(max(0.0, min(100.0, st["affinite"] + delta)), 1)
        if self.star(sid).get("fidele"):
            st["affinite"] = max(st["affinite"], 50.0)
        if st["affinite"] <= 0 and not st["desinteresse"]:
            st["desinteresse"] = True
            self._notifier(f"{self.star(sid)['nom']} ne suit plus l'aventure.", self.star(sid)["nom"], "star", sid)

    def _reaction_variee(self, st, evenement, variantes):
        """Message de réaction sans répétition : variante jamais dite tirée au hasard ; une fois toutes dites, la star
        réagit moins souvent (1 fois sur 3) et le cycle recommence. None : pas de message cette fois."""
        if isinstance(variantes, str):
            variantes = [variantes]
        if not variantes:
            return None
        dites = st.setdefault("reactions_dites", {}).setdefault(evenement, [])
        restantes = [k for k in range(len(variantes)) if k not in dites]
        if not restantes:
            if random.random() > 1 / 3:
                return None
            dites.clear()
            restantes = list(range(len(variantes)))
        k = random.choice(restantes)
        dites.append(k)
        return variantes[k]

    def _message_star(self, sid, texte, moral=1):
        self._notifier(texte, self.star(sid)["nom"], "star", sid)
        self._moral(moral)

    # ------------------------------------------------------------ déclencheurs
    def _stars_verifier(self, evenement=None):
        c = self.c
        if not self.active:
            return
        self._migrer_stars()
        pays = self.pays_info_ici()
        for s in self.stars_data:
            st = c["stars"][s["id"]]
            if st["desinteresse"] or st["etape"] >= len(s["arc"]) or st["defi"]:
                continue
            e = s["arc"][st["etape"]]
            d = e["declencheur"]
            if d.get("region"):
                # ancrage régional : la star ne se manifeste qu'une fois le tour arrivé dans sa région ;
                # si son autre condition tarde, elle se manifeste quand même quelques étapes plus loin (message_repli)
                j0 = self._etape_region(d["region"])
                if j0 is None:
                    continue
                if not self._conditions_star(d, st, evenement, pays):
                    if c["etape_suivante"] - 1 >= j0 + d.get("repli_etapes", 3) and e.get("message_repli"):
                        self._executer_etape_star(s, st, dict(e, message=e["message_repli"]))
                    continue
                self._executer_etape_star(s, st, e)
                continue
            if d.get("followers_min") and c["social"]["followers"] < d["followers_min"]:
                continue
            if d.get("affinite_min") and st["affinite"] < d["affinite_min"]:
                continue
            if d.get("etape_min") and c["etape_suivante"] - 1 < d["etape_min"]:
                continue
            if d.get("evenement") and d["evenement"] != evenement:
                continue
            if d.get("groupes") and pays.get("groupe") not in d["groupes"]:
                continue
            self._executer_etape_star(s, st, e)
        self._marques_verifier()

    def _etape_region(self, region):
        """Indice de la première étape fixe atteinte (ou de l'escale actuelle) dans la région de la star, sinon None.
        Si la route ne passe jamais par la région, repli sur la fraction du tour region.repli (0–1)."""
        et = self.c["route"]["etapes"]
        faites = self.c["etape_suivante"] - 1
        pays = set(region.get("pays", []))
        for j in range(0, faites + 1):
            if et[j]["pays"] in pays:
                return j
        ad = self.aerodrome_actuel()
        if ad and ad.pays in pays:
            return faites
        if not any(e["pays"] in pays for e in et) and region.get("repli") is not None:
            j = int(region["repli"] * (len(et) - 1))
            return j if faites >= j else None
        return None

    def _conditions_star(self, d, st, evenement, pays):
        c = self.c
        if d.get("followers_min") and c["social"]["followers"] < d["followers_min"]:
            return False
        if d.get("affinite_min") and st["affinite"] < d["affinite_min"]:
            return False
        if d.get("etape_min") and c["etape_suivante"] - 1 < d["etape_min"]:
            return False
        if d.get("evenement") and d["evenement"] != evenement:
            return False
        if d.get("groupes") and pays.get("groupe") not in d["groupes"]:
            return False
        return True

    def _executer_etape_star(self, s, st, e):
        if not st.get("abonne"):
            st["abonne"], st["depuis"] = True, self.c["horloge_utc"]
            self.c["social"]["followers"] += 1
            self._notifier(f"{s['nom']} (@{s.get('pseudo', s['id'])}) s'est abonné(e) au compte.", s["nom"], "abonnement", s["id"])
            self._moral(3)
        self._message_star(s["id"], f"« {e['message']} »", 2)
        st["affinite"] = min(100.0, st["affinite"] + 3)
        if e["type"] == "defi":
            fin = (self.heure_locale().date() + timedelta(days=e["defi"].get("echeance_j", 10))).isoformat()
            st["defi"] = {"etape": st["etape"], "spec": e["defi"], "echeance": fin, "reussite": e.get("reussite", {}), "echec": e.get("echec", {}), "message": e["message"],
                          "propose": False}
            if e["defi"].get("lieux") not in (None, "etape"):
                self._notifier(t("lieu.defi_attente", nom=s["nom"]), s["nom"], "star", s["id"])
            else:
                self._notifier(f"Défi de {s['nom']} : il sera proposé sur un itinéraire du prochain choix (échéance {fin[8:10]}/{fin[5:7]}).", s["nom"], "star", s["id"])
            self._injecter_defi_si_possible()
            return
        if e["type"] == "relation":
            self._mise_en_relation(s, e["relation"])
        st["etape"] += 1

    def _mise_en_relation(self, s, rel):
        c = self.c
        t = rel["type"]
        if t == "partenaire":
            c.setdefault("relations", {})["partenaire"] = rel["categorie"]
            self._notifier(f"{s['nom']} présente un partenaire « {rel['categorie']} » : offre prioritaire à la prochaine étape fixe.", s["nom"], "star", s["id"])
        elif t == "sponsor":
            c.setdefault("relations", {})["sponsor"] = rel.get("personnalite", "aventure")
            self._notifier(f"{s['nom']} met en relation avec un sponsor : offre à la prochaine étape fixe.", s["nom"], "star", s["id"])
        else:
            c.setdefault("relations", {})[t] = True
            libs = {"media": "Objectifs médias plus fréquents et mieux payés.", "science": "Missions scientifiques plus fréquentes.",
                    "protocolaire": "Escales protocolaires proposées plus souvent."}
            self._notifier(f"{s['nom']} ouvre une porte : {libs.get(t, '')}", s["nom"], "star", s["id"])

    def _stars_evenement(self, evenement):
        if not self.c or "stars" not in self.c:
            return
        for s in self.stars_data:
            st = self.c["stars"][s["id"]]
            if st["desinteresse"] or not st.get("abonne"):
                continue
            if evenement in s.get("reactions", []):
                perso = s.get("messages_reactions", {})
                texte = self._reaction_variee(st, evenement, perso.get(evenement) or self.stars_reac_gen.get(evenement, []))
                if texte is None:
                    continue
                self._message_star(s["id"], f"« {texte} »", (3 if evenement in perso else 2) if evenement != "mort" else 0)
                st["affinite"] = min(100.0, st["affinite"] + 2)
        self._stars_verifier(evenement)

    # ------------------------------------------------------------ défis
    def defis_en_attente(self):
        out = []
        today = self.heure_locale().date().isoformat()
        for s in self.stars_data:
            st = self.c["stars"][s["id"]]
            d = st.get("defi")
            if d and not d.get("engage"):
                if d["echeance"] < today and d["spec"].get("lieux") in (None, "etape"):   # défi à lieu : attend un segment qui y passe
                    st["defi"] = None
                    st["etape"] += 1
                    self._affinite(s["id"], -3)
                    self._notifier(f"Défi de {s['nom']} expiré.", s["nom"], "star", s["id"])
                    continue
                out.append((s, st, d))
        return out

    def _resultat_defi(self, sid, reussi):
        st = self.c["stars"][sid]
        d = st.get("defi")
        if not d:
            return
        s = self.star(sid)
        if reussi:
            r = d["reussite"]
            self._affinite(sid, r.get("affinite", 10))
            if r.get("serieux"):
                self._jauge("serieux", r["serieux"])
            if r.get("partage"):
                gain = int(s["audience"] * 0.002 * random.uniform(0.7, 1.3))
                self.c["social"]["followers"] += gain
                self._message_star(sid, f"« Défi relevé ! Je partage. » (+{gain} followers)", 4)
            if s.get("rival"):
                self._affinite(s["rival"], -5)
        else:
            self._affinite(sid, d["echec"].get("affinite", -5))
            self._message_star(sid, "« Dommage. Une autre fois. »", -2)
        st["defi"] = None
        st["etape"] += 1
        self._stars_verifier()

    # ------------------------------------------------------------ partages de publications
    def _stars_publication(self, post, cap):
        """Une star peut partager une publication de son domaine : pic de likes et de followers."""
        out = []
        for s in self.stars_data:
            st = self.c["stars"][s["id"]]
            if st["desinteresse"] or st["affinite"] < 10 or not st.get("abonne") or s.get("partage") is False:
                continue
            if not self._match_domaine(s.get("domaine_photo", {}), post, cap):
                continue
            st["affinite"] = min(100.0, st["affinite"] + 1)
            # un partage reste un événement : au plus un tous les PARTAGE_DELAI_J jours par star
            der = st.get("dernier_partage")
            if der and (self.horloge_actuelle() - datetime.fromisoformat(der)).total_seconds() < PARTAGE_DELAI_J * 86400:
                continue
            if random.random() < 0.15 + st["affinite"] / 400:
                st["dernier_partage"] = self.horloge_actuelle().isoformat(timespec="seconds")
                portee = int(s["audience"] * 0.0015 * max(0.5, post.get("attrait", 1)))
                post["likes"] += portee
                nouveaux = int(portee * 0.15)
                post["nouveaux"] += nouveaux
                post["commentaires"] = post.get("commentaires", 0) + int(portee * random.uniform(0.04, 0.08))
                post.setdefault("partage_par", []).append(s["nom"])
                self.c["social"]["followers"] += nouveaux
                st["partages"] += 1
                self._message_star(s["id"], f"« J'adore. Je partage ! » (+{portee} likes, +{nouveaux} followers)", 3)
                out.append(s["nom"])
        return out

    def _match_domaine(self, dom, post, cap):
        m = cap["meta"] if cap else {}
        if dom.get("lumiere") and m.get("lumiere") not in dom["lumiere"]:
            return False
        if dom.get("en_vol") and m.get("au_sol", True):
            return False
        if dom.get("meteo") and not m.get("meteo_dramatique"):
            return False
        if dom.get("sommaire") and not m.get("terrain_sommaire"):
            return False
        if dom.get("contexte") and not set(dom["contexte"]) & set(post.get("contextes", [])):
            return False
        if dom.get("attrait_min") and post.get("attrait", 0) < dom["attrait_min"]:
            return False
        if dom.get("etape_fixe") and "etape" not in post.get("contextes", []):
            return False
        if dom.get("resume_ponctuel") and not (post["type"] == "resume" and post["stats"]["retard_j"] <= 1):
            return False
        if dom.get("resume_sans_incident") and not (post["type"] == "resume" and post["stats"].get("incidents", 1) == 0):
            return False
        return True

    def _migrer_stars(self):
        """Anciennes sauvegardes : une star déjà engagée dans son arc te suit."""
        for s in self.stars_data:
            self.c.setdefault("stars", {}).setdefault(s["id"], {"affinite": 5.0, "etape": 0, "defi": None, "desinteresse": False,
                                                                 "partages": 0, "abonne": False, "depuis": None})
        for st in self.c.get("stars", {}).values():
            if "abonne" not in st:
                st["abonne"] = st["etape"] > 0 or bool(st.get("defi"))
                st["depuis"] = self.c["horloge_utc"] if st["abonne"] else None

    # ------------------------------------------------------------ messages privés (lecture seule, likables)
    def _dm(self, sid):
        """Messages privés d'une star : ses paroles entre guillemets (les notices système restent dans les notifications)."""
        soc = self.c["social"]
        aimes = set(soc.get("dm_aimes", []))
        out = []
        for n in self.c.get("notifications", []):
            t = n.get("texte", "")
            if n.get("star") == sid and n.get("type") == "star" and t.startswith("«"):
                out.append({"horloge": n["horloge"], "texte": t.strip("«» ").split(" » (")[0].rstrip("»").strip(),
                            "suite": t.split(" » ", 1)[1] if " » " in t else "", "aime": f"{sid}|{n['horloge']}" in aimes})
        return out

    def lire_dm(self, sid):
        derniers = [m["horloge"] for m in self._dm(sid)]
        self.c["social"].setdefault("dm_lus", {})[sid] = max(derniers) if derniers else ""
        self.sauver()

    def aimer_dm(self, sid, horloge):
        soc = self.c["social"]
        aimes = soc.setdefault("dm_aimes", [])
        cle = f"{sid}|{horloge}"
        if cle in aimes:
            aimes.remove(cle)
        else:
            aimes.append(cle)
            if self.c["stars"].get(sid) and not self.star(sid).get("fidele"):
                self._affinite(sid, 0.5)   # petit geste : la star le remarque
            bonus = soc.setdefault("dm_aimes_bonus", [])
            if cle not in bonus:   # une seule fois par message (pas de farm en aimant / retirant)
                bonus.append(cle)
                soc["dm_aimes_bonus"] = bonus[-400:]
                self.c["jauges"]["bonus_notoriete"] = round(self.c["jauges"]["bonus_notoriete"] + BONUS_LIKE_DM, 2)
                self._recalculer_notoriete()
        soc["dm_aimes"] = aimes[-400:]
        self.sauver()

    def suivre_star(self, sid):
        """Suivre en retour (ou ne plus suivre) une star abonnée au compte."""
        if sid in (self.c.get("marques_locales") or {}):
            ml = self.c["marques_locales"][sid]
            ml["suivi"] = not ml.get("suivi", False)
            self.sauver()
            return
        if sid in self.c.get("marques", {}):
            mq = self.c["marques"][sid]
            if not mq.get("abonne"):
                raise self.Erreur("Seuls les comptes abonnés peuvent être suivis.")
            mq["suivi"] = not mq.get("suivi", False)
            self.sauver()
            return
        st = self.c["stars"].get(sid)
        if not st or not st.get("abonne"):
            raise self.Erreur("Seuls les comptes abonnés peuvent être suivis.")
        st["suivi"] = not st.get("suivi", False)
        if st["suivi"] and not st.get("suivi_bonus"):
            st["suivi_bonus"] = True
            self._affinite(sid, 3)   # elle remarque qu'on la suit en retour
        elif not st["suivi"]:
            self._affinite(sid, -5)  # et elle remarque aussi le désabonnement
        self.sauver()

    def _aide_affinite(self, s, st):
        """Ce qui compte pour cette star : ce qu'elle aime voir publié, ce qui la touche, ses défis, la suite de son histoire."""
        if s.get("proche") or s.get("fidele"):
            return None
        out = {"publier": None, "touche": [], "defis": True, "rival": None, "prochain": None}
        if s.get("domaine_photo") and s.get("partage") is not False:
            out["publier"] = gouts_photo(s["domaine_photo"])
        out["touche"] = [EVENEMENTS_NOMS.get(e, e) for e in s.get("reactions", []) if e != "mort"]
        if s.get("rival"):
            out["rival"] = self.star(s["rival"])["nom"]
        prochain = None
        if st["etape"] < len(s["arc"]) and not st.get("defi"):
            e = s["arc"][st["etape"]]
            d = e["declencheur"]
            mini = d.get("affinite_min")
            if mini:
                quoi = {"defi": "un défi", "relation": "une porte (mise en relation)", "message": "un nouveau message"}.get(e["type"], "la suite")
                autres = []
                if d.get("etape_min") and self.c["etape_suivante"] - 1 < d["etape_min"]:
                    autres.append(f"après l'étape fixe {d['etape_min']}")
                if d.get("followers_min") and self.c["social"]["followers"] < d["followers_min"]:
                    autres.append(f"à partir de {d['followers_min']} followers")
                if d.get("groupes"):
                    autres.append("dans certaines régions du monde")
                if st["affinite"] >= mini:
                    texte = f"{quoi} : affinité suffisante" + (", " + " et ".join(autres) if autres else ", bientôt")
                else:
                    texte = f"{quoi} quand l'affinité atteindra {mini}" + (", " + " et ".join(autres) if autres else "")
                prochain = {"seuil": mini, "texte": texte}
        out["prochain"] = prochain
        return out

    def vue_stars(self):
        """Seules les stars qui te suivent apparaissent."""
        self._migrer_stars()
        out = []
        for s in self.stars_data:
            st = self.c["stars"][s["id"]]
            if not st.get("abonne"):
                continue
            msgs = [n for n in self.c.get("notifications", []) if n.get("star") == s["id"]][-12:]
            out.append({"id": s["id"], "nom": s["nom"], "pseudo": s.get("pseudo", s["id"]), "bio": s.get("bio", ""), "couleur": s.get("couleur", "#888"),
                        "origine": s["origine"], "profil": s["profil"], "verifie": s.get("verifie", True), "proche": s.get("proche", False), "suivi": st.get("suivi", False),
                        "dm": (dm := self._dm(s["id"]))[-40:],
                        "dm_non_lus": sum(1 for m in dm if m["horloge"] > self.c["social"].get("dm_lus", {}).get(s["id"], "")), "audience": s["audience"], "affinite": st["affinite"],
                        "desinteresse": st["desinteresse"], "partages": st["partages"], "depuis": st.get("depuis"),
                        "rival": self.star(s["rival"])["nom"] if s.get("rival") else None, "porte": s["porte"]["texte"],
                        "arc": f"{st['etape']}/{len(s['arc'])}", "messages": msgs, "affinite_aide": self._aide_affinite(s, st),
                        "defi": ({"titre": st["defi"]["spec"].get("titre") or st["defi"]["spec"]["base"], "echeance": st["defi"]["echeance"],
                                  "engage": st["defi"].get("engage", False), "propose": st["defi"].get("propose", False),
                                  "lieu_attente": st["defi"]["spec"].get("lieux") not in (None, "etape") and not st["defi"].get("propose")} if st.get("defi") else None)})
        return out + self.vue_marques()
