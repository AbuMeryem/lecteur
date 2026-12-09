pragma Singleton
import QtQuick

// Mouvement : SEULE source des durees, courbes et ressorts (spec recherche/MOTION.md, 08/12/2026).
// Ressorts Qt SpringAnimation a mass 1 : spring = w0^2 x 0,016 ; damping = 2 z w0 x 0,016 ; w0 = 2 pi x 1,2 / d.
QtObject {
    // Windows « Effets d'animation » coupes : plus de deplacement ni d'echelle, fondus de 150 ms (MOTION.md 3.12)
    property bool reduced: false

    // 1.1 durees (ms)
    readonly property int press: 100
    readonly property int fast: 150
    readonly property int base: 200
    readonly property int mid: 250
    readonly property int slow: 300
    readonly property int springDur: 400
    readonly property int zoom: 450
    readonly property int reducedFade: 150

    // 1.2 courbes
    readonly property var eOut: [0.22, 1, 0.36, 1, 1, 1]
    readonly property var eInOut: [0.65, 0, 0.35, 1, 1, 1]
    // zoom accueil <-> lecteur : ressort critique (depart du repos, arrivee posee sans rebond), 450 ms
    readonly property var eZoom: [0.2, 0.05, 0.2, 1, 1, 1]      // ajuste sur x(t)=1-(1+wt)e^-wt, w=2pi/0,45 s

    // 1.3 ressorts (SpringAnimation, mass 1, epsilon 0.001)
    readonly property real epsilon: 0.001
    // sp-smooth 0,25 s : timeline, poignee, apercu, icone lecture/pause
    readonly property real smoothSpring: 14.55
    readonly property real smoothDamping: 0.965
    // sp-snappy 0,25 s : relache d'un bouton
    readonly property real releaseSpring: 14.55
    readonly property real releaseDamping: 0.820
    // sp-snappy 0,40 s : bulles (menus, volume)
    readonly property real bubbleSpring: 5.69
    readonly property real bubbleDamping: 0.513
    // sp-smooth 0,40 s : toast « Reprise »
    readonly property real toastSpring: 5.69
    readonly property real toastDamping: 0.603
    // sp-smooth 0,45 s : zoom accueil <-> lecteur
    readonly property real zoomSpring: 4.49
    readonly property real zoomDamping: 0.536

    // ressorts analytiques (SpringValue : duree s + rebond, interruptibles avec leur vitesse)
    // 3.1b materialisation du verre (WWDC25 « materialize … by modulating the light bending ») : flou + echelle
    readonly property real materializeDur: 0.4
    readonly property real materializeScale: 0.96     // capsule a 96 % quand le verre n'est pas encore « pris »
    // 3.5b apercu qui suit le pointeur (ressort serre, sans rebond : retard ~40 ms, il ne devance jamais le pointeur)
    readonly property real followDur: 0.15
    // 3.13 entree / sortie du plein ecran et de l'image dans l'image (meme ressort que le zoom 3.10)
    readonly property real morphDur: 0.45
    // 3.14 ouverture de l'appli (NSWindow « documentWindow » : la fenetre se pose en grandissant un peu)
    readonly property real launchDur: 0.4
    readonly property real launchScale: 0.97
    // 3.15 lignes de l'accueil : decalage entre deux lignes, distance de montee
    readonly property int rowStagger: 30
    readonly property real rowRise: 8

    // 3.1 controles
    readonly property int controlsIn: base
    readonly property int controlsOut: slow
    readonly property int idleDelay: 1000
    // 3.6 bulles
    readonly property int bubbleContentDelay: 160
    readonly property int bubbleCloseAfterChoice: 160
    // 3.8 OSD / 3.9 toast
    readonly property int osdHold: 1000
    readonly property int toastHold: 4200
    // clic / double-clic
    readonly property int clickDelay: 220
}
