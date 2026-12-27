import QtQuick

// Page d'une serie (ref. Infuse 7 et app Apple TV, fiche serie) : affiche a gauche, titre, annee et genres,
// resume, bouton « Lecture S1 E1 » / « Reprendre S2 E3 » ; puis onglets de saisons et liste d'episodes
// (vignette, numero et titre, resume sur deux lignes, duree, barre de progression). Aligne a gauche, pas de cartes.
Item {
    id: sv
    property string showKey: ""
    property var info: null
    property int season: 0                 // index dans info.seasons
    signal backRequested()
    signal playRequested(string path)

    function load(k) {
        showKey = k
        info = medialib.show(k)
        // ouvre sur la saison de l'episode « a suivre »
        season = 0
        if (info && info.next)
            for (let i = 0; i < info.seasons.length; i++)
                if (info.seasons[i].number === info.next.season) season = i
        flick.contentY = 0
    }
    Connections {
        target: medialib
        function onChanged() { if (sv.showKey !== "") { const s = sv.season; sv.info = medialib.show(sv.showKey); sv.season = Math.min(s, sv.info ? sv.info.seasons.length - 1 : 0) } }
    }
    readonly property var eps: info && info.seasons.length ? info.seasons[season].episodes : []
    readonly property var nxt: info ? info.next : null

    function clamp(a, v, b) { return Math.max(a, Math.min(v, b)) }
    function mins(ms) { const m = Math.round((ms || 0) / 60000); return m >= 60 ? Math.floor(m / 60) + " h " + (m % 60 < 10 ? "0" : "") + (m % 60) : m + " min" }
    readonly property real side: Math.max(width * 0.05, 20)
    readonly property real topPad: Math.max(56, clamp(28, width * 0.05, 64))
    readonly property real contentW: Math.min(width, 1180) - 2 * side
    readonly property bool narrow: width < 760

    Rectangle { anchors.fill: parent; color: Theme.home }

    MouseArea {
        anchors.left: parent.left; anchors.right: parent.right
        height: sv.topPad - 8
        z: 1                            // au-dessus de la liste, qui recouvrait la zone
        enabled: flick.contentY < 8
        property point p0
        preventStealing: true          // la liste ne prend pas le geste
        property bool moved: false      // un seul depart par geste
        onPressed: function(m) { p0 = Qt.point(m.x, m.y); moved = false }
        onPositionChanged: function(m) { if (pressed && !moved && (Math.abs(m.x - p0.x) > 4 || Math.abs(m.y - p0.y) > 4)) { moved = true; fenetre.startMove() } }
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
            x: sv.side
            y: sv.topPad - 8
            width: sv.contentW

            // retour
            Item {
                id: back
                x: -10
                width: backRow.width + 20; height: 40
                Rectangle {
                    anchors.fill: parent; radius: 20; color: Theme.ink
                    opacity: bma.containsMouse ? 0.08 : 0
                    Behavior on opacity { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
                }
                Row {
                    id: backRow
                    x: 6; height: parent.height; spacing: 4
                    Icon { name: "chev"; width: 20; height: 20; anchors.verticalCenter: parent.verticalCenter }
                    HLabel { anchors.verticalCenter: parent.verticalCenter; text: "Vidéos"; weight: 600 }
                }
                MouseArea { id: bma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: sv.backRequested() }
                PressScale { target: back; pressed: bma.pressed; depth: 0.97 }
                Accessible.role: Accessible.Button
                Accessible.name: "Retour aux vidéos (Échap)"
            }
            Item { width: 1; height: sv.clamp(16, sv.width * 0.02, 28) }

            // en-tete : affiche + texte
            Item {
                id: head
                width: parent.width
                readonly property real posterW: sv.narrow ? 150 : sv.clamp(180, sv.width * 0.17, 240)
                height: Math.max(poster.height, headText.height)
                RoundImage {
                    id: poster
                    width: head.posterW; height: head.posterW * 1.5
                    radius: 12
                    ring1A: 0.08; ring2A: 0
                    fill: "#1A1816"
                    source: sv.info ? sv.info.poster : ""
                }
                Column {
                    id: headText
                    x: poster.width + sv.clamp(20, sv.width * 0.03, 40)
                    width: parent.width - x
                    anchors.verticalCenter: poster.verticalCenter
                    Image {
                        id: showLogo
                        readonly property bool on: status === Image.Ready
                        source: sv.info && sv.info.logo ? sv.info.logo : ""
                        visible: on
                        width: Math.min(parent.width, Math.round(sv.clamp(240, sv.width * 0.26, 420)))
                        height: on ? Math.min(Math.round(sv.clamp(80, sv.width * 0.08, 130)),
                                              width * implicitHeight / Math.max(1, implicitWidth)) : 0
                        fillMode: Image.PreserveAspectFit
                        horizontalAlignment: Image.AlignLeft
                        verticalAlignment: Image.AlignBottom
                        smooth: true; mipmap: true; asynchronous: true; cache: true
                        Accessible.name: sv.info ? sv.info.name : ""
                    }
                    Text {
                        visible: !showLogo.on
                        width: parent.width
                        text: sv.info ? sv.info.name : ""
                        color: Theme.ink
                        font.family: Theme.homeFamily
                        readonly property int px: Math.round(sv.clamp(30, sv.width * 0.044, 48))
                        font.pixelSize: px
                        font.weight: 800
                        font.variableAxes: ({ "wght": 800, "wdth": 75, "opsz": 0 })
                        font.letterSpacing: -0.02 * px
                        lineHeight: 1.05
                        wrapMode: Text.Wrap
                    }
                    Item { width: 1; height: 10 }
                    HLabel {
                        width: parent.width
                        color: Theme.dim
                        tabular: true
                        text: {
                            if (!sv.info) return ""
                            const p = []
                            if (sv.info.year) p.push(sv.info.year)
                            const n = sv.info.seasons.length
                            p.push(n + (n > 1 ? " saisons" : " saison"))
                            if (sv.info.genres.length) p.push(sv.info.genres.slice(0, 2).join(", "))
                            return p.join(", ")
                        }
                    }
                    Item { width: 1; height: 14; visible: summary.text !== "" }
                    Text {
                        id: summary
                        width: Math.min(parent.width, 620)
                        visible: text !== ""
                        text: sv.info ? sv.info.summary : ""
                        color: Theme.dim
                        font.family: Theme.homeFamily
                        font.variableAxes: ({ "wght": 400, "wdth": 100, "opsz": 0 })
                        font.pixelSize: 15
                        lineHeight: 1.35
                        wrapMode: Text.WordWrap
                        maximumLineCount: 4
                        elide: Text.ElideRight
                    }
                    Item { width: 1; height: 20 }
                    Item {
                        id: playBtn
                        visible: !!sv.nxt
                        width: playRow.width + 36; height: 40
                        Rectangle { anchors.fill: parent; radius: 20; color: Theme.ink; opacity: pma.containsMouse ? 0.88 : 1 }
                        Row {
                            id: playRow
                            anchors.centerIn: parent; spacing: 8
                            Canvas {          // triangle de lecture, couleur du texte du bouton
                                width: 12; height: 14; anchors.verticalCenter: parent.verticalCenter
                                onPaint: { const c = getContext("2d"); c.reset(); c.fillStyle = Theme.inkText
                                           c.beginPath(); c.moveTo(1, 0.5); c.lineTo(12, 7); c.lineTo(1, 13.5); c.closePath(); c.fill() }
                            }
                            HLabel {
                                anchors.verticalCenter: parent.verticalCenter
                                font.pixelSize: 14; weight: 600; color: Theme.inkText
                                text: sv.nxt ? (sv.nxt.progress > 0 ? "Reprendre" : "Lecture") + " S" + sv.nxt.season + " É" + sv.nxt.number : ""
                            }
                        }
                        MouseArea { id: pma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: if (sv.nxt) sv.playRequested(sv.nxt.path) }
                        PressScale { target: playBtn; pressed: pma.pressed; depth: 0.96 }
                        Accessible.role: Accessible.Button
                        Accessible.name: sv.nxt ? "Lire saison " + sv.nxt.season + " épisode " + sv.nxt.number : ""
                    }
                }
            }

            Item { width: 1; height: sv.clamp(28, sv.width * 0.035, 44) }

            // saisons
            Flickable {
                id: seasonsFlick
                width: parent.width
                height: 36
                contentWidth: seasonsRow.width
                boundsBehavior: Flickable.StopAtBounds
                clip: true
                visible: sv.info && sv.info.seasons.length > 1
                Row {
                    id: seasonsRow
                    spacing: 8
                    Repeater {
                        model: sv.info ? sv.info.seasons : []
                        Item {
                            id: pill
                            readonly property bool on: index === sv.season
                            width: plab.implicitWidth + 28; height: 36
                            Rectangle {
                                anchors.fill: parent; radius: 18; color: Theme.ink
                                opacity: pill.on ? 1 : pmaS.containsMouse ? 0.12 : 0.07
                                Behavior on opacity { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
                            }
                            HLabel {
                                id: plab; anchors.centerIn: parent
                                text: "Saison " + modelData.number
                                font.pixelSize: 14; weight: 600; tabular: true
                                color: pill.on ? Theme.inkText : Theme.ink
                            }
                            MouseArea { id: pmaS; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: sv.season = index }
                            PressScale { target: pill; pressed: pmaS.pressed; depth: 0.96 }
                            Accessible.role: Accessible.Button
                            Accessible.name: "Saison " + modelData.number
                        }
                    }
                }
            }
            Item { width: 1; height: 18; visible: seasonsFlick.visible }

            // episodes
            Column {
                id: epList
                x: -12
                width: parent.width + 24
                Repeater {
                    model: sv.eps
                    Item {
                        id: ep
                        width: epList.width
                        readonly property real thumbW: sv.narrow ? 150 : sv.clamp(170, sv.width * 0.16, 220)
                        height: Math.max(thumbW * 9 / 16, epText.height) + 24
                        Rectangle {
                            anchors.fill: parent; radius: 14; color: Theme.ink
                            opacity: ema.pressed ? 0.10 : ema.containsMouse ? 0.06 : 0
                            Behavior on opacity { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
                        }
                        RoundImage {
                            id: et
                            x: 12; y: 12
                            width: ep.thumbW; height: ep.thumbW * 9 / 16
                            radius: 10
                            ring1A: 0.08; ring2A: 0
                            fill: "#1A1816"
                            source: modelData.thumb
                            opacity: modelData.finished ? 0.55 : 1
                            Item {
                                visible: modelData.progress > 0
                                anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                                anchors.leftMargin: 10; anchors.rightMargin: 10; anchors.bottomMargin: 9
                                height: 3
                                Rectangle { anchors.fill: parent; radius: 1.5; color: "#4DFFFFFF" }
                                Rectangle { width: parent.width * modelData.progress; height: 3; radius: 1.5; color: Theme.ink }
                            }
                        }
                        Column {
                            id: epText
                            x: et.x + et.width + 18
                            y: 12 + Math.max(0, (et.height - height) / 2)
                            width: ep.width - x - 16
                            spacing: 4
                            HLabel {
                                width: parent.width
                                text: modelData.number + ". " + modelData.title
                                weight: 600
                                elide: Text.ElideRight
                            }
                            Text {
                                width: parent.width
                                visible: text !== ""
                                text: modelData.summary
                                color: Theme.dim
                                font.family: Theme.homeFamily
                                font.variableAxes: ({ "wght": 400, "wdth": 100, "opsz": 0 })
                                font.pixelSize: 14
                                lineHeight: 1.3
                                wrapMode: Text.WordWrap
                                maximumLineCount: 2
                                elide: Text.ElideRight
                            }
                            HLabel {
                                font.pixelSize: 13
                                color: Theme.faint
                                tabular: true
                                text: {
                                    let t = modelData.duration > 0 ? sv.mins(modelData.duration) : ""
                                    if (modelData.finished) t += (t ? ", " : "") + "Vu"
                                    else if (modelData.progress > 0 && modelData.duration > 0)
                                        t = sv.mins(modelData.duration * (1 - modelData.progress)) + " restantes"
                                    return t
                                }
                            }
                        }
                        MouseArea { id: ema; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: sv.playRequested(modelData.path) }
                        Accessible.role: Accessible.Button
                        Accessible.name: "Épisode " + modelData.number + ", " + modelData.title
                    }
                }
            }
        }
    }

    WindowButtons { anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 8 }
}
