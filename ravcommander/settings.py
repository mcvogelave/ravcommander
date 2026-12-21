"""Okno Opcji: operacje na plikach, wygląd, menu kontekstowe."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QIcon
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QFontDialog, QFormLayout, QGridLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QSpinBox, QTabWidget, QVBoxLayout,
    QWidget,
)

from . import actions, style

SEPARATOR = "— separator —"


class SettingsDialog(QDialog):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("Opcje")
        self.resize(660, 580)
        tabs = QTabWidget()
        tabs.addTab(self._files_tab(), "Operacje na plikach")
        tabs.addTab(self._menu_tab(), "Menu kontekstowe")
        tabs.addTab(self._look_tab(), "Wygląd i terminal")
        tabs.addTab(self._colors_tab(), "Kolory i czcionki")
        tabs.addTab(self._tabs_tab(), "Zakładki")
        tabs.addTab(self._emu_tab(), "Emulatory i 3D")
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Zapisz")
        buttons.button(QDialogButtonBox.Cancel).setText("Anuluj")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addWidget(buttons)

    # ------------------------------------------------------------ zakładki
    def _files_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.cb_overwrite = QCheckBox("Ostrzegaj przed nadpisaniem istniejącego pliku")
        self.cb_copy = QCheckBox("Pytaj o potwierdzenie przed kopiowaniem (F5, przeciąganie)")
        self.cb_move = QCheckBox("Pytaj o potwierdzenie przed przenoszeniem (F6, przeciąganie z Shift)")
        self.cb_trash = QCheckBox("Pytaj o potwierdzenie przed przeniesieniem do kosza (F8, Delete)")
        self.cb_trash.setChecked(self.config.get("confirm_trash", True))
        self.cb_imgw = QCheckBox("Pytaj przed zapisem do obrazów dyskietek .adf/.d64 (.hdf – zawsze)")
        self.cb_imgw.setChecked(self.config.get("confirm_image_write", True))
        self.cb_arcw = QCheckBox("Pytaj przed zapisem do archiwów ZIP/7z (F5, F8, F7 wewnątrz archiwum)")
        self.cb_arcw.setChecked(self.config.get("confirm_archive_write", True))
        self.cb_queue = QCheckBox("Kolejka kopiowania: następne kopiowanie czeka, aż skończy się poprzednie (1.4)")
        self.cb_queue.setToolTip("Wyłączone = wszystkie operacje idą naraz. W oknie operacji z kolejki jest "
                                 "przycisk „Start od razu”.")
        self.cb_queue.setChecked(self.config.get("copy_queue", True))
        self.cb_sortnew = QCheckBox("Nowy katalog/plik (F7, Utwórz nowy) od razu ustawiaj na miejscu wg sortowania")
        self.cb_sortnew.setToolTip("Wyłączone = nowy element zostaje na dole listy, dopóki nie odświeżysz panelu.")
        self.cb_sortnew.setChecked(self.config.get("sort_new_items", True))
        self.cb_overwrite.setChecked(self.config["confirm_overwrite"])
        self.cb_copy.setChecked(self.config["confirm_copy"])
        self.cb_move.setChecked(self.config["confirm_move"])
        for cb in (self.cb_overwrite, self.cb_copy, self.cb_move, self.cb_trash, self.cb_imgw, self.cb_arcw, self.cb_queue,
                   self.cb_sortnew):
            lay.addWidget(cb)
        from PySide6.QtWidgets import QDoubleSpinBox
        hx = QHBoxLayout()
        hx.addWidget(QLabel("Porównanie hex (Ctrl+Shift+F3): pytaj, gdy pliki różnią się rozmiarem o więcej niż"))
        self.sp_hexcmp = QDoubleSpinBox()
        self.sp_hexcmp.setRange(0, 100000)
        self.sp_hexcmp.setDecimals(1)
        self.sp_hexcmp.setSuffix(" MB")
        self.sp_hexcmp.setSpecialValueText("nie pytaj – porównuj wszystko")
        self.sp_hexcmp.setValue(float(self.config.get("hex_compare_limit_mb", 1)))
        hx.addWidget(self.sp_hexcmp)
        hx.addStretch(1)
        lay.addLayout(hx)
        perm = QLabel("Usuwanie na zawsze (Shift+Delete) zawsze pyta o potwierdzenie.")
        perm.setStyleSheet("color: gray;")
        lay.addWidget(perm)
        info = QLabel("Przeciąganie myszą: upuszczenie <b>kopiuje</b> pliki, "
                      "z wciśniętym <b>Shift</b> – przenosi. Upuszczenie na folder wrzuca pliki do niego.")
        info.setWordWrap(True)
        lay.addSpacing(12)
        lay.addWidget(info)
        lay.addSpacing(12)
        btn_info = QLabel("Przyciski na dole okna możesz zamieniać miejscami, przeciągając je myszą.")
        btn_info.setWordWrap(True)
        lay.addWidget(btn_info)
        self.reset_buttons = QPushButton(QIcon.fromTheme("edit-undo"), "Przywróć domyślny układ przycisków")
        self.reset_buttons.setCheckable(True)
        self.reset_buttons.toggled.connect(lambda on: self.reset_buttons.setText(
            "Układ zostanie przywrócony po zapisaniu" if on else "Przywróć domyślny układ przycisków"))
        lay.addWidget(self.reset_buttons, 0, Qt.AlignLeft)
        lay.addStretch(1)
        return w

    def _menu_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("Zaznacz pozycje widoczne w menu pod prawym przyciskiem myszy.\n"
                             "Kolejność zmienisz przyciskami lub przeciągając."))
        self.menu_list = QListWidget()
        self.menu_list.setDragDropMode(QListWidget.InternalMove)
        lay.addWidget(self.menu_list, 1)

        current = self.config["context_menu"] or actions.DEFAULT_CONTEXT_MENU
        shown = [i for i in current if i is None or actions.by_id(i)]
        for aid in shown:
            self._add_row(aid, True)
        for a in actions.ACTIONS:  # reszta funkcji - dostępna, ale wyłączona
            if a.id not in shown:
                self._add_row(a.id, False)

        row = QHBoxLayout()
        for text, icon, slot in (("W górę", "go-up", lambda: self._move(-1)),
                                 ("W dół", "go-down", lambda: self._move(1)),
                                 ("Dodaj separator", "list-add", lambda: self._add_row(None, True,
                                                                                         self.menu_list.currentRow() + 1)),
                                 ("Usuń separator", "list-remove", self._remove_sep),
                                 ("Domyślne", "edit-undo", self._reset_menu)):
            b = QPushButton(QIcon.fromTheme(icon), text)
            b.clicked.connect(slot)
            row.addWidget(b)
        lay.addLayout(row)
        return w

    def _look_tab(self):
        w = QWidget()
        form = QFormLayout(w)
        self.cb_dark = QCheckBox("Wbudowany ciemny motyw (zamiast wyglądu systemu)")
        self.cb_dark.setChecked(self.config["theme"] == "dark")
        form.addRow(self.cb_dark)
        self.cb_messages = QCheckBox("Komunikaty systemowe (pasek pod przyciskami, tekst znika po kilku sekundach)")
        self.cb_messages.setChecked(self.config["show_messages"])
        form.addRow(self.cb_messages)
        self.cb_hover = QCheckBox("W pasku komunikatów pokazuj informacje o pliku pod kursorem myszy")
        self.cb_hover.setChecked(self.config.get("hover_info", True))
        form.addRow(self.cb_hover)
        self.cb_arch = QCheckBox("Wchodź do archiwów (zip, 7z, rar, tar.*, iso…) jak do folderów – Enter albo dwuklik")
        self.cb_arch.setChecked(self.config.get("browse_archives", True))
        form.addRow(self.cb_arch)
        self.cb_thumbs = QCheckBox("Miniatury obrazów w widoku ikon")
        self.cb_thumbs.setChecked(self.config["thumbnails"])
        form.addRow(self.cb_thumbs)
        self.sp_thumb_mb = QSpinBox()
        self.sp_thumb_mb.setRange(1, 2000)
        self.sp_thumb_mb.setSuffix(" MB")
        self.sp_thumb_mb.setValue(int(self.config["thumb_max_mb"]))
        form.addRow("Bez miniatur dla plików większych niż:", self.sp_thumb_mb)
        self.cb_drop = QCheckBox("Upuszczenie plików na ulubiony program (górny pasek) otwiera je w tym programie")
        self.cb_drop.setChecked(self.config["drop_on_programs"])
        form.addRow(self.cb_drop)
        self.ed_term = QLineEdit(self.config["terminal"])
        form.addRow("Terminal (%P = folder):", self.ed_term)
        return w

    def _colors_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        box = QGroupBox("Kolory wbudowanego ciemnego motywu")
        grid = QGridLayout(box)
        self.colors = style.colors_from(self.config.get("theme_colors"))
        self.color_buttons = {}
        self.preset = QComboBox()
        self.preset.addItem("— własne —")
        for name in style.PRESETS:
            self.preset.addItem(name)
        cur = next((n for n, c in style.PRESETS.items() if c == self.colors), None)
        if cur:
            self.preset.setCurrentText(cur)
        self.preset.setToolTip("Wybranie zestawu włącza też wbudowany ciemny motyw")
        self.preset.activated.connect(self._apply_preset)
        grid.addWidget(QLabel("Gotowy zestaw:"), 0, 0)
        grid.addWidget(self.preset, 0, 1)
        for r, (key, name) in enumerate(style.COLOR_NAMES.items(), start=1):
            grid.addWidget(QLabel(name + ":"), r, 0)
            b = QPushButton()
            b.setMinimumWidth(130)
            b.clicked.connect(lambda _=False, k=key: self._pick_color(k))
            self.color_buttons[key] = b
            grid.addWidget(b, r, 1)
            self._show_color(key)
        reset = QPushButton(QIcon.fromTheme("edit-undo"), "Kolory domyślne")
        reset.clicked.connect(self._reset_colors)
        grid.addWidget(reset, len(style.COLOR_NAMES) + 1, 1)
        note = QLabel("Kolory działają przy włączonym wbudowanym ciemnym motywie "
                      "(zakładka „Wygląd i terminal” albo Widok → Wbudowany ciemny motyw). "
                      "W wyglądzie systemu kolory ustawia KDE.")
        note.setWordWrap(True)
        note.setStyleSheet("color: gray;")
        lay.addWidget(box)
        lay.addWidget(note)

        fbox = QGroupBox("Czcionki")
        ff = QFormLayout(fbox)
        self.fonts = {"font": self.config.get("font") or "", "list_font": self.config.get("list_font") or ""}
        self.font_buttons = {}
        for key, name in (("font", "Czcionka programu:"), ("list_font", "Czcionka list plików:")):
            row = QHBoxLayout()
            b = QPushButton()
            b.clicked.connect(lambda _=False, k=key: self._pick_font(k))
            d = QPushButton(QIcon.fromTheme("edit-undo"), "")
            d.setToolTip("Przywróć systemową")
            d.clicked.connect(lambda _=False, k=key: self._set_font(k, ""))
            row.addWidget(b, 1)
            row.addWidget(d)
            self.font_buttons[key] = b
            ff.addRow(name, row)
            self._set_font(key, self.fonts[key])
        lay.addWidget(fbox)
        lay.addStretch(1)
        return w

    def _show_color(self, key):
        c = QColor(self.colors[key])
        b = self.color_buttons[key]
        b.setText(c.name())
        fg = "#000000" if c.lightness() > 140 else "#ffffff"
        b.setStyleSheet(f"background: {c.name()}; color: {fg}; border: 1px solid gray; padding: 4px;")

    def _pick_color(self, key):
        c = QColorDialog.getColor(QColor(self.colors[key]), self, style.COLOR_NAMES[key])
        if c.isValid():
            self.colors[key] = c.name()
            self._show_color(key)
            self.preset.setCurrentIndex(0)

    def _apply_preset(self, i):
        name = self.preset.itemText(i)
        if name not in style.PRESETS:
            return
        self.colors = dict(style.PRESETS[name])
        for k in self.colors:
            self._show_color(k)
        self.cb_dark.setChecked(True)

    def _reset_colors(self):
        self.colors = dict(style.DEFAULT_COLORS)
        for k in self.colors:
            self._show_color(k)

    def _pick_font(self, key):
        from PySide6.QtWidgets import QApplication
        start = style.font_from(self.fonts[key]) or style.font_from(self.fonts["font"]) or QApplication.font()
        ok, f = QFontDialog.getFont(start, self, "Wybierz czcionkę")
        if isinstance(ok, QFont):      # różne wersje PySide zwracają (ok, font) albo (font, ok)
            ok, f = f, ok
        if ok:
            self._set_font(key, f.toString())

    def _set_font(self, key, text):
        self.fonts[key] = text
        f = style.font_from(text)
        b = self.font_buttons[key]
        if f is None:
            b.setText("systemowa" if key == "font" else "taka jak programu")
            b.setFont(QFont())
        else:
            b.setText(f"{f.family()}, {f.pointSize()} pt")
            b.setFont(f)

    def _tabs_tab(self):
        w = QWidget()
        form = QFormLayout(w)
        self.cb_tabs_l = QCheckBox("Pokaż pasek zakładek w lewym panelu")
        self.cb_tabs_l.setChecked(self.config["left_show_tabs"])
        self.cb_tabs_r = QCheckBox("Pokaż pasek zakładek w prawym panelu")
        self.cb_tabs_r.setChecked(self.config["right_show_tabs"])
        form.addRow(self.cb_tabs_l)
        form.addRow(self.cb_tabs_r)
        self.cmb_new_tab = QComboBox()
        self.cmb_new_tab.addItem("w bieżącym folderze", "current")
        self.cmb_new_tab.addItem("w katalogu domowym", "home")
        self.cmb_new_tab.setCurrentIndex(0 if self.config["new_tab"] != "home" else 1)
        form.addRow("Nowa zakładka otwiera się:", self.cmb_new_tab)
        info = QLabel("Ctrl+T nowa zakładka, Ctrl+W zamknij, Ctrl+Tab / Ctrl+Shift+Tab przełączanie.\n"
                      "Środkowy przycisk myszy zamyka zakładkę, podwójne kliknięcie obok – nowa.\n"
                      "Gdy zakładek jest dużo: przewijaj kółkiem myszy albo chwyć pasek i przesuń.\n"
                      "Kolejność zakładek: prawy przycisk myszy → Przesuń w lewo / w prawo.")
        info.setStyleSheet("color: gray;")
        form.addRow(info)
        return w

    def _emu_tab(self):
        from . import emulators
        cur = emulators.settings(self.config)
        w = QWidget()
        form = QFormLayout(w)
        self.cmb_amiga_emu = QComboBox()
        self.cmb_amiga_emu.addItem("Amiberry", "amiberry")
        self.cmb_amiga_emu.addItem("FS-UAE", "fs-uae")
        self.cmb_amiga_emu.setCurrentIndex(0 if cur["amiga_emu"] == "amiberry" else 1)
        form.addRow("Emulator Amigi:", self.cmb_amiga_emu)
        self.ed_emu = {}
        for key, label in (("c64", "Commodore 64 (.d64 .prg .t64 .crt …):"),
                           ("amiga", "Amiga – dyskietki (.adf .dms .ipf):"),
                           ("amiga_hd", "Amiga – twarde dyski (.hdf):"),
                           ("amiga_whd", "Amiga – gry WHDLoad (.lha):")):
            ed = QLineEdit(cur.get(key, ""))
            self.ed_emu[key] = ed
            form.addRow(label, ed)

        def emu_changed(_i):
            preset = emulators.EMULATOR_SETS[self.cmb_amiga_emu.currentData()]
            for k, v in preset.items():
                self.ed_emu[k].setText(v)
        self.cmb_amiga_emu.currentIndexChanged.connect(emu_changed)
        self.cmb_model = {}
        for key, label in (("amiga_model", "Model Amigi dla dyskietek:"),
                           ("amiga_hd_model", "Model Amigi dla dysków i WHDLoad:")):
            cb = QComboBox()
            cb.setEditable(True)
            cb.addItems(emulators.AMIGA_MODELS)
            cb.setCurrentText(cur[key])
            self.cmb_model[key] = cb
            form.addRow(label, cb)
        info = QLabel("%f = plik, %m = model Amigi, %F = wszystkie zaznaczone dyskietki (do stacji DF0–DF3).\n"
                      "Puste polecenie WHDLoad = .lha nie ma „Uruchom w emulatorze”.\n\n"
                      "Uruchamianie: prawy przycisk myszy → „Uruchom w emulatorze” albo Shift+F3.\n"
                      "VICE: sudo pacman -S vice · Amiberry: yay -S amiberry · FS-UAE: sudo pacman -S fs-uae.\n"
                      "Kickstarty: Amiberry szuka ich w swoim folderze kickstarts, FS-UAE w\n"
                      "~/Dokumenty/FS-UAE/Kickstarts (bez nich oba uruchamiają wbudowany AROS).")
        info.setStyleSheet("color: gray;")
        form.addRow(info)
        from . import model3d
        found = model3d.find_viewers()
        self.ed_3d = QLineEdit(self.config.get("viewer_3d", ""))
        self.ed_3d.setPlaceholderText("puste = " + (found[0][0] if found else "wykryj F3D / Exhibit / MeshLab / Blender"))
        form.addRow("Przeglądarka 3D (.fbx .lwo .3ds .obj …):", self.ed_3d)
        info3d = QLabel("Np. „f3d %f” albo dla flatpaka „flatpak run --file-forwarding io.github.f3d_app.f3d @@ %f @@”.\n"
                        "Wykryte: " + (", ".join(v[0] for v in found) or "brak") +
                        ". Obrazek w podglądzie robi F3D (pakiet albo flatpak).")
        info3d.setStyleSheet("color: gray;")
        form.addRow(info3d)
        self.cb_macbin = QCheckBox("Pliki Maca z zasobami (dyski HFS) jako MacBinary .bin zamiast „plik” + „plik.rsrc”")
        self.cb_macbin.setToolTip("MacBinary trzyma dane, zasoby, typ i twórcę w jednym pliku – dla emulatorów Maca (1.4)")
        self.cb_macbin.setChecked(bool(self.config.get("hfs_macbinary", False)))
        form.addRow(self.cb_macbin)
        b = QPushButton("Przywróć domyślne")

        def reset():
            self.ed_emu["c64"].setText(emulators.DEFAULT_EMULATORS["c64"])
            emu_changed(0)
        b.clicked.connect(reset)
        form.addRow(b)
        return w

    # ------------------------------------------------------------ lista menu
    def _add_row(self, aid, checked, at=None):
        if aid is None:
            it = QListWidgetItem(SEPARATOR)
            it.setForeground(Qt.gray)
        else:
            a = actions.by_id(aid)
            it = QListWidgetItem(QIcon.fromTheme(a.icon or ""), f"{a.label}" + (f"   ({a.key})" if a.key else ""))
        it.setData(Qt.UserRole, aid)
        it.setFlags(it.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsDragEnabled)
        it.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        if at is None:
            self.menu_list.addItem(it)
        else:
            self.menu_list.insertItem(max(0, at), it)
            self.menu_list.setCurrentItem(it)

    def _move(self, d):
        r = self.menu_list.currentRow()
        if r < 0 or not 0 <= r + d < self.menu_list.count():
            return
        it = self.menu_list.takeItem(r)
        self.menu_list.insertItem(r + d, it)
        self.menu_list.setCurrentRow(r + d)

    def _remove_sep(self):
        it = self.menu_list.currentItem()
        if it and it.data(Qt.UserRole) is None:
            self.menu_list.takeItem(self.menu_list.row(it))

    def _reset_menu(self):
        self.menu_list.clear()
        for aid in actions.DEFAULT_CONTEXT_MENU:
            self._add_row(aid, True)
        for a in actions.ACTIONS:
            if a.id not in actions.DEFAULT_CONTEXT_MENU:
                self._add_row(a.id, False)

    def menu_items(self):
        out = []
        for i in range(self.menu_list.count()):
            it = self.menu_list.item(i)
            if it.checkState() == Qt.Checked:
                aid = it.data(Qt.UserRole)
                if aid is None and (not out or out[-1] is None):
                    continue  # bez podwójnych separatorów
                out.append(aid)
        while out and out[-1] is None:
            out.pop()
        return out

    # ------------------------------------------------------------ zapis
    def apply(self):
        c = self.config
        c["confirm_overwrite"] = self.cb_overwrite.isChecked()
        c["confirm_copy"] = self.cb_copy.isChecked()
        c["confirm_move"] = self.cb_move.isChecked()
        c["confirm_trash"] = self.cb_trash.isChecked()
        c["confirm_image_write"] = self.cb_imgw.isChecked()
        c["confirm_archive_write"] = self.cb_arcw.isChecked()
        c["copy_queue"] = self.cb_queue.isChecked()
        c["sort_new_items"] = self.cb_sortnew.isChecked()
        c["hex_compare_limit_mb"] = self.sp_hexcmp.value()
        c["context_menu"] = self.menu_items()
        c["theme"] = "dark" if self.cb_dark.isChecked() else "system"
        c["terminal"] = self.ed_term.text().strip() or "konsole --workdir %P -e fish"
        c["show_messages"] = self.cb_messages.isChecked()
        c["hover_info"] = self.cb_hover.isChecked()
        c["thumbnails"] = self.cb_thumbs.isChecked()
        c["browse_archives"] = self.cb_arch.isChecked()
        c["thumb_max_mb"] = self.sp_thumb_mb.value()
        c["drop_on_programs"] = self.cb_drop.isChecked()
        c["theme_colors"] = None if self.colors == style.DEFAULT_COLORS else dict(self.colors)
        c["font"] = self.fonts["font"]
        c["list_font"] = self.fonts["list_font"]
        c["left_show_tabs"] = self.cb_tabs_l.isChecked()
        c["right_show_tabs"] = self.cb_tabs_r.isChecked()
        c["new_tab"] = self.cmb_new_tab.currentData()
        c["viewer_3d"] = self.ed_3d.text().strip()
        c["hfs_macbinary"] = self.cb_macbin.isChecked()
        from . import retro
        retro.HFS_MACBINARY = c["hfs_macbinary"]
        from . import emulators
        emu = {k: e.text().strip() for k, e in self.ed_emu.items()}
        emu.update({k: cb.currentText().strip() or emulators.DEFAULT_EMULATORS[k] for k, cb in self.cmb_model.items()})
        emu["amiga_emu"] = self.cmb_amiga_emu.currentData()
        base = dict(emulators.DEFAULT_EMULATORS, **emulators.EMULATOR_SETS[emu["amiga_emu"]])
        c["emulators"] = {k: v for k, v in emu.items() if k == "amiga_emu" or v != base.get(k)}
        if emu.get("amiga_whd") == "" and base.get("amiga_whd"):
            c["emulators"]["amiga_whd"] = "-"           # świadomie wyłączone
        if self.reset_buttons.isChecked():
            c["button_layout"] = None
        c.save()
