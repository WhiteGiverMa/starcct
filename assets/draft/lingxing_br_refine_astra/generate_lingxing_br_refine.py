"""Lingxing BR • experimental repaint of the local generator, never an installer.

    python -B generate_lingxing_br_refine.py --verify
    python -B generate_lingxing_br_refine.py --textures-only

Geometry is in the original 512 px canvas. Only the proof sheets need other
artwork or fonts. All output names are fixed and relative to this script.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
SPRITE = "final/LingxingBR_Refined.png"
METRICS = "texture_metrics.json"
COMPARE = "LingxingBR_Before_vs_After.png"
LINEUP = "LingxingBR_Family_DMS_Lineup.png"
VERIFICATION = "determinism_report.json"
BEFORE = "Textures/Things/Item/Equipment/WeaponRanged/LingxingBR.png"
SISTER = "assets/draft/lingyue_astra/final/Lingyue_Astra_Standard.png"
DMS = "ref/DMS-Core/1.7/Textures/Things/Weapons/"
OUT_SIZE, K = 512, 8
Y0, Y1 = 144, 368
OUTLINE, LIP = 4.25, 1.375
cv2.setNumThreads(1)


def output(name):
    """A fixed allowlist, no arbitrary output CLI and no redirected targets."""
    if name not in (SPRITE, METRICS, COMPARE, LINEUP, VERIFICATION):
        raise ValueError(name)
    dst = HERE / name
    if dst.resolve() != dst or dst.is_symlink() or (dst.exists() and dst.stat().st_nlink != 1):
        raise OSError(f"Refusing redirected output: {dst}")
    dst.parent.mkdir(exist_ok=True)
    return dst


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_json(name, obj):
    output(name).write_bytes((json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode())


def save(name, im):
    path = output(name)
    im.save(path, format="PNG", compress_level=9)
    with Image.open(path) as disk:
        if disk.mode != im.mode or disk.size != im.size or disk.tobytes() != im.tobytes():
            raise ValueError(f"Lossy readback: {name}")
        return disk.copy()


# Keep the source curves and component outlines. Flat fills use one 8x coverage
# pass. Half-sample origin avoids shifting the art when an edge is on a pixel.
def _S(pts) -> np.ndarray:
    xy = np.asarray(pts, dtype=np.float64).reshape(-1, 2) - (0, Y0)
    return np.round((xy * K - .5) * 16).astype(np.int32)


def bezier_quad(p0, p1, p2, steps: int = 16):
    t = np.linspace(0.0, 1.0, steps + 1)[:, None]
    p0, p1, p2 = np.array(p0), np.array(p1), np.array(p2)
    pts = (1.0 - t) ** 2 * p0 + 2.0 * (1.0 - t) * t * p1 + t**2 * p2
    return [tuple(p) for p in pts]


def rounded_poly(vertices, radii, steps: int = 10):
    n = len(vertices)
    if isinstance(radii, (int, float)):
        radii = [float(radii)] * n
    pts = []
    for i in range(n):
        p_prev = np.array(vertices[(i - 1) % n], dtype=np.float64)
        p_curr = np.array(vertices[i], dtype=np.float64)
        p_next = np.array(vertices[(i + 1) % n], dtype=np.float64)
        r = radii[i]
        v1 = p_prev - p_curr
        v2 = p_next - p_curr
        l1 = np.linalg.norm(v1)
        l2 = np.linalg.norm(v2)
        if r <= 0.05 or l1 < 1e-4 or l2 < 1e-4:
            pts.append(tuple(p_curr))
            continue
        u1 = v1 / l1
        u2 = v2 / l2
        cos_a = np.clip(np.dot(u1, u2), -0.9999, 0.9999)
        half_ang = 0.5 * np.arccos(cos_a)
        tan_half = np.tan(half_ang)
        if tan_half < 1e-4:
            pts.append(tuple(p_curr))
            continue
        d = min(r / tan_half, 0.46 * min(l1, l2))
        t1 = p_curr + u1 * d
        t2 = p_curr + u2 * d
        pts.extend(bezier_quad(t1, p_curr, t2, steps=steps))
    return pts


def rrect_pts(x0: float, y0: float, x1: float, y1: float, r: float, steps: int = 8):
    return rounded_poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], r, steps=steps)


def circle_pts(cx: float, cy: float, r: float, steps: int = 48):
    angs = np.linspace(0.0, 2.0 * math.pi, steps, endpoint=False)
    return [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in angs]


def tone(value):
    """A small cool bias for the charcoal. Bronze, taupe and ink are explicit."""
    if not isinstance(value, int):
        return value
    # Open up the polymer midtones while keeping the slot floors deep.
    lift = max(0, min(8, (value-30)//3, (115-value)//5))
    v = value + lift
    return (v-2, v, v+4)


def bevel(x, y, u, v, c):
    return [(x+c, y), (u-c, y), (u, y+c), (u, v-c),
            (u-c, v), (x+c, v), (x, v-c), (x, y+c)]


class Draft:
    """The last part is a clipping path. Its paint cannot alter the silhouette."""
    def __init__(self):
        size = ((Y1 - Y0) * K, OUT_SIZE * K)
        self.solid = np.zeros(size, np.uint8)
        self.holes = np.zeros_like(self.solid)
        self.fine = np.zeros_like(self.solid)
        self.rgb = np.zeros((*size, 3), np.uint8)
        self.layer = np.empty_like(self.rgb)
        self.clip = np.zeros_like(self.solid)
        self.roi = None

    def flush(self):
        if self.roi:
            roi = self.roi
            cv2.copyTo(self.layer[roi], self.clip[roi], self.rgb[roi])
            self.clip[roi] = 0
            self.roi = None

    def part(self, pts, color, *, fine=False):
        self.flush()
        path = _S(pts)
        x, y, w, h = cv2.boundingRect(path // 16)
        self.roi = np.s_[y-2:y+h+2, x-2:x+w+2]
        for mask in (self.clip, self.fine if fine else self.solid):
            cv2.fillPoly(mask, [path], 1, shift=4)
        cv2.fillPoly(self.layer, [path], tone(color), shift=4)

    def window(self, pts):
        cv2.fillPoly(self.holes, [_S(pts)], 1, shift=4)

    def fill(self, pts, color):
        cv2.fillPoly(self.layer, [_S(pts)], tone(color), shift=4)

    def p(self, color, *xy):
        self.fill(xy, color)

    def r(self, color, x, y, u, v, c=0):
        self.fill(bevel(x, y, u, v, c) if c else [(x,y),(u,y),(u,v),(x,v)], color)

    def l(self, color, width, *xy):
        cv2.polylines(self.layer, [_S(xy)], False, tone(color), round(K*width), shift=4)

    def dot(self, color, x, y, radius):
        self.fill(circle_pts(x, y, radius), color)


def nose(d):
    p, r, l = d.p, d.r, d.l
    barrel_pts = rrect_pts(430.0, 247.0, 460.0, 259.8, 0.8)
    gas_flute = rrect_pts(437.5, 249.8, 447.5, 256.8, 2.0)
    collar_pts = rrect_pts(456.2, 246.0, 460.4, 260.8, 0.7)
    gas_block_pts = rrect_pts(431.5, 240.0, 442.2, 247.6, 0.8)
    reg_pin_pts = rrect_pts(441.6, 241.2, 446.6, 246.4, 0.7)
    d.part(barrel_pts, 69)
    r(97, 430,247, 460,250.5)
    r(49, 430,255, 460,260)
    r(36, 430,258.3, 460,260)
    d.fill(gas_flute, 38)
    r(49, 439,251.6, 446.5,256.3, 1.3)
    l(90, .8, 439,257, 446,257, 448,255)
    d.part(collar_pts, 52)
    r(86, 457,246, 460,251)
    r(37, 456,257.4, 461,261)
    d.part(gas_block_pts, 49)
    p(82, 431,240, 443,240, 441,242.5, 431,242.5)
    r(35, 431,246, 443,248)
    d.part(reg_pin_pts, 93)
    r(133, 442,241, 447,243.3)
    r(63, 442,245.4, 447,247)

    # The original two dark recesses are painted, never alpha holes.
    brake_rear_pts = rrect_pts(460.0, 246.2, 468.8, 260.6, 0.7)
    brake_body_pts = rounded_poly(
        [(468.4, 245.2), (484.2, 245.2), (486.1, 246.6), (486.1, 260.2), (484.2, 261.6), (468.4, 261.6)],
        [0.6, 0.8, 0.8, 0.8, 0.8, 0.6],
    )
    d.part(brake_rear_pts, 106)
    r(142, 460,246, 469,250)
    r(79, 460,256, 469,261)
    for x in (462, 465):
        r(67, x,246, x+1.2,261)
    d.part(brake_body_pts, 128)
    p(157, 468,245, 486,245, 484,248, 470,248)
    p(90, 468,262, 486,262, 484,259, 470,259)
    p(104, 484,248, 486.3,246, 486.3,261, 484,259)
    r(67, 468.4,245, 469.6,262)
    for x, u in ((470.9,476), (478.4,483.1)):
        r(158, x,248.3, u+.6,259.3, 1)
        r(35, x,248, u,258.3, 1)
        p(53, x,256.5, u,255.4, u,258.3, x,258.3)


def magazine(d):
    p, r, l = d.p, d.r, d.l
    mag_body_pts = [
        (124.2, 270.0),
        (172.5, 270.0),
        (171.2, 340.5),
        (122.4, 340.5),
    ]
    mag_base_pts = rounded_poly(
        [(120.8, 338.8), (172.8, 338.8), (172.5, 345.0), (121.0, 345.0)],
        1.2,
    )
    paddle_pts = rounded_poly([(116.5, 275.5), (122.8, 275.5), (121.5, 285.8), (117.0, 284.8)], 0.8)
    d.part(mag_body_pts, 72)
    p(47, 122,270, 174,270, 174,277, 126,278, 126,337, 121,341)
    p(51, 169,274, 173,273, 172,340, 167,340)
    p(53, 123,333, 127,335, 165,335, 172,332, 172,341, 121,341)
    # Equal divisions run parallel to the original gently leaning edges.
    for i, (y, v) in enumerate(((280,294.4), (298.1,312.5), (316.2,331.5))):
        x = 128.8 - .42*i
        p(91, x-1,v-1, x+23,v-1, x+21,v+1.25, x+1,v+1.25)
        r(36, x-.5,y, x+23,v, 1.7)
        p(54, x+.9,y+2, x+23,y+2, x+22.6,v-1, x+21.6,v,
          x+1.3,v, x+.4,v-1)
    p(38, 160,280, 167,280, 165.9,332, 159,332, 154.9,328, 155.8,284)
    p(57, 161,282, 167,282, 165.9,332, 160,332, 156.4,328, 157.3,285.4)
    l(89, 1, 155.8,328.8, 159.4,332.5, 165.2,332.5)
    d.part(mag_base_pts, 40)
    r(67, 121,339.4, 173,341.3)
    d.part(paddle_pts, 53)
    p(78, 116,276, 120,276, 119,284, 117,284)


def stock(d):
    p, r, l = d.p, d.r, d.l
    stock_pts = rounded_poly(
        [
            (36.2, 233.5),
            (185.5, 233.5),
            (185.5, 271.2),
            (173.5, 275.8),
            (81.5, 275.8),
            (64.5, 298.5),
            (36.2, 298.5),
        ],
        [0.5, 0.5, 1.0, 1.5, 2.0, 2.2, 0.8],
    )
    toe_rail_pts = rrect_pts(41.5, 297.8, 63.5, 301.8, 0.9)
    stock_slot = rrect_pts(87.5, 260.4, 121.5, 265.0, 1.2)
    buttpad_pts = rounded_poly(
        [(28.2, 233.2), (37.2, 233.2), (37.2, 298.8), (29.2, 298.8), (26.0, 286.0), (26.0, 246.0)],
        [1.4, 0.6, 0.6, 1.6, 2.0, 2.0],
    )
    cheek_skirt_pts = rounded_poly(
        [
            (69.5, 224.8),
            (169.5, 224.8),
            (174.2, 236.2),
            (178.8, 244.2),
            (165.5, 266.8),
            (127.5, 266.8),
            (116.2, 241.2),
            (78.2, 238.2),
        ],
        [1.8, 2.6, 1.4, 2.0, 2.2, 2.2, 1.8, 1.8],
    )
    cheek_pad_pts = rounded_poly(
        [(71.2, 225.2), (168.2, 225.2), (171.8, 235.0), (79.5, 235.0)],
        [1.5, 2.2, 1.2, 1.5],
    )
    d.part(stock_pts, 76)
    # Broad quiet side with a raked facet, swept panel break and inset slot.
    p(87, 36,233, 185,233, 185,245, 79,245, 73,250, 36,250)
    p(62, 36,266, 65,266, 82,257, 111,257, 126,266, 186,266, 186,299, 36,299)
    p(47, 60,298.5, 80,273, 109,273, 118,267, 174,267, 185,264,
      185,277, 84,277, 65,300)
    l(41, 1.25, 47,267, 63,267, 82,257.2, 117,257.2, 128,267, 174,267)
    l(87, .8, 63,268.3, 82.4,258.6, 116,258.6)
    d.fill(stock_slot, 33)
    p(47, 90,262, 120,262, 121,265, 88,265)
    l(92, .9, 88.5,265.4, 120.5,265.4)
    p(56, 70,233, 150,233, 169,268, 126,268, 113,244.5, 76,241)
    r(61, 37,233, 45,299)
    r(42, 44.5,233, 46.5,299)
    r(87, 46.7,234, 47.8,266)
    d.part(toe_rail_pts, 43)
    r(64, 41,298, 64,299.6)

    d.part(buttpad_pts, 48)
    p(63, 27,233, 38,233, 38,247, 26,247)
    p(39, 26,277, 37,272, 37,299, 27,299)
    r(33, 35,232, 38,300)
    for y in (241, 253, 265, 277, 289):
        p(32, 26,y-1, 32.7,y-1, 31.5,y+1.4, 26,y+1.4)
        l(64, .7, 28,y+1.6, 31.2,y+1.6)

    # The saddle retains its sloped silhouette and single trapezoidal well.
    d.part(cheek_skirt_pts, 57)
    p(74, 71,225, 174,225, 179,245, 169,254, 121,254, 114,241, 76,238)
    d.fill(cheek_pad_pts, 89)
    p(108, 71,225, 168,225, 170,228, 80,228, 84,235, 76,235)
    p(75, 163,228, 169,228, 172,235, 160,235)
    p(49, 77,234.8, 173,234.8, 173,237.5, 119,237.5, 126,252, 122,252,
      116,241, 78,238)
    l(94, 1, 123,238.6, 170.8,238.6)
    p(36, 122,239, 171.8,239, 171.8,243, 163.2,257.5, 130.2,257.5)
    p(54, 125,242, 171,242, 162.7,257.4, 131.9,257.4)
    p(83, 130,257.3, 163,257.3, 171.6,242.5, 171.6,246.5,
      163.7,259, 131.2,259)
    p(43, 125,263.5, 162,263.5, 174,248, 178,248, 166,268, 127,268)
    for x in (137, 142, 147, 152, 157):
        p(41, x,260.3, x+2.4,260.3, x+.5,263.4, x-1.9,263.4)


def grips(d):
    p, r, l = d.p, d.r, d.l
    tguard_outer = rounded_poly(
        [(226.5, 266.5), (279.0, 266.5), (271.5, 294.2), (234.5, 295.2), (227.5, 286.5)],
        [1.0, 1.2, 2.8, 2.8, 2.0],
    )
    tguard_hole = rounded_poly(
        [(235.0, 270.8), (270.5, 270.8), (265.2, 289.2), (237.5, 289.8)],
        [2.0, 2.0, 2.4, 2.4],
    )
    pgrip_pts = rounded_poly(
        [
            (196.5, 266.5),
            (232.0, 266.5),
            (234.8, 285.5),
            (230.0, 293.0),
            (222.2, 335.8),
            (192.8, 332.2),
            (202.2, 283.5),
        ],
        [1.2, 1.2, 2.4, 2.0, 1.8, 1.8, 3.5],
    )
    vfg_clamp = rrect_pts(301.0, 266.8, 337.5, 273.0, 1.4)
    vfg_body = rounded_poly(
        [(305.5, 272.2), (332.5, 272.2), (333.2, 306.8), (306.2, 306.8)],
        [1.0, 1.0, 2.6, 2.6],
    )
    d.part(tguard_outer, 55)
    p(75, 268,270, 277,270, 270,289, 266,293, 244,293, 238,290, 264,288)
    p(42, 272,270, 279,270, 272,295, 233,296, 234,293, 266,292, 269,289)
    d.window(tguard_hole)
    d.part(pgrip_pts, 70)
    p(48, 196,267, 234,267, 236,285, 230,294, 222,337, 192,334, 194,327,
      217,330, 225.6,290, 228,286, 227,276, 204,276, 201,280)
    p(83, 201,283, 209,277, 224,277, 227,285, 223,291, 204,287)
    p(47, 205,290, 208,288.5, 223.8,292, 217,327.5, 199,325)
    p(57, 206.4,292.2, 222.9,296, 217.4,327, 200.6,325)
    p(48, 206,293, 213,294, 207.2,326, 200.6,325)
    l(87, 1, 199,325.3, 217.2,327.8, 219,325.8)
    p(62, 194,328, 217,331.2, 221,335, 193,332)

    d.part(vfg_clamp, 45)
    p(79, 302,269, 337,269, 334,271.7, 305,271.7)
    d.part(vfg_body, 69)
    p(49, 305,272, 333,272, 333,307, 306,307, 306,303, 329,303,
      328,276, 305,276)
    p(87, 305,277, 309,277, 309.7,302, 306,304)
    r(39, 310.4,277.5, 327.6,301.2, 2.4)
    p(54, 312,280, 327.5,280, 327.6,299, 325,301.2, 312,301.2)
    for y in (284.3, 289.7, 295.1):
        p(42, 312,y, 324.9,y, 323.5,y+1.9, 312,y+1.9)
    l(85, .9, 312,301.7, 325,301.7, 327.4,299.3)


def lower(d):
    p, r, l = d.p, d.r, d.l
    lower_pts = rounded_poly(
        [
            (173.5, 247.2),
            (432.5, 247.2),
            (432.5, 268.2),
            (281.0, 268.2),
            (276.0, 270.5),
            (194.0, 270.5),
            (185.5, 266.5),
            (173.5, 266.5),
        ],
        [0.8, 1.0, 1.4, 1.0, 1.2, 1.5, 1.2, 0.8],
    )
    sling_outer = rrect_pts(369.5, 253.0, 392.5, 265.8, 5.2)
    sling_inner = rrect_pts(372.6, 255.8, 389.4, 262.8, 3.0)
    swivel_boss = rrect_pts(376.0, 250.4, 386.0, 256.8, 1.4)
    collar_back = rrect_pts(173.5, 233.5, 185.5, 247.5, 0.6)
    d.part(lower_pts, 73)
    p(86, 174,247, 433,247, 431,251, 283,251, 278,253,
      203,253, 199,251, 174,251)
    p(55, 173,257, 180,257, 191,264.5, 270,264.5, 279,261,
      433,261, 433,271, 173,271)
    p(40, 174,264, 184,264, 194,268, 276,268, 281,265,
      432,265, 432,271, 173,271)
    # Keep the two long existing insets. The long planes break only at their ends.
    p(46, 197,250, 271.8,250, 276,253.3, 272,262.5, 205,262.5, 201,260)
    p(59, 200.6,252.1, 270.8,252.1, 274.5,254.8, 272,262.5,
      205.3,262.5, 202.4,260)
    p(52, 253,252.1, 271,252.1, 274.5,254.8, 272,262.5, 246,262.5)
    l(86, 1, 205.8,263, 271.6,263, 274.2,260.1)
    for x, u in ((205,217), (220,226)):
        r(77, x,253.5, u,255.2, .4)
    p(86, 176,251, 187,251, 192,256, 181,256)
    l(40, 1.8, 281,247, 281,262, 276,267)
    l(84, .8, 282.7,249, 282.7,262)
    r(37, 286.5,251, 360,261.2, 2)
    r(58, 288.1,253, 358.8,261, 1.6)
    l(89, 1, 288.5,261.7, 358.2,261.7)
    for x in (290, 352.5):
        r(42, x,253.3, x+4.6,259.5, 1)
        r(88, x+.8,254.2, x+3.8,258.3, .6)
    p(97, 283,263, 365,263, 362,264.4, 282,264.4)
    r(90, 398,252, 425.5,259.4, 1.6)
    r(33, 397.8,251.7, 425.6,258.4, 1.7)
    p(47, 400,254.5, 424,254.5, 422,258.4, 400,258.4)
    p(43, 429,248, 433,248, 433,268, 422,268, 429,261)

    # Steel loop on a dark backing. Its center shows the panel behind it.
    r(38, 368.3,252, 393.8,267.2, 4.7)
    d.fill(sling_outer, 120)
    p(158, 369.6,257, 373.3,253, 388.7,253, 392.5,257,
      392.5,260, 389.6,259, 387,256, 375,256, 369.6,260)
    d.fill(sling_inner, 42)
    r(64, 374.1,258, 388.6,262.6, 1.8)
    l(149, 1.15, 372.4,262.4, 374.4,264, 388,264, 389.6,262.4)
    d.fill(swivel_boss, 35)
    r(72, 377.3,251.1, 384.7,255.5, .7)
    r(91, 377.3,251.1, 384.7,252.4)

    d.part(collar_back, 58)
    r(87, 174,234, 184,238)
    p(71, 174,238, 182,238, 182,244, 178,247, 174,247)


def bridge(d):
    p, r, l = d.p, d.r, d.l
    top, lit, body = (155,144,134), (132,121,111), (112,103,96)
    shade, dark, deep = (92,85,80), (73,68,64), (52,48,46)
    upper_pts = rounded_poly(
        [
            (184.5, 228.0),
            (192.0, 228.0),
            (194.2, 223.0),
            (442.5, 223.0),
            (434.2, 232.2),
            (434.2, 247.6),
            (184.5, 247.6),
        ],
        [1.0, 0.6, 0.8, 0.8, 1.0, 0.8, 0.8],
    )
    rail_spine = rrect_pts(193.5, 221.4, 439.5, 224.0, 0.5)
    carry_hole_pts = rounded_poly(
        [
            (283.5, 226.0),
            (376.5, 226.0),
            (379.5, 229.5),
            (375.5, 240.0),
            (286.5, 240.0),
            (282.5, 229.5),
        ],
        [1.4, 1.4, 1.4, 1.8, 1.8, 1.4],
    )
    d.part(upper_pts, body)
    p(lit, 184,228, 192,228, 194,223, 443,223, 435,231, 384,231,
      380,236, 274,236, 271,233, 220,233, 215,230, 184,230)
    p(shade, 184,229, 196,229, 200,233, 200,241, 184,244)
    p(shade, 185,240.5, 268,240.5, 276,235.5, 381,235.5, 386,241,
      430,241, 434.5,236.5, 435,248, 184,248)
    p(dark, 184,245.5, 261,245.5, 266,243.5, 278,243.5,
      281.5,246, 372,246, 377,243.5, 436,243.5, 436,248, 184,248)
    l((140,128,118), .9, 200,240.7, 266.5,240.7, 272.8,236.3)
    # A single inner chamfer follows the original transparent hexagon.
    p(dark, 281,224, 379,224, 382.5,229, 378,239.5, 375,242,
      286.5,242, 279.6,230.3)
    p(top, 283,236.5, 376,236.5, 380.5,231, 376.7,240.4,
      374.5,241.7, 287,241.7)
    p((124,114,105), 287,242, 375,242, 371,244.1, 291,244.1)
    p((133,122,113), 280,230, 287,241.5, 281,246, 276,246, 282.5,241.2)
    l(dark, 1.2, 282.4,238, 276,245)
    p(body, 378.4,237.5, 385,243.7, 382,246, 376.4,241.4)
    d.window(carry_hole_pts)

    # Track, lip, folded corner and tiny two-color index in the original position.
    r((149,137,126), 223.2,226.5, 276.6,233.5, 1.6)
    r((55,51,49), 223.2,226.1, 276.6,232.6, 1.6)
    r(62, 235,227.7, 275,232.2, .6)
    r(84, 225,227.4, 235.8,232, .7)
    r(108, 226,227.6, 235.2,229.1)
    r(43, 266.3,227.8, 268.6,231.6, .6)
    p((208,61,48), 208.5,231.9, 212.6,231.9, 210.3,238.2, 206.3,238.2)
    r((231,226,214), 212.8,235, 216,238.2, .25)
    # Three separated painted vents below the original long upper groove.
    p(top, 384,231, 427.5,231, 425.5,232.8, 382.7,232.8)
    p(dark, 385.7,227.2, 429,227.2, 425,231.7, 382.7,231.7)
    p(shade, 386,228.7, 427.3,228.7, 425,231.7, 384,231.7)
    for x, u in ((384.2,395.6), (399,412.5), (415.9,427)):
        r((141,129,118), x,235, u,240.5, 1.2)
        r((46,43,42), x,234.4, u,239.5, 1)
        p(deep, x+1.2,236.6, u-1,236.6, u-2.8,239.4, x+1,239.4)
    p(dark, 433.7,228.1, 440,223, 443,223, 435,233, 433,245, 430.5,245, 431,232)
    r(top, 194.5,224, 438,225)
    d.part(rail_spine, dark)
    r(body, 193,222.4, 440,223.6)
    for x in np.linspace(195, 432.5, 25):
        d.part(rrect_pts(x,219, x+5.6,223,.4), lit)
        r(top, x,219, x+5.6,220.6)
        p(shade, x+4.1,220.6, x+5.6,219.6, x+5.6,223, x+4.1,223)


def optic(d):
    p, r, l = d.p, d.r, d.l
    mount_rail_clamp = rrect_pts(199.5, 213.4, 257.5, 219.8, 1.0)
    cantilever_pts = rounded_poly(
        [
            (236.0, 214.0),
            (242.5, 200.5),
            (306.5, 200.5),
            (306.5, 212.0),
            (262.0, 215.8),
            (236.0, 215.8),
        ],
        1.2,
    )
    scope_bridge_hole = rrect_pts(256.8, 201.4, 291.8, 210.4, 1.3)
    lpvo_pts = [
        (186.5, 177.0),
        (235.5, 177.0),
        (243.0, 179.2),
        (325.5, 179.2),
        (325.5, 201.2),
        (243.0, 201.2),
        (235.5, 203.4),
        (186.5, 203.4),
    ]
    mag_ring_pts = rrect_pts(199.0, 176.4, 227.0, 204.0, 1.1)
    turret_pts = rrect_pts(265.8, 167.2, 282.5, 179.8, 1.5)
    scale_band = rrect_pts(267.0, 174.8, 281.3, 178.5, 0.4)
    saddle_pts = rrect_pts(264.0, 178.5, 284.2, 202.0, 2.0)
    # A recessed support, articulated feet and a light edge on the underside.
    d.part(mount_rail_clamp, 41)
    p(81, 199,213, 256,213, 254,215.8, 202,215.8)
    r(57, 203,215.8, 235,217.6)
    for x in (206, 228):
        r(33, x,215.8, x+2.6,219)
    d.part(cantilever_pts, 54)
    p(36, 236,213, 242,200, 256,201, 256,205, 248,205, 242,213)
    p(79, 236,214, 241,204, 245,204, 240,213, 255,213, 255,214)
    p(37, 245,212.7, 249,207.3, 254.8,207.3, 254.8,212.7)
    p(36, 259,214, 293,212.6, 293,205, 307,205, 307,213, 258,216)
    p(67, 293,211.4, 297,206.8, 305.7,206.8, 305.7,211.4)
    l(94, 1, 259.6,211.8, 288.5,211.8)
    d.window(scope_bridge_hole)

    # Four discrete oxide values follow the taper, with the brightest face short.
    rim, sun, lit = (173,132,102), (156,112,86), (133,91,70)
    mid, low, dark = (108,73,57), (86,60,49), (63,45,38)
    d.part(lpvo_pts, mid)
    p(lit, 186,177, 237,177, 243,179, 326,179, 326,189, 243,189,
      236,187.5, 186,187.5)
    p(sun, 186,177, 235.5,177, 243,179.2, 326,179.2, 326,182.8,
      243,182.8, 235.5,180.7, 186,180.7)
    p(low, 186,196.5, 235,196.5, 243,195, 326,195, 326,202, 242,202, 235,204, 186,204)
    p(dark, 186,201.2, 235,201.2, 243,199.4, 326,199.4, 326,202, 235,204, 186,204)
    for x, y, v in ((195,177,203.4), (321,179.2,201.2)):
        r(rim, x,y, x+1.7,190)
        r(lit, x,190, x+1.7,v-2)
        r(low, x+1.7,y, x+3.4,v)
    r(dark, 227,177, 229.3,203.4)
    p(low, 235.2,196.5, 242.6,193.3, 242.6,197, 235.2,199.9)
    p(mid, 235.2,181, 242.6,183, 242.6,189, 235.2,187.5)
    d.fill(saddle_pts, mid)
    p(lit, 264,179, 284,179, 284,185, 264,185)
    p(low, 264,195, 284,195, 284,202, 264,202)
    r(dark, 263.2,179, 264.6,201)
    r(dark, 283.7,179, 285.1,201)
    d.dot(dark, 274.1,190.2,8.6)
    d.dot((183,183,180), 274.1,190.2,6.9)
    d.dot((73,50,41), 274.1,190.2,4.95)
    d.dot(mid, 274.1,190.2,3.45)
    l(rim, 1.35, 272.5,191.7, 275.7,188.7)

    d.part(mag_ring_pts, 53)
    r(81, 199,176, 227,181)
    r(68, 199,181, 227,189)
    r(39, 199,197, 227,204.5)
    r(32, 199,176, 200.6,204)
    r(36, 224.7,176, 227,204)
    for y in (181.8, 187, 192.2, 197.4):
        r(32, 202,y, 216,y+2.6, .55)
        l(72 if y < 190 else 55, .7, 202.8,y+2.7, 215,y+2.7)
    r(61, 218,181, 223.7,195)

    # Matched straps, paired recesses aligned with the existing cap silhouettes.
    for x in (242.5, 292.8):
        d.part(rrect_pts(x,175.8, x+13,204.6, 1.1), 64)
        r(95, x,176, x+13,179.3)
        r(80, x,179.3, x+13,187.5)
        p(52, x,194, x+13,194, x+13,204.7, x,204.7)
        r(33, x,197.6, x+13,199.6)
        r(67, x,200.2, x+13,202.1)
        for k in (3.2, 9.8):
            r(35, x+k-2.1,181.3, x+k+2.1,186.3, 1.2)
            l(95, .8, x+k-1.2,186.7, x+k+1.2,186.7)
        for a in (x+1, x+8.2):
            d.part(rrect_pts(a,173.4, a+3.8,176.5, .6), 47)
            r(78, a,173.4, a+3.8,174.8)

    d.part(turret_pts, low)
    r(lit, 265,167, 283,169.5)
    r(mid, 268.4,169.5, 279.8,174.5)
    for a in (269.5, 272.5, 275.5, 278.5):
        r(dark, a-.55,170.3, a+.55,173.5)
    d.fill(scale_band, (172,171,168))
    for a in (269.5, 272.5, 275.5, 278.5):
        r(42, a-.5,174.9, a+.5,178.5)


def trigger(d):
    trig_pts = (
        [(248.5, 270.0), (253.2, 270.0)]
        + bezier_quad((253.2, 270.0), (250.8, 276.5), (253.4, 282.2), steps=10)[1:]
        + [(250.0, 282.8)]
        + bezier_quad((250.0, 282.8), (246.5, 276.8), (248.5, 270.0), steps=10)[1:]
    )
    d.part(trig_pts, 80, fine=True)
    d.p(106, 249,271, 253,271, 251.4,278, 253.4,282.2, 251.5,282.2, 249,277)
    d.r(50, 247,270, 254,272.6)


def distance(mask):
    return cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)


def coverage(d, paint):
    # One distance field from the union, with narrower lips in the three
    # negative spaces. Taper both open slots out to the normal exterior weight.
    dist = distance(~paint) / K
    radius = np.full(dist.shape, OUTLINE, np.float32)
    radius[d.holes != 0] = LIP

    def slot(x0, x1, y0, y1, stops, widths, straight_rail=False):
        roi = np.s_[(y0-Y0)*K:(y1-Y0)*K, x0*K:x1*K]
        x = np.arange(x0*K, x1*K) / K
        profile = np.interp(x, stops, widths)
        if straight_rail:
            # Keep the bottom of the bronze tube level as the support narrows.
            t = np.clip((np.arange(y0*K, y1*K) / K - 205.5) / 4, 0, 1)
            profile = OUTLINE + t[:, None] * (profile - OUTLINE)
            # Follow the rail envelope, so no accidental islands between teeth.
            height = 219 - np.arange(y0*K, y1*K, dtype=np.float32)[:, None] / K
            np.minimum(dist[roi], height, out=dist[roi])
        radius[roi] = np.where(d.holes[roi], LIP, profile)

    slot(178,243, 202,216, [178,186,197,236,242], [OUTLINE,3.8,2.2,2.2,OUTLINE])
    slot(257,336, 203,219, [257,268,300,306,312,324,335],
         [OUTLINE,1.9,1.65,1.7,2.2,OUTLINE,OUTLINE], straight_rail=True)
    # The supersample grid supplies antialiasing exactly once.
    alpha = (dist <= radius).astype(np.uint8) * 255
    return cv2.resize(alpha,
                      (OUT_SIZE, Y1-Y0), interpolation=cv2.INTER_AREA)


def build_lingxing_br():
    d = Draft()
    for draw in (nose, magazine, stock, grips, lower, bridge, optic, trigger):
        draw(d)
    d.flush()
    paint = ((d.solid != 0) & (d.holes == 0)) | (d.fine != 0)
    d.rgb[~paint] = 0
    rgb = cv2.resize(d.rgb, (OUT_SIZE, Y1-Y0), interpolation=cv2.INTER_AREA)
    alpha = coverage(d, paint)
    rgb[alpha < 255] = 0
    # Restrict pure black to the boundary. Shaded concave junctions are charcoal.
    join = ((alpha == 255) & (rgb.max(2) < 26) &
            ((distance(alpha > 0) > 4) | (distance(alpha == 255) > 3.875)))
    rgb[join] = (30,32,35)
    result = np.zeros((OUT_SIZE, OUT_SIZE, 4), np.uint8)
    result[Y0:Y1, :, :3] = rgb
    result[Y0:Y1, :, 3] = alpha
    return Image.fromarray(result)


# All measurements and proofs use the reopened PNG, never the vector masks.
SCALES = (144, 96, 64)
SEEDS = {"sight": (274,206), "bridge": (328,233), "guard": (243,278)}
CLEAR = {
    "sight": (259,203,290,209), "bridge": (288,229,373,237),
    "guard_left": (240,274,246,285), "guard_right": (256,274,263,286),
    "under_tip": (245,286,256,288), "open_left": (200,207,232,211),
    "open_right": (291,216,305,217),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def thumb(im, size):
    return im.resize((size, size), Image.Resampling.LANCZOS)


def topology(a, threshold, conn):
    mask = a >= threshold
    n, _ = cv2.connectedComponents(mask.astype(np.uint8), connectivity=conn)
    m, ids, stats, _ = cv2.connectedComponentsWithStats(
        (~mask).astype(np.uint8), connectivity=conn)
    scale = len(a)
    where = f"{scale} px / alpha >= {threshold} / {conn}-connected"
    require((n-1, m-2) == (1, 3), f"{where}: unexpected number of regions {n-1}, {m-2}")

    def at(x, y):
        return int(ids[y*scale//OUT_SIZE, x*scale//OUT_SIZE])

    # Count a window only at its intended location. Check both sides of the tip.
    keys = {name: at(*xy) for name, xy in SEEDS.items()}
    outer = at(0,0)
    require(len({0, outer, *keys.values()}) == 5 and at(261,278) == keys["guard"],
            f"{where}: blocked window or split guard")
    if scale == OUT_SIZE:
        require(at(219,208) == at(297,216) == outer, f"{where}: enclosed mount slit")
    windows = {name: dict(bbox_xywh=stats[k,:4].tolist(), pixels=int(stats[k,4]))
               for name, k in keys.items()}
    return dict(foreground=n-1, enclosed=m-2, windows=windows)


def ink_stats(im):
    a = np.asarray(im)
    rgb, alpha = a[:,:,:3], a[:,:,3]
    value = rgb.max(2)
    aa = (alpha > 0) & (alpha < 255)
    opaque = alpha == 255
    black = opaque & (value == 0)
    # Four-neighbor ink path to an actual clear pixel, plus two independent
    # Euclidean depth caps. A black stripe connected to the border still fails.
    _, label = cv2.connectedComponents((value == 0).astype(np.uint8), connectivity=4)
    isolated = black & ~np.isin(label, np.unique(label[alpha == 0]))
    to_clear, to_aa = distance(alpha > 0), distance(opaque)
    deep = (to_clear > 4) | (to_aa > 3.875)
    luma = rgb[opaque & (value > 15)] @ [.2126, .7152, .0722]
    yy, xx = np.indices(alpha.shape)
    return dict(
        bbox_ltrb_exclusive=list(im.getbbox()),
        centroid_xy=[round(float(np.average(v, weights=alpha)), 4) for v in (xx, yy)],
        fully_opaque=int(opaque.sum()), semi_px=int(aa.sum()),
        trans_rgb_nonzero=int(np.count_nonzero(value[alpha == 0])),
        semi_nonblack=int(np.count_nonzero(value[aa])),
        opaque_black_px=int(black.sum()),
        isolated_pure_black_px=int(isolated.sum()),
        black_beyond_4px_from_clear=int((black & (to_clear > 4)).sum()),
        deep_black_interior_px=int((black & deep).sum()),
        interior_pure_black=int(((black & deep) | isolated).sum()),
        max_black_depth_px=round(float(to_aa[black].max()), 5),
        max_black_to_clear_px=round(float(to_clear[black].max()), 5),
        luma_p10_p50_p90=np.round(np.percentile(luma, [10,50,90]), 4).tolist())


def inspect_texture(im):
    require(im.mode == "RGBA" and im.size == (OUT_SIZE,OUT_SIZE), "Expected 512x512 RGBA")
    info = ink_stats(im)
    for key in ("trans_rgb_nonzero", "semi_nonblack", "interior_pure_black"):
        require(info[key] == 0, f"{key} = {info[key]}")
    x, y, u, v = im.getbbox()
    require((x,y,u,v) == (21,162,491,350), "Framing changed")
    a = np.asarray(im)[:,:,3]
    for name, box in CLEAR.items():
        require(not np.asarray(im.crop(box)).any(), f"Dirty window core: {name}")
    full = {f"alpha_ge_{t}_conn_{c}": topology(a,t,c) for t in (1,128,255) for c in (4,8)}
    reduced = {str(n): {f"conn_{c}": topology(np.asarray(thumb(im,n))[:,:,3],128,c)
                        for c in (4,8)} for n in SCALES}
    return dict(file=SPRITE, sha256=sha((HERE/SPRITE).read_bytes()),
                rgba_sha256=sha(im.tobytes()), alpha_sha256=sha(a.tobytes()),
                size=list(im.size), mode=im.mode, visible_size=[u-x,v-y],
                margins_lrtb=[x,OUT_SIZE-u,y,OUT_SIZE-v],
                supersampling=K, exterior_radius_px=OUTLINE, window_radius_px=LIP,
                depth_test="4-connected ink path to alpha=0, d(alpha=0)<=4, d(alpha<255)<=3.875",
                luma_sample="Rec.709 on sRGB bytes where alpha=255 and max(RGB)>15",
                **info, topology=full, verified_all_zero_ltrb_exclusive=CLEAR,
                thumbnail_filter="Pillow RGBA Lanczos, full canvas, alpha >= 128",
                thumbnail_topology=reduced)


DMS_TITLES = {
    "Marksman": "精确射手步枪", "Assault": "单兵步枪", "Battle": "战斗步枪",
    "SemiAuto": "半自动步枪", "AntiMaterial": "反器材步枪",
}


def reference_images(repo):
    with (repo/"ref/manifest.csv").open("r", encoding="utf-8-sig", newline="") as f:
        known = {row["refPath"]:row["sha256"].lower() for row in csv.DictReader(f)}
    paths = {"before": BEFORE, "sister": SISTER}
    paths.update({k: f"{DMS}DMS_{k}Rifle.png" for k in DMS_TITLES})
    images, record = {}, {}
    for key, rel in paths.items():
        path = repo / rel
        digest = sha(path.read_bytes())
        if key in DMS_TITLES:
            require(digest == known[rel.removeprefix("ref/")], f"Reference hash mismatch: {rel}")
        with Image.open(path) as source:
            require(source.size == (512,512), f"Not native 512 px: {rel}")
            images[key] = source.convert("RGBA")
        record[key] = dict(file=rel, sha256=digest, bbox_ltrb_exclusive=images[key].getbbox(),
                           checked_against_manifest=key in DMS_TITLES)
    return images, record


def comparison_stats(before, after, sister):
    a, b = [np.asarray(im)[:,:,3] for im in (before, after)]
    require(before.getbbox() == after.getbbox(), "Different framing")
    mask_iou = {str(t): round(float(((a>=t) & (b>=t)).sum() /
                                    ((a>=t) | (b>=t)).sum()), 7) for t in (1,128,255)}
    return dict(before=ink_stats(before), sister=ink_stats(sister),
                before_vs_refined_alpha_iou=mask_iou,
                weighted_alpha_iou=round(float(np.minimum(a,b).sum()/np.maximum(a,b).sum()), 7))


# Proof sheets use only the final PNGs. Every placement is checked again on disk.
PAPER, FIELD, LIGHT = "#f3f1eb", "#dfe2e0", "#d6dade"
INK, MUTED, RED, RULE = "#22292a", "#596460", "#a83e2d", "#b8beb9"
M, GAP = 44, 24
FONTS = {"cn": "msyh.ttc", "bold": "msyhbd.ttc", "mono": "consola.ttf",
         "code": "consolab.ttf"}


@lru_cache(None)
def font(face, size):
    folder = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    return ImageFont.truetype(str(folder/FONTS[face]), size)


def soil(w, h):
    """A low-contrast stippled *proof background*, reused byte for byte."""
    z = np.zeros((h,w), np.int16)
    for cell, amp in ((37,7), (13,5), (4,3), (2,2)):
        y, x = np.indices((h//cell+2,w//cell+2), dtype=np.int64)
        hsh = (x*73856093 ^ y*19349663 ^ (x+3)*(y+7)*83492791 ^ cell*4231)
        v = ((hsh ^ (hsh >> 11)) % (2*amp+1) - amp).astype(np.int16)
        z += cv2.resize(v, (w,h), interpolation=cv2.INTER_LINEAR)
    return Image.fromarray((z[:,:,None] + (112,93,71)).astype(np.uint8))


class Proof:
    def __init__(self, col, height, number, title, sub):
        self.w, self.h = M*2 + col*2 + GAP, height
        self.xs = (M, M+col+GAP)
        self.im = Image.new("RGB", (self.w, height), PAPER)
        self.d = ImageDraw.Draw(self.im)
        self.tiles = {}
        # The two-color print mark echoes the small painted index on the bridge.
        self.d.polygon([(M,76),(M+14,33),(M+31,33),(M+17,76)], fill=RED)
        self.d.rectangle((M+32,62,M+45,75), fill=INK)
        self.text(M+65,52,title,36,"bold")
        self.text(M+65,93,sub,16,"code",MUTED)
        self.text(self.w-M,52,f"{number:02d}  /  02",24,"code",INK,"rm")
        self.text(self.w-M,93,"AYAME ICCT     /     LINGXING BR",16,"code",MUTED,"rm")
        self.rule(121, INK, 2)

    def text(self, x, y, msg, size=18, face="cn", color=INK, anchor="lm"):
        self.d.text((x,y), msg, font=font(face,size), anchor=anchor, fill=color)

    def rule(self, y, color=RULE, width=1):
        self.d.line((M,y,self.w-M-1,y),fill=color,width=width)

    def place(self, key, art, x, y):
        box = (x,y,x+art.width,y+art.height)
        require(0 <= x and 0 <= y and box[2] <= self.w and box[3] <= self.h, key)
        bg = self.im.crop(box).convert("RGBA")
        expected = Image.alpha_composite(bg, art).convert("RGB")
        self.tiles[key] = box, sha(expected.tobytes())
        self.im.paste(art, (x,y), art)

    def finish(self, file, note):
        self.rule(self.h-68,INK,2)
        self.text(M,self.h-34,note,17,"cn",MUTED)
        self.text(self.w-M,self.h-34,"512 × 512    /    RGBA",17,"code",INK,"rm")
        readback = save(file,self.im)
        boxes = {}
        for name,(box,digest) in self.tiles.items():
            require(sha(readback.crop(box).tobytes()) == digest, f"Changed proof tile: {name}")
            boxes[name] = box
        return dict(size=self.im.size, verified_pixels_ltrb_exclusive=boxes)


DETAILS = (
    ("棕铜瞄具与悬臂镜座", (154,156,362,228)),
    ("提把长窗与红白微标", (178,212,386,269)),
    ("护木三槽、枪带环与短制退器", (286,211,494,277)),
    ("贴腮、防滑垫与三格直弹匣", (10,212,218,356)),
    ("扳机护圈、主握把与前握把", (159,242,367,347)),
)


def comparison(before, after):
    col, panel = 832, 266
    height = 812 + sum(58 + (v-y)*4 for _,(_,y,_,v) in DETAILS) + 94
    s = Proof(col,height,1,"凌星 BR    原版与细化版","BEFORE  /  AFTER      ·      NATIVE SIZE     +     THUMBNAILS     +     4× DETAILS")
    art = (before,after)
    labels = ("BEFORE","AFTER")
    colors = (MUTED,RED)
    for j,x in enumerate(s.xs):
        s.text(x,153,labels[j],23,"code",colors[j])
        s.text(x+98,152,("现行原版","细化版")[j],21,"bold",INK)
        s.text(x+col,153,Path((BEFORE,SPRITE)[j]).name,17,"mono",MUTED,"rm")
    for row, bg in enumerate((Image.new("RGB",(col,panel),LIGHT), soil(col,panel))):
        y = 182 + row*(panel+14)
        fg = (MUTED,"#fff4db")[row]
        for j,x in enumerate(s.xs):
            s.im.paste(bg,(x,y))
            s.text(x+20,y+23,("浅色界面","模拟泥地")[row],16,"bold",fg)
            s.text(x+526,y+24,"1 : 1",17,"code",fg,"rm")
            s.d.line((x+545,y+19,x+545,y+panel-20), fill=("#acb4b5","#99856e")[row])
            # Keep all 512 columns. Remove only unused transparent rows.
            s.place(f"{labels[j]}_{row}_native",art[j].crop((0,152,512,360)), x+17,y+43)
            for n,cy in zip(SCALES,(56,141,215)):
                reduced = thumb(art[j],n)
                _,t,_,b = reduced.getbbox()
                s.text(x+574,y+cy,f"{n:3d} px",17,"code",fg)
                s.place(f"{labels[j]}_{row}_{n}",reduced.crop((0,t,n,b)),
                        x+732-n//2,y+cy+t-n//2)

    s.rule(762, INK, 2)
    s.text(M,795,"局部对照",25,"bold")
    s.text(M+126,796,"4×",27,"code",RED)
    s.text(s.w-M,795,"两版取景相同，按最近邻放大。右侧标注原图像素范围。",17,"cn",MUTED,"rm")
    y = 812
    for i,(title,box) in enumerate(DETAILS,1):
        left,top,right,bottom = box
        h = (bottom-top)*4
        s.text(M,y+31,f"{i:02d}",18,"code",RED)
        s.text(M+39,y+30,title,19,"bold")
        s.text(M+col-2,y+31,"BEFORE",17,"code",MUTED,"rm")
        s.text(s.xs[1],y+31,"AFTER",17,"code",RED)
        s.text(s.w-M,y+31,f"X  {left:03d}–{right-1:03d}      Y  {top:03d}–{bottom-1:03d}",
               16,"mono",MUTED,"rm")
        y += 58
        for j,x in enumerate(s.xs):
            crop = art[j].crop(box)
            zoom = crop.resize((crop.width*4,h), Image.Resampling.NEAREST)
            s.im.paste(FIELD,(x,y,x+col,y+h))
            s.place(f"{labels[j]}_4x_{i}",zoom,x+(col-zoom.width)//2,y)
        y += h
    result = s.finish(COMPARE,"缩略图按完整画布缩放。浅色界面和泥地均为离线校样背景。")
    result["details_ltrb_exclusive"] = dict(DETAILS)
    return result


def lineup(images):
    col, row = 578, 260
    s = Proof(col,1272,2,"凌星、凌月与 DMS 步枪","FAMILY     /     DMS CORE 1.7      ·      1 : 1    NATIVE PIXELS")
    items = [
        ("before", "凌星 BR  ·  现行原版", Path(BEFORE).name),
        ("after", "凌星 BR  ·  细化版", Path(SPRITE).name),
        ("sister", "凌月  ·  凌云双色", Path(SISTER).name),
        *((key,title,f"DMS_{key}Rifle.png") for key,title in DMS_TITLES.items()),
    ]
    for i,(key,title,file) in enumerate(items):
        r,c = divmod(i,2)
        x,y = s.xs[c], 139+r*row
        s.text(x,y+17,f"{i+1:02d}",17,"code",RED)
        s.text(x+37,y+16,title,20,"bold",RED if key=="after" else INK)
        s.text(x+col,y+17,file,15,"mono",MUTED,"rm")
        s.im.paste(FIELD,(x,y+43,x+col,y+250))
        im = images[key]
        _,t,_,b = im.getbbox()
        # No per-model scaling, horizontal shifts, or changes of contrast.
        s.place(file,im.crop((0,t,512,b)),x+(col-512)//2,y+146-(b-t)//2)
    return s.finish(LINEUP,"原图均保留横向 512 像素，仅裁去上下透明空白。DMS 原图归 AOBA 等作者所有，仅供本地对照。")


def verify(repo, references, stats, sheets):
    """Two complete clean builds and two stand-alone clean builds, all local."""
    files = (SPRITE, METRICS, COMPARE, LINEUP)
    original = {name: (HERE/name).read_bytes() for name in files}
    digests = {name: sha(data) for name,data in original.items()}
    runs = []
    for mode, seed in (("full",11), ("full",37), ("textures-only",83), ("textures-only",109)):
        with tempfile.TemporaryDirectory(dir=HERE, prefix=".check-") as temp:
            stage = Path(temp).resolve()
            require(stage.parent == HERE and stage == Path(temp), "Invalid scratch path")
            entry = stage / Path(__file__).name
            shutil.copyfile(__file__,entry)
            require(list(stage.iterdir()) == [entry], "Verification must start from the script alone")
            args = (["--textures-only"] if mode == "textures-only" else ["--repo",str(repo)])
            env = dict(os.environ, PYTHONHASHSEED=str(seed), TEMP=temp, TMP=temp)
            subprocess.run([sys.executable, "-B", entry.name, *args], check=True,
                           cwd=stage, env=env, stdout=subprocess.PIPE)
            names = files[:2] if mode == "textures-only" else files
            emitted = {p.relative_to(stage).as_posix() for p in stage.rglob("*")
                       if p.is_file() and p != entry}
            require(emitted == set(names), f"Unexpected output set: {emitted}")
            actual = {}
            for name in names:
                data = (stage/name).read_bytes()
                actual[name] = sha(data)
                require(data == original[name] and actual[name] == digests[name],
                        f"{mode} {seed}: byte mismatch in {name}")
            runs.append(dict(mode=mode, pythonhashseed=seed, sha256=actual, byte_identical=True))
    return dict(all_match=True, independent_full_runs=2, independent_textures_only_runs=2,
                clean_start="fresh subdirectory of the draft containing only the script",
                environment=dict(python=sys.version.split()[0], numpy=np.__version__,
                                 pillow=Image.__version__, opencv=cv2.__version__),
                script_sha256=sha(Path(__file__).read_bytes()), sha256=digests,
                runs=runs, reference_files=references, comparison=stats, sheet_readback=sheets)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--textures-only", action="store_true",
                       help="Build just final/LingxingBR_Refined.png and texture_metrics.json")
    modes.add_argument("--verify", action="store_true",
                       help="Rebuild in four independent clean directories and compare bytes")
    parser.add_argument("--repo", type=Path, help="Read-only reference root for the two proofs")
    args = parser.parse_args()
    after = save(SPRITE, build_lingxing_br())
    metrics = inspect_texture(after)
    write_json(METRICS,metrics)
    print(SPRITE,metrics["sha256"])
    if args.textures_only:
        return
    repo = args.repo.resolve() if args.repo else HERE.parents[2]
    images, records = reference_images(repo)
    images["after"] = after
    sheets = {COMPARE: comparison(images["before"],after), LINEUP: lineup(images)}
    if args.verify:
        stats = comparison_stats(images["before"], after, images["sister"])
        write_json(VERIFICATION, verify(repo,records,stats,sheets))
        print("Readback and four isolated builds passed.")


if __name__ == "__main__":
    main()
