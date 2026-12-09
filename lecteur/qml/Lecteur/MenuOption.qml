import QtQuick

// Ligne de menu (maquette .opt) : coche a gauche, libelle, detail technique en gris a droite.
// S'allume au survol sans transition (comme les menus macOS, MOTION.md 3.4).
Item {
    id: o
    property string label
    property string detail
    property bool checked: false
    property bool checkable: true
    signal clicked()
    width: parent ? parent.width : 236
    height: 38
    implicitWidth: 6 + 24 + 4 + lab.implicitWidth + (det.text ? 16 + det.implicitWidth : 0) + 10
    Accessible.role: Accessible.RadioButton
    Accessible.name: label
    Accessible.checked: checked

    Rectangle {
        anchors.fill: parent
        radius: 12
        color: "white"
        opacity: ma.containsMouse ? 0.10 : 0
    }
    Icon {
        x: 6 + (24 - 16) / 2
        anchors.verticalCenter: parent.verticalCenter
        width: 16; height: 16
        name: "check"
        visible: o.checked
    }
    Label {
        id: lab
        x: 6 + 24 + 4
        anchors.verticalCenter: parent.verticalCenter
        width: o.width - x - 10 - (det.text ? det.implicitWidth + 12 : 0)
        text: o.label
        font.pixelSize: 14
        weight: 500
    }
    Label {
        id: det
        anchors.right: parent.right
        anchors.rightMargin: 10
        anchors.verticalCenter: parent.verticalCenter
        text: o.detail
        font.pixelSize: 13
        color: Theme.faint
    }
    MouseArea {
        id: ma
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: o.clicked()
    }
}
