"""Rapport d'étape fixe : bilan du segment à l'arrivée de l'étape (il remplace le rapport du dernier leg, qu'il contient)."""

LIBELLES = {"sponsor": "Sponsor principal", "partenaires": "Partenaires", "marques": "Marques", "objectifs": "Objectifs", "comite": "Comité",
            "records": "Records", "public": "Dons du public", "sauvetage": "Sauvetage", "carburant": "Carburant", "taxes": "Taxes et amendes",
            "vie": "Vie (nuits, repas)", "maintenance": "Maintenance", "permis": "Permis", "equipement": "Équipement", "assurance": "Assurance",
            "finances": "Intérêts", "pret": "Prêts", "sante": "Santé", "avion": "Avion", "divers": "Divers", "depart": "Départ"}


# mouvements faits à l'arrivée d'une étape fixe (versements, primes, taxe d'atterrissage)
ARRIVEE_CATS = {"sponsor", "comite", "public", "records", "objectifs", "partenaires", "sauvetage", "taxes"}


class RapportEtapeMixin:
    def _bilan_instantane(self):
        c = self.c
        return {"tresorerie": round(c["tresorerie"], 2), "followers": c["social"]["followers"],
                "notoriete": round(c["jauges"]["notoriete"], 1), "serieux": round(c["jauges"]["serieux"], 1)}

    def _mouvements_segment(self, i, debut_h=None):
        """Mouvements d'argent du segment i (arrivée à l'étape fixe i). Mouvements marqués : par leur segment.
        Anciens mouvements non marqués : de l'arrivée à l'étape précédente jusqu'à l'arrivée à l'étape i ; à l'heure
        exacte de l'arrivée précédente, ses versements et taxes d'arrivée restent au segment précédent."""
        c = self.c
        ea = {e["index"]: e["horloge"] for e in c.get("etapes_atteintes", [])}
        debut = ea.get(i - 1) or debut_h or ""
        fin = ea.get(i) or "9999"
        return [m for m in c["comptes"] if (m.get("seg") == i) if "seg" in m] + \
               [m for m in c["comptes"] if "seg" not in m and debut <= m["horloge"] <= fin
                and not (m["horloge"] == debut and m.get("categorie") in ARRIVEE_CATS)]

    def _recettes_depenses(self, mouv):
        recettes, depenses = {}, {}
        for m in mouv:
            cible = recettes if m["montant"] > 0 else depenses
            cat = m.get("categorie", "divers")
            cible[cat] = round(cible.get(cat, 0) + m["montant"], 2)
        return ([{"categorie": LIBELLES.get(k, k), "montant": v} for k, v in sorted(recettes.items(), key=lambda x: -x[1])],
                [{"categorie": LIBELLES.get(k, k), "montant": v} for k, v in sorted(depenses.items(), key=lambda x: x[1])],
                round(sum(recettes.values()) + sum(depenses.values()), 2))

    def _reparer_rapports_etape(self):
        """Correction unique : les rapports déjà enregistrés comptaient aussi les versements d'arrivée de l'étape
        précédente (même heure que le début du segment). Recettes, dépenses et bilan recalculés."""
        c = self.c
        if c.get("repare_rapports_etape"):
            return
        c["repare_rapports_etape"] = True
        for r in c.get("rapports_etape", []):
            r["recettes"], r["depenses"], r["bilan_eur"] = self._recettes_depenses(self._mouvements_segment(r["index"]))

    def _rapport_etape(self, info):
        """info : {i, seg, retard} capturé par _verifier_etape ; appelé une fois le rapport du dernier leg complété."""
        c = self.c
        seg, i = info["seg"], info["i"]
        debut_h = seg.get("debut") or ""
        recettes_l, depenses_l, bilan = self._recettes_depenses(self._mouvements_segment(i, debut_h))
        avant = seg.get("bilan_debut") or {}
        apres = self._bilan_instantane()
        delta = {k: (round(apres[k] - avant[k], 1) if k in avant else None) for k in ("followers", "notoriete", "serieux")}
        legs = [l for l in c["legs"] if l.get("segment") == i]
        opt = next((o for o in seg.get("options", []) if o["id"] == seg.get("choix")), {})
        obj = seg.get("objectif")
        rdv = [{k: r.get(k) for k in ("titre", "icao", "date", "statut", "bilan", "raison", "type")} for r in c.get("rendezvous", []) if r.get("segment") == i]
        lettres = [{"id": l["id"], "objet": l["objet"], "sponsor": l["sponsor"]} for l in c.get("courriers", []) if l["horloge"] > debut_h]   # strict : les lettres de l'arrivée précédente ne sont pas de ce segment
        rap = {
            "index": i, "de": seg["de"], "vers": seg["vers"], "vers_nom": seg.get("vers_nom", ""), "date": c["etapes_atteintes"][-1]["date"],
            "retard_j": info["retard"], "itineraire": opt.get("nom", "—"), "nb_legs": len(legs),
            "distance_nm": round(sum(l.get("distance_nm", 0) for l in legs)), "heures": round(sum(l.get("duree_h", 0) for l in legs), 1),
            "carburant_l": round(seg["suivi"].get("carburant_l", 0), 1), "estime_l": opt.get("carburant_estime_l"),
            "touchers": [abs(v) for v in seg["suivi"].get("touchers", [])], "seuil_dur_fpm": self.diff["seuil_dur_fpm"],
            "objectif": {"titre": obj["titre"], "statut": obj["statut"], "detail": obj.get("detail", "")} if obj else None,
            "recettes": recettes_l, "depenses": depenses_l, "bilan_eur": bilan, "tresorerie": apres["tresorerie"],
            "delta": delta, "followers": apres["followers"], "rendezvous": rdv, "courriers": lettres,
            "dernier_leg": legs[-1]["numero"] if legs else None, "escales_sautees": [e["icao"] for e in opt.get("etapes", [])
                                                                                   if e["icao"] not in seg["suivi"].get("visites", []) and e["icao"] != seg["vers"]],
        }
        c.setdefault("rapports_etape", []).append(rap)
        c["rapports_etape"] = c["rapports_etape"][-60:]
        return rap
