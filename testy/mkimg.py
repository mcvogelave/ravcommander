"""Syntetyczne obrazy PFS3 i SFS do testów retro.py (wg struktur z pfs3aio i AROS SFS), wersja 1.3.

Użycie: python3 -c "import mkimg; mkimg.pfs3('p.hdf', split=True, sup=True); mkimg.sfs('s.hdf')"
"""
import struct, sys, os
E = 252460800

def pfs3(path, split=False, sup=False, sectors=20000):
    sec, resbs = 512, 1024
    img = bytearray(sectors * sec)
    apb, ipb = (resbs - 16) // 12, (resbs - 12) // 4
    nxt_res = [10]          # alokator bloków zarezerwowanych (w sektorach, co 2)
    def res():
        b = nxt_res[0]; nxt_res[0] += resbs // sec; return b
    data = [4000]
    anodes = {}             # nr -> (size, blk, next)
    cnt = [6]
    def anr(i):
        return ((i // apb) << 16 | (i % apb)) if split else i
    def new_anode(size, blk, nx=0):
        i = cnt[0]; cnt[0] += 1
        anodes[anr(i)] = (size, blk, nx); return anr(i)
    def put(sector, b):
        img[sector*sec:sector*sec+len(b)] = b
    def file_anodes(content):
        # dzieli dane na 2 obszary nieciągłe (test łańcucha anod)
        n = (len(content) + sec - 1)//sec or 1
        a = max(1, n//2); b = n - a
        blk1 = data[0]; data[0] += a + 7
        blk2 = data[0]; data[0] += b + 3
        put(blk1, content[:a*sec]); put(blk2, content[a*sec:])
        second = new_anode(b, blk2) if b else 0
        return new_anode(a, blk1, second)
    def direntry(name, typ, an, size):
        nm = name.encode('latin-1')
        e = struct.pack(">BbIIHHHBB", 0, typ, an, size, 17000, 600, 25, 0, len(nm)) + nm + b"\0"
        if len(e) & 1: e += b"\0"
        return bytes([len(e)]) + e[1:]
    def mkdir(entries, dir_an=None, parent=5, per_block=3):
        blocks = [entries[i:i+per_block] for i in range(0, len(entries), per_block)] or [[]]
        prev = None; first = None
        chain = []
        for chunk in blocks:
            blk = res()
            chain.append(blk)
        # anody katalogu: jedna na blok (clustersize 1)
        nxt = 0; ans = []
        for blk in reversed(chain):
            if dir_an is not None and blk == chain[0]:
                anodes[dir_an] = (1, blk, nxt); nxt = dir_an
            else:
                nxt = new_anode(1, blk, nxt)
        an = nxt
        for blk, chunk in zip(chain, blocks):
            b = bytearray(resbs)
            struct.pack_into(">HHIHHII", b, 0, 0x4442, 0, 1, 0, 0, an, parent)
            o = 20
            for e in chunk:
                b[o:o+len(e)] = e; o += len(e)
            put(blk, b)
        return an
    big = bytes((i*7) & 255 for i in range(5000))
    sub_an = mkdir([direntry("w_srodku.txt", -3, file_anodes(b"Czesc z PFS3\n"), 13)])
    root_entries = [direntry("Readme", -3, file_anodes(big), len(big)),
                    direntry("Gry", 2, sub_an, 0),
                    direntry("pusty", -3, 0, 0),
                    direntry("startup-sequence", -3, file_anodes(b"echo hej\n"), 9),
                    direntry("link", 3, 0, 0)]
    mkdir(root_entries, dir_an=anr(5) if not split else 5)
    # bloki anod + indeksy
    nab = (cnt[0] // apb) + 1
    iblocks = []
    abl = {}
    for seq in range(nab):
        blk = res(); abl[seq] = blk
        b = bytearray(resbs); struct.pack_into(">HHIII", b, 0, 0x4142, 0, 1, seq, 0)
        for nr, (sz, bk, nx) in anodes.items():
            s_, o_ = (nr >> 16, nr & 0xFFFF) if split else divmod(nr, apb)
            if s_ == seq: struct.pack_into(">III", b, 16 + 12*o_, sz, bk, nx)
        put(blk, b)
    nib = (nab + ipb - 1)//ipb
    for i in range(nib):
        blk = res(); iblocks.append(blk)
        b = bytearray(resbs); struct.pack_into(">HHII", b, 0, 0x4942, 0, 1, i)
        for seq in range(nab):
            if seq // ipb == i: struct.pack_into(">I", b, 12 + 4*(seq % ipb), abl[seq])
        put(blk, b)
    root = bytearray(1024)
    opts = 1 | (2 if split else 0) | (128 if sup else 0) | 32
    struct.pack_into(">III", root, 0, 0x50465301, opts, 1)
    struct.pack_into(">H", root, 64, resbs)
    root[20] = 4; root[21:25] = b"Test"
    ext = res()
    struct.pack_into(">I", root, 88, ext)
    eb = bytearray(resbs); struct.pack_into(">H", eb, 0, 0x4558)
    if sup:
        sb = res(); b = bytearray(resbs); struct.pack_into(">HHII", b, 0, 0x5342, 0, 1, 0)
        for i, ib in enumerate(iblocks): struct.pack_into(">I", b, 12 + 4*i, ib)
        put(sb, b); struct.pack_into(">I", eb, 64, sb)
    else:
        for i, ib in enumerate(iblocks): struct.pack_into(">I", root, 116 + 4*i, ib)
    put(ext, eb)
    put(2, root); put(0, struct.pack(">I", 0x50465301))
    open(path, "wb").write(img)
    return big

def sfs(path, blocks=4000, bs=512):
    img = bytearray(blocks * bs)
    def put(n, b): img[n*bs:n*bs+len(b)] = b
    nb = [100]
    def alloc(n=1):
        b = nb[0]; nb[0] += n; return b
    extents = {}   # key -> (next, prev, blocks)
    def fdata(content, pieces=3):
        n = (len(content)+bs-1)//bs
        if n == 0: return 0
        sizes = [n//pieces]*(pieces-1); sizes.append(n - sum(sizes)); sizes = [s for s in sizes if s]
        keys = []
        o = 0
        for s in sizes:
            k = alloc(s + 5)   # dziury
            put(k, content[o*bs:(o+s)*bs]); o += s
            keys.append((k, s))
        for i, (k, s) in enumerate(keys):
            extents[k] = (keys[i+1][0] if i+1 < len(keys) else 0, keys[i-1][0] if i else 0, s)
        return keys[0][0]
    def obj(name, bits, a, c, comment=b""):
        o = struct.pack(">HHIIIII", 0, 0, 0, 15, a, c, 3600*24*365*40) + bytes([bits]) + name.encode('latin-1') + b"\0" + comment + b"\0"
        if len(o) & 1: o += b"\0"
        return o
    def container(objs, nxt=0, prev=0, blk=None):
        blk = blk or alloc()
        b = bytearray(bs); b[0:4] = b"OBJC"; struct.pack_into(">III", b, 8, blk, 0, nxt); struct.pack_into(">I", b, 20, prev)
        struct.pack_into(">III", b, 8, blk, 0, nxt)  # ownblock, parent, next
        o = 24
        for x in objs: b[o:o+len(x)] = x; o += len(x)
        put(blk, b); return blk
    big = bytes((i*13) & 255 for i in range(9000))
    sub = container([obj("plik w katalogu.txt", 0, fdata(b"SFS dziala\n", 1), 11)])
    c2 = container([obj("drugi.bin", 0, fdata(big[:3000], 2), 3000), obj("Pusty", 128, 0, 0)])
    c1 = container([obj("duzy.dat", 0, fdata(big), len(big), b"komentarz"), obj("Katalog", 128, 0, sub),
                    obj(".recycled", 128 | 1, 0, 0)], nxt=c2)
    rootc = container([obj("Test", 128, 0, c1)])
    # drzewo B+: liść(e) + korzeń wewnętrzny
    keys = sorted(extents)
    leaves = [keys[:3], keys[3:]]
    lblks = []
    for lk in leaves:
        blk = alloc(); b = bytearray(bs); b[0:4] = b"BNDC"
        struct.pack_into(">HBB", b, 12, len(lk), 1, 14)
        for i, k in enumerate(lk):
            nx, pv, s = extents[k]; struct.pack_into(">IIIH", b, 16 + 14*i, k, nx, pv, s)
        put(blk, b); lblks.append((lk[0], blk))
    rootb = alloc(); b = bytearray(bs); b[0:4] = b"BNDC"
    struct.pack_into(">HBB", b, 12, len(lblks), 0, 8)
    for i, (k, blk) in enumerate(lblks): struct.pack_into(">II", b, 16 + 8*i, k, blk)
    put(rootb, b)
    r = bytearray(bs); r[0:4] = b"SFS\0"
    struct.pack_into(">II", r, 48, blocks, bs)
    struct.pack_into(">IIII", r, 96, 0, 0, rootc, rootb)
    put(0, r)
    open(path, "wb").write(img)
    return big
