"""Podgląd obiektów 3D (od 1.3): .fbx .lwo .3ds .obj .stl .ply .gltf/.glb .dae .off .x …

- Opis z nagłówka pliku: format, wersja, liczba punktów/ścian/obiektów, nazwy powierzchni (LightWave).
- Obrazek: F3D (pakiet albo flatpak io.github.f3d_app.f3d) albo Exhibit (flatpak z F3D w środku – jego
  f3d albo biblioteka f3d w Pythonie) renderuje w tle do ~/.cache/rav-commander/3d (raz na plik).
- „Otwórz w przeglądarce 3D”: polecenie z configu `viewer_3d` (%f = plik), a gdy puste – pierwsza
  wykryta przeglądarka: f3d, Exhibit, MeshLab, Blender (zwykłe programy albo flatpaki).
  Flatpak dostaje plik przez `flatpak run --file-forwarding … @@ plik @@`, więc sandbox go widzi.
"""
import hashlib
import json
import os
import re
import shlex
import shutil
import struct
import subprocess
from pathlib import Path

MODEL_EXT = {".fbx", ".lwo", ".lw", ".lxo", ".3ds", ".obj", ".stl", ".ply", ".gltf", ".glb", ".dae",
             ".off", ".x", ".ase", ".3mf", ".dxf", ".ms3d", ".md2", ".md3", ".mdl", ".ac", ".vtk", ".vtp", ".usd",
             ".usda", ".usdc", ".usdz", ".wrl"}

# (podpis, program w systemie, identyfikator flatpaka, czy umie renderować do pliku)
VIEWERS = [
    ("F3D", "f3d", "io.github.f3d_app.f3d", True),
    ("Exhibit", None, "io.github.nokse22.Exhibit", True),
    ("MeshLab", "meshlab", "net.meshlab.MeshLab", False),
    ("Blender", "blender", "org.blender.Blender", False),
]
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "rav-commander" / "3d"
_flatpaks = None


def is_model(path):
    ext = Path(path).suffix.lower()
    if ext not in MODEL_EXT:
        return False
    if ext in (".obj", ".x", ".off", ".dxf", ".ac"):     # .obj bywa też plikiem z kompilatora – tylko tekstowe
        try:
            with open(path, "rb") as f:
                return b"\0" not in f.read(4096) or ext == ".x" and f.name and _xbin(path)
        except OSError:
            return False
    return True


def _xbin(path):
    with open(path, "rb") as f:
        return f.read(4) == b"xof "


def flatpak_apps():
    """Zainstalowane flatpaki (sprawdzane raz na uruchomienie programu)."""
    global _flatpaks
    if _flatpaks is None:
        _flatpaks = set()
        if shutil.which("flatpak"):
            try:
                out = subprocess.run(["flatpak", "list", "--app", "--columns=application"],
                                     capture_output=True, text=True, timeout=5).stdout
                _flatpaks = {x.strip() for x in out.splitlines() if x.strip()}
            except (OSError, subprocess.SubprocessError):
                pass
    return _flatpaks


def _argv(prog, flatpak_id, extra, path, ro_dirs=()):
    if prog and shutil.which(prog):
        return [prog] + extra + [path]
    fs = [f"--filesystem={d}" for d in ro_dirs]
    return ["flatpak", "run", *fs, "--file-forwarding", flatpak_id] + extra + ["@@", path, "@@"]


def find_viewers():
    """[(podpis, czy flatpak, czy renderuje, prog, flatpak_id)] – zainstalowane przeglądarki."""
    out = []
    fl = flatpak_apps()
    for label, prog, fid, renders in VIEWERS:
        if prog and shutil.which(prog):
            out.append((label, False, renders, prog, fid))
        elif fid in fl:
            out.append((label + " (flatpak)", True, renders, None, fid))
    return out


def open_command(config, path):
    """Lista argumentów do otwarcia pliku w przeglądarce 3D albo None."""
    tpl = (config or {}).get("viewer_3d", "").strip()
    if tpl:
        parts = shlex.split(tpl)
        return [x.replace("%f", path) for x in parts] + ([] if "%f" in tpl else [path])
    v = find_viewers()
    if not v:
        return None
    _label, _fl, _r, prog, fid = v[0]
    return _argv(prog, fid, [], path)


def viewer_name(config):
    if (config or {}).get("viewer_3d", "").strip():
        return shlex.split(config["viewer_3d"])[0]
    v = find_viewers()
    return v[0][0] if v else None


# Obrazek przez bibliotekę F3D w Pythonie (Exhibit ma ją w środku). Działa z F3D 2.x i 3.x.
_PY_RENDER = r"""
import sys, f3d
src, png, w, h = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
try:
    f3d.Engine.autoload_plugins()
except Exception:
    pass
try:
    eng = f3d.Engine.create(True)
except (AttributeError, TypeError):
    eng = f3d.Engine(f3d.Window.NATIVE_OFFSCREEN)
for k, v in (("scene.up_direction", "+Y"), ("render.grid.enable", False), ("interactor.axis", False)):
    try:
        eng.options[k] = v
    except Exception:
        pass
try:
    eng.window.size = (w, h)
except Exception:
    eng.window.set_size(w, h)
if hasattr(eng, "scene"):
    eng.scene.add(src)
else:
    eng.loader.load_geometry(src)
cam = eng.window.camera
try:
    cam.reset_to_bounds()
except Exception:
    pass
cam.azimuth(35)
cam.elevation(25)
eng.window.render_to_image().save(png)
"""


def render_commands(path, size=(800, 600)):
    """([argumenty, …], plik PNG): kolejne sposoby zrobienia obrazka (próbowane po kolei, aż któryś
    zadziała) albo None, gdy nie ma ani F3D, ani Exhibit."""
    viewers = [v for v in find_viewers() if v[2]]
    if not viewers:
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    st = os.stat(path)
    key = hashlib.md5(f"{os.path.abspath(path)}|{st.st_size}|{int(st.st_mtime)}".encode()).hexdigest()
    png = str(CACHE / f"{key}.png")
    src = str(Path(path).resolve())
    cli = [f"--output={png}", f"--resolution={size[0]},{size[1]}", "--up=+Y", "--grid=false",
           "--camera-azimuth-angle=35", "--camera-elevation-angle=25"]
    fs = [f"--filesystem={Path(src).parent}:ro", f"--filesystem={CACHE}"]
    cmds = []
    for _label, is_flat, _r, prog, fid in viewers:
        if not is_flat:
            cmds.append([prog] + cli + [src])
        elif fid == "io.github.f3d_app.f3d":
            cmds.append(["flatpak", "run", *fs, fid] + cli + [src])
        else:                                  # Exhibit: najpierw f3d z jego środka, potem biblioteka w Pythonie
            cmds.append(["flatpak", "run", *fs, "--command=f3d", fid] + cli + [src])
            cmds.append(["flatpak", "run", *fs, "--command=python3", fid, "-c", _PY_RENDER,
                         src, png, str(size[0]), str(size[1])])
    return cmds, png


# ------------------------------------------------------------ opis z nagłówka
def _cstr(b, o):
    e = b.find(b"\0", o)
    return b[o:e].decode("latin-1", "replace") if e >= 0 else "", e + 1


def _3ds(d):
    if d[:2] != b"\x4d\x4d":
        return None
    info, objs, verts, faces = {"Format": "Autodesk 3D Studio (.3ds)"}, [], 0, 0

    def walk(o, end):
        nonlocal verts, faces
        while o + 6 <= end:
            cid, ln = struct.unpack_from("<HI", d, o)
            if ln < 6 or o + ln > len(d):
                return
            if cid == 0x0002 and ln >= 10:
                info["Wersja"] = str(struct.unpack_from("<I", d, o + 6)[0])
            if cid in (0x4D4D, 0x3D3D, 0x4100):
                walk(o + 6, o + ln)
            elif cid == 0x4000:
                name, p = _cstr(d, o + 6)
                objs.append(name)
                walk(p, o + ln)
            elif cid == 0x4110:
                verts += struct.unpack_from("<H", d, o + 6)[0]
            elif cid == 0x4120:
                faces += struct.unpack_from("<H", d, o + 6)[0]
            o += ln
    walk(0, len(d))
    info["Obiekty"] = f"{len(objs)}: " + ", ".join(objs[:12]) + (" …" if len(objs) > 12 else "") if objs else "0"
    info["Punkty"], info["Trójkąty"] = verts, faces
    return info


def _lwo(d):
    if d[:4] != b"FORM" or d[8:12] not in (b"LWO2", b"LWOB", b"LWLO", b"LWO3"):
        return None
    info = {"Format": f"LightWave Object ({d[8:12].decode()})"}
    pts, layers, surfs = 0, 0, []
    o, end = 12, min(len(d), 8 + struct.unpack_from(">I", d, 4)[0])
    while o + 8 <= end:
        cid, ln = d[o:o + 4], struct.unpack_from(">I", d, o + 4)[0]
        body = d[o + 8:o + 8 + ln]
        if cid == b"PNTS":
            pts += ln // 12
        elif cid == b"LAYR":
            layers += 1
        elif cid in (b"TAGS", b"SRFS"):
            surfs += [s.decode("latin-1") for s in body.split(b"\0") if s]
        o += 8 + ln + (ln & 1)
    info["Punkty"] = pts
    if layers:
        info["Warstwy"] = layers
    if surfs:
        info["Powierzchnie"] = ", ".join(surfs[:15]) + (" …" if len(surfs) > 15 else "")
    return info


def _fbx(d):
    if d.startswith(b"Kaydara FBX Binary"):
        v = struct.unpack_from("<I", d, 23)[0]
        return {"Format": "Autodesk FBX (binarny)", "Wersja": f"{v // 1000}.{v % 1000 // 100}"}
    if d.lstrip().startswith(b"; FBX"):
        m = re.search(rb"FBXVersion:\s*(\d+)", d)
        return {"Format": "Autodesk FBX (tekstowy)", "Wersja": m.group(1).decode() if m else "?"}
    return None


def _stl(d, size):
    if d[:5].lower() == b"solid" and b"facet" in d[:1024]:
        return {"Format": "STL (tekstowy)", "Nazwa": d[5:80].split(b"\n")[0].decode("latin-1").strip()}
    if size >= 84:
        n = struct.unpack_from("<I", d, 80)[0]
        if 84 + 50 * n == size:
            return {"Format": "STL (binarny)", "Trójkąty": n}
    return None


def _ply(d):
    if not d.startswith(b"ply"):
        return None
    head = d.split(b"end_header", 1)[0].decode("latin-1", "replace")
    info = {"Format": "PLY"}
    for line in head.splitlines():
        w = line.split()
        if len(w) == 3 and w[0] == "format":
            info["Format"] = f"PLY ({w[1]})"
        if len(w) == 3 and w[0] == "element":
            info[{"vertex": "Punkty", "face": "Ściany"}.get(w[1], w[1])] = w[2]
    return info


def _obj(path, size):
    v = f = o = 0
    names = []
    if size > 64 * 1024 * 1024:
        return {"Format": "Wavefront OBJ"}
    with open(path, "rb") as fh:
        for line in fh:
            if line.startswith(b"v "):
                v += 1
            elif line.startswith(b"f "):
                f += 1
            elif line.startswith((b"o ", b"g ")):
                o += 1
                if len(names) < 12:
                    names.append(line[2:].strip().decode("latin-1"))
            elif line.startswith(b"mtllib"):
                pass
    info = {"Format": "Wavefront OBJ", "Punkty": v, "Ściany": f}
    if o:
        info["Obiekty"] = f"{o}: " + ", ".join(names) + (" …" if o > len(names) else "")
    return info


def _gltf(d, path):
    if d[:4] == b"glTF":
        info = {"Format": f"glTF binarny (.glb) v{struct.unpack_from('<I', d, 4)[0]}"}
        try:
            ln = struct.unpack_from("<I", d, 12)[0]
            js = json.loads(d[20:20 + ln])
        except (ValueError, struct.error):
            return info
    else:
        try:
            with open(path, "rb") as fh:
                js = json.loads(fh.read(16 * 1024 * 1024))
        except (ValueError, OSError):
            return None
        info = {"Format": "glTF (tekstowy)"}
    gen = (js.get("asset") or {}).get("generator")
    if gen:
        info["Program"] = gen
    for k, lab in (("meshes", "Siatki"), ("materials", "Materiały"), ("animations", "Animacje")):
        if js.get(k):
            info[lab] = len(js[k])
    return info


def describe(path):
    """Słownik z opisem pliku (zawsze co najmniej „Format”)."""
    ext = Path(path).suffix.lower()
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        d = fh.read(4 * 1024 * 1024 if ext in (".3ds", ".lwo", ".lw", ".glb") else 65536)
    res = None
    try:
        if ext == ".3ds":
            res = _3ds(d)
        elif ext in (".lwo", ".lw"):
            res = _lwo(d)
        elif ext == ".fbx":
            res = _fbx(d)
        elif ext == ".stl":
            res = _stl(d, size)
        elif ext == ".ply":
            res = _ply(d)
        elif ext == ".obj":
            res = _obj(path, size)
        elif ext in (".gltf", ".glb"):
            res = _gltf(d, path)
        elif ext == ".dae" and b"COLLADA" in d[:2000]:
            m = re.search(rb"<authoring_tool>([^<]*)", d)
            res = {"Format": "COLLADA (.dae)"} | ({"Program": m.group(1).decode("utf-8", "replace")} if m else {})
    except (struct.error, IndexError, ValueError, OSError):
        res = None
    return res or {"Format": f"Obiekt 3D ({ext[1:].upper()})"}
