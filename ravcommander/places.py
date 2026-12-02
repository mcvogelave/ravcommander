"""Źródła danych dla lewego panelu.

- Miejsca KDE: ~/.local/share/user-places.xbel – ten sam plik czyta Dolphin, okna „Otwórz plik” itd.
  Wpis „globalny” trafia tutaj, a wpis „tylko dla Rav Commandera” do config.json.
- Ostatnie pliki/miejsca: baza KDE (kactivitymanagerd), recently-used.xbel i historia paneli.
- Urządzenia wymienne: lsblk + udisksctl (montowanie i bezpieczne odłączanie).
- Udziały sieciowe: zamontowane cifs/nfs/sshfs/gvfs.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

XBEL = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "user-places.xbel"
NS = {
    "bookmark": "http://www.freedesktop.org/standards/desktop-bookmarks",
    "kdepriv": "http://www.kde.org/kdepriv",
    "mime": "http://www.freedesktop.org/standards/shared-mime-info",
}
for _p, _u in NS.items():
    ET.register_namespace(_p, _u)
APP = "ravcommander"
TRASH = Path.home() / ".local/share/Trash/files"

# tytuły wpisów systemowych KDE zapisane po angielsku – Dolphin tłumaczy je w locie
SYSTEM_TITLES = {
    "Home": "Katalog domowy", "Desktop": "Pulpit", "Documents": "Dokumenty", "Downloads": "Pobrane",
    "Pictures": "Obrazy", "Music": "Muzyka", "Videos": "Filmy", "Trash": "Kosz", "Network": "Sieć",
    "Root": "root", "Recent Files": "Ostatnie pliki", "Recent Locations": "Ostatnie miejsca",
    "Recently Saved": "Ostatnio zapisane", "Templates": "Szablony", "Public": "Publiczne",
}
REMOTE_SCHEMES = ("remote", "smb", "sftp", "fish", "ftp", "ftps", "nfs", "webdav", "webdavs", "davs", "dav",
                  "mtp", "afc", "gdrive", "kdeconnect")
NET_FS = ("cifs", "smb3", "smbfs", "nfs", "nfs4", "fuse.sshfs", "sshfs", "fuse.rclone", "davfs",
          "fuse.davfs2", "9p", "fuse.gvfsd-fuse")


def url_to_path(url):
    """file:///home/x → /home/x, trash:/ → katalog kosza; inne adresy → None."""
    u = urlparse(url)
    if u.scheme == "file":
        return unquote(u.path) or "/"
    if u.scheme == "trash":
        return str(TRASH)
    if u.scheme == "" and url.startswith("/"):
        return url
    return None


def group_of(url):
    s = urlparse(url).scheme
    if s in ("file", "trash", ""):
        return "places"
    if s in REMOTE_SCHEMES:
        return "remote"
    if s == "recentlyused":
        return "recent"
    return None            # wyszukiwania (timeline:/, baloosearch:/) pomijamy


# ============================================================================ user-places.xbel
def _kde_meta(bm, create=False):
    info = bm.find("info")
    if info is None:
        if not create:
            return None
        info = ET.SubElement(bm, "info")
    for md in info.findall("metadata"):
        if md.get("owner") == "http://www.kde.org":
            return md
    if not create:
        return None
    return ET.SubElement(info, "metadata", owner="http://www.kde.org")


def _fd_meta(bm, create=False):
    info = bm.find("info")
    if info is None:
        if not create:
            return None
        info = ET.SubElement(bm, "info")
    for md in info.findall("metadata"):
        if md.get("owner") == "http://freedesktop.org":
            return md
    if not create:
        return None
    md = ET.Element("metadata", owner="http://freedesktop.org")
    info.insert(0, md)
    return md


def _text(md, tag):
    if md is None:
        return ""
    e = md.find(tag)
    return (e.text or "").strip() if e is not None else ""


def _set(md, tag, value):
    e = md.find(tag)
    if value in (None, "", False):
        if e is not None:
            md.remove(e)
        return
    if e is None:
        e = ET.SubElement(md, tag)
    e.text = "true" if value is True else str(value)


def _read_tree():
    try:
        return ET.parse(XBEL)
    except (OSError, ET.ParseError):
        return None


def load_kde_places():
    """Lista słowników: id, label, url, path, icon, group, system, hidden, only_app."""
    tree = _read_tree()
    if tree is None:
        return None
    out = []
    for bm in tree.getroot().findall("bookmark"):
        url = bm.get("href", "")
        kde = _kde_meta(bm)
        only = _text(kde, "OnlyInApp")
        if only and only != APP:
            continue                                 # wpis tylko dla innego programu (np. Dolphina)
        group = group_of(url)
        if group is None:
            continue
        system = _text(kde, "isSystemItem") == "true"
        title = (bm.findtext("title") or "").strip()
        if system:
            title = SYSTEM_TITLES.get(title, title)
        fd = _fd_meta(bm)
        icon_el = fd.find(f"{{{NS['bookmark']}}}icon") if fd is not None else None
        out.append(dict(
            id=_text(kde, "ID") or url, label=title or Path(url_to_path(url) or url).name or url, url=url,
            path=url_to_path(url), icon=icon_el.get("name") if icon_el is not None else "folder",
            group=group, system=system, hidden=_text(kde, "IsHidden") == "true", only_app=only == APP,
            source="kde"))
    return out


def _write_tree(tree):
    XBEL.parent.mkdir(parents=True, exist_ok=True)
    backup = XBEL.with_name(XBEL.name + ".rc-backup")
    if XBEL.exists() and not backup.exists():
        shutil.copy2(XBEL, backup)                   # jednorazowa kopia na wszelki wypadek
    ET.indent(tree, space=" ")
    body = ET.tostring(tree.getroot(), encoding="unicode")
    tmp = XBEL.with_name(XBEL.name + ".rc-tmp")
    tmp.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xbel>\n' + body + "\n", encoding="utf-8")
    os.replace(tmp, XBEL)                            # Dolphin od razu zobaczy zmianę


def _new_tree():
    root = ET.Element("xbel")
    return ET.ElementTree(root)


def _find(tree, pid):
    for bm in tree.getroot().findall("bookmark"):
        if _text(_kde_meta(bm), "ID") == pid or (bm.get("href") == pid and not _text(_kde_meta(bm), "ID")):
            return bm
    return None


def path_to_url(path):
    if path.startswith(("/", "~")):
        return "file://" + quote(os.path.expanduser(path))
    return path                                      # np. smb://serwer/udział


def kde_add(label, path, icon, only_app=False):
    tree = _read_tree() or _new_tree()
    bm = ET.SubElement(tree.getroot(), "bookmark", href=path_to_url(path))
    ET.SubElement(bm, "title").text = label
    fd = _fd_meta(bm, True)
    ET.SubElement(fd, f"{{{NS['bookmark']}}}icon", name=icon or "folder")
    kde = _kde_meta(bm, True)
    _set(kde, "ID", f"{int(time.time())}/{len(tree.getroot())}")
    _set(kde, "OnlyInApp", APP if only_app else "")
    _write_tree(tree)


def kde_update(pid, label=None, path=None, icon=None, hidden=None):
    tree = _read_tree()
    bm = _find(tree, pid) if tree else None
    if bm is None:
        return False
    if path is not None:
        bm.set("href", path_to_url(path))
    if label is not None:
        t = bm.find("title")
        if t is None:
            t = ET.SubElement(bm, "title")
        t.text = label
        _set(_kde_meta(bm, True), "isSystemItem", "")    # własna nazwa: bez automatycznego tłumaczenia
    if icon is not None:
        fd = _fd_meta(bm, True)
        e = fd.find(f"{{{NS['bookmark']}}}icon")
        if e is None:
            e = ET.SubElement(fd, f"{{{NS['bookmark']}}}icon")
        e.set("name", icon)
    if hidden is not None:
        _set(_kde_meta(bm, True), "IsHidden", bool(hidden))
    _write_tree(tree)
    return True


def kde_remove(pid):
    tree = _read_tree()
    bm = _find(tree, pid) if tree else None
    if bm is None:
        return False
    tree.getroot().remove(bm)
    _write_tree(tree)
    return True


# ============================================================================ ostatnie
def _kactivities_recent(limit=300):
    db = Path.home() / ".local/share/kactivitymanagerd/resources/database"
    if not db.exists():
        return []
    for mode in ("mode=ro", "mode=ro&immutable=1"):
        try:
            con = sqlite3.connect(f"file:{db}?{mode}", uri=True, timeout=1)
            rows = con.execute("SELECT targettedResource, MAX(lastUpdate) FROM ResourceScoreCache "
                               "GROUP BY targettedResource ORDER BY 2 DESC LIMIT ?", (limit,)).fetchall()
            con.close()
            return [(r, t) for r, t in rows if r]
        except sqlite3.Error:
            continue
    return []


def _xbel_recent(limit=300):
    f = Path.home() / ".local/share/recently-used.xbel"
    try:
        root = ET.parse(f).getroot()
    except (OSError, ET.ParseError):
        return []
    out = []
    for bm in root.findall("bookmark"):
        stamp = bm.get("visited") or bm.get("modified") or ""
        try:
            t = time.mktime(time.strptime(stamp[:19], "%Y-%m-%dT%H:%M:%S"))
        except ValueError:
            t = 0
        out.append((bm.get("href", ""), t))
    return out[-limit:]


def recent_items(history_dirs=()):
    """(pliki, foldery) – najnowsze pierwsze, tylko istniejące."""
    seen, files, dirs = set(), [], []
    entries = _kactivities_recent() + _xbel_recent()
    entries.sort(key=lambda e: e[1] or 0, reverse=True)
    for res, _t in entries:
        p = url_to_path(res) if "://" in res or res.startswith("trash:") else res
        if not p or not p.startswith("/") or p in seen:
            continue
        seen.add(p)
        if os.path.isdir(p):
            dirs.append(p)
        elif os.path.isfile(p):
            files.append(p)
    places = []
    for p in list(history_dirs) + dirs + [str(Path(f).parent) for f in files]:
        if p not in places and os.path.isdir(p):
            places.append(p)
    return files[:30], places[:30]


# ============================================================================ urządzenia
def _flag(v):
    return v is True or v in ("1", 1, "true")


def removable_devices():
    """Lista: dev, disk, label, size, mount, fstype – partycje nośników wymiennych (pendrive, karta, USB)."""
    try:
        r = subprocess.run(["lsblk", "-J", "-b", "-o", "NAME,PATH,LABEL,SIZE,MOUNTPOINT,RM,HOTPLUG,TYPE,FSTYPE,TRAN"],
                           capture_output=True, text=True, timeout=3)
        data = json.loads(r.stdout or "{}")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    out = []
    for disk in data.get("blockdevices", []):
        if disk.get("type") not in ("disk", "rom"):
            continue
        if not (_flag(disk.get("rm")) or _flag(disk.get("hotplug")) or disk.get("tran") in ("usb", "mmc")):
            continue
        parts = [c for c in disk.get("children", []) if c.get("fstype") and c.get("fstype") != "swap"]
        if not parts and disk.get("fstype"):
            parts = [disk]
        for p in parts:
            out.append(dict(dev=p.get("path") or f"/dev/{p['name']}", disk=disk.get("path") or f"/dev/{disk['name']}",
                            label=p.get("label") or "", size=int(p.get("size") or 0),
                            mount=p.get("mountpoint") or "", fstype=p.get("fstype") or "",
                            optical=disk.get("type") == "rom"))
    return out


def network_mounts():
    out = []
    try:
        lines = Path("/proc/self/mounts").read_text().splitlines()
    except OSError:
        return out
    for line in lines:
        parts = line.split()
        if len(parts) < 3:
            continue
        src, mnt, fs = parts[0], parts[1].replace("\\040", " "), parts[2]
        if fs in NET_FS:
            if fs == "fuse.gvfsd-fuse":                  # udziały otwarte przez GNOME/GVFS
                try:
                    for d in sorted(os.listdir(mnt)):
                        out.append(dict(label=d.split("server=")[-1].split(",")[0] or d,
                                        path=os.path.join(mnt, d), source=d))
                except OSError:
                    pass
                continue
            out.append(dict(label=Path(mnt).name or src, path=mnt, source=src))
    return out


def gvfs_dir():
    d = Path(f"/run/user/{os.getuid()}/gvfs")
    return str(d) if d.is_dir() else None


def parent_disk(dev):
    """/dev/nvme0n1p2 → /dev/nvme0n1 (dla programów do partycji)."""
    try:
        r = subprocess.run(["lsblk", "-no", "PKNAME", dev], capture_output=True, text=True, timeout=3)
        name = r.stdout.strip().splitlines()[0].strip() if r.stdout.strip() else ""
        return f"/dev/{name}" if name else dev
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return dev
