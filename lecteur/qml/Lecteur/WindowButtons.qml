import QtQuick

// Boutons de fenetre (reduire, agrandir/restaurer, fermer) : meme langage que les icones, sans verre.
Row {
    id: wb
    spacing: 0
    visible: !fenetre.fullScreen && !fenetre.pip && !fenetre.nativeFrame
    IconButton {
        icon: "win-min"; iconSize: 20
        accessibleName: "Réduire"
        onClicked: fenetre.minimize()
    }
    IconButton {
        // deux icones toujours chargees, fondu croise : jamais de bouton vide pendant le changement d'etat
        icon: "win-max"; altIcon: "win-restore"; alt: fenetre.maximized; iconSize: 20
        accessibleName: fenetre.maximized ? "Restaurer" : "Agrandir"
        onClicked: fenetre.toggleMaximize()
    }
    IconButton {
        icon: "win-close"; iconSize: 20
        accessibleName: "Fermer"
        onClicked: fenetre.close()
    }
}
