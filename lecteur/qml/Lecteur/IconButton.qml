import QtQuick

// Bouton rond de 40 px dans une capsule (maquette .ib). Une seule reaction a l'appui (MOTION.md 3.3) :
// le bouton s'enfonce (0,92, 100 ms) puis revient sur ressort ; la capsule allume une lueur au point touche.
Item {
    id: b
    property string icon
    property string altIcon            // icone de remplacement (lecture <-> pause), fondu croise facon SF Symbols
    property bool alt: false
    property real iconSize: 22
    property bool expanded: false
    property bool on: false            // interrupteur actif (boucle) : pastille blanche pleine
    property var glass: null           // capsule de verre parente (lueur)
    property string accessibleName
    readonly property bool hovered: ma.containsMouse
    readonly property bool pressed: ma.pressed
    readonly property real faceScale: face.scale        // essais : retour d'appui des la 1re image
    signal clicked()

    width: 40
    height: 40
    Accessible.role: Accessible.Button
    Accessible.name: accessibleName
    Accessible.onPressAction: b.clicked()

    Item {
        id: face
        anchors.fill: parent
        transformOrigin: Item.Center

        Rectangle {
            anchors.fill: parent
            radius: 20
            color: "white"
            opacity: b.on ? 0.92 : b.expanded ? 0.18 : (ma.containsMouse ? 0.12 : 0)
            Behavior on opacity { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
        }
        Icon {
            id: i1
            anchors.centerIn: parent
            width: b.iconSize; height: b.iconSize
            name: b.icon
            opacity: b.alt ? 0 : 1
            scale: Motion.reduced ? 1 : (b.alt ? 0.6 : 1)
            Behavior on opacity { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
            Behavior on scale { SpringAnimation { spring: Motion.smoothSpring; damping: Motion.smoothDamping; epsilon: Motion.epsilon } }
        }
        Icon {
            anchors.centerIn: parent
            width: b.iconSize; height: b.iconSize
            name: b.altIcon
            visible: b.altIcon !== ""
            opacity: b.alt ? 1 : 0
            scale: Motion.reduced ? 1 : (b.alt ? 1 : 0.6)
            Behavior on opacity { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
            Behavior on scale { SpringAnimation { spring: Motion.smoothSpring; damping: Motion.smoothDamping; epsilon: Motion.epsilon } }
        }
    }

    NumberAnimation { id: pressAnim; target: face; property: "scale"; to: 0.92; duration: Motion.press; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut }
    SpringAnimation { id: releaseAnim; target: face; property: "scale"; to: 1; spring: Motion.releaseSpring; damping: Motion.releaseDamping; epsilon: Motion.epsilon }

    MouseArea {
        id: ma
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onPressed: function(m) {
            if (!Motion.reduced) {
                releaseAnim.stop()
                face.scale = face.scale + (0.92 - face.scale) * 0.4      // retour visible des la 1re image
                pressAnim.start()
            }
            if (b.glass) { const p = b.mapToItem(b.glass, m.x, m.y); b.glass.lightAt(p.x, p.y) }
        }
        onReleased: {
            if (!Motion.reduced) { pressAnim.stop(); face.scale = face.scale + (1 - face.scale) * 0.12; releaseAnim.start() }
            if (b.glass) b.glass.lightOff()
        }
        onCanceled: { pressAnim.stop(); releaseAnim.start(); if (b.glass) b.glass.lightOff() }
        onClicked: b.clicked()
    }
}
