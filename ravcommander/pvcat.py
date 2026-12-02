"""Jak `cat`, ale wypisuje postęp „PV NN%” na stderr (dla okna postępu rozpakowywania tar.*).
Użycie: python3 pvcat.py plik [plik2 …] | tar -x …"""
import os
import sys


def main(files):
    total = sum(os.path.getsize(f) for f in files) or 1
    done = last = 0
    out = sys.stdout.buffer
    try:
        for f in files:
            with open(f, "rb") as fi:
                while True:
                    buf = fi.read(1 << 20)
                    if not buf:
                        break
                    out.write(buf)
                    done += len(buf)
                    pct = done * 100 // total
                    if pct != last:
                        last = pct
                        sys.stderr.write(f"PV {pct}%\n")
                        sys.stderr.flush()
        out.flush()
    except BrokenPipeError:
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
