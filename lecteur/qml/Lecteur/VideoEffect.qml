import QtQuick

// Effet de calque de l'image video (assets/shaders/video.frag) :
// - reduction de qualite (Lanczos) quand la source est plus grande que sa place a l'ecran (4K sur 1080p),
//   en DEUX passes separees : horizontale ici (vers un calque largeur ecran x hauteur source), verticale dans
//   l'effet de ce calque. Une passe 2D unique (64 prises par pixel) saturait le GPU Intel : 27 ms par image
//   mesures, images sautees (_captures\fps) ;
// - video PQ/HLG : table 3D de lecteur_app/hdr.py appliquee en flottant apres la reduction ;
// - video 10 bits (P010) : correction des decalages 8 bits de Qt (Player.yuvFix).
ShaderEffect {
    id: fx
    property string lutSource: ""
    property size srcSize: Qt.size(1, 1)     // texels du calque
    property size dstSize: Qt.size(1, 1)     // pixels physiques a l'ecran
    property bool downscale: false
    readonly property real useLut: lutSource !== "" ? 1 : 0
    property var fix: []                       // Player.yuvFix : [gain, dR, dG, dB] pour le P010
    readonly property vector4d yuvFix: fix.length === 4 ? Qt.vector4d(fix[0], fix[1], fix[2], fix[3]) : Qt.vector4d(0, 0, 0, 0)
    property var lut: lutImg
    // reduction : cette passe est horizontale et intermediaire ; sinon c'est la seule passe (texture directe)
    readonly property vector2d axis: downscale ? Qt.vector2d(1, 0) : Qt.vector2d(0, 0)
    readonly property real finalPass: downscale ? 0 : 1
    // passe intermediaire : valeurs ecrites telles quelles (negatives possibles, lobes de Lanczos)
    blending: !downscale
    fragmentShader: Qt.resolvedUrl("../../assets/shaders/video.frag.qsb")

    layer.enabled: downscale
    layer.textureSize: Qt.size(dstSize.width, srcSize.height)
    layer.format: ShaderEffectSource.RGBA16F
    layer.smooth: false
    layer.effect: ShaderEffect {
        property var lut: lutImg
        readonly property real useLut: fx.useLut
        readonly property vector4d yuvFix: fx.yuvFix
        readonly property size srcSize: Qt.size(fx.dstSize.width, fx.srcSize.height)
        readonly property size dstSize: fx.dstSize
        readonly property vector2d axis: Qt.vector2d(0, 1)
        readonly property real finalPass: 1
        fragmentShader: Qt.resolvedUrl("../../assets/shaders/video.frag.qsb")
    }

    Image {
        id: lutImg
        visible: false
        // sans video HDR, une image 1x1 quelconque suffit (le shader ne la lit pas)
        source: fx.lutSource !== "" ? fx.lutSource : "../../assets/shaders/vide.png"
        smooth: true
        mipmap: false
        cache: true
    }
}
