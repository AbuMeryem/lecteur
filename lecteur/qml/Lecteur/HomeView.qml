import QtQuick

// Ecran d'accueil (maquette .home, spec 5.2) : « Videos », carte « Reprendre » avec la vraie image d'arret,
// « Recents » (nom, dossier, duree), « Ouvrir un fichier… ». Aligne a gauche, aucune carte, aucune grille.
Item {
    id: home
    signal openRequested()
    signal playRequested(string path, bool fromHero)
    signal revealRows()                   // entree en cascade des lignes (MOTION.md 3.15)
    property bool coverHero: false        // zoom en cours : l'image video recouvre la vignette
    readonly property alias heroThumb: heroThumb
    readonly property bool hasHero: library.resumeItem !== null && library.resumeItem !== undefined

    function clamp(a, v, b) { return Math.max(a, Math.min(v, b)) }
    function fmt(ms) {
        let s = Math.max(0, Math.floor((ms || 0) / 1000))
        const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60
        const xs = (x < 10 ? "0" : "") + x
        return h ? h + ":" + (m < 10 ? "0" : "") + m + ":" + xs : m + ":" + xs
    }
    readonly property real side: Math.max(width * 0.05, 20)
    readonly property real topPad: Math.max(56, clamp(28, width * 0.05, 64))
    readonly property real contentW: Math.min(width, 1180) - 2 * side
    readonly property bool narrow: width < 640

    Rectangle { anchors.fill: parent; color: Theme.home }

    // bande du haut : deplacer la fenetre, double-clic = agrandir
    MouseArea {
        anchors.left: parent.left; anchors.right: parent.right
        height: home.topPad
        property point p0
        onPressed: function(m) { p0 = Qt.point(m.x, m.y) }
        onPositionChanged: function(m) { if (pressed && (Math.abs(m.x - p0.x) > 4 || Math.abs(m.y - p0.y) > 4)) fenetre.startMove() }
        onDoubleClicked: fenetre.toggleMaximize()
    }

    Flickable {
        id: flick
        anchors.fill: parent
        contentWidth: width
        contentHeight: col.y + col.height + 48
        boundsBehavior: Flickable.StopAtBounds
        clip: true

        Column {
            id: col
            x: home.side
            y: home.topPad
            width: home.contentW

            // en-tete
            Item {
                width: parent.width
                height: title.height + home.clamp(28, home.width * 0.04, 44)
                Text {
                    id: title
                    text: "Vidéos"
                    color: Theme.ink
                    font.family: Theme.family
                    readonly property int px: Math.round(home.clamp(32, home.width * 0.044, 44))
                    font.pixelSize: px
                    font.weight: 650
                    font.variableAxes: ({ "wght": 650, "wdth": 92 })
                    font.letterSpacing: -0.025 * px
                    lineHeight: 1.05
                }
                Item {
                    id: openBtn
                    objectName: "openBtn"
                    anchors.right: parent.right
                    anchors.bottom: title.bottom
                    width: olab.implicitWidth + 32; height: 40
                    Rectangle {
                        anchors.fill: parent; radius: 20; color: Theme.ink
                        opacity: oma.containsMouse ? 0.16 : 0.10
                        Behavior on opacity { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
                    }
                    Label { id: olab; anchors.centerIn: parent; text: "Ouvrir un fichier…"; font.pixelSize: 14; weight: 600 }
                    MouseArea { id: oma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: home.openRequested() }
                    PressScale { target: openBtn; pressed: oma.pressed; depth: 0.96 }
                    Accessible.role: Accessible.Button
                    Accessible.name: "Ouvrir un fichier (Ctrl+O)"
                }
            }

            // etat vide : la vraie liste est vide, on le dit simplement
            Column {
                id: emptyCol
                visible: library.empty
                width: Math.min(parent.width, 560)
                spacing: 10
                property real rise: 0
                transform: Translate { y: emptyCol.rise }
                Reveal { target: emptyCol; rank: 0; page: home }
                Label { text: "Aucune vidéo pour l’instant"; font.pixelSize: 22; weight: 600 }
                Text {
                    width: parent.width
                    text: "Ouvrez un fichier ou glissez-le dans cette fenêtre. Les vidéos que vous regardez apparaîtront ici, avec l’endroit où vous vous êtes arrêté."
                    wrapMode: Text.WordWrap
                    color: Theme.dim
                    font.family: Theme.family
                    font.pixelSize: 15
                    lineHeight: 1.35
                }
            }

            // Reprendre
            Label {
                id: heroLabel
                visible: home.hasHero; text: "Reprendre"; weight: 600; color: Theme.dim; height: 21 + 12; verticalAlignment: Text.AlignTop
                property real rise: 0
                transform: Translate { y: heroLabel.rise }
                Reveal { target: heroLabel; rank: 0; page: home }
            }
            Item {
                id: hero
                objectName: "hero"
                visible: home.hasHero
                readonly property var it: library.resumeItem
                readonly property real gap: home.clamp(14, home.width * 0.022, 24)
                readonly property real thumbW: home.narrow ? parent.width : (parent.width - gap) * 1.35 / 2.35
                x: -10
                width: parent.width + 20
                property real rise: 0
                transform: Translate { y: hero.rise }
                Reveal { target: hero; rank: 1; page: home }
                PressScale { target: hero; pressed: hma.pressed; depth: 0.985 }
                height: (home.narrow ? thumbW * 9 / 16 + gap + heroText.height : Math.max(thumbW * 9 / 16, heroText.height)) + 20 + 40
                Rectangle {
                    width: parent.width; height: parent.height - 40
                    radius: 20; color: Theme.ink
                    opacity: hma.containsMouse && !home.coverHero ? 0.06 : 0
                    Behavior on opacity { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
                }
                RoundImage {
                    id: heroThumb
                    objectName: "heroThumb"
                    x: 10; y: 10 + (home.narrow ? 0 : Math.max(0, (heroText.height - height) / 2))
                    width: hero.thumbW; height: hero.thumbW * 9 / 16
                    radius: 12
                    ring1A: 0.08; ring2A: 0
                    source: hero.it ? hero.it.thumb : ""
                    Item {
                        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                        anchors.leftMargin: 14; anchors.rightMargin: 14; anchors.bottomMargin: 12
                        height: 4
                        opacity: home.coverHero ? 0 : 1
                        Behavior on opacity { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
                        Rectangle { anchors.fill: parent; radius: 2; color: "#4DFFFFFF" }
                        Item {
                            width: parent.width * (hero.it ? hero.it.progress : 0); height: 4; clip: true
                            Rectangle { width: heroThumb.width - 28; height: 4; radius: 2; color: Theme.ink }
                        }
                    }
                }
                Column {
                    id: heroText
                    x: home.narrow ? 10 : 10 + hero.thumbW + hero.gap
                    y: home.narrow ? 10 + heroThumb.height + hero.gap : 10 + Math.max(0, (heroThumb.height - height) / 2)
                    width: home.narrow ? hero.thumbW : parent.width - 20 - hero.thumbW - hero.gap
                    Text {
                        width: parent.width
                        text: hero.it ? hero.it.name : ""
                        color: Theme.ink
                        font.family: Theme.family
                        readonly property int px: Math.round(home.clamp(22, home.width * 0.03, 34))
                        font.pixelSize: px
                        font.weight: 650
                        font.letterSpacing: -0.015 * px
                        lineHeight: 1.15
                        wrapMode: Text.Wrap
                        maximumLineCount: 2
                        elide: Text.ElideRight
                    }
                    Item { width: 1; height: 6 }
                    Label {
                        width: parent.width
                        text: hero.it ? home.fmt(hero.it.remaining) + " restantes · " + hero.it.folder : ""
                        tabular: true
                        color: Theme.dim
                    }
                    Item { width: 1; height: 14 }
                    Item {
                        width: rlab.implicitWidth + 28; height: 34
                        Rectangle { anchors.fill: parent; radius: 17; color: Theme.ink }
                        Label { id: rlab; anchors.centerIn: parent; text: "Reprendre"; font.pixelSize: 14; weight: 600; color: Theme.inkText }
                    }
                }
                MouseArea {
                    id: hma
                    width: parent.width; height: parent.height - 40
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: if (hero.it) home.playRequested(hero.it.path, true)
                }
                Accessible.role: Accessible.Button
                Accessible.name: hero.it ? "Reprendre " + hero.it.name : ""
            }

            // Recents
            Label {
                id: recLabel
                visible: library.recents.length > 0; text: "Récents"; weight: 600; color: Theme.dim; height: 21 + 12; verticalAlignment: Text.AlignTop
                property real rise: 0
                transform: Translate { y: recLabel.rise }
                Reveal { target: recLabel; rank: home.hasHero ? 2 : 0; page: home }
            }
            Column {
                x: -12
                width: parent.width + 24
                Repeater {
                    model: library.recents
                    Item {
                        id: rowItem
                        width: parent.width
                        height: Math.max(48, rcol.implicitHeight + 16)
                        property real rise: 0
                        transform: Translate { y: rowItem.rise }
                        Reveal { target: rowItem; rank: index + (home.hasHero ? 3 : 1); page: home }
                        Rectangle {
                            anchors.fill: parent; radius: 12; color: Theme.ink
                            // appui : la ligne s'allume net (selection des listes macOS), sans echelle
                            opacity: rowMa.pressed ? 0.10 : rowMa.containsMouse ? 0.06 : 0
                            Behavior on opacity { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
                        }
                        Column {
                            id: rcol
                            x: 12
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width - 24 - dur.implicitWidth - 16
                            Label { width: parent.width; text: modelData.name; weight: 500; elide: Text.ElideMiddle }
                            Label { width: parent.width; text: modelData.folder; font.pixelSize: 13; color: Theme.faint }
                        }
                        Label {
                            id: dur
                            anchors.right: parent.right; anchors.rightMargin: 12
                            anchors.verticalCenter: parent.verticalCenter
                            text: modelData.duration > 0 ? home.fmt(modelData.duration) : ""
                            tabular: true
                            font.pixelSize: 14
                            color: Theme.dim
                        }
                        MouseArea {
                            id: rowMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: home.playRequested(modelData.path, false)
                        }
                        Accessible.role: Accessible.Button
                        Accessible.name: modelData.name
                    }
                }
            }
        }
    }

    WindowButtons { anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 8 }
}
