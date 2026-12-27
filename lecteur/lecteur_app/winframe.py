"""Fenetre sans cadre natif, mais avec le comportement Windows complet :
redimensionnement par les bords (WM_NCHITTEST), aimantation, ombre et angles arrondis de Windows 11
(styles WS_THICKFRAME/WS_CAPTION conserves, zone non cliente supprimee par WM_NCCALCSIZE),
deplacement par startSystemMove (aimantation Aero), plein ecran, image dans l'image (toujours au premier plan).

Le controleur `WindowControl` est expose a QML sous le nom `fenetre`. En mode sans ecran (tests),
il ne pilote aucune fenetre : il ne fait que basculer ses proprietes."""
import ctypes
import os
import sys
from ctypes import wintypes

from PySide6.QtCore import QMetaObject, QObject, Property, QRect, QSize, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QWindow
from PySide6.QtQuick import QQuickView

WM_NCCALCSIZE = 0x0083
WM_NCHITTEST = 0x0084
SOURIS_SIMULEE = os.environ.get("LECTEUR_SOURIS_SIMULEE") == "1"   # essais uniquement
HTLEFT, HTRIGHT, HTTOP, HTTOPLEFT, HTTOPRIGHT, HTBOTTOM, HTBOTTOMLEFT, HTBOTTOMRIGHT = 10, 11, 12, 13, 14, 15, 16, 17
GWL_STYLE = -16
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_SYSMENU = 0x00080000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE, SWP_FRAMECHANGED = 0x1, 0x2, 0x4, 0x10, 0x20
HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
DWMWA_WINDOW_CORNER_PREFERENCE, DWMWA_BORDER_COLOR = 33, 34
DWMWCP_DONOTROUND, DWMWCP_ROUND = 1, 2
DWMWA_COLOR_NONE = 0xFFFFFFFE
BORDER_WINDOW = 0x000B0A0A            # COLORREF (0x00BBGGRR) : #0A0A0B, liseré sombre en fenetre


def hit_test(x, y, w, h, border):
    """Code de zone pour un point (coordonnees fenetre). None = zone cliente (laissee a Qt)."""
    left, right = x < border, x >= w - border
    top, bottom = y < border, y >= h - border
    if top and left:
        return HTTOPLEFT
    if top and right:
        return HTTOPRIGHT
    if bottom and left:
        return HTBOTTOMLEFT
    if bottom and right:
        return HTBOTTOMRIGHT
    if left:
        return HTLEFT
    if right:
        return HTRIGHT
    if top:
        return HTTOP
    if bottom:
        return HTBOTTOM
    return None


class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("showCmd", wintypes.UINT),
                ("ptMinPosition", wintypes.POINT), ("ptMaxPosition", wintypes.POINT),
                ("rcNormalPosition", wintypes.RECT)]


class NCCALCSIZE_PARAMS(ctypes.Structure):
    _fields_ = [("rgrc", wintypes.RECT * 3), ("lppos", ctypes.c_void_p)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD)]


class MARGINS(ctypes.Structure):
    _fields_ = [("l", ctypes.c_int), ("r", ctypes.c_int), ("t", ctypes.c_int), ("b", ctypes.c_int)]


if os.name == "nt":
    user32 = ctypes.windll.user32
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, wintypes.UINT]
    user32.MonitorFromWindow.restype = wintypes.HANDLE
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.MonitorFromRect.restype = wintypes.HANDLE
    user32.MonitorFromRect.argtypes = [ctypes.POINTER(wintypes.RECT), wintypes.DWORD]
    user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]
    user32.IsZoomed.argtypes = [wintypes.HWND]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    try:
        user32.GetDpiForWindow.argtypes = [wintypes.HWND]
        user32.GetDpiForWindow.restype = wintypes.UINT
    except AttributeError:
        pass


class FramelessView(QQuickView):
    def __init__(self, native_frame=False):
        super().__init__()
        self.native_frame = native_frame
        self.fullscreen = False
        if not native_frame:
            self.setFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setMinimumSize(QSize(480, 270))
        self.errors = []

    def apply_native_style(self):
        """A appeler une fois la fenetre creee (et apres chaque sortie de plein ecran)."""
        if os.name != "nt":
            return
        try:
            hwnd = int(self.winId())
            dwm = ctypes.windll.dwmapi
            on = ctypes.c_int(1)
            dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(on), 4)          # mode sombre
            if self.native_frame:
                # repli « barre de titre integree sobre » : legende noire, texte clair
                black, ink = ctypes.c_uint(0x00010202), ctypes.c_uint(0x00F3F5F7)
                dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(black), 4)   # DWMWA_CAPTION_COLOR
                dwm.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(ink), 4)     # DWMWA_TEXT_COLOR
                return
            style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
            want = style | WS_THICKFRAME | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX
            if want != style and not self.fullscreen:
                user32.SetWindowLongPtrW(hwnd, GWL_STYLE, want)
            self.apply_edges()
            user32.SetWindowPos(hwnd, None, 0, 0, 0, 0,
                                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)
        except Exception as e:
            self.errors.append("style:" + repr(e))

    def apply_edges(self):
        """Bords de la fenetre selon son etat (cause des « contours blancs » du plein ecran, 08/12) :
        l'arrondi DWMWCP_ROUND pose au demarrage restait sur la fenetre plein ecran (WS_POPUP), et Windows 11
        dessinait alors ses coins arrondis ET son liseré clair de 1 px autour de l'image.
        - plein ecran / agrandie : ni arrondi ni liseré (DWMWA_COLOR_NONE), aucune extension du cadre : image bord a bord ;
        - fenetre : coins arrondis Windows 11 et liseré sombre (bord net des fenetres sombres de macOS, sans trait clair)."""
        if os.name != "nt" or self.native_frame:
            return
        try:
            hwnd = int(self.winId())
            dwm = ctypes.windll.dwmapi
            edge_to_edge = self.fullscreen or bool(user32.IsZoomed(hwnd)) or self._fills_work_area(hwnd)
            if edge_to_edge == getattr(self, "_last_edge", None):
                return
            self._last_edge = edge_to_edge
            corner = ctypes.c_int(DWMWCP_DONOTROUND if edge_to_edge else DWMWCP_ROUND)
            dwm.DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(corner), 4)
            border = ctypes.c_uint(DWMWA_COLOR_NONE if edge_to_edge else BORDER_WINDOW)
            dwm.DwmSetWindowAttribute(hwnd, DWMWA_BORDER_COLOR, ctypes.byref(border), 4)
            m = MARGINS(0, 0, 0 if edge_to_edge else 1, 0)                     # ombre de fenetre (fenetre seulement)
            dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(m))
        except Exception as e:
            self.errors.append("bords:" + repr(e))

    @staticmethod
    def _fills_work_area(hwnd):
        """Fenetre normale qui couvre toute la zone de travail (taille enregistree, ancrage Windows) :
        elle se comporte comme agrandie, donc ni coins arrondis ni liseré."""
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(mi)):
            return False
        w = mi.rcWork
        return r.left <= w.left + 2 and r.top <= w.top + 2 and r.right >= w.right - 2 and r.bottom >= w.bottom - 2

    def clip_to_monitor(self):
        """Image dans l'image rangee contre un bord : la fenetre deborde de son ecran. On ne montre que la
        partie qui reste sur CET ecran (sinon elle apparaitrait sur l'ecran voisin), coins arrondis cote ecran."""
        if os.name != "nt" or self.native_frame:
            return
        try:
            hwnd = int(self.winId())
            r = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(MONITORINFO)
            if not user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(mi)):
                return
            m = mi.rcMonitor
            inside = r.left >= m.left and r.right <= m.right and r.top >= m.top and r.bottom <= m.bottom
            if inside:
                if getattr(self, "_clipped", False):
                    user32.SetWindowRgn(hwnd, None, True)
                    self._clipped = False
                return
            l, t = max(r.left, m.left) - r.left, max(r.top, m.top) - r.top
            rr, b = min(r.right, m.right) - r.left, min(r.bottom, m.bottom) - r.top
            dpi = user32.GetDpiForWindow(hwnd) if hasattr(user32, "GetDpiForWindow") else 96
            d = max(2, round(16 * dpi / 96))                                    # diametre = 2 x rayon 8 px
            # coins arrondis seulement du cote interieur : le rectangle s'etend au-dela du bord de l'ecran
            ext_l = d if r.left < m.left else 0
            ext_r = d if r.right > m.right else 0
            rgn = ctypes.windll.gdi32.CreateRoundRectRgn(max(0, l) - ext_l, t, rr + 1 + ext_r, b + 1, d, d)
            user32.SetWindowRgn(hwnd, rgn, True)                                # Windows garde la region
            self._clipped = True
        except Exception as e:
            self.errors.append("clip:" + repr(e))

    def unclip(self):
        if os.name == "nt" and getattr(self, "_clipped", False):
            try:
                user32.SetWindowRgn(int(self.winId()), None, True)
            except Exception:
                pass
            self._clipped = False

    def set_topmost(self, on):
        if os.name != "nt":
            return
        try:
            user32.SetWindowPos(int(self.winId()), HWND_TOPMOST if on else HWND_NOTOPMOST, 0, 0, 0, 0,
                                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        except Exception as e:
            self.errors.append("topmost:" + repr(e))

    def nativeEvent(self, eventType, message):
        if SOURIS_SIMULEE:
            # essais sur un bureau Windows separe : le vrai curseur n'y est jamais, Windows enverrait aussitot
            # « souris sortie » apres chaque mouvement simule ; on l'ignore pour pouvoir tester le survol
            if wintypes.MSG.from_address(int(message)).message == 0x02A3:      # WM_MOUSELEAVE
                return True, 0
        if self.native_frame:
            return False, 0
        try:
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_NCCALCSIZE:
                if msg.wParam and user32.IsZoomed(msg.hWnd) and not self.fullscreen:
                    # agrandie : Windows deborde du cadre ; on cale la zone cliente sur la zone de travail
                    p = NCCALCSIZE_PARAMS.from_address(msg.lParam)
                    # ecran de la position PROPOSEE, pas de la position actuelle : une fenetre reduite est encore
                    # en (-32000, -32000) a cet instant, et l'ecran « le plus proche » est alors celui de gauche.
                    # La zone cliente partait sur cet autre ecran : fenetre au premier plan mais invisible (25/12).
                    # Meme parade que Chromium (HWNDMessageHandler::OnNCCalcSize, MonitorFromRect).
                    mon = user32.MonitorFromRect(ctypes.byref(p.rgrc[0]), 2)
                    mi = MONITORINFO()
                    mi.cbSize = ctypes.sizeof(MONITORINFO)
                    if user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
                        p.rgrc[0] = mi.rcWork
                return True, 0
            if msg.message in (0x0005, 0x0232):          # WM_SIZE, WM_EXITSIZEMOVE : coins selon la taille reelle
                self.apply_edges()
            if msg.message == WM_NCHITTEST:
                if self.fullscreen or user32.IsZoomed(msg.hWnd):
                    return False, 0
                x = ctypes.c_short(msg.lParam & 0xFFFF).value
                y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                r = wintypes.RECT()
                user32.GetWindowRect(msg.hWnd, ctypes.byref(r))
                dpi = user32.GetDpiForWindow(msg.hWnd) if hasattr(user32, "GetDpiForWindow") else 96
                code = hit_test(x - r.left, y - r.top, r.right - r.left, r.bottom - r.top, max(4, round(6 * dpi / 96)))
                if code is not None:
                    return True, code
        except Exception as e:
            if len(self.errors) < 20:
                self.errors.append("native:" + repr(e))
        return False, 0


class WindowControl(QObject):
    changed = Signal()

    def __init__(self, view=None):
        super().__init__()
        self.view = view
        self._full = False
        self._max = False
        self._pip = False
        self._saved = None
        self._was_max = False
        self._normal_rect = None
        if view is not None:
            view.visibilityChanged.connect(self._sync)

    def _sync(self, *_):
        v = self.view.visibility()
        full = v == QWindow.Visibility.FullScreen
        mx = v == QWindow.Visibility.Maximized
        if (full, mx) != (self._full, self._max):
            self._full, self._max = full, mx
            self.view.fullscreen = full
            self.view.apply_edges()
            self.changed.emit()

    @Property(bool, notify=changed)
    def fullScreen(self):
        return self._full

    @Property(bool, notify=changed)
    def maximized(self):
        return self._max

    @Property(bool, notify=changed)
    def pip(self):
        return self._pip

    @Property(bool, constant=True)
    def headless(self):
        return self.view is None

    @Property(bool, constant=True)
    def nativeFrame(self):
        return bool(self.view is not None and self.view.native_frame)

    @Slot()
    def startMove(self):
        """Glisser la barre du haut. Agrandie ou plein ecran : la fenetre reprend d'abord sa taille normale SOUS la
        souris, a la meme proportion de sa largeur, puis la suit (Windows, Chrome). Avant le 27/12 : refuse."""
        if self.view is None or self._pip:
            return
        if self._full or self._max:
            self._restore_under_cursor()
        self.view.startSystemMove()

    def _restore_under_cursor(self):
        if os.name != "nt":
            self.view.showNormal()
            return
        hwnd = int(self.view.winId())
        n = self._normal_rect if self._full else self._placement_normal()
        r, c = wintypes.RECT(), wintypes.POINT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        user32.GetCursorPos(ctypes.byref(c))
        if not n:
            n = (0, 0, (r.right - r.left) * 2 // 3, (r.bottom - r.top) * 2 // 3)
        w, h = n[2] - n[0], n[3] - n[1]
        x = c.x - round(w * (c.x - r.left) / max(1, r.right - r.left))
        y = c.y - min(c.y - r.top, h // 4)
        self._to_normal((x, y, x + w, y + h))

    def _to_normal(self, rect):
        """Quitte plein ecran ou agrandie pour le rectangle donne (pixels physiques), sans les transitions Windows."""
        self._transitions(False)
        QTimer.singleShot(700, lambda: self._transitions(True))
        self._was_max = False
        self.view.fullscreen = False
        self.view.showNormal()
        self.view.apply_native_style()
        if rect and os.name == "nt":
            user32.SetWindowPos(int(self.view.winId()), None, rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1],
                                SWP_NOZORDER | SWP_NOACTIVATE)

    @Slot()
    def toggleFullScreen(self):
        self.setFullScreen(not self._full)

    @Slot(bool)
    def setFullScreen(self, on):
        if on == self._full:
            return
        if on and self._pip:
            self.setPip(False, 0)
        if self.view is None:
            self._full = on
            self.changed.emit()
            return
        if on:
            self._was_max = self._max
            self._normal_rect = self._placement_normal()
            self.view.fullscreen = True
            self.view.apply_edges()          # ni coins ni liseré des la 1re image plein ecran
            self.view.showFullScreen()
        else:
            self.view.fullscreen = False
            # Windows anime la remise en « agrandie » depuis le petit rectangle normal (la fenetre
            # retrecit puis regrossit) et la restauration : on coupe ses transitions le temps de la
            # sortie, c'est notre animation de l'image qui fait le mouvement (comme a l'entree).
            self._transitions(False)
            QTimer.singleShot(700, lambda: self._transitions(True))
            if self._was_max and self._native_restore_max():
                pass
            elif self._was_max:
                self.view.showMaximized()
            else:
                self.view.showNormal()
            self.view.apply_native_style()

    def _transitions(self, on):
        if os.name != "nt" or self.view is None:
            return
        try:
            off = ctypes.c_int(0 if on else 1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(int(self.view.winId()), 3, ctypes.byref(off), 4)  # DWMWA_TRANSITIONS_FORCEDISABLED
        except Exception:
            pass

    def _placement_normal(self):
        """Rectangle « normal » de la fenetre (celui retrouve en la restaurant), meme agrandie."""
        if os.name != "nt" or self.view is None:
            return None
        wp = WINDOWPLACEMENT(); wp.length = ctypes.sizeof(WINDOWPLACEMENT)
        if not user32.GetWindowPlacement(int(self.view.winId()), ctypes.byref(wp)):
            return None
        r = wp.rcNormalPosition
        return (r.left, r.top, r.right, r.bottom)

    def restore_to_max(self):
        """Fenetre reduite : la faire revenir AGRANDIE quand on la rouvre (et non a sa taille normale)."""
        if os.name != "nt" or self.view is None:
            return False
        try:
            hwnd = int(self.view.winId())
            wp = WINDOWPLACEMENT(); wp.length = ctypes.sizeof(WINDOWPLACEMENT)
            user32.GetWindowPlacement(hwnd, ctypes.byref(wp))
            wp.flags |= 2                                              # WPF_RESTORETOMAXIMIZED
            wp.showCmd = 7                                             # SW_SHOWMINNOACTIVE : reste reduite, sans la main
            return bool(user32.SetWindowPlacement(hwnd, ctypes.byref(wp)))
        except Exception as e:
            print("reduite-agrandie :", repr(e), file=sys.stderr, flush=True)
            return False

    def _native_restore_max(self):
        """Plein ecran -> agrandie EN UNE FOIS. Qt repasse par la taille normale (une image en petit,
        le bureau visible autour) avant d'agrandir : on agrandit nous-memes, Qt suit par WM_SIZE."""
        if os.name != "nt" or not self._normal_rect or os.environ.get("LECTEUR_SORTIE_QT") == "1":
            return False
        try:
            hwnd = int(self.view.winId())
            style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
            want = (style & ~0x80000000) | WS_THICKFRAME | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX
            user32.SetWindowLongPtrW(hwnd, GWL_STYLE, want)          # WS_POPUP du plein ecran retire
            # 11/12 : SetWindowPlacement sur la fenetre plein ecran (etat « normal » pour Windows) la posait
            # d'abord a sa taille normale (1280x760, ~15 ms) puis l'agrandissait : la fenetre de derriere
            # apparaissait un instant. On agrandit d'abord, puis on corrige la taille « Restaurer » une
            # fois agrandie (SetWindowPlacement ne deplace alors plus rien).
            user32.ShowWindow(hwnd, 3)                                 # SW_MAXIMIZE, direct
            wp = WINDOWPLACEMENT(); wp.length = ctypes.sizeof(WINDOWPLACEMENT)
            user32.GetWindowPlacement(hwnd, ctypes.byref(wp))
            wp.flags = 0
            wp.showCmd = 3                                             # SW_SHOWMAXIMIZED (deja agrandie)
            wp.rcNormalPosition = wintypes.RECT(*self._normal_rect)
            ok = bool(user32.SetWindowPlacement(hwnd, ctypes.byref(wp))) and bool(user32.IsZoomed(hwnd))
            if ok:
                self.view.setWindowStates(Qt.WindowState.WindowMaximized)   # Qt aligne son etat (deja agrandie)
            return ok
        except Exception as e:
            self.view.errors.append("sortie:" + repr(e))
            return False

    @Slot()
    def toggleMaximize(self):
        if self.view is None:
            self._max = not (self._max or self._full)
            self._full = False
            self.changed.emit()
            return
        if self._full:                       # bibliotheque en plein ecran : le bouton rend une vraie fenetre
            self._to_normal(self._normal_rect)
            return
        self.view.showNormal() if self._max else self.view.showMaximized()

    # Reduire et fermer font attendre le fil de dessin par le fil de l'interface. Appeles ici, depuis un bouton
    # de l'appli, ils l'attendraient en tenant le verrou de Python : on les remet a la boucle d'evenements, qui
    # les execute sans Python (25/12 : fermeture bloquee pour toujours, appli restee en memoire sans fenetre).
    @Slot()
    def minimize(self):
        if self.view is None:
            return
        if os.name == "nt":
            # meme message que le bouton « reduire » d'une barre de titre Windows : la fenetre agrandie revient
            # agrandie quand on la rouvre (showMinimized de Qt la faisait revenir en petit)
            try:
                user32.PostMessageW(int(self.view.winId()), 0x0112, 0xF020, 0)      # WM_SYSCOMMAND, SC_MINIMIZE
                return
            except Exception as e:
                self.view.errors.append("reduire:" + repr(e))
        QMetaObject.invokeMethod(self.view, "showMinimized", Qt.ConnectionType.QueuedConnection)

    @Slot()
    def close(self):
        if self.view is not None:
            QMetaObject.invokeMethod(self.view, "close", Qt.ConnectionType.QueuedConnection)
        else:
            from PySide6.QtCore import QCoreApplication
            QCoreApplication.quit()

    @Slot(bool, float)
    def setPip(self, on, aspect):
        if on == self._pip:
            return
        if self.view is None:
            self._pip = on
            self.changed.emit()
            return
        v = self.view
        if on:
            if self._full:
                self.setFullScreen(False)
            self._saved = (QRect(v.geometry()), self._max)
            if self._max:
                v.showNormal()
            scr = v.screen().availableGeometry()
            a = aspect if aspect and aspect > 0.3 else 16 / 9
            w = 480
            h = int(round(w / a))
            if h > 360:
                h, w = 360, int(round(360 * a))
            margin = 16                                  # = cran du coin (PlayerView.pipMargin)
            self._pip = True
            self.changed.emit()
            v.setMinimumSize(QSize(240, 135))
            v.setGeometry(QRect(scr.right() - w - margin + 1, scr.bottom() - h - margin + 1, w, h))
            v.set_topmost(True)
        else:
            v.unclip()
            v.set_topmost(False)
            self._pip = False
            self.changed.emit()
            v.setMinimumSize(QSize(480, 270))
            if self._saved:
                geo, mx = self._saved
                v.setGeometry(geo)
                if mx:
                    v.showMaximized()

    # ---------- image dans l'image : deplacement pilote par QML (crans le long des bords, ressort) ----------
    @Slot(result="QVariantList")
    def workArea(self):
        """Zone de travail de l'ecran de la fenetre (x, y, largeur, hauteur), en pixels logiques."""
        if self.view is None:
            return [0, 0, 1920, 1032]
        g = self.view.screen().availableGeometry()
        return [g.x(), g.y(), g.width(), g.height()]

    @Slot(result="QVariantList")
    def geometry(self):
        if self.view is None:
            return [0, 0, 480, 270]
        g = self.view.geometry()
        return [g.x(), g.y(), g.width(), g.height()]

    @Slot(result="QVariantList")
    def cursor(self):
        if getattr(self, "fake_cursor", None) is not None:      # essais automatiques uniquement
            return list(self.fake_cursor)
        from PySide6.QtGui import QCursor
        p = QCursor.pos()
        return [p.x(), p.y()]

    @Slot(float, float)
    def moveTo(self, x, y):
        if self.view is None:
            return
        self.view.setPosition(int(round(x)), int(round(y)))
        self.view.clip_to_monitor()

    @Slot()
    def activate(self):
        v = self.view
        if v is None:
            return
        if v.visibility() == QWindow.Visibility.Minimized:
            try:                     # SW_RESTORE respecte « revenir agrandie » (showNormal la rapetissait)
                ctypes.windll.user32.ShowWindow(int(v.winId()), 9)
            except Exception:
                v.showNormal()
        v.raise_()
        v.requestActivate()
        try:
            ctypes.windll.user32.SetForegroundWindow(int(v.winId()))
        except Exception:
            pass
