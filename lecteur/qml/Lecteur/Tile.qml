import QtQuick
import QtQuick.Effects

// Vignette de l'accueil (affiche, image de film, carte « Reprendre »). Survol valide sur la maquette accueil2
// le 12/12/2026, ref. le focus de l'app TV d'Apple (tvOS) : la vignette se souleve (x1,05, 6 px), s'incline vers
// le pointeur (5 deg / 4 deg au plus), un reflet de verre blanc bleute suit la main, l'image glisse en parallaxe
// a l'interieur. Entree vive avec un leger depassement, sortie plus lente. L'arete du haut s'allume (logo).
// Le contenu pose dessus (texte, barre de progression) se met en enfant : il suit l'image.
Item {
    id: t
    property alias source: img.source
    property real radius: 14
    property bool dimmed: false
    property bool playCue: false                 // carte « Reprendre » : bouton lecture en verre au centre
    property string accessibleName
    readonly property bool hovered: ma.containsMouse
    default property alias overlay: over.data
    signal clicked()

    // 0 -> 1 au survol ; l'entree depasse un peu (ressort amorti), la sortie se pose lentement
    property real lift: hovered && !Motion.reduced ? 1 : 0
    Behavior on lift {
        NumberAnimation {
            duration: t.hovered ? 380 : 550
            easing.type: Easing.BezierSpline
            easing.bezierCurve: t.hovered ? [0.2, 0.9, 0.25, 1.12, 1, 1] : [0.3, 0.7, 0.2, 1, 1, 1]
        }
    }
    // reflet et bouton : simple fondu (pas de depassement)
    property real glow: hovered ? 1 : 0
    Behavior on glow { NumberAnimation { duration: t.hovered ? 300 : 500; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }

    // pointeur en -1..1 sur la vignette, lisse (le suivi reste doux)
    property real px: 0
    property real py: 0
    Behavior on px { enabled: !Motion.reduced; NumberAnimation { duration: 120 } }
    Behavior on py { enabled: !Motion.reduced; NumberAnimation { duration: 120 } }

    Accessible.role: Accessible.Button
    Accessible.name: accessibleName
    Accessible.onPressAction: t.clicked()

    Item {
        id: press                       // l'appui s'enfonce ici, l'elevation se joue dessous : aucune liaison cassee
        anchors.fill: parent
        Item {
            id: body
            width: t.width; height: t.height
            y: -6 * t.lift
            scale: 1 + 0.05 * t.lift
            transform: [
                Rotation { origin.x: body.width / 2; origin.y: body.height / 2; axis { x: 0; y: 1; z: 0 }
                           angle: Motion.reduced ? 0 : t.px * 5 * t.lift },
                Rotation { origin.x: body.width / 2; origin.y: body.height / 2; axis { x: 1; y: 0; z: 0 }
                           angle: Motion.reduced ? 0 : t.py * 4 * t.lift }
            ]
            RectangularShadow {
                anchors.fill: parent
                radius: t.radius
                offset.y: 28
                blur: 50
                spread: -12
                color: "#000000"
                opacity: 0.85 * t.lift
                visible: opacity > 0.01
            }
            RoundImage {
                id: img
                anchors.fill: parent
                radius: t.radius
                ring1A: 0; ring2A: 0
                fill: "#1A1816"
                opacity: t.dimmed ? 0.55 : 1
                zoom: 1 + 0.06 * t.lift
                panX: -t.px * t.lift
                panY: -t.py * t.lift
            }
            Item { id: over; anchors.fill: parent }
            // reflet de verre qui suit le pointeur
            ShaderEffect {
                anchors.fill: parent
                visible: t.glow > 0.01
                property size itemSize: Qt.size(width, height)
                property point center: Qt.point(width / 2 + t.px * width / 2 / body.scale, height / 2 + t.py * height / 2 / body.scale)
                property real radius: t.radius
                property real reach: 220
                property real strength: t.glow
                property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
                fragmentShader: Qt.resolvedUrl("../../assets/shaders/glare.frag.qsb")
            }
            // bouton lecture en verre (cartes « Reprendre »)
            Rectangle {
                visible: t.playCue && t.glow > 0.01
                width: 56; height: 56; radius: 28
                x: (parent.width - width) / 2
                y: parent.height * 0.42 - height / 2
                color: "#29F7F5F3"
                border.width: 1
                border.color: "#47F7F5F3"
                opacity: t.glow
                scale: 0.82 + 0.18 * t.glow
                Rectangle { x: 14; y: 1; width: parent.width - 28; height: 1; color: "#8CFFFFFF" }
                Icon { name: "play"; width: 20; height: 20; anchors.centerIn: parent; anchors.horizontalCenterOffset: 2 }
            }
            // lisere : discret au repos, plus net au survol
            Rectangle {
                anchors.fill: parent
                radius: t.radius
                color: "transparent"
                border.width: 1
                border.color: Qt.rgba(0.925, 0.949, 1, 0.08 + 0.14 * t.glow)
            }
            // arete du haut : la lumiere accroche le bord, plus forte au centre (reflet du logo)
            Rectangle {
                x: t.radius * 0.6; y: 0
                width: parent.width - t.radius * 1.2; height: 1
                opacity: 0.8 * t.glow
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
        onPositionChanged: function(m) {
            t.px = Math.max(-1, Math.min(1, m.x / width * 2 - 1))
            t.py = Math.max(-1, Math.min(1, m.y / height * 2 - 1))
        }
        onExited: { t.px = 0; t.py = 0 }
    }
    PressScale { target: press; pressed: ma.pressed; depth: 0.97 }
}
