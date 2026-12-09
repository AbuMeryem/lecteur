# Lecteur

Un lecteur vidéo pour Windows, sobre et fluide, dans l'esprit de l'app TV d'Apple. Il repose sur le moteur de VLC : il lit tous les formats que VLC lit (mkv, mp4, avi, HEVC 10 bits, AV1, HDR…).

Le dépôt contient aussi un petit module Windhawk qui remplace l'indicateur de volume de Windows 11 par une pilule discrète dans le coin de l'écran (dossier [`windhawk-volume-discret`](windhawk-volume-discret)).

## Ce que fait Lecteur

- Choisit seul la version originale et les sous-titres français complets. Si le film n'a pas de version originale, il n'affiche que les sous-titres forcés.
- Sous-titres en Inter semi-gras, avec un halo noir. La taille et la position reprennent celles de Netflix.
- Image fidèle : la bonne matrice de couleur pour chaque film, du HDR affiché sans bandes, de la 4K réduite proprement à la taille de l'écran.
- 24 images/s régulières en 4K HDR, calculées par la carte graphique dédiée quand il y en a une.
- Volume jusqu'à 200 %, comme VLC.
- Les commandes disparaissent après une seconde sans bouger la souris.
- Plein écran bord à bord, fenêtre sans cadre, mini-fenêtre, reprise là où on s'était arrêté.

## Installer depuis le code

Il faut Windows 10 ou 11, [VLC 3](https://www.videolan.org/vlc/) en 64 bits et Python 3.12 ou plus récent.

```
cd lecteur
python -m venv .venv
.venv\Scripts\pip install PySide6==6.12.1 python-vlc pycaw comtypes pyinstaller
.venv\Scripts\python lecteur.py "C:\chemin\vers\film.mkv"
```

Pour fabriquer l'appli (`dist\Lecteur\Lecteur.exe`) :

```
.venv\Scripts\python -m PyInstaller lecteur.spec --noconfirm
```

Pour proposer Lecteur dans « Ouvrir avec » et dans Paramètres > Applications par défaut :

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

## Licences

Code de Lecteur : MIT (voir [LICENSE](LICENSE)). Polices Inter et Instrument Sans : SIL Open Font License, fichiers dans `lecteur/assets/fonts`. VLC, python-vlc et Qt/PySide6 gardent leurs propres licences (LGPL) et ne sont pas inclus dans ce dépôt.
