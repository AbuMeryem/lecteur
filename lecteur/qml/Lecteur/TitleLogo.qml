import QtQuick

// Titre d'une vignette : le vrai logo du film ou de la serie (TMDB) quand il est la, sinon le titre ecrit.
// Le logo est cale a gauche, borne en hauteur (logos carres type « Lost ») et en largeur (logos tres longs).
Item {
    id: tl
    property string title: ""
    property string logo: ""
    property int logoH: 28
    property real maxW: width * 0.72
    property int pixelSize: 16
    readonly property bool hasLogo: img.status === Image.Ready
    implicitHeight: hasLogo ? img.height : label.implicitHeight
    height: implicitHeight

    Image {
        id: img
        source: tl.logo
        visible: tl.hasLogo
        width: Math.min(tl.maxW, tl.logoH * implicitWidth / Math.max(1, implicitHeight))
        height: tl.hasLogo ? Math.min(tl.logoH, width * implicitHeight / Math.max(1, implicitWidth)) : 0
        anchors.bottom: parent.bottom
        fillMode: Image.PreserveAspectFit
        horizontalAlignment: Image.AlignLeft
        smooth: true; mipmap: true; asynchronous: true; cache: true
        Accessible.name: tl.title
    }
    HLabel {
        id: label
        visible: !tl.hasLogo
        width: parent.width
        text: tl.title
        font.pixelSize: tl.pixelSize
        weight: 650
    }
}
