"""Reglages d'accessibilite de Windows : effets de transparence, animations."""
import ctypes
import os

from PySide6.QtCore import QObject, Property, Signal


def transparency_enabled():
    env = os.environ.get("LECTEUR_TRANSPARENCE")
    if env is not None:
        return env != "0"
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            v, _ = winreg.QueryValueEx(k, "EnableTransparency")
            return bool(v)
    except Exception:
        return True


def animations_enabled():
    env = os.environ.get("LECTEUR_ANIMATIONS")
    if env is not None:
        return env != "0"
    try:
        SPI_GETCLIENTAREAANIMATION = 0x1042
        b = ctypes.c_int(1)
        if ctypes.windll.user32.SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(b), 0):
            return bool(b.value)
    except Exception:
        pass
    return True


class SysPrefs(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self._t = transparency_enabled()
        self._a = animations_enabled()

    def refresh(self):
        t, a = transparency_enabled(), animations_enabled()
        if (t, a) != (self._t, self._a):
            self._t, self._a = t, a
            self.changed.emit()

    @Property(bool, notify=changed)
    def transparency(self):
        return self._t

    @Property(bool, notify=changed)
    def reducedMotion(self):
        return not self._a
