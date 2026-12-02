"""Operacje na obrazach dysków i archiwach z poziomu paneli (1.4): kopiowanie do .d64/.adf/.hdf i ZIP/7z
(archwrite.py), usuwanie, nowy folder, nowa pusta dyskietka. Zapis robi retrowrite.py, tutaj są pytania, kopia zapasowa, okno postępu
i odświeżenie paneli (po zmianie obrazu szkielet w ~/.cache budujemy od nowa)."""
import os
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QMessageBox,
)

from . import archive, archwrite, fileops, retrowrite
from .retro import ImageError


def _kind(path):
    """adf / d64 / hdf (obrazy dysków) albo zip / 7z (archiwa, etap 3 wersji 1.4) – None, gdy nie piszemy."""
    return retrowrite.kind(path) or archwrite.kind(path)


def _is_arch(path):
    return retrowrite.kind(path) is None and archwrite.kind(path) is not None


def _open(path):
    return archwrite.ArchiveImage(path) if _is_arch(path) else retrowrite.Image(path)


def _reason(path):
    return archwrite.writable_reason(path) if _is_arch(path) else retrowrite.writable_reason(path)


def target(path):
    """(obraz, folder w obrazie) gdy `path` leży w szkielecie obrazu dysku, do którego umiemy pisać, inaczej None."""
    i = archive.info(path)
    if not i or _kind(i[0]) is None:
        return None
    return i[0], i[1]


def _confirm(win, image, what):
    k = retrowrite.kind(image)
    name = Path(image).name
    if k == "hdf":
        box = QMessageBox(QMessageBox.Warning, "Zapis na dysk twardy Amigi",
                          f"{what}\n\nTo zmieni obraz dysku twardego „{name}”. Z dużych obrazów .hdf "
                          "Rav Commander NIE robi kopii zapasowej. Jeśli to ważny dysk (np. z WinUAE), "
                          "najpierw zrób jego kopię.\n\nNa pewno zapisać?", QMessageBox.Yes | QMessageBox.No, win)
        box.setDefaultButton(QMessageBox.No)
        box.button(QMessageBox.Yes).setText("Tak, zapisz na .hdf")
        return box.exec() == QMessageBox.Yes
    cfg = getattr(win, "config", None)
    if _is_arch(image):
        if cfg is not None and not cfg.get("confirm_archive_write", True):
            return True
        return fileops.ask(win, "Zapis do archiwum", f"{what}\n\nArchiwum: {name}",
                           (cfg, "confirm_archive_write") if cfg is not None else None)
    if cfg is not None and not cfg.get("confirm_image_write", True):
        return True
    return fileops.ask(win, "Zapis do obrazu", f"{what}\n\nObraz: {name}\n"
                       "(Przed zmianą robię kopię w ~/.cache/rav-commander/kopie-obrazow.)",
                       (cfg, "confirm_image_write") if cfg is not None else None)


def _refresh(win, image):
    """Panele w tym obrazie: wejście jeszcze raz (nowy szkielet po zmianie pliku obrazu)."""
    for p in (win.left, win.right):
        i = archive.info(p.path)
        if i and os.path.realpath(i[0]) == os.path.realpath(image):
            old = p.path
            p.set_path(archive.display(p.path), remember=False)
            if p.path == old:                    # folder zniknął (usunięty) – korzeń obrazu
                p.set_path(image, remember=False)
        elif not archive.inside(p.path):
            p.refresh()


def _run(win, image, title, label, work):
    """Wspólny przebieg: kopia (małe obrazy), praca w wątku z oknem postępu, przywrócenie kopii po błędzie."""
    reason = _reason(image)
    if reason:
        QMessageBox.information(win, title, reason)
        return False
    bak = retrowrite.backup(image) if retrowrite.kind(image) in ("adf", "d64") else None

    def job(progress, cancel):
        img = _open(image)
        try:
            work(img, progress, cancel)
        except BaseException:
            img.abort()
            raise
        img.close()
    try:
        archive.run_with_progress(win, title, job, label, delay=200)
    except (ImageError, OSError, InterruptedError, archive.Canceled) as e:
        restored = False
        if bak and retrowrite.kind(image) == "adf":           # .adf piszemy na miejscu – wracamy do kopii
            try:
                import shutil
                shutil.copy2(bak, image)
                restored = True
            except OSError:
                pass
        msg = "przerwano" if isinstance(e, (InterruptedError, archive.Canceled)) else str(e)
        QMessageBox.warning(win, title, f"Nie udało się: {msg}"
                            + ("\n\nObraz przywrócono z kopii – nic się nie zmieniło." if restored else ""))
        _refresh(win, image)
        return False
    _refresh(win, image)
    return True


def copy_into(win, paths, dest, move=False):
    """F5/F6 / przeciąganie do folderu w obrazie dysku. Zwraca liczbę zapisanych elementów (0 = nic)."""
    t = target(dest)
    if t is None:
        return 0
    image, rel = t
    srcs = [str(p) for p in paths]
    local = [p for p in srcs if not archive.inside(p)]
    if len(local) != len(srcs):
        real = archive.materialize(win, srcs)
        if not real:
            return 0
        srcs = real
    try:                                         # np. korzeń .hdf z partycjami – zanim zapytamy
        probe = _open(image)
        try:
            probe.check(rel)
        finally:
            probe.abort()
    except (ImageError, OSError) as e:
        QMessageBox.information(win, "Kopiowanie do obrazu", str(e))
        return 0
    clash = _conflicts(image, dest, srcs)
    what = f"Skopiować {'„' + Path(srcs[0]).name + '”' if len(srcs) == 1 else str(len(srcs)) + ' elementów'} " \
           f"do {'archiwum' if _is_arch(image) else 'obrazu'}{(' (folder ' + rel + ')') if rel else ''}?"
    if clash:
        what += "\n\nZostaną zastąpione: " + ", ".join(clash[:8]) + (" …" if len(clash) > 8 else "")
    if not _confirm(win, image, what):
        return 0
    total = sum(fileops_size(p) for p in srcs)

    def work(img, progress, cancel):
        img.check(rel)
        free = img.free(rel)
        if total > free:
            raise ImageError(f"Za mało miejsca w obrazie: potrzeba {fileops.human_size(total)}, "
                             f"wolne {fileops.human_size(free)}.")
        for k, p in enumerate(srcs):
            img.add_tree(rel, p, lambda n, k=k: progress(100 * k // max(1, len(srcs)), n), cancel)
    if not _run(win, image, "Kopiowanie do archiwum" if _is_arch(image) else "Kopiowanie do obrazu", Path(image).name, work):
        return 0
    if move:                                     # F6: oryginały usuwamy dopiero po udanym zapisie
        for p in local:
            try:
                fileops._remove(Path(p))
            except OSError:
                pass
        src_t = [target(p) for p in paths if archive.inside(p)]
        if src_t and all(src_t) and len({t[0] for t in src_t}) == 1:      # przeniesienie z innego obrazu
            _run(win, src_t[0][0], "Przenoszenie", "", lambda img, pr, c: [img.delete(r) for _i, r in src_t])
        _refresh(win, image)
    win.statusBar().showMessage(f"Zapisano w {Path(image).name}: {len(srcs)} elementów", 5000)
    return len(srcs)


def _conflicts(image, dest, srcs):
    """Nazwy, które już są w folderze obrazu (Amiga nie odróżnia wielkości liter, C64 ma nazwy PETSCII)."""
    try:
        have = os.listdir(dest)
    except OSError:
        return []
    if retrowrite.kind(image) == "d64":
        def norm(n):
            stem = n.rsplit(".", 1)[0] if "." in n else n
            return stem.upper()
        have_n = {norm(h): h for h in have}
        out = []
        for s in srcs:
            n = Path(s).name
            key = (n[:-4] if n.lower().endswith((".prg", ".seq", ".usr", ".del")) else n).upper()[:16]
            if key in have_n:
                out.append(have_n[key])
        return out
    if _is_arch(image):                          # w ZIP/7z wielkość liter ma znaczenie
        return [Path(s).name for s in srcs if Path(s).name in have]
    low = {h.lower(): h for h in have}
    return [low[Path(s).name.lower()] for s in srcs if Path(s).name.lower() in low]


def fileops_size(p):
    p = Path(p)
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def delete(win, paths):
    """F8 w obrazie: usuwa z obrazu (bez kosza). Zwraca True, gdy obsłużone tutaj."""
    ts = [target(p) for p in paths]
    if not ts or any(t is None for t in ts) or len({t[0] for t in ts}) != 1:
        return False
    image = ts[0][0]
    where = "archiwum" if _is_arch(image) else "obrazu"
    what = f"Usunąć z {where} {'„' + Path(paths[0]).name + '”' if len(paths) == 1 else str(len(paths)) + ' elementów'}?" \
           f"\nZ {'archiwum' if where == 'archiwum' else 'obrazu dysku'} nie ma kosza."
    if retrowrite.kind(image) == "hdf":
        if not _confirm(win, image, what):
            return True
    elif not fileops.ask(win, f"Usuń z {where}", what + f"\n\nPlik: {Path(image).name}", default_yes=False):
        return True

    def work(img, progress, cancel):
        for k, (_i, rel) in enumerate(ts):
            progress(100 * k // len(ts), Path(rel).name)
            img.delete(rel)
    _run(win, image, f"Usuwanie z {where}", Path(image).name, work)
    return True


def mkdir(win, dest):
    t = target(dest)
    if t is None:
        return False
    image, rel = t
    if retrowrite.kind(image) == "d64":
        QMessageBox.information(win, "Nowy folder", "Dyskietka C64 nie ma folderów.")
        return True
    from PySide6.QtWidgets import QInputDialog
    name, ok = QInputDialog.getText(win, "Nowy folder", "Nazwa:" if _is_arch(image) else "Nazwa (do 30 znaków):",
                                    text="Nowy folder" if _is_arch(image) else "Nowy")
    name = name.strip()
    if not ok or not name:
        return True
    if retrowrite.kind(image) == "hdf" and not _confirm(win, image, f"Utworzyć folder „{name}”?"):
        return True
    _run(win, image, "Nowy folder", name, lambda img, p, c: img.mkdir(rel, name))
    return True


class NewDiskDialog(QDialog):
    TYPES = [("adf_ffs", "Amiga – dyskietka DD 880 KB, FFS (.adf)"),
             ("adf_ofs", "Amiga – dyskietka DD 880 KB, OFS – Kickstart 1.x (.adf)"),
             ("adf_hd", "Amiga – dyskietka HD 1,76 MB, FFS (.adf)"),
             ("d64", "Commodore 64 – dyskietka 1541, 170 KB (.d64)")]

    def __init__(self, win, folder):
        super().__init__(win)
        self.setWindowTitle("Nowa pusta dyskietka")
        self.folder = folder
        self.kind = QComboBox()
        for k, t in self.TYPES:
            self.kind.addItem(t, k)
        last = (win.config.get("new_disk_last") if hasattr(win, "config") else None) or "adf_ffs"
        self.kind.setCurrentIndex(max(0, self.kind.findData(last)))
        self.name = QLineEdit("Pusta")
        self.file = QLineEdit()
        self.disk_id = QLineEdit("RC")
        self.disk_id.setMaxLength(2)
        form = QFormLayout(self)
        form.addRow("Rodzaj:", self.kind)
        form.addRow("Nazwa dyskietki:", self.name)
        form.addRow("ID (C64):", self.disk_id)
        form.addRow("Plik:", self.file)
        self.where = QLabel(f"w folderze: {folder}")
        self.where.setStyleSheet("color: gray;")
        form.addRow(self.where)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)
        self.kind.currentIndexChanged.connect(self._sync)
        self.name.textChanged.connect(self._sync)
        self._sync()

    def _sync(self, *_):
        d64 = self.kind.currentData() == "d64"
        self.disk_id.setEnabled(d64)
        base = self.name.text().strip() or "Pusta"
        self.file.setText(base + (".d64" if d64 else ".adf"))


def new_disk(win):
    folder = win.active.path
    if archive.inside(folder) or str(folder).startswith("remote:"):
        QMessageBox.information(win, "Nowa dyskietka", "Wybierz zwykły folder na dysku.")
        return
    d = NewDiskDialog(win, folder)
    if d.exec() != QDialog.Accepted:
        return
    k = d.kind.currentData()
    if hasattr(win, "config"):
        win.config["new_disk_last"] = k
        win.config.save()
    path = Path(folder) / d.file.text().strip()
    if path.exists():
        QMessageBox.warning(win, "Nowa dyskietka", f"„{path.name}” już istnieje.")
        return
    name = d.name.text().strip() or "Pusta"
    try:
        if k == "d64":
            retrowrite.new_d64(str(path), name, d.disk_id.text() or "RC")
        else:
            retrowrite.new_adf(str(path), name, ffs=k != "adf_ofs", hd=k == "adf_hd")
    except OSError as e:
        QMessageBox.warning(win, "Nowa dyskietka", str(e))
        return
    win.active.refresh(select=path.name)
    win.statusBar().showMessage(f"Utworzono {path.name} – Enter otwiera dyskietkę jak folder, F5 kopiuje na nią pliki", 6000)
