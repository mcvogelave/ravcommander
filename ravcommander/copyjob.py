"""Kopiowanie i przenoszenie w tle z oknem postępu (od wersji 1.2).

Okno pokazuje postęp całości i bieżącego pliku, prędkość i pozostały czas, ma przyciski
Pauza/Wznów i Anuluj. Gdy plik już istnieje, pyta: Zastąp / Pomiń / Zmień nazwę (z gotową
propozycją „nazwa (2).ext”) / Zastąp, jeśli starszy – z opcją „dla wszystkich”.

Praca idzie w osobnym wątku (threading), z oknem rozmawia tylko przez sygnały Qt, więc program
nie zamarza nawet przy wielu GB. Anulowanie usuwa niedokończony plik.
"""
import errno
import os
import shutil
import stat
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton,
    QVBoxLayout, QWidget,
)

from .fileops import human_size

CHUNK = 4 * 1024 * 1024
SYNC_FROM = 16 * 1024 * 1024      # 2.0: pliki od tego rozmiaru zapisujemy na dysk porcjami (prawdziwy postęp)
SYNC_EVERY = 32 * 1024 * 1024

REPLACE, SKIP, RENAME, REPLACE_OLDER, CANCEL = "replace", "skip", "rename", "older", "cancel"


class Canceled(Exception):
    pass


def free_name(target: Path) -> Path:
    """Pierwsza wolna nazwa: „plik (2).txt”, „plik (3).txt”… (dla folderów bez rozszerzenia)."""
    if not target.exists() and not target.is_symlink():
        return target
    name = target.name
    if target.is_dir() or name.startswith(".") and name.count(".") == 1:
        stem, ext = name, ""
    else:
        low = name.lower()
        for double in (".tar.gz", ".tar.xz", ".tar.bz2", ".tar.zst"):
            if low.endswith(double):
                stem, ext = name[: -len(double)], name[-len(double):]
                break
        else:
            stem, ext = (name.rsplit(".", 1)[0], "." + name.rsplit(".", 1)[1]) if "." in name.strip(".") else (name, "")
    n = 2
    while True:
        cand = target.with_name(f"{stem} ({n}){ext}")
        if not cand.exists() and not cand.is_symlink():
            return cand
        n += 1


def fmt_time(sec):
    sec = int(sec)
    if sec < 60:
        return f"{sec} s"
    if sec < 3600:
        return f"{sec // 60} min {sec % 60:02d} s"
    return f"{sec // 3600} h {sec % 3600 // 60:02d} min"


class _Worker(QObject):
    progress = Signal(object, object, str, object, object)   # bajty zrobione, bajty razem, plik, bieżący zrobione/razem
    counts = Signal(int, int)                                  # pliki zrobione, pliki razem
    status = Signal(str)
    conflict = Signal(str, str)                                # źródło, cel → okno pyta, odpowiedź w self.answer
    finished = Signal(int, list, bool)                         # zrobione elementy, błędy, anulowano
    extract_progress = Signal(int, str)                        # rozpakowywanie z archiwum: procent, plik

    def __init__(self, paths, dest, move, ask_overwrite, extract=None):
        super().__init__()
        self.extract = extract                 # {"archive", "rels", "password"} – kopiowanie z archiwum
        self.paths = [Path(p) for p in paths]
        self.dest = Path(dest)
        self.move = move
        self.ask_overwrite = ask_overwrite
        self.pause = threading.Event()
        self.pause.set()                       # ustawione = pracuje
        self.cancel = False
        self.answer_ready = threading.Event()
        self.answer = None                     # (decyzja, nowa_nazwa, dla_wszystkich)
        self.policy = None                     # decyzja „dla wszystkich”
        self.total = self.done = 0
        self.files_total = self.files_done = 0
        self.errors = []

    # ------------------------------------------------------------ pomocnicze
    def _check(self):
        self.pause.wait()
        if self.cancel:
            raise Canceled

    def _scan(self, p: Path):
        try:
            st = p.lstat()
        except OSError:
            return 0, 0
        if stat.S_ISDIR(st.st_mode):
            size, n = 0, 0
            stack = [p]
            while stack:
                if self.cancel:
                    raise Canceled
                d = stack.pop()
                try:
                    with os.scandir(d) as it:
                        for e in it:
                            try:
                                if e.is_dir(follow_symlinks=False):
                                    stack.append(Path(e.path))
                                else:
                                    n += 1
                                    if e.is_file(follow_symlinks=False):
                                        size += e.stat(follow_symlinks=False).st_size
                            except OSError:
                                pass
                except OSError:
                    pass
            return size, n
        return (st.st_size if stat.S_ISREG(st.st_mode) else 0), 1

    def _ask(self, src: Path, dst: Path):
        """Plik istnieje: zwraca (REPLACE/SKIP/RENAME, docelowa ścieżka)."""
        if not self.ask_overwrite:
            return REPLACE, dst
        decision = self.policy
        new_name = None
        if decision is None:
            self.answer_ready.clear()
            self.conflict.emit(str(src), str(dst))
            while not self.answer_ready.wait(0.2):
                if self.cancel:
                    raise Canceled
            decision, new_name, for_all = self.answer
            if decision == CANCEL:
                raise Canceled
            if for_all:
                self.policy = decision
        if decision == REPLACE_OLDER:
            try:
                newer = src.lstat().st_mtime > dst.lstat().st_mtime
            except OSError:
                newer = True
            return (REPLACE, dst) if newer else (SKIP, dst)
        if decision == RENAME:
            new = dst.with_name(new_name) if new_name and not self.policy else dst
            return RENAME, free_name(new)
        return decision, dst

    def _copy_file(self, src: Path, dst: Path):
        st = src.lstat()
        if stat.S_ISLNK(st.st_mode):
            os.symlink(os.readlink(src), dst)
            return
        if not stat.S_ISREG(st.st_mode):
            shutil.copy2(src, dst, follow_symlinks=False)
            return
        size = st.st_size
        cur = 0
        big = size >= SYNC_FROM
        unsynced = 0
        try:
            with open(src, "rb") as fi, open(dst, "wb") as fo:
                while True:
                    self._check()
                    buf = fi.read(CHUNK)
                    if not buf:
                        break
                    fo.write(buf)
                    cur += len(buf)
                    self.done += len(buf)
                    unsynced += len(buf)
                    if big and unsynced >= SYNC_EVERY:
                        # 2.0: bez tego Linux zbiera gigabajty w pamięci (pamięć podręczna zapisu), pasek
                        # dochodzi do 100%, a dysk zapisuje jeszcze przez minuty. Zapis porcjami = prawdziwy postęp.
                        self._flush(fo)
                        unsynced = 0
                    self.progress.emit(self.done, self.total, src.name, cur, size)
                if big:
                    self.status.emit(f"{src.name} – zapisuję na dysk…")
                    self._flush(fo)
            shutil.copystat(src, dst, follow_symlinks=False)
        except BaseException:
            try:
                dst.unlink()                     # nie zostawiamy połówki pliku
            except OSError:
                pass
            raise

    @staticmethod
    def _flush(fo):
        """Zapisuje na dysk to, co czeka w pamięci, i zwalnia te strony z pamięci podręcznej."""
        fo.flush()
        try:
            os.fdatasync(fo.fileno())
            os.posix_fadvise(fo.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        except (OSError, AttributeError):
            pass                                 # np. system plików bez fsync (część FUSE) – trudno

    def _remove(self, p: Path):
        if p.is_dir() and not p.is_symlink():
            shutil.rmtree(p)
        else:
            p.unlink()

    def _item(self, src: Path, dst: Path):
        """Kopiuje/przenosi jeden element (plik albo całe drzewo). Zwraca True, gdy coś zrobiono."""
        self._check()
        is_dir = src.is_dir() and not src.is_symlink()
        if dst.exists() or dst.is_symlink():
            if is_dir and dst.is_dir() and not dst.is_symlink():
                pass                              # folder już jest: scalamy, pytamy o pliki w środku
            else:
                decision, dst = self._ask(src, dst)
                if decision == SKIP:
                    size, n = self._scan(src)
                    self.done += size
                    self.files_done += n
                    self.counts.emit(self.files_done, self.files_total)
                    return False
                if decision == REPLACE:
                    self._remove(dst)
        if self.move:                             # ten sam dysk: zwykła zmiana nazwy, natychmiast
            try:
                if not dst.exists():
                    os.rename(src, dst)
                    size, n = self._scan(dst)
                    self.done += size
                    self.files_done += n
                    self.counts.emit(self.files_done, self.files_total)
                    self.progress.emit(self.done, self.total, src.name, 1, 1)
                    return True
            except OSError as e:
                if e.errno != errno.EXDEV:
                    raise
        if is_dir:
            dst.mkdir(exist_ok=True)
            with os.scandir(src) as it:
                entries = sorted(it, key=lambda e: e.name)
            for e in entries:
                try:
                    self._item(Path(e.path), dst / e.name)
                except Canceled:
                    raise
                except OSError as err:
                    self.errors.append(f"{e.path}: {err.strerror or err}")
            try:
                shutil.copystat(src, dst)
            except OSError:
                pass
            if self.move:
                try:
                    src.rmdir()                   # usunie się tylko, gdy wszystko przeniesiono
                except OSError:
                    pass
        else:
            self.status.emit(src.name)
            self._copy_file(src, dst)
            self.files_done += 1
            self.counts.emit(self.files_done, self.files_total)
            if self.move:
                src.unlink()
        return True

    # ------------------------------------------------------------ główna pętla
    def _unpack(self):
        """Kopiowanie z archiwum: najpierw wypakowanie do folderu tymczasowego, potem zwykłe kopiowanie."""
        from . import archive
        ex = self.extract
        self._tmp = archive.temp_dir()
        self.status.emit("Rozpakowuję z archiwum…")

        def cancel():
            self.pause.wait()                  # pauza: 7z/tar czeka, aż odbierzemy dane
            return self.cancel
        try:
            archive.extract(ex["archive"], ex["rels"], self._tmp,
                            lambda pct, name: self.extract_progress.emit(pct, name), cancel, ex.get("password"))
        except archive.Canceled:
            raise Canceled
        except PermissionError:
            raise OSError("Złe hasło do archiwum.")
        self.extract_progress.emit(100, "")
        self.paths = [Path(self._tmp) / r for r in ex["rels"] if (Path(self._tmp) / r).exists()
                      or (Path(self._tmp) / r).is_symlink()]

    def run(self):
        done_items = 0
        canceled = False
        self._tmp = None
        try:
            if self.extract:
                try:
                    self._unpack()
                except OSError as e:
                    self.errors.append(f"{Path(self.extract['archive']).name}: {e}")
                    self.paths = []
            self.status.emit("Liczę pliki…")
            for p in self.paths:
                s, n = self._scan(p)
                self.total += s
                self.files_total += n
            self.counts.emit(0, self.files_total)
            for src in self.paths:
                dst = self.dest / src.name
                try:
                    if src.resolve() == dst.resolve():
                        if self.move:
                            continue
                        dst = free_name(dst)      # kopia w tym samym folderze: „plik (2).txt”
                    if src.is_dir() and not src.is_symlink() and self.dest.resolve().is_relative_to(src.resolve()):
                        self.errors.append(f"Nie można skopiować „{src.name}” do samego siebie.")
                        continue
                    if self._item(src, dst):
                        done_items += 1
                except Canceled:
                    raise
                except OSError as e:
                    self.errors.append(f"{src}: {e.strerror or e}")
        except Canceled:
            canceled = True
        if self._tmp:
            from . import archive
            archive.remove_temp(self._tmp)
        self.finished.emit(done_items, self.errors, canceled)


class ConflictDialog(QDialog):
    """Plik już istnieje: Zastąp / Pomiń / Zmień nazwę / Zastąp, jeśli starszy."""

    def __init__(self, parent, src, dst, move):
        super().__init__(parent)
        self.setWindowTitle("Plik już istnieje")
        self.result_value = (CANCEL, None, False)
        src, dst = Path(src), Path(dst)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"W folderze docelowym jest już <b>{dst.name}</b>."))

        def info(p):
            try:
                st = p.lstat()
                when = time.strftime("%d.%m.%Y %H:%M", time.localtime(st.st_mtime))
                size = "folder" if p.is_dir() else human_size(st.st_size)
                return f"{size}, zmieniony {when}", st.st_mtime
            except OSError:
                return "?", 0
        s_txt, s_t = info(src)
        d_txt, d_t = info(dst)
        g = QGridLayout()
        g.addWidget(QLabel("Nowy:"), 0, 0)
        g.addWidget(QLabel(s_txt + ("  (nowszy)" if s_t > d_t else "")), 0, 1)
        g.addWidget(QLabel("Istniejący:"), 1, 0)
        g.addWidget(QLabel(d_txt + ("  (nowszy)" if d_t > s_t else "")), 1, 1)
        lay.addLayout(g)
        row = QHBoxLayout()
        row.addWidget(QLabel("Nowa nazwa:"))
        self.name = QLineEdit(free_name(dst).name)
        row.addWidget(self.name, 1)
        lay.addLayout(row)
        self.all = QCheckBox("Zrób tak dla wszystkich kolejnych konfliktów")
        lay.addWidget(self.all)
        btns = QHBoxLayout()
        for text, icon, val in (("Zastąp", "document-replace", REPLACE), ("Pomiń", "go-next-skip", SKIP),
                                ("Zmień nazwę", "edit-rename", RENAME),
                                ("Zastąp, jeśli starszy", "view-refresh", REPLACE_OLDER),
                                ("Anuluj", "dialog-cancel", CANCEL)):
            b = QPushButton(QIcon.fromTheme(icon), text)
            b.clicked.connect(lambda _=False, v=val: self._choose(v))
            btns.addWidget(b)
            if val == RENAME:
                b.setDefault(True)
        lay.addLayout(btns)
        # 1.3: od razu decyzja dla wszystkich duplikatów
        btns2 = QHBoxLayout()
        btns2.addWidget(QLabel("Dla wszystkich:"))
        for text, icon, val in (("Zastąp wszystkie", "document-replace", REPLACE),
                                ("Pomiń wszystkie", "go-next-skip", SKIP),
                                ("Zmień nazwy wszystkim", "edit-rename", RENAME)):
            b = QPushButton(QIcon.fromTheme(icon), text)
            b.clicked.connect(lambda _=False, v=val: self._choose(v, True))
            btns2.addWidget(b)
        btns2.addStretch(1)
        lay.addLayout(btns2)
        self.all.toggled.connect(lambda on: self.name.setEnabled(not on))

    def _choose(self, v, for_all=None):
        all_ = self.all.isChecked() if for_all is None else for_all
        name = self.name.text().strip()
        if v == RENAME and not all_ and (not name or "/" in name):
            QMessageBox.warning(self, "Zmień nazwę", "Podaj poprawną nazwę pliku.")
            return
        self.result_value = (v, name, all_)
        self.accept()


class RenameConflictDialog(QDialog):
    """Zmiana nazwy na zajętą w tym samym folderze: Zastąp / Zmień nazwę / Anuluj (2.01)."""

    def __init__(self, parent, src, dst):
        super().__init__(parent)
        self.setWindowTitle("Zmień nazwę")
        self.result_value = (CANCEL, None, False)
        src, dst = Path(src), Path(dst)
        lay = QVBoxLayout(self)
        head = QLabel(f"W tym folderze jest już „{dst.name}”.")
        head.setTextFormat(Qt.PlainText)
        lay.addWidget(head)
        g = QGridLayout()
        for row, (label, p) in enumerate((("Zmieniasz nazwę:", src), ("Istniejący:", dst))):
            try:
                st = p.lstat()
                when = time.strftime("%d.%m.%Y %H:%M", time.localtime(st.st_mtime))
                info = f"{p.name} – {'folder' if p.is_dir() else human_size(st.st_size)}, zmieniony {when}"
            except OSError:
                info = p.name
            lab = QLabel(info)
            lab.setTextFormat(Qt.PlainText)
            g.addWidget(QLabel(label), row, 0)
            g.addWidget(lab, row, 1)
        lay.addLayout(g)
        lay.addWidget(QLabel("„Zastąp” przenosi istniejący do kosza."))
        row = QHBoxLayout()
        row.addWidget(QLabel("Inna nazwa:"))
        self.name = QLineEdit(free_name(dst).name)
        row.addWidget(self.name, 1)
        lay.addLayout(row)
        btns = QHBoxLayout()
        btns.addStretch(1)
        for text, icon, val in (("Zastąp", "document-replace", REPLACE), ("Zmień nazwę", "edit-rename", RENAME),
                                ("Anuluj", "dialog-cancel", CANCEL)):
            b = QPushButton(QIcon.fromTheme(icon), text)
            b.clicked.connect(lambda _=False, v=val: self._choose(v))
            btns.addWidget(b)
            b.setDefault(val == RENAME)
        lay.addLayout(btns)

    def _choose(self, v):
        name = self.name.text().strip()
        if v == RENAME and (not name or "/" in name):
            QMessageBox.warning(self, "Zmień nazwę", "Podaj poprawną nazwę pliku.")
            return
        self.result_value = (v, name, False)
        self.accept()


class CopyDialog(QWidget):
    """Okno postępu jednej operacji kopiowania/przenoszenia."""

    def __init__(self, win, paths, dest, move, ask_overwrite, on_done=None, extract=None, policy=None,
                 queued=False):
        super().__init__(win, Qt.Window)
        self.win = win
        self.move = move
        self.on_done = on_done
        title = "Przenoszenie" if move else ("Kopiowanie z archiwum" if extract else "Kopiowanie")
        self.setWindowTitle(f"{title} – Rav Commander")
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(520, 0)
        lay = QVBoxLayout(self)
        what = f"„{Path(paths[0]).name}”" if len(paths) == 1 else f"{len(paths)} elementów"
        head = QLabel(f"<b>{title}</b> {what}<br><small>do: {dest}</small>")
        head.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(head)
        self.extract_bar = None
        if extract:
            self.extract_label = QLabel(f"Rozpakowywanie z „{Path(extract['archive']).name}”:")
            lay.addWidget(self.extract_label)
            self.extract_bar = QProgressBar()
            self.extract_bar.setRange(0, 100)
            lay.addWidget(self.extract_bar)
        self.file_label = QLabel("Liczę pliki…")
        self.file_label.setMinimumWidth(0)
        lay.addWidget(self.file_label)
        self.file_bar = QProgressBar()
        self.file_bar.setRange(0, 1000)
        lay.addWidget(self.file_bar)
        lay.addWidget(QLabel("Całość:"))
        self.total_bar = QProgressBar()
        self.total_bar.setRange(0, 1000)
        lay.addWidget(self.total_bar)
        self.info = QLabel(" ")
        lay.addWidget(self.info)
        pol = QHBoxLayout()
        pol.addWidget(QLabel("Gdy plik już istnieje:"))
        self.cmb_policy = QComboBox()
        for text, val in (("pytaj", None), ("zastąp wszystkie", REPLACE), ("pomiń wszystkie", SKIP),
                          ("zmień nazwy wszystkim", RENAME), ("zastąp tylko starsze", REPLACE_OLDER)):
            self.cmb_policy.addItem(text, val)
        if not ask_overwrite:
            self.cmb_policy.setItemText(0, "zastąp (bez pytania – Opcje)")
        self.cmb_policy.currentIndexChanged.connect(self._policy_changed)
        pol.addWidget(self.cmb_policy, 1)
        lay.addLayout(pol)
        btns = QHBoxLayout()
        self.btn_now = QPushButton(QIcon.fromTheme("media-skip-forward"), "Start od razu")
        self.btn_now.setToolTip("Nie czekaj na poprzednie kopiowanie – zacznij teraz (równolegle)")
        self.btn_now.clicked.connect(self.start_now)
        self.btn_now.hide()
        btns.addWidget(self.btn_now)
        btns.addStretch(1)
        self.btn_pause = QPushButton(QIcon.fromTheme("media-playback-pause"), "Pauza")
        self.btn_pause.clicked.connect(self.toggle_pause)
        self.btn_cancel = QPushButton(QIcon.fromTheme("dialog-cancel"), "Anuluj")
        self.btn_cancel.clicked.connect(self.cancel)
        btns.addWidget(self.btn_pause)
        btns.addWidget(self.btn_cancel)
        lay.addLayout(btns)

        self.w = _Worker(paths, dest, move, ask_overwrite, extract)
        if policy is not None:
            self.w.policy = policy
            self.w.ask_overwrite = True
            i = self.cmb_policy.findData(policy)
            if i >= 0:
                self.cmb_policy.blockSignals(True)
                self.cmb_policy.setCurrentIndex(i)
                self.cmb_policy.blockSignals(False)
        self.w.extract_progress.connect(self._extract_progress, Qt.QueuedConnection)
        self.w.progress.connect(self._progress, Qt.QueuedConnection)
        self.w.counts.connect(self._counts, Qt.QueuedConnection)
        self.w.status.connect(lambda t: self.file_label.setText(t), Qt.QueuedConnection)
        self.w.conflict.connect(self._conflict, Qt.QueuedConnection)
        self.w.finished.connect(self._finished, Qt.QueuedConnection)
        self._samples = []          # (czas, bajty) do liczenia prędkości z ostatnich sekund
        self._files = (0, 0)
        self._last = (0, 0)
        self._paused_at = None
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(500)
        self.thread = threading.Thread(target=self.w.run, daemon=True)
        self._done = False
        self.started = False
        if queued:                                   # 1.4: kolejka – czekamy na poprzednie operacje
            self.file_label.setText("Czeka w kolejce…")
            self.btn_now.show()
            self.btn_pause.setEnabled(False)
            self.show()
        else:
            self.start_now()

    def start_now(self):
        if self.started:
            return
        self.started = True
        self.btn_now.hide()
        self.btn_pause.setEnabled(True)
        if not self.isVisible():
            # krótkie operacje bez migania okna: pokazujemy je dopiero po 0,4 s
            QTimer.singleShot(400, self, lambda: None if self._done else self.show())
        self.file_label.setText("Liczę pliki…")
        self.thread.start()

    def set_queue_pos(self, n):
        if not self.started:
            self.file_label.setText(f"Czeka w kolejce – {n}. w kolejności (zacznie się po poprzednim kopiowaniu)")

    def _progress(self, done, total, name, cur, cur_total):
        self._last = (done, total)
        self.file_label.setText(name)
        self.file_bar.setValue(int(1000 * cur / cur_total) if cur_total else 1000)
        self.total_bar.setValue(int(1000 * done / total) if total else 0)

    def _extract_progress(self, pct, name):
        if self.extract_bar is not None:
            self.extract_bar.setValue(pct)
            if name:
                self.file_label.setText(name)
            if pct >= 100:
                self.extract_label.setText(self.extract_label.text().rstrip(":") + " – gotowe")

    def _counts(self, done, total):
        self._files = (done, total)

    def _tick(self):
        if self._paused_at is not None:
            return
        now = time.monotonic()
        done, total = self._last
        self._samples.append((now, done))
        self._samples = [s for s in self._samples if now - s[0] <= 5]
        speed = 0
        if len(self._samples) > 1:
            dt = self._samples[-1][0] - self._samples[0][0]
            speed = (self._samples[-1][1] - self._samples[0][1]) / dt if dt > 0 else 0
        parts = [f"{self._files[0]} / {self._files[1]} plików", f"{human_size(done)} / {human_size(total)}"]
        if speed > 0:
            parts.append(f"{human_size(speed)}/s")
            if total > done:
                parts.append(f"zostało ~{fmt_time((total - done) / speed)}")
        self.info.setText("   •   ".join(parts))

    def toggle_pause(self):
        if self.w.pause.is_set():
            self.w.pause.clear()
            self._paused_at = time.monotonic()
            self.btn_pause.setText("Wznów")
            self.btn_pause.setIcon(QIcon.fromTheme("media-playback-start"))
            self.info.setText(self.info.text() + "   •   PAUZA")
        else:
            self._paused_at = None
            self._samples.clear()
            self.w.pause.set()
            self.btn_pause.setText("Pauza")
            self.btn_pause.setIcon(QIcon.fromTheme("media-playback-pause"))

    def cancel(self):
        if not self.started:                         # z kolejki: po prostu znika
            self._done = True
            self._timer.stop()
            if self.on_done:
                self.on_done(0, True)
            self.close()
            _next_in_queue(self.win)
            return
        self.w.cancel = True
        self.w.pause.set()
        self.btn_cancel.setEnabled(False)
        self.file_label.setText("Przerywam…")

    def closeEvent(self, e):
        if not self._done:
            self.cancel()
            e.ignore()            # okno zamknie się samo, gdy wątek skończy
            return
        super().closeEvent(e)

    def _policy_changed(self, _i):
        val = self.cmb_policy.currentData()
        self.w.policy = val
        if val is not None:
            self.w.ask_overwrite = True              # wybór z listy działa też przy wyłączonym pytaniu

    def _conflict(self, src, dst):
        self.show()
        self.raise_()
        d = ConflictDialog(self, src, dst, self.move)
        d.exec()
        self.w.answer = d.result_value
        if d.result_value[2] and d.result_value[0] != CANCEL:     # „dla wszystkich” widać też na liście
            i = self.cmb_policy.findData(d.result_value[0])
            if i >= 0:
                self.cmb_policy.blockSignals(True)
                self.cmb_policy.setCurrentIndex(i)
                self.cmb_policy.blockSignals(False)
        self.w.answer_ready.set()

    def _finished(self, n, errors, canceled):
        self._done = True
        self._timer.stop()
        title = "Przenoszenie" if self.move else "Kopiowanie"
        if self.on_done:
            self.on_done(n, canceled)
        msg = (f"{title}: przerwano" if canceled
               else f"{title}: gotowe ({self._files[1]} plików, {human_size(self._last[1])})")
        if hasattr(self.win, "statusBar"):
            self.win.statusBar().showMessage(msg, 5000)
        if errors:
            more = f"\n… i {len(errors) - 15} innych" if len(errors) > 15 else ""
            QMessageBox.warning(self.win, title, "Niektórych elementów nie udało się przetworzyć:\n\n"
                                + "\n".join(errors[:15]) + more)
        self.close()
        _next_in_queue(self.win)


def _running(win):
    return [d for d in getattr(win, "_copy_jobs", []) if d.started and not d._done]


def _next_in_queue(win):
    """Po zakończeniu operacji: uruchamia następną z kolejki (1.4)."""
    waiting = [d for d in getattr(win, "_copy_jobs", []) if not d.started and not d._done]
    if waiting and not _running(win):
        waiting[0].start_now()
        waiting = waiting[1:]
    for i, d in enumerate(waiting, 2):
        d.set_queue_pos(i)


def _same_folder(paths, dest):
    try:
        d = Path(dest).resolve()
        return all(Path(p).parent.resolve() == d for p in paths)
    except OSError:
        return False


def start(win, paths, dest, move=False, ask_overwrite=True, on_done=None, policy=None):
    """Uruchamia kopiowanie/przenoszenie w tle. on_done(liczba, anulowano) po zakończeniu.
    Pliki z archiwum (przeglądanego jak folder) są najpierw wypakowywane – w tym samym oknie."""
    from . import archive, imagejob
    if imagejob.target(dest) is not None:              # 1.4: zapis do obrazu .d64/.adf/.hdf
        n = imagejob.copy_into(win, paths, dest, move)
        if on_done and n:
            on_done(n, False)
        return None
    if archive.read_only(win, dest, "Kopiowania do archiwum"):
        return None
    if not move and paths and _same_folder(paths, dest):  # 1.7: oba panele w tym samym folderze
        n = len(paths)
        what = f"„{Path(paths[0]).name}”" if n == 1 else f"{n} elementów"
        box = QMessageBox(QMessageBox.Question, "Kopiowanie",
                          f"Oba panele pokazują ten sam folder:\n{dest}\n\nZrobić kopię {what} obok, "
                          "z dopiskiem „(2)” w nazwie?", QMessageBox.Yes | QMessageBox.No, win)
        box.setDefaultButton(QMessageBox.No)
        box.button(QMessageBox.Yes).setText("Tak, zrób kopie (2)")
        if box.exec() != QMessageBox.Yes:
            return None
    extract = None
    if any(archive.inside(p) for p in paths):
        infos = [archive.info(p) for p in paths]
        if any(i is None for i in infos) or len({i[0] for i in infos}) > 1:
            QMessageBox.information(win, "Archiwum", "Skopiuj osobno pliki z archiwum i pliki spoza niego.")
            return None
        try:
            pw = archive.password_for(win, paths[0])
        except archive.Canceled:
            return None
        extract = {"archive": infos[0][0], "rels": [i[1] for i in infos], "password": pw}
        if move and hasattr(win, "statusBar"):
            win.statusBar().showMessage("Z archiwum można tylko kopiować – pliki zostają w archiwum.", 6000)
        move = False
    jobs = getattr(win, "_copy_jobs", None)
    if jobs is None:
        jobs = win._copy_jobs = []
    cfg = getattr(win, "config", None)
    queue_on = bool(cfg.get("copy_queue", True)) if cfg is not None else False
    queued = queue_on and any(not j._done for j in jobs)
    d = CopyDialog(win, paths, dest, move, ask_overwrite, on_done, extract, policy, queued)
    jobs.append(d)
    if queued:
        _next_in_queue(win)
    d.destroyed.connect(lambda *_: d in jobs and jobs.remove(d))
    return d
