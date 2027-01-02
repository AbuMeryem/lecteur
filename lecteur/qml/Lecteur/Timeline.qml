import QtQuick

// Timeline sans verre (spec 5.3 / 6.6, MOTION.md 3.5) : trait 4 -> 8 px au survol, poignee-trait 3 x 18 px,
// temps ecoule / -restant en chiffres tabulaires (clic sur le restant = duree totale), apercu vignette au survol.
Item {
    id: tl
    property real duration: 0          // ms
    property real time: 0              // ms (lisse)
    property var thumbSource: null
    property string hdrLut: ""          // video HDR : apercus convertis comme l'image
    property bool compact: false
    readonly property bool hovered: ma.containsMouse
    readonly property bool scrubbing: ma.pressed
    readonly property bool active: hovered || scrubbing
    property real hoverFrac: 0
    readonly property real previewX: prev.x              // essais : suivi du pointeur
    readonly property real previewTargetX: prev.targetX
    property bool showTotal: false
    signal scrub(real ms, bool final)

    height: 48
    implicitHeight: 48

    function fmt(ms) {
        let s = Math.max(0, Math.floor((ms || 0) / 1000))
        const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60
        const xs = (x < 10 ? "0" : "") + x
        return h ? h + ":" + (m < 10 ? "0" : "") + m + ":" + xs : m + ":" + xs
    }
    readonly property real progress: duration > 0 ? Math.max(0, Math.min(1, (scrubbing ? hoverFrac * duration : time) / duration)) : 0

    Item {
        id: hit
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        height: 24

        Rectangle {
            id: bar
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            height: tl.active ? 8 : 4
            radius: height / 2
            color: "#38FFFFFF"            // blanc 22 %
            Behavior on height {
                enabled: !Motion.reduced
                SpringAnimation { spring: Motion.smoothSpring; damping: Motion.smoothDamping; epsilon: Motion.epsilon }
            }
            Item {
                width: parent.width * tl.progress
                height: parent.height
                clip: true
                Rectangle { width: bar.width; height: bar.height; radius: bar.radius; color: Theme.ink }
            }
        }

        Item {
            id: knob
            x: hit.width * tl.progress - 1.5
            anchors.verticalCenter: parent.verticalCenter
            width: 3; height: 18
            opacity: tl.active ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
            transform: Scale {
                id: ks
                origin.y: 9
                yScale: (tl.active || Motion.reduced) ? 1 : 0.4
                Behavior on yScale { SpringAnimation { spring: Motion.smoothSpring; damping: Motion.smoothDamping; epsilon: Motion.epsilon } }
            }
            Rectangle { x: -1; y: -1; width: 5; height: 20; radius: 2.5; color: "#40000000" }
            Rectangle { anchors.fill: parent; radius: 1.5; color: Theme.ink }
        }

        // apercu : suit le pointeur sans retard, borne a [98 ; largeur - 98]
        Item {
            id: prev
            readonly property real ms: tl.hoverFrac * tl.duration
            readonly property string media: tl.thumbSource ? tl.thumbSource.media : ""
            // image de l'instant survole ; vide si elle n'est pas encore prete (jamais une image prise ailleurs)
            readonly property string src: tl.thumbSource && tl.duration > 0 ? (tl.thumbSource.count, tl.thumbSource.media, tl.thumbSource.sourceFor(ms)) : ""
            // pendant un petit deplacement, l'image voisine tient le temps que la suivante arrive (0,2 s environ), pas
            // plus ; apres un saut plus loin sur la frise, elle part aussitot : ce n'est pas l'instant demande
            property string montree: ""
            property real msMontree: 0
            readonly property bool loin: Math.abs(ms - msMontree) > Math.max(10000, tl.duration * 0.02)
            onLoinChanged: if (loin && src === "") { tenue.stop(); montree = "" }
            onSrcChanged: {
                if (src !== "") { tenue.stop(); montree = src; msMontree = ms }
                else { if (opacity < 0.02 || loin) montree = ""; else tenue.restart(); demande() }
            }
            onMsChanged: demande()
            onMediaChanged: { tenue.stop(); montree = tl.thumbSource ? tl.thumbSource.sourceFor(ms) : ""; msMontree = ms }
            onVisibleChanged: if (!visible && src === "") montree = ""
            function demande() { if (tl.active && src === "" && tl.thumbSource && tl.duration > 0) tl.thumbSource.demander(ms) }
            Connections { target: tl; function onActiveChanged() { prev.demande() } }
            Timer { id: tenue; interval: 350; onTriggered: prev.montree = prev.src }
            width: 196
            height: col.height
            // suit le pointeur sur un ressort serre sans rebond (0,18 s) : elle « colle » au pointeur avec une
            // inertie a peine perceptible, comme les vignettes de survol de macOS (Dock, Quick Look) ; quand elle
            // est invisible, elle se place d'un coup (pas de glissade depuis l'ancienne position)
            readonly property real targetX: Math.min(Math.max(tl.hoverFrac * hit.width, 98), hit.width - 98) - 98
            x: followX.value
            onTargetXChanged: {
                if (opacity < 0.02 || Motion.reduced) followX.snap(targetX)
                else followX.target = targetX
            }
            Component.onCompleted: followX.snap(targetX)
            SpringValue { id: followX; duration: Motion.followDur }
            y: -height - 16
            opacity: tl.active ? 1 : 0
            visible: opacity > 0.001
            Behavior on opacity { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
            transform: [
                Scale {
                    origin.x: 98; origin.y: prev.height
                    xScale: (tl.active || Motion.reduced) ? 1 : 0.97; yScale: xScale
                    Behavior on xScale { SpringAnimation { spring: Motion.smoothSpring; damping: Motion.smoothDamping; epsilon: Motion.epsilon } }
                },
                Translate {
                    y: (tl.active || Motion.reduced) ? 0 : 6
                    Behavior on y { SpringAnimation { spring: Motion.smoothSpring; damping: Motion.smoothDamping; epsilon: Motion.epsilon } }
                }
            ]
            Column {
                id: col
                width: parent.width
                spacing: 6
                RoundImage {                       // cadre : attend l'image, qui s'y pose en fondu
                    width: 196; height: 110
                    radius: 10
                    visible: tl.thumbSource !== null && !tl.thumbSource.vide
                    RoundImage {
                        objectName: "apercu"
                        anchors.fill: parent
                        radius: 10
                        ring1A: 0; ring2A: 0
                        garde: true
                        source: prev.montree
                        opacity: ready ? 1 : 0
                        Behavior on opacity {
                            enabled: !Motion.reduced
                            NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut }
                        }
                        layer.enabled: tl.hdrLut !== ""
                        layer.effect: HdrEffect { lutSource: tl.hdrLut }
                    }
                }
                Label {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    text: tl.fmt(tl.hoverFrac * tl.duration)
                    tabular: true
                    font.pixelSize: 13
                    weight: 600
                    style: Text.Raised
                    styleColor: "#80000000"
                }
            }
        }

        MouseArea {
            id: ma
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            preventStealing: true
            function frac(x) { return Math.max(0, Math.min(1, x / width)) }
            onPositionChanged: function(m) {
                tl.hoverFrac = frac(m.x)
                if (pressed) tl.scrub(tl.hoverFrac * tl.duration, false)
            }
            onPressed: function(m) { tl.hoverFrac = frac(m.x); tl.scrub(tl.hoverFrac * tl.duration, false) }
            onReleased: function(m) { tl.hoverFrac = frac(m.x); tl.scrub(tl.hoverFrac * tl.duration, true) }
        }
    }

    // temps : largeur minimale fixe, chiffres tabulaires
    Label {
        id: cur
        anchors.left: parent.left
        y: parent.height + 5 - height
        width: 50
        text: tl.fmt(tl.progress * tl.duration)
        tabular: true
        font.pixelSize: tl.compact ? 12 : 12
        weight: 500
        color: Theme.dim
        style: Text.Raised
        styleColor: "#66000000"
    }
    Label {
        id: rem
        anchors.right: parent.right
        y: parent.height + 5 - height
        width: 60
        horizontalAlignment: Text.AlignRight
        text: tl.showTotal ? tl.fmt(tl.duration) : "−" + tl.fmt(tl.duration - tl.progress * tl.duration)
        tabular: true
        font.pixelSize: 12
        weight: 500
        color: Theme.dim
        style: Text.Raised
        styleColor: "#66000000"
        MouseArea {
            anchors.fill: parent
            anchors.margins: -4
            cursorShape: Qt.PointingHandCursor
            onClicked: tl.showTotal = !tl.showTotal
        }
    }
}
