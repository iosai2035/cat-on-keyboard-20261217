#!/usr/bin/env python3
"""Run main.py and verify the picture it writes."""
import os
import struct
import subprocess
import sys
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


if __name__ == "__main__":
    main()
