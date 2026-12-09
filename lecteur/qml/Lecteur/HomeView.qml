import QtQuick

// Ecran d'accueil (maquette .home, spec 5.2) : « Videos », carte « Reprendre » avec la vraie image d'arret,
// « Recents » (nom, dossier, duree), « Ouvrir un fichier… ». Aligne a gauche, aucune carte, aucune grille.
Item {
    id: home
    signal openRequested()
    signal addFolderRequested()
    signal playRequested(string path, bool fromHero)
    signal revealRows()                   // entree en cascade des lignes (MOTION.md 3.15)
    property bool coverHero: false        // zoom en cours : l'image video recouvre la vignette
    readonly property alias heroThumb: heroThumb
    readonly property bool hasHero: library.resumeItem !== null && library.resumeItem !== undefined

    function clamp(a, v, b) { return Math.max(a, Math.min(v, b)) }
    function wheel(shelf, ev) {
        const dx = ev.pixelDelta.x || ev.angleDelta.x, dy = ev.pixelDelta.y || ev.angleDelta.y
        if (Math.abs(dx) > Math.abs(dy))
            shelf.contentX = clamp(0, shelf.contentX - dx, Math.max(0, shelf.contentWidth - shelf.width))
        else
            flick.contentY = clamp(0, flick.contentY - dy, Math.max(0, flick.contentHeight - flick.height))
        ev.accepted = true
    }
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
                    id: folderBtn
                    objectName: "folderBtn"
                    anchors.right: openBtn.left
                    anchors.rightMargin: 8
                    anchors.bottom: title.bottom
                    visible: !home.narrow
                    width: flab.implicitWidth + 32; height: 40
                    Rectangle {
                        anchors.fill: parent; radius: 20; color: Theme.ink
                        opacity: fma2.containsMouse ? 0.10 : 0.05
                        Behavior on opacity { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
                    }
                    Label { id: flab; anchors.centerIn: parent; text: "Ajouter un dossier…"; font.pixelSize: 14; weight: 600; color: Theme.dim }
                    MouseArea { id: fma2; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: home.addFolderRequested() }
                    PressScale { target: folderBtn; pressed: fma2.pressed; depth: 0.96 }
                    Accessible.role: Accessible.Button
                    Accessible.name: "Ajouter un dossier à la bibliothèque"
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
                visible: library.empty && !medialib.hasAny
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

            // Series (ref. Infuse / app Apple TV : rayon d'affiches qui defile de cote)
            Label {
                id: showsLabel
                visible: medialib.shows.length > 0; text: "Séries"; weight: 600; color: Theme.dim; height: 21 + 12; verticalAlignment: Text.AlignTop
                property real rise: 0
                transform: Translate { y: showsLabel.rise }
                Reveal { target: showsLabel; rank: home.hasHero ? 2 : 0; page: home }
            }
            ListView {
                id: showsShelf
                objectName: "showsShelf"
                visible: medialib.shows.length > 0
                x: -10
                width: parent.width + 20 + home.side - 10
                readonly property real posterW: home.narrow ? 132 : home.clamp(140, home.width * 0.12, 180)
                height: posterW * 1.5 + 20 + 50 + 14
                orientation: ListView.Horizontal
                spacing: 4
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                model: medialib.shows
                property real rise: 0
                transform: Translate { y: showsShelf.rise }
                // molette verticale : fait defiler la PAGE, pas le rayon (le rayon garde le geste horizontal)
                WheelHandler {
                    acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                    onWheel: function(ev) { home.wheel(showsShelf, ev) }
                }
                Reveal { target: showsShelf; rank: home.hasHero ? 3 : 1; page: home }
                delegate: Item {
                    id: sh
                    width: showsShelf.posterW + 20; height: showsShelf.height
                    Rectangle {
                        width: parent.width; height: parent.height - 20
                        radius: 16; color: Theme.ink
                        opacity: shma.pressed ? 0.10 : shma.containsMouse ? 0.06 : 0
                        Behavior on opacity { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
                    }
                    RoundImage {
                        x: 10; y: 10
                        width: showsShelf.posterW; height: showsShelf.posterW * 1.5
                        radius: 10
                        ring1A: 0.08; ring2A: 0
                        fill: "#1A1816"
                        source: modelData.poster
                    }
                    Column {
                        x: 10; y: 10 + showsShelf.posterW * 1.5 + 10
                        width: showsShelf.posterW
                        Label { width: parent.width; text: modelData.name; weight: 600; elide: Text.ElideRight }
                        Label { width: parent.width; font.pixelSize: 13; color: Theme.faint; tabular: true
                                text: modelData.seasons + (modelData.seasons > 1 ? " saisons" : " saison") }
                    }
                    MouseArea { id: shma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: home.openShow(modelData.key) }
                    Accessible.role: Accessible.Button
                    Accessible.name: modelData.name
                }
            }

            // Films
            Label {
                id: filmsLabel
                visible: medialib.films.length > 0; text: "Films"; weight: 600; color: Theme.dim; height: 21 + 12; verticalAlignment: Text.AlignTop
                property real rise: 0
                transform: Translate { y: filmsLabel.rise }
                Reveal { target: filmsLabel; rank: home.hasHero ? 4 : 2; page: home }
            }
            ListView {
                id: filmsShelf
                objectName: "filmsShelf"
                visible: medialib.films.length > 0
                x: -10
                width: parent.width + 20 + home.side - 10
                readonly property real thumbW: home.narrow ? 220 : home.clamp(240, home.width * 0.2, 300)
                height: thumbW * 9 / 16 + 20 + 50 + 14
                orientation: ListView.Horizontal
                spacing: 4
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                model: medialib.films
                property real rise: 0
                transform: Translate { y: filmsShelf.rise }
                // molette verticale : fait defiler la PAGE, pas le rayon (le rayon garde le geste horizontal)
                WheelHandler {
                    acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                    onWheel: function(ev) { home.wheel(filmsShelf, ev) }
                }
                Reveal { target: filmsShelf; rank: home.hasHero ? 5 : 3; page: home }
                delegate: Item {
                    width: filmsShelf.thumbW + 20; height: filmsShelf.height
                    Rectangle {
                        width: parent.width; height: parent.height - 20
                        radius: 16; color: Theme.ink
                        opacity: fma.pressed ? 0.10 : fma.containsMouse ? 0.06 : 0
                        Behavior on opacity { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
                    }
                    RoundImage {
                        id: fthumb
                        x: 10; y: 10
                        width: filmsShelf.thumbW; height: filmsShelf.thumbW * 9 / 16
                        radius: 10
                        ring1A: 0.08; ring2A: 0
                        fill: "#1A1816"
                        source: modelData.thumb
                        opacity: modelData.finished ? 0.55 : 1
                        Item {
                            visible: modelData.progress > 0
                            anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                            anchors.leftMargin: 12; anchors.rightMargin: 12; anchors.bottomMargin: 10
                            height: 3
                            Rectangle { anchors.fill: parent; radius: 1.5; color: "#4DFFFFFF" }
                            Rectangle { width: parent.width * modelData.progress; height: 3; radius: 1.5; color: Theme.ink }
                        }
                    }
                    Column {
                        x: 10; y: 10 + fthumb.height + 10
                        width: filmsShelf.thumbW
                        Label { width: parent.width; text: modelData.title; weight: 600; elide: Text.ElideRight }
                        Label { width: parent.width; font.pixelSize: 13; color: Theme.faint; tabular: true
                                text: (modelData.year ? modelData.year : "") + (modelData.duration > 0 ? (modelData.year ? " · " : "") + home.fmt(modelData.duration) : "") }
                    }
                    MouseArea { id: fma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: home.playRequested(modelData.path, false) }
                    Accessible.role: Accessible.Button
                    Accessible.name: modelData.title
                }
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

    // fiche d'une serie, posee par-dessus l'accueil : elle reste ouverte quand on revient du lecteur
    property bool showOpen: false
    function openShow(k) {
        series.load(k)
        showOpen = true
        seriesIn.restart()
    }
    function closeShow() {
        if (!showOpen) return false
        showOpen = false
        seriesOut.restart()
        return true
    }
    SeriesView {
        id: series
        objectName: "series"
        width: parent.width; height: parent.height
        visible: false
        opacity: 0
        onBackRequested: home.closeShow()
        onPlayRequested: function(path) { home.playRequested(path, false) }
    }
    // entree : glisse de 24 px depuis la droite en apparaissant (pousser une page, NavigationStack) ;
    // sortie : l'inverse, plus courte
    ParallelAnimation {
        id: seriesIn
        PropertyAction { target: series; property: "visible"; value: true }
        NumberAnimation { target: series; property: "opacity"; from: 0; to: 1; duration: Motion.reduced ? Motion.reducedFade : Motion.mid
                          easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut }
        NumberAnimation { target: series; property: "x"; from: Motion.reduced ? 0 : 24; to: 0; duration: Motion.reduced ? 0 : Motion.slow
                          easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut }
    }
    SequentialAnimation {
        id: seriesOut
        ParallelAnimation {
            NumberAnimation { target: series; property: "opacity"; to: 0; duration: Motion.reduced ? Motion.reducedFade : Motion.fast
                              easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut }
            NumberAnimation { target: series; property: "x"; to: Motion.reduced ? 0 : 16; duration: Motion.reduced ? 0 : Motion.fast
                              easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut }
        }
        PropertyAction { target: series; property: "visible"; value: false }
    }
}
