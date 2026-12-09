import QtQuick

// Icone SVG de la maquette, rasterisee a la taille d'affichage x densite de l'ecran (nette a 1x / 1,5x / 2x)
Image {
    property string name
    width: 22
    height: 22
    source: name ? Qt.resolvedUrl("../../assets/icons/" + name + ".svg") : ""
    sourceSize: Qt.size(Math.round(width), Math.round(height))
    fillMode: Image.PreserveAspectFit
    smooth: true
    mipmap: false
    asynchronous: false
    cache: true
}
