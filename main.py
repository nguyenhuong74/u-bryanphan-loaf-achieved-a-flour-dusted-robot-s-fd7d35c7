#!/usr/bin/env python3
"""Loaf Achieved: a flour-dusted kitchen robot hoists its first sourdough.

Pure Python standard library. The scene is drawn procedurally with simple
scanline rasterisers (ellipses, polygons, capsules, rotated ellipses) on a
2x supersampled buffer, box-downsampled to 1024x1024, and written as a PNG
encoded by hand with zlib + struct. Deterministic: all pseudo-random flour
specks come from a fixed seed.
"""

import math
import os
import random
import struct
import zlib

SIZE = 1024
SS = 2                      # supersampling factor
W = SIZE * SS
H = SIZE * SS
OUT = "/output/entry.png"


def rgb(hexstr):
    h = hexstr.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    """RGB bytearray canvas; coordinates are given in final-image units."""

    def __init__(self):
        self.px = bytearray(W * H * 3)

    # -- low level ------------------------------------------------------
    def _span(self, y, x0, x1, color, alpha=255):
        """Fill horizontal span [x0, x1) on supersampled row y."""
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W, x1)
        if x1 <= x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0
        if alpha >= 255:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            inv = 255 - alpha
            r, g, b = color
            px = self.px
            for i in range(base, base + n * 3, 3):
                px[i] = (r * alpha + px[i] * inv) // 255
                px[i + 1] = (g * alpha + px[i + 1] * inv) // 255
                px[i + 2] = (b * alpha + px[i + 2] * inv) // 255

    # -- shapes (final-image coordinates) -------------------------------
    def gradient(self, top, bottom, y0=0, y1=SIZE):
        for yy in range(y0, y1):
            t = (yy - y0) / max(1, y1 - y0 - 1)
            c = mix(top, bottom, t)
            for sy in range(yy * SS, (yy + 1) * SS):
                self._span(sy, 0, W, c)

    def rect(self, x0, y0, x1, y1, color, alpha=255):
        for sy in range(int(y0 * SS), int(y1 * SS)):
            self._span(sy, int(x0 * SS), int(x1 * SS), color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255):
        if rx <= 0 or ry <= 0:
            return
        y_lo = int((cy - ry) * SS)
        y_hi = int((cy + ry) * SS)
        for sy in range(y_lo, y_hi + 1):
            dy = ((sy + 0.5) / SS - cy) / ry
            if abs(dy) >= 1.0:
                continue
            half = rx * math.sqrt(1.0 - dy * dy)
            self._span(sy, int((cx - half) * SS), int((cx + half) * SS),
                       color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def rounded_rect(self, x0, y0, x1, y1, rad, color, alpha=255):
        rad = min(rad, (x1 - x0) / 2, (y1 - y0) / 2)
        self.rect(x0 + rad, y0, x1 - rad, y1, color, alpha)
        self.rect(x0, y0 + rad, x1, y1 - rad, color, alpha)
        for cx, cy in ((x0 + rad, y0 + rad), (x1 - rad, y0 + rad),
                       (x0 + rad, y1 - rad), (x1 - rad, y1 - rad)):
            self.circle(cx, cy, rad, color, alpha)

    def polygon(self, points, color, alpha=255):
        ys = [p[1] for p in points]
        y_lo, y_hi = int(min(ys) * SS), int(max(ys) * SS)
        n = len(points)
        for sy in range(y_lo, y_hi + 1):
            y = (sy + 0.5) / SS
            xs = []
            for i in range(n):
                x1, y1 = points[i]
                x2, y2 = points[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(sy, int(xs[i] * SS), int(xs[i + 1] * SS),
                           color, alpha)

    def capsule(self, x1, y1, x2, y2, width, color, alpha=255):
        """Thick line with round caps."""
        r = width / 2
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * r, dx / length * r
        self.polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                      (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color, alpha)
        self.circle(x1, y1, r, color, alpha)
        self.circle(x2, y2, r, color, alpha)

    def rotated_ellipse(self, cx, cy, rx, ry, deg, color, alpha=255):
        th = math.radians(deg)
        cos_t, sin_t = math.cos(th), math.sin(th)
        ext_x = math.sqrt((rx * cos_t) ** 2 + (ry * sin_t) ** 2)
        ext_y = math.sqrt((rx * sin_t) ** 2 + (ry * cos_t) ** 2)
        for sy in range(int((cy - ext_y) * SS), int((cy + ext_y) * SS) + 1):
            y = (sy + 0.5) / SS - cy
            # Solve for x range of the rotated ellipse on this row.
            # (a x + b y)^2 / rx^2 + (c x + d y)^2 / ry^2 = 1  -> quadratic
            a, b = cos_t / rx, sin_t / rx
            c, d = -sin_t / ry, cos_t / ry
            qa = a * a + c * c
            qb = 2 * (a * b + c * d) * y
            qc = (b * b + d * d) * y * y - 1.0
            disc = qb * qb - 4 * qa * qc
            if disc < 0:
                continue
            root = math.sqrt(disc)
            xa = (-qb - root) / (2 * qa)
            xb = (-qb + root) / (2 * qa)
            self._span(sy, int((cx + xa) * SS), int((cx + xb) * SS),
                       color, alpha)

    def arc_dots(self, cx, cy, rx, ry, start_deg, end_deg, dot_r, color,
                 alpha=255, steps=40):
        for i in range(steps + 1):
            t = math.radians(start_deg + (end_deg - start_deg) * i / steps)
            self.circle(cx + rx * math.cos(t), cy + ry * math.sin(t),
                        dot_r, color, alpha)


# ----------------------------------------------------------------------
# PNG output (hand-encoded, stdlib only)
# ----------------------------------------------------------------------

def downsample(px):
    """Box-downsample the SS x SS buffer to SIZE x SIZE RGB bytes."""
    out = bytearray(SIZE * SIZE * 3)
    stride = W * 3
    for y in range(SIZE):
        r0 = (2 * y) * stride
        r1 = r0 + stride
        o = y * SIZE * 3
        for x in range(SIZE):
            i = x * 6
            j = o + x * 3
            out[j] = (px[r0 + i] + px[r0 + i + 3] +
                      px[r1 + i] + px[r1 + i + 3]) >> 2
            out[j + 1] = (px[r0 + i + 1] + px[r0 + i + 4] +
                          px[r1 + i + 1] + px[r1 + i + 4]) >> 2
            out[j + 2] = (px[r0 + i + 2] + px[r0 + i + 5] +
                          px[r1 + i + 2] + px[r1 + i + 5]) >> 2
    return bytes(out)


def write_png(path, rgb_bytes):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = bytearray()
    row = SIZE * 3
    for y in range(SIZE):
        raw.append(0)  # filter: none
        raw += rgb_bytes[y * row:(y + 1) * row]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


# ----------------------------------------------------------------------
# Palette -- warm kitchen, teal robot, golden loaf
# ----------------------------------------------------------------------

WALL_TOP = rgb("#f6cf9b")
WALL_BOT = rgb("#eebd84")
CREAM = rgb("#fff6e3")
FLOUR = rgb("#fffdf6")
INK = rgb("#5b3a26")          # warm brown outline
WOOD = rgb("#a96a38")
WOOD_DARK = rgb("#8a5228")
WOOD_LIGHT = rgb("#c07f45")
TEAL = rgb("#3f9d96")
TEAL_DARK = rgb("#2c736d")
TEAL_LIGHT = rgb("#6fc4bb")
FACE = rgb("#23403d")
AMBER = rgb("#ffc94d")
APRON = rgb("#fdf3dd")
APRON_SHADE = rgb("#f0dfba")
CRUST = rgb("#c67c33")
CRUST_DARK = rgb("#9e5c22")
CRUST_LIGHT = rgb("#e8aa55")
SCORE = rgb("#f7dfae")
PINK = rgb("#f2a18c")
RED = rgb("#d96a57")


def draw_kitchen(cv):
    cv.gradient(WALL_TOP, WALL_BOT)
    # soft radial-ish glow behind the hero (layered translucent discs)
    for r, a in ((430, 26), (350, 30), (270, 34)):
        cv.circle(512, 470, r, rgb("#ffe9bd"), alpha=a)

    # window, upper left, with warm light spilling in
    cv.rounded_rect(58, 62, 268, 322, 18, INK)
    cv.rounded_rect(70, 74, 256, 310, 12, rgb("#ffeec2"))
    cv.circle(120, 130, 34, rgb("#ffd66e"))               # sun blob
    cv.rect(156, 74, 168, 310, INK)
    cv.rect(70, 184, 256, 196, INK)
    cv.polygon([(268, 110), (620, 330), (620, 470), (268, 300)],
               rgb("#ffedb8"), alpha=42)                  # light shaft

    # shelf with jars, upper right
    cv.rect(756, 196, 972, 212, WOOD_DARK)
    for x, w, h, c in ((776, 44, 66, rgb("#d98a5f")),
                       (836, 38, 52, rgb("#7fb3a3")),
                       (888, 48, 74, rgb("#e3b96a"))):
        cv.rounded_rect(x, 196 - h, x + w, 196, 8, c)
        cv.rect(x + 4, 196 - h - 10, x + w - 4, 196 - h, INK)
    # hanging pan beside the shelf
    cv.capsule(716, 84, 716, 128, 8, INK)
    cv.circle(716, 172, 46, rgb("#7a7f85"))
    cv.circle(716, 172, 36, rgb("#9aa0a6"))
    cv.circle(716, 172, 12, rgb("#7a7f85"))

    # bunting across the top for a little celebration
    rng = random.Random(7)
    cols = [RED, AMBER, TEAL, PINK, rgb("#7fb3a3")]
    for i in range(9):
        x = 300 + i * 52
        y = 44 + 26 * math.sin(i / 8 * math.pi)
        cv.polygon([(x, y), (x + 40, y + 4), (x + 20, y + 44)],
                   cols[i % len(cols)])
    _ = rng  # (kept for symmetry; scene randomness uses its own seeds)

    # wooden counter
    cv.rect(0, 836, SIZE, SIZE, WOOD)
    cv.rect(0, 836, SIZE, 858, WOOD_LIGHT)
    for y in (896, 956):
        cv.rect(0, y, SIZE, y + 5, WOOD_DARK)
    for x in (150, 470, 800):
        cv.rect(x, 858, x + 5, SIZE, WOOD_DARK, alpha=120)
    # checkered cloth under the robot
    for i in range(8):
        for j in range(2):
            if (i + j) % 2 == 0:
                cv.rect(272 + i * 60, 858 + j * 34, 272 + (i + 1) * 60,
                        858 + (j + 1) * 34, RED, alpha=90)


def flour_splotch(cv, cx, cy, scale, rng, alpha=235):
    """Irregular white flour splat: cluster of overlapping soft discs."""
    for _ in range(7):
        ox = rng.uniform(-1, 1) * scale
        oy = rng.uniform(-0.6, 0.6) * scale
        r = scale * rng.uniform(0.35, 0.75)
        cv.ellipse(cx + ox, cy + oy, r, r * 0.72, FLOUR, alpha=alpha)


def draw_robot(cv):
    rng = random.Random(42)

    # soft shadow on the counter
    cv.ellipse(512, 884, 240, 34, INK, alpha=70)

    # raised arms first (behind head/body), hoisting the board
    for sx, ex, hx, hy in ((392, 292, 252, 330), (632, 732, 772, 402)):
        cv.capsule(sx, 690, ex, 540, 46, INK)
        cv.capsule(sx, 690, ex, 540, 36, TEAL)
        cv.capsule(ex, 540, hx, hy, 42, INK)
        cv.capsule(ex, 540, hx, hy, 32, TEAL_LIGHT)
        cv.circle(ex, 540, 27, TEAL_DARK)          # elbow joint
        cv.circle(ex, 540, 12, AMBER)
        flour_splotch(cv, ex, 540, 16, rng, alpha=200)

    # body under the apron
    cv.rounded_rect(398, 628, 626, 872, 46, INK)
    cv.rounded_rect(406, 636, 618, 864, 40, TEAL)

    # apron: bib + skirt, straps, pocket -- thoroughly flour-dusted
    cv.polygon([(452, 640), (572, 640), (612, 872), (412, 872)], INK)
    cv.polygon([(460, 648), (564, 648), (602, 864), (422, 864)], APRON)
    cv.capsule(466, 652, 442, 606, 16, APRON_SHADE)   # straps
    cv.capsule(558, 652, 582, 606, 16, APRON_SHADE)
    cv.rect(460, 724, 564, 736, RED)                  # waist tie stripe
    cv.rounded_rect(472, 772, 552, 838, 12, APRON_SHADE)  # pocket
    cv.rounded_rect(472, 772, 552, 792, 10, RED)
    flour_splotch(cv, 486, 694, 26, rng)              # the big splat
    flour_splotch(cv, 548, 668, 16, rng)
    flour_splotch(cv, 452, 806, 17, rng)
    flour_splotch(cv, 572, 824, 15, rng)
    flour_splotch(cv, 512, 852, 18, rng, alpha=210)

    # neck + big rounded head
    cv.rect(486, 600, 538, 648, TEAL_DARK)
    cv.rounded_rect(348, 388, 676, 648, 74, INK)
    cv.rounded_rect(356, 396, 668, 640, 68, TEAL)
    cv.ellipse(452, 452, 120, 52, TEAL_LIGHT, alpha=110)   # sheen
    # ear caps
    for ex in (348, 676):
        cv.circle(ex, 520, 30, INK)
        cv.circle(ex, 520, 23, AMBER)
        cv.circle(ex, 520, 10, TEAL_DARK)
    # face plate
    cv.rounded_rect(392, 432, 632, 612, 56, FACE)

    # a little chef hat, knocked sideways by the flour fight
    for hx, hy, hr in ((372, 398, 33), (408, 382, 39), (444, 396, 29)):
        cv.circle(hx, hy, hr + 5, INK)
    for hx, hy, hr in ((372, 398, 33), (408, 382, 39), (444, 396, 29)):
        cv.circle(hx, hy, hr, FLOUR)
    cv.polygon([(352, 420), (460, 398), (466, 438), (358, 460)], INK)
    cv.polygon([(359, 423), (454, 403), (459, 433), (365, 452)], CREAM)
    cv.polygon([(361, 438), (457, 418), (459, 433), (365, 452)], RED)
    flour_splotch(cv, 408, 378, 14, rng)
    # flour dusted across the face plate and head
    flour_splotch(cv, 424, 466, 17, rng, alpha=225)
    flour_splotch(cv, 606, 590, 14, rng, alpha=215)
    flour_splotch(cv, 618, 424, 16, rng)
    flour_splotch(cv, 540, 406, 17, rng, alpha=220)

    # ONE glowing eye, squinting with pride, gazing up at the loaf
    cv.circle(512, 502, 72, AMBER, alpha=60)       # glow halo
    cv.circle(512, 502, 56, AMBER, alpha=85)
    cv.circle(512, 502, 45, rgb("#ffe9a8"))        # sclera glow
    cv.circle(512, 486, 23, INK)                   # pupil, looking up
    cv.circle(503, 477, 8, FLOUR)                  # highlight
    # proud squint: a curved upper lid lowered over the top of the eye
    cv.ellipse(512, 446, 52, 32, FACE)
    cv.arc_dots(512, 446, 50, 31, 18, 162, 5, TEAL_LIGHT)  # lid rim
    # raised brow of triumph
    cv.arc_dots(512, 492, 66, 56, 208, 318, 7, TEAL_LIGHT)

    # small proud smile + rosy cheeks, clear of the eye
    cv.arc_dots(512, 562, 30, 22, 20, 160, 7, AMBER)
    cv.ellipse(428, 552, 25, 15, PINK, alpha=190)
    cv.ellipse(596, 552, 25, 15, PINK, alpha=190)
    flour_splotch(cv, 566, 584, 11, rng, alpha=200)  # flour on the chin


def draw_loaf(cv):
    rng = random.Random(11)
    cx, cy, tilt = 500, 226, 8        # leaning, sliding down to the right

    # wooden board it is sliding off, tilted with it
    th = math.radians(tilt)
    def rot(x, y):
        return (cx + x * math.cos(th) - y * math.sin(th),
                cy + 100 + x * math.sin(th) + y * math.cos(th))
    cv.polygon([rot(-308, -15), rot(308, -15), rot(288, 22), rot(-288, 22)],
               INK)
    cv.polygon([rot(-300, -11), rot(300, -11), rot(282, 16), rot(-282, 16)],
               WOOD_LIGHT)
    cv.polygon([rot(-300, 4), rot(300, 4), rot(290, 16), rot(-290, 16)],
               WOOD)
    flour_splotch(cv, 300, 302, 18, rng, alpha=220)
    flour_splotch(cv, 716, 368, 16, rng, alpha=220)

    # lopsided body: tall dome on the left, sagging droop spilling right
    cv.rotated_ellipse(cx - 30, cy, 238, 122, tilt, INK)
    cv.rotated_ellipse(cx + 178, cy + 58, 108, 80, tilt + 16, INK)
    cv.rotated_ellipse(cx - 30, cy, 228, 114, tilt, CRUST)
    cv.rotated_ellipse(cx + 178, cy + 58, 98, 72, tilt + 16, CRUST)
    # baked shading: darker base, golden crown
    cv.rotated_ellipse(cx - 36, cy + 46, 206, 74, tilt, CRUST_DARK, alpha=150)
    cv.rotated_ellipse(cx - 56, cy - 38, 186, 78, tilt, CRUST_LIGHT)
    cv.rotated_ellipse(cx + 190, cy + 38, 70, 48, tilt + 16, CRUST_LIGHT,
                       alpha=170)
    # a short crack where the sag is winning
    cv.arc_dots(cx + 196, cy + 18, 44, 52, 6, 64, 5, CRUST_DARK)

    # score marks: three short pale lens-shaped slashes across the crown
    for ox, oy in ((-152, -50), (-52, -72), (48, -64)):
        sx, sy = rot(ox, oy - 100)
        cv.rotated_ellipse(sx, sy, 44, 10, tilt - 34, CRUST_DARK, alpha=170)
        cv.rotated_ellipse(sx, sy - 2, 40, 8, tilt - 34, SCORE)

    # flour dusting settled on the crown
    flour_splotch(cv, cx - 150, cy - 92, 26, rng, alpha=225)
    flour_splotch(cv, cx + 44, cy - 100, 22, rng, alpha=225)
    flour_splotch(cv, cx + 196, cy - 16, 19, rng, alpha=210)

    # mitten hands gripping the board from below
    for hx, hy in ((252, 330), (772, 402)):
        cv.circle(hx, hy, 34, INK)
        cv.circle(hx, hy, 27, TEAL)
        for fx in (-16, 0, 16):
            cv.circle(hx + fx, hy - 24, 11, TEAL_LIGHT)
        flour_splotch(cv, hx, hy, 15, rng, alpha=210)


def draw_flour_chaos(cv):
    rng = random.Random(99)

    # tipped flour bag on the counter, spilling its guts
    cv.ellipse(168, 884, 118, 26, INK, alpha=60)
    cv.polygon([(78, 864), (104, 712), (224, 694), (256, 864)], INK)
    cv.polygon([(87, 857), (112, 721), (216, 704), (247, 857)],
               rgb("#e8d3ac"))
    cv.polygon([(112, 721), (216, 704), (206, 746), (120, 760)],
               rgb("#d9bd8a"))                       # folded top
    cv.rounded_rect(118, 774, 218, 842, 8, CREAM)    # label
    cv.circle(168, 802, 15, AMBER)                   # wheat-ish emblem
    cv.capsule(168, 820, 168, 788, 5, CRUST_DARK)
    flour_splotch(cv, 140, 748, 18, rng)
    # the spill: a proud white mountain range
    cv.ellipse(268, 862, 74, 26, FLOUR)
    cv.ellipse(238, 848, 44, 24, FLOUR)
    cv.ellipse(300, 852, 38, 18, FLOUR)
    flour_splotch(cv, 268, 856, 30, rng)

    # mixing bowl, right side, spoon defeated inside it
    cv.ellipse(852, 888, 104, 22, INK, alpha=60)
    cv.capsule(884, 812, 928, 736, 13, WOOD_DARK)    # spoon handle
    cv.ellipse(852, 824, 104, 30, INK)
    cv.polygon([(748, 824), (956, 824), (916, 892), (788, 892)], INK)
    cv.polygon([(756, 826), (948, 826), (910, 886), (794, 886)], RED)
    cv.ellipse(852, 824, 96, 24, rgb("#f3e2c2"))     # dough surface
    cv.ellipse(824, 816, 40, 16, FLOUR)
    flour_splotch(cv, 884, 852, 24, rng)

    # flour puff clouds drifting around the hero
    for px, py, s in ((212, 520, 42), (812, 540, 48), (168, 392, 32),
                      (856, 300, 36), (330, 150, 28)):
        for _ in range(6):
            ox, oy = rng.uniform(-s, s), rng.uniform(-s * 0.4, s * 0.4)
            r = s * rng.uniform(0.4, 0.8)
            cv.ellipse(px + ox, py + oy, r, r * 0.68, FLOUR, alpha=120)

    # dust motes + a few sparkles of triumph
    for _ in range(90):
        x, y = rng.uniform(40, 984), rng.uniform(60, 830)
        cv.circle(x, y, rng.uniform(1.6, 3.6), FLOUR, alpha=150)
    for sx, sy in ((212, 352), (812, 340), (648, 128), (368, 140)):
        cv.capsule(sx - 16, sy, sx + 16, sy, 6, AMBER)
        cv.capsule(sx, sy - 16, sx, sy + 16, 6, AMBER)
        cv.circle(sx, sy, 6, rgb("#ffe9a8"))


def render():
    cv = Canvas()
    draw_kitchen(cv)
    draw_robot(cv)
    draw_loaf(cv)
    draw_flour_chaos(cv)
    return downsample(cv.px)


def main():
    pixels = render()
    assert len(pixels) == SIZE * SIZE * 3, "pixel buffer has wrong size"
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    nbytes = write_png(OUT, pixels)
    # validate what landed on disk: signature, dimensions, size cap
    with open(OUT, "rb") as fh:
        head = fh.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    width, height = struct.unpack(">II", head[16:24])
    assert (width, height) == (SIZE, SIZE), f"bad dimensions {width}x{height}"
    assert nbytes <= 1024 * 1024, f"PNG too large: {nbytes} bytes"
    print(f"wrote {OUT}: {width}x{height}, {nbytes} bytes")


if __name__ == "__main__":
    main()
