import QtQuick

// Retour d'appui (MOTION.md 3.3, meme grammaire que IconButton) : la cible s'enfonce des la 1re image
// (`depth`, 100 ms, e-out) et revient sur ressort `sp-snappy` a la relache. Interruptible : un nouvel appui
// repart de l'echelle courante. Ref. Emil Kowalski (« scale(0.97) on :active ») ; WWDC25 « Meet Liquid Glass ».
Item {
    id: ps
    visible: false
    property Item target: null
    property bool pressed: false
    property real depth: 0.96
    onPressedChanged: {
        if (!target || Motion.reduced) return
        if (pressed) {
            rel.stop()
            // 1re image deja enfoncee (≈ 40 % du chemin, la valeur d'e-out a 16 ms), puis la courbe continue
            target.scale = target.scale + (depth - target.scale) * 0.4
            down.start()
        } else { down.stop(); target.scale = target.scale + (1 - target.scale) * 0.12; rel.start() }
    }
    NumberAnimation { id: down; target: ps.target; property: "scale"; to: ps.depth; duration: Motion.press
                      easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut }
    SpringAnimation { id: rel; target: ps.target; property: "scale"; to: 1
                      spring: Motion.releaseSpring; damping: Motion.releaseDamping; epsilon: Motion.epsilon }
}
