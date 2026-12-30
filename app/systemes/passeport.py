"""Passeport du pilote : page d'identité (données officielles du tour) et cachets d'entrée.

Contrôle aux frontières : chaque atterrissage qui fait franchir une frontière contrôlée (hors espace Schengen entre
pays membres, hors territoires d'une même union douanière : même règle que la douane) ouvre un contrôle. Le passeport
doit être présenté (onglet Pilote ou bandeau de la phase) : le cachet d'entrée tombe dans le carnet. Tant qu'il ne
l'est pas, aucun départ. Laisser passer du temps avant (nuit, pause, maintenance, village…) = entrée irrégulière :
amende et sérieux en baisse à la présentation, un cachet « amende acquittée » s'ajoute.
Le service qui tamponne est l'autorité des frontières du pays (nom propre, laissé dans sa langue), sinon un libellé
générique traduit (data/i18n : passeport.service_defaut).
"""
from datetime import date, timedelta
import hashlib

from ..geographie import douane_requise
from ..i18n import t

_ISO3 = None


def iso3(code):
    """Code pays à trois lettres des passeports (OACI 9303) : data/iso3.json."""
    global _ISO3
    if _ISO3 is None:
        import json
        from pathlib import Path
        _ISO3 = json.loads((Path(__file__).resolve().parents[2] / "data" / "iso3.json").read_text(encoding="utf-8"))
    return _ISO3.get(code, code)


AMENDE_PASSEPORT_EUR = 250      # × coût de la vie du pays
SERIEUX_PASSEPORT = -3

SERVICES = {
    "BE": "Police fédérale · Contrôle frontière", "FR": "Police aux frontières", "GB": "UK Border Force", "IE": "Garda National Immigration Bureau",
    "NL": "Koninklijke Marechaussee", "DE": "Bundespolizei", "LU": "Police grand-ducale", "CH": "Grenzwache · Corps des gardes-frontière",
    "AT": "Bundespolizei · Grenzkontrolle", "IT": "Polizia di Frontiera", "ES": "Policía Nacional · Fronteras", "PT": "SEF · Fronteiras",
    "DK": "Rigspolitiet · Grænsekontrol", "NO": "Politiet · Grensekontroll", "SE": "Polisen · Gränskontroll", "FI": "Rajavartiolaitos",
    "FO": "Føroya Politi · Tollur", "IS": "Lögreglan · Landamæraeftirlit", "GL": "Politi · Grænsekontrol Kalaallit Nunaat",
    "CA": "Canada Border Services Agency", "US": "U.S. Customs and Border Protection", "MX": "Instituto Nacional de Migración",
    "BS": "Bahamas Immigration", "CU": "Inmigración y Extranjería", "BZ": "Belize Immigration", "GT": "Instituto Guatemalteco de Migración",
    "SV": "Dirección General de Migración", "HN": "Instituto Nacional de Migración", "NI": "Migración y Extranjería", "CR": "Migración y Extranjería",
    "PA": "Servicio Nacional de Migración", "CO": "Migración Colombia", "EC": "Migración Ecuador", "VE": "SAIME · Migración", "AR": "Dirección Nacional de Migraciones",
    "RU": "Пограничная служба ФСБ", "BY": "Государственный пограничный комитет", "KZ": "Шекара қызметі", "UZ": "Chegara qo'shinlari", "KG": "Чек ара кызматы",
    "CN": "中国边检 · China Immigration Inspection", "KP": "조선 출입국 사업국", "KR": "법무부 출입국 · Korea Immigration Service", "JP": "出入国在留管理庁 · Immigration Services Agency",
    "TW": "內政部移民署 · National Immigration Agency", "PH": "Bureau of Immigration", "MY": "Jabatan Imigresen Malaysia", "ID": "Direktorat Jenderal Imigrasi",
    "SG": "Immigration & Checkpoints Authority", "TH": "สำนักงานตรวจคนเข้าเมือง · Immigration Bureau", "MM": "Immigration and Population", "IN": "Bureau of Immigration · India",
    "BD": "Department of Immigration & Passports", "LK": "Department of Immigration and Emigration", "MV": "Maldives Immigration", "PK": "Federal Investigation Agency · Immigration",
    "OM": "Royal Oman Police · Passports", "AE": "ICP · Federal Authority for Identity", "QA": "General Directorate of Passports", "BH": "Nationality, Passports & Residence",
    "SA": "الجوازات · General Directorate of Passports", "KW": "General Department of Residency Affairs", "IR": "پلیس مهاجرت · Immigration Police", "IQ": "Residency Directorate",
    "JO": "Public Security Directorate · Borders", "IL": "Population and Immigration Authority", "EG": "Passports, Emigration & Nationality", "LB": "Sûreté générale",
    "TR": "Emniyet · Pasaport Polisi", "GR": "Ελληνική Αστυνομία · Hellenic Police", "CY": "Civil Registry and Migration", "UA": "Державна прикордонна служба",
    "GE": "Patrol Police · Border", "AZ": "Dövlət Sərhəd Xidməti", "AM": "Border Guard", "AU": "Australian Border Force", "PL": "Straż Graniczna",
    "CZ": "Cizinecká policie", "HU": "Rendőrség · Határrendészet", "SK": "Hraničná a cudzinecká polícia", "RO": "Poliția de Frontieră", "BG": "Гранична полиция",
    "HR": "Granična policija", "SI": "Mejna policija", "RS": "Granična policija", "BA": "Granična policija BiH", "MK": "Гранична полиција", "AL": "Policia Kufitare",
    "EE": "Politsei- ja Piirivalveamet", "LV": "Valsts robežsardze", "LT": "Valstybės sienos apsaugos tarnyba", "MD": "Poliția de Frontieră", "LY": "Passports & Nationality",
}


class PasseportMixin:
    def _service_frontiere(self, code):
        return SERVICES.get(code) or t("passeport.service_defaut")

    def _cachet(self, ad, jour):
        return {"code": ad.pays, "pays": self.cat.pays_info(ad.pays).get("nom", ad.pays), "date": jour, "icao": ad.icao,
                "service": self._service_frontiere(ad.pays)}

    def _cachets_historiques(self):
        """Parties commencées avant le contrôle aux frontières : cachets reconstitués d'après les legs (entrées
        contrôlées seulement), considérés comme présentés."""
        c = self.c
        ad0 = self.cat.aerodromes.get(c["route"]["etapes"][0]["icao"])
        cur = ad0.pays if ad0 else None
        out = []
        for l in c["legs"]:
            ad = self.cat.aerodromes.get(l.get("vers"))
            if ad is None or ad.pays == cur:
                continue
            if douane_requise(cur, ad.pays):
                out.append(self._cachet(ad, (l.get("fin") or "")[:10]))
            cur = ad.pays
        return out

    def _controle_frontiere(self, leg, ad):
        """Arrivée : frontière contrôlée franchie → contrôle des passeports en attente."""
        dep = self.cat.aerodromes.get(leg["de"])
        if dep is None or not douane_requise(dep.pays, ad.pays):
            return
        cp = self._cachet(ad, self.heure_locale().date().isoformat())
        cp["infraction"] = False
        self.c["controle_passeport"] = cp
        self._notifier(t("passeport.notif_controle", pays=cp["pays"], icao=ad.icao, service=cp["service"]), t("passeport.source"), "alerte")

    def _controle_temps_passe(self):
        """Du temps passe au sol sans avoir présenté le passeport : entrée irrégulière."""
        c = self.c
        cp = c.get("controle_passeport") if c else None
        if not cp or cp.get("infraction") or c["phase"] != "sol":
            return
        cp["infraction"] = True
        cp["amende"] = round(AMENDE_PASSEPORT_EUR * self.cat.pays_info(cp["code"]).get("cout_vie", 1.0))
        self._notifier(t("passeport.notif_infraction", pays=cp["pays"], amende=cp["amende"]), t("passeport.source"), "alerte")

    def presenter_passeport(self):
        self._exiger("sol")
        c = self.c
        cp = c.get("controle_passeport")
        if not cp:
            raise self.Erreur(t("passeport.rien_a_presenter"))
        cachet = {k: cp[k] for k in ("code", "pays", "date", "icao", "service")}
        if cp.get("infraction"):
            cachet["amende"] = cp["amende"]
            self._mouvement(t("passeport.mouvement_amende", pays=cp["pays"]), -cp["amende"], "taxes")
            self._jauge("serieux", SERIEUX_PASSEPORT)
            self._journal(t("passeport.journal_amende", pays=cp["pays"], amende=cp["amende"]), "alerte")
        else:
            self._journal(t("passeport.journal_tamponne", pays=cp["pays"], icao=cp["icao"]), "succes")
        c.setdefault("cachets", []).append(cachet)
        c["controle_passeport"] = None
        self.sauver()
        return cachet

    def passeport_resume(self):
        """v0.10 : résumé pour la tuile Passeport de l'onglet Pilote (cachets, pays visités, dernier pays tamponné)."""
        c = self.c
        if not c:
            return None
        cachets = c.get("cachets") or []
        ad0 = self.cat.aerodromes.get(c["route"]["etapes"][0]["icao"])
        vus = ({ad0.pays} if ad0 else set()) | {self.cat.aerodromes.get(l.get("vers")).pays for l in c["legs"] if self.cat.aerodromes.get(l.get("vers"))}
        return {"cachets": len(cachets), "pays": len(vus), "dernier": cachets[-1].get("pays") if cachets else None}

    def passeport(self):
        c = self.c
        if not c:
            return None
        etapes = c["route"]["etapes"]
        ad0 = self.cat.aerodromes.get(etapes[0]["icao"])
        pays0 = ad0.pays if ad0 else etapes[0].get("pays", "")
        nom_pays = lambda code: self.cat.pays_info(code).get("nom", code)
        depart = c["planning"][0]["date"]
        if "cachets" not in c:
            c["cachets"] = self._cachets_historiques()
        cachets = c["cachets"]
        vus = {pays0} | {self.cat.aerodromes.get(l.get("vers")).pays for l in c["legs"] if self.cat.aerodromes.get(l.get("vers"))}
        h = hashlib.sha1(c["id"].encode()).hexdigest().upper()
        numero = "ATW" + "".join(ch for ch in h if ch.isdigit())[:6].ljust(6, "0")
        d0 = date.fromisoformat(depart)
        return {
            "nom": c.get("pilote_nom", ""), "numero": numero, "pays_emission": nom_pays(pays0), "code_emission": pays0, "code_mrz": iso3(pays0),
            "lieu_emission": ad0.nom if ad0 else etapes[0]["icao"], "date_emission": depart,
            "expiration": d0.replace(year=d0.year + 10).isoformat() if not (d0.month == 2 and d0.day == 29) else (d0 + timedelta(days=3652)).isoformat(),
            "avion": self.avion().get("nom", ""), "distance_nm": round(sum(l.get("distance_nm", 0) for l in c["legs"])),
            "heures": round(sum(l.get("duree_h", 0) for l in c["legs"]), 1), "legs": len(c["legs"]), "pays": len(vus),
            "etapes": max(0, len(c.get("etapes_atteintes", [])) - 1), "etapes_total": max(0, len(etapes) - 1),
            "jour": (self.heure_locale().date() - d0).days + 1, "cachets": cachets, "controle": c.get("controle_passeport"),
        }
