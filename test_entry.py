#!/usr/bin/env python3
"""Run main.py and verify the picture it writes."""
import os
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    subprocess.run([sys.executable, os.path.join(HERE, "main.py")],
                   check=True, cwd=HERE)
    path = os.path.join(HERE, "entry.png")
    assert os.path.isfile(path), "entry.png was not written"
    data = open(path, "rb").read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "bad PNG signature"
    assert data[12:16] == b"IHDR", "first chunk is not IHDR"
    width, height = struct.unpack(">II", data[16:24])
    assert (width, height) == (1200, 1200), (width, height)
    assert len(data) > 20000, "suspiciously small PNG: %d bytes" % len(data)
    # decode IDAT and check real color variety (not a blank/degenerate image)
    pos, idat = 8, b""
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        if data[pos + 4:pos + 8] == b"IDAT":
            idat += data[pos + 8:pos + 8 + length]
        pos += 12 + length
    raw = zlib.decompress(idat)
    stride = width * 3 + 1
    assert len(raw) == stride * height, "unexpected raw image size"
    colors = set()
    for y in range(0, height, 7):
        row = raw[y * stride + 1:(y + 1) * stride]
        for x in range(0, width * 3, 21):
            colors.add(row[x:x + 3])
    assert len(colors) > 60, "too few distinct colors: %d" % len(colors)
    print("ok: entry.png %dx%d, %d bytes, %d sampled colors"
          % (width, height, len(data), len(colors)))
    check_readonly_script_dir()


def check_readonly_script_dir():
    """Grader runs main.py from read-only /bot: simulate that layout."""
    # source guard: output-dir write must precede beside-script write
    src = open(os.path.join(HERE, "main.py")).read()
    assert src.index("MAKEFUN_OUTPUT_DIR") < src.index("local_path ="), \
        "output-dir write is not first in main()"
    with tempfile.TemporaryDirectory() as tmp:
        bot = os.path.join(tmp, "bot")
        out = os.path.join(tmp, "output")
        os.makedirs(bot)
        shutil.copy(os.path.join(HERE, "main.py"), os.path.join(bot, "main.py"))
        # a directory where beside-script entry.png would go: unwritable
        # even as root (root ignores a-w), so this truly forces OSError
        os.makedirs(os.path.join(bot, "entry.png"))
        os.chmod(bot, stat.S_IRUSR | stat.S_IXUSR)  # a-w, like /bot
        try:
            env = dict(os.environ, MAKEFUN_OUTPUT_DIR=out)
            proc = subprocess.run(
                [sys.executable, os.path.join(bot, "main.py")],
                cwd=bot, env=env, capture_output=True, text=True)
            assert proc.returncode == 0, \
                "read-only run exited %d: %s" % (proc.returncode, proc.stderr)
            png = os.path.join(out, "entry.png")
            assert os.path.isfile(png), "no PNG in MAKEFUN_OUTPUT_DIR"
            assert open(png, "rb").read(8) == b"\x89PNG\r\n\x1a\n"
            assert stat.S_IMODE(os.stat(png).st_mode) == 0o644
            print("ok: read-only script dir run wrote %s (%s)"
                  % (png, proc.stdout.strip()))
        finally:
            os.chmod(bot, stat.S_IRWXU)  # restore so cleanup can delete


if __name__ == "__main__":
    main()
