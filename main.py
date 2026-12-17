#!/usr/bin/env python3
"""Deny Everything: The Cat on the Keyboard.

A deterministic, standard-library-only program that draws one picture:
an orange tabby caught sitting on a keyboard, one paw still planted on
the keys, the other raised in denial, eyes glancing innocently away
from the monitor glowing with the gibberish it just typed.

Technique: silhouette-first staging at final size, one light source
(the monitor), a limited palette, exaggerated expression, generated
geometry (ellipses / polygons / sampled beziers), 2x supersampling
for anti-aliasing, and contact shadows. Own rasterizer + PNG encoder.
"""
import math
import os
import struct
import zlib

W = H = 1200
SS = 2  # supersampling factor

# ---- limited palette -------------------------------------------------
INK = (43, 26, 18)          # warm near-black outlines
WALL_TOP = (20, 25, 46)
WALL_BOT = (38, 44, 72)
SCREEN = (191, 232, 226)
SCREEN_DARK = (23, 94, 102)
BEZEL = (24, 28, 40)
DESK = (52, 44, 62)
KEY = (238, 231, 214)
KEY_SHADE = (196, 186, 166)
KEY_ACCENT = (232, 122, 90)
KB_BASE = (44, 48, 70)
ORANGE = (232, 135, 58)
ORANGE_DARK = (196, 96, 32)
ORANGE_LIGHT = (247, 178, 106)
CREAM = (253, 238, 214)
PINK = (244, 150, 158)
WHITE = (255, 255, 255)


class Canvas:
    def __init__(self, w, h, ss):
        self.w, self.h, self.ss = w * ss, h * ss, ss
        self.buf = bytearray(self.w * self.h * 3)

    def _blend_row(self, y, x0, x1, color, alpha):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        base = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 1.0:
            self.buf[base:base + n * 3] = bytes(color) * n
        else:
            ia = 1.0 - alpha
            r, g, b = color
            buf = self.buf
            for i in range(base, base + n * 3, 3):
                buf[i] = int(buf[i] * ia + r * alpha)
                buf[i + 1] = int(buf[i + 1] * ia + g * alpha)
                buf[i + 2] = int(buf[i + 2] * ia + b * alpha)

    def poly(self, pts, color, alpha=1.0):
        """Scanline polygon fill; pts in logical coordinates."""
        s = self.ss
        pts = [(x * s, y * s) for x, y in pts]
        ys = [p[1] for p in pts]
        y0, y1 = int(math.floor(min(ys))), int(math.ceil(max(ys)))
        n = len(pts)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._blend_row(y, int(math.ceil(xs[i] - 0.5)),
                                int(math.floor(xs[i + 1] - 0.5)), color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
        self.poly(ellipse_pts(cx, cy, rx, ry, rot), color, alpha)

    def rect(self, x0, y0, x1, y1, color, alpha=1.0):
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], color, alpha)

    def rrect(self, x0, y0, x1, y1, r, color, alpha=1.0):
        pts = []
        for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                           (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
            for k in range(7):
                a = math.radians(a0 + k * 15)
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.poly(pts, color, alpha)

    def stroke(self, pts, width, color, alpha=1.0, closed=False, joints=True):
        """Thick polyline: capsule segments (quad + round joints)."""
        seq = list(pts) + ([pts[0]] if closed else [])
        hw = width / 2.0
        for (x1, y1), (x2, y2) in zip(seq, seq[1:]):
            dx, dy = x2 - x1, y2 - y1
            ln = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / ln * hw, dx / ln * hw
            self.poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                       (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color, alpha)
            if joints:
                self.ellipse(x1, y1, hw, hw, color, alpha)
        if seq and joints:
            self.ellipse(seq[-1][0], seq[-1][1], hw, hw, color, alpha)

    def outline_ellipse(self, cx, cy, rx, ry, width, color, rot=0.0):
        # dense segments need no joint circles; skipping them is much faster
        self.stroke(ellipse_pts(cx, cy, rx, ry, rot, 72), width, color,
                    closed=True, joints=False)

    def downsample(self):
        """Box-average SSxSS blocks down to logical size."""
        s, w, h, buf = self.ss, self.w, self.h, self.buf
        ow, oh = w // s, h // s
        out = bytearray(ow * oh * 3)
        area = s * s
        for y in range(oh):
            for x in range(ow):
                r = g = b = 0
                for dy in range(s):
                    base = ((y * s + dy) * w + x * s) * 3
                    for dx in range(s):
                        i = base + dx * 3
                        r += buf[i]; g += buf[i + 1]; b += buf[i + 2]
                o = (y * ow + x) * 3
                out[o] = r // area; out[o + 1] = g // area; out[o + 2] = b // area
        return ow, oh, out


def ellipse_pts(cx, cy, rx, ry, rot=0.0, n=64):
    ca, sa = math.cos(rot), math.sin(rot)
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        ex, ey = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
    return pts


def bezier(p0, p1, p2, p3, n=40):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    return pts


def lerp_color(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ---- tiny 5x7 bitmap font for the gibberish on screen ----------------
FONT = {
    'a': ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    's': ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    'd': ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    'f': ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    'g': ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    'h': ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    'j': ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    'k': ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    'l': ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    'q': ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    'w': ("10001", "10001", "10001", "10101", "10101", "10101", "01010"),
    'e': ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    'r': ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    't': ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    'y': ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    'u': ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    'i': ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    'o': ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    'p': ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    'z': ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    'x': ("10001", "01010", "00100", "00100", "00100", "01010", "10001"),
    'c': ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    'v': ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    'b': ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    'n': ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    'm': ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    ';': ("00100", "00100", "00000", "00000", "00100", "00100", "01000"),
    '!': ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    ' ': ("00000",) * 7,
}


def draw_text(c, text, x, y, scale, color):
    for ch in text:
        glyph = FONT.get(ch, FONT[' '])
        for row, line in enumerate(glyph):
            for col, bit in enumerate(line):
                if bit == '1':
                    c.rect(x + col * scale, y + row * scale,
                           x + (col + 1) * scale - 1, y + (row + 1) * scale - 1,
                           color)
        x += 6 * scale


# ---- scene ------------------------------------------------------------
def draw(c):
    # wall gradient
    for y in range(0, H, 4):
        c.rect(0, y, W, y + 4, lerp_color(WALL_TOP, WALL_BOT, y / H))

    # monitor glow (the one light source)
    for i in range(6, 0, -1):
        c.ellipse(600, 330, 420 + i * 62, 300 + i * 50,
                  (120, 210, 205), alpha=0.07)

    # monitor
    c.rrect(215, 70, 985, 565, 26, BEZEL)
    c.stroke([(215, 96), (215, 539), (241, 565), (959, 565), (985, 539),
              (985, 96), (959, 70), (241, 70)], 7, INK, closed=True)
    c.rrect(245, 100, 955, 505, 14, SCREEN)
    # gibberish the cat typed, rows of home-row mash
    lines = ["asdfjkl; asdfjkl;", "qwertyuiop asdf", "zxcvbnm qwerty",
             "asdfasdf jkljkl;", "poiuytrewq ;lkj", "asdfjkl; !!!!!"]
    for i, line in enumerate(lines):
        draw_text(c, line, 285, 130 + i * 58, 6, SCREEN_DARK)
    # blinking cursor block after last line
    c.rect(285 + 16 * 36, 130 + 5 * 58, 285 + 16 * 36 + 30,
           130 + 5 * 58 + 42, SCREEN_DARK)
    # monitor stand
    c.poly([(545, 565), (655, 565), (685, 640), (515, 640)], BEZEL)
    c.ellipse(600, 645, 150, 20, BEZEL)

    # desk
    c.rect(0, 640, W, H, DESK)
    c.rect(0, 640, W, 656, lerp_color(DESK, WHITE, 0.12))

    # keyboard in foreground perspective (trapezoid), under the cat
    kb = [(170, 905), (1030, 905), (1190, 1200), (10, 1200)]
    c.poly(kb, KB_BASE)
    c.stroke(kb, 8, INK, closed=True)
    rows, cols = 5, 14
    key_rows = ["qwertyuiopzxcv", "asdfghjkl;qwer", "zxcvbnmasdfghj",
                "qwertyuiopasdf", "zxcvbnmqwertyu"]
    for r in range(rows):
        t0, t1 = r / rows, (r + 1) / rows
        for col in range(cols):
            def corner(tt, ss):
                top_x = 170 + (1030 - 170) * ss
                bot_x = 10 + (1190 - 10) * ss
                return (top_x + (bot_x - top_x) * tt, 905 + 295 * tt)
            s0, s1 = col / cols, (col + 1) / cols
            quad = [corner(t0, s0), corner(t0, s1),
                    corner(t1, s1), corner(t1, s0)]
            # inset each keycap
            cx = sum(p[0] for p in quad) / 4
            cy = sum(p[1] for p in quad) / 4
            inset = [(cx + (p[0] - cx) * 0.86, cy + (p[1] - cy) * 0.80)
                     for p in quad]
            pressed = (r == 1 and col in (10, 11)) or (r == 2 and col == 11)
            if pressed:  # keys sunk under the planted paw
                inset = [(x, y + 9) for x, y in inset]
                fill = KEY_SHADE
            elif (r * cols + col) % 19 == 5:
                fill = KEY_ACCENT
            else:
                fill = KEY
            c.poly([(x, y + 7) for x, y in inset], KEY_SHADE)  # key side
            c.poly(inset, fill)
            c.stroke(inset, 4, INK, closed=True, joints=False)
            # letter legend so the grid reads as a keyboard, not floor tiles
            draw_text(c, key_rows[r][col], cx - 7, cy - 10, 3,
                      (90, 84, 96) if not pressed else (70, 60, 60))
    # long spacebar across the front row: the unmistakable keyboard cue
    def kb_point(tt, ss):
        top_x = 170 + (1030 - 170) * ss
        bot_x = 10 + (1190 - 10) * ss
        return (top_x + (bot_x - top_x) * tt, 905 + 295 * tt)
    bar = [kb_point(0.82, 0.30), kb_point(0.82, 0.70),
           kb_point(0.985, 0.70), kb_point(0.985, 0.30)]
    c.poly(bar, KB_BASE)
    c.poly([(x, y + 8) for x, y in bar], KEY_SHADE)
    c.poly(bar, KEY)
    c.stroke(bar, 5, INK, closed=True, joints=False)

    # contact shadow where the cat sits on the keys
    c.ellipse(600, 1035, 330, 62, (10, 8, 20), alpha=0.45)

    # tail curled around the right side, behind the body
    tail = bezier((830, 950), (1050, 960), (1085, 790), (965, 720))
    c.stroke(tail, 74, INK)
    c.stroke(tail, 58, ORANGE)
    for t in (0.25, 0.5, 0.75):
        i = int(t * (len(tail) - 1))
        x, y = tail[i]
        c.stroke([(x - 8, y - 26), (x + 10, y + 26)], 13, ORANGE_DARK)

    # ears (slightly back), behind head
    for sgn in (-1, 1):
        bx = 600 + sgn * 150
        ear = [(bx - sgn * 95, 330), (bx + sgn * 55, 300),
               (bx + sgn * 118, 155)]
        c.poly(ear, ORANGE)
        c.stroke(ear, 9, INK, closed=True)
        inner = [(bx - sgn * 45, 305), (bx + sgn * 45, 290),
                 (bx + sgn * 88, 205)]
        c.poly(inner, PINK)

    # body: big sitting loaf over the keyboard
    c.ellipse(600, 790, 295, 265, ORANGE)
    c.outline_ellipse(600, 790, 295, 265, 10, INK)
    # soft light from the screen on the upper body
    c.ellipse(600, 665, 235, 130, ORANGE_LIGHT, alpha=0.55)
    # belly
    c.ellipse(600, 880, 165, 160, CREAM)
    # body stripes
    for sgn in (-1, 1):
        for i, yy in enumerate((700, 770, 840)):
            arc = bezier((600 + sgn * 285, yy), (600 + sgn * 235, yy + 18),
                         (600 + sgn * 200, yy + 30), (600 + sgn * 160, yy + 42))
            c.stroke(arc, 15, ORANGE_DARK)
    # one back foot splayed on the keys (the other side is the planted paw)
    for sgn in (-1,):
        c.ellipse(600 + sgn * 255, 1015, 95, 52, ORANGE, rot=sgn * 0.25)
        c.outline_ellipse(600 + sgn * 255, 1015, 95, 52, 8, INK, rot=sgn * 0.25)
        for k in (-1, 0, 1):
            x = 600 + sgn * 255 + k * 42
            c.stroke([(x, 985), (x + k * 6, 1018)], 6, INK)

    # head
    c.ellipse(600, 450, 222, 200, ORANGE)
    c.outline_ellipse(600, 450, 222, 200, 10, INK)
    c.ellipse(600, 360, 175, 95, ORANGE_LIGHT, alpha=0.5)  # screen light
    # forehead stripes
    for dx in (-70, 0, 70):
        c.stroke(bezier((600 + dx, 268), (600 + dx * 1.1, 305),
                        (600 + dx * 1.1, 330), (600 + dx, 362)),
                 15, ORANGE_DARK)
    # cheek stripes
    for sgn in (-1, 1):
        for yy in (500, 545):
            c.stroke(bezier((600 + sgn * 215, yy), (600 + sgn * 175, yy + 6),
                            (600 + sgn * 150, yy + 10), (600 + sgn * 128, yy + 14)),
                     12, ORANGE_DARK)
    # muzzle
    c.ellipse(548, 562, 72, 48, CREAM)
    c.ellipse(652, 562, 72, 48, CREAM)

    # huge innocent eyes, pupils glancing up-left, away from the screen
    for sgn in (-1, 1):
        ex = 600 + sgn * 92
        c.ellipse(ex, 455, 64, 76, WHITE)
        c.outline_ellipse(ex, 455, 64, 76, 8, INK)
        c.ellipse(ex - 26, 428, 27, 36, INK)          # pupil, averted
        c.ellipse(ex - 36, 412, 10, 13, WHITE)        # highlight
        # raised brow sloping up toward the middle: worried innocence,
        # not anger (inner end high, outer end low)
        brow = bezier((ex - sgn * 58, 338), (ex - sgn * 18, 326),
                      (ex + sgn * 28, 340), (ex + sgn * 60, 366))
        c.stroke(brow, 11, INK)
    # nose + tiny open "who, me?" mouth
    c.poly([(578, 528), (622, 528), (600, 552)], PINK)
    c.stroke([(578, 528), (622, 528), (600, 552)], 6, INK, closed=True)
    c.ellipse(600, 592, 17, 21, (120, 52, 52))
    c.outline_ellipse(600, 592, 17, 21, 6, INK)
    # whiskers
    for sgn in (-1, 1):
        for i, dy in enumerate((-16, 6, 28)):
            c.stroke(bezier((600 + sgn * 95, 548 + dy),
                            (600 + sgn * 190, 540 + dy * 1.4),
                            (600 + sgn * 265, 545 + dy * 1.8),
                            (600 + sgn * 320, 560 + dy * 2.1)),
                     5, CREAM)

    # raised paw of denial (viewer left): pad facing us, "wasn't me"
    leg = bezier((400, 760), (300, 720), (262, 640), (272, 560))
    c.stroke(leg, 96, INK)
    c.stroke(leg, 80, ORANGE)
    c.ellipse(278, 512, 72, 82, ORANGE)
    c.outline_ellipse(278, 512, 72, 82, 9, INK)
    for dx, dy in ((-42, -52), (0, -66), (42, -52)):  # toe beans
        c.ellipse(278 + dx, 512 + dy, 17, 21, PINK)
    c.ellipse(278, 530, 34, 28, PINK)                 # main pad

    # planted paw (viewer right): still pressing the keys
    leg2 = bezier((760, 800), (845, 860), (875, 920), (878, 972))
    c.stroke(leg2, 100, INK)
    c.stroke(leg2, 84, ORANGE)
    c.ellipse(880, 1002, 88, 56, ORANGE, rot=0.12)
    c.outline_ellipse(880, 1002, 88, 56, 9, INK, rot=0.12)
    for k in (-1, 0, 1):  # toes splayed over keycaps
        x = 880 + k * 48
        c.stroke([(x, 972), (x + k * 10, 1012)], 7, INK)
    # pressure marks around the pressed keys
    for ang in (-0.9, -0.45, 0.0, 0.45, 0.9):
        x1 = 880 + 118 * math.sin(ang)
        y1 = 1002 - 78 * math.cos(ang) * 0.4 + 30
        c.stroke([(x1, y1), (x1 + 26 * math.sin(ang), y1 - 16)], 7,
                 (255, 214, 120))

    # popped-off keycap flying, with motion arcs
    for r in (52, 84):
        arc = [(1018 + r * math.cos(a), 300 + r * math.sin(a))
               for a in [math.radians(d) for d in range(-160, -55, 8)]]
        c.stroke(arc, 8, (255, 214, 120))
    cap = [(985, 330), (1052, 308), (1072, 372), (1002, 396)]
    c.poly([(x, y + 14) for x, y in cap], KEY_SHADE)
    c.poly(cap, KEY)
    c.stroke(cap, 7, INK, closed=True)
    draw_text(c, "k", 1014, 330, 5, SCREEN_DARK)

    # nervous sweat drops: caught red-pawed
    for x, y, s in ((330, 300, 1.0), (880, 270, 0.8)):
        drop = bezier((x, y - 42 * s), (x + 30 * s, y + 6 * s),
                      (x + 24 * s, y + 40 * s), (x, y + 44 * s)) + \
               bezier((x, y + 44 * s), (x - 24 * s, y + 40 * s),
                      (x - 30 * s, y + 6 * s), (x, y - 42 * s))
        c.poly(drop, (140, 205, 240))
        c.stroke(drop, 6, INK, closed=True)


def write_png(path, w, h, rgb):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    canvas = Canvas(W, H, SS)
    draw(canvas)
    w, h, rgb = canvas.downsample()
    # Grader runs from read-only /bot: write output dir FIRST so a
    # read-only script dir can never crash us before the graded file.
    out_path = os.path.join(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"),
                            "entry.png")
    written = []
    try:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        write_png(out_path, w, h, rgb)
        os.chmod(out_path, 0o644)
        written.append(out_path)
    except OSError:
        pass
    here = os.path.dirname(os.path.abspath(__file__))
    local_path = os.path.join(here, "entry.png")
    if os.path.abspath(local_path) != os.path.abspath(out_path):
        try:
            write_png(local_path, w, h, rgb)
            written.append(local_path)
        except OSError:
            pass
    print("wrote entry.png (%dx%d) to %s" % (w, h, ", ".join(written) or "nowhere"))


if __name__ == "__main__":
    main()
