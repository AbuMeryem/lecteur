pragma Singleton
import QtQuick

// Couleurs et typo de la maquette (oklch converti en sRGB : tools/oklch.py)
QtObject {
    property bool solid: false                 // Windows : effets de transparence coupes

    readonly property color ink: "#F7F5F3"     // oklch(.97 .003 60)
    readonly property color dim: "#9EF7F5F3"   // 62 %
    readonly property color faint: "#61F7F5F3" // 38 %
    readonly property color row: "#0FF7F5F3"   // 6 %
    readonly property color row2: "#1AF7F5F3"  // 10 %
    readonly property color row3: "#29F7F5F3"  // 16 %
    readonly property color bg: "#080706"
    readonly property color home: "#080706"   // laque noire du logo (accueil, 11/12)
    readonly property color player: "#020201"  // oklch(.08)
    readonly property color inkText: "#0C0B09"   // texte sur fond blanc
    readonly property color solidGlass: "#EB1C1C1E"   // #1C1C1E a 92 %

    readonly property string family: "Instrument Sans"
    readonly property string homeFamily: "Mona Sans VF"   // accueil et fiches (typo B, 12/12)
    readonly property var tnum: ({ "tnum": 1 })
}
