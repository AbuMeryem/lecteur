import QtQuick
import QtQuick.Effects

// Verre iOS 27 (spec 6.7, maquette .glass / .pop) : la vraie video floutee dessous (ShaderEffectSource live
// -> MultiEffect flou + saturation), voile, reflet 1 px en haut, bord assombri 1 px. Composition en un shader
// a distance signee : la forme (shapeX/Y/W/H, radius) s'anime sans jamais deformer le contenu.
// variant "clear" : capsules au-dessus de la video ; "regular" : bulles (menus, volume), plus epaisses.
Item {
    id: g
    property Item backdrop: null
    property string variant: "clear"
    property bool active: true
    property bool hoverRim: variant === "clear"
    property real radius: height / 2
    property real shapeX: 0
    property real shapeY: 0
    property real shapeW: width
    property real shapeH: height
    property real glowA: 0
    // 0..1 : le verre « prend » (WWDC25 : « materialize in and out by gradually modulating the light bending »).
    // Le flou et le voile montent ensemble ; a 0, on voit l'image nette a travers la forme.
    property real materialize: 1
    property point glowCenter: Qt.point(width / 2, height / 2)
    readonly property bool regular: variant === "regular"
    readonly property int pad: regular ? 48 : 32
    readonly property bool solid: Theme.solid
    readonly property bool rimHover: hoverRim && hh.hovered
    readonly property bool hovered: hh.hovered
    default property alias contentData: content.data
    property alias content: content

    function lightAt(x, y) { glowCenter = Qt.point(x, y); glowOut.stop(); glowIn.start() }
    function lightOff() { glowIn.stop(); glowOut.start() }
    NumberAnimation { id: glowIn; target: g; property: "glowA"; to: 1; duration: Motion.press }
    NumberAnimation { id: glowOut; target: g; property: "glowA"; to: 0; duration: Motion.slow; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut }

    HoverHandler { id: hh; enabled: g.variant === "clear" }

    // zone de la video sous le verre (coordonnees du fond), recalculee a chaque image rendue
    property rect area: Qt.rect(0, 0, 1, 1)
    function updateArea() {
        if (!backdrop || solid) return
        const p = g.mapToItem(backdrop, -pad, -pad)
        const r = Qt.rect(Math.round(p.x), Math.round(p.y), Math.ceil(width + 2 * pad), Math.ceil(height + 2 * pad))
        if (r.x !== area.x || r.y !== area.y || r.width !== area.width || r.height !== area.height) area = r
    }
    Connections {
        target: g.Window.window
        enabled: g.visible && g.active && !g.solid
        function onAfterAnimating() { g.updateArea() }
    }
    onWidthChanged: updateArea()
    onHeightChanged: updateArea()
    Component.onCompleted: updateArea()

    readonly property bool sampling: !solid && active && visible && opacity > 0 && backdrop !== null

    ShaderEffectSource {
        id: src
        sourceItem: g.sampling ? g.backdrop : null
        sourceRect: g.area
        x: -g.pad; y: -g.pad
        width: g.area.width; height: g.area.height
        live: g.sampling
        recursive: false
        visible: false
        smooth: true
    }
    MultiEffect {
        id: fx
        x: -g.pad; y: -g.pad
        width: g.area.width; height: g.area.height
        source: src
        visible: false
        autoPaddingEnabled: false
        blurEnabled: true
        blurMax: g.regular ? 64 : 32
        blur: Math.max(0, Math.min(1, g.materialize))
        saturation: g.regular ? 0.6 : 0.5
        brightness: g.regular ? 0 : -0.04
    }
    ShaderEffectSource {
        id: fxSrc
        sourceItem: g.sampling ? fx : null
        hideSource: true
        live: g.sampling
        visible: false
        width: g.area.width; height: g.area.height
    }

    ShaderEffect {
        id: shader
        // l'item deborde d'1 px pour le bord assombri exterieur
        x: -1; y: -1
        width: g.width + 2; height: g.height + 2
        property var source: fxSrc
        property size itemSize: Qt.size(width, height)
        property vector4d shape: Qt.vector4d(g.shapeX + 1, g.shapeY + 1, g.shapeW, g.shapeH)
        property real radius: g.radius
        property real pad: g.pad - 1
        readonly property real mat: Math.max(0, Math.min(1, g.materialize))
        property vector4d tint: g.regular ? Qt.vector4d(0x1A / 255, 0x18 / 255, 0x16 / 255, 0.62 * mat)
                                          : Qt.vector4d(1, 1, 1, 0.10 * mat)     // choix B (08/12) : verre clair facon app TV / Photos iOS 26
        property vector4d under: Qt.vector4d(0x02 / 255, 0x02 / 255, 0x01 / 255, 1)
        property vector4d solidColor: Qt.vector4d(0x1C / 255, 0x1C / 255, 0x1E / 255, 0.92)
        property real solid: g.solid ? 1 : 0
        // topA = reflet haut-gauche, botA = contre-reflet bas-droite, ringA = lisere de base partout
        property real topA: g.regular ? 0.40 : (g.rimHover ? 0.30 : 0.22)
        property real botA: g.regular ? 0.12 : (g.rimHover ? 0.14 : 0.10)
        property real ringA: g.regular ? 0.04 : (g.rimHover ? 0.18 : 0.14)
        Behavior on botA { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
        property real outerA: g.regular ? 0.30 : 0.22
        property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
        property point glowCenter: Qt.point(g.glowCenter.x + 1, g.glowCenter.y + 1)
        property real glowA: g.glowA
        Behavior on topA { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
        Behavior on ringA { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
        fragmentShader: Qt.resolvedUrl("../../assets/shaders/glass.frag.qsb")
    }

    Item {
        id: content
        anchors.fill: parent
    }
}
