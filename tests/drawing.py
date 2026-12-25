"""Test helpers: write PNG files and plotting scripts that need nothing but Python."""
import inspect
import struct
import subprocess
import sys
import zlib


def png(rows, note=""):
    """A grey PNG from rows of 0-255 values."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    header = struct.pack(">IIBBBBB", len(rows[0]), len(rows), 8, 0, 0, 0, 0)
    text = chunk(b"tEXt", b"Comment\0" + note.encode("latin-1")) if note else b""
    pixels = zlib.compress(b"".join(b"\0" + bytes(row) for row in rows))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + text + chunk(b"IDAT", pixels) + chunk(b"IEND", b"")


SCRIPT = (
    "import csv, struct, sys, zlib\n\n\n" + inspect.getsource(png) + "\n\n"
    "rows = list(csv.reader(open('points.csv')))[1:]\n"
    "open('curve.png', 'wb').write(png([[int(v) * SCALE % 256 for v in row] for row in rows]))\n")


def script(scale=1, extra=""):
    """A plotting script that turns points.csv into curve.png."""
    return SCRIPT.replace("SCALE", str(scale)) + extra


def readme(**changes):
    fields = {"Figure": "curve", "Raw data": "hpc1:/scratch/grp/run/raw.npz", "Plot data": "points.csv",
              "Method": "mean of 3 runs", "Redraw": f"{sys.executable} plot.py", **changes}
    return "# Curve\n\n" + "".join(f"- {k}: {v}\n" for k, v in fields.items() if v is not None)


def make_figure(folder, points="x,y\n1,2\n3,4\n", scale=1, **changes):
    """A complete figure folder, drawn by its own script."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "README.md").write_text(readme(**changes), encoding="utf-8")
    (folder / "plot.py").write_text(script(scale), encoding="utf-8")
    (folder / "points.csv").write_text(points, encoding="utf-8")
    draw(folder)
    return folder


def draw(folder):
    subprocess.run([sys.executable, "plot.py"], cwd=folder, check=True)
