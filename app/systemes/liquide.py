"""Monnaie locale et paiement en liquide.

Chaque pays a sa devise (data/devises.json, taux de jeu fixes). La trésorerie reste comptée en euros et inclut le
liquide : retirer ne coûte que les frais bancaires ; payer en liquide diminue la trésorerie comme un paiement par carte,
et le porte-monnaie de la devise.

- Terrains « liquide uniquement » : beaucoup de pistes isolées, et une part des terrains équipés selon la région.
  Tirage fixe par terrain (affiché à l'avance, comme le carburant). Étapes fixes : carte acceptée.
- Paiements sur place concernés : carburant, jerricans, huile, nuits et repas, village et auberge, médecin, atelier,
  taxe d'atterrissage.
- Pas assez de liquide : achat impossible (carburant, jerricans, huile, atelier, village, médecin). Nuit : dans l'avion.
  Taxe d'atterrissage : facturée plus tard par virement, majorée de 50 %.
- Distributeur : étapes fixes et terrains équipés (piste en dur et carburant) ; retrait dans la devise du pays, frais
  2 % + 3 €. Bureau de change aux étapes fixes : devises étrangères restantes changées en devise locale, 6 % de perte.
"""
import json
import random

from ..config import DATA_DIR
from ..i18n import t

P_LIQUIDE_ISOLE = 0.8             # pistes sans piste en dur ou sans carburant connu
P_LIQUIDE_GROUPE = {"europe": 0.03, "nordique": 0.1, "amn": 0.03, "asie_est": 0.08, "golfe": 0.1, "caraibes": 0.3,
                    "amsud": 0.35, "asie_se": 0.35, "inde": 0.35, "levant": 0.25, "russie": 0.4, "asie_fermee": 0.4, "afrique": 0.45}
P_LIQUIDE_DEFAUT = 0.2
TAXE_CATEGORIE = {"international": 2.0, "regional": 1.0, "leger": 0.5, "brousse": 0.1}
FRAIS_RETRAIT = (0.02, 3.0)       # part du montant, forfait en €
PERTE_CHANGE = 0.06
MAJORATION_FACTURE = 1.5          # taxe d'atterrissage impayée sur place : facture par virement
RETRAITS_EUR = (50, 100, 200, 400, 800)
_devises = None


def devises():
    global _devises
    if _devises is None:
        try:
            _devises = json.loads((DATA_DIR / "devises.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _devises = {"devises": {"EUR": {"taux": 1, "nom": "euro", "symbole": "€"}}, "pays": {}}
    return _devises


class LiquideMixin:
    # ------------------------------------------------------------ devises
    def devise_pays(self, code):
        return devises()["pays"].get(code, "EUR")

    def taux(self, devise):
        return float(devises()["devises"].get(devise, {}).get("taux", 1.0))

    def devise_ici(self):
        ad = self.aerodrome_actuel()
        return self.devise_pays(ad.pays if ad else "")

    def porte_monnaie(self):
        return self.c.setdefault("liquide", {})

    def valeur_liquide_eur(self):
        return round(sum(v * self.taux(d) for d, v in self.porte_monnaie().items()), 2)

    # ------------------------------------------------------------ où faut-il du liquide ?
    def liquide_exige(self, icao):
        ad = self.cat.aerodromes.get(icao)
        if ad is None or icao in {e["icao"] for e in self.c["route"]["etapes"]}:
            return False
        rng = random.Random(f"{self.c['id']}|liquide|{icao}")
        cat = ad.categorie
        if cat == "international":
            return False                                  # carte bancaire acceptée partout
        if cat == "brousse":
            return rng.random() < P_LIQUIDE_ISOLE
        p = P_LIQUIDE_GROUPE.get(self.cat.pays_info(ad.pays).get("groupe"), P_LIQUIDE_DEFAUT)
        return rng.random() < (0.5 * p if cat == "regional" else min(0.85, 2 * p))   # terrain léger : liquide bien plus fréquent

    def besoin_liquide(self, icao):
        """Liquide à prévoir pour une escale qui l'exige : taxe d'atterrissage, une nuit au standing choisi et, si du
        carburant y est vendu, un demi-plein. Comparé à ce qu'il y a en poche dans la devise du pays."""
        from ..config import ECONOMIE
        ad = self.cat.aerodromes.get(icao)
        pays = self.cat.pays_info(ad.pays)
        d = self.devise_pays(ad.pays)
        eur = self.montant_taxe(ad)
        if self.logement_disponible(ad):
            from .avatar import STANDINGS
            eur += ECONOMIE["base_hebergement"] * pays.get("cout_vie", 1) * STANDINGS[self.pil["standing"]]["cout"] * self.diff["cout_vie"]
        prix = pays.get("carburant", {}).get(self.avion()["carburant"])
        if prix and self.carburant_dispo(icao)["dispo"]:
            eur += 0.5 * sum(r["capacite_l"] for r in self.avion()["reservoirs"]) * prix
        eur = round(eur)
        local = eur / self.taux(d)
        en_poche = self.porte_monnaie().get(d, 0)
        return {"devise": d, "eur": eur, "texte": self.fmt_devise(local, d), "en_poche": self.fmt_devise(en_poche, d),
                "suffisant": en_poche + 1e-6 >= local}

    def distributeur(self, ad):
        """Distributeur de billets : étapes fixes, et terrains en dur équipés d'un ILS. Sans ILS (approche GPS/RNP
        seule, ou aucune approche), pas de distributeur."""
        if ad is None:
            return False
        return ad.icao in {e["icao"] for e in self.c["route"]["etapes"]} or bool(ad.dur and ad.ils)

    def distributeur_ici(self):
        return self.distributeur(self.aerodrome_actuel())

    # ------------------------------------------------------------ services des terrains (carte, survol)
    def services_terrain(self, icao):
        ad = self.cat.aerodromes.get(icao)
        if ad is None:
            return None
        from .mecanique import atelier
        fixe = icao in {e["icao"] for e in self.c["route"]["etapes"]}
        cb = self.carburant_dispo(icao)
        v = None if self.logement_disponible(ad) else self.village_proche(icao)
        ifr = self.approche_ifr(icao)
        return {"nom": ad.nom, "pays_nom": self.cat.pays_info(ad.pays).get("nom", ad.pays), "fixe": fixe, "dur": bool(ad.dur), "carburant": cb["dispo"], "carburant_raison": cb.get("raison"),
                "liquide": self.besoin_liquide(icao) if self.liquide_exige(icao) else None,
                "distributeur": self.distributeur(ad), "douane": bool(ad.douane) or fixe, "logement": self.logement_disponible(ad),
                "village": {"nom": v["nom"], "km": v["km"], "auberge": v["auberge"]} if v else None,
                "atelier": atelier(ad), "ifr": ("ILS" if ifr["ils"] else "GPS/VOR") if ifr else None,
                "devise": self.devise_pays(ad.pays), "categorie": "fixe" if fixe else ad.categorie, "feux": ad.feux or fixe,
                "tour": ad.tour, "meteo": ad.meteo}

    def services_escales(self):
        """Services de tous les terrains utiles à la carte : position, escales des itinéraires, étape fixe visée."""
        c = self.c
        icaos = {c["position"]["icao"]}
        for o in (c.get("segment") or {}).get("options", []):
            icaos.update(e["icao"] for e in o["etapes"])
        i = c.get("etape_suivante", 0)
        if i < len(c["route"]["etapes"]):
            icaos.add(c["route"]["etapes"][i]["icao"])
        return {k: v for k in icaos if (v := self.services_terrain(k))}

    # ------------------------------------------------------------ à anticiper (permis, liquide)
    def _escales_a_venir(self):
        """Escales encore à faire sur l'itinéraire engagé (sans la position actuelle)."""
        opt = self.option_choisie()
        if not opt:
            return []
        suivi = self.c["segment"]["suivi"]
        faites = set(suivi.get("visites", [])) | set(suivi.get("sautees", []))
        pos = self.c["position"]["icao"]
        ks = [k for k, e in enumerate(opt["etapes"]) if e["icao"] == pos]
        return opt["etapes"][ks[-1] + 1:] if ks else [e for e in opt["etapes"] if e["icao"] not in faites]

    def anticipation(self):
        """Ce qui peut bloquer si rien n'est fait : permis à demander, liquide à retirer. Niveau : tard / bientot."""
        out = []
        for p in self.pays_requis():
            if p["urgence"] in ("tard", "bientot"):
                out.append({"type": "permis", "niveau": p["urgence"], "pays": p["nom"],
                            "texte": t("anticipe.permis_tard" if p["urgence"] == "tard" else "anticipe.permis",
                                       pays=p["nom"], echeance=p["echeance"][8:10] + "/" + p["echeance"][5:7])})
        besoins, premiere = {}, None
        for k, e in enumerate(self._escales_a_venir()):
            if not self.liquide_exige(e["icao"]):
                continue
            b = self.besoin_liquide(e["icao"])
            x = besoins.setdefault(b["devise"], {"eur": 0.0, "escales": []})
            x["eur"] += b["eur"]
            x["escales"].append(e["icao"])
            if k == 0:
                premiere = b["devise"]
        pm = self.porte_monnaie()
        for d, x in besoins.items():
            local = x["eur"] / self.taux(d)
            if pm.get(d, 0) + 1e-6 >= local:
                continue
            tard = d == premiere and not self.distributeur_ici()
            out.append({"type": "liquide", "niveau": "tard" if tard else "bientot", "devise": d,
                        "texte": t("anticipe.liquide", devise=d, besoin=self.fmt_devise(local, d), en_poche=self.fmt_devise(pm.get(d, 0), d),
                                   escales=", ".join(x["escales"]))
                        + (" " + t("anticipe.retirer_ici") if self.distributeur_ici() and d == self.devise_ici() else "")})
        return out

    def change_ici(self):
        """Bureau de change : étapes fixes et aéroports internationaux."""
        ad = self.aerodrome_actuel()
        return bool(ad and (ad.icao in {e["icao"] for e in self.c["route"]["etapes"]} or ad.categorie == "international"))

    # ------------------------------------------------------------ paiements sur place
    def _liquide_ici_requis(self):
        ad = self.aerodrome_actuel()
        return bool(ad and self.c["phase"] in ("sol", "rituel") and self.liquide_exige(ad.icao))

    def peut_payer_sur_place(self, montant_eur, force=False):
        """force : paiement toujours en liquide (commerces du village)."""
        if montant_eur <= 0 or not (force or self._liquide_ici_requis()):
            return True
        d = self.devise_ici()
        return self.porte_monnaie().get(d, 0) + 1e-6 >= montant_eur / self.taux(d)

    def _payer_sur_place(self, libelle, montant_eur, categorie, force=False):
        """Paiement sur le terrain où se trouve l'avion : en liquide là où la carte n'est pas acceptée (force : toujours,
        commerces du village). Lève une erreur sans rien changer si le liquide manque."""
        if montant_eur <= 0 or not (force or self._liquide_ici_requis()):
            self._mouvement(libelle, -montant_eur, categorie)
            return
        d = self.devise_ici()
        local = montant_eur / self.taux(d)
        pm = self.porte_monnaie()
        if pm.get(d, 0) + 1e-6 < local:
            raise self.Erreur(t("liquide.insuffisant", besoin=self.fmt_devise(local, d), dispo=self.fmt_devise(pm.get(d, 0), d)))
        pm[d] = round(pm.get(d, 0) - local, 2)
        self._mouvement(f"{libelle} ({t('liquide.en_liquide')})", -montant_eur, categorie)

    def montant_taxe(self, ad):
        """Taxe d'atterrissage : barème du pays, selon la catégorie du terrain (presque rien sur une piste de brousse)."""
        return round(float(self.cat.pays_info(ad.pays).get("taxe_atterrissage", 30)) * TAXE_CATEGORIE.get(ad.categorie, 1.0), 2)

    def _taxe_atterrissage(self, ad):
        """À l'arrivée : en liquide sur un terrain qui l'exige ; sinon facture par virement, majorée."""
        montant = self.montant_taxe(ad)
        lib = f"Taxe d'atterrissage {ad.icao}"
        if not self.liquide_exige(ad.icao):
            self._mouvement(lib, -montant, "taxes")
            return
        d = self.devise_pays(ad.pays)
        pm = self.porte_monnaie()
        local = montant / self.taux(d)
        if pm.get(d, 0) + 1e-6 >= local:
            pm[d] = round(pm.get(d, 0) - local, 2)
            self._mouvement(f"{lib} ({t('liquide.en_liquide')})", -montant, "taxes")
        else:
            self._mouvement(t("liquide.taxe_facturee", icao=ad.icao), -round(montant * MAJORATION_FACTURE, 2), "taxes")
            self._notifier(t("liquide.notif_taxe", icao=ad.icao, devise=d), t("liquide.source"), "alerte")

    def fmt_devise(self, montant, devise):
        sym = devises()["devises"].get(devise, {}).get("symbole", devise)
        dec = 0 if self.taux(devise) < 0.05 or montant >= 1000 else 2
        txt = f"{montant:,.{dec}f}".replace(",", " ").replace(".", ",")
        return f"{txt} {sym}"

    # ------------------------------------------------------------ retrait et change
    def retirer_liquide(self, montant_eur):
        self._exiger("sol", "rituel")
        if not self.distributeur_ici():
            raise self.Erreur(t("liquide.pas_de_distributeur"))
        montant_eur = float(montant_eur)
        if montant_eur <= 0:
            raise self.Erreur(t("liquide.montant_invalide"))
        frais = round(montant_eur * FRAIS_RETRAIT[0] + FRAIS_RETRAIT[1], 2)
        banque = self.c["tresorerie"] - self.valeur_liquide_eur()
        if banque - montant_eur - frais < self.plafond_decouvert():
            raise self.Erreur(t("liquide.fonds_insuffisants"))
        d = self.devise_ici()
        local = round(montant_eur / self.taux(d), 2)
        pm = self.porte_monnaie()
        pm[d] = round(pm.get(d, 0) + local, 2)
        self._mouvement(t("liquide.frais_retrait", montant=self.fmt_devise(local, d)), -frais, "finances")
        self._journal(t("liquide.journal_retrait", montant=self.fmt_devise(local, d), eur=round(montant_eur)), "info")
        self.sauver()

    def changer_liquide(self):
        """Toutes les devises étrangères en poche changées en devise locale (bureau de change : étapes fixes, aéroports internationaux)."""
        self._exiger("sol", "rituel")
        if not self.change_ici():
            raise self.Erreur(t("liquide.pas_de_change"))
        d = self.devise_ici()
        pm = self.porte_monnaie()
        autres = {k: v for k, v in pm.items() if k != d and v > 0}
        if not autres:
            raise self.Erreur(t("liquide.rien_a_changer"))
        eur = sum(v * self.taux(k) for k, v in autres.items())
        perte = round(eur * PERTE_CHANGE, 2)
        for k in autres:
            pm.pop(k)
        pm[d] = round(pm.get(d, 0) + (eur - perte) / self.taux(d), 2)
        # la valeur du liquide baisse de la perte : la trésorerie aussi
        self._mouvement(t("liquide.perte_change"), -perte, "finances")
        self.sauver()

    def vue_liquide(self):
        if not self.c:
            return None
        d = self.devise_ici()
        pm = self.porte_monnaie()
        info = devises()["devises"].get(d, {})
        return {"devise": d, "nom": info.get("nom", d), "symbole": info.get("symbole", d), "taux": self.taux(d),
                "porte_monnaie": [{"devise": k, "montant": v, "texte": self.fmt_devise(v, k), "eur": round(v * self.taux(k), 2)}
                                  for k, v in sorted(pm.items(), key=lambda x: (x[0] != d, x[0])) if v > 0.004],
                "valeur_eur": self.valeur_liquide_eur(), "exige_ici": self._liquide_ici_requis(),
                "distributeur": self.distributeur_ici(), "change": self.change_ici(), "perte_change": PERTE_CHANGE,
                "retraits": [{"eur": e, "texte": self.fmt_devise(e / self.taux(d), d),
                              "frais": round(e * FRAIS_RETRAIT[0] + FRAIS_RETRAIT[1], 2)} for e in RETRAITS_EUR]}
