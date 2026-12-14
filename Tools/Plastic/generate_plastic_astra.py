"""Astra food-grade PP textures. Run generate_granule_bags.py for both variants.

Coordinates are in native pixels. Each component is painted through an
affine frame at 8x. The only black stroke is built once, from the union of
the silhouettes. Interior translucence is an optical effect in opaque RGB.
"""

from __future__ import annotations

import math
from functools import lru_cache
from random import Random

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

SIZE, SS = 256, 8
N = SIZE * SS
LZ = Image.Resampling.LANCZOS
PAPER = "fafffc"
PEARL = "e4f3f4"


@lru_cache(None)
def rgb(hex_color):
    return tuple(bytes.fromhex(hex_color))


def tint(c, amount):
    return "".join(f"{min(255, max(0, round(v * amount))):02x}" for v in rgb(c))


def mix(a, b, k):
    return tuple(x + (y - x) * k for x, y in zip(a, b))


def offset(points, x=0, y=0):
    return [(u + x, v + y) for u, v in points]


def poly(*xy):
    return list(zip(xy[::2], xy[1::2]))


def path(start, *segments):
    """Straight, quadratic and cubic segments sharing their last knot."""
    result = [start]
    for seg in segments:
        nodes = poly(*seg)
        if len(nodes) == 1:
            result.append(nodes[0])
            continue
        origin = result[-1]
        n = max(8, min(60, int(math.dist(origin, nodes[-1]) * 1.2) + 6))
        for i in range(1, n + 1):
            u = i / n
            if len(nodes) == 2:
                result.append(mix(mix(origin, nodes[0], u), mix(*nodes, u), u))
            else:
                a, b, c = nodes
                mid = mix(a, b, u)
                result.append(mix(mix(mix(origin, a, u), mid, u), mix(mid, mix(b, c, u), u), u))
    return result


def bevel(pts, r):
    if isinstance(r, (float, int)):
        r = [r] * len(pts)
    a = []
    for i, (p, radius) in enumerate(zip(pts, r)):
        prev, nxt = pts[i - 1], pts[(i + 1) % len(pts)]

        def along(q):
            return mix(p, q, min(0.48, radius / max(0.01, math.dist(p, q))))

        a += path(along(prev), (*p, *along(nxt))) if radius else [p]
    return a


def arc(x, y, a, b, lo=0, hi=360, steps=None):
    n = steps or max(12, round((abs(hi - lo) / 360) * max(36, 4 * b)))
    th = np.linspace(math.radians(lo), math.radians(hi), n + 1)
    return list(zip(x + a * np.cos(th), y + b * np.sin(th)))


def gradient(x, y, x2, y2, *colors):
    """Project onto an arbitrary material axis, measured in object space."""
    if isinstance(colors[0], str):
        colors = tuple((i / (len(colors) - 1), col) for i, col in enumerate(colors))
    return (x, y, x2, y2, colors)


@lru_cache(512)
def palette(stops):
    u, colors = zip(*stops)
    channels = tuple(zip(*(rgb(c) for c in colors)))
    ramp = np.linspace(0.0, 1.0, 1025)
    return np.stack([np.interp(ramp, u, vals) for vals in channels], 1).round().astype("uint8")


class Pen:
    """Crop every operation to its own bounds. Clip masks are binary at 8x."""

    def __init__(self, im=None, m=(1.0, 0.0, 0.0, 1.0, 0.0, 0.0), clip=None):
        self.im = Image.new("RGBA", (N, N)) if im is None else im
        self.m = m
        self.clip = clip
        a, b, c, d, _, _ = m
        self.scale = math.sqrt(abs(a * d - b * c))

    def frame(self, x, y, angle=0, sx=1, sy=None):
        sy = sx if sy is None else sy
        co, si = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        return self.basis((x, y), (co * sx, si * sx), (-si * sy, co * sy))

    def basis(self, anchor, dx, dy):
        a, b, c, d, u, v = self.m

        def vector(x, y):
            return a * x + c * y, b * x + d * y

        x, y = vector(*anchor)
        return Pen(self.im, (*vector(*dx), *vector(*dy), u + x, v + y), self.clip)

    def layer(self):
        return Pen(m=self.m)

    def coords(self, pts):
        a, b, c, d, u, v = self.m
        return [
            (round((x * a + y * c + u) * SS - 0.5), round((x * b + y * d + v) * SS - 0.5)) for x, y in pts
        ]

    def masked(self, pts):
        mask = Image.new("L", (N, N))
        ImageDraw.Draw(mask).polygon(self.coords(pts), fill=255)
        if self.clip is not None:
            mask = ImageChops.multiply(mask, self.clip)
        return Pen(self.im, self.m, mask)

    def fill(self, pts, color, opacity=1, width=0, closed=False):
        xy = self.coords(pts)
        w = max(1, round(width * self.scale * SS)) if width else 0
        xs, ys = zip(*xy)
        x0, y0 = max(0, min(xs) - w), max(0, min(ys) - w)
        x1, y1 = min(N, max(xs) + w + 1), min(N, max(ys) + w + 1)
        if x1 <= x0 or y1 <= y0:
            return
        box = (x0, y0, x1, y1)
        xy = [(x - x0, y - y0) for x, y in xy]
        alpha = Image.new("L", (x1 - x0, y1 - y0))
        draw = ImageDraw.Draw(alpha)
        val = round(255 * opacity)
        if w:
            draw.line(xy + xy[:1] if closed else xy, fill=val, width=w, joint="curve")
            if not closed and w > 2:
                r = (w - 1) * 0.5
                for x, y in [xy[0], xy[-1]]:
                    draw.ellipse((x - r, y - r, x + r, y + r), fill=val)
        else:
            draw.polygon(xy, fill=val)
        if self.clip is not None:
            alpha = ImageChops.multiply(alpha, self.clip.crop(box))
        if isinstance(color, str):
            ink = (*rgb(color), 255)
        else:
            px, py, qx, qy, stops = color
            a, b, c, d, u, v = self.m
            dx, dy = qx - px, qy - py
            det = (a * d - b * c) * (dx * dx + dy * dy)
            gx, gy = (dx * d - dy * b) / det, (dy * a - dx * c) / det
            start = (a * px + c * py + u) * SS - 0.5, (b * px + d * py + v) * SS - 0.5
            tx = (np.arange(x0, x1, dtype=np.float32) - start[0]) * (gx * 1024 / SS)
            ty = (np.arange(y0, y1, dtype=np.float32) - start[1]) * (gy * 1024 / SS)
            index = (ty[:, None] + tx[None, :]).clip(0, 1024).round().astype("int16")
            ink = Image.fromarray(palette(stops)[index]).convert("RGBA")
        self.im.paste(ink, box, alpha)

    def line(self, pts, color, width, opacity=1, closed=False):
        self.fill(pts, color, opacity, width, closed)

    def panel(self, pts, color, r=0, opacity=1):
        self.fill(bevel(pts, r) if r else pts, color, opacity)

    def drop(self, layer, shade=1.0, contact=0, shift=(2, 3)):
        """Soft, cool contact shadow cast only on already painted material."""
        graphic = layer.im
        mask = graphic.getchannel("A")
        if contact and self.im.getbbox():
            receiver = self.im.getchannel("A")
            cast = Image.new("L", (N, N))
            cast.paste(mask, (round(shift[0] * SS), round(shift[1] * SS)))
            for blur, strength in [(contact, 0.58), (contact * 0.26, 0.80)]:
                edge = cast.filter(ImageFilter.GaussianBlur(blur * SS))
                edge = ImageChops.multiply(edge, receiver).point(lambda k: round(k * strength))
                self.im.paste((45, 76, 91, 255), (0, 0, N, N), edge)
        if shade != 1:
            graphic = graphic.point([round(k * shade) for k in range(256)] * 3 + list(range(256)))
        self.im.alpha_composite(graphic)


def finish(art, radius=3.8):
    """Circular outer ink, Lanczos RGB and coverage, clipped filter side lobes."""
    mask = art.im.getchannel("A").point(lambda i: 255 if i > 115 else 0)
    solid = mask.copy()
    # A union of integer translated silhouettes on a dense sub-pixel circle.
    # At this sampling interval consecutive offsets are at most 2 samples apart.
    r = round(radius * SS)
    n = math.ceil(math.pi * r)
    for i in range(n):
        k = i * math.tau / n
        shifted = Image.new("L", mask.size)
        shifted.paste(mask, (round(r * math.cos(k)), round(r * math.sin(k))))
        solid = ImageChops.lighter(solid, shifted)
    size = (SIZE, SIZE)
    cov = np.asarray(solid.resize(size, Image.Resampling.BOX))
    a = np.array(solid.resize(size, LZ))
    a[(cov == 0) | (a < 4)] = 0
    a[(cov == 255) | (a > 251)] = 255
    void = Image.fromarray(np.where(a > 0, 255, 0).astype("uint8")).copy()
    ImageDraw.floodfill(void, (0, 0), 127)
    a[np.asarray(void) == 0] = 255
    # RGB uses an independent black matte, so no straight-alpha light fringe.
    matte = Image.new("RGB", (N, N))
    matte.paste(art.im, (0, 0), mask)
    col = np.array(matte.resize(size, LZ))
    col[a < 255] = 0
    return Image.fromarray(np.dstack((col, a)))


# ---------------------------------------------------------------------------
# Resin. Short cut extrusions catch light on a flat, slightly rounded end.
# Their shadows belong to the mass of resin. There are no outlined beads.
# ---------------------------------------------------------------------------


def pellet(p, x, y, size, angle, ratio, brightness, profile):
    q = p.frame(x, y, angle, size / 16.0, size / 16.0 * ratio)
    # Two silhouettes keep a mass of pellets from looking like marbles.
    body = path(
        (-7.8, -1.7),
        (-8, -5.8, -4, -6.8, -0.7, -6.8),
        (4, -6.9, 7.5, -5.2, 7.6, -2.5),
        (7.8, 1.2),
        (8, 4.8, 4.3, 6.7, 0.6, 6.7),
        (-4.4, 6.8, -7.4, 5, -7.6, 2.4),
    )
    cap = path(
        (-7.4, -2.35),
        (-7.2, -5.7, -3.7, -6.45, -0.5, -6.45),
        (4.3, -6.5, 7.2, -4.8, 7.2, -2.3),
        (7.2, 0.6, 3.4, 2.4, -0.1, 2.4),
        (-4, 2.45, -7.4, 0.6, -7.4, -2.35),
    )
    if profile:
        body = bevel(
            poly(-7, -3, -4, -6.7, 3.1, -6.8, 7.5, -4.4, 7.4, 2.4, 4.5, 6.2, -2.5, 6.6, -7.2, 4.4), 3.0
        )
        cap = bevel(poly(-6.9, -2.6, -4, -6.6, 3, -6.7, 7.25, -4.1, 6.5, -0.3, 3.2, 1.7, -3.9, 1.55), 3)
    # Incident light in the cut's local frame.
    light = math.radians(-125 - angle)
    u, v = 7 * math.cos(light), 7 * math.sin(light)

    def c(s):
        return tint(s, brightness)

    q.fill(offset(body, 0.35, 0.9), c("587680"), 0.66)
    q.fill(
        body,
        gradient(u, v, -u, -v, (0, c("eef6ef")), (0.4, c("ccdbd8")), (0.77, c("9db9bd")), (1, c("75929c"))),
    )
    q.fill(cap, gradient(u * 0.85, v * 0.8 - 1, -u * 0.65, -v * 0.7, c("fffef2"), c("e7ede6"), c("bfd3d1")))
    q.line(path((-5.8, -3.25), (-4.7, -5.22, -2.4, -5.44, 0.25, -5.4)), c("fffff6"), 1.1, 0.79)


def resin_rows(p, rows, seed, in_bag=True):
    """Rows specify the art-directed *envelope*, never a regular point grid."""
    rng = Random(seed)
    for j, (left, right, y, n, diameter) in enumerate(rows):
        # Uneven strata and local slopes help contiguous highlights coalesce.
        stride = (right - left) / max(1, n - 1)
        row = []
        bias = rng.uniform(-1.0, 1.0)
        for i in range(n):
            t = i / max(1, n - 1)
            x = mix((left, 0), (right, 0), t)[0] + rng.uniform(-0.15, 0.15) * stride
            dy = rng.uniform(-0.145, 0.145) + 0.07 * math.sin(t * 5.3 + 1.4 * j) + bias * (t - 0.5) * 0.13
            size = diameter * rng.uniform(0.91, 1.16)
            angle = rng.uniform(-48, 48) + (rng.choice([-36, 36]) if rng.random() < 0.26 else 0)
            ratio = rng.uniform(0.84, 1.12)
            light = 1.015 - 0.065 * t - 0.035 * j / len(rows) + rng.uniform(-0.034, 0.058)
            if not in_bag:
                light += 0.01 - max(0.0, (x - 124) / 93) * 0.125 - max(0.0, (y - 84) / 54) * 0.06
            row.append((x, y + dy * diameter, size, angle, ratio, light, rng.random() > 0.64))
        for args in sorted(row, key=lambda item: item[1]):
            pellet(p, *args)


def pouch(pen, cx, cy, angle, scale, seed, shade=1.0, large=False, contact=0):
    """Heat-sealed pillow pouch with two folded gussets and a shallow fin."""
    layer = pen.layer()
    stretch = 1.12 if large else 1
    p = layer.frame(cx, cy, angle, scale * stretch, scale).frame(-50, -64)
    # Slightly bowed transverse welds, a side nick and a compressed base.
    outer = path(
        (3, 2),
        (4, 0.1, 6, 0.1),
        (40, 1.5, 65, -0.6, 95, 1.1),
        (97, 0.9, 97, 3.5),
        (96, 10),
        (93.5, 12),
        (95.6, 13.3),
        (95, 17),
        (92, 22),
        (93, 30),
        (97, 39, 99, 51, 99, 64),
        (99, 94),
        (98.8, 103, 95, 110),
        (97.3, 120),
        (96.8, 125.2),
        (94.8, 126.7),
        (74, 126, 58, 128, 42, 127),
        (21, 125.4, 5, 126.25),
        (2, 125),
        (3.3, 117),
        (6, 111),
        (1.2, 103, 1, 93),
        (1.6, 63),
        (1.5, 53, 5, 38, 7.8, 29),
        (8.1, 23),
        (4.4, 16),
        (4.6, 13.6),
        (6.4, 12),
        (4.15, 10.3),
    )
    p.fill(
        outer,
        gradient(
            1,
            57,
            97,
            63,
            (0, "82a7af"),
            (0.075, "cde3e5"),
            (0.18, "f5fcf9"),
            (0.42, "c9e0e3"),
            (0.77, "adcbd2"),
            (0.91, "73959f"),
            (1, "b8d9de"),
        ),
    )
    q = p.masked(outer)
    # Clear headspace and far wall. The folded triangular webs interrupt
    # the reflected plane and connect the neck to each expanded shoulder.
    q.fill(
        poly(3, 14, 97, 14, 98, 39, 85, 57, 13, 57, 4, 34),
        gradient(
            40, 14, 43, 45, (0, "6b8d99"), (0.17, "acc8d0"), (0.48, "bdd8de"), (0.69, "dbecef"), (1, "8facb5")
        ),
    )
    q.fill(poly(3, 17, 14, 19, 18, 26, 11, 51, 3, 61, 8, 32), "648693", 0.69)
    q.fill(poly(5, 17, 9, 18, 29, 41, 16, 36), "ecfbfb", 0.81)
    q.fill(poly(9, 16, 45, 18, 32, 23, 17, 23), "e5f4f6", 0.6)
    q.fill(poly(94, 16, 87, 19, 65, 44, 88, 42, 95, 61, 91, 27), "5f838f", 0.67)
    q.fill(poly(91, 17, 90, 28, 85, 36, 86, 24), "e8fbf9", 0.85)
    q.fill(poly(86, 20, 70, 37, 46, 39, 65, 30), "f4ffff", 0.32)
    q.line(path((12, 20), (17, 24, 25, 31)), PAPER, 1.4, 0.78)

    # A common cool contact colour only shows through where grains touch.
    level = 32 if large else 39
    bed = path(
        (7, 56),
        (14, level + 3, 31, level + 3, 48, level - 1),
        (62, level - 2, 78, level + 1, 90, level + 9),
        (96, 55),
        (95, 94),
        (92, 107, 78, 113),
        (48, 118),
        (21, 114),
        (9, 109, 5, 99),
    )
    q.fill(bed, gradient(39, level - 5, 67, 114, "6e9098", "7a99a0", "5e808b"))
    window = path(
        (5, 51),
        (13, level - 5, 24, level - 10, 43, level - 12),
        (73, level - 13, 92, level + 1, 94, 44),
        (96, 95),
        (94, 106, 83, 111),
        (71, 115, 55, 116, 42, 116),
        (22, 115, 12, 110),
        (4, 102, 4, 87),
    )
    inside = q.masked(window)
    if large:
        rows = [
            (26, 74, 34, 5, 14.2),
            (13, 88, 41, 7, 14.8),
            (7, 94, 50, 8, 14),
            (11, 89, 59, 7, 15),
            (6, 91, 68, 8, 14.5),
            (10, 94, 77, 8, 14.6),
            (8, 87, 86, 7, 15.4),
            (12, 94, 95, 8, 14.3),
            (11, 86, 104, 7, 15.1),
            (19, 76, 112, 6, 14.3),
        ]
    else:
        rows = [
            (24, 75, 44, 4, 19.3),
            (9, 89, 53, 6, 19.5),
            (14, 88, 65, 5, 20.3),
            (7, 93, 77, 6, 19.7),
            (12, 88, 90, 5, 20.1),
            (9, 91, 102, 6, 19.2),
            (22, 77, 113, 4, 19.0),
        ]
    resin_rows(inside, rows, seed)

    # Film over the resin. Deliberate refraction at the folded sides and
    # bottom creates a transparent reading with fully opaque interior pixels.
    body = path((8, 19), (93, 17), (101, 50), (100, 106), (91, 120), (8, 122), (0, 100), (0, 55))
    q.fill(
        body,
        gradient(
            0, 61, 100, 61, (0, "7aa6b7"), (0.22, "eaf7f8"), (0.6, "cee5e5"), (0.83, "aacecf"), (1, "5b8598")
        ),
        0.15,
    )
    q.fill(
        path(
            (94, 27), (105, 47), (103, 106), (87, 116), (69, 116), (83, 106, 86, 95), (89, 77, 92, 48, 83, 31)
        ),
        "5a8598",
        0.41,
    )
    q.fill(
        path((93, 32), (96, 57, 96, 62), (95, 101), (91, 109), (80, 114), (90, 98, 93, 82, 92, 57)),
        "587986",
        0.65,
    )
    q.fill(path((3, 43), (13, 28), (9, 69, 10, 94), (17, 106), (12, 112), (3, 105)), "b3d4da", 0.54)
    q.fill(poly(4, 107, 12, 97, 10, 70, 15, 100, 30, 113, 12, 111), "739aa5", 0.48)
    q.fill(
        path(
            (2, 109), (8, 104), (17, 109, 35, 112, 53, 112), (79, 111, 88, 106, 95, 101), (99, 120), (5, 124)
        ),
        gradient(27, 107, 27, 120, "c7dbd8", "789ca8", "567885"),
        0.78,
    )
    q.fill(poly(83, 108, 75, 111, 93, 95, 88, 104, 96, 113, 91, 112), "d9eff1", 0.63)
    q.fill(poly(5, 114, 8, 105, 18, 96, 12, 106, 20, 113), "f4fdfa", 0.86)
    q.fill(poly(92, 112, 74, 103, 84, 112, 63, 117, 87, 115), "71929c", 0.83)
    q.fill(
        poly(5, 110, 20, 116, 50, 118, 83, 115, 95, 111, 99, 129, 1, 129),
        gradient(12, 111, 11, 127, "90afbb", "d7ebee", "90b0b9"),
    )
    q.line(path((7, 116), (30, 121, 70, 122, 92, 116)), "effcfc", 1.85, 0.85)
    q.line(path((5, 120), (34, 119, 61, 125, 95, 119)), "63848f", 1.55)
    q.line(path((7, 123), (32, 122, 58, 128, 94, 122)), "c8e5e8", 1.2)
    q.fill(poly(6, 124, 11, 114, 17, 117, 12, 122, 32, 126), "7699a7", 0.64)

    # One broad skylight with a short reflected shoulder and fine edge glints.
    q.fill(
        path(
            (9, 39),
            (22, 26, 39, 23, 55, 21),
            (46, 38, 27, 61, 22, 84),
            (22, 92, 18, 100),
            (14, 83, 14, 63, 16, 49),
        ),
        gradient(11, 35, 38, 81, "ffffff", "f6fffd", "d6f3f7"),
        0.24,
    )
    q.fill(
        path((9, 45), (15, 30, 32, 26, 43, 25), (30, 28, 19, 36, 16, 44), (13, 66, 12, 73), (10, 58)),
        PAPER,
        0.91,
    )
    q.fill(poly(15, 76, 17, 61, 20, 51, 18.4, 71, 20, 87, 16, 91), PAPER, 0.73)
    q.fill(poly(4, 78, 5, 56, 10, 34, 8, 58, 7, 90, 10, 101, 5, 95), PAPER, 0.95)
    q.fill(path((45, 26), (59, 21, 74, 22, 80, 24), (65, 24, 51, 28), (40, 33)), PAPER, 0.74)
    q.fill(path((87, 32), (92, 43, 95, 62, 93, 81), (91, 63, 89, 46, 86, 42)), PAPER, 0.77)
    q.line(path((96, 68), (97, 91, 94, 99)), "dbf0ef", 1.3, 0.88)
    q.fill(poly(74, 107, 84, 96, 89, 80, 87, 99), PAPER, 0.5)
    q.fill(poly(17, 107, 32, 111, 48, 113, 24, 112), PAPER, 0.85)
    # Closely spaced pressure rails, with short crimp marks at the exits.
    seal = path((1, -2), (99, -1), (98, 16), (80, 19, 61, 17.1, 46, 17.7), (26, 18.4, 12, 18, 3, 16.5))
    q.fill(
        seal,
        gradient(
            50,
            0,
            50,
            18,
            (0, "a7c9d1"),
            (0.18, "edf6f6"),
            (0.4, "cce3e7"),
            (0.6, "87adba"),
            (0.83, "d7e8ec"),
            (1, "92b2bb"),
        ),
    )
    q.fill(poly(12, 0, 40, 0, 30, 17, 18, 17), PAPER, 0.32)
    q.fill(poly(71, 0, 83, 0, 75, 18, 66, 18), "638b9a", 0.16)
    for y, col, w in [
        (2.4, "f6fffb", 1.8),
        (6.5, "617f8b", 1.9),
        (8.7, "effffc", 1.6),
        (13, "5d838e", 2.0),
        (15.2, "e6f6f5", 1.15),
        (17.1, "4e707e", 1.05),
    ]:
        q.line(path((4, y), (38, y + 2, 71, y - 0.95, 96, y + 0.4)), col, w)
    for a in [8.2, 11.5, 14.8, 85.1, 88.4, 91.7]:
        q.line([(a, 9.3), (a + 0.35, 11.4)], "618996", 0.95, 0.82)
    q.line(path((8, 20), (6, 40, 3, 48, 3.5, 73), (3, 99, 7, 108)), "658996", 1.12, 0.8)
    q.line(outer, "4c6e79", 1.7, 0.8, True)
    pen.drop(layer, shade, contact, (scale * 2.4, scale * 4.5))


def bag_group(tier):
    out = Pen()
    if tier == "a":
        pouch(out, 128, 128, -11, 0.79, 173)
    elif tier == "b":
        pouch(out, 86, 106, -20, 0.76, 56, 0.92)
        pouch(out, 171, 107, 17, 0.76, 94, 0.95, contact=4)
        pouch(out, 127, 153, -7, 0.79, 173, contact=6)
    else:
        pouch(out, 145, 100, 23, 1.05, 12, 0.87, True)
        pouch(out, 102, 126, -25, 1.05, 93, 0.94, True, 6)
        pouch(out, 140, 157, 70, 1.06, 70, 1, True, 7)
    return finish(out, 3.5 if tier == "a" else 3.85)


# ---------------------------------------------------------------------------
# The returnable tote. Both draft-angled faces are evaluated on the same
# trapezoid, so the ribs, foot rail and mould parting line share a perspective.
# ---------------------------------------------------------------------------


def tote_wall(p, left, right, foot_l, foot_r, width, light):
    def pt(u, v):
        t = v / 100
        return mix(mix(left, foot_l, t), mix(right, foot_r, t), u / width)

    def shape(*xy):
        return [pt(u, v) for u, v in poly(*xy)]

    def panel(x, y, w, h, col, r=0, opacity=1):
        p.panel(shape(x, y, x + w, y, x + w, y + h, x, y + h), col, r, opacity)

    def band(y, h, col, x=0, w=None):
        panel(x, y, width - x if w is None else w, h, col)

    def tone(lit, dark):
        return lit if light else dark

    def grad(y0, y1, *stops):
        # Normal to the top rail. This keeps the cast shade parallel to it.
        x, y = pt(width * 0.5, y0)
        slope = (right[1] - left[1]) / (right[0] - left[0])
        h = pt(width * 0.5, y1)[1] - y
        return gradient(x, y, x - slope * h / (1 + slope * slope), y + h / (1 + slope * slope), *stops)

    m = width
    panel(
        0,
        0,
        m,
        100,
        grad(
            0,
            97,
            *tone(
                ["527987", "abc5cd", "bed6db", "b7d0d5", "95b3bc"],
                ["395967", "658695", "7396a4", "7493a0", "5c808d"],
            ),
        ),
    )
    # Moulded feet and a double step at the base.
    band(91, 9, tone("81a1ac", "506e7a"))
    band(92, 3.2, tone("d7e5e6", "8faebb"))
    band(97.8, 2.2, tone("678793", "496571"))
    p.panel(shape(14, 94, 18, 91, m - 18, 91, m - 13, 94, m - 13, 100, 14, 100), tone("6c8b96", "4b6975"), 1)
    band(95, 1.75, tone("abc3c9", "7696a2"), 16, m - 32)
    band(88.5, 3.1, tone("9db9c2", "587b89"))
    band(87.6, 1.6, tone("e0eeee", "aac5ce"))

    # The recess is a single quiet plane. Its return is bright on the
    # lower edge and occluded immediately under the upper rail.
    xl, xr = (19, m - 19) if light else (13, m - 13)
    recess = shape(xl, 23, xr, 23, xr, 80, xr - 4, 85, xl + 4, 85, xl, 80)
    p.panel(recess, tone("e3efee", "a3bdc5"), 1.7)
    p.panel(shape(xl, 22, xr, 22, xr, 78, xr - 4.6, 82, xl + 4, 82, xl, 78), tone("80a1ae", "4c6d7e"), 1.8)
    field = shape(xl + 3, 25, xr - 2, 25, xr - 2, 76, xr - 5, 80, xl + 6, 80, xl + 3, 77)
    p.panel(
        field,
        grad(
            24,
            78,
            *tone(
                [(0, "7a98a3"), (0.15, "a0bbc4"), (0.76, "b2cbd1"), (1, "bcd2d5")],
                [(0, "385966"), (0.19, "577986"), (0.8, "70939f"), (1, "82a1ab")],
            ),
        ),
        1.4,
    )
    p.line(shape(xl + 4, 80, xl + 6, 81, xr - 5, 81, xr - 2.4, 78), tone("b2cbd2", "83a1ab"), 1.15)
    if light:
        # Minimal changes of sheen in the moulded panel.
        p.fill(shape(xl + 4, 29, xr - 23, 27, xl + 4, 36), "eaf4f5", 0.14)
        p.fill(shape(xr - 4, 75, xr - 4, 46, xr - 12, 76, xr - 40, 78), "d5e5e8", 0.14)
    else:
        # The grip has a recessed return and a round undercut. No black hole.
        x0, x1 = 23, m - 22
        p.panel(shape(x0 - 3, 26, x1 + 3, 26, x1 + 2, 45, x1 - 3, 50, x0 + 3, 50, x0 - 3, 44), "96b2bd", 3.2)
        p.panel(
            shape(x0 - 3, 24, x1 + 3, 24, x1 + 2, 42, x1 - 3, 47.7, x0 + 3, 47.7, x0 - 3, 42), "547481", 2.5
        )
        p.panel(
            shape(x0 + 1, 28, x1, 28, x1, 39, x1 - 4, 43, x0 + 4, 43, x0, 40),
            grad(28, 43, "2f4f5f", "3a5a68", "486c79"),
            3,
        )
        p.line(shape(x0 + 3, 42, x0 + 6, 43, x1 - 5, 43, x1 - 2, 40), "8fb0b9", 1.7)
        panel(x0 - 2, 25, x1 - x0 + 4, 4.2, "7f9fab", 2.3)
        band(24.7, 1.2, "abc6cc", x0, m - 2 * x0)

    # Structural webs. Their front planes catch the key, one side falls
    # into shade, and a tapered triangular root joins the foot rail.
    for u, w in (
        [(1, 6), (12, 4.5), (m - 16, 4.5), (m - 6, 5)]
        if light
        else [(0, 5.2), (9, 3), (m - 13, 3.5), (m - 6.5, 5.5)]
    ):
        p.fill(
            shape(u, 16, min(m, u + w + 2.6), 16, min(m, u + w + 1.4), 82, min(m, u + w + 2.5), 88, u, 88),
            tone("758f9b", "476674"),
            0.87,
        )
        p.fill(
            shape(u, 16, u + w, 16, u + w - 0.65, 80, u + w + 1, 87, u, 87),
            grad(
                16,
                89,
                *tone(["839fac", "d9e6e7", "c5dbde", "c1d4d8"], ["557986", "93b1be", "84a5b0", "799ba6"]),
            ),
        )
        p.fill(shape(u, 19, u + 1.45, 23, u + 1.3, 82, u, 86), tone("f6fbf7", "bed6db"), 0.93)
        p.fill(shape(u, 87, u + w + 1, 87, u + w - 1, 81), tone("ecf5f1", "aac5cb"), 0.82)

    band(0, 19.8, tone("688795", "436474"))
    band(3, 12, grad(3, 15, *tone(["6a8995", "aac0c8"], ["405e6c", "7694a1"])))
    band(14, 3.6, tone("c7dade", "89a9b5"))
    band(13.8, 1, tone("eef8f6", "bed2d5"))
    for x in (5, m - 13):
        panel(x, 2, 8, 11.9, tone("8da8b3", "516e7b"))
        panel(x + 0.1, 3, 2.1, 10.5, tone("c6dbe0", "839fab"))


def tote():
    p = Pen().frame(127.5, 129, 0, 0.982).frame(-128, -128)
    p.fill(poly(15, 76, 241, 80, 232, 180, 146, 232, 25, 178), "536e79")
    tote_wall(p, (16, 76), (146, 132), (25, 178), (146, 232), 130, True)
    tote_wall(p, (146, 132), (240, 82), (146, 232), (232, 180), 94, False)
    # Continuous rounded corner seam catching a bounce along the foot.
    p.fill(
        poly(142, 136, 146, 137, 148, 136, 148, 230, 146, 232, 142, 230),
        gradient(142, 200, 148, 200, "d9e8e9", "8fadba", "5d7d89"),
    )
    p.line(poly(148, 153, 148, 226), "476775", 1.05)
    # Front of the rolled rim, undercut below the upper bead.
    rim = [(11, 72), (109, 25), (245, 79), (146, 133)]

    def lip(z):
        return offset(rim, 0, z)

    p.panel(lip(11), "425e6d", [6, 8, 6, 9])
    p.panel(lip(8), "7e9da9", [5, 7, 5, 8])
    p.panel(
        poly(11, 71, 146, 129, 146, 142, 11, 80),
        gradient(11, 77, 145, 131, (0, "aac6cb"), (0.055, "d6e7e7"), (0.89, "bfd3d8"), (1, "94b2bb")),
        4,
    )
    p.panel(
        poly(145, 131, 245, 77, 245, 88, 146, 142),
        gradient(147, 131, 236, 86, "668493", "8aa9b5", "72919d"),
        3,
    )
    p.line(poly(13, 79, 141, 136, 146, 137, 151, 135, 243, 84), "d3e4e5", 1.45, 0.87)
    p.panel(
        rim, gradient(10, 70, 244, 90, (0, "e5efed"), (0.35, "eff9f3"), (0.7, "c9dcde"), (1, "aac7ce")), 7
    )
    p.line(bevel(rim, 7), "f4fbf5", 1.45, 0.88, True)
    inner = [(25, 72), (110, 32), (230, 80), (146, 125)]
    p.panel(inner, gradient(27, 71, 190, 60, "546e79", "6c8c99", "89a9b6"), 6)
    p.line(bevel(inner, 6), "52707c", 2.2, 1, True)
    p.panel(poly(25, 78, 108, 42, 229, 85, 149, 128), "526f7a", 5)
    bed = path(
        (29, 75), (77, 49), (94, 37, 108, 28, 126, 27), (146, 25, 171, 45, 187, 54), (221, 80), (145, 120)
    )
    p.fill(bed, gradient(70, 37, 173, 106, "aac1c1", "8ba6ac", "68848d"))
    mound = p.masked(
        poly(23, 72, 32, 52, 68, 31, 97, 12, 147, 8, 178, 25, 212, 53, 229, 79, 226, 83, 146, 126, 28, 75)
    )
    resin_rows(
        mound,
        [
            (107, 134, 28, 3, 17.4),
            (94, 151, 37, 5, 18.5),
            (80, 171, 46, 7, 17.4),
            (66, 186, 55, 9, 17.5),
            (51, 201, 65, 11, 17.8),
            (36, 211, 75, 13, 17.4),
            (52, 209, 85, 11, 18.2),
            (76, 190, 95, 9, 17.7),
            (99, 182, 105, 7, 17.7),
            (125, 162, 115, 3, 18.6),
            (144, 149, 124, 2, 16.0),
        ],
        975,
        False,
    )
    # Two planar returns on the front rim conceal the bottom of the pile.
    p.fill(
        poly(21, 69.8, 147, 123, 232, 77.3, 239, 82, 146, 132, 15, 73),
        gradient(28, 72, 229, 88, "f2faf6", "d9e9ea", "c2d9de"),
    )
    p.line(path((24, 71), (141, 122), (146, 124.8, 151, 121.8), (230, 78.5)), "678892", 1.9, 0.88)
    p.line(path((15, 73), (141, 130), (146, 132.5, 151, 130), (241, 81)), "f7fdfa", 1.85)
    p.line(poly(13, 71.5, 25, 66.1), "ffffff", 1.3, 0.74)
    p.line(poly(240, 79.5, 217, 70), "eff9f7", 1.45, 0.81)
    return finish(p, 4)


# ---------------------------------------------------------------------------
# Flat film. Overlapping leaves refract the previous face, never the UI.
# ---------------------------------------------------------------------------


def light_plane(p, bounds, top_left, top_right, front_left, power=1.0, narrow=False):
    """A broken reflection with a broad penumbra and a tapered companion."""
    x, y = top_left
    u, v = top_right
    j, k = front_left
    key = p.masked(bounds).basis((x, y), ((u - x) / 100, (v - y) / 100), ((j - x) / 100, (k - y) / 100))
    # The same skylight runs across the leaves at slightly different angles.
    s = 13 if narrow else 0
    key.fill(
        poly(-15, -3, 73 - s, -3, 40 - s, 105, -21, 105),
        gradient(6, -4, 51, 10, (0, "abd1d9"), (0.45, "ebf8fc"), (1, "ffffff")),
        0.48 * power,
    )
    key.fill(poly(72 - s, -4, 78 - s, -4, 40 - s, 103, 37 - s, 105), PAPER, 0.43 * power)
    key.fill(poly(84, 0, 114, 0, 100, 78, 66, 103), "84b0c0", 0.13 * power)
    key.fill(poly(-3, 0, 48, 0, 18, 6, 1, 16), PAPER, 0.66 * power)
    key.fill(poly(11, 98, 98, 84, 105, 105, 12, 105), "eefcfc", 0.18 * power)


def film_leaf(p, contour, corners, level, glass):
    a, b, c, d = corners
    sheet = p.layer()
    top = sheet.masked(contour)
    # Soft refractive bevel on the optical edge.
    sheet.fill(contour, glass)
    if level:
        old = p.im.getchannel("A")
        level_face = p.im.copy()
        # Local contact on the leaf below, visible outside the new contour.
        p.drop(sheet, contact=2.6, shift=(0.6, 2.8))
        # A second pass transmits underlying edges within the overlap. Use
        # the saved face, not the newly composited colour, for transmission.
        transmit = ImageChops.multiply(old, top.clip).point(
            lambda k: round(k * (0.34 if level == 2 else 0.28))
        )
        sheet.im.paste(level_face, (0, 0), transmit)
    light_plane(sheet, contour, a, b, d, [0.5, 0.68, 1.0][level], level == 1)
    sheet.line(contour, ["536f7e", "597f8c", "5b8799"][level], 2.45, 1, True)
    top.line(contour, "d2eef1", 2.15, 0.97, True)
    top.line([a, b], "fcffff", 3.9, 0.93)
    top.line([a, d], "ecffff", 3.2, 0.96)
    top.line([mix(a, d, 0.07), mix(a, d, 0.89)], "ffffff", 1.3, 0.98)
    if level < 2:
        top.line([d, c], "e6ffff", 3.1, 0.82)
        top.line([mix(d, c, 0.14), mix(d, c, 0.68)], "ffffff", 1.1, 0.77)
    p.drop(sheet)


def loose_film():
    p = Pen().frame(128, 128, 0, 0.918).frame(-128, -128)
    a = [(88, 74), (200, 119), (171, 182), (55, 137)]
    b = [(57, 94), (173, 86), (201, 152), (75, 166)]
    c = [(48, 116), (153, 66), (205, 115), (103, 169)]
    film_leaf(
        p,
        bevel(a, 2.5),
        a,
        0,
        gradient(116, 77, 150, 178, (0, "8aa7b2"), (0.28, "b3cdd0"), (0.76, "83aab4"), (1, "b9d9dd")),
    )
    film_leaf(
        p,
        bevel(b, 2.5),
        b,
        1,
        gradient(74, 84, 150, 180, (0, "c7dde1"), (0.21, "adcdd3"), (0.66, "80a6b1"), (1, "b5d9df")),
    )
    # A lifted corner. The far boundary disappears behind the reverse face.
    curl = path(
        (48, 116),
        (153, 66),
        (183, 95),
        (191, 102, 198, 102, 205, 96),
        (206, 107, 199, 118, 183, 127),
        (105, 168),
        (103, 169),
        (100, 166),
    )
    film_leaf(
        p,
        curl,
        c,
        2,
        gradient(
            62,
            99,
            174,
            132,
            (0, "c3dfe7"),
            (0.3, "b8d5dc"),
            (0.64, "d7eeef"),
            (0.84, "c4dfe5"),
            (1, "a1c7d1"),
        ),
    )
    q = p.masked(curl)
    q.fill(poly(50, 117, 150, 69, 126, 82, 61, 116, 81, 148), "fbffff", 0.7)
    q.fill(poly(57, 114, 80, 103, 77, 107, 83, 136, 80, 139), PAPER, 0.49)
    q.fill(poly(143, 77, 154, 69, 178, 93, 151, 73), PAPER, 0.73)
    q.fill(
        path((155, 140), (182, 121, 177, 102, 171, 89), (183, 94, 198, 119, 180, 129)),
        gradient(163, 110, 186, 119, "c0e0e7", "85acba", "749dac"),
        0.91,
    )
    q.fill(path((144, 147), (168, 136, 178, 124, 177, 108), (186, 127, 161, 142, 144, 147)), "6992a0", 0.52)
    flap = path(
        (157, 141),
        (172, 132, 181, 111, 175, 89),
        (191, 104, 200, 101, 205, 96),
        (206, 109, 197, 120, 183, 127),
    )
    q.fill(
        flap,
        gradient(
            175,
            95,
            193,
            114,
            (0, "9bbdca"),
            (0.27, "d2e9ef"),
            (0.57, "f8ffff"),
            (0.82, "d1e5ea"),
            (1, "96bfca"),
        ),
    )
    q.line(path((158, 140), (172, 131, 181, 109, 175, 89)), "5a8293", 1.65)
    q.line(path((164, 136), (176, 125, 181, 106, 177, 92)), PAPER, 1.3, 0.96)
    q.line(path((177, 91), (193, 105, 198, 101, 205, 96)), "f6ffff", 2.4, 0.93)
    q.line(path((104, 167.5), (181, 127), (196, 120, 200, 114, 204, 103)), PAPER, 2.4)
    q.line(poly(93, 157, 103, 167, 139, 148), "ffffff", 1.45)
    q.line(poly(83, 98.5, 131, 76), "ffffff", 1.45)
    return finish(p, 3.65)


def sheets():
    p = Pen().frame(128, 128, 0, 0.951).frame(-128, -128)
    # One continuous solid mass, with batches of thinner leaves articulated
    # at the two visible edges. Gaps between sheets never become black.
    A, B, C, D = (37, 91), (156, 51), (219, 108), (99, 154)
    top = [A, B, C, D]
    H = 47
    shell = bevel([A, B, C, (C[0], C[1] + H), (D[0], D[1] + H), (A[0], A[1] + H)], 2.2)
    p.fill(shell, "597582")
    surface = p
    p = p.masked(shell)

    def end(z):
        return [(x, y + z) for x, y in (A, D, C)]

    def face(i, x, y):
        return mix(end(y)[i], end(y)[i + 1], x)

    for side in (0, 1):
        lt, rt = end(0)[side : side + 2]
        ex, ey = rt[0] - lt[0], rt[1] - lt[1]
        slope = ey / ex
        dy = H / (1 + slope * slope)
        col = (
            [(0, "789aa7"), (0.2, "c3d9dc"), (0.7, "b1ced3"), (1, "7d9ca8")]
            if side == 0
            else [(0, "607e8d"), (0.15, "9bbac5"), (0.65, "83a8b6"), (1, "557785")]
        )
        p.fill(
            [lt, rt, face(side, 1, H), face(side, 0, H)], gradient(*lt, lt[0] - dy * slope, lt[1] + dy, *col)
        )
    # The slightly heavier contact bands are separated by hairline laminations.
    for ix, h in enumerate([46, 41, 37, 32, 27, 21, 16, 12, 7, 3]):
        amount = [0.74, 0.42, 0.48, 0.74, 0.54, 0.88, 0.45, 0.54, 0.76, 0.83][ix]
        jitter = [0, -0.4, 0.65, -0.15, -0.7, 0.5, 0.2, -0.55, 0, 0.4][ix]
        for side in (0, 1):
            left, mid, right = (face(side, t, h) for t in [0, 0.44, 1])
            mid = (mid[0], mid[1] + jitter)
            edge = path(left, (*mid, *right))
            p.line(edge, "5b7e8d" if not side else "3f6678", 1.55 if amount > 0.68 else 0.86, amount)
            p.line(
                offset(edge, 0, -1.44),
                "effcfa" if not side else "d8f2f3",
                1.7 if ix in (0, 3, 5, 8) else 1.04,
                amount * 0.95,
            )
            if side == 1 and ix in (0, 5, 7):
                p.line(offset(edge[:13], 0, -1.4), PAPER, 1.4, 0.61)
        # The visible edge stops just short of the corner radius.
        p.line([face(0, 0.945, h - 0.8), face(0, 1, h - 0.8), face(1, 0.035, h - 0.8)], "e9f7f7", 1.2, 0.68)
    # Reflected blue over the lamination; the left side faces the sky.
    p.fill([face(0, 0.02, 0), face(0, 0.22, 0), face(0, 0.44, H), face(0, 0.19, H)], "f4fffd", 0.27)
    p.fill([face(1, 0.05, 0), face(1, 0.4, 0), face(1, 0.26, H), face(1, 0.01, H)], "d9f4f4", 0.16)
    p.fill([face(1, 0.79, 0), face(1, 0.86, 0), face(1, 0.72, H), face(1, 0.67, H)], "d2e8ec", 0.14)
    p.line([D, (D[0], D[1] + H - 1)], "d4eaee", 1.7, 0.61)
    p.line([A, (A[0], A[1] + H - 2)], "d8edef", 1.35, 0.75)
    # Topmost pair of leaves, a small separation on the right catches light.
    p = surface
    p.panel(offset(top, 0, 3.1), "5b8493", 2)
    p.panel(offset(top, 0, 1.5), "deeff0", 2)
    p.line(offset([A, D, C], 0, 1.5), "effdf8", 2)
    p.panel(top, "7e9fac", 2)
    p.fill(poly(177, 123, 215, 98, 219, 108, 217, 111, 183, 123), "5b8490")
    plane = path(
        (36, 90), (155, 49), (202, 92), (209, 98, 216, 99, 220, 95), (219, 103, 212, 109, 203, 112), (99, 152)
    )
    p.fill(
        plane,
        gradient(
            52,
            72,
            170,
            146,
            (0, "b6d0d9"),
            (0.25, "d6e8e9"),
            (0.6, "e9f4f1"),
            (0.84, "c9dfe3"),
            (1, "8bb0bf"),
        ),
    )
    light_plane(p, plane, (36, 90), (155, 49), (99, 152), 1.28)
    q = p.masked(plane)
    q.fill(poly(56, 95, 117, 64, 148, 53, 80, 86, 81, 112), "ffffff", 0.24)
    q.fill(poly(108, 145, 149, 114, 207, 105, 127, 118), "f8ffff", 0.23)
    q.line(path((39, 91), (154, 51), (202, 94)), PAPER, 2.6, 0.92)
    q.line(path((38, 90), (99, 150), (193, 115)), PAPER, 2.8, 0.9)
    q.line(path((48, 97), (99, 146), (153, 128)), "a4c6cf", 1.25, 0.6)
    q.line(poly(41, 91, 103, 70), "ffffff", 1.35)
    q.fill(
        path((177, 121), (205, 111, 208, 103, 202, 92), (215, 103, 220, 95), (219, 105, 210, 111, 203, 113)),
        gradient(204, 97, 211, 111, "95b6c3", "ffffff", "b1d4df"),
    )
    q.line(path((177, 121), (199, 113, 208, 105, 203, 94)), "86a7b4", 1.14)
    q.line(path((126, 140), (203, 111), (217, 106, 220, 95)), PAPER, 1.66)
    return finish(p, 3.85)


# ---------------------------------------------------------------------------
# Wound film. Each roll is defined in a frame following its own axis. A
# translucent extension leaves the underside tangent and curls at the cut.
# ---------------------------------------------------------------------------


def tongue(p, length, a, b, long):
    X = a * (1.61 if long else 1.21)
    Y = b * (1.79 if long else 1.42)
    # A small lift on the leading corner and a gently bowed cut across the web.
    side = path(
        (-0.1 * a, 0.67 * b),
        (0.13 * a, 0.97 * b, 0.33 * X, Y - 2, 0.78 * X, Y + 4),
        (0.89 * X, Y + 4.3, 0.93 * X, Y + 2.1, X, Y + 1),
    )
    cut = path((X, Y + 1), (X + length * 0.30, Y - 4.6, X + length * 0.69, Y + 4, X + length - 2, Y - 1.5))
    far = path(
        (X + length - 2, Y - 1.5),
        (X + length + 1, Y - 2, X + length - 2.3, Y - 4),
        (length + X * 0.68, Y - 8, length + a * 0.64, b * 0.81, length + a * 0.49, b * 0.54),
    )
    contour = side + cut[1:] + far[1:]
    p.fill(
        contour,
        gradient(
            0,
            0.6 * b,
            0,
            Y + 2,
            (0, "396272"),
            (0.37, "618797"),
            (0.55, "82aab9"),
            (0.8, "c1dce0"),
            (0.97, "adcbd3"),
            (1, "88aab6"),
        ),
    )
    q = p.masked(contour)
    q.fill(
        poly(
            -5, b * 0.5, length + a, b * 0.5, length + a, b * 0.77, length + a * 0.16, b + 8, -0.1 * a, b + 12
        ),
        "3d606e",
        0.38,
    )
    q.fill(
        path(
            (0, b * 0.71),
            (length + 7, b * 0.55),
            (length + 22, b * 0.92),
            (length + 4, b + 7, length * 0.45, b + 5, 0, b + 12),
        ),
        "375a68",
        0.36,
    )
    q.fill(
        path(
            (a * 0.56, b * 0.84),
            (length * 0.47, b * 0.73),
            (X + length * 0.65, Y + 1),
            (X + 21, Y),
            (X * 0.84, Y - 1, X * 0.62, b + 0.36 * (Y - b), 0.56 * a, 0.84 * b),
        ),
        gradient(50, b - 3, 50, Y, "63909e", "bed9df", "d7e8eb"),
        0.64,
    )
    q.fill(
        poly(length * 0.82, b - 0.5, length * 0.95, b, X + length * 0.99, Y + 6, X + length * 0.62, Y + 7),
        "e7f5f4",
        0.33,
    )
    q.fill(
        poly(length * 0.54, b, length * 0.62, b, X + length * 0.59, Y + 4, X + length * 0.54, Y + 4),
        "effcfa",
        0.38,
    )
    q.line(side, "e4f5f6", 3.3, 0.87)
    q.line(offset(side, 3, -1.4), "91b6c4", 1.65, 0.82)
    q.line(far, "f0ffff", 2.8, 0.88)
    q.line(cut, "50798b", 2.15, 0.88)
    q.line(offset(cut, 0, -1.8), "f7fffe", 1.95, 0.96)
    q.line(offset(cut, 1, -4.4), "86a8b5", 0.96, 0.89)
    # The small reverse shows the denser colour where the film doubles back.
    turn = path(
        (X * 0.4, b * 1.10),
        (X * 0.71, Y - 2, X * 0.95, Y, X + length * 0.25, Y - 1.85),
        (X + 0.4, Y + 2),
        (0.47 * X, Y + 6, 0.36 * X, b * 1.12),
    )
    q.fill(turn, gradient(0.52 * X, b, 0.49 * X, Y + 4, "7296a5", "e7f8f7", "9cbcc5"))
    q.line(
        path((0.42 * X, b * 1.15), (0.70 * X, Y - 1, X * 0.97, Y, X + length * 0.2, Y - 1.8)), PAPER, 1.5, 0.9
    )


def cylinder(p, length, a, b):
    body = [(0, -b)] + arc(length, 0, a, b, -90, 90) + [(0, b)]
    p.fill(
        body,
        gradient(
            0,
            -b,
            0,
            b,
            (0, "acc8d3"),
            (0.044, "c8dfe4"),
            (0.168, "eaf5f4"),
            (0.295, "f4faf6"),
            (0.435, "daebec"),
            (0.62, "aecdd6"),
            (0.795, "83a8b6"),
            (0.91, "7699a7"),
            (0.966, "87abb8"),
            (1, "668899"),
        ),
    )
    q = p.masked(body)
    # Longitudinal glazing. The broad roll-off does the modelling, while
    # two low contrast, tapered planes suggest specular reflection in film.
    q.fill(
        poly(-2, -b * 0.71, length + a, -b * 0.67, length + a, -b * 0.27, -2, -b * 0.20),
        gradient(0, -b * 0.71, 0, -b * 0.22, "f5ffff", "ffffff", "e9f5f6"),
        0.28,
    )
    q.fill(
        path(
            (a * 0.74, -b * 0.69),
            (length * 0.84, -b * 0.69, length + a * 0.56, -b * 0.63),
            (length * 0.71, -b * 0.6, a * 0.82, -b * 0.58),
        ),
        "fbffff",
        0.52,
    )
    q.fill(
        poly(a, -b * 0.30, length + a * 0.79, -b * 0.34, length + a * 0.8, -b * 0.29, a, -b * 0.23),
        "ffffff",
        0.34,
    )
    q.fill(
        poly(0, b * 0.10, length + a * 1.03, b * 0.06, length + a, b * 0.71, 0, b * 0.74),
        gradient(0, b * 0.1, 0, b * 0.72, "99bfc9", "8fb4c3", "527786"),
        0.19,
    )
    q.fill(
        path(
            (0, b * 0.66), (length * 0.8, b * 0.69, length + 0.7 * a, b * 0.63), (length + 0.26 * a, b, 0, b)
        ),
        "4b7a90",
        0.18,
    )
    q.fill(
        path(
            (0.85 * a, b * 0.72),
            (length * 0.72, b * 0.71, length + a * 0.70, b * 0.67),
            (length + 0.45 * a, b * 0.8, 0.69 * a, b * 0.825),
        ),
        gradient(0, b * 0.70, 0, b * 0.825, "b8d9de", "bfdbe1", "84acb7"),
        0.26,
    )
    # Back edge glints are confined to the last laps of film.
    q.line(arc(length, 0, a - 1.6, b - 1.15, -86, 79), "d7eeef", 2.25, 0.65)
    q.line(arc(length - 1.6, 0, a - 2.0, b - 2.1, -80, 65), "779eac", 0.92, 0.55)
    q.line(arc(length, 0, a - 2.7, b - 1.0, -53, -19), "faffff", 1.22, 0.83)
    q.line(path((1, -b + 0.8), (length * 0.35, -b + 0.45, length, -b + 1)), PAPER, 1.4, 0.84)
    q.line(path((a * 0.15, b - 1), (length * 0.5, b - 1.3, length, b - 1)), "496f7f", 1.9, 0.74)
    q.line(path((a * 0.35, b - 3.2), (length * 0.68, b - 3.7, length, b - 2.6)), "bed8e0", 1.25, 0.59)
    # Gentle occlusion at the near cut, several very fine exposed lap edges.
    for step, shade, w in [(4, "648a9c", 1.25), (2.1, "edf8fa", 1.5), (0.35, "557f90", 2.1)]:
        q.line(arc(step, 0, a, b, -89, 90), shade, w, 0.75)


def roll_face(p, a, b, small):
    ellipse = arc(0, 0, a, b)
    p.fill(
        ellipse,
        gradient(
            -a * 0.8,
            -b * 0.84,
            a * 0.8,
            b * 0.76,
            (0, "f2f9f1"),
            (0.21, "d2e6e8"),
            (0.49, "e5f1ed"),
            (0.72, "bdd6db"),
            (1, "9ebfc9"),
        ),
    )
    q = p.masked(ellipse)
    # Unequally spaced pairs of windings. Varying contrast and partial
    # reflections keep the end face from reading as a target.
    laps = (
        [0.951, 0.89, 0.81, 0.78, 0.695, 0.616, 0.59, 0.516]
        if small
        else [0.963, 0.919, 0.875, 0.815, 0.797, 0.74, 0.68, 0.65, 0.573, 0.513, 0.488, 0.429, 0.369]
    )
    major = [1, 3, 5, 7] if small else [1, 3, 6, 8, 10, 12]
    for i, r in enumerate(laps):
        w = 1.25 if i in major else 0.78
        k = 0.72 if i in major else 0.39
        q.line(
            arc(0, 0, a * r, b * r), gradient(-a, -b * 0.25, a, b * 0.58, "749aa7", "94b2ba", "658d9d"), w, k
        )
        q.line(arc(0, 0, a * r - 0.8, b * r - 1.1, 12, 321), "fafffa", w * 0.94, k)
    # Sector highlights cut across the accumulated layers.
    for start, stop, strength in [(181, 236, 0.34), (240, 251, 0.28), (15, 56, 0.24), (108, 142, 0.20)]:
        q.fill([(0, 0)] + arc(0, 0, a + 1, b + 1, start, stop), PAPER, strength)
    q.fill([(0, 0)] + arc(0, 0, a, b, -39, -14), "95b8c4", 0.16)
    q.line(arc(0, 0, a - 1, b - 1), "f2fff9", 2.45, 0.9)
    q.line(arc(0, 0, a - 2.0, b - 2.0, -161, -64), "ffffff", 1.45, 0.98)
    q.line(arc(0, 0, a - 0.55, b - 0.55, -81, 91), "628797", 1.55, 0.96)
    q.line(arc(0, 0, a - 1.9, b - 2, 0, 82), "f0fffb", 1.35, 0.94)
    q.line(arc(0, 0, a - 4.2, b - 4.1, 96, 160), "fafffc", 1.45, 0.86)

    # A neutral warm fibre core. The shadow is a blue-grey occlusion, with a
    # reflected arc inset into the bore. The central aperture stays opaque.
    f = 0.455 if small else 0.32
    rx, ry = a * f, b * f
    q.line(arc(0, 0, rx + 1.4, ry + 1.65), "f7fffc", 1.6, 0.83)
    q.fill(arc(0, 0, rx + 1, ry + 1), gradient(-rx, -ry, rx, ry, "7897a0", "567787", "99b1b8"))
    q.fill(
        arc(0, 0, rx, ry),
        gradient(
            -rx * 0.8,
            -ry * 0.8,
            rx * 0.6,
            ry * 0.9,
            (0, "efe9da"),
            (0.28, "d0c7b6"),
            (0.64, "b4a791"),
            (1, "ecddc4"),
        ),
    )
    q.line(arc(0, 0, rx - 0.6, ry - 0.67, 27, 230), "faf8e8", 1.4, 0.8)
    ix, iy = rx - 4.35, ry - 5.05
    bore = arc(0, 0, ix, iy)
    q.fill(
        bore,
        gradient(
            -ix * 0.15,
            -iy,
            ix * 0.5,
            iy,
            (0, "344f5b"),
            (0.36, "3a515c"),
            (0.63, "5c6c70"),
            (0.81, "867f73"),
            (1, "b0a089"),
        ),
    )
    inner = p.masked(bore)
    inner.fill(
        arc(ix * 0.87, -iy * 0.15, ix * 0.99, iy * 0.92),
        gradient(2, -iy * 0.72, ix * 0.68, iy * 0.85, "223e4e", "344f5c", "49626b"),
    )
    inner.line(arc(ix * 0.9, -iy * 0.15, ix, iy * 0.91, 65, 150), "b3ac98", 1.3, 0.63)
    inner.line(bore, "384d53", 1.8, 0.74, True)
    q.line(arc(0, 0, ix + 0.9, iy + 0.84, 167, 302), "f2e6cc", 1.25, 0.92)


def roll(small):
    p = Pen()
    if small:
        root = p.frame(48, 156, -30, 0.947)
        length, a, b = 142, 31, 46
    else:
        root = p.frame(63, 125, -10, 0.96)
        length, a, b = 109, 52, 75
    tongue(root, length, a, b, small)
    cylinder(root, length, a, b)
    roll_face(root, a, b, small)
    return finish(p, 3.85 if small else 4.0)


PNG_OPTIONS = {"compress_level": 9}
RENDERERS = {
    "PlasticGranule_a": lambda: bag_group("a"),
    "PlasticGranule_b": lambda: bag_group("b"),
    "PlasticGranule_c": lambda: bag_group("c"),
    "PlasticGranule_d": tote,
    "PlasticSheet_a": loose_film,
    "PlasticSheet_b": sheets,
    "PlasticSheet_c": lambda: roll(True),
    "PlasticSheet_d": lambda: roll(False),
}
