# Fly Around the World — compagnon MSFS 2024

Un tour du monde (ou d'un continent) en avion léger dans Microsoft Flight Simulator 2024, escale après escale :
itinéraire, pilote, avion, budget, sponsors, réseau social, météo réelle. Application Python (FastAPI + WebSocket,
SimConnect) avec une interface HTML/JS ouverte dans le navigateur.

## Installer (joueurs)

Télécharger le zip de la dernière version dans [Releases](https://github.com/swaatche/flyaroundtheworld/releases/latest),
le décompresser, lancer `FlyAroundTheWorld.exe`. Les mises à jour suivantes se font depuis l'appli
(clic sur le titre FLY AROUND THE WORLD → Rechercher une mise à jour). La partie est conservée dans
`%APPDATA%\FlyAroundTheWorld`.

## Lancer depuis les sources

```powershell
pip install -r requirements.txt
python run.py            # avec MSFS 2024
python run.py --mock     # sans MSFS : simulateur bouchon
```
La page s'ouvre automatiquement (`--sans-navigateur` pour l'éviter). Construire l'exe : `construire_exe.bat`.
Publier une version : voir [PUBLIER_UNE_MISE_A_JOUR.md](PUBLIER_UNE_MISE_A_JOUR.md).
Diagnostic SimConnect : `python tools/diagnostic_simconnect.py --ecrire`.

## Deux visions de la carte

1. **Vision globale (avant le départ)** : pays et aérodrome de départ parmi ceux de la route de base, avion, difficulté. Le tour s'affiche avec ses étapes fixes (≈ 500 NM, pistes en dur). On **tire les poignées ◌** pour faire passer le tracé ailleurs, on **glisse les points ◆**, double-clic pour en supprimer : les étapes se raccrochent automatiquement. Validations : boucle complète, portions sans aérodrome comparées à l'autonomie réelle de l'avion (bloquant), traversées, bandeaux de saison, pays à permis long. Puis pilote et sponsor → lancement.
2. **Vision par étape** : la carte zoome sur le segment ; 2–3 itinéraires en tirets (Prudent / Direct / Audacieux), objectif en tête de fiche. On engage, on vole, et à l'étape fixe suivante on rechoisit. Le bouton « Vue globale / Vue étape » bascule entre les deux.

Le temps est **interne à l'appli** : il n'avance que par les actions (vol, préparation, nuits, ellipses de maladie ou de maintenance). Un repos de 3 nuits fait avancer l'horloge de 3 jours immédiatement.

Le panneau de droite se redimensionne en glissant la barre verticale (largeur mémorisée).

## Couverture du document de conception

| § | Système | État |
|---|---------|------|
| 1.1 | Fiche avion (mots-clés, réservoirs, conso, huile, systèmes, valeur, records de référence) | ✔ (avion personnalisé : non) |
| 1.2–1.4 | Ironman, 4 difficultés, fins (bouclé, mort, faillite, abandon), historique, tour suivant plus difficile | ✔ |
| 2.1–2.4 | Route de référence (côtière), étapes fixes 500 NM, segments, édition à la souris, validations, saisons, permis longs | ✔ |
| 2.3 | Itinéraires Prudent / Direct / Audacieux, sous-étapes ≈ 100 NM, risques 5 axes, carburant, équipement exigé, permis, alertes, engagement définitif, déroutement justifié ou non | ✔ (atelier : déduit de la base) |
| 3.1–3.2 | Temps interne, consommation de temps (vol, préparation, nuits, ellipses), temps de service | ✔ |
| 3.3 | Calendrier mois : planning, réel, projeté, retard, échéances, fenêtres, défis, permis, périodes bloquées, récurrentes, saisons, lever/coucher du soleil, simulation « si je reste N jours » | ✔ |
| 3.4 | Effets du retard par paliers, replanification (3 max), retard « subi » atténué s'il est rendu visible | ✔ |
| 3.5–3.6 | Mois/heure/carburant imposés, météo live déclarative, rituel complet (avion, aérodrome, moteur, heure, carburant, permis, aptitude), vol interrompu, rituel d'arrivée | ✔ |
| 4 | CRS, cycle de segment, jauges (trésorerie, notoriété, sérieux, spécialisations) | ✔ |
| 5.1 | Sponsor principal : 3 offres, personnalités, avance, versements, prime finale, clauses (délai, sécurité, image, audace, publications), pénalités, résiliation, avenant | ✔ (exclusivité : catégories exclusives des partenaires) |
| 5.2 | Partenaires : huile, pneumatiques, avionique, moteur, carburant, équipement pilote ; rupture si usure moteur élevée | ✔ |
| 5.3 | Comité, records (perso et référence avion), dons avec multiplicateur dramatique | ✔ |
| 5.4 | Découvert plafonné à 1,5 CRS + intérêts, prêt, sponsor de sauvetage, revente d'équipement, faillite | ✔ |
| 6 | Bibliothèque d'objectifs en `data/objectifs.json` : éligibilité, portée (itinéraire, leg désigné, étape), fenêtre, chronométré, récompense, échec, difficulté ; tirage avec priorités (stars, clauses), variété, calibrage | ✔ |
| 7 | Réseau « Altigram » : captures liées à la télémétrie, attrait (lieu, lumière, météo, phase, contexte, fraîcheur, nouveauté), saturation, résumé d'étape, érosion, anti-abus, paliers, notifications | ✔ (météo : vent, précipitations, visibilité) |
| 7.5 | 10 stars : arcs scriptés, défis injectés dans les itinéraires, partages, réactions, rivalités, mises en relation, désintérêt | ✔ (3–4 étapes d'arc par star) |
| 8 | Usure par système, abus (surrégime, huile, culasse, atterrissage dur, volets, terrain sommaire), environnement, huile, pannes natives (bascules suivies) et simulées (volets, PA), réparation atelier / fortune, inspection, révision, accident et remplacement | ✔ (à valider dans MSFS 2024) |
| 9 | Santé, moral, fatigue, alimentation, interactions, 4 standings, maladies (pays, saison, standing, fatigue), mort | ✔ |
| 10 | Assurances avion et santé, primes, franchise, exclusions | ✔ |
| 11 | Permis par pays (aucune / déclaration / permis / permis long), délai, urgent, refus, attente, blocage au rituel | ✔ |
| 12 | Équipement : kit maritime (exigé), froid, désert, oxygène, sanitaire, provisions, pièces, convoyage (si l'avion le permet), revente 50 % | ✔ |
| 13 | Événements aléatoires (pénurie, prix, fermeture et remplacement d'étape, grève, retard administratif, pièce introuvable, aéroclub, presse, sponsor local, intoxication) | ✔ |
| 14 | Anti-triche : slew, saut de position, carburant ajouté, accélération en chrono, changement d'avion → objectif invalidé, sérieux −, assurance exclue | ✔ |
| 15 | Multiplicateurs de difficulté (capital, pannes, générosité, maladie, coût de la vie, tolérance, seuil dur, pannes par leg, assurance) | ✔ |
| 16 | Écrans : carte, calendrier, rituel, bureau, hangar (onglet Avion), avatar (Pilote), réseau, historique (Journal) | ✔ |

**Reste ouvert** (§19 du document) : avion personnalisé, arcs détaillés des stars (3 à 5 étapes chacune), calibrage économique, validation SimConnect des pannes, du carburant et du crash sur chaque avion.

## Données modifiables sans toucher au code

`data/objectifs.json`, `data/stars.json`, `data/evenements.json`, `data/equipement.json`, `data/difficulte.json`, `data/sponsors.json`, `data/pays.json`, `data/avions.json`, `data/route_flyzolo.json`. Réglages généraux : `app/config.py`.

## Remarque

Les sauvegardes 0.1 / 0.2 ne sont pas compatibles : la 0.3 démarre une nouvelle campagne.
