#!/usr/bin/env python3
"""The Cat Is Innocent.

A serene orange cat sits perfectly upright, eyes closed, paws neatly
together -- while unraveled toilet paper loops all over the floor, wraps
around its body, and drapes over one ear, next to the empty cardboard
tube.  One frame, no caption: the evidence speaks for itself.

Pure Python 3 standard library.  The picture is rasterised by hand into
an RGB buffer at 2x supersampling, box-downsampled to 1024x1024, and
encoded as a PNG with zlib/struct/binascii.  Fully deterministic: two
runs produce byte-identical output.
"""

import binascii
import math
import os
import struct
import zlib

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersampling factor
W = SIZE * SS
H = SIZE * SS

# Palette: deep teal wall, warm floor, orange cat, white paper.
WALL = (14, 78, 80)
WALL_DARK = (10, 62, 64)
FLOOR = (233, 190, 138)
FLOOR_LINE = (214, 166, 112)
SHADOW = (196, 148, 98)
PAPER = (252, 252, 248)
PAPER_SHADE = (216, 222, 220)
PAPER_LINE = (178, 190, 188)
CARDBOARD = (198, 152, 104)
CARDBOARD_DARK = (158, 114, 72)
TUBE_HOLE = (92, 62, 38)
CAT = (244, 141, 45)
CAT_DARK = (214, 106, 28)
CAT_CREAM = (255, 230, 196)
PINK = (244, 150, 150)
INK = (46, 34, 28)

buf = bytearray(W * H * 3)


def _set(x, y, color):
    i = (y * W + x) * 3
    buf[i] = color[0]
    buf[i + 1] = color[1]
    buf[i + 2] = color[2]


def rect(x0, y0, x1, y1, color):
    """Filled axis-aligned rectangle (1024-space coordinates)."""
    xa, xb = int(x0 * SS), int(x1 * SS)
    ya, yb = int(y0 * SS), int(y1 * SS)
    row = bytes(color) * (xb - xa)
    for y in range(max(0, ya), min(H, yb)):
        i = (y * W + xa) * 3
        buf[i:i + len(row)] = row


def ellipse(cx, cy, rx, ry, color):
    """Filled ellipse (1024-space coordinates)."""
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    y0 = max(0, int(cy - ry))
    y1 = min(H - 1, int(cy + ry))
    for y in range(y0, y1 + 1):
        t = (y - cy) / ry
        if abs(t) >= 1.0:
            continue
        half = rx * math.sqrt(1.0 - t * t)
        xa = max(0, int(cx - half))
        xb = min(W - 1, int(cx + half))
        row = bytes(color) * (xb - xa + 1)
        i = (y * W + xa) * 3
        buf[i:i + len(row)] = row


def circle(cx, cy, r, color):
    ellipse(cx, cy, r, r, color)


def polygon(points, color):
    """Filled polygon via scanline even-odd fill (1024-space)."""
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    y0 = max(0, int(min(ys)))
    y1 = min(H - 1, int(max(ys)))
    n = len(pts)
    for y in range(y0, y1 + 1):
        nodes = []
        for i in range(n):
            x1, yy1 = pts[i]
            x2, yy2 = pts[(i + 1) % n]
            if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                nodes.append(x1 + (y - yy1) * (x2 - x1) / (yy2 - yy1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            xa = max(0, int(nodes[i]))
            xb = min(W - 1, int(nodes[i + 1]))
            if xb < xa:
                continue
            row = bytes(color) * (xb - xa + 1)
            j = (y * W + xa) * 3
            buf[j:j + len(row)] = row


def thick_line(p1, p2, width, color):
    """Line with round caps, stamped with circles (1024-space)."""
    dist = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    steps = max(1, int(dist / max(2.0, width / 5.0)))
    for i in range(steps + 1):
        t = i / steps
        circle(p1[0] + (p2[0] - p1[0]) * t,
               p1[1] + (p2[1] - p1[1]) * t, width / 2.0, color)


def polyline(points, width, color):
    for i in range(len(points) - 1):
        thick_line(points[i], points[i + 1], width, color)


def bezier(p0, p1, p2, p3, steps=48):
    """Sample a cubic Bezier curve into a point list."""
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        x = (u ** 3 * p0[0] + 3 * u * u * t * p1[0]
             + 3 * u * t * t * p2[0] + t ** 3 * p3[0])
        y = (u ** 3 * p0[1] + 3 * u * u * t * p1[1]
             + 3 * u * t * t * p2[1] + t ** 3 * p3[1])
        pts.append((x, y))
    return pts


def arc(cx, cy, rx, ry, a0, a1, steps=40):
    """Sample an elliptical arc (angles in degrees)."""
    pts = []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    return pts


def ribbon(points, width=52, shadow_color=SHADOW):
    """A toilet-paper ribbon: soft shadow, white body, perforation ticks."""
    shadow = [(x + 7, y + 10) for x, y in points]
    polyline(shadow, width, shadow_color)
    polyline(points, width, PAPER)
    # Perforation lines across the ribbon at regular intervals.
    total = 0.0
    next_tick = 110.0
    for i in range(len(points) - 1):
        x1, y1 = points[i]
        x2, y2 = points[i + 1]
        seg = math.hypot(x2 - x1, y2 - y1)
        if seg == 0:
            continue
        while total + seg >= next_tick:
            t = (next_tick - total) / seg
            cx, cy = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
            nx, ny = -(y2 - y1) / seg, (x2 - x1) / seg
            half = width / 2.0 - 5
            thick_line((cx - nx * half, cy - ny * half),
                        (cx + nx * half, cy + ny * half), 5, PAPER_LINE)
            next_tick += 150.0
        total += seg


def draw_scene():
    # Room: teal wall, warm floor, baseboard shadow line.
    rect(0, 0, SIZE, 742, WALL)
    rect(0, 742, SIZE, SIZE, FLOOR)
    rect(0, 730, SIZE, 746, WALL_DARK)
    for x in (128, 384, 640, 896):          # floor plank seams
        rect(x, 746, x + 6, SIZE, FLOOR_LINE)

    # Paper chaos on the floor (drawn first, cat sits on top of it).
    ribbon(bezier((812, 806), (640, 700), (700, 920), (470, 900))
           + bezier((470, 900), (260, 882), (300, 742), (128, 800))[1:])
    ribbon(bezier((150, 880), (330, 960), (560, 820), (760, 940))
           + bezier((760, 940), (900, 1000), (960, 880), (884, 812))[1:])
    ribbon(bezier((96, 700), (220, 640), (300, 760), (210, 842))
           + bezier((210, 842), (130, 910), (90, 830), (120, 760))[1:])

    # Empty wall holder upper right: bare spindle, one dangling last sheet.
    rect(792, 262, 924, 286, WALL_DARK)                  # wall plate
    rect(800, 286, 818, 330, WALL_DARK)                  # brackets
    rect(898, 286, 916, 330, WALL_DARK)
    thick_line((806, 330), (910, 330), 20, CARDBOARD_DARK)   # bare spindle
    ribbon(bezier((858, 336), (850, 410), (868, 470), (856, 540)),
           width=46, shadow_color=WALL_DARK)

    # Empty cardboard tube in the right foreground, unmistakable.
    ellipse(878, 924, 78, 22, SHADOW)                    # ground shadow
    rect(806, 800, 950, 916, CARDBOARD)
    rect(806, 800, 840, 916, CARDBOARD_DARK)             # side shading
    ellipse(878, 916, 72, 21, CARDBOARD)
    ellipse(878, 800, 72, 21, CARDBOARD_DARK)            # top rim
    ellipse(878, 800, 50, 13, TUBE_HOLE)                 # hollow core
    # One last scrap still clinging to the tube.
    ribbon(bezier((812, 836), (736, 872), (694, 816), (628, 862)), width=44)

    # Soft shadow under the cat.
    ellipse(512, 902, 268, 44, SHADOW)

    # Tail curling up the right side, striped, tip against the wall.
    tail = bezier((688, 868), (806, 830), (822, 676), (758, 584))
    polyline(tail, 52, CAT)
    for t in (0.45, 0.65, 0.85):                         # tail stripes
        i = int(t * (len(tail) - 1))
        x, y = tail[i]
        thick_line((x - 25, y - 4), (x + 25, y + 4), 13, CAT_DARK)

    # Haunches and body: one big serene seated silhouette.
    ellipse(330, 800, 118, 108, CAT)
    ellipse(694, 800, 118, 108, CAT)
    ellipse(512, 650, 216, 252, CAT)
    ellipse(512, 700, 138, 178, CAT_CREAM)               # cream belly

    # Front legs together, paws side by side.
    ellipse(468, 792, 42, 108, CAT)
    ellipse(556, 792, 42, 108, CAT)
    ellipse(468, 888, 58, 34, CAT_CREAM)
    ellipse(556, 888, 58, 34, CAT_CREAM)
    for px in (468, 556):                                # toe lines
        for dx in (-20, 0, 20):
            thick_line((px + dx, 868), (px + dx, 896), 6, CAT_DARK)

    # Paper wrapped around the body like a mummy (the giveaway).
    polyline(bezier((348, 612), (470, 668), (560, 640), (676, 700)), 50, PAPER)
    polyline(bezier((356, 724), (480, 776), (560, 752), (668, 800)), 50, PAPER)
    polyline(bezier((420, 560), (500, 640), (540, 720), (612, 812)), 46, PAPER)
    polyline(bezier((348, 612), (470, 668), (560, 640), (676, 700)), 6, PAPER_SHADE)

    # Ears (behind the head), then the head itself.
    polygon([(392, 318), (356, 150), (512, 238)], CAT)
    polygon([(632, 318), (668, 150), (512, 238)], CAT)
    polygon([(400, 288), (382, 196), (466, 246)], PINK)
    polygon([(624, 288), (642, 196), (558, 246)], PINK)
    circle(512, 382, 172, CAT)

    # Forehead stripes.
    for dx, tilt in ((-58, -14), (0, 0), (58, 14)):
        thick_line((512 + dx, 228), (512 + dx + tilt, 292), 17, CAT_DARK)

    # Cream muzzle, pink nose, tiny content mouth.
    ellipse(512, 452, 96, 66, CAT_CREAM)
    polygon([(488, 420), (536, 420), (512, 448)], PINK)
    polyline(arc(488, 448, 24, 18, 20, 160), 7, INK)
    polyline(arc(536, 448, 24, 18, 20, 160), 7, INK)

    # Eyes closed in calm arcs: total innocence.
    polyline(arc(436, 382, 40, 26, 15, 165), 11, INK)
    polyline(arc(588, 382, 40, 26, 15, 165), 11, INK)

    # Whiskers.
    for side in (-1, 1):
        for dy, lift in ((-16, -22), (6, 0), (28, 24)):
            thick_line((512 + side * 84, 442 + dy),
                       (512 + side * 216, 442 + dy + lift), 6, INK)

    # One strip of paper draped over the left ear, hanging by the cheek.
    ribbon(bezier((316, 512), (306, 372), (330, 244), (398, 186))
           + bezier((398, 186), (436, 160), (458, 198), (442, 246))[1:],
           width=42)

    # A final loop of paper crossing the floor in front of the cat.
    ribbon(bezier((216, 968), (400, 902), (640, 992), (806, 934)), width=48)


def downsample():
    """Box-downsample the supersampled buffer to SIZE x SIZE."""
    out = bytearray(SIZE * SIZE * 3)
    src = buf
    for y in range(SIZE):
        row0 = (2 * y) * W * 3
        row1 = (2 * y + 1) * W * 3
        dst = y * SIZE * 3
        for x in range(SIZE):
            i0 = row0 + 6 * x
            i1 = row1 + 6 * x
            o = dst + 3 * x
            out[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[o + 1] = (src[i0 + 1] + src[i0 + 4]
                          + src[i1 + 1] + src[i1 + 4]) >> 2
            out[o + 2] = (src[i0 + 2] + src[i0 + 5]
                          + src[i1 + 2] + src[i1 + 5]) >> 2
    return out


def encode_png(rgb):
    """Encode an RGB buffer as PNG bytes (filter 0 rows, zlib)."""
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", binascii.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    draw_scene()
    png = encode_png(downsample())
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(png)
    print("wrote %s (%d bytes, %dx%d)" % (path, len(png), SIZE, SIZE))


if __name__ == "__main__":
    main()
