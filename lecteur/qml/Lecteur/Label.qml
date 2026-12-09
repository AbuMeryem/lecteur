import QtQuick

// Texte de base : Instrument Sans, blanc de la maquette ; tabular = chiffres tabulaires (tnum)
Text {
    property bool tabular: false
    property real weight: 400
    color: Theme.ink
    font.family: Theme.family
    font.pixelSize: 15
    font.weight: weight
    font.features: tabular ? Theme.tnum : ({})
    textFormat: Text.PlainText
    elide: Text.ElideRight
    maximumLineCount: 1
    verticalAlignment: Text.AlignVCenter
}
