# Publier une mise à jour (GitHub)

Dépôt : https://github.com/swaatche/flyaroundtheworld (doit être **public** pour que l'appli puisse lire les versions).

L'appli compare sa version (`VERSION` dans `app/config.py`) au **tag de la dernière release** du dépôt.
Si le tag est plus récent, elle le signale (pastille sur le titre, message au démarrage) et propose
« Installer et redémarrer » dans la fenêtre À propos (clic sur le titre FLY AROUND THE WORLD).

## À chaque nouvelle version

1. **Numéro de version** : dans `app/config.py`, passer `VERSION` à la nouvelle valeur (ex. `"0.11"`).
2. **Construire l'exe** : lancer `construire_exe.bat`.
   Il produit `dist\FlyAroundTheWorld\` et le zip `dist\FlyAroundTheWorld-0.11.zip`.
3. **Créer la release sur GitHub** : *Releases* → *Draft a new release*
   - *Tag* : `v0.11` (un « v » suivi exactement de `VERSION`) ;
   - *Title* : `Fly Around the World 0.11` ;
   - *Description* : les nouveautés, en quelques lignes (elles s'affichent telles quelles dans l'appli) ;
   - joindre le fichier `FlyAroundTheWorld-0.11.zip` (*Attach binaries*) ;
   - *Publish release* (pas « pre-release », pas brouillon : seule la dernière release publiée compte).
4. C'est tout : au prochain lancement, les joueurs voient la mise à jour.

## Ce que fait l'appli chez le joueur

- Téléchargement du zip dans un dossier temporaire, décompression.
- Sauvegarde de la partie, fermeture de l'appli.
- Un petit script (fenêtre noire quelques secondes) copie les nouveaux fichiers sur le dossier de l'exe, puis relance l'appli.
- La partie et les fiches avions sont dans `%APPDATA%\FlyAroundTheWorld` : jamais touchées.

## Points d'attention

- **Format des sauvegardes** : si une version change la structure de la partie, prévoir la reprise des anciennes
  parties au chargement (valeurs par défaut pour les nouveaux champs), comme pour le stress du pilote.
- **Antivirus / SmartScreen** : un exe non signé qui se met à jour peut être signalé chez certains joueurs.
  Le lien « Voir sur GitHub » permet toujours la mise à jour à la main.
- **Version Python (run.py)** : pas de mise à jour automatique ; l'appli affiche seulement le lien de téléchargement.
- **Limite de l'API GitHub** : 60 vérifications par heure et par adresse IP sans compte ; l'appli ne vérifie
  qu'au démarrage (et sur demande), avec 10 minutes de cache.
