import QtQuick
import QtQuick.Dialogs
import Lecteur

// Racine : accueil <-> lecteur (zoom depuis la vignette « Reprendre », MOTION.md 3.10), depot de fichier,
// raccourcis clavier, boites d'ouverture. Aucune logique de fenetre ici (objet Python `fenetre`).
Item {
    id: root
    objectName: "root"
    width: 1280
    height: 720
    focus: true

    property string page: "home"
    property bool homeOn: true
    property bool playerOn: false
    property bool dragging: false
    property bool dragIsSub: false
    property bool zooming: false

    Component.onCompleted: {
        Motion.reduced = prefs.reducedMotion
        Theme.solid = !prefs.transparency
        root.forceActiveFocus()
        launchFade.start()
        launchSpring.target = 1
        if (page === "home") home.revealRows()
    }

    // ouverture de l'appli (MOTION.md 3.14) : la fenetre se pose en grandissant de 97 a 100 % pendant qu'elle
    // apparait. Ref. macOS, NSWindow.AnimationBehavior.documentWindow (ouverture d'une fenetre de document).
    opacity: 0
    scale: Motion.reduced ? 1 : Motion.launchScale + (1 - Motion.launchScale) * launchSpring.value
    SpringValue { id: launchSpring; duration: Motion.launchDur; value: 0; target: 0 }
    NumberAnimation { id: launchFade; target: root; property: "opacity"; to: 1
                      duration: Motion.reduced ? Motion.reducedFade : Motion.mid
                      easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut }
    Connections {
        target: prefs
        function onChanged() { Motion.reduced = prefs.reducedMotion; Theme.solid = !prefs.transparency }
    }

    function isSub(p) { return /\.(srt|vtt|ass|ssa)$/i.test(p) }

    // ---------- navigation ----------
    function openFile(path) {
        if (!player.available) return
        if (isSub(path)) {
            if (player.hasMedia) { player.addSubtitle(path); if (page !== "player") showPlayer(false) }
            return
        }
        player.open(path)
        showPlayer(false)
    }
    function canZoom() {
        const it = library.resumeItem
        return !Motion.reduced && !home.showOpen && it && it.path === player.source && player.videoWidth > 0 && home.heroThumb.width > 0
    }
    // geometrie : l'image plein cadre recadree comme la vignette (« cover ») tombe exactement dessus
    function zoomGeo() {
        const t = home.heroThumb.mapToItem(root, 0, 0, home.heroThumb.width, home.heroThumb.height)
        // la vignette est l'image sans ses bandes noires incrustees : on zoome sur cette meme zone
        const it = library.resumeItem
        const vr = playerView.videoRect
        const tt = it ? (it.trimTop || 0) : 0, tb = it ? (it.trimBottom || 0) : 0
        const v = Qt.rect(vr.x, vr.y + vr.height * tt, vr.width, vr.height * (1 - tt - tb))
        const s = Math.max(t.width / v.width, t.height / v.height)
        const cw = t.width / s, ch = t.height / s
        const cx = v.x + v.width / 2 - cw / 2, cy = v.y + v.height / 2 - ch / 2
        zoom.s = s; zoom.tx = t.x - cx * s; zoom.ty = t.y - cy * s
        zoom.crop = Qt.rect(cx, cy, cw, ch)
    }
    function finishZoom() {
        if (!zooming) return
        zoomSpring.stop(); fadeOutSeq.stop(); fadeInVideo.stop()
        zoom.done()
    }
    property bool leaving: false
    function goHome() {
        if (page !== "player" || leaving) return
        leaving = true
        finishZoom()
        playerView.closeMenus()
        if (fenetre.pip) fenetre.setPip(false, 0)
        player.pause()
        player.freezeVideo(true)
        // les images deja en file (envoyees par le fil VLC) passent d'abord : la vignette est prise sur
        // l'image reellement affichee, celle qui va se poser dessus
        Qt.callLater(leaveToHome)
    }
    function leaveToHome() {
        leaving = false
        player.saveProgress(true)
        startHome()
    }
    function startHome() {
        homeFade.stop(); playerFade.stop()
        homeOn = true
        if (canZoom()) {
            home.opacity = 1                       // l'accueil est deja la, dessous : l'image s'y pose
            zoomGeo()
            zooming = true
            zoom.dir = 1
            playerView.hideForZoom = true
            zoom.p = 0
            zoomSpring.to = 1
            zoomSpring.start()
        } else {
            home.opacity = 0
            homeFade.to = 1; homeFade.duration = Motion.reduced ? Motion.reducedFade : Motion.slow
            homeFade.easing.bezierCurve = Motion.eOut
            homeFade.start()
            playerFade.to = 0; playerFade.duration = Motion.reduced ? Motion.reducedFade : Motion.slow
            playerFade.easing.bezierCurve = Motion.eInOut
            playerFade.doneTarget = "home"
            playerFade.start()
            home.revealRows()
        }
        page = "home"
        library.refresh_presence()
        medialib.refresh()
    }
    function showPlayer(fromHero) {
        finishZoom()
        if (page === "player") return
        page = "player"
        playerOn = true
        if (fromHero && canZoom()) {
            zoomGeo()
            zooming = true
            zoom.dir = -1
            playerView.hideForZoom = true
            playerView.opacity = 1
            zoom.p = 1
            zoomSpring.to = 0
            zoomSpring.start()
        } else {
            playerView.opacity = 0
            playerFade.to = 1; playerFade.duration = Motion.reduced ? Motion.reducedFade : Motion.slow
            playerFade.easing.bezierCurve = Motion.eOut
            playerFade.doneTarget = "player"
            playerFade.start()
        }
        playerView.wake()
        root.forceActiveFocus()
    }
    function playFromHome(path, fromHero) {
        if (path !== player.source) { player.open(path); showPlayer(false) }
        else { player.play(); showPlayer(fromHero) }
    }

    QtObject {
        id: zoom
        objectName: "zoomState"
        // la vignette peut bouger pendant le zoom (premiere apparition de « Reprendre », mise en page) :
        // la cible est relue a chaque image pour se poser exactement dessus
        onPChanged: if (root.zooming) root.zoomGeo()
        property real p: 0           // 0 = plein cadre, 1 = vignette
        property int dir: 1
        property real s: 1
        property real tx: 0
        property real ty: 0
        property rect crop: Qt.rect(0, 0, 1, 1)
        function done() {
            root.zooming = false
            playerView.hideForZoom = false
            p = 0
            if (dir === 1) { root.playerOn = false; playerView.opacity = 1 }
            else { root.homeOn = false; home.opacity = 1; playerView.opacity = 1; playerView.wake() }
        }
    }
    NumberAnimation {
        id: zoomSpring; target: zoom; property: "p"
        // SpringAnimation de Qt trainait jusqu'a ~800 ms (queue de 10 %) : courbe de ressort amorti sans rebond,
        // posee en 450 ms pile (MOTION.md 3.10)
        duration: Motion.zoom
        easing.type: Easing.BezierSpline
        easing.bezierCurve: Motion.eZoom
        onFinished: zoom.done()
    }
    // lecteur -> accueil : image opaque jusqu'a 60 % du temps puis effacee (on decouvre la vignette)
    SequentialAnimation {
        id: fadeOutSeq
        PauseAnimation { duration: Motion.zoom * 0.6 }
        NumberAnimation { target: playerView; property: "opacity"; to: 0; duration: Motion.zoom * 0.4 }
    }
    // accueil -> lecteur : image opaque dans les 30 premiers pour cent
    NumberAnimation { id: fadeInVideo; target: playerView; property: "opacity"; from: 0; to: 1; duration: Motion.zoom * 0.3 }
    NumberAnimation { id: homeFade; target: home; property: "opacity"; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut }
    NumberAnimation {
        id: playerFade
        property string doneTarget
        target: playerView; property: "opacity"; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut
        onFinished: {
            if (doneTarget === "home") { root.playerOn = false; playerView.opacity = 1 }
            else { root.homeOn = false; home.opacity = 1 }
        }
    }

    // ---------- ecrans ----------
    HomeView {
        id: home
        objectName: "home"
        anchors.fill: parent
        visible: root.homeOn && player.available
        z: 1
        onOpenRequested: openDialog.open()
        onAddFolderRequested: folderDialog.open()
        coverHero: root.zooming
        onPlayRequested: function(path, fromHero) { root.playFromHome(path, fromHero) }
    }
    PlayerView {
        id: playerView
        objectName: "playerView"
        anchors.fill: parent
        visible: root.playerOn && player.available
        z: 2
        onHomeRequested: root.goHome()
        onAddSubtitleRequested: subDialog.open()
        transform: [
            Scale { xScale: 1 + (zoom.s - 1) * zoom.p; yScale: xScale },
            Translate { x: zoom.tx * zoom.p; y: zoom.ty * zoom.p },
            // plein ecran / image dans l'image (MOTION.md 3.13) : l'image part de son ancien cadre
            Scale { xScale: playerView.morphScale; yScale: xScale },
            Translate { x: playerView.morphX; y: playerView.morphY }
        ]
        layer.enabled: root.zooming
        layer.effect: ShaderEffect {
            property size itemSize: Qt.size(playerView.width, playerView.height)
            property vector4d rect: Qt.vector4d(zoom.crop.x * zoom.p, zoom.crop.y * zoom.p,
                                                playerView.width + (zoom.crop.width - playerView.width) * zoom.p,
                                                playerView.height + (zoom.crop.height - playerView.height) * zoom.p)
            property real radius: (12 / zoom.s) * zoom.p
            property real aa: 1 / (1 + (zoom.s - 1) * zoom.p)
            fragmentShader: Qt.resolvedUrl("../assets/shaders/clip.frag.qsb")
        }
    }

    // VLC absent : message clair dans la fenetre de l'appli
    Rectangle {
        anchors.fill: parent
        visible: !player.available
        color: Theme.home
        Column {
            x: Math.max(parent.width * 0.05, 20)
            y: Math.max(56, Math.min(64, parent.width * 0.05))
            width: Math.min(parent.width - 2 * x, 600)
            spacing: 14
            Text {
                text: "VLC est nécessaire"
                color: Theme.ink
                font.family: Theme.family
                font.pixelSize: 40
                font.weight: 650
                font.variableAxes: ({ "wght": 650, "wdth": 92 })
                font.letterSpacing: -1
            }
            Text {
                width: parent.width
                wrapMode: Text.WordWrap
                color: Theme.dim
                font.family: Theme.family
                font.pixelSize: 15
                lineHeight: 1.35
                text: player.missingReason === "32bits"
                      ? "La version de VLC installée est en 32 bits. Lecteur a besoin de VLC 64 bits pour lire vos vidéos. Installez VLC 64 bits (gratuit), puis relancez Lecteur."
                      : "WatchTheHeck s’appuie sur VLC pour lire tous les formats vidéo. Installez VLC 64 bits (gratuit), puis relancez WatchTheHeck."
            }
            Item { width: 1; height: 6 }
            Item {
                width: vlab.implicitWidth + 32; height: 40
                Rectangle { anchors.fill: parent; radius: 20; color: Theme.ink }
                Label { id: vlab; anchors.centerIn: parent; text: "Télécharger VLC"; font.pixelSize: 14; weight: 600; color: Theme.inkText }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: Qt.openUrlExternally("https://www.videolan.org/vlc/") }
            }
        }
        WindowButtons { anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 8 }
    }

    // ---------- depot de fichier sur toute la fenetre ----------
    DropArea {
        anchors.fill: parent
        onEntered: function(drag) {
            if (!drag.hasUrls) { drag.accepted = false; return }
            root.dragIsSub = root.isSub(drag.urls[0].toString()) && player.hasMedia
            root.dragging = true
            drag.accept(Qt.CopyAction)
        }
        onExited: root.dragging = false
        onDropped: function(drop) {
            root.dragging = false
            if (drop.hasUrls) { drop.accept(Qt.CopyAction); root.openFile(drop.urls[0].toString()) }
        }
    }
    Item {
        id: dropOverlay
        anchors.fill: parent
        z: 20
        visible: opacity > 0.001
        // 3.11 : entree 150 ms, sortie 200 ms, e-out dans les deux sens
        Fade { target: dropOverlay; on: root.dragging; inDuration: Motion.fast; outDuration: Motion.base; outCurve: Motion.eOut }
        Rectangle {
            anchors.fill: parent; anchors.margins: 12
            radius: 16
            color: "#8C040303"
            border.width: 2
            border.color: "#66FFFFFF"
            Label {
                anchors.centerIn: parent
                text: root.dragIsSub ? "Déposer pour ajouter les sous-titres" : "Déposer pour lire"
                font.pixelSize: 17; weight: 600
            }
        }
    }

    // ---------- boites d'ouverture ----------
    FileDialog {
        id: openDialog
        title: "Ouvrir une vidéo"
        nameFilters: ["Vidéos (*.mkv *.mp4 *.m4v *.avi *.mov *.webm *.wmv *.flv *.ts *.m2ts *.mts *.mpg *.mpeg *.vob *.ogv *.3gp *.divx *.rmvb *.hevc)",
                      "Tous les fichiers (*)"]
        onAccepted: root.openFile(selectedFile.toString())
    }
    FolderDialog {
        id: folderDialog
        title: "Ajouter un dossier à la bibliothèque"
        onAccepted: medialib.addFolder(selectedFolder.toString())
    }
    FileDialog {
        id: subDialog
        title: "Ajouter des sous-titres"
        nameFilters: ["Sous-titres (*.srt *.vtt *.ass *.ssa)", "Tous les fichiers (*)"]
        onAccepted: player.addSubtitle(selectedFile.toString())
    }

    // ---------- clavier (Windows + IINA/Apple, spec 5.7) ----------
    Keys.onPressed: function(e) {
        const ctrl = e.modifiers & Qt.ControlModifier
        if (e.key === Qt.Key_O && ctrl) { openDialog.open(); e.accepted = true; return }
        if (page === "home" && e.key === Qt.Key_Escape && home.closeShow()) { e.accepted = true; return }
        // bibliotheque : F bascule le plein ecran, Echap en sort (comme dans le lecteur)
        if (page === "home" && (e.key === Qt.Key_F || e.key === Qt.Key_F11)) { fenetre.toggleFullScreen(); e.accepted = true; return }
        if (page === "home" && e.key === Qt.Key_Escape && fenetre.fullScreen) { fenetre.setFullScreen(false); e.accepted = true; return }
        if (page !== "player" || !player.available) return
        const pv = playerView
        let done = true
        switch (e.key) {
        // touche gardee enfoncee : un seul basculement (comme mpv), sinon lecture et pause clignotent
        case Qt.Key_Space: case Qt.Key_K: if (!e.isAutoRepeat) pv.togglePlay(); break
        case Qt.Key_Left: pv.seekBy(ctrl ? -30000 : -5000); break
        case Qt.Key_Right: pv.seekBy(ctrl ? 30000 : 5000); break
        case Qt.Key_J: pv.seekBy(-10000); break
        case Qt.Key_L: pv.seekBy(10000); break
        case Qt.Key_Up: pv.volumeBy(0.05); break
        case Qt.Key_Down: pv.volumeBy(-0.05); break
        case Qt.Key_F: case Qt.Key_Return: case Qt.Key_Enter: pv.toggleFull(); break
        case Qt.Key_M: pv.toggleMute(); break
        case Qt.Key_BracketRight: pv.speedStep(1); break
        case Qt.Key_BracketLeft: pv.speedStep(-1); break
        case Qt.Key_Escape:
            if (pv.openMenu !== "") pv.closeMenus()
            else if (fenetre.pip) pv.setPip(false)
            else if (fenetre.fullScreen) pv.setFull(false)
            else root.goHome()
            break
        default: done = false
        }
        if (done) {
            e.accepted = true
            // son au clavier : seulement le pourcentage, jamais les commandes
            if (e.key !== Qt.Key_Up && e.key !== Qt.Key_Down && e.key !== Qt.Key_M) pv.wake()
        }
    }
}
