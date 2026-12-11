import QtQuick
import QtQuick.Effects

// Vignette de l'accueil (affiche, image de film, carte « Reprendre »). Au survol, elle se souleve comme un objet :
// x1,035 et 4 px plus haut, l'ombre s'ouvre dessous, l'arete du haut s'allume comme celle du triangle de verre
// du logo (geste signature de l'accueil). Ref. app TV d'Apple (tvOS 26) : le focus = elevation + illumination.
// Le contenu pose dessus (texte, barre de progression) se met en enfant : il suit l'image.
Item {
    id: t
    property alias source: img.source
    property real radius: 14
    property bool dimmed: false
    property string accessibleName
    readonly property bool hovered: ma.containsMouse
    default property alias overlay: over.data
    signal clicked()

    property real lift: hovered && !Motion.reduced ? 1 : 0
    Behavior on lift { NumberAnimation { duration: Motion.slow; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }

    Accessible.role: Accessible.Button
    Accessible.name: accessibleName
    Accessible.onPressAction: t.clicked()

    Item {
        id: press                       // l'appui s'enfonce ici, l'elevation se joue dessous : aucune liaison cassee
        anchors.fill: parent
        Item {
            id: body
            width: t.width; height: t.height
            y: -4 * t.lift
            scale: 1 + 0.035 * t.lift
            RectangularShadow {
                anchors.fill: parent
                radius: t.radius
                offset.y: 22
                blur: 44
                spread: -8
                color: "#000000"
                opacity: 0.65 * t.lift
                visible: opacity > 0.01
            }
            RoundImage {
                id: img
                anchors.fill: parent
                radius: t.radius
                ring1A: 0; ring2A: 0
                fill: "#1A1816"
                opacity: t.dimmed ? 0.55 : 1
            }
            Item { id: over; anchors.fill: parent }
            // lisere : discret au repos, plus net au survol
            Rectangle {
                anchors.fill: parent
                radius: t.radius
                color: "transparent"
                border.width: 1
                border.color: Qt.rgba(0.969, 0.961, 0.953, 0.08 + 0.10 * t.lift)
            }
            // arete du haut : la lumiere accroche le bord, plus forte au centre (reflet du logo)
            Rectangle {
                x: t.radius * 0.6; y: 0
                width: parent.width - t.radius * 1.2; height: 1
                opacity: t.lift
                visible: opacity > 0.01
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: "#00FFFFFF" }
                    GradientStop { position: 0.35; color: "#C8FFFFFF" }
                    GradientStop { position: 0.65; color: "#C8FFFFFF" }
                    GradientStop { position: 1; color: "#00FFFFFF" }
                }
            }
        }
    }
    MouseArea {
        id: ma
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: t.clicked()
    }
    PressScale { target: press; pressed: ma.pressed; depth: 0.97 }
}
