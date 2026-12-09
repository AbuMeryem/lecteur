import QtQuick

// Ressort analytique « duree + rebond » (WWDC23 « Animate with springs » ; MOTION.md 1.3) :
// meme courbe que SwiftUI / la maquette, independante de la cadence d'images, INTERRUPTIBLE :
// un nouveau `target` repart de la position ET de la vitesse courantes (aucun saut, aucun arret net).
// duration et bounce sont lus au depart de chaque mouvement (les changer en vol ne cree pas de saut).
// Animations reduites (Motion.reduced) : la valeur saute directement a la cible.
Item {
    id: s
    visible: false
    width: 0; height: 0
    property real duration: 0.4            // s
    property real bounce: 0                // 0 = sans rebond (.smooth), 0.15 = .snappy
    property real target: 0
    property real value: 0
    property real velocity: 0              // unites / s
    property bool instant: Motion.reduced
    readonly property bool moving: fa.running
    signal settled()

    property bool _lock: false
    property real _a: 0
    property real _v0: 0
    property real _t: 0
    property real _w: 1
    property real _z: 1
    property real _tol: 0.001

    // place la valeur sans mouvement (cible comprise)
    function snap(v) {
        fa.stop()
        _lock = true; target = v; _lock = false
        value = v; velocity = 0
    }
    onTargetChanged: if (!_lock) _go()
    function _go() {
        if (instant) { fa.stop(); value = target; velocity = 0; settled(); return }
        _a = value - target
        _v0 = velocity
        _t = 0
        _w = 2 * Math.PI * 1.2 / Math.max(0.05, duration)
        _z = Math.max(0.05, Math.min(1, 1 - bounce))
        _tol = Math.max(0.0005, Math.abs(_a) * 0.001)
        if (Math.abs(_a) < 1e-6 && Math.abs(_v0) < 1e-6) { value = target; settled(); return }
        // reponse des la 1re image : Qt fait partir une animation a t = 0 a l'image suivante (rien ne bouge
        // a l'ecran avant la 2e). On avance d'une demi-image (8 ms) tout de suite : le mouvement est visible
        // sur la toute prochaine image, et la courbe reste celle du ressort (decalee de 8 ms).
        _step(0.008)
        if (fa.running || Math.abs(value - target) > 0) { if (!fa.running) fa.start() }
    }
    function _step(dt) {
        _t += dt
        const t = _t, w = _w, z = _z, a = _a, v0 = _v0
        const e = Math.exp(-z * w * t)
        let x, v
        if (z < 0.999) {
            const wd = w * Math.sqrt(1 - z * z), B = (v0 + z * w * a) / wd
            const c = Math.cos(wd * t), sn = Math.sin(wd * t)
            x = e * (a * c + B * sn)
            v = e * ((-z * w * a + wd * B) * c + (-z * w * B - wd * a) * sn)
        } else {
            const k = v0 + w * a
            x = (a + k * t) * e
            v = e * (k - w * (a + k * t))
        }
        if ((t >= duration && Math.abs(x) < _tol && Math.abs(v) < _tol * 10) || t > 4 * duration) {
            fa.stop(); value = target; velocity = 0; settled(); return
        }
        value = target + x
        velocity = v
    }
    FrameAnimation {
        id: fa
        onTriggered: s._step(Math.min(frameTime, 0.1))
    }
}
