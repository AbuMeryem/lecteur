import QtQuick
import QtQuick.Effects
import QtMultimedia

// Ecran de lecture (maquette .player) : film plein cadre, titre en haut a gauche, trois capsules de verre
// clair (lecture, options, PiP + plein ecran), timeline sans verre, bulles qui sortent des boutons.
Item {
    id: pv
    property bool uiShown: true
    property string openMenu: ""            // "sub", "aud", "more"
    property real smoothTime: 0
    property bool toastShown: false
    property int toastAt: 0
    property bool volDrag: false
    property bool hideForZoom: false        // zoom accueil <-> lecteur : controles et voiles a 0 en 100 ms
    readonly property bool controlsUp: uiShown && !hideForZoom && !morphing
    // materialisation des capsules (MOTION.md 3.1b) : flou + voile + echelle sur un ressort, opacite a part (3.1)
    readonly property real mat: Motion.reduced ? 1 : matSpring.value
    readonly property real capsuleScale: Motion.materializeScale + (1 - Motion.materializeScale) * mat
    SpringValue { id: matSpring; duration: Motion.materializeDur; value: 1; target: pv.controlsUp ? 1 : 0 }
    readonly property bool narrow: width < 640
    readonly property bool pip: fenetre.pip
    readonly property alias backdropItem: backdrop
    readonly property alias videoArea: stage
    signal homeRequested()
    signal openRequested()
    signal addSubtitleRequested()

    // ---------- geometrie (maquette : clamp() en px) ----------
    function clamp(a, v, b) { return Math.max(a, Math.min(v, b)) }
    readonly property real sideM: clamp(16, width * 0.024, 40)
    readonly property real botM: clamp(14, width * 0.022, 28)
    readonly property real gapM: clamp(12, width * 0.016, 22)
    readonly property real va: player.aspect > 0 ? player.aspect : 16 / 9
    readonly property rect videoRect: {
        let w = width, h = width / va
        if (h > height) { h = height; w = height * va }
        // a 2 px pres de la taille source (pixels presque carres, ex. 595:594) : image affichee pixel pour
        // pixel, calee sur la grille. Sinon un reechantillonnage 800 -> 799 floute toute l'image (mesure).
        const dpr = Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
        const sw = player.videoWidth / dpr, sh = player.videoHeight / dpr
        if (sw > 0 && Math.abs(w - sw) <= 2 && Math.abs(h - sh) <= 2 && sw <= width && sh <= height) { w = sw; h = sh }
        return Qt.rect(Math.round((width - w) / 2), Math.round((height - h) / 2), w, h)
    }

    // ---------- etat ----------
    function fmt(ms) { return timeline.fmt(ms) }
    function osd(t) { osdLabel.text = t; osdBox.on = true; osdTimer.restart() }
    function wake() {
        uiShown = true
        idle.restart()
    }
    function closeMenus() { openMenu = "" }
    function toggleMenu(m) { openMenu = (openMenu === m) ? "" : m; wake() }
    function togglePlay() { player.togglePause(); wake() }
    function seekBy(ms) {
        player.seekBy(ms)
        smoothTime = player.time
        osd((ms > 0 ? "+" : "−") + Math.abs(ms / 1000) + " s")
        wake()
    }
    // le son au clavier n'affiche QUE le pourcentage en haut a droite, sans reveiller les commandes
    // (ref. Apple TV / IINA : la touche de volume ne fait pas surgir l'interface de lecture)
    function volumeBy(d) {
        player.setVolume(player.volume + d)
        osd("Son " + Math.round(player.volume * 100) + " %")
    }
    function toggleMute() {
        player.toggleMute()
        osd(player.muted ? "Son coupé" : "Son " + Math.round(player.volume * 100) + " %")
    }
    readonly property var speeds: [0.5, 0.75, 1, 1.25, 1.5, 2]
    function speedLabel(s) { return String(s).replace(".", ",") + "×" }
    function setSpeed(s) { player.setRate(s); osd("Vitesse " + speedLabel(s)) }
    function speedStep(dir) {
        let i = speeds.indexOf(player.rate)
        if (i < 0) i = 2
        setSpeed(speeds[Math.max(0, Math.min(speeds.length - 1, i + dir))])
    }
    // « Episode suivant » : 30 s avant la fin d'un episode de plus de 5 min, si la suite existe
    property var upNextInfo: null
    property bool upNextDismissed: false
    readonly property int upNextLead: 30000
    readonly property bool upNextOn: !!upNextInfo && !upNextDismissed && !player.loop && !pip
                                     && player.duration > 300000 && player.duration - smoothTime <= upNextLead
                                     && (player.state === "playing" || player.state === "paused")
    readonly property real upNextFill: clamp(0, 1 - (player.duration - smoothTime) / upNextLead, 1)
    function playNext() {
        if (!upNextInfo) return
        const p = upNextInfo.path
        upNextInfo = null
        player.open(p)
        wake()
    }
    function toggleLoop() { player.setLoop(!player.loop); osd(player.loop ? "Lecture en boucle" : "Boucle désactivée") }
    function toggleFull() { setFull(!fenetre.fullScreen) }
    function setFull(on) {
        if (on === fenetre.fullScreen) return
        windowMorph(function() { fenetre.setFullScreen(on) })
    }
    function togglePip() { setPip(!fenetre.pip) }
    function setPip(on) {
        if (on === fenetre.pip) return
        closeMenus()
        windowMorph(function() { fenetre.setPip(on, va) })
    }

    // ---------- plein ecran / image dans l'image : l'image passe de son ancien cadre au nouveau (MOTION.md 3.13) ----------
    // La fenetre change de taille d'un coup (Windows ne sait pas l'animer sans saccade) ; ce qui bouge, c'est
    // l'image : a la 1re image apres le changement, elle est exactement ou elle etait a l'ecran, puis rejoint
    // sa place sur ressort. Ref. macOS « Enter Full Screen » (la fenetre grandit jusqu'a l'ecran, fond noir) ;
    // retour de l'image dans l'image d'iOS/macOS. Translation + echelle UNIFORME : l'image n'est jamais deformee.
    readonly property var win: pv.Window.window
    property rect morphFrom: Qt.rect(0, 0, 0, 0)    // rectangle video a l'ecran avant le changement
    property bool morphing: false                    // controles caches pendant le changement
    property bool morphArmed: false                  // en attente du nouveau cadre de fenetre
    readonly property real morphP: morphSpring.value // 0 = ancien cadre, 1 = place finale
    readonly property real m_sRaw: (morphFrom.width > 0 && videoRect.width > 0) ? morphFrom.width / videoRect.width : 1
    // Fenetre qui RETRECIT (sortie du plein ecran) : l'ancien cadre deborde de la nouvelle fenetre, l'image
    // partirait zoomee et coupee. On part au plus de « l'image remplit la fenetre », centree, puis elle se pose.
    readonly property real m_cover: (videoRect.width > 0 && videoRect.height > 0)
                                    ? Math.max(pv.width / videoRect.width, pv.height / videoRect.height) : 1
    readonly property bool m_clamp: m_sRaw > m_cover
    readonly property real m_s0: m_clamp ? m_cover : m_sRaw
    readonly property real m_tx0: !(win && morphFrom.width > 0) ? 0
                                  : m_clamp ? (pv.width - videoRect.width * m_s0) / 2 - videoRect.x * m_s0
                                  : morphFrom.x - win.x - videoRect.x * m_s0
    readonly property real m_ty0: !(win && morphFrom.width > 0) ? 0
                                  : m_clamp ? (pv.height - videoRect.height * m_s0) / 2 - videoRect.y * m_s0
                                  : morphFrom.y - win.y - videoRect.y * m_s0
    readonly property real morphScale: 1 + (m_s0 - 1) * (1 - morphP)
    readonly property real morphX: m_tx0 * (1 - morphP)
    readonly property real morphY: m_ty0 * (1 - morphP)
    SpringValue {
        id: morphSpring
        duration: Motion.morphDur
        value: 1; target: 1
        onSettled: if (pv.morphing && target === 1) { pv.morphing = false; pv.wake() }
    }
    function windowMorph(apply) {
        if (Motion.reduced || !win || fenetre.headless) { apply(); wake(); return }
        // ou est l'image MAINTENANT (peut etre en plein vol si on rappuie) : c'est le depart
        const vr = videoRect, s = morphScale
        morphArmed = false
        morphFrom = Qt.rect(win.x + vr.x * s + morphX, win.y + vr.y * s + morphY, vr.width * s, vr.height * s)
        morphSpring.snap(0)            // identite a l'ecran tant que la fenetre n'a pas change
        morphing = true
        // 11/12 : plus d'attente. Attendre l'effacement des controles (100 ms) laissait l'image figee puis
        // la faisait sauter (« saccade » a l'entree comme a la sortie) : les controles disparaissent dans
        // la meme image (voir Fade : 0 ms pendant le morph) et la fenetre change tout de suite.
        morphArmed = true; morphFallback.restart(); apply()
    }
    // filet : si la fenetre ne change pas (deja dans l'etat voulu), on termine quand meme
    Timer { id: morphFallback; interval: 400; onTriggered: pv.morphGo() }
    function morphGo() {
        if (!morphArmed) return
        morphArmed = false
        morphFallback.stop()
        morphSpring.target = 1
    }
    // le nouveau cadre arrive : l'image part de l'ancien (la liaison suit la geometrie en direct)
    onWidthChanged: if (morphArmed) morphGo()
    onHeightChanged: if (morphArmed) morphGo()

    readonly property bool hoverControls: playGlass.hovered || optGlass.hovered || topGlass.hovered || timeline.hovered
                                          || backBtn.hovered || subMenu.hovered || audMenu.hovered || moreMenu.hovered
                                          || volBubble.hovered || toast.hovered || upNext.hovered || pipGlass.hovered || pipExit.hovered
                                          || pipClose.hovered || pipTuck.hovered
    Timer {
        id: idle
        interval: Motion.idleDelay
        onTriggered: {
            if (player.playing && pv.openMenu === "" && !volBubble.open && !pv.hoverControls && !timeline.scrubbing)
                pv.uiShown = false
            else if (pv.hoverControls || pv.openMenu !== "") restart()
        }
    }
    Connections {
        target: player
        function onStateChanged() {
            if (!player.playing) pv.uiShown = true; else idle.restart()
            // fin de l'episode, suite non refusee : on enchaine (comme Netflix quand le bouton est plein)
            if (player.state === "ended" && pv.upNextInfo && !pv.upNextDismissed && !player.loop && player.duration > 300000)
                pv.playNext()
        }
        function onTimeChanged() {
            pv.smoothTime = player.time; clock.base = player.time; clock.t = 0
            if (pv.upNextDismissed && player.duration - player.time > pv.upNextLead + 2000) pv.upNextDismissed = false   // retour en arriere
            // saut ailleurs que la position de reprise : le toast n'a plus de sens
            if (pv.toastShown && (player.time < pv.toastAt - 1500 || player.time > pv.toastAt + Motion.toastHold + 2000))
                pv.toastShown = false
        }
        function onResumed(ms) { pv.toastAt = ms; pv.toastShown = true; toastTimer.restart() }
        function onNotice(t) { pv.osd(t) }
        function onMediaChanged() {
            pv.openMenu = ""; pv.toastShown = false; pv.smoothTime = 0
            pv.upNextDismissed = false
            pv.upNextInfo = player.source ? medialib.nextEpisode(player.source) : null
        }
    }
    // temps lisse entre deux releves de VLC (barre fluide)
    FrameAnimation {
        id: clock
        property real base: 0
        property real t: 0
        running: player.state === "playing" && pv.visible && (pv.uiShown || pv.pip)
        onTriggered: {
            t += frameTime * 1000 * player.rate
            pv.smoothTime = Math.min(base + Math.min(t, 400), player.duration)
        }
    }

    // ---------- fond : video + voiles (c'est ce que le verre floute) ----------
    Rectangle { anchors.fill: parent; color: Theme.player }
    Item {
        id: backdrop
        anchors.fill: parent
        Item {
            id: stage
            x: pv.videoRect.x; y: pv.videoRect.y
            width: pv.videoRect.width; height: pv.videoRect.height
            VideoOutput {
                id: vo
                anchors.fill: parent
                fillMode: VideoOutput.Stretch
                Component.onCompleted: videoBridge.attachSink(vo.videoSink)
            }
            // video HDR (PQ/HLG) : conversion vers l'ecran SDR par la table 3D de Qt (sinon image delavee)
            // pixels physiques occupes a l'ecran, et taille du calque : la source entiere (au plus 2,5x l'ecran)
            readonly property real pxr: Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1
            readonly property size dst: Qt.size(Math.max(1, Math.round(width * pxr)), Math.max(1, Math.round(height * pxr)))
            readonly property size src: Qt.size(Math.min(player.videoWidth, Math.ceil(dst.width * 2.5)),
                                                Math.min(player.videoHeight, Math.ceil(dst.height * 2.5)))
            // source nettement plus grande que sa place (4K sur 1080p) : reduction Lanczos par le shader
            readonly property bool downscale: player.videoWidth > dst.width * 1.25 || player.videoHeight > dst.height * 1.25
            layer.enabled: player.hdrLut !== "" || downscale || player.yuvFix.length > 0
            layer.textureSize: downscale ? src : Qt.size(0, 0)
            // HDR : calque en flottant, le signal PQ 10 bits n'est pas re-quantifie en 8 bits avant la table 3D
            // (mesure : bandes et noirs bouches dans les degrades sombres en RGBA8)
            layer.format: player.hdrLut !== "" ? ShaderEffectSource.RGBA16F : ShaderEffectSource.RGBA8
            layer.effect: VideoEffect {
                lutSource: player.hdrLut
                fix: player.yuvFix
                srcSize: stage.downscale ? stage.src : stage.dst
                dstSize: stage.dst
                downscale: stage.downscale
            }
        }
        Item {
            anchors.fill: parent
            opacity: pv.pip ? 0 : uiLayer.opacity
            Rectangle {
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                height: 110
                gradient: Gradient {
                    GradientStop { position: 0; color: "#61000000" }
                    GradientStop { position: 1; color: "#00000000" }
                }
            }
            Rectangle {
                anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                height: pv.narrow ? 230 : 200
                gradient: Gradient {
                    GradientStop { position: 0; color: "#00000000" }
                    GradientStop { position: 0.55; color: "#47000000" }
                    GradientStop { position: 1; color: "#8C000000" }
                }
            }
        }
    }

    // ---------- souris sur l'image : clic = pause, double-clic = plein ecran, glisser = deplacer ----------
    MouseArea {
        id: videoMouse
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton
        cursorShape: pv.uiShown ? Qt.ArrowCursor : Qt.BlankCursor
        property point pressPos
        property bool moved: false
        onPressed: function(m) { pressPos = Qt.point(m.x, m.y); moved = false; if (pv.pip) pv.pipPress() }
        onReleased: if (pv.pip && moved) pv.pipRelease()
        onPositionChanged: function(m) {
            // reveil sur l'evenement souris lui-meme (meme image), le HoverHandler du bas couvre les controles
            if (!pressed && (Math.abs(m.x - wakeHover.last.x) > 0.5 || Math.abs(m.y - wakeHover.last.y) > 0.5)) {
                wakeHover.last = Qt.point(m.x, m.y); pv.wake()
            }
            if (pressed && !moved && (Math.abs(m.x - pressPos.x) > 4 || Math.abs(m.y - pressPos.y) > 4)) {
                moved = true
                clickTimer.stop()
                // agrandie : seulement depuis la bande du haut, un clic qui glisse sur l'image ne la rapetisse pas
                if (!fenetre.fullScreen && !pv.pip && (!fenetre.maximized || pressPos.y < 80)) fenetre.startMove()
            }
            if (pressed && moved && pv.pip) pv.pipDrag()
        }
        // reponse immediate (des la 1re image) : le clic met en pause tout de suite, sans attendre 220 ms de
        // savoir si un 2e clic suit ; le double-clic annule ce 1er clic et bascule le plein ecran.
        // Ref. lecteur web de YouTube (meme compromis : pause immediate, double-clic = plein ecran sans pause).
        property bool firstToggled: false
        onClicked: {
            firstToggled = false
            if (moved) return
            if (pv.pip && pv.pipStashed) { pv.pipUnstash(); return }     // clic sur la languette : elle ressort
            if (pv.openMenu !== "") { pv.closeMenus(); return }
            if (player.state === "error") return
            pv.togglePlay()
            firstToggled = true
            clickTimer.restart()
        }
        onDoubleClicked: {
            if (firstToggled && clickTimer.running) player.togglePause()
            firstToggled = false
            clickTimer.stop()
            if (!pv.pip) pv.toggleFull()
        }
        onWheel: function(w) {
            const d = w.angleDelta.y !== 0 ? w.angleDelta.y : w.angleDelta.x
            if (d !== 0) pv.volumeBy(d > 0 ? 0.05 : -0.05)
        }
    }
    Timer { id: clickTimer; interval: Qt.styleHints.mouseDoubleClickInterval + 50 }      // fenetre du double-clic (le 1er clic a deja agi)

    // ---------- sous-titres texte (dessines par l'appli ; ASS et images : incrustes par VLC) ----------
    Item {
        id: subs
        anchors.fill: parent
        // apparition / disparition SECHES, comme Netflix (09/12 : « ya pas besoin » d'animation in/out)
        visible: player.subtitleText !== "" && !pv.hideForZoom
        // facon Netflix web (choix du 09/12) : 5,2 % de la hauteur de l'ecran, gras, halo noir flou sans decalage,
        // bas du bloc a 90 % de l'ecran (meme sur les films a bandes noires, comme Netflix)
        readonly property real fontPx: Math.round(Math.max(18, pv.height * 0.052) * (pv.pip ? 0.85 : 1))
        readonly property real restBottom: pv.height * 0.90
        readonly property bool uiUp: pv.uiShown && !pv.pip && !pv.hideForZoom
        // au-dessus des controles (rangee du bas ou timeline en fenetre etroite) et du toast « Reprise » s'il est la
        readonly property real aboveControls: Math.min(timeline.y, playGlass.y) - 16
        readonly property real aboveToast: toast.y - 16
        readonly property real bottomY: {
            let b = restBottom
            if (uiUp) b = Math.min(b, aboveControls)
            if (uiUp && pv.toastShown) b = Math.min(b, aboveToast)
            return b
        }
        // seul le bas du bloc glisse quand les controles ou le toast apparaissent (sp-smooth 0,25 s) ;
        // un changement de nombre de lignes reste instantane (sinon le texte « monte » a chaque phrase)
        property real animBottom: bottomY
        Behavior on animBottom {
            enabled: !Motion.reduced
            SpringAnimation { spring: Motion.smoothSpring; damping: Motion.smoothDamping; epsilon: Motion.epsilon }
        }
        // texte incruste dans l'image (generique, lieu) : la replique monte si ce texte occupe la place qu'elle
        // prendrait au repos. Place au repos = bloc de deux lignes, toute la largeur du texte, pose a restBottom,
        // ramenee en fractions de l'image (peut deborder dans une bande noire : rien a eviter la). Meme rectangle
        // pour toutes les repliques : une sequence de generique ne fait pas monter l'une et descendre l'autre.
        FontMetrics { id: subFm; font: subText.font }
        readonly property bool burnTop: {
            const z = player.subtitleZones
            const vr = pv.videoRect
            if (!z || z.length === 0 || vr.width <= 0 || vr.height <= 0) return false
            const x0 = subText.x, x1 = subText.x + subText.width
            const y1 = subs.restBottom, y0 = y1 - 2 * subFm.height
            return player.zonesHit(z, (x0 - vr.x) / vr.width, (y0 - vr.y) / vr.height,
                                   (x1 - vr.x) / vr.width, (y1 - vr.y) / vr.height)
        }
        Text {
            id: subText
            objectName: "subText"
            width: Math.min(pv.width * 0.8, pv.width - 2 * pv.sideM)
            x: (pv.width - width) / 2
            y: (player.subtitleTop || subs.burnTop) ? pv.videoRect.y + pv.videoRect.height * 0.06 : subs.animBottom - height
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            textFormat: Text.StyledText
            text: player.subtitleText
            color: "white"
            // Inter 600, taille optique 28 : la police libre la plus proche de Netflix Sans « bolder » du lecteur
            // web (recouvrement 80 % sur captures reelles, cf. _captures/soustitres/comparaison-polices.png, 09/12)
            font.family: "Inter"
            font.variableAxes: { "opsz": 28 }
            font.pixelSize: subs.fontPx
            font.weight: 600
            lineHeight: 1.0
            layer.enabled: true
            layer.effect: MultiEffect {
                shadowEnabled: true
                shadowColor: "black"
                shadowOpacity: 1
                blurMax: 14
                shadowBlur: 0.5
                shadowHorizontalOffset: 0
                shadowVerticalOffset: 0
                autoPaddingEnabled: true
            }
        }
    }

    // ---------- interface ----------
    Item {
        id: uiLayer
        objectName: "uiLayer"
        anchors.fill: parent
        visible: !pv.pip
        enabled: pv.controlsUp
        // 3.1 : entree 200 ms e-out, masquage auto 300 ms e-inout ; zoom / plein ecran : sortie en 100 ms
        Fade {
            target: uiLayer; on: pv.controlsUp
            durationFor: function(on) { return on ? Motion.controlsIn : pv.morphing ? 0 : pv.hideForZoom ? Motion.press : Motion.controlsOut }
        }

        // haut : titre a gauche, capsule PiP + plein ecran, boutons de fenetre
        Item {
            id: backBtn
            objectName: "backBtn"
            readonly property bool hovered: backMa.containsMouse
            PressScale { target: backBtn; pressed: backMa.pressed; depth: 0.97 }
            x: pv.sideM; y: 18
            height: 44
            width: Math.min(4 + 22 + 6 + backTitle.implicitWidth + 10, pv.width * 0.46)
            Rectangle {
                anchors.fill: parent; radius: 22; color: "white"
                opacity: backMa.containsMouse ? 0.08 : 0
                Behavior on opacity { NumberAnimation { duration: Motion.fast; easing.type: Easing.BezierSpline; easing.bezierCurve: Motion.eOut } }
            }
            Row {
                id: backRow
                x: 4; height: parent.height; spacing: 6
                Icon { name: "chev"; width: 22; height: 22; anchors.verticalCenter: parent.verticalCenter }
                Label {
                    anchors.verticalCenter: parent.verticalCenter
                    id: backTitle
                    width: backBtn.width - 4 - 22 - 6 - 10
                    text: player.title
                    weight: 600
                    font.letterSpacing: -0.075
                    style: Text.Raised
                    styleColor: "#59000000"
                }
            }
            MouseArea {
                id: backMa
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: pv.homeRequested()
            }
            Accessible.role: Accessible.Button
            Accessible.name: "Retour à la bibliothèque"
        }

        Row {
            id: topRight
            anchors.right: parent.right
            anchors.rightMargin: winButtons.visible ? 8 : pv.sideM
            y: 18
            spacing: 12
            Glass {
                id: topGlass
                objectName: "topGlass"
                backdrop: backdrop
                active: uiLayer.opacity > 0
                materialize: pv.mat
                scale: pv.capsuleScale
                width: 4 + 40 + 2 + 40 + 4; height: 48
                Row {
                    x: 4; y: 4; spacing: 2
                    IconButton { glass: topGlass; icon: "pip"; accessibleName: "Image dans l’image"; onClicked: pv.togglePip() }
                    IconButton {
                        glass: topGlass
                        icon: fenetre.fullScreen ? "fullexit" : "full"
                        accessibleName: fenetre.fullScreen ? "Quitter le plein écran (Échap)" : "Plein écran (F)"
                        onClicked: pv.toggleFull()
                    }
                }
            }
            WindowButtons { id: winButtons; inFullScreen: false; anchors.verticalCenter: topGlass.verticalCenter }
        }

        // message en haut a droite, sous la capsule (MOTION.md 3.8)
        Item {
            id: osdBox
            property bool on: false
            parent: pv                       // hors des commandes : visible meme quand elles sont masquees
            z: 60
            visible: !pv.pip
            anchors.right: parent.right
            anchors.rightMargin: pv.sideM
            // sous la capsule quand les commandes sont la, sinon tout en haut a droite
            y: pv.controlsUp ? 18 + 48 + 12 : 22
            width: osdLabel.implicitWidth; height: osdLabel.implicitHeight
            property real dy: -4
            transform: Translate { y: osdBox.dy }
            Fade { target: osdBox; on: osdBox.on; inDuration: Motion.fast; outDuration: Motion.slow }
            Fade { target: osdBox; property: "dy"; on: osdBox.on; onValue: 0; offValue: -4; motion: true
                   inDuration: Motion.base; outDuration: Motion.slow }
            Label {
                id: osdLabel
                weight: 600
                tabular: true
                style: Text.Raised
                styleColor: "#80000000"
            }
        }

        // toast de reprise (MOTION.md 3.9)
        Glass {
            id: toast
            objectName: "toast"
            backdrop: backdrop
            active: pv.toastShown || opacity > 0
            x: pv.sideM
            y: pv.height - (pv.narrow ? 132 : 96) - height
            height: 44
            width: toastRow.implicitWidth + 18 + 6
            visible: opacity > 0.001
            Fade { target: toast; on: pv.toastShown; inDuration: Motion.base; outDuration: Motion.slow }
            // arrivee sur ressort (MOTION.md 3.9) : monte de 8 px, le verre se materialise, 96 % -> 100 %
            readonly property real arrive: Motion.reduced ? 1 : toastSpring.value
            materialize: arrive
            scale: Motion.materializeScale + (1 - Motion.materializeScale) * arrive
            transformOrigin: Item.Left
            transform: Translate { y: 8 * (1 - toast.arrive) }
            SpringValue { id: toastSpring; duration: Motion.springDur / 1000; target: pv.toastShown ? 1 : 0 }
            Row {
                id: toastRow
                x: 18; height: parent.height; spacing: 14
                Label {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Reprise à " + pv.fmt(pv.toastAt)
                    tabular: true
                    font.pixelSize: 14
                    weight: 500
                }
                Item {
                    id: restartBtn
                    anchors.verticalCenter: parent.verticalCenter
                    width: rlab.implicitWidth + 28; height: 36
                    PressScale { target: restartBtn; pressed: rma.pressed; depth: 0.96 }
                    Rectangle {
                        anchors.fill: parent; radius: 18; color: "white"
                        opacity: rma.containsMouse ? 0.22 : 0.14
                        Behavior on opacity { NumberAnimation { duration: Motion.fast } }
                    }
                    Label { id: rlab; anchors.centerIn: parent; text: "Recommencer"; font.pixelSize: 14; weight: 600 }
                    MouseArea {
                        id: rma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onClicked: { player.restart(); pv.toastShown = false }
                    }
                }
            }
        }

        // « Episode suivant » (facon lecteur web Netflix, 11/12) : 30 s avant la fin, en bas a droite,
        // « Regarder le generique » + bouton blanc qui se remplit ; plein = fin de l'episode = on enchaine.
        Item {
            id: upNext
            objectName: "upNext"
            parent: pv                       // visible meme commandes masquees
            z: 55
            readonly property bool hovered: creditsMa.containsMouse || nextMa.containsMouse
            visible: opacity > 0.001 && !pv.pip
            // taille liee a l'ecran, comme Netflix (texte ~1,1 % de la largeur : 21 px en 1080p)
            readonly property real fs: pv.clamp(15, pv.width * 0.011, 26)
            width: upRow.implicitWidth; height: Math.round(fs * 2.75)
            x: pv.width - pv.sideM - width
            // au-dessus de la rangee du bas quand elle est la, sinon pres du bord
            y: pv.height - height - (pv.controlsUp ? (pv.narrow ? 132 : 96) : pv.botM + 12)
            Behavior on y { enabled: !Motion.reduced; SpringAnimation { spring: Motion.smoothSpring; damping: Motion.smoothDamping; epsilon: Motion.epsilon } }
            Fade { target: upNext; on: pv.upNextOn && !pv.hideForZoom && !pv.morphing; inDuration: Motion.base; outDuration: Motion.slow }
            readonly property real arrive: Motion.reduced ? 1 : upSpring.value
            scale: Motion.materializeScale + (1 - Motion.materializeScale) * arrive
            transformOrigin: Item.Right
            transform: Translate { y: 8 * (1 - upNext.arrive) }
            SpringValue { id: upSpring; duration: Motion.springDur / 1000; target: pv.upNextOn ? 1 : 0 }
            Row {
                id: upRow
                height: parent.height; spacing: 12
                Item {
                    id: creditsBtn
                    width: clab.implicitWidth + upNext.fs * 2.6; height: parent.height
                    PressScale { target: creditsBtn; pressed: creditsMa.pressed; depth: 0.96 }
                    Rectangle {
                        anchors.fill: parent; radius: height / 2; color: "#6D6D6E"    // gris translucide de Netflix
                        opacity: creditsMa.containsMouse ? 0.55 : 0.7
                        Behavior on opacity { NumberAnimation { duration: Motion.fast } }
                    }
                    Label { id: clab; anchors.centerIn: parent; text: "Regarder le générique"; font.pixelSize: upNext.fs; weight: 600 }
                    MouseArea {
                        id: creditsMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onClicked: pv.upNextDismissed = true
                    }
                    Accessible.role: Accessible.Button
                    Accessible.name: "Regarder le générique"
                }
                Item {
                    id: nextBtn
                    objectName: "nextBtn"
                    width: upNext.fs * 1.4 + 8 + nlab.implicitWidth + upNext.fs * 2.6; height: parent.height
                    PressScale { target: nextBtn; pressed: nextMa.pressed; depth: 0.96 }
                    // fond blanc a 55 %, rempli de blanc plein au rythme du temps restant
                    Rectangle { anchors.fill: parent; radius: height / 2; color: "white"; opacity: nextMa.containsMouse ? 0.7 : 0.55 }
                    Item {
                        width: parent.width * pv.upNextFill; height: parent.height
                        clip: true
                        Rectangle { width: nextBtn.width; height: nextBtn.height; radius: height / 2; color: "white" }
                    }
                    Row {
                        anchors.centerIn: parent; spacing: 8
                        Icon { name: "play-dark"; width: upNext.fs * 1.4; height: width; anchors.verticalCenter: parent.verticalCenter }
                        Label { id: nlab; anchors.verticalCenter: parent.verticalCenter; text: "Épisode suivant"; color: Theme.inkText; font.pixelSize: upNext.fs; weight: 600 }
                    }
                    MouseArea {
                        id: nextMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                        onClicked: pv.playNext()
                    }
                    Accessible.role: Accessible.Button
                    Accessible.name: pv.upNextInfo ? "Épisode suivant : " + pv.upNextInfo.title : "Épisode suivant"
                }
            }
        }

        // ---------- rangee du bas ----------
        Glass {
            id: playGlass
            objectName: "playGlass"
            backdrop: backdrop
            active: uiLayer.opacity > 0
            materialize: pv.mat
            scale: pv.capsuleScale
            x: pv.sideM
            y: pv.height - pv.botM - 48
            height: 48
            width: pv.narrow ? 48 : 132
            Row {
                x: 4; y: 4; spacing: 2
                IconButton {
                    glass: playGlass; visible: !pv.narrow; icon: "back5"; iconSize: 26
                    accessibleName: "Reculer de 5 secondes"; onClicked: pv.seekBy(-5000)
                }
                IconButton {
                    id: ppBtn
                    objectName: "ppBtn"
                    glass: playGlass
                    icon: "play"; altIcon: "pause"; iconSize: 24
                    alt: player.playing
                    accessibleName: player.playing ? "Pause (Espace)" : "Lecture (Espace)"
                    onClicked: pv.togglePlay()
                }
                IconButton {
                    glass: playGlass; visible: !pv.narrow; icon: "fwd5"; iconSize: 26
                    accessibleName: "Avancer de 5 secondes"; onClicked: pv.seekBy(5000)
                }
            }
        }

        Timeline {
            id: timeline
            objectName: "timeline"
            x: pv.narrow ? pv.sideM : playGlass.x + playGlass.width + pv.gapM
            width: pv.narrow ? pv.width - 2 * pv.sideM : optGlass.x - pv.gapM - x
            y: pv.narrow ? pv.height - pv.botM - 48 - 6 - 44 + (44 - 48) / 2 : pv.height - pv.botM - 48
            duration: player.duration
            time: pv.smoothTime
            thumbSource: thumbs
            hdrLut: player.hdrLut
            onScrub: function(ms, fin) {
                pv.wake()
                pv.smoothTime = ms
                if (fin) { seekThrottle.stop(); player.seek(ms) }
                else { seekThrottle.pending = ms; if (!seekThrottle.running) seekThrottle.start() }
            }
        }
        Timer {
            id: seekThrottle
            property real pending: -1
            interval: 70
            onTriggered: if (pending >= 0) { player.seek(pending); pending = -1 }
        }

        Glass {
            id: optGlass
            objectName: "optGlass"
            backdrop: backdrop
            active: uiLayer.opacity > 0
            materialize: pv.mat
            scale: pv.capsuleScale
            x: pv.width - pv.sideM - width
            y: pv.height - pv.botM - 48
            height: 48
            width: 4 + 5 * 40 + 4 * 2 + 4
            Row {
                x: 4; y: 4; spacing: 2
                IconButton {
                    id: subBtn; glass: optGlass; icon: "cc"; expanded: pv.openMenu === "sub"
                    objectName: "subBtn"
                    accessibleName: "Sous-titres"; onClicked: pv.toggleMenu("sub")
                }
                IconButton {
                    id: audBtn; glass: optGlass; icon: "audio"; expanded: pv.openMenu === "aud"
                    objectName: "audBtn"
                    accessibleName: "Audio"; onClicked: pv.toggleMenu("aud")
                }
                IconButton {
                    id: volBtn; glass: optGlass
                    objectName: "volBtn"
                    icon: "vol"; altIcon: "mute"
                    alt: player.muted || player.volume <= 0
                    accessibleName: "Couper le son (M)"
                    onClicked: pv.toggleMute()
                }
                // boucle visible d'un coup d'oeil (11/12) : pastille blanche et trace sombre quand elle est active
                IconButton {
                    id: loopBtn; glass: optGlass
                    objectName: "loopBtn"
                    icon: "loop"; altIcon: "loop-on"; on: player.loop
                    alt: player.loop
                    accessibleName: player.loop ? "Lecture en boucle activée" : "Lire en boucle"
                    onClicked: pv.toggleLoop()
                }
                IconButton {
                    id: moreBtn; glass: optGlass; icon: "more"; expanded: pv.openMenu === "more"
                    objectName: "moreBtn"
                    accessibleName: "Plus d’options"; onClicked: pv.toggleMenu("more")
                }
            }
        }

        // ---------- bulles ----------
        // bande invisible de 16 px entre le bouton volume et sa bulle (MOTION.md 3.7)
        Item {
            id: volBand
            x: optGlass.x + 4 + 2 * 42
            y: optGlass.y - 14
            width: 40; height: 18
            HoverHandler { id: bandHover }
        }
        Bubble {
            id: volBubble
            objectName: "volBubble"
            readonly property bool hovered: volHover.hovered
            backdrop: backdrop
            anchorItem: volBtn
            finalRadius: 22
            // centree sur le bouton volume ; 132 px : son bord droit tombe pile sur celui de la capsule (meme marge)
            width: 132; height: 44
            x: Math.max(pv.sideM, Math.min(optGlass.x + 4 + 2 * 42 + 20 - width / 2, pv.width - pv.sideM - width))
            y: optGlass.y - 10 - height
            open: pv.openMenu === "" && !pv.pip && uiLayer.opacity > 0.5
                  && (volBtn.hovered || volHover.hovered || bandHover.hovered || pv.volDrag)
            HoverHandler { id: volHover }
            Item {
                id: vtrack
                objectName: "vtrack"
                x: 18; width: parent.width - 36; height: parent.height
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width; height: 4; radius: 2
                    color: "#40FFFFFF"
                    // piste 0..200 % (comme VLC) ; repere discret a 100 %, au-dela = amplification
                    Item {
                        width: parent.width * (player.muted ? 0 : player.volume / 2); height: parent.height; clip: true
                        Rectangle { width: vtrack.width; height: 4; radius: 2; color: Theme.ink }
                    }
                    Rectangle {
                        x: Math.round(parent.width / 2) - 1; anchors.verticalCenter: parent.verticalCenter
                        width: 2; height: 10; radius: 1
                        color: player.volume > 1 && !player.muted ? "#80000000" : "#66FFFFFF"
                    }
                }
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    preventStealing: true
                    // aimante a 100 % pour retrouver le volume normal sans viser au pixel
                    function set(x) {
                        let v = Math.max(0, Math.min(2, 2 * x / width))
                        if (Math.abs(v - 1) < 0.06) v = 1
                        player.setVolume(v)
                    }
                    onPressed: function(m) { pv.volDrag = true; set(m.x) }
                    onPositionChanged: function(m) { if (pressed) set(m.x) }
                    onReleased: pv.volDrag = false
                    onCanceled: pv.volDrag = false
                    onWheel: function(w) { pv.volumeBy(w.angleDelta.y > 0 ? 0.05 : -0.05) }
                }
                Accessible.role: Accessible.Slider
                Accessible.name: "Volume"
            }
        }

        component MenuBubble: Bubble {
            readonly property bool hovered: mh.hovered
            backdrop: pv.backdropItem      // (`backdrop: backdrop` se designait lui-meme : boucle de liaison)
            finalRadius: 18
            x: optGlass.x + optGlass.width - width
            y: optGlass.y - 10 - height
            HoverHandler { id: mh }
        }

        MenuBubble {
            id: subMenu
            objectName: "subMenu"
            anchorItem: subBtn
            open: pv.openMenu === "sub"
            width: Math.min(380, Math.max(248, subCol.implicitWidth + 12))
            height: subCol.implicitHeight + 12
            Column {
                id: subCol
                x: 6; y: 6; width: parent.width - 12
                Repeater {
                    model: player.subtitleTracks
                    MenuOption {
                        label: modelData.label; detail: modelData.detail
                        checked: modelData.key === player.subtitleTrack
                        onClicked: {
                            player.selectSubtitle(modelData.key)
                            pv.osd(modelData.key === "off" ? "Sous-titres désactivés" : "Sous-titres : " + modelData.label)
                            closeLater.restart()
                        }
                    }
                }
                Item { width: parent.width; height: 13
                    Rectangle { x: 10; y: 6; width: parent.width - 20; height: 1; color: "#1AFFFFFF" } }
                MenuOption {
                    label: "Ajouter un fichier…"; checked: false
                    onClicked: { pv.closeMenus(); pv.addSubtitleRequested() }
                }
            }
        }
        MenuBubble {
            id: audMenu
            objectName: "audMenu"
            anchorItem: audBtn
            open: pv.openMenu === "aud"
            width: Math.min(380, Math.max(248, audCol.implicitWidth + 12))
            height: audCol.implicitHeight + 12
            Column {
                id: audCol
                x: 6; y: 6; width: parent.width - 12
                Repeater {
                    model: player.audioTracks
                    MenuOption {
                        label: modelData.label; detail: modelData.detail
                        checked: modelData.id === player.audioTrack
                        onClicked: {
                            player.selectAudio(modelData.id)
                            pv.osd("Audio : " + modelData.label)
                            closeLater.restart()
                        }
                    }
                }
                MenuOption {
                    visible: player.audioTracks.length === 0
                    label: "Aucune piste audio"; checked: false; enabled: false
                }
            }
        }
        MenuBubble {
            id: moreMenu
            objectName: "moreMenu"
            anchorItem: moreBtn
            open: pv.openMenu === "more"
            width: 248
            height: moreCol.implicitHeight + 12
            Column {
                id: moreCol
                x: 6; y: 6; width: parent.width - 12
                Item {
                    width: parent.width; height: 6 + 18 + 4
                    Label { x: 34; y: 6; text: "Vitesse"; font.pixelSize: 13; weight: 600; color: Theme.faint }
                }
                Item {
                    width: parent.width; height: 2 + 34 + 6
                    Row {
                        id: speedRow
                        x: 4; y: 2; spacing: 2
                        readonly property real cell: (parent.width - 8 - 5 * 2) / 6
                        Repeater {
                            model: pv.speeds
                            Item {
                                width: speedRow.cell; height: 34
                                readonly property bool on: Math.abs(player.rate - modelData) < 0.001
                                Rectangle {
                                    anchors.fill: parent; radius: 10
                                    color: parent.on ? Theme.ink : "white"
                                    opacity: parent.on ? 1 : (sma.containsMouse ? 0.10 : 0)
                                }
                                Label {
                                    anchors.centerIn: parent
                                    text: pv.speedLabel(modelData)
                                    tabular: true
                                    font.pixelSize: 13; weight: 600
                                    color: parent.on ? Theme.inkText : Theme.ink
                                }
                                MouseArea { id: sma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                            onClicked: pv.setSpeed(modelData) }
                                Accessible.role: Accessible.RadioButton
                                Accessible.name: "Vitesse " + pv.speedLabel(modelData)
                            }
                        }
                    }
                }
                Item { width: parent.width; height: 13
                    Rectangle { x: 10; y: 6; width: parent.width - 20; height: 1; color: "#1AFFFFFF" } }
                MenuOption { label: "Revenir au début"; checked: false
                             onClicked: { player.seek(0); pv.smoothTime = 0; closeLater.restart() } }
            }
        }
        Timer { id: closeLater; interval: Motion.bubbleCloseAfterChoice; onTriggered: pv.closeMenus() }
    }

    // ---------- image dans l'image : deplacement facon iPhone ----------
    // Ref. image dans l'image d'iOS : la fenetre suit le doigt, puis au lacher elle file avec son elan
    // (projection WWDC18 « Designing Fluid Interfaces » : deceleration de UIScrollView, 0,998 par ms)
    // vers le cran le plus proche. Elle ne vit que sur les bords : 18 crans en haut et en bas, 12 sur les cotes.
    // Lancee au-dela d'un bord lateral, elle se range : il ne reste qu'une languette, le son continue.
    property bool pipStashed: false
    property int pipSide: 1                              // -1 gauche, 1 droite
    readonly property int pipTab: 26                     // largeur de la languette
    readonly property int pipMargin: 16
    readonly property int pipStepsLong: 18
    readonly property int pipStepsShort: 12
    property bool pipDragging: false
    property var pipGrab: [0, 0]
    property var pipStart: [0, 0]
    property var pipSamples: []
    onPipChanged: { pipStashed = false; pipDragging = false; pipSide = 1 }
    SpringValue { id: pipSX; duration: 0.5; bounce: 0.12; onValueChanged: Qt.callLater(pv.pipApply) }
    SpringValue { id: pipSY; duration: 0.5; bounce: 0.12; onValueChanged: Qt.callLater(pv.pipApply) }
    function pipApply() { if (pv.pip && !pipDragging) fenetre.moveTo(pipSX.value, pipSY.value) }
    function pipBounds(w, h) {
        const a = fenetre.workArea(), m = pipMargin
        return { x0: a[0] + m, x1: a[0] + a[2] - w - m, y0: a[1] + m, y1: a[1] + a[3] - h - m,
                 left: a[0], right: a[0] + a[2] }
    }
    // elastique au-dela d'une limite (UIScrollView : 1 - 1 / (d * 0,55 / dim + 1))
    function pipRubber(v, lo, hi) {
        const dim = 140, rb = function(d) { return (1 - 1 / (d * 0.55 / dim + 1)) * dim }
        if (v < lo) return lo - rb(lo - v)
        if (v > hi) return hi + rb(v - hi)
        return v
    }
    function pipPress() {
        const g = fenetre.geometry()
        pipSX.snap(g[0]); pipSY.snap(g[1])               // attrape la fenetre en plein vol
        pipGrab = fenetre.cursor(); pipStart = [g[0], g[1]]
        pipSamples = []
    }
    function pipDrag() {
        const c = fenetre.cursor(), g = fenetre.geometry(), b = pipBounds(g[2], g[3])
        if (!pipDragging) { pipDragging = true; pipStashed = false }
        const x = pipRubber(pipStart[0] + c[0] - pipGrab[0], b.left - g[2] + pipTab, b.right - pipTab)
        const y = pipRubber(pipStart[1] + c[1] - pipGrab[1], b.y0, b.y1)
        fenetre.moveTo(x, y)
        const now = Date.now(), s = pipSamples.filter(function(p) { return now - p[0] < 100 })
        s.push([now, x, y]); pipSamples = s
    }
    function pipRelease() {
        pipDragging = false
        const g = fenetre.geometry(), w = g[2], h = g[3], b = pipBounds(w, h), s = pipSamples
        let vx = 0, vy = 0
        if (s.length > 1 && s[s.length - 1][0] - s[0][0] > 8) {
            const dt = (s[s.length - 1][0] - s[0][0]) / 1000
            vx = (s[s.length - 1][1] - s[0][1]) / dt; vy = (s[s.length - 1][2] - s[0][2]) / dt
        }
        const k = 0.998 / (1 - 0.998) / 1000                // ou la fenetre s'arreterait seule
        const px = g[0] + vx * k, py = g[1] + vy * k
        if (px + w / 2 < b.left) { pipGoStash(-1, py, vx, vy); return }
        if (px + w / 2 > b.right) { pipGoStash(1, py, vx, vy); return }
        let best = null, bd = 1e12
        for (let i = 0; i < pipStepsLong; i++) {
            const x = b.x0 + (b.x1 - b.x0) * i / (pipStepsLong - 1)
            for (const y of [b.y0, b.y1]) {
                const d = (x - px) * (x - px) + (y - py) * (y - py)
                if (d < bd) { bd = d; best = [x, y] }
            }
        }
        for (let j = 1; j < pipStepsShort - 1; j++) {
            const y = b.y0 + (b.y1 - b.y0) * j / (pipStepsShort - 1)
            for (const x of [b.x0, b.x1]) {
                const d = (x - px) * (x - px) + (y - py) * (y - py)
                if (d < bd) { bd = d; best = [x, y] }
            }
        }
        pipStashed = false
        pipSide = best[0] + w / 2 < (b.left + b.right) / 2 ? -1 : 1
        pipFly(best[0], best[1], vx, vy)
    }
    function pipStepY(y, b) {                            // cran vertical le plus proche
        const n = pipStepsShort - 1
        return b.y0 + (b.y1 - b.y0) * Math.round(Math.max(0, Math.min(1, (y - b.y0) / Math.max(1, b.y1 - b.y0))) * n) / n
    }
    function pipGoStash(side, py, vx, vy) {
        const g = fenetre.geometry(), b = pipBounds(g[2], g[3])
        pipSide = side; pipStashed = true
        pipFly(side < 0 ? b.left - g[2] + pipTab : b.right - pipTab, pipStepY(py, b), vx, vy)
    }
    function pipStash() {
        const g = fenetre.geometry()
        pipGoStash(pipSide, g[1], 0, 0)
    }
    function pipUnstash() {
        const g = fenetre.geometry(), b = pipBounds(g[2], g[3])
        pipStashed = false
        pipFly(pipSide < 0 ? b.x0 : b.x1, pipStepY(g[1], b), 0, 0)
    }
    function pipFly(x, y, vx, vy) {
        const g = fenetre.geometry()
        pipSX.snap(g[0]); pipSY.snap(g[1])
        pipSX.velocity = vx; pipSY.velocity = vy
        pipSX.target = x; pipSY.target = y
    }

    // fenetre rangee : la languette (verre sur l'image floutee, chevron vers l'interieur)
    Item {
        id: stashVeil
        anchors.fill: parent
        visible: pv.pip && opacity > 0
        Fade { target: stashVeil; on: pv.pip && pv.pipStashed }
        // languette d'iOS : l'image tres floutee et assombrie, seul le chevron est net
        MultiEffect {
            anchors.fill: parent
            source: stashVeil.visible ? backdrop : null
            blurEnabled: true; blur: 1; blurMax: 64; blurMultiplier: 1
            saturation: -0.1
        }
        Rectangle { anchors.fill: parent; color: "#66000000" }
        Icon {
            name: "chev"
            width: 22; height: 22
            rotation: pv.pipSide < 0 ? 180 : 0
            x: pv.pipSide < 0 ? parent.width - pv.pipTab + (pv.pipTab - width) / 2 : (pv.pipTab - width) / 2
            anchors.verticalCenter: parent.verticalCenter
        }
    }

    // ---------- image dans l'image : commandes reduites ----------
    Item {
        id: pipLayer
        anchors.fill: parent
        visible: pv.pip
        enabled: pv.uiShown && !pv.morphing && !pv.pipStashed && !pv.pipDragging
        Fade {
            target: pipLayer; on: pv.uiShown && !pv.morphing && !pv.pipStashed && !pv.pipDragging
            durationFor: function(on) { return on ? Motion.controlsIn : pv.morphing ? 0 : Motion.controlsOut }
        }
        Glass {
            id: pipGlass
            backdrop: backdrop
            active: pv.pip && pipLayer.opacity > 0
            anchors.centerIn: parent
            height: 48
            width: 132
            Row {
                x: 4; y: 4; spacing: 2
                IconButton { glass: pipGlass; icon: "back5"; iconSize: 26; accessibleName: "Reculer de 5 secondes"; onClicked: pv.seekBy(-5000) }
                IconButton { glass: pipGlass; icon: "play"; altIcon: "pause"; iconSize: 24; alt: player.playing
                             accessibleName: "Lecture ou pause"; onClicked: pv.togglePlay() }
                IconButton { glass: pipGlass; icon: "fwd5"; iconSize: 26; accessibleName: "Avancer de 5 secondes"; onClicked: pv.seekBy(5000) }
            }
        }
        Glass {
            id: pipExit
            objectName: "pipExit"
            backdrop: backdrop
            active: pv.pip && pipLayer.opacity > 0
            anchors.right: parent.right; anchors.top: parent.top
            anchors.margins: 10
            width: 48; height: 48
            IconButton { x: 4; y: 4; glass: pipExit; icon: "pipexit"; accessibleName: "Revenir à la fenêtre"; onClicked: pv.togglePip() }
        }
        // fermer (en haut a gauche, comme l'image dans l'image de macOS) : la position est gardee pour reprendre
        Glass {
            id: pipClose
            backdrop: backdrop
            active: pv.pip && pipLayer.opacity > 0
            anchors.left: parent.left; anchors.top: parent.top
            anchors.margins: 10
            width: 48; height: 48
            IconButton { x: 4; y: 4; glass: pipClose; icon: "close"; accessibleName: "Fermer"; onClicked: fenetre.close() }
        }
        // ranger contre le bord le plus proche (meme geste que lancer la fenetre hors de l'ecran)
        Glass {
            id: pipTuck
            backdrop: backdrop
            active: pv.pip && pipLayer.opacity > 0
            anchors.verticalCenter: parent.verticalCenter
            x: pv.pipSide < 0 ? 10 : parent.width - width - 10
            width: 40; height: 48
            IconButton { x: 0; y: 4; width: 40; glass: pipTuck; icon: "chev"; iconSize: 20
                         rotation: pv.pipSide < 0 ? 0 : 180
                         accessibleName: "Ranger sur le côté"; onClicked: pv.pipStash() }
        }
        Rectangle {
            anchors.left: parent.left; anchors.bottom: parent.bottom
            height: 3
            width: parent.width * (player.duration > 0 ? pv.smoothTime / player.duration : 0)
            color: Theme.ink
        }
    }

    // ---------- fichier illisible ----------
    Column {
        anchors.centerIn: parent
        spacing: 16
        visible: player.state === "error"
        Label { anchors.horizontalCenter: parent.horizontalCenter; text: player.error; font.pixelSize: 17; weight: 600 }
        Item {
            anchors.horizontalCenter: parent.horizontalCenter
            width: elab.implicitWidth + 32; height: 40
            Rectangle { anchors.fill: parent; radius: 20; color: Theme.row2 }
            Label { id: elab; anchors.centerIn: parent; text: "Revenir aux vidéos"; font.pixelSize: 14; weight: 600 }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: pv.homeRequested() }
        }
    }

    Timer { id: osdTimer; interval: Motion.osdHold; onTriggered: osdBox.on = false }
    Timer { id: toastTimer; interval: Motion.toastHold; onTriggered: pv.toastShown = false }
    onToastShownChanged: if (toastShown) toastTimer.restart()
    // reveil sur VRAI mouvement (Qt renvoie un survol a chaque image quand la scene bouge sous le pointeur)
    HoverHandler {
        id: wakeHover
        property point last: Qt.point(-1, -1)
        onPointChanged: {
            const p = point.position
            if (Math.abs(p.x - last.x) > 0.5 || Math.abs(p.y - last.y) > 0.5) { last = p; pv.wake() }
        }
    }
}
