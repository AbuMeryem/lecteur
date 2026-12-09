import QtQuick

// Bulle de verre « regular » qui SORT DU BOUTON (MOTION.md 3.6 / 3.7, WWDC25 « the bubble simply pops open »).
// L'item est pose a sa place finale (mise en page). Au depart la forme EST le bouton (meme rectangle, rayon 20),
// puis elle s'ouvre jusqu'au rectangle de la bulle sur ressort. Rien n'est mis a l'echelle : texte et coins intacts.
Item {
    id: bub
    property Item anchorItem: null
    property Item backdrop: null
    property bool open: false
    property real finalRadius: 18
    property real p: 0                      // 0 = forme du bouton, 1 = bulle
    property real shapeOpacity: 0
    property real contentOpacity: 0
    property rect startRect: Qt.rect(0, height, 40, 40)
    default property alias contentData: body.data
    readonly property bool shown: shapeOpacity > 0.001

    visible: shown
    z: 10

    function measure() {
        if (anchorItem) {
            const r = anchorItem.mapToItem(bub, 0, 0, anchorItem.width, anchorItem.height)
            startRect = Qt.rect(r.x, r.y, r.width, r.height)
        }
    }

    onOpenChanged: {
        if (open) {
            if (p < 0.01) measure()
            closeGeo.stop(); closeShape.stop(); closeContent.stop()
            if (Motion.reduced) { p = 1; openFade.start(); openContentFade.start(); return }
            // 1re image : la forme a deja commence a sortir (sinon Qt n'affiche le depart qu'a la 2e image)
            p = p + (1 - p) * 0.06
            shapeOpacity = shapeOpacity + (1 - shapeOpacity) * 0.3
            openGeo.start(); openShape.start()
            contentDelay.restart()
        } else {
            openGeo.stop(); openShape.stop(); openContent.stop(); contentDelay.stop(); openFade.stop(); openContentFade.stop()
            closeContent.start()
            if (Motion.reduced) { closeShape.duration = Motion.reducedFade; closeShape.start(); return }
            closeShape.duration = Motion.mid
            closeGeo.start(); closeShape.start()
        }
    }

    SpringAnimation { id: openGeo; target: bub; property: "p"; to: 1; spring: Motion.bubbleSpring; damping: Motion.bubbleDamping; epsilon: Motion.epsilon }
    NumberAnimation { id: openShape; target: bub; property: "shapeOpacity"; to: 1; duration: Motion.press; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut }
    Timer { id: contentDelay; interval: Motion.bubbleContentDelay; onTriggered: openContent.start() }
    NumberAnimation { id: openContent; target: bub; property: "contentOpacity"; to: 1; duration: Motion.base; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut }
    NumberAnimation { id: openFade; target: bub; property: "shapeOpacity"; to: 1; duration: Motion.reducedFade }
    NumberAnimation { id: openContentFade; target: bub; property: "contentOpacity"; to: 1; duration: Motion.reducedFade }
    NumberAnimation { id: closeContent; target: bub; property: "contentOpacity"; to: 0; duration: Motion.press; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut }
    NumberAnimation { id: closeGeo; target: bub; property: "p"; to: 0; duration: Motion.mid; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut }
    NumberAnimation { id: closeShape; target: bub; property: "shapeOpacity"; to: 0; duration: Motion.mid; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut
        onFinished: if (!bub.open && Motion.reduced) bub.p = 0 }

    // union du bouton et de la bulle : la forme peut s'etendre de l'un a l'autre
    readonly property real ux: Math.min(0, startRect.x)
    readonly property real uy: Math.min(0, startRect.y)
    readonly property real uw: Math.max(width, startRect.x + startRect.width) - ux
    readonly property real uh: Math.max(height, startRect.y + startRect.height) - uy

    Glass {
        id: glass
        x: bub.ux; y: bub.uy
        width: bub.uw; height: bub.uh
        variant: "regular"
        backdrop: bub.backdrop
        active: bub.shown
        opacity: bub.shapeOpacity
        // le verre s'epaissit en sortant du bouton et redevient clair en y rentrant (WWDC25 « Meet Liquid Glass »)
        materialize: bub.p
        shapeX: (bub.startRect.x + (0 - bub.startRect.x) * bub.p) - bub.ux
        shapeY: (bub.startRect.y + (0 - bub.startRect.y) * bub.p) - bub.uy
        shapeW: Math.max(1, bub.startRect.width + (bub.width - bub.startRect.width) * bub.p)
        shapeH: Math.max(1, bub.startRect.height + (bub.height - bub.startRect.height) * bub.p)
        radius: Math.min(bub.startRect.height / 2 + (bub.finalRadius - bub.startRect.height / 2) * bub.p, shapeH / 2)
    }
    // le contenu ne recoit les clics que bulle ouverte
    MouseArea { anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.AllButtons; onWheel: function(w) { w.accepted = true } }
    Item {
        id: body
        anchors.fill: parent
        opacity: bub.contentOpacity
        enabled: bub.open
    }
}
