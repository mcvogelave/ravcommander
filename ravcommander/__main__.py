import sys
from pathlib import Path

from PySide6.QtCore import QLocale
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .mainwindow import ICON, MainWindow
from .style import apply_look


def main():
    QLocale.setDefault(QLocale(QLocale.Polish, QLocale.Poland))
    app = QApplication(sys.argv)
    app.setApplicationName("Rav Commander")
    app.setDesktopFileName("ravcommander")
    app.setWindowIcon(QIcon(str(ICON)))
    # Qt z pip nie zawsze widzi systemowe ikony; dokładamy standardowe ścieżki
    QIcon.setThemeSearchPaths(QIcon.themeSearchPaths() + [
        str(Path.home() / ".local/share/icons"), str(Path.home() / ".icons"),
        "/usr/local/share/icons", "/usr/share/icons"])
    if not QIcon.themeName() or QIcon.fromTheme("folder").isNull():
        for theme in ("breeze-dark", "breeze", "Papirus-Dark", "Adwaita", "hicolor"):
            if (Path("/usr/share/icons") / theme).is_dir():
                QIcon.setThemeName(theme)
                break
    from . import errorlog                 # 1.9: dziennik błędów od samego początku
    errorlog.install()
    from .archive import cleanup
    cleanup()                      # stare podglądy archiwów z ~/.cache/rav-commander/archives
    win = MainWindow()
    apply_look(win.config)
    win.show()
    errorlog.set_window(win)
    from . import recovery                 # 1.9: przywracanie po awarii
    recovery.start(win)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
