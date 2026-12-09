import QtQuick

// Entree d'une ligne de l'accueil (MOTION.md 3.15) : opacite 0 -> 1 et montee de 8 px sur ressort doux,
// decalee de 30 ms par rang (8 rangs au plus : au-dela tout arrive ensemble, la liste ne « coule » jamais).
// La cible porte `property real rise` lu par un Translate : la mise en page (Column) n'est jamais touchee.
// Ref. macOS 26 / iOS 26 Musique et Photos : contenu qui se pose en cascade courte a l'ouverture d'une vue.
Item {
    id: rv
    visible: false
    property Item target: null
    property int rank: 0
    property Item page: null
    Connections {
        target: rv.page
        function onRevealRows() { rv.run() }
    }
    function run() {
        if (!target) return
        anim.stop()
        target.opacity = 0
        target.rise = Motion.reduced ? 0 : Motion.rowRise
        anim.start()
    }
    SequentialAnimation {
        id: anim
        PauseAnimation { duration: Motion.reduced ? 0 : Math.min(rv.rank, 8) * Motion.rowStagger }
        ParallelAnimation {
            NumberAnimation { target: rv.target; property: "opacity"; to: 1
                              duration: Motion.reduced ? Motion.reducedFade : Motion.mid
                              easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut }
            SpringAnimation { target: rv.target; property: "rise"; to: 0
                              spring: Motion.toastSpring; damping: Motion.toastDamping; epsilon: Motion.epsilon }
        }
    }
}
