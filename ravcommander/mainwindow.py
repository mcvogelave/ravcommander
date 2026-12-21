"""Główne okno Rav Commandera."""
import os
import shlex
import sys
import subprocess
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QSize, Qt, QTimer, QUrl, qVersion
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QGridLayout, QInputDialog, QLabel, QMainWindow, QMenu, QMessageBox, QPushButton, QSizePolicy,
    QSplitter, QTabWidget, QToolBar, QToolButton, QVBoxLayout, QWidget,
)

from . import actions
from .config import Config
from .favorites import FavoritesPanel
from .filepanel import FilePanel
from .fnbuttons import FnButtons
from .topbar import NAV_KEYS, NAV_TOP, TopBar, TopScroll, ensure_program_ids

_ASSETS = Path(__file__).parent / "assets"
# Ikona: u Rava lokalnie Pepe (peponerd2, poza repozytorium), w wersji publicznej dyskietka (wybór Rava 2.12.2026)
ICON = _ASSETS / "peponerd2.webp" if (_ASSETS / "peponerd2.webp").exists() else _ASSETS / "ravcommander.png"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.config = Config()
        self.setWindowTitle("Rav Commander")
        self.setWindowIcon(QIcon(str(ICON)))
        self.resize(1400, 850)

        c = self.config
        from .filepanel import DRIVE_NAMES
        DRIVE_NAMES["mode"] = c.get("drive_names", "name")       # przed budową pasków dysków
        DRIVE_NAMES["aliases"] = dict(c.get("drive_aliases") or {})
        DRIVE_NAMES["bar_view"] = c.get("drivebar_view", "full")
        from . import retro
        retro.HFS_MACBINARY = bool(c.get("hfs_macbinary", False))     # 1.4
        self.left = FilePanel("left", c["left_path"], c["left_view"], c["show_hidden"], c["left_nav"],
                              c["left_tabs"], c["left_tab"], c["new_tab"], c["left_sort"], c["left_zoom"])
        self.right = FilePanel("right", c["right_path"], c["right_view"], c["show_hidden"], c["right_nav"],
                               c["right_tabs"], c["right_tab"], c["new_tab"], c["right_sort"], c["right_zoom"])
        for p in (self.left, self.right):
            p.set_thumbnails(c["thumbnails"], c["thumb_max_mb"])
            p.browse_archives = c.get("browse_archives", True)
        for p, key in ((self.left, "left_nav"), (self.right, "right_nav")):
            p.nav.order_changed.connect(lambda order, k=key: self._save_nav(k, order))
        self.favorites = FavoritesPanel(c, self)
        self.favorites.open_path.connect(lambda p: self.open_place(p))

        for p in (self.left, self.right):
            p.details.selectionModel().currentChanged.connect(self.update_panel_previews)
            p.flat_view.selectionModel().currentChanged.connect(self.update_panel_previews)
            p.flat_changed.connect(lambda on, p=p: p is self.active and self.act_flat.setChecked(on))
            p.path_changed.connect(self.update_panel_previews)
            p.folder_clicked.connect(self.end_temp_preview)
            p.view_changed.connect(self.update_panel_previews)
            p.focused.connect(self.set_active)
            p.switch_requested.connect(self.switch_panel)
            p.path_changed.connect(lambda _p: self.update_title())
            p.path_changed.connect(self._remember_dir)
            p.context_menu_requested.connect(self.show_context_menu)
            p.preview_requested.connect(self.preview_in_other)
            p.files_dropped.connect(self.on_files_dropped)
            p.equalize_requested.connect(self.equalize_panels)
            p.view_changed.connect(lambda pp=p: self._on_view_changed(pp))

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.addWidget(self.favorites)
        self.splitter.addWidget(self.left)
        self.splitter.addWidget(self.right)
        self.splitter.setSizes([200, 600, 600])
        self.splitter.setCollapsible(0, False)   # panel ulubionych nie znika przy zwężaniu
        self.splitter.setCollapsible(1, False)
        self.splitter.setCollapsible(2, False)
        # przy zmianie szerokości okna rosną/maleją tylko panele plików, po równo
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 1)
        self.splitter.setOpaqueResize(True)

        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(2, 0, 2, 0)
        lay.setSpacing(2)
        lay.addWidget(self.splitter, 1)
        lay.addWidget(self._build_fn_buttons())
        self.setCentralWidget(central)

        self._build_menu_and_toolbars()
        self.favorites.setVisible(c["show_favorites"])
        self.act_fav.setChecked(c["show_favorites"])

        if c["geometry"]:
            self.restoreGeometry(QByteArray.fromBase64(c["geometry"].encode()))
        if c.get("splitter") and len(c["splitter"]) == 3 and sum(c["splitter"][1:]) > 0:
            self.splitter.setSizes(c["splitter"])
        self.favorites.lock_changed.connect(self.lock_favorites)
        if c.get("favorites_locked"):
            QTimer.singleShot(0, lambda: self.lock_favorites(True))

        # pasek "Komunikaty systemowe": stały, komunikaty znikają same po kilku sekundach
        self.statusBar().setSizeGripEnabled(False)
        self.statusBar().setVisible(c["show_messages"])
        # opis pliku pod kursorem: zwykły widżet paska, więc chowa się na czas komunikatów
        self.hover_label = QLabel()
        self.hover_label.setMinimumWidth(0)
        self.hover_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.statusBar().addWidget(self.hover_label, 1)
        for p in (self.left, self.right):
            p.hovered.connect(self._show_hover)

        self.active = self.left
        self.set_active(self.left)
        self.active.focus_view()
        self.update_panel_previews()
        # kliknięcie gdziekolwiek w panelu (pasek dysków, ścieżka, zakładki, pusta lista) od razu go aktywuje
        QApplication.instance().installEventFilter(self)

    # ------------------------------------------------------------ aktywny panel
    @property
    def other(self):
        return self.right if self.active is self.left else self.left

    def other_panel(self, panel):
        return self.right if panel is self.left else self.left

    def set_active(self, panel):
        other = self.other_panel(panel)
        if panel.is_preview and not other.is_preview:
            panel = other                    # panel w trybie „Podgląd” nie bywa aktywny – pokazuje drugi
        self.active = panel
        if getattr(self, "preview", None) is not None:
            self.preview._schedule()
        self.left.set_active(panel is self.left)
        self.right.set_active(panel is self.right)
        self.update_title()
        if hasattr(self, "view_group"):
            self._view_action(panel.view_mode).setChecked(True)
        if hasattr(self, "act_flat"):
            self.act_flat.setChecked(panel.flat)

    def _on_view_changed(self, panel):
        """Tryb widoku, powiększenie albo sortowanie panelu: zapis + napis na przycisku widoku."""
        side = panel.name
        self.config.update({f"{side}_view": panel.view_mode, f"{side}_sort": dict(panel.sort_state),
                            f"{side}_zoom": dict(panel.zoom_state)})
        self.config.save()
        if hasattr(self, "top_bar"):
            self.top_bar.update_view_buttons()
        if hasattr(self, "view_group") and panel is self.active:
            self._view_action(panel.view_mode).setChecked(True)

    def eventFilter(self, obj, e):
        if e.type() == QEvent.MouseButtonPress and isinstance(obj, QWidget):
            for p in (self.left, self.right):
                if p is not self.active and (obj is p or p.isAncestorOf(obj)):
                    self.set_active(p)
                    break
        return False

    def _show_hover(self, text):
        self.hover_label.setText(text if self.config.get("hover_info", True) else "")

    def _view_action(self, mode):
        return {"icons": self.act_icons, "compact": self.act_compact,
                "preview": self.act_preview}.get(mode, self.act_details)

    def switch_panel(self):
        if self.other.is_preview:
            return
        self.other.focus_view()

    # ------------------------------------------------------------ widok „Podgląd” w panelu
    def update_panel_previews(self, *_):
        if not hasattr(self, "_pv_timer"):
            from PySide6.QtCore import QTimer
            self._pv_timer = QTimer(self, singleShot=True, interval=80)
            self._pv_timer.timeout.connect(self._update_panel_previews_now)
        self._pv_timer.start()

    def _update_panel_previews_now(self):
        from .preview import current_path
        for p in (self.left, self.right):
            if not p.is_preview:
                continue
            src = self.other_panel(p)
            if src.is_preview:
                p.preview_pane.show_message("Oba panele są w trybie podglądu.<br>"
                                            "Przełącz drugi panel na Szczegóły, Ikony albo Zwarty.")
            else:
                p.preview_pane.show_path(current_path(src))

    def update_title(self):
        self.setWindowTitle(f"Rav Commander — {self.active.path}")

    def refresh_panels(self):
        self.left.refresh()
        self.right.refresh()
        self.favorites.rebuild()

    # ------------------------------------------------------------ przyciski funkcji
    def _make_qaction(self, a):
        qa = QAction(QIcon.fromTheme(a.icon or "", QIcon.fromTheme("plugins")), a.label, self)
        self.qactions[a.id] = qa
        keys = [QKeySequence(k) for k in (a.key, *a.extra_keys) if k]
        if keys:
            qa.setShortcuts(keys)
            qa.setShortcutContext(Qt.WindowShortcut)
        if getattr(a, "doc", ""):
            qa.setToolTip(a.doc)
        qa.triggered.connect(lambda _=False, h=a.handler: self._run(h))
        self.addAction(qa)
        return qa

    def rebuild_plugin_actions(self):
        """1.4: po przeładowaniu wtyczek – nowe QAction, skróty i przyciski."""
        from .wtyczki import PREFIX
        for aid in [k for k in self.qactions if k.startswith(PREFIX)]:
            qa = self.qactions.pop(aid)
            self.removeAction(qa)
            qa.deleteLater()
        for a in actions.ACTIONS:
            if a.id.startswith(PREFIX):
                self._make_qaction(a)
        self.fn_buttons.refresh()

    def _build_fn_buttons(self):
        self.qactions = {}
        from . import wtyczki
        wtyczki.load_all(self)                  # 1.4: funkcje z wtyczek dołączają do ACTIONS
        for a in actions.ACTIONS:
            self._make_qaction(a)
        self.fn_buttons = FnButtons(self, self.config["button_layout"], self.config["button_rows"])
        self.fn_buttons.layout_changed.connect(self._save_button_layout)
        self._procs = []
        return self.fn_buttons

    def _save_button_layout(self):
        self.config["button_layout"] = [list(r) for r in self.fn_buttons.rows]
        self.config["button_rows"] = self.fn_buttons.visible_rows
        self.config.save()
        self.statusBar().showMessage("Zapisano układ przycisków", 2000)

    def run_custom_command(self, slot):
        """Uruchamia własne polecenie przycisku (fish albo bash), z %P %O %F %N."""
        import shutil
        from PySide6.QtCore import QProcess, QProcessEnvironment
        q = shlex.quote
        paths = self.active.selected_paths()
        cmd = (slot["cmd"].replace("%F", " ".join(q(p) for p in paths))
               .replace("%N", q(Path(paths[0]).name) if paths else "''")
               .replace("%P", q(self.active.path)).replace("%O", q(self.other.path)))
        shell = shutil.which("fish") or shutil.which("bash") or "sh"
        env = QProcessEnvironment.systemEnvironment()
        env.insert("RC_PATH", self.active.path)
        env.insert("RC_OTHER", self.other.path)
        env.insert("RC_FILES", "\n".join(paths))
        cwd = self.active.path
        if slot.get("terminal"):
            term = shutil.which("konsole")
            prog, args = (term, ["--hold", "--workdir", cwd, "-e", shell, "-c", cmd]) if term \
                else ("xterm", ["-hold", "-e", shell, "-c", cmd])
            p = QProcess(self)
            p.setProcessEnvironment(env)
            p.setWorkingDirectory(cwd)
            p.startDetached(prog, args, cwd)
            return
        p = QProcess(self)
        p.setProcessEnvironment(env)
        p.setWorkingDirectory(cwd)
        self._procs.append(p)
        label = slot.get("label", "polecenie")

        def done(code, _status):
            self._procs.remove(p)
            self.refresh_panels()
            if code == 0:
                self.statusBar().showMessage(f"„{label}”: zakończono", 4000)
            else:
                err = bytes(p.readAllStandardError()).decode(errors="replace").strip()[-800:]
                QMessageBox.warning(self, label, f"Polecenie zakończyło się błędem ({code}).\n\n{err}")

        p.finished.connect(done)
        p.errorOccurred.connect(lambda e: QMessageBox.warning(self, label, f"Nie udało się uruchomić: {e}")
                                if e == QProcess.FailedToStart else None)
        self.statusBar().showMessage(f"Uruchomiono „{label}”…", 3000)
        p.start(shell, ["-c", cmd])

    # ------------------------------------------------------------ menu kontekstowe i przeciąganie
    def show_context_menu(self, global_pos):
        m = QMenu(self)
        pb = getattr(self, "player_bar", None)
        if pb is not None and pb.proc is not None:                   # 1.8: muzykę zawsze da się zatrzymać
            m.addAction(self.qactions["stop_music"])
            m.addSeparator()
        paths = self.active.selected_paths()
        if paths:
            op = m.addAction(QIcon.fromTheme("document-open"), "Otwórz")
            op.triggered.connect(lambda: self.active.open_path(Path(paths[0])))
            files = [p for p in paths if not os.path.isdir(p)]
            if files:
                from .openwith import fill_open_with_menu
                sub = m.addMenu(QIcon.fromTheme("document-open"), "Otwórz za pomocą")
                sub.addAction("…")                     # lista programów dopiero przy otwarciu podmenu
                sub.aboutToShow.connect(lambda s=sub, f=files: getattr(s, "_filled", False) or (
                    s.clear(), fill_open_with_menu(s, f, self), setattr(s, "_filled", True)))
                from . import emulators
                if emulators.can_run(files, self.config) and "run_in_emulator" in self.qactions:
                    m.addAction(self.qactions["run_in_emulator"])     # 1.3: C64 / Amiga
                low = [Path(f).suffix.lower() for f in files]           # 1.9: taśmy i grafika C64
                if all(e in (".prg", ".p00", ".tap") for e in low):
                    m.addAction(self.qactions["prg_to_tape"])
                if len(files) == 1 and low[0] == ".wav":
                    m.addAction(self.qactions["read_tape"])
                from . import sectors
                if sectors.supported(files[0]) and "disk_sectors" in self.qactions:
                    m.addAction(self.qactions["disk_sectors"])        # 1.5: mapa sektorów
                from . import wallpaper
                if len(files) == 1 and wallpaper.is_wallpaper_candidate(files[0]):   # 1.8: tapeta, pokaz slajdów
                    wm = m.addMenu("Ustaw jako tapetę na")
                    wallpaper.fill_menu(wm, self, lambda f=files[0]: f)
                    m.addAction(self.qactions["slideshow"])
                    m.addAction(self.qactions["image_to_c64"])
                from . import player
                if any(player.is_music(f) for f in files):             # 1.7: odtwarzacz w tle
                    m.addAction(self.qactions["play_music"])
                    m.addAction(self.qactions["queue_music"])
            dirs = [p for p in paths if os.path.isdir(p)]
            if len(dirs) == 1 and not files:                           # 1.8: folder z obrazkami
                m.addAction(self.qactions["slideshow"])
                m.addAction(self.qactions["wallpaper_slideshow"])
            m.addSeparator()
        for aid in self.config["context_menu"] or actions.DEFAULT_CONTEXT_MENU:
            if aid is None:
                m.addSeparator()
            elif (a := actions.by_id(aid)) and a.submenu:
                sub = m.addMenu(QIcon.fromTheme(a.icon or ""), a.label)
                a.submenu(self, sub)
            elif aid in self.qactions:
                m.addAction(self.qactions[aid])
        m.addSeparator()
        m.addAction(QIcon.fromTheme("configure"), "Dostosuj to menu…", lambda: self.open_settings(tab=1))
        m.exec(global_pos)

    def _save_nav(self, key, order):
        self.config[key] = list(order)
        self.config.save()
        self.statusBar().showMessage("Zapisano układ paska nawigacji", 2000)

    def equalize_panels(self):
        """Lewy i prawy panel po 50% miejsca, panel ulubionych zostaje jak jest."""
        sizes = self.splitter.sizes()
        fav = sizes[0] if self.favorites.isVisible() else 0
        rest = sum(sizes) - fav
        self.splitter.setSizes([fav, rest // 2, rest - rest // 2])

    def on_files_dropped(self, paths, target, move):
        panel = self.sender()
        if isinstance(panel, FilePanel):
            if panel.is_preview:
                self.statusBar().showMessage("Panel pokazuje podgląd – nie można tu upuszczać plików", 4000)
                return
            self.set_active(panel)
        actions.transfer_files(self, paths, target, move=move)

    def open_settings(self, tab=0):
        from .settings import SettingsDialog
        from .style import apply_look
        dlg = SettingsDialog(self.config, self)
        dlg.findChild(QTabWidget).setCurrentIndex(tab)
        if dlg.exec():
            dlg.apply()
            apply_look(self.config)
            for p in (self.left, self.right):
                p.set_thumbnails(self.config["thumbnails"], self.config["thumb_max_mb"])
                p.browse_archives = self.config.get("browse_archives", True)
            self.top_bar.rebuild()
            if self.config["button_layout"] is None:
                self.fn_buttons.set_layout(None)
            self.statusBar().setVisible(self.config["show_messages"])
            for p in (self.left, self.right):
                p.new_tab_mode = self.config["new_tab"]
            for act, key in ((self.act_tabs_l, "left_show_tabs"), (self.act_tabs_r, "right_show_tabs")):
                if act.isChecked() != self.config[key]:
                    act.setChecked(self.config[key])
            self.act_dark.blockSignals(True)
            self.act_dark.setChecked(self.config["theme"] == "dark")
            self.act_dark.blockSignals(False)
            self.statusBar().showMessage("Zapisano opcje", 3000)

    def _run(self, handler):
        # Ctrl+C/V w polu ścieżki ma działać jak zwykle
        fw = self.focusWidget()
        if fw is not None and fw.objectName() == "PathEdit":
            key = self.sender().shortcut().toString() if self.sender() else ""
            edit = {"Ctrl+C": fw.copy, "Ctrl+V": fw.paste, "Ctrl+X": fw.cut}
            if key in edit:
                edit[key]()
                return
        panel = self.active
        if handler(self) is not True:
            panel.focus_view()

    # ------------------------------------------------------------ menu i paski
    def _build_menu_and_toolbars(self):
        mb = self.menuBar()
        q = self.qactions

        def fill(menu, ids):
            for i in ids:
                if i is None:
                    menu.addSeparator()
                elif isinstance(i, str):
                    menu.addAction(q[i])
                elif isinstance(i, QMenu):
                    menu.addMenu(i)
                else:
                    menu.addAction(i)

        m_file = mb.addMenu("&Plik")
        act_open = QAction(QIcon.fromTheme("document-open"), "Otwórz", self)
        act_open.triggered.connect(lambda: self.active.activate(self.active.view.currentIndex()))
        m_new = QMenu("Utwórz nowy", self)
        m_new.setIcon(QIcon.fromTheme("document-new"))
        m_new.addAction("…")
        m_new.aboutToShow.connect(lambda: (m_new.clear(), actions._new_menu(self, m_new)))
        fill(m_file, ["make_dir", "new_file", m_new, None, act_open, "view_file", "edit_file", "dir_size", "properties", None,
                      "pack", "unpack", None, "rename_item", "delete_items", "delete_permanent", None, "terminal_here"])
        m_file.addSeparator()
        m_file.addAction(QIcon.fromTheme("application-exit"), "Zakończ", QKeySequence("Alt+F4"), self.close)

        m_edit = mb.addMenu("&Edycja")
        fill(m_edit, ["clip_copy", "clip_cut", "clip_paste", None])
        m_edit.addAction(QIcon.fromTheme("edit-select-all"), "Zaznacz wszystko", QKeySequence("Ctrl+A"),
                         lambda: self.active.view.selectAll())
        m_edit.addAction(QIcon.fromTheme("edit-select-none"), "Odznacz wszystko", QKeySequence("Ctrl+Shift+A"),
                         lambda: self.active.view.clearSelection())
        fill(m_edit, ["invert_selection", "select_group", "unselect_group", "select_same_ext", None,
                      "copy_path", "copy_names", None, "focus_filter"])

        m_view = mb.addMenu("&Widok")
        self.act_fav = QAction(QIcon.fromTheme("bookmarks"), "Panel ulubionych", self, checkable=True)
        self.act_fav.setShortcut("Ctrl+F9")
        self.act_fav.toggled.connect(self.toggle_favorites)
        self.view_group = QActionGroup(self)
        self.act_details = QAction(QIcon.fromTheme("view-list-details"), "Szczegóły", self, checkable=True)
        self.act_details.setShortcut("Ctrl+1")
        self.act_icons = QAction(QIcon.fromTheme("view-list-icons"), "Ikony", self, checkable=True)
        self.act_icons.setShortcut("Ctrl+2")
        self.act_compact = QAction(QIcon.fromTheme("view-list-text"), "Zwarty", self, checkable=True)
        self.act_compact.setShortcut("Ctrl+3")
        self.act_preview = QAction(QIcon.fromTheme("document-preview"), "Podgląd (drugi panel)", self, checkable=True)
        self.act_preview.setShortcut("Ctrl+4")
        self.act_preview.setToolTip("Aktywny panel pokazuje podgląd pliku spod kursora w drugim panelu")
        self.act_preview.triggered.connect(lambda: self.set_view("preview"))
        for a in (self.act_details, self.act_icons, self.act_compact, self.act_preview):
            self.view_group.addAction(a)
        self.act_details.triggered.connect(lambda: self.set_view("details"))
        self.act_icons.triggered.connect(lambda: self.set_view("icons"))
        self.act_compact.triggered.connect(lambda: self.set_view("compact"))
        self.act_zoom_in = QAction(QIcon.fromTheme("zoom-in"), "Powiększ", self)
        self.act_zoom_in.setShortcuts([QKeySequence("Ctrl++"), QKeySequence("Ctrl+=")])
        self.act_zoom_in.triggered.connect(lambda: self.active.zoom(1))
        self.act_zoom_out = QAction(QIcon.fromTheme("zoom-out"), "Pomniejsz", self)
        self.act_zoom_out.setShortcut("Ctrl+-")
        self.act_zoom_out.triggered.connect(lambda: self.active.zoom(-1))
        self.act_zoom_reset = QAction(QIcon.fromTheme("zoom-original"), "Domyślny rozmiar", self)
        self.act_zoom_reset.setShortcut("Ctrl+0")
        self.act_zoom_reset.triggered.connect(lambda: self.active.zoom_reset())
        self.act_hidden = QAction("Pokaż ukryte pliki", self, checkable=True)
        self.act_hidden.setShortcut("Ctrl+H")
        self.act_hidden.setChecked(self.config["show_hidden"])
        self.act_hidden.toggled.connect(self.toggle_hidden)
        # pasek dysków osobno dla każdego panelu
        self.act_drives_l = QAction(QIcon.fromTheme("drive-harddisk"), "Dyski L", self, checkable=True)
        self.act_drives_l.setToolTip("Pokaż/ukryj pasek dysków w lewym panelu (Ctrl+Shift+1)")
        self.act_drives_l.setShortcut("Ctrl+Shift+1")
        self.act_drives_r = QAction(QIcon.fromTheme("drive-harddisk"), "Dyski P", self, checkable=True)
        self.act_drives_r.setToolTip("Pokaż/ukryj pasek dysków w prawym panelu (Ctrl+Shift+2)")
        self.act_drives_r.setShortcut("Ctrl+Shift+2")
        for act, panel, key in ((self.act_drives_l, self.left, "left_drives"),
                                (self.act_drives_r, self.right, "right_drives")):
            act.setChecked(self.config[key])
            panel.drive_scroll.setVisible(self.config[key])
            act.toggled.connect(lambda on, p=panel, k=key: self._toggle_drives(p, k, on))
        # pasek zakładek osobno dla każdego panelu
        self.act_tabs_l = QAction(QIcon.fromTheme("tab-new"), "Zakładki L", self, checkable=True)
        self.act_tabs_l.setToolTip("Pokaż/ukryj zakładki w lewym panelu (Ctrl+Shift+3)")
        self.act_tabs_l.setShortcut("Ctrl+Shift+3")
        self.act_tabs_r = QAction(QIcon.fromTheme("tab-new"), "Zakładki P", self, checkable=True)
        self.act_tabs_r.setToolTip("Pokaż/ukryj zakładki w prawym panelu (Ctrl+Shift+4)")
        self.act_tabs_r.setShortcut("Ctrl+Shift+4")
        for act, panel, key in ((self.act_tabs_l, self.left, "left_show_tabs"),
                                (self.act_tabs_r, self.right, "right_show_tabs")):
            act.setChecked(self.config[key])
            panel.set_tabs_visible(self.config[key])
            act.toggled.connect(lambda on, p=panel, k=key: self.toggle_tabs(p, k, on))
            panel.hide_tabs_requested.connect(lambda a=act: a.setChecked(False))
        from .filepanel import DRIVE_NAME_MODES, DRIVE_NAMES
        DRIVE_NAMES["mode"] = self.config.get("drive_names", "name")
        self.m_drive_names = QMenu("Nazwy dysków", self)
        self.m_drive_names.setIcon(QIcon.fromTheme("drive-harddisk"))
        g = QActionGroup(self)
        for key, text in DRIVE_NAME_MODES:
            a = self.m_drive_names.addAction(text)
            a.setCheckable(True)
            a.setChecked(DRIVE_NAMES["mode"] == key)
            a.triggered.connect(lambda _=False, k=key: self.set_drive_names(k))
            g.addAction(a)
        self.m_drive_names.addSeparator()
        self.m_drivebar = self.m_drive_names.addMenu("Pasek dysków pokazuje")
        g2 = QActionGroup(self)
        self.drivebar_actions = {}
        for key, text in (("full", "Wszystkie dyski i katalogi główne"),
                          ("short", "Tylko root, home i pozostałe dyski")):
            a = self.m_drivebar.addAction(text)
            a.setCheckable(True)
            a.setChecked(DRIVE_NAMES.get("bar_view", "full") == key)
            a.triggered.connect(lambda _=False, k=key: self.set_drivebar_view(k))
            g2.addAction(a)
            self.drivebar_actions[key] = a
        self.act_flat = QAction(QIcon.fromTheme("view-list-tree"), "Płaska lista (wszystkie pliki z podfolderów)",
                                self, checkable=True)
        self.act_flat.setShortcut("Ctrl+B")
        self.act_flat.triggered.connect(lambda on: self.active.set_flat(on))
        self.act_crumbs = QAction(QIcon.fromTheme("folder-open"), "Ścieżka jako okruszki", self, checkable=True)
        self.act_crumbs.setToolTip("Klikalne foldery w pasku ścieżki (Ctrl+L = wpisywanie ścieżki)")
        self.act_crumbs.setChecked(self.config.get("breadcrumbs", True))
        self.act_crumbs.toggled.connect(self.toggle_crumbs)
        for panel in (self.left, self.right):
            panel.path_bar.set_crumbs_enabled(self.config.get("breadcrumbs", True))
        self.act_dark = QAction("Wbudowany ciemny motyw", self, checkable=True)
        self.act_dark.setChecked(self.config["theme"] == "dark")
        self.act_dark.toggled.connect(self.toggle_dark)
        for a in (self.act_fav, None, self.act_icons, self.act_compact, self.act_details, self.act_preview,
                  self.act_flat, None, q["refresh"], q["equalize_panels"], None,    # 2.0: z Narzędzi
                  self.act_zoom_in, self.act_zoom_out, self.act_zoom_reset, None, self.act_hidden, None,
                  self.act_dark, None, self.act_drives_l, self.act_drives_r,
                  self.act_tabs_l, self.act_tabs_r, self.act_crumbs):
            m_view.addSeparator() if a is None else m_view.addAction(a)
        m_view.addMenu(self.m_drive_names)

        m_go = mb.addMenu("&Przejdź")
        go = [("go-previous", "Wstecz", "Alt+Left", lambda: self.active.go_back()),
              ("go-next", "Dalej", "Alt+Right", lambda: self.active.go_forward()),
              ("go-up", "W górę", "Alt+Up", lambda: self.active.go_up()),
              None,
              ("go-home", "Katalog domowy", "Alt+Home", lambda: self.open_place(str(Path.home()))),
              ("folder-root", "Katalog główny /", "Ctrl+\\", lambda: self.open_place("/")),
              ("user-trash", "Kosz", None, lambda: self.open_place(str(Path.home() / ".local/share/Trash/files"))),
              ("folder-network", "Sieć", None, lambda: self.open_place("remote:/")),
              None,
              ("go-jump", "Przejdź do…", "Ctrl+L", self._goto),
              ("view-history", "Historia folderów…", "Alt+Down", lambda: self.active.path_bar.show_history())]
        for g in go:
            if g is None:
                m_go.addSeparator()
                continue
            icon, text, key, slot = g
            a = m_go.addAction(QIcon.fromTheme(icon), text, slot)
            if key:
                a.setShortcut(QKeySequence(key))
        fill(m_go, ["servers", None, "same_dir", "swap_panels", None, "new_tab", "close_tab", "next_tab", "prev_tab"])
        from . import sessions                                     # 1.7: zestawy zakładek
        m_sess = m_go.addMenu(QIcon.fromTheme("view-list-tree"), "Sesje")
        sessions.fill_menu(self, m_sess)
        m_sess.aboutToShow.connect(lambda: sessions.fill_menu(self, m_sess))
        sessions.install_shortcuts(self)

        m_tools = mb.addMenu("&Narzędzia")
        # 2.0: grupy oddzielone separatorami (prośba Rava): ogólne, muzyka w tle, porównania/hex, C64 i dyskietki
        fill(m_tools, ["search_files", "find_duplicates", "make_listing", "compare_listings", "search_listings",
                       "multi_rename", "convert_images", "slideshow", "wallpaper_slideshow", None,
                       "play_music", "pause_music", "stop_music", None,
                       "compare_dirs", "sync_dirs", "checksum", "hex_editor", "hex_compare", "text_compare", None,
                       "charset_editor", "cheat_finder", "disk_sectors", "prg_to_tape", "read_tape", "image_to_c64",
                       None])
        from . import wtyczki
        self.act_plug_reload = QAction(QIcon.fromTheme("view-refresh"), "Przeładuj wtyczki", self)
        self.act_plug_reload.setShortcut("Ctrl+Alt+R")
        self.act_plug_reload.triggered.connect(lambda: wtyczki.reload(self))
        self.addAction(self.act_plug_reload)
        m_plug = m_tools.addMenu(QIcon.fromTheme("plugins", QIcon.fromTheme("code-context")), "Wtyczki")
        wtyczki.fill_menu(self, m_plug)
        m_plug.aboutToShow.connect(lambda: wtyczki.fill_menu(self, m_plug))
        m_tools.addSeparator()
        m_tools.addAction(QIcon.fromTheme("bookmark-new"), "Dodaj miejsce…",
                          QKeySequence("Ctrl+D"), self.add_place)
        m_tools.addAction(QIcon.fromTheme("list-add"), "Dodaj ulubiony program…", self.add_program)

        m_set = mb.addMenu("&Ustawienia")
        m_set.addAction(QIcon.fromTheme("configure"), "Opcje…", QKeySequence("Ctrl+P"), self.open_settings)
        m_set.addAction("Otwórz plik konfiguracji", self.open_config)
        m_set.addAction(QIcon.fromTheme("document-save"), "Zapamiętaj układ",          # 2.0: z Narzędzi
                        QKeySequence("Ctrl+Shift+S"), self.save_layout)
        from . import backup                                        # 1.9: kopia ustawień
        m_set.addSeparator()
        m_set.addAction(QIcon.fromTheme("document-save-as"), "Zrób kopię ustawień (.zip)…",
                        lambda: backup.backup_dialog(self))
        m_set.addAction(QIcon.fromTheme("document-revert"), "Przywróć ustawienia z kopii…",
                        lambda: backup.restore_dialog(self))

        m_help = mb.addMenu("Pomo&c")
        m_help.addAction(QIcon.fromTheme("help-keybord-shortcuts", QIcon.fromTheme("configure-shortcuts")),
                         "Skróty klawiszowe", QKeySequence("F1"), self._show_shortcuts)
        m_help.addAction(QIcon.fromTheme("help-contents"), "Dokumentacja (PDF)", self._open_docs)
        m_help.addSeparator()
        from . import doctor, errorlog                             # 1.9
        m_help.addAction(QIcon.fromTheme("system-run"), "Sprawdź program (programy systemowe)…",
                         lambda: doctor.show(self))
        m_help.addAction(QIcon.fromTheme("dialog-warning"), "Dziennik błędów…", lambda: errorlog.show_log(self))
        from . import updates
        m_help.addAction(QIcon.fromTheme("system-software-update"), "Sprawdź aktualizacje…",
                         lambda: updates.check(self))
        QTimer.singleShot(4000, lambda: updates.startup(self))
        m_help.addAction(QIcon(str(ICON)), "O programie Rav Commander", self._about)

        # jeden górny pasek: programy + przełączniki widoku (kolejność zmienia się myszą)
        self.act_fav.setToolTip("Pokaż/ukryj panel ulubionych (Ctrl+F9)")
        self.view_actions = {"view:fav": self.act_fav, "view:drives_l": self.act_drives_l,
                             "view:drives_r": self.act_drives_r, "view:details": self.act_details,
                             "view:icons": self.act_icons, "view:tabs_l": self.act_tabs_l, "view:tabs_r": self.act_tabs_r}
        ensure_program_ids(self.config["programs"])
        self.top_bar = TopBar(self)
        self.top_bar.order_changed.connect(self._save_top_bar)
        # górny pasek w przewijanej ramce (kółko myszy / strzałki, gdy ikon jest za dużo)
        holder = QToolBar("Pasek główny", self)
        holder.setObjectName("TopBarHolder")
        holder.setMovable(False)
        holder.setFloatable(False)
        holder.toggleViewAction().setEnabled(False)
        self.top_scroll = TopScroll(self.top_bar)
        holder.addWidget(self.top_scroll)
        self.addToolBar(Qt.TopToolBarArea, holder)
        # przyciski z górnego paska mogą też siedzieć w paskach nawigacji paneli (i odwrotnie)
        for p, key in ((self.left, "left_nav"), (self.right, "right_nav")):
            p.nav.set_factory(self._nav_widget, self)
        self.top_bar.rebuild(self.config["top_bar"])

    def _save_top_bar(self, order):
        self.config["top_bar"] = list(order)
        self.config.save()
        self.statusBar().showMessage("Zapisano układ górnego paska", 2000)

    # ------------------------------------------------------------ przyciski: górny pasek <-> paski nawigacji
    def _bars(self):
        return {"top": self.top_bar, "nav:left": self.left.nav, "nav:right": self.right.nav}

    def keys_in_navs(self):
        """Klucze z górnego paska (programy, przełączniki), które użytkownik przeniósł do pasków nawigacji."""
        return {k for p in (self.left, self.right) for k in p.nav.order if k not in NAV_KEYS and k != "sep"}

    def top_nav_keys(self):
        """Przyciski nawigacji przeniesione na górny pasek (np. „back” dla „nav:back”)."""
        order = getattr(self, "_top_pending", None)
        if order is None:
            order = self.top_bar.order if getattr(self, "top_bar", None) is not None and self.top_bar.order \
                else (self.config.get("top_bar") or [])
        return {k[4:] for k in order if k.startswith("nav:")}

    def _nav_widget(self, key):
        progs = {f"prog:{p['id']}": p for p in self.config["programs"]}
        if key in NAV_KEYS:
            return None
        w = self.top_bar._make(key, progs)
        if isinstance(w, QToolButton) and key not in ("view:mode_l", "view:mode_r"):
            w.setToolButtonStyle(Qt.ToolButtonIconOnly)
            w.setIconSize(QSize(18, 18))
        return w

    def _target_key(self, key, dst):
        if dst == "top":
            return None if key == "path" else ("nav:" + key if key in NAV_KEYS else key)
        return key[4:] if key.startswith("nav:") else key

    def can_move_button(self, src, key, dst):
        k = self._target_key(key, dst)
        if k is None:
            return False
        if src == dst or k == "sep":
            return True
        return k not in self._bars()[dst].order          # bez duplikatów (np. drugi „Wstecz”)

    def queue_button_move(self, src, src_idx, key, dst, dst_idx):
        if not self.can_move_button(src, key, dst):
            return False
        orders = {b: list(bar.order) if b != "top" else [k for k, _w in bar.items]
                  for b, bar in self._bars().items()}
        if not (0 <= src_idx < len(orders[src])) or orders[src][src_idx] != key:
            return False
        orders[src].pop(src_idx)
        if src == dst and dst_idx > src_idx:
            dst_idx -= 1
        orders[dst].insert(dst_idx, self._target_key(key, dst))
        self._pending_buttons = orders
        return True

    def apply_button_moves(self):
        orders = getattr(self, "_pending_buttons", None)
        if not orders:
            return
        self._pending_buttons = None
        self._top_pending = orders["top"]
        self.left.nav.set_order(orders["nav:left"])
        self.right.nav.set_order(orders["nav:right"])
        self._top_pending = None
        self.top_bar.rebuild(orders["top"])
        self.config.update(top_bar=list(self.top_bar.order), left_nav=list(self.left.nav.order),
                           right_nav=list(self.right.nav.order))
        self.config.save()
        self.statusBar().showMessage("Zapisano układ pasków", 2000)

    def build_program_bar(self):
        ensure_program_ids(self.config["programs"])
        self.top_bar.rebuild()
        self.config["top_bar"] = list(self.top_bar.order)
        self.config.save()

    def remove_program(self, prog):
        self.config["programs"].remove(prog)
        key = f"prog:{prog.get('id')}"
        for p, ck in ((self.left, "left_nav"), (self.right, "right_nav")):
            if key in p.nav.order:
                p.nav.set_order([k for k in p.nav.order if k != key])
                self.config[ck] = list(p.nav.order)
        self.build_program_bar()

    def launch(self, prog, files=None):
        """Uruchamia ulubiony program; files = pliki upuszczone na jego przycisk.
        W poleceniu można użyć %F/%U (wszystkie pliki) albo %f/%u (pierwszy) – inaczej pliki idą na koniec.
        %P = folder aktywnego panelu, %O = folder drugiego panelu (np. „dolphin %P”)."""
        args = shlex.split(prog["cmd"])
        files = list(files or [])
        codes = {"%F", "%U", "%f", "%u"}
        out = []
        for a in args:
            if a == "%P":
                if files and not any(x in codes for x in args):
                    out += files            # upuszczone pliki zamiast bieżącego folderu
                    files = []
                elif not self.active.in_network:
                    out.append(self.active.path)
            elif a == "%O":
                if not self.other.in_network:
                    out.append(self.other.path)
            elif a in ("%F", "%U"):
                out += files
            elif a in ("%f", "%u"):
                out += files[:1]
            elif a not in codes and not (len(a) == 2 and a[0] == "%" and a[1] in "ickdDnNvm"):
                out.append(a)
        if files and not any(a in codes for a in args):
            out += files
        if files:
            self.statusBar().showMessage(f"Otwieram w {prog['name']}: {len(files)} plik(ów)", 3000)
        try:
            cwd = self.active.path if os.path.isdir(self.active.path) else str(Path.home())
            subprocess.Popen(out, cwd=cwd, start_new_session=True)
        except OSError as e:
            QMessageBox.warning(self, "Uruchom", f"Nie udało się uruchomić {prog['cmd']}:\n{e}")

    def add_program(self):
        """2.0: lista programów z menu KDE (przycisk „Z pliku…” zostaje jako zapas)."""
        from .openwith import ProgramPickerDialog
        dlg = ProgramPickerDialog(self)
        if dlg.exec() and dlg.result_prog:
            self.add_program_entry(dlg.result_prog)

    def add_program_entry(self, prog, at=None, ask_name=True):
        """Dodaje program do paska; at = indeks w kolejności górnego paska (przeciąganie pliku na pasek)."""
        if ask_name:
            name, ok = QInputDialog.getText(self, "Nazwa na pasku", "Nazwa:", text=prog["name"])
            if not ok or not name.strip():
                return
            prog = dict(prog, name=name.strip())
        self.config["programs"].append(prog)
        ensure_program_ids(self.config["programs"])
        order = list(self.top_bar.order)
        key = f"prog:{prog['id']}"
        if at is None:
            at = order.index("add") if "add" in order else len(order)
        order.insert(max(0, min(at, len(order))), key)
        self.top_bar.rebuild(order)
        self.config["top_bar"] = list(self.top_bar.order)
        self.config.save()

    def set_drive_names(self, mode):
        """Jak podpisywać dyski: nazwa / ścieżka / urządzenie / UUID – wszędzie tak samo."""
        from .filepanel import DRIVE_NAMES
        DRIVE_NAMES["mode"] = mode
        self.config["drive_names"] = mode
        self.config.save()
        for p in (self.left, self.right):
            p.build_drive_bar()
        self.favorites.rebuild()

    def refresh_drives(self):
        """Po zmianie nazwy dysku albo filtra: paski dysków i lewy panel od nowa."""
        for p in (self.left, self.right):
            p.build_drive_bar()
        self.favorites.rebuild()

    def set_drivebar_view(self, key):
        from .filepanel import DRIVE_NAMES
        DRIVE_NAMES["bar_view"] = key
        self.config["drivebar_view"] = key
        self.config.save()
        if key in getattr(self, "drivebar_actions", {}):
            self.drivebar_actions[key].setChecked(True)
        self.refresh_drives()

    def toggle_crumbs(self, on):
        self.config["breadcrumbs"] = bool(on)
        self.config.save()
        for panel in (self.left, self.right):
            panel.path_bar.set_crumbs_enabled(on)

    def _goto(self):
        self.active.path_bar.edit_mode(select_all=True)

    def _show_shortcuts(self):
        from .tools import shortcuts_dialog
        shortcuts_dialog(self)

    def _open_docs(self):
        here = Path(__file__).resolve().parent          # PDF w folderze programu albo katalog wyżej
        pdf = next((p for p in (here / "Rav-Commander-dokumentacja.pdf",
                                here.parent / "Rav-Commander-dokumentacja.pdf") if p.exists()),
                   here / "Rav-Commander-dokumentacja.pdf")
        if pdf.exists():
            from .openwith import open_default
            open_default(str(pdf), self)
        else:
            QMessageBox.information(self, "Dokumentacja", f"Nie znaleziono {pdf}")

    def _about(self):
        import PySide6
        from . import VERSION_DATE, __version__
        box = QMessageBox(self)
        box.setWindowTitle("O programie")
        box.setIconPixmap(QIcon(str(ICON)).pixmap(96, 96))
        box.setText("<h2>Rav Commander</h2><p>Dwupanelowy menedżer plików dla KDE / Garuda Linux</p>"
                    "<table cellpadding='3'>"
                    f"<tr><td><b>Wersja:</b></td><td>{__version__} ({VERSION_DATE})</td></tr>"
                    "<tr><td><b>Data utworzenia:</b></td><td>29 listopada 2026</td></tr>"
                    "<tr><td><b>Kierownik projektu:</b></td><td>Rav</td></tr>"
                    "<tr><td><b>Kodowanie:</b></td><td>Klaudiusz</td></tr>"
                    "</table>"
                    f"<p style='color:gray'>Python {sys.version.split()[0]} · PySide6 {PySide6.__version__} · Qt {qVersion()}<br>"
                    "Ustawienia: ~/.config/rav-commander/config.json</p>")
        box.exec()

    def add_place(self):
        """Ctrl+D: okno „Dodaj miejsce” z folderem aktywnego panelu."""
        self.favorites.add_place(self.active.path)

    def open_place(self, path, how="here", select=None):
        """Otwiera folder z lewego panelu: w aktywnym panelu, w drugim albo w nowej zakładce."""
        if how == "tab_other":                 # nowa karta w drugim panelu, fokus zostaje tutaj
            cur = self.active
            self.other.new_tab(path)
            self.set_active(cur)
            cur.focus_view()
            return
        panel = self.other if how == "other" else self.active
        if how == "tab":
            panel.new_tab(path)
        else:
            panel.set_path(path, select=select)
        self.set_active(panel)
        panel.focus_view()

    def _remember_dir(self, p):
        """Historia folderów do „Ostatnie miejsca” (bez zapisu na dysk przy każdej zmianie)."""
        hist = self.config.setdefault("recent_dirs", [])
        if p in hist:
            hist.remove(p)
        hist.insert(0, p)
        del hist[40:]

    def open_config(self):
        from .config import CONFIG_FILE
        self.config.save()
        self.active.open_path(CONFIG_FILE)

    def lock_favorites(self, on):
        """Kłódka w lewym panelu (1.3): stała szerokość panelu ulubionych, uchwyt splittera nie działa."""
        fav = self.favorites
        if on:
            w = fav.width() if fav.isVisible() and fav.width() > 50 else (self.config.get("splitter") or [200])[0]
            fav.setFixedWidth(max(140, w))
        else:
            fav.setMinimumWidth(140)
            fav.setMaximumWidth(16777215)
        h = self.splitter.handle(1)
        if h is not None:
            h.setEnabled(not on)
            h.setCursor(Qt.ArrowCursor if on else Qt.SplitHCursor)
        self.statusBar().showMessage("Zablokowano szerokość lewego panelu" if on
                                     else "Odblokowano szerokość lewego panelu", 3000)

    def toggle_favorites(self, on):
        self.favorites.setVisible(on)

    def toggle_tabs(self, panel, key, on):
        panel.set_tabs_visible(on)
        self.config[key] = on
        self.config.save()

    def _toggle_drives(self, panel, key, on):
        panel.drive_scroll.setVisible(on)
        self.config[key] = on
        self.config.save()

    def toggle_dark(self, on):
        from .style import apply_look
        self.config["theme"] = "dark" if on else "system"
        self.config.save()
        apply_look(self.config)

    def toggle_hidden(self, on):
        for p in (self.left, self.right):
            p.set_show_hidden(on)

    def preview_in_other(self):
        """Win+klik (albo Ctrl+Alt+klik) na pliku: drugi panel przechodzi w podgląd i pokazuje ten plik."""
        panel = self.sender()
        if not isinstance(panel, FilePanel) or panel.is_preview:
            return
        self.set_active(panel)
        other = self.other_panel(panel)
        if not other.is_preview:
            if getattr(self, "preview", None) is not None and self.preview.isVisible():
                self.preview.close()
            other.set_view("preview")
            other.temp_preview = True          # kliknięcie w folder w tym panelu przywróci zwykły widok
        self.set_active(panel)
        panel.focus_view()
        self.update_panel_previews()

    def end_temp_preview(self):
        """Kliknięcie w folder: podgląd włączony przez Win+klik w drugim panelu wraca do poprzedniego widoku.
        Podgląd włączony ręcznie (menu, Ctrl+4) zostaje."""
        panel = self.sender()
        if not isinstance(panel, FilePanel):
            return
        other = self.other_panel(panel)
        if other.is_preview and getattr(other, "temp_preview", False):
            other.temp_preview = False
            other.set_view(other.last_list_view or "details")

    def set_view(self, mode):
        panel = self.active
        panel.set_view(mode)
        if mode == "preview":
            if getattr(self, "preview", None) is not None and self.preview.isVisible():
                self.preview.close()            # 1.3: okno F3 i podgląd w panelu nie działają naraz
            other = self.other_panel(panel)
            if other.is_preview:
                other.set_view("details")
            self.set_active(other)
            other.focus_view()
            self.update_panel_previews()
        else:
            panel.focus_view()

    # ------------------------------------------------------------ zamknięcie
    def save_layout(self, show=True):
        """Zapisuje cały układ okna i paneli do ~/.config/rav-commander/config.json."""
        c = self.config
        c.update(left_tabs=self.left.tab_paths(), left_tab=self.left.tabs.currentIndex(),
                 right_tabs=self.right.tab_paths(), right_tab=self.right.tabs.currentIndex())
        from . import archive
        c.update(left_path=archive.display(self.left.path), right_path=archive.display(self.right.path),
                 left_view=self.left.view_mode, right_view=self.right.view_mode,
                 left_sort=dict(self.left.sort_state), right_sort=dict(self.right.sort_state),
                 left_zoom=dict(self.left.zoom_state), right_zoom=dict(self.right.zoom_state),
                 show_favorites=self.act_fav.isChecked(), show_hidden=self.act_hidden.isChecked(),
                 geometry=bytes(self.saveGeometry().toBase64()).decode(),
                 window_state=bytes(self.saveState().toBase64()).decode(),
                 splitter=self.splitter.sizes() if self.favorites.isVisible() else
                 [self.config.get("splitter", [200])[0]] + self.splitter.sizes()[1:],
                 button_rows=self.fn_buttons.visible_rows,
                 button_layout=[list(r) for r in self.fn_buttons.rows],
                 top_bar=list(self.top_bar.order),
                 left_nav=list(self.left.nav.order), right_nav=list(self.right.nav.order))
        c.save()
        if show:
            from .config import CONFIG_FILE
            self.statusBar().showMessage(f"Zapamiętano układ w {CONFIG_FILE}", 4000)

    def closeEvent(self, e):
        if not getattr(self, "_no_save", False):      # 1.9: po przywróceniu kopii ustawień nic nie zapisujemy
            self.save_layout(show=False)
        from . import recovery
        recovery.stop(self)
        pb = getattr(self, "player_bar", None)        # 1.7: muzyka w tle nie gra po zamknięciu okna
        if pb is not None:
            pb.shutdown()
        super().closeEvent(e)
