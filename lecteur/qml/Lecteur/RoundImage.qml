import QtQuick

// Image recadree (« cover ») a angles arrondis nets, avec anneaux de 1 px a l'exterieur (maquette : apercu, vignette).
Item {
    id: r
    property alias source: img.source
    property real radius: 10
    property real ring1A: 0.14            // anneau clair
    property real ring2A: 0.25            // anneau sombre au-dela
    property color fill: Theme.player
    property real zoom: 1.0                // recadrage supplementaire (1 = cover strict)
    property real panX: 0                  // parallaxe -1..1 : glisse le recadrage dans la marge du zoom
    property real panY: 0
    readonly property bool ready: img.status === Image.Ready
    readonly property int m: 2

    Image {
        id: img
        visible: false
        asynchronous: true
        cache: true
        smooth: true
        mipmap: true
        sourceSize.width: Math.round(r.width * 2)
    }
    ShaderEffect {
        x: -r.m; y: -r.m
        width: r.width + 2 * r.m; height: r.height + 2 * r.m
        property var source: img
        property size itemSize: Qt.size(width, height)
        property real margin: r.m
        property real radius: r.radius
        property vector4d crop: {
            const iw = img.implicitWidth, ih = img.implicitHeight
            if (!iw || !ih || !r.width || !r.height) return Qt.vector4d(0, 0, 1, 1)
            const ia = iw / ih, ra = r.width / r.height
            let du = 1, dv = 1
            if (ia > ra) du = ra / ia; else dv = ia / ra
            du /= r.zoom; dv /= r.zoom
            const mu = (1 - du) / 2, mv = (1 - dv) / 2
            const su = du * (r.zoom - 1) / 2, sv = dv * (r.zoom - 1) / 2   // marge creee par le zoom
            return Qt.vector4d(mu + r.panX * su, mv + r.panY * sv, du, dv)
        }
        property vector4d fill: Qt.vector4d(r.fill.r, r.fill.g, r.fill.b, r.fill.a)
        property real hasImage: img.status === Image.Ready ? 1 : 0
        property real ring1A: r.ring1A
        property real ring2A: r.ring2A
        property real dpr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
        fragmentShader: Qt.resolvedUrl("../../assets/shaders/roundimg.frag.qsb")
    }
}
