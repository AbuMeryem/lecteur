# Volume discret pour Windows 11 (module Windhawk)

Remplace l'indicateur de volume de Windows 11, cette grosse barre en bas au centre de l'écran, par une pilule fine en haut à droite. Il dérange moins pendant un film ou un jeu.

- Pilule de 120 × 14 px environ, à 28 px des bords, sans icône ni chiffre.
- Fond gris foncé, barre blanche, opacité 72 %. Elle descend à 50 % par-dessus une appli en plein écran.
- Elle apparaît en 0,15 s et disparaît environ 1,1 s après le dernier réglage.
- Les clics la traversent et elle ne prend jamais le clavier.

Les références : la pastille de volume de macOS Sonoma pour la place, l'indicateur d'iOS 16 pour la forme, celui de la Steam Deck pour la durée.

## Installer

1. Installez [Windhawk](https://windhawk.net).
2. Dans Windhawk, cliquez sur « Créer un nouveau mod », remplacez tout le code par celui de [`osd-custom-pill-discret.wh.cpp`](osd-custom-pill-discret.wh.cpp), puis compilez et activez.

Le module ne s'injecte que dans `explorer.exe`. Pour tenir Windhawk à l'écart des jeux protégés par un anti-triche, limitez aussi ses injections globales à `explorer.exe` dans ses paramètres avancés (liste d'inclusion des processus).

## Origine et licence

Ce module est une version modifiée de [OSD Custom Pill](https://windhawk.net/mods/osd-custom-pill), écrit par [yelloxygene](https://github.com/yelloxygene) (version 4.9.19). Le code d'origine ne précise pas de licence : selon les règles du dépôt [windhawk-mods](https://github.com/ramensoftware/windhawk-mods), il est donc publié sous licence MIT, et cette version modifiée l'est aussi. Tout le mérite du moteur d'animation revient à son auteur. Les modifications ici portent sur la position (coin haut droit), la taille, les couleurs neutres, l'opacité réduite en plein écran et la durée d'affichage.
