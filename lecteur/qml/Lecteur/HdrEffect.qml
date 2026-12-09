import QtQuick

// Effet de calque : image codee PQ/HLG -> ecran SDR, par la table 3D calculee par Qt (lecteur_app/hdr.py).
ShaderEffect {
    id: fx
    property string lutSource: ""
    property var lut: lutImg
    fragmentShader: Qt.resolvedUrl("../../assets/shaders/hdr.frag.qsb")
    Image {
        id: lutImg
        visible: false
        source: fx.lutSource
        smooth: true
        mipmap: false
        cache: true
    }
}
