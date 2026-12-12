import QtQuick

// Texte de l'accueil et des fiches de serie (typo B validee le 12/12/2026) : Mona Sans.
// Police variable : la graisse passe par l'axe wght (sa valeur par defaut est 200), chasse normale.
Label {
    font.family: Theme.homeFamily
    font.variableAxes: ({ "wght": weight, "wdth": 100, "opsz": 0 })
}
