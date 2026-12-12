import QtQuick

// Fond de l'accueil (valide le 12/12/2026) : la houle d'ALMYS aux couleurs du logo, un tour complet en 80 s.
// Rendue a au plus ~1,2 million de pixels puis agrandie (meme budget qu'ALMYS), 30 images/s : la houle est
// lente, inutile d'occuper la carte a 60. A l'arret des qu'elle n'est pas affichee (lecture, fenetre reduite).
// « Reduire les animations » : une phase fixe, plus de mouvement.
Item {
    id: h
    property bool running: true
    readonly property real loopMs: 80000
    property real phase: 2.35                     // FIGE d'ALMYS : la phase montree a l'arret

    readonly property real k: Math.min(1, Math.sqrt(1.2e6 / Math.max(1, width * height)))
    clip: true

    ShaderEffect {
        width: Math.max(2, Math.round(h.width * h.k))
        height: Math.max(2, Math.round(h.height * h.k))
        transformOrigin: Item.TopLeft
        scale: 1 / h.k
        property size res: Qt.size(width, height)
        property real t: h.phase
        fragmentShader: Qt.resolvedUrl("../../assets/shaders/houle.frag.qsb")
    }

    Timer {
        interval: 33
        repeat: true
        running: h.running && h.visible && !Motion.reduced && Qt.application.state === Qt.ApplicationActive
        property double t0: 0
        property real p0: 0
        onRunningChanged: if (running) { t0 = Date.now(); p0 = h.phase }
        onTriggered: h.phase = (p0 + (Date.now() - t0) / h.loopMs * 2 * Math.PI) % (2 * Math.PI)
    }
}
