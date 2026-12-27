import QtQuick

// Boutons de fenetre (reduire, agrandir/restaurer, fermer) : meme langage que les icones, sans verre.
Row {
    id: wb
    spacing: 0
    // bibliotheque : boutons presents aussi en plein ecran, sinon aucun moyen visible d'en sortir (27/12)
    property bool inFullScreen: true
    visible: (inFullScreen || !fenetre.fullScreen) && !fenetre.pip && !fenetre.nativeFrame
    IconButton {
        icon: "win-min"; iconSize: 20
        accessibleName: "Réduire"
        onClicked: fenetre.minimize()
    }
    IconButton {
        // deux icones toujours chargees, fondu croise : jamais de bouton vide pendant le changement d'etat
        icon: "win-max"; altIcon: "win-restore"; alt: fenetre.maximized || fenetre.fullScreen; iconSize: 20
        accessibleName: fenetre.maximized || fenetre.fullScreen ? "Restaurer" : "Agrandir"
        onClicked: fenetre.toggleMaximize()
    }
    IconButton {
        icon: "win-close"; iconSize: 20
        accessibleName: "Fermer"
        onClicked: fenetre.close()
    }
}
