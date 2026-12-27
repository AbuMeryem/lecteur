import QtQuick
import QtQuick.Effects

// Ecran d'accueil (direction validee le 11/12/2026 : « l'accueil de l'app TV d'Apple, pose sur la laque noire
// du logo »). Vitrine plein cadre « A suivre » / « Reprendre » (ref. app TV tvOS 26, billboard Netflix), puis
// les rangees « Reprendre », « Series », « Films » et les autres fichiers. Le verre ne sert qu'aux commandes
// (regle Apple : « Don't use Liquid Glass in the content layer ») ; geste signature : l'arete qui s'allume (Tile).
Item {
    id: home
    signal openRequested()
    signal addFolderRequested()
    signal playRequested(string path, bool fromHero)
    signal revealRows()                   // entree en cascade des lignes (MOTION.md 3.15)
    property bool coverHero: false        // zoom en cours : l'image video recouvre la vignette
    readonly property alias heroThumb: heroThumb
    property string tab: "home"           // home | series | films
    property Item tHome
    property Item tSeries
    property Item tFilms

    readonly property var up: medialib.upNext
    readonly property bool heroOn: !!up && tab === "home"

    function clamp(a, v, b) { return Math.max(a, Math.min(v, b)) }
    function wheel(shelf, ev) {
        const dx = ev.pixelDelta.x || ev.angleDelta.x, dy = ev.pixelDelta.y || ev.angleDelta.y
        if (Math.abs(dx) > Math.abs(dy))
            shelf.contentX = clamp(-shelf.leftMargin, shelf.contentX - dx, Math.max(-shelf.leftMargin, shelf.contentWidth + shelf.rightMargin - shelf.width))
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
    function dur(ms) {                     // « 43 min », « 1 h 42 »
        const m = Math.round((ms || 0) / 60000)
        return !m ? "" : m < 60 ? m + " min" : Math.floor(m / 60) + " h " + (m % 60 < 10 ? "0" : "") + m % 60
    }
    function remain(ms) {                    // « 8 min restantes », « 2 h 06 restantes »
        const m = Math.max(1, Math.round((ms || 0) / 60000))
        return m < 60 ? m + (m > 1 ? " min restantes" : " min restante") : dur(ms) + " restantes"
    }
    function pick(t) {
        if (tab === t) return
        tab = t
        flick.contentY = 0
        revealRows()
    }

    // grille : marge, gouttiere, tailles des vignettes (1440 px : 64 / 28 / 302 / 220)
    readonly property bool narrow: width < 720
    readonly property real side: Math.round(clamp(20, width * 0.044, 72))
    readonly property real gap: Math.round(clamp(14, width * 0.0195, 32))
    readonly property real contentW: width - 2 * side
    readonly property real cardW: Math.round(clamp(220, width * 0.21, 360))
    readonly property real posterW: Math.round(clamp(130, width * 0.153, 250))
    readonly property real headH: 88
    readonly property real heroH: Math.round(clamp(440, Math.min(height * 0.74, width * 0.47), 780))
    readonly property real secGap: Math.round(clamp(36, width * 0.036, 56))

    // fond : la houle d'ALMYS aux couleurs du logo (12/12) ; a l'arret pendant la lecture
    Houle { anchors.fill: parent; running: home.visible && home.opacity > 0 }

    Flickable {
        id: flick
        anchors.fill: parent
        contentWidth: width
        contentHeight: page.y + page.height + 72
        boundsBehavior: Flickable.StopAtBounds
        clip: true

        // ---------------- vitrine ----------------
        Item {
            id: heroBack
            width: home.width
            height: home.heroH
            visible: home.heroOn
            Image {
                id: heroThumb
                objectName: "heroThumb"
                x: home.narrow ? 0 : parent.width * 0.18
                width: home.heroOn ? parent.width - x : 0
                height: parent.height
                source: home.up ? home.up.image : ""
                fillMode: Image.PreserveAspectCrop
                sourceSize.width: Math.round(width * Screen.devicePixelRatio)
                asynchronous: false            // retour du lecteur : l'image doit etre la quand le zoom s'y pose
                cache: true
                smooth: true
                opacity: status === Image.Ready ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: Motion.slow; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
            }
            // fondus (maquette accueil2, 12/12) : a gauche, la houle passe au noir laque avant la photo, qui reste
            // entiere ; en bas, la photo se fond dans la laque puis la houle revient sous la vitrine. Pas de voile
            // en haut : les commandes sont en verre, elles se lisent seules.
            Item {
                anchors.fill: parent
                opacity: home.coverHero ? 0 : 1
                Behavior on opacity { NumberAnimation { duration: Motion.slow; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
                Rectangle {
                    anchors.fill: parent
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: home.narrow ? Theme.home : "#00080706" }
                        GradientStop { position: home.narrow ? 0 : 0.16; color: Theme.home }
                        GradientStop { position: home.narrow ? 0.05 : 0.24; color: Theme.home }
                        GradientStop { position: home.narrow ? 0.3 : 0.38; color: "#D9080706" }
                        GradientStop { position: home.narrow ? 0.7 : 0.64; color: "#33080706" }
                        GradientStop { position: 1; color: "#00080706" }
                    }
                }
                // bas de la photo puis retour de la houle, avec un bord gauche fondu (pas de marche)
                Item {
                    anchors.left: parent.left; anchors.right: parent.right
                    y: Math.round(parent.height * 0.5)
                    height: parent.height - y + 260
                    layer.enabled: true
                    layer.effect: MultiEffect {
                        maskEnabled: true
                        maskSource: bottomMask
                        maskThresholdMin: 0.0
                        maskSpreadAtMin: 1.0
                    }
                    Column {
                        anchors.fill: parent
                        Rectangle {
                            width: parent.width; height: parent.height - 260
                            gradient: Gradient {
                                GradientStop { position: 0; color: "#00080706" }
                                GradientStop { position: 0.55; color: "#CC080706" }
                                GradientStop { position: 1; color: Theme.home }
                            }
                        }
                        Rectangle {
                            width: parent.width; height: 260
                            gradient: Gradient {
                                GradientStop { position: 0; color: Theme.home }
                                GradientStop { position: 1; color: "#00080706" }
                            }
                        }
                    }
                }
                Rectangle {
                    id: bottomMask
                    visible: false
                    layer.enabled: true
                    width: parent.width; height: 8
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: home.narrow ? "#FFFFFFFF" : "#00FFFFFF" }
                        GradientStop { position: 0.22; color: "#FFFFFFFF" }
                    }
                }
            }
            MouseArea {
                id: heroMa
                objectName: "hero"
                anchors.fill: heroThumb
                cursorShape: Qt.PointingHandCursor
                onClicked: if (home.up) home.playRequested(home.up.path, home.up.kind === "resume")
            }
        }

        // ---------------- barre du haut ----------------
        Item {
            id: header
            width: home.width
            height: home.headH
            // deplacer la fenetre, double-clic = agrandir
            MouseArea {
                anchors.fill: parent
                property point p0
                preventStealing: true          // la liste ne prend pas le geste
                property bool moved: false      // un seul depart par geste
                onPressed: function(m) { p0 = Qt.point(m.x, m.y); moved = false }
                onPositionChanged: function(m) { if (pressed && !moved && (Math.abs(m.x - p0.x) > 4 || Math.abs(m.y - p0.y) > 4)) { moved = true; fenetre.startMove() } }
                onDoubleClicked: fenetre.toggleMaximize()
            }
            Row {
                id: brand
                x: home.side
                anchors.verticalCenter: parent.verticalCenter
                spacing: 12
                Image {
                    source: Qt.resolvedUrl("../../assets/lecteur.png")
                    width: 34; height: 34
                    sourceSize: Qt.size(68, 68)
                    smooth: true; mipmap: true
                    anchors.verticalCenter: parent.verticalCenter
                }
                HLabel {
                    text: "WatchTheHeck"
                    font.pixelSize: 17; weight: 600
                    font.letterSpacing: -0.17
                    anchors.verticalCenter: parent.verticalCenter
                    visible: !home.narrow
                }
            }
            // onglets : Accueil / Series / Films, la pastille blanche glisse sous le choix
            Glass {
                id: tabs
                objectName: "tabs"
                // centres dans la fenetre ; si la place manque, ils suivent le nom ; sinon ils s'effacent
                x: Math.max(Math.round(home.width / 2 - width / 2), brand.x + brand.width + 32)
                visible: medialib.hasAny && x + width + 24 <= actions.x
                backdrop: heroBack
                anchors.verticalCenter: parent.verticalCenter
                width: tabRow.width + 8; height: 44
                radius: 22
                Rectangle {
                    id: pill
                    y: 4; height: 36; radius: 18
                    color: Theme.ink
                    opacity: 0.94
                    readonly property Item cur: home.tab === "series" ? home.tSeries : home.tab === "films" ? home.tFilms : home.tHome
                    x: 4 + (cur ? cur.x : 0); width: cur ? cur.width : 0
                    Behavior on x { enabled: !Motion.reduced; SpringAnimation { spring: Motion.smoothSpring; damping: Motion.smoothDamping; epsilon: Motion.epsilon } }
                    Behavior on width { enabled: !Motion.reduced; SpringAnimation { spring: Motion.smoothSpring; damping: Motion.smoothDamping; epsilon: Motion.epsilon } }
                }
                Row {
                    id: tabRow
                    x: 4; y: 4
                    Repeater {
                        model: [["home", "Accueil"], ["series", "Séries"], ["films", "Films"]]
                        delegate: Item {
                            id: tb
                            width: tl.implicitWidth + 32; height: 36
                            readonly property bool on: home.tab === modelData[0]
                            Component.onCompleted: { if (index === 0) home.tHome = tb; else if (index === 1) home.tSeries = tb; else home.tFilms = tb }
                            HLabel {
                                id: tl
                                anchors.centerIn: parent
                                text: modelData[1]; weight: 600
                                color: tb.on ? Theme.inkText : Theme.ink
                                Behavior on color { ColorAnimation { duration: Motion.fast } }
                            }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: home.pick(modelData[0]) }
                            Accessible.role: Accessible.PageTab
                            Accessible.name: modelData[1]
                        }
                    }
                }
            }
            Row {
                id: actions
                anchors.verticalCenter: parent.verticalCenter
                x: (wb.visible ? wb.x - 16 : home.width - home.side) - width
                spacing: 10
                Glass {
                    id: folderBtn
                    objectName: "folderBtn"
                    visible: !home.narrow
                    backdrop: heroBack
                    width: flab.implicitWidth + 36; height: 44
                    radius: 22
                    HLabel { id: flab; anchors.centerIn: parent; text: "Ajouter un dossier"; weight: 600 }
                    MouseArea { id: fma2; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: home.addFolderRequested() }
                    PressScale { target: folderBtn; pressed: fma2.pressed; depth: 0.96 }
                    Accessible.role: Accessible.Button
                    Accessible.name: "Ajouter un dossier à la bibliothèque"
                }
                Glass {
                    id: openBtn
                    objectName: "openBtn"
                    backdrop: heroBack
                    width: olab.implicitWidth + 36; height: 44
                    radius: 22
                    HLabel { id: olab; anchors.centerIn: parent; text: "Ouvrir un fichier"; weight: 600 }
                    MouseArea { id: oma; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: home.openRequested() }
                    PressScale { target: openBtn; pressed: oma.pressed; depth: 0.96 }
                    Accessible.role: Accessible.Button
                    Accessible.name: "Ouvrir un fichier (Ctrl+O)"
                }
            }
        }

        // texte de la vitrine : le fondu du zoom (coverHero) et l'entree en cascade (Reveal) sur deux objets
        // distincts, sinon l'un ecrase l'opacite de l'autre et le texte restait invisible
        Item {
          id: heroFade
          width: home.width; height: home.heroH
          visible: home.heroOn
          opacity: home.coverHero ? 0 : 1
          Behavior on opacity { NumberAnimation { duration: Motion.slow; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
          Column {
            id: heroText
            x: home.side
            width: home.narrow ? home.contentW : Math.min(600, home.width * 0.42)
            y: home.heroH - Math.round(home.clamp(40, home.heroH * 0.11, 84)) - height
            spacing: 14
            property real rise: 0
            transform: Translate { y: heroText.rise }
            Reveal { target: heroText; rank: 0; page: home }

            HLabel {
                text: home.up && home.up.kind === "resume" ? "Reprendre" : "À suivre"
                weight: 600; color: Theme.dim
            }
            Image {
                id: heroLogo
                readonly property bool on: status === Image.Ready
                source: home.up && home.up.logo ? home.up.logo : ""
                visible: on
                width: Math.min(parent.width * 0.86, Math.round(home.clamp(300, home.width * 0.30, 520)))
                height: on ? Math.min(Math.round(home.clamp(110, home.width * 0.10, 170)),
                                      width * implicitHeight / Math.max(1, implicitWidth)) : 0
                fillMode: Image.PreserveAspectFit
                horizontalAlignment: Image.AlignLeft
                verticalAlignment: Image.AlignBottom
                smooth: true; mipmap: true; asynchronous: true; cache: true
                Accessible.name: home.up ? home.up.title : ""
            }
            Text {
                id: heroTitle
                visible: !heroLogo.on
                width: parent.width
                text: home.up ? home.up.title : ""
                color: Theme.ink
                font.family: Theme.homeFamily
                readonly property int px: Math.round(home.clamp(44, home.width * 0.058, 100))
                font.pixelSize: px
                font.weight: 800
                font.variableAxes: ({ "wght": 800, "wdth": 75, "opsz": 0 })
                font.letterSpacing: -0.02 * px
                lineHeight: 0.92
                wrapMode: Text.Wrap
                maximumLineCount: 2
                elide: Text.ElideRight
            }
            HLabel {
                width: parent.width
                text: home.up ? home.up.meta : ""
                font.pixelSize: 16; weight: 600; tabular: true
                visible: text !== ""
            }
            Row {
                visible: !!home.up && home.up.kind === "resume" && home.up.progress > 0
                spacing: 12
                Item {
                    width: 180; height: 4
                    anchors.verticalCenter: parent.verticalCenter
                    Rectangle { anchors.fill: parent; radius: 2; color: "#38F7F5F3" }
                    Rectangle { width: parent.width * (home.up ? home.up.progress : 0); height: 4; radius: 2; color: Theme.ink }
                }
                HLabel { text: home.up ? home.remain(home.up.remaining) : ""; font.pixelSize: 14; weight: 600; color: Theme.dim; tabular: true }
            }
            Text {
                width: Math.min(parent.width, 540)
                visible: !!home.up && home.up.summary !== "" && !home.narrow
                text: home.up ? home.up.summary : ""
                color: "#B8F7F5F3"
                font.family: Theme.homeFamily
                font.variableAxes: ({ "wght": 400, "wdth": 100, "opsz": 0 })
                font.pixelSize: 16
                lineHeight: 1.4
                wrapMode: Text.WordWrap
                maximumLineCount: 3
                elide: Text.ElideRight
            }
            Item { width: 1; height: 2 }
            Row {
                spacing: 12
                Item {
                    id: playBtn
                    objectName: "heroPlay"
                    width: playRow.implicitWidth + 50; height: 52
                    property real hov: pma.containsMouse && !Motion.reduced ? 1 : 0
                    Behavior on hov { NumberAnimation { duration: playBtn.hov > 0.5 ? 350 : 300; easing.type: Easing.BezierSpline; easing.bezierCurve: [0.2, 0.9, 0.25, 1.12, 1, 1] } }
                    RectangularShadow { anchors.fill: parent; radius: 26; offset.y: 10; blur: 24; spread: -8; color: "#000000"; opacity: 0.7 * playBtn.hov; visible: opacity > 0.01 }
                    Rectangle { anchors.centerIn: parent; width: parent.width + 8; height: parent.height + 8; radius: 30; color: "transparent"; border.width: 4; border.color: "#1FF7F5F3"; opacity: playBtn.hov }
                    Rectangle { anchors.fill: parent; radius: 26; color: pma.containsMouse ? "#FFFFFF" : Theme.ink; Behavior on color { ColorAnimation { duration: 200 } } }
                    transform: Scale { origin.x: playBtn.width / 2; origin.y: playBtn.height / 2; xScale: 1 + 0.04 * playBtn.hov; yScale: xScale }
                    Row {
                        id: playRow
                        anchors.centerIn: parent
                        anchors.horizontalCenterOffset: -2
                        spacing: 10
                        Icon { name: "play-dark"; width: 18; height: 18; anchors.verticalCenter: parent.verticalCenter; transform: Translate { x: 2 * playBtn.hov } }
                        HLabel { text: home.up && home.up.kind === "resume" ? "Reprendre" : "Lecture"; font.pixelSize: 17; weight: 650; color: Theme.inkText }
                    }
                    MouseArea { id: pma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: if (home.up) home.playRequested(home.up.path, home.up.kind === "resume") }
                    PressScale { target: playBtn; pressed: pma.pressed; depth: 0.96 }
                    Accessible.role: Accessible.Button
                    Accessible.name: home.up ? (home.up.kind === "resume" ? "Reprendre " : "Lire ") + home.up.title : ""
                }
                Glass {
                    id: allEps
                    visible: !!home.up && home.up.show !== ""
                    backdrop: heroBack
                    width: alab.implicitWidth + 48; height: 52
                    radius: 26
                    HLabel { id: alab; anchors.centerIn: parent; text: "Tous les épisodes"; font.pixelSize: 17; weight: 600 }
                    MouseArea { id: ama; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: home.openShow(home.up.show) }
                    PressScale { target: allEps; pressed: ama.pressed; depth: 0.96 }
                    Accessible.role: Accessible.Button
                    Accessible.name: "Tous les épisodes"
                }
            }
          }
        }

        // ---------------- contenu ----------------
        Column {
            id: page
            x: home.side
            y: home.heroOn ? home.heroH + 8 : home.headH + 24
            width: home.contentW
            spacing: home.secGap

            // etat vide : la vraie liste est vide, on le dit simplement
            Column {
                id: emptyCol
                visible: library.empty && !medialib.hasAny
                width: Math.min(parent.width, 560)
                spacing: 10
                property real rise: 0
                transform: Translate { y: emptyCol.rise }
                Reveal { target: emptyCol; rank: 0; page: home }
                Text {
                    text: "Vidéos"
                    color: Theme.ink
                    font.family: Theme.homeFamily
                    readonly property int px: Math.round(home.clamp(40, home.width * 0.053, 76))
                    font.pixelSize: px
                    font.weight: 800
                    font.variableAxes: ({ "wght": 800, "wdth": 75, "opsz": 0 })
                    font.letterSpacing: -0.02 * px
                    bottomPadding: 12
                }
                HLabel { text: "Aucune vidéo pour l’instant"; font.pixelSize: 22; weight: 600 }
                Text {
                    width: parent.width
                    text: "Ajoutez votre dossier de vidéos, ouvrez un fichier ou glissez-le dans cette fenêtre. Ce que vous regardez apparaîtra ici, avec l’endroit où vous vous êtes arrêté."
                    wrapMode: Text.WordWrap
                    color: Theme.dim
                    font.family: Theme.homeFamily
                    font.variableAxes: ({ "wght": 400, "wdth": 100, "opsz": 0 })
                    font.pixelSize: 16
                    lineHeight: 1.4
                }
            }

            // titre des pages Series / Films
            Text {
                id: pageTitle
                visible: home.tab !== "home"
                text: home.tab === "series" ? "Séries" : "Films"
                color: Theme.ink
                font.family: Theme.homeFamily
                readonly property int px: Math.round(home.clamp(40, home.width * 0.045, 72))
                font.pixelSize: px
                font.weight: 800
                font.variableAxes: ({ "wght": 800, "wdth": 75, "opsz": 0 })
                font.letterSpacing: -0.02 * px
                property real rise: 0
                transform: Translate { y: pageTitle.rise }
                Reveal { target: pageTitle; rank: 0; page: home }
            }

            // Reprendre
            Column {
                id: resumeSec
                visible: home.tab === "home" && medialib.inProgress.length > 0
                width: parent.width
                spacing: 18
                property real rise: 0
                transform: Translate { y: resumeSec.rise }
                Reveal { target: resumeSec; rank: 1; page: home }
                HLabel { text: "Reprendre"; font.pixelSize: 22; weight: 650; font.letterSpacing: -0.22 }
                ListView {
                    id: resumeShelf
                    objectName: "resumeShelf"
                    x: -leftMargin
                    width: parent.width + leftMargin + home.side
                    leftMargin: 24; rightMargin: home.side
                    height: home.cardW * 9 / 16 + 44
                    topMargin: 12
                    orientation: ListView.Horizontal
                    spacing: home.gap
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    model: medialib.inProgress
                    WheelHandler { acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad; onWheel: function(ev) { home.wheel(resumeShelf, ev) } }
                    delegate: Tile {
                        y: 12
                        width: home.cardW; height: home.cardW * 9 / 16
                        source: modelData.thumb
                        accessibleName: "Reprendre " + modelData.title
                        playCue: true
                        onClicked: home.playRequested(modelData.path, false)
                        Rectangle {
                            anchors.fill: parent
                            radius: 14
                            gradient: Gradient {
                                GradientStop { position: 0.4; color: "#00080706" }
                                GradientStop { position: 1; color: "#E0080706" }
                            }
                        }
                        Column {
                            anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                            anchors.margins: 16; anchors.bottomMargin: 14
                            spacing: 6
                            TitleLogo { width: parent.width; title: modelData.title; logo: modelData.logo || ""; logoH: 30 }
                            HLabel {
                                width: parent.width
                                text: (modelData.sub ? modelData.sub + ", " : "") + home.remain(modelData.remaining)
                                font.pixelSize: 14; weight: 600; color: "#BFF7F5F3"; tabular: true
                                bottomPadding: 8
                            }
                            Item {
                                width: parent.width; height: 4
                                Rectangle { anchors.fill: parent; radius: 2; color: "#38F7F5F3" }
                                Rectangle { width: Math.max(4, parent.width * modelData.progress); height: 4; radius: 2; color: Theme.ink }
                            }
                        }
                    }
                }
            }

            // Series et Films : cote a cote quand tout tient sur une ligne, sinon l'un sous l'autre
            Flow {
                id: shelves
                visible: home.tab === "home" && medialib.hasAny
                width: parent.width
                spacing: home.gap
                readonly property real showsNat: medialib.shows.length * (home.posterW + home.gap) - home.gap
                readonly property real filmsNat: medialib.films.length * (home.cardW + home.gap) - home.gap
                readonly property bool together: showsNat + filmsNat + 2 * home.gap <= width
                property real rise: 0
                transform: Translate { y: shelves.rise }
                Reveal { target: shelves; rank: 2; page: home }

                Column {
                    visible: medialib.shows.length > 0
                    width: shelves.together ? shelves.showsNat + home.gap : shelves.width
                    spacing: 18
                    bottomPadding: shelves.together ? 0 : home.secGap - home.gap
                    HLabel { text: "Séries"; font.pixelSize: 22; weight: 650; font.letterSpacing: -0.22 }
                    ListView {
                        id: showsShelf
                        objectName: "showsShelf"
                        x: -leftMargin
                        width: parent.width + leftMargin + (shelves.together ? 0 : home.side)
                        leftMargin: 24; rightMargin: shelves.together ? 0 : home.side
                        topMargin: 12
                        height: home.posterW * 1.5 + 12 + 70
                        orientation: ListView.Horizontal
                        spacing: home.gap
                        clip: true
                        interactive: !shelves.together
                        boundsBehavior: Flickable.StopAtBounds
                        model: medialib.shows
                        WheelHandler { acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad; onWheel: function(ev) { home.wheel(showsShelf, ev) } }
                        delegate: Column {
                            y: 12
                            width: home.posterW
                            spacing: 12
                            Tile {
                                width: home.posterW; height: home.posterW * 1.5
                                source: modelData.poster
                                accessibleName: modelData.name
                                onClicked: home.openShow(modelData.key)
                            }
                            Column {
                                width: parent.width
                                spacing: 6
                                TitleLogo { width: parent.width; title: modelData.name; logo: modelData.logo || ""; logoH: 26 }
                                HLabel { width: parent.width; font.pixelSize: 14; color: Theme.dim; tabular: true
                                        text: modelData.seasons + (modelData.seasons > 1 ? " saisons" : " saison") + (modelData.next ? ", " + modelData.next : "") }
                            }
                        }
                    }
                }
                Column {
                    visible: medialib.films.length > 0
                    width: shelves.together ? shelves.width - (medialib.shows.length > 0 ? shelves.showsNat + 2 * home.gap : 0) : shelves.width
                    spacing: 18
                    HLabel { text: "Films"; font.pixelSize: 22; weight: 650; font.letterSpacing: -0.22 }
                    ListView {
                        id: filmsShelf
                        objectName: "filmsShelf"
                        x: -leftMargin
                        width: parent.width + leftMargin + home.side
                        leftMargin: 24; rightMargin: home.side
                        topMargin: 12
                        height: home.cardW * 9 / 16 + 12 + 70
                        orientation: ListView.Horizontal
                        spacing: home.gap
                        clip: true
                        boundsBehavior: Flickable.StopAtBounds
                        model: medialib.films
                        WheelHandler { acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad; onWheel: function(ev) { home.wheel(filmsShelf, ev) } }
                        delegate: Column {
                            y: 12
                            width: home.cardW
                            spacing: 12
                            Tile {
                                width: home.cardW; height: home.cardW * 9 / 16
                                source: modelData.thumb
                                dimmed: modelData.finished
                                accessibleName: modelData.title
                                onClicked: home.playRequested(modelData.path, false)
                                Item {
                                    visible: modelData.progress > 0
                                    anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                                    anchors.margins: 14; anchors.bottomMargin: 12
                                    height: 4
                                    Rectangle { anchors.fill: parent; radius: 2; color: "#4DF7F5F3" }
                                    Rectangle { width: parent.width * modelData.progress; height: 4; radius: 2; color: Theme.ink }
                                }
                            }
                            Column {
                                width: parent.width
                                spacing: 6
                                TitleLogo { width: parent.width; title: modelData.title; logo: modelData.logo || ""; logoH: 26 }
                                HLabel { width: parent.width; font.pixelSize: 14; color: Theme.dim; tabular: true
                                        text: (modelData.year ? modelData.year : "") + (modelData.duration > 0 ? (modelData.year ? ", " : "") + home.dur(modelData.duration) : "") }
                            }
                        }
                    }
                }
            }

            // Autres fichiers (hors bibliotheque) : liste sur deux colonnes
            Column {
                id: othersSec
                visible: home.tab === "home" && medialib.others.length > 0
                width: parent.width
                spacing: 8
                property real rise: 0
                transform: Translate { y: othersSec.rise }
                Reveal { target: othersSec; rank: 3; page: home }
                HLabel { text: medialib.hasAny ? "Autres fichiers" : "Récents"; font.pixelSize: 22; weight: 650; font.letterSpacing: -0.22; height: 40 }
                Grid {
                    id: othersGrid
                    x: -12
                    width: parent.width + 24
                    columns: home.narrow ? 1 : 2
                    columnSpacing: home.gap - 24
                    Repeater {
                        model: medialib.others
                        Item {
                            id: rowItem
                            width: home.narrow ? othersGrid.width : (othersGrid.width - othersGrid.columnSpacing) / 2
                            height: 60
                            Rectangle {
                                anchors.fill: parent; radius: 12; color: Theme.ink
                                // appui : la ligne s'allume net (selection des listes macOS), sans echelle
                                opacity: rowMa.pressed ? 0.10 : rowMa.containsMouse ? 0.06 : 0
                                Behavior on opacity { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
                            }
                            Rectangle { x: 12; width: parent.width - 24; height: 1; anchors.bottom: parent.bottom; color: "#14F7F5F3"; visible: !rowMa.containsMouse }
                            Column {
                                x: 12
                                anchors.verticalCenter: parent.verticalCenter
                                width: parent.width - 24 - durLab.implicitWidth - 16
                                HLabel { width: parent.width; text: modelData.title; weight: 600; elide: Text.ElideMiddle; horizontalAlignment: Text.AlignLeft }
                                HLabel { width: parent.width; text: modelData.sub ? modelData.sub : modelData.folder; font.pixelSize: 14; color: Theme.dim; horizontalAlignment: Text.AlignLeft }
                            }
                            HLabel {
                                id: durLab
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
                            Accessible.name: modelData.title
                        }
                    }
                }
            }

            // page Series : toutes les affiches
            Flow {
                id: seriesGrid
                visible: home.tab === "series"
                width: parent.width
                spacing: home.gap
                property real rise: 0
                transform: Translate { y: seriesGrid.rise }
                Reveal { target: seriesGrid; rank: 1; page: home }
                Repeater {
                    model: home.tab === "series" ? medialib.shows : []
                    Column {
                        width: home.posterW
                        spacing: 12
                        bottomPadding: 16
                        Tile {
                            width: home.posterW; height: home.posterW * 1.5
                            source: modelData.poster
                            accessibleName: modelData.name
                            onClicked: home.openShow(modelData.key)
                        }
                        Column {
                            width: parent.width
                            spacing: 6
                            TitleLogo { width: parent.width; title: modelData.name; logo: modelData.logo || ""; logoH: 26 }
                            HLabel { width: parent.width; font.pixelSize: 14; color: Theme.dim; tabular: true
                                    text: modelData.seasons + (modelData.seasons > 1 ? " saisons" : " saison") + (modelData.next ? ", " + modelData.next : "") }
                        }
                    }
                }
            }

            // page Films : toutes les images
            Flow {
                id: filmsGrid
                visible: home.tab === "films"
                width: parent.width
                spacing: home.gap
                property real rise: 0
                transform: Translate { y: filmsGrid.rise }
                Reveal { target: filmsGrid; rank: 1; page: home }
                Repeater {
                    model: home.tab === "films" ? medialib.films : []
                    Column {
                        width: home.cardW
                        spacing: 12
                        bottomPadding: 16
                        Tile {
                            width: home.cardW; height: home.cardW * 9 / 16
                            source: modelData.thumb
                            dimmed: modelData.finished
                            accessibleName: modelData.title
                            onClicked: home.playRequested(modelData.path, false)
                            Item {
                                visible: modelData.progress > 0
                                anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                                anchors.margins: 14; anchors.bottomMargin: 12
                                height: 4
                                Rectangle { anchors.fill: parent; radius: 2; color: "#4DF7F5F3" }
                                Rectangle { width: parent.width * modelData.progress; height: 4; radius: 2; color: Theme.ink }
                            }
                        }
                        Column {
                            width: parent.width
                            spacing: 6
                            TitleLogo { width: parent.width; title: modelData.title; logo: modelData.logo || ""; logoH: 26 }
                            HLabel { width: parent.width; font.pixelSize: 14; color: Theme.dim; tabular: true
                                    text: (modelData.year ? modelData.year : "") + (modelData.duration > 0 ? (modelData.year ? ", " : "") + home.dur(modelData.duration) : "") }
                        }
                    }
                }
            }
        }
    }

    WindowButtons { id: wb; anchors.right: parent.right; anchors.rightMargin: 8; y: Math.round(home.headH / 2 - height / 2) - flick.contentY
                    opacity: y + height > 0 ? 1 : 0 }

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
