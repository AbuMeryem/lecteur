<img src="lecteur/assets/lecteur.png" width="128" alt="">

# WatchTheHeck

Un lecteur vidéo pour Windows, sobre et fluide, dans l'esprit de l'app TV d'Apple. Il repose sur le moteur de VLC : il lit tous les formats que VLC lit (mkv, mp4, avi, HEVC 10 bits, AV1, HDR…).

Le dépôt contient aussi un petit module Windhawk qui remplace l'indicateur de volume de Windows 11 par une pilule discrète dans le coin de l'écran (dossier [`windhawk-volume-discret`](windhawk-volume-discret)).

## Télécharger

Prendre `WatchTheHeck-windows-x64.zip` dans la [dernière version](https://github.com/AbuMeryem/lecteur/releases/latest), le décompresser où l'on veut, lancer `Lecteur.exe`. Rien d'autre à installer : le moteur de VLC est inclus, VLC peut être désinstallé.

Pour en faire le lecteur par défaut, voir [plus bas](#lecteur-par-défaut).

## Ce que fait WatchTheHeck

- Choisit seul la version originale et les sous-titres français complets. Si le film n'a pas de version originale, il n'affiche que les sous-titres forcés.
- Sous-titres en Inter semi-gras, avec un halo noir. La taille et la position reprennent celles de Netflix.
- Au premier lancement, une police de sous-titres (« WTH Sous-titres », dérivée d'Inter) est installée pour l'utilisateur courant, pour que le moteur de VLC dessine avec la même lettre quand il prend le relais.
- Les sous-titres montent en haut de l'image quand un générique, un lieu ou des sous-titres incrustés occupent le bas, et y restent pendant tout le générique, comme le font les sous-titreurs professionnels.
- Image fidèle : la bonne matrice de couleur pour chaque film, du HDR affiché sans bandes, de la 4K réduite proprement à la taille de l'écran.
- 24 images/s régulières en 4K HDR, calculées par la carte graphique dédiée quand il y en a une.
- Volume jusqu'à 200 %, comme VLC.
- Les commandes disparaissent après une seconde sans bouger la souris.
- Plein écran bord à bord, fenêtre sans cadre, mini-fenêtre, reprise là où on s'était arrêté.
- Bibliothèque : les dossiers de vidéos sont rangés en séries (affiche, saisons, épisodes avec titre et résumé, tirés de TVmaze) et en films. Le bouton « Lecture » reprend à l'épisode en cours.
- Le son au clavier (flèches haut et bas) n'affiche que le pourcentage, sans faire revenir les commandes.

## Installer depuis le code

Il faut Windows 10 ou 11, [VLC 3](https://www.videolan.org/vlc/) en 64 bits (seulement pour construire : son moteur est ensuite copié dans l'appli) et Python 3.12 ou plus récent.

```
cd lecteur
python -m venv .venv
.venv\Scripts\pip install PySide6==6.12.1 python-vlc pycaw comtypes imageio-ffmpeg numpy psutil pyinstaller
.venv\Scripts\python lecteur.py "C:\chemin\vers\film.mkv"
```

Pour fabriquer l'appli (`dist\Lecteur\Lecteur.exe`) :

```
.venv\Scripts\python -m PyInstaller lecteur.spec --noconfirm
.venv\Scripts\python tools\embarquer_vlc.py dist\Lecteur
```

La deuxième commande copie le moteur de VLC (123 Mo) à côté de `Lecteur.exe` : l'appli marche alors sur un PC sans VLC.

## Lecteur par défaut

Pour proposer WatchTheHeck dans « Ouvrir avec » et dans Paramètres > Applications par défaut :

```
.venv\Scripts\python tools\associer.py "C:\chemin\vers\dist\Lecteur\Lecteur.exe" --ouvrir
```

Windows ne laisse pas un programme se déclarer lui-même lecteur par défaut. La commande ouvre la bonne page des Paramètres : il reste à cliquer sur « Définir par défaut ».

## Réglages par variables d'environnement

| Variable | Effet |
|---|---|
| `LECTEUR_GPU=integre` | rendu sur la carte graphique intégrée (moins de consommation sur batterie) |
| `LECTEUR_DECODAGE=materiel` | décodage par la carte graphique (moins de processeur, cadence un peu moins régulière) |
| `LECTEUR_RV32=1` | ancienne chaîne d'image de VLC |
| `LECTEUR_INCRUSTES=0` | ne cherche pas le texte incrusté dans l'image (sous-titres toujours en bas, sauf consigne du fichier) |

## Licences

Code de WatchTheHeck : MIT (voir [LICENSE](LICENSE)). Polices Inter et Instrument Sans : SIL Open Font License, fichiers dans `lecteur/assets/fonts`. VLC, python-vlc et Qt/PySide6 gardent leurs propres licences (LGPL) et ne sont pas inclus dans le code de ce dépôt. La version à télécharger embarque libVLC (LGPL 2.1, licence dans `vlc/COPYING.txt`, code source sur [code.videolan.org](https://code.videolan.org/videolan/vlc)), Qt/PySide6 (LGPL 3) et FFmpeg ([ffmpeg.org](https://ffmpeg.org/legal.html)).

Affiches, titres et résumés des séries : [TVmaze](https://www.tvmaze.com), sous licence CC BY-SA 4.0.
