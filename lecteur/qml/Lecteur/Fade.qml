import QtQuick

// Entree / sortie d'une propriete (opacite par defaut) avec une courbe et une duree PROPRES A CHAQUE SENS
// (MOTION.md 0.4 : on entre vite en e-out, on sort en e-inout). Remplace `Behavior` + liaisons conditionnelles :
// avec un Behavior, la courbe etait parfois celle du sens precedent (ordre des liaisons non garanti dans Qt),
// d'ou des entrees molles mesurees le 08/12 (opacite 0,01 apres 40 ms au lieu de 0,6). Interruptible : repart
// de la valeur courante. Animations reduites : fondu de 150 ms (ou saut si `motion`, une distance).
Item {
    id: f
    visible: false
    property Item target: null
    property string property: "opacity"
    property bool on: false
    property real onValue: 1
    property real offValue: 0
    property int inDuration: Motion.base
    property int outDuration: Motion.slow
    property var inCurve: Motion.eOut
    property var outCurve: Motion.eInOut
    property bool motion: false            // true : deplacement (supprime si animations reduites)
    property var durationFor: null         // fonction(on) -> ms, lue AU DECLENCHEMENT (etat a jour)
    Component.onCompleted: if (target) target[property] = on ? onValue : offValue
    onOnChanged: run()
    function run() {
        if (!target) return
        anim.stop()
        const to = on ? onValue : offValue
        if (Motion.reduced && motion) { target[property] = onValue; return }
        anim.to = to
        anim.duration = Motion.reduced ? Motion.reducedFade : durationFor ? durationFor(on) : (on ? inDuration : outDuration)
        anim.easing.bezierCurve = on ? inCurve : outCurve
        // entree : la 1re image montre deja le debut du mouvement (≈ e-out a 8 ms), sinon Qt n'affiche
        // le changement qu'a la 2e image apres le declenchement
        if (on && !Motion.reduced) target[property] = target[property] + (to - target[property]) * 0.12
        anim.start()
    }
    NumberAnimation { id: anim; target: f.target; property: f.property; easing.type: Easing.BezierSpline }
}
