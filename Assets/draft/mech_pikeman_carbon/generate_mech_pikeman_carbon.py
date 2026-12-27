"""Industrial DMS-Style Mech_Pikeman Sprite Generator v3 Final (RimWorld 1.7 / 512x512 RGBA).

Generates 4 liveries x 3 RimWorld Graphic_Multi orientations (_south, _north, _east) = 12 formal PNGs:
  1. BlackIron     (黑铁涂装)       - Wide-DR DMS tactical charcoal gunmetal + flush slate ERA racks
  2. GreenCamo     (军绿迷彩涂装)   - Facet-lit splinter woodland block camo + deep forest olive ERA
  3. DesertCamo    (沙漠迷彩)       - Facet-lit arid desert splinter camo + coyote-tan ERA
  4. RedWhiteMecha (红白相间机甲风) - Ceramic titanium-white casemate + crimson ERA, two-tone fenders & emerald visor

v3 Final Polish after Round-3 Pixel-Level Visual QA:
  - _east silhouette & suspension refinement:
    * Far-side (north) crawler pods grounded lower & angled outward (+/- splay trapezoid) so they read as
      diagonal 3D outrigger crawler feet rather than vertical roof ears.
    * Front-glacis ERA rack aligned flush with the 33-deg sloped pike-nose cheek (eliminating seam overlap).
    * Sculpted inverted-trapezoid armored belly arch + diagonal swing-arms + 3-roadwheel + idler/sprocket
      heavy bogie running gear for unmistakable walker-crawler readability at 154px / 96px / 64px.
  - Weld-seam layering order cleaned so bolted-on RedWhiteMecha chevron shoulder plates sit cleanly above
    casemate weld lines, and white/crimson mass balanced symmetrically across _south / _north / _east.
  - Stronger DMS major sub-assembly boundary weight (2.7px deep charcoal #1E2124, zero pure-black interior
    dead lines) paired with crisp hard-cut 3-step planar bevels.
  - Verified cross-process & isolated zero-reference determinism (--textures-only).
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
import PIL
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import distance_transform_edt, label

cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)

ROOT = Path(__file__).resolve().parent
REF_ROOT = Path(r"G:\dev\starcct\Ref")

OUT_SIZE = 512
K = 6
SS = OUT_SIZE * K  # 3072x3072 supersampled canvas

OUTER_OUTLINE_PX = 6.4
CONCAVE_GAP_PROTECT_PX = 12.5

LIVERIES = [
    ("BlackIron", "黑铁涂装", "DMS TACTICAL BLACK-IRON"),
    ("GreenCamo", "军绿迷彩涂装", "WOODLAND SPLINTER CAMO"),
    ("DesertCamo", "沙漠迷彩", "ARID DESERT SPLINTER CAMO"),
    ("RedWhiteMecha", "红白相间机甲风", "HEAVY MECHA RED-WHITE"),
]

ORIENTATIONS = ["south", "north", "east"]
STANCES = ["braced", "moving"]


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


PALETTES: dict[str, dict] = {
    "BlackIron": {
        "hull_hi": hex_rgb("#7F858A"),
        "hull_main": hex_rgb("#61676C"),
        "hull_low": hex_rgb("#464B50"),
        "sec_hi": hex_rgb("#5E6368"),
        "sec_main": hex_rgb("#474C50"),
        "sec_low": hex_rgb("#34383C"),
        "era_hi": hex_rgb("#6A7076"),
        "era_main": hex_rgb("#404549"),
        "era_low": hex_rgb("#2E3236"),
        "fender_tip": hex_rgb("#3B3F43"),
        "stencil": hex_rgb("#D89B3C"),
        "track_hi": hex_rgb("#464A4E"),
        "track_main": hex_rgb("#303337"),
        "track_low": hex_rgb("#232629"),
        "metal_hi": hex_rgb("#93999E"),
        "metal_main": hex_rgb("#6E7479"),
        "metal_low": hex_rgb("#4D5257"),
        "major_sep": hex_rgb("#1E2124"),
        "seam": hex_rgb("#262A2E"),
        "recess": hex_rgb("#1C1F22"),
        "visor_deep": hex_rgb("#102B46"),
        "visor_main": hex_rgb("#1D8CE6"),
        "visor_hi": hex_rgb("#8CE0FF"),
        "tail_light": hex_rgb("#DC443A"),
        "camo": None,
    },
    "GreenCamo": {
        "hull_hi": hex_rgb("#95A073"),
        "hull_main": hex_rgb("#78835A"),
        "hull_low": hex_rgb("#5B6443"),
        "sec_hi": hex_rgb("#6A7553"),
        "sec_main": hex_rgb("#535D40"),
        "sec_low": hex_rgb("#3E4630"),
        "era_hi": hex_rgb("#74815A"),
        "era_main": hex_rgb("#4A5439"),
        "era_low": hex_rgb("#373F2A"),
        "fender_tip": hex_rgb("#485237"),
        "stencil": hex_rgb("#D6C99E"),
        "track_hi": hex_rgb("#474B47"),
        "track_main": hex_rgb("#313532"),
        "track_low": hex_rgb("#242725"),
        "metal_hi": hex_rgb("#878D84"),
        "metal_main": hex_rgb("#666C64"),
        "metal_low": hex_rgb("#494E47"),
        "major_sep": hex_rgb("#1E231B"),
        "seam": hex_rgb("#2A3123"),
        "recess": hex_rgb("#1D211A"),
        "visor_deep": hex_rgb("#102D48"),
        "visor_main": hex_rgb("#1F8EE8"),
        "visor_hi": hex_rgb("#8CE0FF"),
        "tail_light": hex_rgb("#DC443A"),
        "camo": {
            "dark": (hex_rgb("#5E6C48"), hex_rgb("#495538"), hex_rgb("#374029")),
            "light": (hex_rgb("#B8B286"), hex_rgb("#9E986E"), hex_rgb("#7E7956")),
        },
    },
    "DesertCamo": {
        "hull_hi": hex_rgb("#ECE0CA"),
        "hull_main": hex_rgb("#D5C5AA"),
        "hull_low": hex_rgb("#B5A387"),
        "sec_hi": hex_rgb("#C9AF8B"),
        "sec_main": hex_rgb("#B09571"),
        "sec_low": hex_rgb("#8F7656"),
        "era_hi": hex_rgb("#D6B489"),
        "era_main": hex_rgb("#A6845C"),
        "era_low": hex_rgb("#856643"),
        "fender_tip": hex_rgb("#9B7A54"),
        "stencil": hex_rgb("#4E3F30"),
        "track_hi": hex_rgb("#504D49"),
        "track_main": hex_rgb("#383633"),
        "track_low": hex_rgb("#282624"),
        "metal_hi": hex_rgb("#989289"),
        "metal_main": hex_rgb("#757068"),
        "metal_low": hex_rgb("#54504A"),
        "major_sep": hex_rgb("#2B231B"),
        "seam": hex_rgb("#4B3C2D"),
        "recess": hex_rgb("#241F1A"),
        "visor_deep": hex_rgb("#112F4E"),
        "visor_main": hex_rgb("#1984DF"),
        "visor_hi": hex_rgb("#86DCFF"),
        "tail_light": hex_rgb("#DC443A"),
        "camo": {
            "dark": (hex_rgb("#A8835C"), hex_rgb("#8F6D49"), hex_rgb("#725437")),
            "light": (hex_rgb("#F5EDE0"), hex_rgb("#E3D8C5"), hex_rgb("#C3B7A1")),
        },
    },
    "RedWhiteMecha": {
        "hull_hi": hex_rgb("#F1F3F6"),
        "hull_main": hex_rgb("#DADFE5"),
        "hull_low": hex_rgb("#B6BEC8"),
        "sec_hi": hex_rgb("#DB524D"),
        "sec_main": hex_rgb("#BC3935"),
        "sec_low": hex_rgb("#8F2724"),
        "era_hi": hex_rgb("#EB5B55"),
        "era_main": hex_rgb("#B43430"),
        "era_low": hex_rgb("#882320"),
        "fender_tip": hex_rgb("#BC3935"),
        "stencil": hex_rgb("#F3BA4A"),
        "track_hi": hex_rgb("#4D5258"),
        "track_main": hex_rgb("#35393E"),
        "track_low": hex_rgb("#25282C"),
        "metal_hi": hex_rgb("#989FA8"),
        "metal_main": hex_rgb("#747B84"),
        "metal_low": hex_rgb("#525860"),
        "major_sep": hex_rgb("#212429"),
        "seam": hex_rgb("#32373E"),
        "recess": hex_rgb("#1E2126"),
        "visor_deep": hex_rgb("#0B3B36"),
        "visor_main": hex_rgb("#14BE9B"),
        "visor_hi": hex_rgb("#92FCE4"),
        "tail_light": hex_rgb("#F24F3F"),
        "camo": None,
    },
}


# ---------------------------------------------------------------------------
# Low-Memory Supersampled Vector Canvas with Tier-Aware Facet Camo Support
# ---------------------------------------------------------------------------


def _pts_ss(pts) -> np.ndarray:
    arr = np.asarray(pts, dtype=np.float64) * (K * 16.0)
    return np.round(arr).astype(np.int32)


def rot_pts(pts, cx: float, cy: float, deg: float) -> list[tuple[float, float]]:
    rad = math.radians(deg)
    ca, sa = math.cos(rad), math.sin(rad)
    out = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        out.append((cx + dx * ca - dy * sa, cy + dx * sa + dy * ca))
    return out


def rect_pts(x0: float, y0: float, x1: float, y1: float) -> list[tuple[float, float]]:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def chamfer_rect(x0: float, y0: float, x1: float, y1: float, c: float) -> list[tuple[float, float]]:
    c = min(c, 0.48 * abs(x1 - x0), 0.48 * abs(y1 - y0))
    if c <= 0.2:
        return rect_pts(x0, y0, x1, y1)
    return [
        (x0 + c, y0),
        (x1 - c, y0),
        (x1, y0 + c),
        (x1, y1 - c),
        (x1 - c, y1),
        (x0 + c, y1),
        (x0, y1 - c),
        (x0, y0 + c),
    ]


def reg_ngon(cx: float, cy: float, rx: float, ry: float, n: int = 12, phase_deg: float = 15.0) -> list[tuple[float, float]]:
    pts = []
    for i in range(n):
        ang = math.radians(phase_deg + 360.0 * i / n)
        pts.append((cx + rx * math.cos(ang), cy + ry * math.sin(ang)))
    return pts


def darken(rgb: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    return (
        max(18, min(255, int(round(rgb[0] * factor)))),
        max(18, min(255, int(round(rgb[1] * factor)))),
        max(18, min(255, int(round(rgb[2] * factor)))),
    )


class CanvasSS:
    """Memory-lean 3072x3072 uint8 RGB + Alpha + Lighting-Tier canvas."""

    def __init__(self):
        self.rgb = np.zeros((SS, SS, 3), dtype=np.uint8)
        self.alpha = np.zeros((SS, SS), dtype=np.uint8)
        self.tier = np.full((SS, SS), 255, dtype=np.uint8)

    def _roi_for_pts(self, pts, pad_px: float = 4.0) -> tuple[int, int, int, int]:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        p = int(math.ceil(pad_px * K)) + 4
        x0 = max(0, int(math.floor(min(xs) * K)) - p)
        y0 = max(0, int(math.floor(min(ys) * K)) - p)
        x1 = min(SS, int(math.ceil(max(xs) * K)) + p)
        y1 = min(SS, int(math.ceil(max(ys) * K)) + p)
        return x0, y0, x1, y1

    def fill_poly(
        self,
        pts,
        color: tuple[int, int, int],
        add_alpha: bool = True,
        clip_mask: np.ndarray | None = None,
        tier_val: int | None = None,
    ):
        x0, y0, x1, y1 = self._roi_for_pts(pts)
        if x1 <= x0 or y1 <= y0:
            return
        m = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
        shifted = [(x - x0 / K, y - y0 / K) for x, y in pts]
        cv2.fillPoly(m, [_pts_ss(shifted)], 255, lineType=cv2.LINE_AA, shift=4)
        if clip_mask is not None:
            m = np.minimum(m, clip_mask[y0:y1, x0:x1])
        self._blend_roi(x0, y0, x1, y1, m, color, add_alpha, tier_val=tier_val)

    def fill_circle(self, cx: float, cy: float, r: float, color: tuple[int, int, int], add_alpha: bool = True):
        pts = [(cx - r, cy - r), (cx + r, cy + r)]
        x0, y0, x1, y1 = self._roi_for_pts(pts)
        if x1 <= x0 or y1 <= y0:
            return
        m = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
        cv2.circle(
            m,
            (int(round((cx * K - x0) * 16.0)), int(round((cy * K - y0) * 16.0))),
            max(1, int(round(r * K * 16.0))),
            255,
            thickness=-1,
            lineType=cv2.LINE_AA,
            shift=4,
        )
        self._blend_roi(x0, y0, x1, y1, m, color, add_alpha)

    def stroke_poly(self, pts, color: tuple[int, int, int], width: float, closed: bool = True, add_alpha: bool = False):
        x0, y0, x1, y1 = self._roi_for_pts(pts, pad_px=width + 2.0)
        if x1 <= x0 or y1 <= y0:
            return
        m = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
        shifted = [(x - x0 / K, y - y0 / K) for x, y in pts]
        cv2.polylines(
            m,
            [_pts_ss(shifted)],
            isClosed=closed,
            color=255,
            thickness=max(1, int(round(width * K))),
            lineType=cv2.LINE_AA,
            shift=4,
        )
        self._blend_roi(x0, y0, x1, y1, m, color, add_alpha, tier_val=255)

    def make_poly_mask(self, pts) -> np.ndarray:
        m = np.zeros((SS, SS), dtype=np.uint8)
        cv2.fillPoly(m, [_pts_ss(pts)], 255, lineType=cv2.LINE_AA, shift=4)
        return m

    def paint_camo_poly(
        self,
        pts,
        tones_hi_main_low: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
        clip_mask: np.ndarray,
        depth_mul: float = 1.0,
    ):
        x0, y0, x1, y1 = self._roi_for_pts(pts)
        if x1 <= x0 or y1 <= y0:
            return
        m = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
        shifted = [(x - x0 / K, y - y0 / K) for x, y in pts]
        cv2.fillPoly(m, [_pts_ss(shifted)], 255, lineType=cv2.LINE_AA, shift=4)
        m = np.minimum(m, clip_mask[y0:y1, x0:x1])
        if not np.any(m):
            return
        t_roi = self.tier[y0:y1, x0:x1]
        for t_idx in (0, 1, 2):
            sub_m = np.where(t_roi == t_idx, m, 0).astype(np.uint8)
            if np.any(sub_m):
                self._blend_roi(x0, y0, x1, y1, sub_m, darken(tones_hi_main_low[t_idx], depth_mul), add_alpha=False)

    def _blend_roi(
        self,
        x0: int,
        y0: int,
        x1: int,
        y1: int,
        m: np.ndarray,
        color: tuple[int, int, int],
        add_alpha: bool,
        tier_val: int | None = None,
    ):
        if not np.any(m):
            return
        if not add_alpha:
            m = np.minimum(m, self.alpha[y0:y1, x0:x1])
        a = m.astype(np.uint16)[:, :, None]
        rgb_roi = self.rgb[y0:y1, x0:x1].astype(np.uint16)
        col = np.array(color, dtype=np.uint16)[None, None, :]
        self.rgb[y0:y1, x0:x1] = ((rgb_roi * (255 - a) + col * a + 127) // 255).astype(np.uint8)
        if add_alpha:
            self.alpha[y0:y1, x0:x1] = np.maximum(self.alpha[y0:y1, x0:x1], m)
        if tier_val is not None:
            self.tier[y0:y1, x0:x1] = np.where(m >= 128, tier_val, self.tier[y0:y1, x0:x1])


# ---------------------------------------------------------------------------
# Industrial Armor, Tightly-Tiled ERA Racks & Articulated Crawler Components
# ---------------------------------------------------------------------------


def draw_beveled_plate(
    cv: CanvasSS,
    pts: list[tuple[float, float]],
    c_hi: tuple[int, int, int],
    c_main: tuple[int, int, int],
    c_low: tuple[int, int, int],
    c_seam: tuple[int, int, int],
    bevel: float = 4.5,
    seam_w: float = 1.9,
    add_alpha: bool = True,
    record_tiers: bool = False,
):
    cv.fill_poly(pts, c_main, add_alpha=add_alpha, tier_val=(1 if record_tiers else None))
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)

    inset = []
    for x, y in pts:
        dx, dy = cx - x, cy - y
        dist = math.hypot(dx, dy) + 1e-6
        step = min(bevel, 0.36 * dist)
        inset.append((x + dx / dist * step, y + dy / dist * step))

    n = len(pts)
    for i in range(n):
        p0, p1 = pts[i], pts[(i + 1) % n]
        i0, i1 = inset[i], inset[(i + 1) % n]
        ex, ey = p1[0] - p0[0], p1[1] - p0[1]
        nx, ny = ey, -ex
        mx, my = 0.5 * (p0[0] + p1[0]) - cx, 0.5 * (p0[1] + p1[1]) - cy
        if nx * mx + ny * my < 0:
            nx, ny = -nx, -ny
        nl = math.hypot(nx, ny) + 1e-6
        nx, ny = nx / nl, ny / nl
        dot = nx * (-0.55) + ny * (-0.83)
        quad = [p0, p1, i1, i0]
        if dot > 0.18:
            cv.fill_poly(quad, c_hi, add_alpha=False, tier_val=(0 if record_tiers else None))
        elif dot < -0.18:
            cv.fill_poly(quad, c_low, add_alpha=False, tier_val=(2 if record_tiers else None))

    cv.fill_poly(inset, c_main, add_alpha=False, tier_val=(1 if record_tiers else None))
    if seam_w > 0:
        cv.stroke_poly(pts, c_seam, seam_w, closed=True, add_alpha=False)


def draw_era_rack(
    cv: CanvasSS,
    cx: float,
    cy: float,
    count: int,
    brick_w: float,
    brick_h: float,
    deg: float,
    pal: dict,
    gap: float = 1.6,
    depth_mul: float = 1.0,
    along_y: bool = False,
):
    c_hi = darken(pal["era_hi"], depth_mul)
    c_main = darken(pal["era_main"], depth_mul)
    c_low = darken(pal["era_low"], depth_mul)
    c_seam = darken(pal["seam"], depth_mul)
    c_sep = darken(pal["major_sep"], depth_mul)

    if along_y:
        tot_w = brick_w + 4.4
        tot_h = count * brick_h + (count - 1) * gap + 4.4
    else:
        tot_w = count * brick_w + (count - 1) * gap + 4.4
        tot_h = brick_h + 4.4

    # 3D extruded mounting bracket drop-ledge (+1.5, +2.4) so ERA rack visibly stands off the hull armor
    ledge = rot_pts(chamfer_rect(cx - 0.5 * tot_w + 1.4, cy - 0.5 * tot_h + 2.4, cx + 0.5 * tot_w + 1.4, cy + 0.5 * tot_h + 2.4, 2.0), cx, cy, deg)
    cv.fill_poly(ledge, darken(c_sep, 0.88), add_alpha=True)

    tray = rot_pts(chamfer_rect(cx - 0.5 * tot_w, cy - 0.5 * tot_h, cx + 0.5 * tot_w, cy + 0.5 * tot_h, 1.8), cx, cy, deg)
    cv.fill_poly(tray, c_sep, add_alpha=True)

    for i in range(count):
        if along_y:
            bx = cx
            by = cy - 0.5 * (count * brick_h + (count - 1) * gap) + (i + 0.5) * brick_h + i * gap
        else:
            bx = cx - 0.5 * (count * brick_w + (count - 1) * gap) + (i + 0.5) * brick_w + i * gap
            by = cy
        hw, hh = 0.5 * brick_w, 0.5 * brick_h
        b_pts = rot_pts(chamfer_rect(bx - hw, by - hh, bx + hw, by + hh, 1.4), cx, cy, deg)
        draw_beveled_plate(cv, b_pts, c_hi, c_main, c_low, c_seam, bevel=3.4, seam_w=1.5, add_alpha=True)

        for ox, oy in [(-hw + 4.0, -hh + 4.0), (hw - 4.0, hh - 4.0)]:
            px, py = rot_pts([(bx + ox, by + oy)], cx, cy, deg)[0]
            cv.fill_circle(px, py, 1.4, c_seam, add_alpha=False)

def apply_camo_list(cv: CanvasSS, pal: dict, mask: np.ndarray, polys: list[tuple[str, list[tuple[float, float]]]], depth_mul: float = 1.0):
    if pal["camo"] is None:
        return
    for tone, pts in polys:
        cv.paint_camo_poly(pts, pal["camo"][tone], mask, depth_mul=depth_mul)


def draw_swing_arm(cv: CanvasSS, p_hull: tuple[float, float], p_pod: tuple[float, float], width: float, pal: dict, depth_mul: float = 1.0):
    dx, dy = p_pod[0] - p_hull[0], p_pod[1] - p_hull[1]
    L = math.hypot(dx, dy) + 1e-6
    nx, ny = -dy / L * (0.5 * width), dx / L * (0.5 * width)
    pts = [
        (p_hull[0] + nx, p_hull[1] + ny),
        (p_pod[0] + nx, p_pod[1] + ny),
        (p_pod[0] - nx, p_pod[1] - ny),
        (p_hull[0] - nx, p_hull[1] - ny),
    ]
    draw_beveled_plate(
        cv,
        pts,
        darken(pal["metal_hi"], depth_mul),
        darken(pal["metal_main"], depth_mul),
        darken(pal["metal_low"], depth_mul),
        darken(pal["major_sep"], depth_mul),
        bevel=3.2,
        seam_w=2.3,
        add_alpha=True,
    )
    p_mid = (0.46 * p_hull[0] + 0.54 * p_pod[0], 0.46 * p_hull[1] + 0.54 * p_pod[1])
    cv.stroke_poly([p_hull, p_mid], darken(pal["track_low"], depth_mul), 5.2, closed=False, add_alpha=False)
    cv.stroke_poly([p_mid, p_pod], darken(pal["metal_hi"], depth_mul), 2.8, closed=False, add_alpha=False)
    cv.fill_circle(p_pod[0], p_pod[1], width * 0.44, darken(pal["track_hi"], depth_mul), add_alpha=True)
    cv.fill_circle(p_pod[0], p_pod[1], width * 0.20, darken(pal["major_sep"], depth_mul), add_alpha=False)


def draw_turret_ring(cv: CanvasSS, cx: float, cy: float, rx: float, ry: float, pal: dict, rot_deg: float = 0.0):
    trench = reg_ngon(cx, cy + 1.8, rx + 3.2, ry + 3.2, n=16, phase_deg=11.25)
    cv.fill_poly(trench, pal["major_sep"], add_alpha=False)

    outer = reg_ngon(cx, cy, rx, ry, n=16, phase_deg=11.25)
    draw_beveled_plate(cv, outer, pal["hull_hi"], pal["hull_main"], pal["hull_low"], pal["major_sep"], bevel=5.2, seam_w=2.5, add_alpha=False)

    inner = reg_ngon(cx, cy, rx * 0.72, ry * 0.72, n=16, phase_deg=11.25)
    draw_beveled_plate(cv, inner, pal["sec_low"], pal["metal_low"], pal["track_main"], pal["seam"], bevel=3.0, seam_w=1.8, add_alpha=False)

    hub = reg_ngon(cx, cy, rx * 0.40, ry * 0.40, n=12, phase_deg=15.0)
    draw_beveled_plate(cv, hub, pal["metal_hi"], pal["metal_main"], pal["metal_low"], pal["seam"], bevel=2.8, seam_w=1.7, add_alpha=False)
    cv.fill_circle(cx, cy, min(rx, ry) * 0.14, pal["recess"], add_alpha=False)

    for i in range(8):
        ang = math.radians(rot_deg + 22.5 + 45.0 * i)
        bx = cx + rx * 0.86 * math.cos(ang)
        by = cy + ry * 0.86 * math.sin(ang)
        cv.fill_circle(bx, by, 2.0, pal["seam"], add_alpha=False)

    rad = math.radians(rot_deg)
    hx = cx - rx * 0.36 * math.cos(rad)
    hy = cy - ry * 0.36 * math.sin(rad)
    hatch = chamfer_rect(hx - rx * 0.20, hy - ry * 0.24, hx + rx * 0.20, hy + ry * 0.24, 3.5)
    draw_beveled_plate(cv, hatch, pal["hull_hi"], pal["hull_main"], pal["hull_low"], pal["seam"], bevel=2.2, seam_w=1.6, add_alpha=False)

    sx = cx + rx * 0.44 * math.cos(rad - 0.45)
    sy = cy + ry * 0.44 * math.sin(rad - 0.45)
    s_pts = chamfer_rect(sx - 9.5, sy - 7.5, sx + 9.5, sy + 7.5, 2.2)
    draw_beveled_plate(cv, s_pts, pal["sec_hi"], pal["sec_main"], pal["sec_low"], pal["seam"], bevel=2.0, seam_w=1.6, add_alpha=False)
    lx0, ly0, lx1, ly1 = sx - 5.0, sy - 2.0, sx + 5.0, sy + 2.5
    if abs(math.cos(rad)) < 0.3 and math.sin(rad) < 0:
        ly0, ly1 = sy - 5.0, sy - 1.5
    elif abs(math.sin(rad)) < 0.3:
        lx0, lx1, ly0, ly1 = sx + 2.0, sx + 6.5, sy - 4.0, sy + 4.0
    else:
        ly0, ly1 = sy + 1.5, sy + 5.2
    cv.fill_poly(rect_pts(lx0, ly0, lx1, ly1), pal["visor_main"], add_alpha=False)


def draw_track_pod_3q(
    cv: CanvasSS,
    cx: float,
    cy: float,
    w: float,
    h: float,
    deg: float,
    pal: dict,
    viewer_end: bool,
    side_sign: int,
    livery_key: str,
    depth_mul: float = 1.0,
    parallel_hub: bool = False,
):
    """3/4 oblique quad-track pod supporting both angled braced stance and deg=0 parallel moving stance."""
    hw, hh = 0.5 * w, 0.5 * h
    t_hi = darken(pal["track_hi"], depth_mul)
    t_main = darken(pal["track_main"], depth_mul)
    t_low = darken(pal["track_low"], depth_mul)
    sep = darken(pal["major_sep"], depth_mul)
    seam = darken(pal["seam"], depth_mul)

    belt_pts = rot_pts(chamfer_rect(cx - hw, cy - hh, cx + hw, cy + hh, 6.5), cx, cy, deg)
    draw_beveled_plate(cv, belt_pts, t_hi, t_main, t_low, sep, bevel=3.8, seam_w=2.6, add_alpha=True)

    # Track grouser teeth: symmetrical on both inner/outer sides when parallel, outer-emphasized when angled
    for ty in np.linspace(-hh + 15.0, hh - 15.0, 5):
        if parallel_hub:
            lug_ranges = [(-hw - 3.0, -hw + 1.2), (hw - 1.2, hw + 3.0)]
        else:
            lug_ranges = [(hw - 1.5, hw + 3.8)] if side_sign > 0 else [(-hw - 3.8, -hw + 1.5)]
        for lx0, lx1 in lug_ranges:
            lug = rot_pts(rect_pts(cx + lx0, cy + ty - 4.2, cx + lx1, cy + ty + 4.2), cx, cy, deg)
            cv.fill_poly(lug, t_low, add_alpha=True)

    if parallel_hub:
        hub_y = cy + (4.0 if viewer_end else -2.0)
        hub_x0 = cx + (hw - 3.0 if side_sign < 0 else -hw - 4.5)
        hub_x1 = cx + (hw + 4.5 if side_sign < 0 else -hw + 3.0)
        hub_pts = chamfer_rect(hub_x0, hub_y - 16.0, hub_x1, hub_y + 16.0, 2.5)
        draw_beveled_plate(
            cv,
            hub_pts,
            darken(pal["metal_hi"], depth_mul),
            darken(pal["metal_main"], depth_mul),
            darken(pal["metal_low"], depth_mul),
            sep,
            bevel=2.0,
            seam_w=1.8,
            add_alpha=True,
        )

    tread_offsets = [hh - 36.0, hh - 25.0, hh - 14.0, hh - 4.5] if viewer_end else [-hh + 8.5, hh - 17.5, hh - 7.0]
    for ty in tread_offsets:
        bar = rot_pts(rect_pts(cx - hw + 4.5, cy + ty - 2.6, cx + hw - 4.5, cy + ty + 2.6), cx, cy, deg)
        cv.fill_poly(bar, darken(pal["recess"], depth_mul), add_alpha=False)
        hi_bar = rot_pts(rect_pts(cx - hw + 5.5, cy + ty - 4.4, cx + hw - 5.5, cy + ty - 2.6), cx, cy, deg)
        cv.fill_poly(hi_bar, t_hi, add_alpha=False)

    if parallel_hub:
        groove_y0 = cy + (hh - 40.0 if viewer_end else hh - 21.0)
        groove_y1 = cy + hh - 2.5
        cv.fill_poly(rect_pts(cx - 2.0, groove_y0, cx + 2.0, groove_y1), sep, add_alpha=False)

    f_y0 = -hh + 10.0
    f_y1 = hh - (42.0 if viewer_end else 22.0)
    fender_pts = rot_pts(chamfer_rect(cx - hw + 4.5, cy + f_y0, cx + hw - 4.5, cy + f_y1, 5.5), cx, cy, deg)
    f_hi = darken(pal["hull_hi"] if livery_key == "RedWhiteMecha" else pal["sec_hi"], depth_mul)
    f_main = darken(pal["hull_main"] if livery_key == "RedWhiteMecha" else pal["sec_main"], depth_mul)
    f_low = darken(pal["hull_low"] if livery_key == "RedWhiteMecha" else pal["sec_low"], depth_mul)
    f_mask = cv.make_poly_mask(fender_pts)
    draw_beveled_plate(cv, fender_pts, f_hi, f_main, f_low, seam, bevel=4.2, seam_w=2.0, add_alpha=True, record_tiers=True)

    if pal["camo"] is not None:
        c_band = rot_pts(
            [(cx - hw, cy + f_y0 + 14.0), (cx + hw, cy + f_y0 + 4.0), (cx + hw, cy + f_y0 + 34.0), (cx - hw, cy + f_y0 + 44.0)],
            cx,
            cy,
            deg,
        )
        tone = "dark" if side_sign < 0 else "light"
        cv.paint_camo_poly(c_band, pal["camo"][tone], f_mask, depth_mul=depth_mul)
    del f_mask

    tip_y0 = f_y1 - 15.0
    tip_pts = rot_pts(chamfer_rect(cx - hw + 5.5, cy + tip_y0, cx + hw - 5.5, cy + f_y1, 3.8), cx, cy, deg)
    draw_beveled_plate(
        cv,
        tip_pts,
        darken(pal["sec_hi"], depth_mul),
        darken(pal["fender_tip"], depth_mul),
        darken(pal["sec_low"], depth_mul),
        seam,
        bevel=2.4,
        seam_w=1.7,
        add_alpha=False,
    )

    for bx_off in (-hw + 11.5, hw - 11.5):
        bx, by = rot_pts([(cx + bx_off, cy + f_y0 + 9.0)], cx, cy, deg)[0]
        cv.fill_circle(bx, by, 1.9, seam, add_alpha=False)


# ---------------------------------------------------------------------------
# View 1: _south (Supports "braced" X-stance & "moving" parallel quad-tracks)
# ---------------------------------------------------------------------------


def render_south(pal: dict, livery_key: str, stance: str = "braced") -> CanvasSS:
    cv = CanvasSS()
    moving = stance == "moving"

    # 1. Rear crawler feet: angled outriggers when braced vs strictly parallel co-linear when moving
    if moving:
        draw_swing_arm(cv, (154.0, 156.0), (112.0, 156.0), 25.0, pal, depth_mul=0.84)
        draw_swing_arm(cv, (358.0, 156.0), (400.0, 156.0), 25.0, pal, depth_mul=0.84)
        draw_track_pod_3q(cv, 86.0, 154.0, 60.0, 112.0, 0.0, pal, viewer_end=False, side_sign=-1, livery_key=livery_key, depth_mul=0.86, parallel_hub=True)
        draw_track_pod_3q(cv, 426.0, 154.0, 60.0, 112.0, 0.0, pal, viewer_end=False, side_sign=+1, livery_key=livery_key, depth_mul=0.86, parallel_hub=True)
    else:
        draw_swing_arm(cv, (170.0, 158.0), (114.0, 144.0), 21.0, pal, depth_mul=0.80)
        draw_swing_arm(cv, (342.0, 158.0), (398.0, 144.0), 21.0, pal, depth_mul=0.80)
        draw_track_pod_3q(cv, 106.0, 146.0, 56.0, 108.0, -9.5, pal, viewer_end=False, side_sign=-1, livery_key=livery_key, depth_mul=0.82, parallel_hub=False)
        draw_track_pod_3q(cv, 406.0, 146.0, 56.0, 108.0, +9.5, pal, viewer_end=False, side_sign=+1, livery_key=livery_key, depth_mul=0.82, parallel_hub=False)

    # 2. Lower hull chassis (identical across stances so body & turret never jitter on start/stop!)
    chassis_pts = [
        (184, 88), (328, 88),
        (372, 122), (378, 236),
        (374, 370), (324, 416),
        (188, 416), (138, 370),
        (134, 236), (140, 122),
    ]
    draw_beveled_plate(cv, chassis_pts, pal["sec_hi"], pal["sec_main"], pal["sec_low"], pal["major_sep"], bevel=6.8, seam_w=2.6, add_alpha=True)

    for gx0 in (192, 272):
        cv.fill_poly(chamfer_rect(gx0, 95, gx0 + 48, 111, 2.5), pal["recess"], add_alpha=False)
        for gy in (100, 106):
            cv.fill_poly(rect_pts(gx0 + 4, gy - 1.1, gx0 + 44, gy + 1.1), pal["metal_low"], add_alpha=False)

    glacis_wall = [
        (138, 294), (374, 294),
        (366, 372), (318, 410),
        (194, 410), (146, 372),
    ]
    gl_hi = pal["sec_hi"] if livery_key == "RedWhiteMecha" else pal["hull_main"]
    gl_main = pal["sec_main"] if livery_key == "RedWhiteMecha" else pal["hull_low"]
    gl_low = pal["sec_low"]
    draw_beveled_plate(cv, glacis_wall, gl_hi, gl_main, gl_low, pal["seam"], bevel=5.4, seam_w=2.1, add_alpha=False)

    for tx in (188.0, 324.0):
        sh = chamfer_rect(tx - 9.0, 400.0, tx + 9.0, 423.0, 3.0)
        draw_beveled_plate(cv, sh, pal["metal_hi"], pal["metal_main"], pal["metal_low"], pal["major_sep"], bevel=2.2, seam_w=1.9, add_alpha=True)
        cv.fill_circle(tx, 413.0, 2.7, pal["recess"], add_alpha=False)

    # 3. 3/4 Oblique Faceted Pillbox Casemate (clean unobstructed upper glacis above visor!)
    moat_pts = [
        (193, 105), (319, 105),
        (362, 142), (374, 218),
        (368, 296), (316, 344),
        (196, 344), (144, 296),
        (138, 218), (150, 142),
    ]
    cv.fill_poly(moat_pts, pal["major_sep"], add_alpha=False)

    casemate_pts = [
        (196, 104), (316, 104),
        (358, 139), (370, 214),
        (363, 288), (313, 336),
        (199, 336), (149, 288),
        (142, 214), (154, 139),
    ]
    casemate_mask = cv.make_poly_mask(casemate_pts)
    draw_beveled_plate(cv, casemate_pts, pal["hull_hi"], pal["hull_main"], pal["hull_low"], pal["major_sep"], bevel=11.5, seam_w=2.7, add_alpha=True, record_tiers=True)

    roof_top = [(196, 104), (316, 104), (348, 146), (336, 224), (176, 224), (154, 139)]
    cv.fill_poly(roof_top, pal["hull_hi"], add_alpha=False, clip_mask=casemate_mask, tier_val=0)

    south_slope = [(149, 266), (186, 246), (326, 246), (363, 266), (363, 288), (313, 336), (199, 336), (149, 288)]
    cv.fill_poly(south_slope, pal["hull_low"], add_alpha=False, clip_mask=casemate_mask, tier_val=2)

    camo_south = [
        ("dark", [(136, 152), (222, 126), (238, 174), (168, 222), (136, 206)]),
        ("light", [(274, 102), (362, 126), (348, 184), (286, 162)]),
        ("dark", [(284, 210), (374, 192), (366, 282), (296, 304)]),
        ("light", [(144, 250), (212, 236), (226, 318), (156, 334)]),
    ]
    apply_camo_list(cv, pal, casemate_mask, camo_south)
    del casemate_mask

    cv.stroke_poly([(155, 258), (188, 244), (324, 244), (357, 258)], pal["seam"], 1.8, closed=False, add_alpha=False)

    if livery_key == "RedWhiteMecha":
        for chev in [
            [(154, 142), (196, 109), (212, 125), (168, 160)],
            [(358, 142), (316, 109), (300, 125), (344, 160)],
        ]:
            draw_beveled_plate(cv, chev, pal["sec_hi"], pal["sec_main"], pal["sec_low"], pal["seam"], bevel=2.4, seam_w=1.7, add_alpha=False)
    else:
        st = [(166, 268), (180, 260), (180, 266), (171, 271), (180, 276), (180, 282)]
        cv.fill_poly(st, pal["stencil"], add_alpha=False)

    # Exact match with PikemanHullWorker.Socket(South): cx=256, cy=184
    draw_turret_ring(cv, 256.0, 184.0, 70.0, 49.0, pal, rot_deg=0.0)

    # Mid-hull side-skirt ERA racks (3 bricks along vertical side skirt, identical across _south/_north/_east)
    draw_era_rack(cv, 130.0, 240.0, count=3, brick_w=20.0, brick_h=22.0, deg=0.0, pal=pal, gap=1.5, along_y=True)
    draw_era_rack(cv, 382.0, 240.0, count=3, brick_w=20.0, brick_h=22.0, deg=0.0, pal=pal, gap=1.5, along_y=True)

    # 4. Front crawler feet: splayed outrigger braced stance vs parallel co-linear rolling stance
    if moving:
        draw_swing_arm(cv, (154.0, 344.0), (112.0, 344.0), 28.0, pal, depth_mul=0.96)
        draw_swing_arm(cv, (358.0, 344.0), (400.0, 344.0), 28.0, pal, depth_mul=0.96)
        draw_track_pod_3q(cv, 86.0, 344.0, 60.0, 122.0, 0.0, pal, viewer_end=True, side_sign=-1, livery_key=livery_key, depth_mul=1.0, parallel_hub=True)
        draw_track_pod_3q(cv, 426.0, 344.0, 60.0, 122.0, 0.0, pal, viewer_end=True, side_sign=+1, livery_key=livery_key, depth_mul=1.0, parallel_hub=True)
    else:
        draw_swing_arm(cv, (154.0, 316.0), (94.0, 346.0), 27.0, pal, depth_mul=0.96)
        draw_swing_arm(cv, (358.0, 316.0), (418.0, 346.0), 27.0, pal, depth_mul=0.96)
        draw_track_pod_3q(cv, 86.0, 350.0, 66.0, 132.0, +13.5, pal, viewer_end=True, side_sign=-1, livery_key=livery_key, depth_mul=1.0, parallel_hub=False)
        draw_track_pod_3q(cv, 426.0, 350.0, 66.0, 132.0, -13.5, pal, viewer_end=True, side_sign=+1, livery_key=livery_key, depth_mul=1.0, parallel_hub=False)

    # Lower front cheek ERA racks (3 bricks/side, flanking the observation visor at the EXACT same vertical band y~344!)
    draw_era_rack(cv, 165.0, 345.0, count=3, brick_w=20.5, brick_h=34.0, deg=+15.0, pal=pal, gap=1.5, along_y=False)
    draw_era_rack(cv, 347.0, 345.0, count=3, brick_w=20.5, brick_h=34.0, deg=-15.0, pal=pal, gap=1.5, along_y=False)

    # 5. Signature Armored Bunker Observation Casemate Window (prominent overhanging blast hood + 3-pane armored optics)
    visor_housing = [
        (202, 318), (310, 318),
        (316, 376), (298, 388),
        (214, 388), (196, 376),
    ]
    draw_beveled_plate(cv, visor_housing, pal["sec_hi"], pal["sec_main"], pal["sec_low"], pal["major_sep"], bevel=4.0, seam_w=2.6, add_alpha=True)

    brow_pts = [
        (198, 294), (314, 294),
        (320, 328), (192, 328),
    ]
    draw_beveled_plate(cv, brow_pts, pal["hull_hi"], pal["hull_main"], pal["hull_low"], pal["major_sep"], bevel=4.5, seam_w=2.5, add_alpha=True)

    cv.fill_poly(chamfer_rect(210.0, 334.0, 302.0, 360.0, 2.5), pal["recess"], add_alpha=False)
    cv.fill_poly(rect_pts(214.0, 337.0, 298.0, 357.0), pal["visor_deep"], add_alpha=False)
    cv.fill_poly(rect_pts(215.0, 340.0, 297.0, 354.0), pal["visor_main"], add_alpha=False)
    cv.fill_poly([(216, 338.0), (284, 338.0), (276, 344.0), (216, 344.0)], pal["visor_hi"], add_alpha=False)

    for mx in (238.0, 274.0):
        cv.fill_poly(rect_pts(mx - 2.2, 335.0, mx + 2.2, 359.0), pal["recess"], add_alpha=False)

    for lx in (216.0, 296.0):
        cv.fill_poly(rect_pts(lx - 6.0, 370.0, lx + 6.0, 377.0), pal["recess"], add_alpha=False)
        cv.fill_poly(rect_pts(lx - 4.5, 371.5, lx + 4.5, 375.5), pal["stencil"], add_alpha=False)

    return cv


# ---------------------------------------------------------------------------
# View 2: _north (Supports "braced" X-stance & "moving" parallel quad-tracks)
# ---------------------------------------------------------------------------


def render_north(pal: dict, livery_key: str, stance: str = "braced") -> CanvasSS:
    cv = CanvasSS()
    moving = stance == "moving"

    # 1. Front (far-north) crawler feet
    if moving:
        draw_swing_arm(cv, (154.0, 152.0), (112.0, 152.0), 25.0, pal, depth_mul=0.84)
        draw_swing_arm(cv, (358.0, 152.0), (400.0, 152.0), 25.0, pal, depth_mul=0.84)
        draw_track_pod_3q(cv, 86.0, 150.0, 60.0, 110.0, 0.0, pal, viewer_end=False, side_sign=-1, livery_key=livery_key, depth_mul=0.86, parallel_hub=True)
        draw_track_pod_3q(cv, 426.0, 150.0, 60.0, 110.0, 0.0, pal, viewer_end=False, side_sign=+1, livery_key=livery_key, depth_mul=0.86, parallel_hub=True)
    else:
        draw_swing_arm(cv, (170.0, 154.0), (114.0, 140.0), 21.0, pal, depth_mul=0.80)
        draw_swing_arm(cv, (342.0, 154.0), (398.0, 140.0), 21.0, pal, depth_mul=0.80)
        draw_track_pod_3q(cv, 106.0, 142.0, 56.0, 106.0, -9.5, pal, viewer_end=False, side_sign=-1, livery_key=livery_key, depth_mul=0.82, parallel_hub=False)
        draw_track_pod_3q(cv, 406.0, 142.0, 56.0, 106.0, +9.5, pal, viewer_end=False, side_sign=+1, livery_key=livery_key, depth_mul=0.82, parallel_hub=False)

    front_crest = chamfer_rect(210.0, 84.0, 302.0, 108.0, 4.0)
    draw_beveled_plate(cv, front_crest, pal["hull_hi"], pal["hull_main"], pal["hull_low"], pal["major_sep"], bevel=3.0, seam_w=2.2, add_alpha=True)

    chassis_pts = [
        (184, 90), (328, 90),
        (372, 122), (378, 236),
        (374, 368), (326, 414),
        (186, 414), (138, 368),
        (134, 236), (140, 122),
    ]
    draw_beveled_plate(cv, chassis_pts, pal["sec_hi"], pal["sec_main"], pal["sec_low"], pal["major_sep"], bevel=6.8, seam_w=2.6, add_alpha=True)

    rear_wall = [
        (140, 294), (372, 294),
        (364, 372), (320, 408),
        (192, 408), (148, 372),
    ]
    rw_hi = pal["sec_hi"] if livery_key == "RedWhiteMecha" else pal["hull_main"]
    rw_main = pal["sec_main"] if livery_key == "RedWhiteMecha" else pal["hull_low"]
    draw_beveled_plate(cv, rear_wall, rw_hi, rw_main, pal["sec_low"], pal["seam"], bevel=5.2, seam_w=2.1, add_alpha=False)

    moat_pts = [
        (193, 105), (319, 105),
        (362, 142), (374, 218),
        (368, 294), (316, 338),
        (196, 338), (144, 294),
        (138, 218), (150, 142),
    ]
    cv.fill_poly(moat_pts, pal["major_sep"], add_alpha=False)

    casemate_pts = [
        (196, 104), (316, 104),
        (358, 139), (370, 214),
        (363, 286), (313, 330),
        (199, 330), (149, 286),
        (142, 214), (154, 139),
    ]
    casemate_mask = cv.make_poly_mask(casemate_pts)
    draw_beveled_plate(cv, casemate_pts, pal["hull_hi"], pal["hull_main"], pal["hull_low"], pal["major_sep"], bevel=11.5, seam_w=2.7, add_alpha=True, record_tiers=True)

    roof_top = [(196, 104), (316, 104), (348, 146), (336, 222), (176, 222), (154, 139)]
    cv.fill_poly(roof_top, pal["hull_hi"], add_alpha=False, clip_mask=casemate_mask, tier_val=0)

    rear_slope = [(149, 262), (186, 242), (326, 242), (363, 262), (363, 286), (313, 330), (199, 330), (149, 286)]
    cv.fill_poly(rear_slope, pal["hull_low"], add_alpha=False, clip_mask=casemate_mask, tier_val=2)

    camo_north = [
        ("light", [(136, 148), (218, 122), (234, 174), (168, 216), (136, 202)]),
        ("dark", [(270, 104), (360, 128), (346, 188), (282, 166)]),
        ("light", [(282, 214), (374, 198), (366, 284), (298, 304)]),
        ("dark", [(144, 248), (214, 236), (226, 314), (156, 326)]),
    ]
    apply_camo_list(cv, pal, casemate_mask, camo_north)
    del casemate_mask

    cv.stroke_poly([(155, 256), (188, 242), (324, 242), (357, 256)], pal["seam"], 1.8, closed=False, add_alpha=False)

    if livery_key == "RedWhiteMecha":
        for chev in [
            [(154, 142), (196, 109), (212, 125), (168, 160)],
            [(358, 142), (316, 109), (300, 125), (344, 160)],
        ]:
            draw_beveled_plate(cv, chev, pal["sec_hi"], pal["sec_main"], pal["sec_low"], pal["seam"], bevel=2.4, seam_w=1.7, add_alpha=False)

    # Exact match with PikemanHullWorker.Socket(North): cy=182
    draw_turret_ring(cv, 256.0, 182.0, 70.0, 49.0, pal, rot_deg=180.0)

    # Mid-hull side-skirt ERA racks (3 bricks, matching _south & _east)
    draw_era_rack(cv, 130.0, 238.0, count=3, brick_w=20.0, brick_h=22.0, deg=0.0, pal=pal, gap=1.5, along_y=True)
    draw_era_rack(cv, 382.0, 238.0, count=3, brick_w=20.0, brick_h=22.0, deg=0.0, pal=pal, gap=1.5, along_y=True)

    # Rear (near-south) crawler feet
    if moving:
        draw_swing_arm(cv, (154.0, 342.0), (112.0, 342.0), 28.0, pal, depth_mul=0.96)
        draw_swing_arm(cv, (358.0, 342.0), (400.0, 342.0), 28.0, pal, depth_mul=0.96)
        draw_track_pod_3q(cv, 86.0, 342.0, 60.0, 120.0, 0.0, pal, viewer_end=True, side_sign=-1, livery_key=livery_key, depth_mul=1.0, parallel_hub=True)
        draw_track_pod_3q(cv, 426.0, 342.0, 60.0, 120.0, 0.0, pal, viewer_end=True, side_sign=+1, livery_key=livery_key, depth_mul=1.0, parallel_hub=True)
    else:
        draw_swing_arm(cv, (154.0, 314.0), (94.0, 344.0), 27.0, pal, depth_mul=0.96)
        draw_swing_arm(cv, (358.0, 314.0), (418.0, 344.0), 27.0, pal, depth_mul=0.96)
        draw_track_pod_3q(cv, 86.0, 348.0, 66.0, 130.0, +13.5, pal, viewer_end=True, side_sign=-1, livery_key=livery_key, depth_mul=1.0, parallel_hub=False)
        draw_track_pod_3q(cv, 426.0, 348.0, 66.0, 130.0, -13.5, pal, viewer_end=True, side_sign=+1, livery_key=livery_key, depth_mul=1.0, parallel_hub=False)

    # Rear-quarter cheek ERA packs (2 bricks/side, flanking the engine deck at y~346)
    draw_era_rack(cv, 163.0, 346.0, count=2, brick_w=21.5, brick_h=33.0, deg=+15.0, pal=pal, gap=1.5, along_y=False)
    draw_era_rack(cv, 349.0, 346.0, count=2, brick_w=21.5, brick_h=33.0, deg=-15.0, pal=pal, gap=1.5, along_y=False)

    engine_deck = [
        (194, 312), (318, 312),
        (322, 386), (308, 398),
        (204, 398), (190, 386),
    ]
    ed_hi = pal["hull_hi"] if livery_key == "RedWhiteMecha" else pal["sec_hi"]
    ed_main = pal["hull_main"] if livery_key == "RedWhiteMecha" else pal["sec_main"]
    ed_low = pal["hull_low"] if livery_key == "RedWhiteMecha" else pal["sec_low"]
    draw_beveled_plate(cv, engine_deck, ed_hi, ed_main, ed_low, pal["major_sep"], bevel=3.8, seam_w=2.5, add_alpha=True)

    for gx0 in (202.0, 274.0):
        cv.fill_poly(chamfer_rect(gx0, 326.0, gx0 + 36.0, 376.0, 3.0), pal["recess"], add_alpha=False)
        for gy in (335.0, 346.0, 357.0, 368.0):
            cv.fill_poly(rect_pts(gx0 + 3.5, gy - 1.8, gx0 + 32.5, gy + 1.8), pal["metal_low"], add_alpha=False)

    door = chamfer_rect(243.0, 324.0, 269.0, 378.0, 3.0)
    dr_hi = pal["sec_hi"] if livery_key == "RedWhiteMecha" else pal["hull_hi"]
    dr_main = pal["sec_main"] if livery_key == "RedWhiteMecha" else pal["hull_main"]
    dr_low = pal["sec_low"] if livery_key == "RedWhiteMecha" else pal["hull_low"]
    draw_beveled_plate(cv, door, dr_hi, dr_main, dr_low, pal["seam"], bevel=2.4, seam_w=1.8, add_alpha=False)
    cv.fill_poly(rect_pts(253.5, 336.0, 258.5, 366.0), pal["metal_hi"], add_alpha=False)

    for tx in (208.0, 304.0):
        cv.fill_poly(rect_pts(tx - 7.5, 384.0, tx + 7.5, 391.0), pal["recess"], add_alpha=False)
        cv.fill_poly(rect_pts(tx - 6.0, 385.5, tx + 6.0, 389.5), pal["tail_light"], add_alpha=False)
        sh = chamfer_rect(tx - 8.5, 397.0, tx + 8.5, 418.0, 2.5)
        draw_beveled_plate(cv, sh, pal["metal_hi"], pal["metal_main"], pal["metal_low"], pal["major_sep"], bevel=2.0, seam_w=1.9, add_alpha=True)
        cv.fill_circle(tx, 409.5, 2.4, pal["recess"], add_alpha=False)

    return cv


# ---------------------------------------------------------------------------
# View 3: _east (True ~48-deg RimWorld Top-East Oblique: Grounded Far-Plane Feet & Low-Slung Tank Stance)
# ---------------------------------------------------------------------------


def draw_far_track_pod_east(
    cv: CanvasSS,
    x0: float,
    y0: float,
    w: float,
    h: float,
    pal: dict,
    is_front: bool,
    livery_key: str,
):
    """True 3D ~48-deg oblique far-side (north) crawler foot grounded behind the belly plane (NEVER on the roof!)."""
    dm = 0.72
    x1, y1 = x0 + w, y0 + h
    sep = darken(pal["major_sep"], dm)
    seam = darken(pal["seam"], dm)
    t_hi = darken(pal["track_hi"], dm)
    t_main = darken(pal["track_main"], dm)
    t_low = darken(pal["track_low"], dm)

    track_pts = [
        (x0 + 8.0, y0 + 20.0),
        (x1 - 8.0, y0 + 20.0),
        (x1, y0 + 44.0),
        (x1 - 12.0, y1),
        (x0 + 12.0, y1),
        (x0, y0 + 44.0),
    ]
    draw_beveled_plate(cv, track_pts, t_hi, t_main, t_low, sep, bevel=3.5, seam_w=2.0, add_alpha=True)

    for gx in np.linspace(x0 + 16.0, x1 - 24.0, 5):
        cv.fill_poly(rect_pts(gx, y1 - 2.0, gx + 8.0, y1 + 2.8), t_low, add_alpha=True)

    # Far roadwheels peeking in dark recess
    cv.fill_poly(chamfer_rect(x0 + 10.0, y0 + 38.0, x1 - 10.0, y1 - 8.0, 4.0), darken(pal["recess"], dm), add_alpha=False)
    for rx_f in (0.24, 0.50, 0.76):
        wx = x0 + rx_f * w
        cv.fill_circle(wx, y1 - 17.0, 8.5, darken(pal["metal_main"], dm), add_alpha=False)
        cv.fill_circle(wx, y1 - 17.0, 3.2, sep, add_alpha=False)

    f_hi = darken(pal["hull_hi"] if livery_key == "RedWhiteMecha" else pal["sec_hi"], dm)
    f_main = darken(pal["hull_main"] if livery_key == "RedWhiteMecha" else pal["sec_main"], dm)
    f_low = darken(pal["hull_low"] if livery_key == "RedWhiteMecha" else pal["sec_low"], dm)
    fender_pts = [
        (x0 + 10.0, y0),
        (x1 - 10.0, y0),
        (x1 + 2.0, y0 + 28.0),
        (x0 - 2.0, y0 + 28.0),
    ]
    draw_beveled_plate(cv, fender_pts, f_hi, f_main, f_low, sep, bevel=3.2, seam_w=1.8, add_alpha=True)

    if is_front:
        cap = [(x1 - 24.0, y0 + 1.0), (x1 - 10.0, y0 + 1.0), (x1 + 1.0, y0 + 27.0), (x1 - 20.0, y0 + 27.0)]
    else:
        cap = [(x0 + 10.0, y0 + 1.0), (x0 + 24.0, y0 + 1.0), (x0 + 20.0, y0 + 27.0), (x0 - 1.0, y0 + 27.0)]
    draw_beveled_plate(cv, cap, darken(pal["sec_hi"], dm), darken(pal["fender_tip"], dm), darken(pal["sec_low"], dm), seam, bevel=1.8, seam_w=1.5, add_alpha=False)


def draw_near_track_pod_east(
    cv: CanvasSS,
    x0: float,
    y0: float,
    w: float,
    h: float,
    pal: dict,
    is_front: bool,
    livery_key: str,
    hull_anchor: tuple[float, float],
):
    x1, y1 = x0 + w, y0 + h
    sep = pal["major_sep"]
    seam = pal["seam"]

    pod_joint = (x0 + (0.44 if is_front else 0.56) * w, y0 + 18.0)
    draw_swing_arm(cv, hull_anchor, pod_joint, 28.0, pal, depth_mul=0.95)

    track_pts = [
        (x0 + 8.0, y0 + 26.0),
        (x1 - 8.0, y0 + 26.0),
        (x1 + 3.0, y0 + 52.0),
        (x1 - 14.0, y1),
        (x0 + 14.0, y1),
        (x0 - 3.0, y0 + 52.0),
    ]
    draw_beveled_plate(cv, track_pts, pal["track_hi"], pal["track_main"], pal["track_low"], sep, bevel=4.5, seam_w=2.5, add_alpha=True)

    for gx in np.linspace(x0 + 18.0, x1 - 28.0, 6):
        cv.fill_poly(rect_pts(gx, y1 - 2.5, gx + 10.0, y1 + 3.6), pal["track_low"], add_alpha=True)

    bay_pts = [
        (x0 + 11.0, y0 + 48.0),
        (x1 - 11.0, y0 + 48.0),
        (x1 - 20.0, y1 - 10.0),
        (x0 + 20.0, y1 - 10.0),
    ]
    cv.fill_poly(bay_pts, pal["recess"], add_alpha=False)

    wy_top = y0 + 53.0
    wy_bot = y1 - 20.0
    wl_x = x0 + 23.0
    wr_x = x1 - 23.0
    r1_x = x0 + 0.30 * w
    r2_x = x0 + 0.50 * w
    r3_x = x0 + 0.70 * w

    beam = chamfer_rect(wl_x, wy_top + 2.0, wr_x, wy_bot - 3.0, 3.5)
    draw_beveled_plate(cv, beam, pal["metal_hi"], pal["metal_main"], pal["metal_low"], seam, bevel=2.0, seam_w=1.5, add_alpha=False)

    for wx, wy, wr in [
        (wl_x, wy_top, 12.0),
        (wr_x, wy_top, 13.0),
        (r1_x, wy_bot, 10.5),
        (r2_x, wy_bot, 10.5),
        (r3_x, wy_bot, 10.5),
    ]:
        cv.fill_circle(wx, wy, wr, pal["metal_low"], add_alpha=False)
        cv.fill_circle(wx, wy, wr * 0.72, pal["metal_hi"], add_alpha=False)
        cv.fill_circle(wx, wy, wr * 0.34, sep, add_alpha=False)

    fender_pts = [
        (x0 + 12.0, y0 + 2.0),
        (x1 - 10.0, y0 + 2.0),
        (x1 + 4.0, y0 + 31.0),
        (x1 - 4.0, y0 + 40.0),
        (x0 + 6.0, y0 + 40.0),
        (x0 - 3.0, y0 + 29.0),
    ]
    f_hi = pal["hull_hi"] if livery_key == "RedWhiteMecha" else pal["sec_hi"]
    f_main = pal["hull_main"] if livery_key == "RedWhiteMecha" else pal["sec_main"]
    f_low = pal["hull_low"] if livery_key == "RedWhiteMecha" else pal["sec_low"]
    f_mask = cv.make_poly_mask(fender_pts)
    draw_beveled_plate(cv, fender_pts, f_hi, f_main, f_low, sep, bevel=4.5, seam_w=2.3, add_alpha=True, record_tiers=True)

    if pal["camo"] is not None:
        c_band = [(x0 + 28, y0), (x0 + 82, y0), (x0 + 64, y0 + 42), (x0 + 12, y0 + 42)]
        cv.paint_camo_poly(c_band, pal["camo"]["dark" if is_front else "light"], f_mask)
    del f_mask

    if is_front:
        cap = [(x1 - 28.0, y0 + 3.0), (x1 - 10.0, y0 + 3.0), (x1 + 3.0, y0 + 31.0), (x1 - 5.0, y0 + 39.0), (x1 - 24.0, y0 + 39.0)]
    else:
        cap = [(x0 + 12.0, y0 + 3.0), (x0 + 30.0, y0 + 3.0), (x0 + 26.0, y0 + 39.0), (x0 + 6.0, y0 + 39.0), (x0 - 2.0, y0 + 29.0)]
    draw_beveled_plate(cv, cap, pal["sec_hi"], pal["fender_tip"], pal["sec_low"], seam, bevel=2.4, seam_w=1.7, add_alpha=False)

    px = x0 + (0.48 if is_front else 0.52) * w
    cv.fill_circle(px, y0 + 21.0, 7.8, pal["metal_main"], add_alpha=False)
    cv.fill_circle(px, y0 + 21.0, 3.5, sep, add_alpha=False)


def render_east(pal: dict, livery_key: str, stance: str = "braced") -> CanvasSS:
    cv = CanvasSS()
    moving = stance == "moving"

    # 1. Far-side (north) crawler track-feet:
    #    - moving: X-aligned with near-side feet (parallel straight ahead!)
    #    - braced: slightly splayed fore/aft outrigger stance peeking under front/rear belly
    if moving:
        draw_far_track_pod_east(cv, 54.0, 274.0, 152.0, 92.0, pal, is_front=False, livery_key=livery_key)
        draw_far_track_pod_east(cv, 294.0, 274.0, 152.0, 92.0, pal, is_front=True, livery_key=livery_key)
    else:
        draw_swing_arm(cv, (176.0, 274.0), (146.0, 286.0), 22.0, pal, depth_mul=0.72)
        draw_swing_arm(cv, (356.0, 274.0), (386.0, 286.0), 22.0, pal, depth_mul=0.72)
        draw_far_track_pod_east(cv, 76.0, 270.0, 144.0, 92.0, pal, is_front=False, livery_key=livery_key)
        draw_far_track_pod_east(cv, 322.0, 270.0, 144.0, 92.0, pal, is_front=True, livery_key=livery_key)

    # 2. Lower armored chassis with low-slung tank posture & sculpted ground-clearance belly arch
    lower_hull = [
        (66, 192), (134, 152),
        (376, 152), (448, 206),
        (464, 266), (436, 306),
        (356, 310), (312, 290),
        (188, 290), (144, 310),
        (68, 294), (54, 240),
    ]
    draw_beveled_plate(cv, lower_hull, pal["sec_hi"], pal["sec_main"], pal["sec_low"], pal["major_sep"], bevel=6.0, seam_w=2.5, add_alpha=True)

    # Rear engine exhaust louver grille + red tail light + rear tow shackle (matching _north!)
    cv.fill_poly(chamfer_rect(68.0, 218.0, 102.0, 270.0, 3.0), pal["recess"], add_alpha=False)
    for gy in (227.0, 238.0, 249.0, 260.0):
        cv.fill_poly(rect_pts(72.0, gy - 1.6, 98.0, gy + 1.6), pal["metal_low"], add_alpha=False)
    cv.fill_poly(rect_pts(64.0, 274.0, 74.0, 281.0), pal["tail_light"], add_alpha=False)
    rear_tow = chamfer_rect(44.0, 256.0, 62.0, 276.0, 3.0)
    draw_beveled_plate(cv, rear_tow, pal["metal_hi"], pal["metal_main"], pal["metal_low"], pal["major_sep"], bevel=2.0, seam_w=1.9, add_alpha=True)

    # 3. Broad 3/4 Top-Oblique Faceted Pillbox Casemate
    # Clean sloped upper glacis above visor (matching _south 100% — NO ERA blocks on top of the upper glacis!)
    moat_east = [
        (139, 121), (339, 121),
        (408, 162), (438, 212),
        (416, 276), (348, 292),
        (134, 292), (99, 256),
        (101, 170),
    ]
    cv.fill_poly(moat_east, pal["major_sep"], add_alpha=False)

    casemate_east = [
        (142, 120), (336, 120),
        (404, 160), (432, 208),
        (412, 270), (345, 286),
        (135, 286), (104, 252),
        (106, 168),
    ]
    casemate_mask = cv.make_poly_mask(casemate_east)
    draw_beveled_plate(cv, casemate_east, pal["hull_hi"], pal["hull_main"], pal["hull_low"], pal["major_sep"], bevel=10.5, seam_w=2.7, add_alpha=True, record_tiers=True)

    roof_deck = [
        (142, 120), (336, 120),
        (372, 214), (142, 214),
        (106, 176),
    ]
    cv.fill_poly(roof_deck, pal["hull_hi"], add_alpha=False, clip_mask=casemate_mask, tier_val=0)

    upper_glacis_east = [
        (336, 120), (404, 160),
        (432, 208), (372, 214),
    ]
    cv.fill_poly(upper_glacis_east, pal["hull_main"], add_alpha=False, clip_mask=casemate_mask, tier_val=1)

    lower_side_plane = [
        (104, 214), (372, 214),
        (432, 208), (412, 270),
        (345, 286), (135, 286),
        (104, 252),
    ]
    cv.fill_poly(lower_side_plane, pal["hull_low"], add_alpha=False, clip_mask=casemate_mask, tier_val=2)

    cv.stroke_poly([(176, 214), (176, 284)], pal["seam"], 1.8, closed=False, add_alpha=False)
    cv.stroke_poly([(324, 214), (334, 284)], pal["seam"], 1.8, closed=False, add_alpha=False)

    camo_east = [
        ("dark", [(104, 158), (206, 120), (186, 224), (116, 254)]),
        ("light", [(248, 120), (338, 120), (314, 214), (232, 202)]),
        ("dark", [(332, 162), (428, 184), (414, 268), (318, 284)]),
        ("light", [(172, 214), (254, 210), (238, 286), (154, 286)]),
    ]
    apply_camo_list(cv, pal, casemate_mask, camo_east)
    del casemate_mask

    cv.stroke_poly([(108, 178), (142, 214), (372, 214), (428, 208)], pal["seam"], 2.0, closed=False, add_alpha=False)
    cv.stroke_poly([(336, 122), (372, 214)], pal["seam"], 1.8, closed=False, add_alpha=False)

    if livery_key == "RedWhiteMecha":
        chev_e = [(148, 124), (204, 124), (178, 168), (132, 168)]
        draw_beveled_plate(cv, chev_e, pal["sec_hi"], pal["sec_main"], pal["sec_low"], pal["seam"], bevel=2.2, seam_w=1.7, add_alpha=False)
    else:
        st = [(378, 176), (392, 183), (378, 190), (378, 185), (385, 183), (378, 181)]
        cv.fill_poly(st, pal["stencil"], add_alpha=False)

    # Exact match with PikemanHullWorker.Socket(East): cx=244, cy=166
    draw_turret_ring(cv, 244.0, 166.0, 72.0, 44.0, pal, rot_deg=-90.0)

    # 4. Orthographically Consistent 3-Zone ERA Belt along y~250 (exact 1:1 match with _south & _north!)
    draw_era_rack(cv, 140.0, 250.0, count=2, brick_w=17.5, brick_h=32.0, deg=0.0, pal=pal, gap=1.5, depth_mul=0.92)
    draw_era_rack(cv, 250.0, 250.0, count=3, brick_w=36.0, brick_h=34.0, deg=0.0, pal=pal, gap=1.8)
    draw_era_rack(cv, 368.0, 250.0, count=3, brick_w=18.0, brick_h=32.0, deg=0.0, pal=pal, gap=1.5, depth_mul=0.96)

    # 5. Hooded Front Bunker Observation Casemate Window facing +x right (co-planar in height with front-cheek ERA!)
    visor_box = [
        (408, 228), (458, 228),
        (462, 268), (408, 270),
    ]
    draw_beveled_plate(cv, visor_box, pal["sec_hi"], pal["sec_main"], pal["sec_low"], pal["major_sep"], bevel=3.0, seam_w=2.4, add_alpha=True)

    visor_brow = [
        (402, 210), (460, 216),
        (466, 232), (404, 232),
    ]
    draw_beveled_plate(cv, visor_brow, pal["hull_hi"], pal["hull_main"], pal["hull_low"], pal["major_sep"], bevel=3.4, seam_w=2.2, add_alpha=True)

    cv.fill_poly([(413, 236), (455, 236), (457, 257), (413, 257)], pal["recess"], add_alpha=False)
    cv.fill_poly([(416, 239), (453, 239), (454, 254), (416, 254)], pal["visor_deep"], add_alpha=False)
    cv.fill_poly([(417, 241), (452, 241), (453, 252), (417, 252)], pal["visor_main"], add_alpha=False)
    cv.fill_poly([(418, 240), (444, 240), (440, 245), (418, 245)], pal["visor_hi"], add_alpha=False)
    cv.fill_poly(rect_pts(435.0, 237.0, 438.5, 256.0), pal["recess"], add_alpha=False)

    cv.fill_poly(rect_pts(440.0, 272.0, 449.0, 278.0), pal["stencil"], add_alpha=False)
    front_tow = chamfer_rect(450.0, 278.0, 472.0, 298.0, 3.0)
    draw_beveled_plate(cv, front_tow, pal["metal_hi"], pal["metal_main"], pal["metal_low"], pal["major_sep"], bevel=2.0, seam_w=1.9, add_alpha=True)

    # 6. Near-side Low-Slung Crawler Track-Feet (wide braced stance vs parallel X-aligned rolling stance)
    if moving:
        draw_near_track_pod_east(cv, 48.0, 300.0, 162.0, 106.0, pal, is_front=False, livery_key=livery_key, hull_anchor=(156.0, 286.0))
        draw_near_track_pod_east(cv, 290.0, 300.0, 162.0, 106.0, pal, is_front=True, livery_key=livery_key, hull_anchor=(342.0, 286.0))
    else:
        draw_near_track_pod_east(cv, 38.0, 300.0, 166.0, 106.0, pal, is_front=False, livery_key=livery_key, hull_anchor=(158.0, 286.0))
        draw_near_track_pod_east(cv, 292.0, 300.0, 166.0, 106.0, pal, is_front=True, livery_key=livery_key, hull_anchor=(340.0, 286.0))

    return cv

# ---------------------------------------------------------------------------
# True-DMS Outer Black Contour, Smart Concave Gap Protection & Downsampling
# ---------------------------------------------------------------------------


def finalize_sprite(cv: CanvasSS) -> tuple[Image.Image, dict]:
    fg_ss = cv.alpha >= 128

    dist_out = distance_transform_edt(~fg_ss)
    open_bg_seed = dist_out >= (CONCAVE_GAP_PROTECT_PX * K)
    dist_to_open_bg = distance_transform_edt(~open_bg_seed)

    eff_outline_ss = np.where(
        dist_to_open_bg <= ((CONCAVE_GAP_PROTECT_PX + OUTER_OUTLINE_PX) * K),
        OUTER_OUTLINE_PX * K,
        OUTER_OUTLINE_PX * 0.56 * K,
    )

    dist_in = distance_transform_edt(fg_ss)
    outer_band = (~fg_ss) & (dist_out <= eff_outline_ss)
    inner_rim = fg_ss & (dist_in <= (1.45 * K))

    total_mask_ss = fg_ss | outer_band
    rgb_ss = cv.rgb.copy()
    interior_mask = fg_ss & (~inner_rim)
    too_dark = interior_mask & (rgb_ss.max(axis=2) < 22)
    if np.any(too_dark):
        rgb_ss[too_dark] = (26, 28, 31)

    rgb_ss[outer_band | inner_rim] = (0, 0, 0)
    rgb_ss[~total_mask_ss] = (0, 0, 0)

    del dist_out, open_bg_seed, dist_to_open_bg, eff_outline_ss, dist_in

    alpha_f = total_mask_ss.astype(np.float32).reshape(OUT_SIZE, K, OUT_SIZE, K).mean(axis=(1, 3))
    rgb_f = rgb_ss.astype(np.float32).reshape(OUT_SIZE, K, OUT_SIZE, K, 3).mean(axis=(1, 3))

    out_a = np.clip(np.rint(alpha_f * 255.0), 0, 255).astype(np.uint8)
    out_rgb = np.zeros((OUT_SIZE, OUT_SIZE, 3), dtype=np.uint8)

    opaque = out_a == 255
    if np.any(opaque):
        out_rgb[opaque] = np.clip(np.rint(rgb_f[opaque]), 0, 255).astype(np.uint8)

    dist_opaque_in = distance_transform_edt(opaque)
    deep_interior_black = opaque & (dist_opaque_in > 6.5) & (out_rgb.max(axis=2) == 0)
    if np.any(deep_interior_black):
        out_rgb[deep_interior_black] = (28, 31, 34)

    rgba = np.dstack([out_rgb, out_a])
    im = Image.fromarray(rgba, mode="RGBA")
    metrics = compute_metrics(rgba)
    return im, metrics


def compute_metrics(rgba: np.ndarray) -> dict:
    rgb = rgba[:, :, :3]
    a = rgba[:, :, 3]
    trans = a == 0
    semi = (a > 0) & (a < 255)
    opaque = a == 255

    trans_rgb_nonzero = int(np.any(rgb[trans] != 0, axis=1).sum()) if np.any(trans) else 0
    semi_nonblack = int(np.any(rgb[semi] != 0, axis=1).sum()) if np.any(semi) else 0

    dist_in = distance_transform_edt(opaque)
    pure_black_opaque = opaque & (rgb.max(axis=2) == 0)
    interior_pure_black = int((pure_black_opaque & (dist_in > 6.5)).sum())
    max_black_depth = float(dist_in[pure_black_opaque].max()) if np.any(pure_black_opaque) else 0.0

    ys, xs = np.where(a > 0)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)]

    _, cc_gt0 = label(a > 0)
    _, cc_ge128 = label(a >= 128)

    colored = opaque & (rgb.max(axis=2) > 15)
    lum = 0.2126 * rgb[colored, 0] + 0.7152 * rgb[colored, 1] + 0.0722 * rgb[colored, 2]
    lum_median = round(float(np.median(lum)), 2) if lum.size else 0.0

    pil_im = Image.fromarray(rgba, mode="RGBA")
    optic_counts = {}
    for sz in (154, 96, 64):
        sm = np.array(pil_im.resize((sz, sz), Image.Resampling.LANCZOS))
        sr, sg, sb, sa = sm[:, :, 0].astype(int), sm[:, :, 1].astype(int), sm[:, :, 2].astype(int), sm[:, :, 3].astype(int)
        vis_px = int(((sa >= 128) & (((sb - sr) >= 28) | ((sg - sr) >= 28))).sum())
        optic_counts[f"visor_px_{sz}"] = vis_px

    assert trans_rgb_nonzero == 0, f"trans_rgb_nonzero={trans_rgb_nonzero}"
    assert semi_nonblack == 0, f"semi_nonblack={semi_nonblack}"
    assert interior_pure_black == 0, f"interior_pure_black={interior_pure_black}"
    assert cc_ge128 == 1, f"Disconnected components cc_ge128={cc_ge128}"

    return {
        "canvas": [OUT_SIZE, OUT_SIZE],
        "bbox": bbox,
        "opaque_px": int(opaque.sum()),
        "semi_px": int(semi.sum()),
        "trans_rgb_nonzero": trans_rgb_nonzero,
        "semi_nonblack": semi_nonblack,
        "interior_pure_black": interior_pure_black,
        "max_black_depth_px": round(max_black_depth, 3),
        "cc_alpha_gt_0": int(cc_gt0),
        "cc_alpha_ge_128": int(cc_ge128),
        "colored_luma_median": lum_median,
        **optic_counts,
    }


# ---------------------------------------------------------------------------
# Showcase, DMS/Cinders Comparison & 3x Close-Up Boards
# ---------------------------------------------------------------------------


def load_font(size: int, bold: bool = False):
    candidates = (
        [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\consolab.ttf"]
        if bold
        else [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\consola.ttf"]
    )
    for p in candidates:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def paste_centered(dst: Image.Image, src: Image.Image, box: tuple[int, int, int, int], target_px: int | None = None):
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    if target_px is not None:
        im = src.resize((target_px, target_px), Image.Resampling.LANCZOS)
    else:
        s = min((bw - 16) / src.width, (bh - 16) / src.height)
        im = src.resize((max(1, int(round(src.width * s))), max(1, int(round(src.height * s)))), Image.Resampling.LANCZOS)
    px = x0 + (bw - im.width) // 2
    py = y0 + (bh - im.height) // 2
    dst.paste(im, (px, py), im)


def build_showcase_multibg(sprites: dict[tuple[str, str], Image.Image], out_path: Path):
    f_title = load_font(20, bold=True)
    f_sub = load_font(14, bold=True)
    f_lbl = load_font(13, bold=False)

    terrains = [
        ("RimWorld 泥地地表", (76, 67, 56)),
        ("RimWorld 板岩地砖", (56, 60, 65)),
        ("RimWorld 荒漠沙地", (146, 130, 102)),
        ("RimWorld 极地雪原", (196, 204, 210)),
    ]

    W = 1640
    H = 92 + len(LIVERIES) * 290
    board = Image.new("RGB", (W, H), (30, 33, 37))
    dr = ImageDraw.Draw(board)
    dr.text((24, 18), "工业风机械蝎蝽 (Mech_Pikeman Carbon Final) · 4 涂装 × 3 朝向多地形与实机缩放总览板", fill=(238, 242, 246), font=f_title)
    dr.text((24, 50), "512×512 RGBA | 真环世界 ~45° 俯斜视三向正交统一 | 紧凑拼接坦克爆反阵列 (ERA) + 四角独立三负重轮履带足 + 遮阳碉堡观察窗", fill=(168, 176, 186), font=f_lbl)

    for row_idx, (liv_key, liv_cn, liv_en) in enumerate(LIVERIES):
        ry0 = 84 + row_idx * 290
        bg_name, bg_col = terrains[row_idx % len(terrains)]
        txt_col = (28, 32, 36) if row_idx == 3 else (238, 242, 246)
        dr.rectangle([20, ry0, W - 20, ry0 + 276], fill=bg_col, outline=(88, 94, 102), width=2)
        dr.text((34, ry0 + 10), f"{row_idx + 1}. {liv_cn} ({liv_en})  —  背景：{bg_name}", fill=txt_col, font=f_sub)

        for oi, ori in enumerate(ORIENTATIONS):
            tx0 = 34 + oi * 252
            ty0 = ry0 + 38
            dr.rectangle([tx0, ty0, tx0 + 236, ty0 + 226], outline=(105, 110, 118), width=1)
            paste_centered(board, sprites[(liv_key, ori)], (tx0, ty0 + 16, tx0 + 236, ty0 + 224), target_px=208)
            dr.text((tx0 + 8, ty0 + 4), f"_{ori} (512→208px)", fill=txt_col, font=f_lbl)

        sx0 = 808
        for ti, (tname, tcol) in enumerate(terrains):
            bx0 = sx0 + ti * 200
            by0 = ry0 + 38
            dr.rectangle([bx0, by0, bx0 + 190, by0 + 226], fill=tcol, outline=(100, 106, 114), width=1)
            t_fg = (28, 32, 36) if ti >= 2 else (235, 239, 244)
            dr.text((bx0 + 6, by0 + 4), tname.replace("RimWorld ", ""), fill=t_fg, font=f_lbl)
            paste_centered(board, sprites[(liv_key, "south")], (bx0 + 2, by0 + 22, bx0 + 126, by0 + 150), target_px=122)
            paste_centered(board, sprites[(liv_key, "east")], (bx0 + 118, by0 + 28, bx0 + 188, by0 + 118), target_px=72)
            paste_centered(board, sprites[(liv_key, "south")], (bx0 + 122, by0 + 132, bx0 + 186, by0 + 218), target_px=64)
            dr.text((bx0 + 8, by0 + 204), "122px(实机) / 72 / 64px", fill=t_fg, font=f_lbl)

    board.save(out_path, format="PNG", optimize=True)


def build_dms_cinders_lineup(sprites: dict[tuple[str, str], Image.Image], out_path: Path):
    f_title = load_font(20, bold=True)
    f_sub = load_font(14, bold=True)
    f_lbl = load_font(12, bold=False)

    W, H = 1620, 980
    board = Image.new("RGB", (W, H), (34, 37, 42))
    dr = ImageDraw.Draw(board)
    dr.text((24, 16), "真 DMS / Cinders 官方机兵同框风格对齐板 Final (Style & 3/4 Perspective Alignment)", fill=(238, 242, 246), font=f_title)
    dr.text((24, 46), "上排：DMS Core 1.7 与 Cinders 原版履带/圆堡/爆反机兵参考（仅本地校样） ｜ 下排：星际茶餐厅工业风机械蝎蝽 Final 四涂装实机同尺寸并置", fill=(170, 178, 188), font=f_lbl)

    ref_tiles = [
        ("DMS geochelone_south", REF_ROOT / "DMS-Core/1.7/Textures/Things/Automatroid/geochelone_south.png"),
        ("DMS geochelone_east", REF_ROOT / "DMS-Core/1.7/Textures/Things/Automatroid/geochelone_east.png"),
        ("DMS killdozer_ERA_south", REF_ROOT / "DMS-Core/1.7/Textures/Things/Automatroid/killdozer_ERA_south.png"),
        ("DMS killdozer_ERA_east", REF_ROOT / "DMS-Core/1.7/Textures/Things/Automatroid/killdozer_ERA_east.png"),
        ("Cinders erodedKrepost_south", REF_ROOT / "Cinders-of-the-Embergarden/Textures/Things/Pawn/Mech/erodedKrepost_south.png"),
        ("Cinders WarAttacker_east", REF_ROOT / "Cinders-of-the-Embergarden/Textures/Things/Pawn/Mech/WarAttacker_east.png"),
    ]

    dr.rectangle([20, 78, W - 20, 360], fill=(72, 65, 55), outline=(96, 102, 110), width=2)
    dr.text((32, 86), "官方基准：DMS Core 1.7 (geochelone / killdozer_ERA) & Cinders (erodedKrepost / WarAttacker_east)", fill=(240, 242, 245), font=f_sub)
    for i, (lbl, p) in enumerate(ref_tiles):
        tx0 = 32 + i * 260
        ty0 = 114
        dr.rectangle([tx0, ty0, tx0 + 246, ty0 + 232], fill=(64, 58, 49), outline=(100, 95, 86))
        if p.exists():
            with Image.open(p) as rim:
                paste_centered(board, rim.convert("RGBA"), (tx0, ty0 + 18, tx0 + 246, ty0 + 228))
        dr.text((tx0 + 8, ty0 + 4), lbl, fill=(232, 236, 240), font=f_lbl)

    dr.rectangle([20, 378, W - 20, 960], fill=(68, 62, 53), outline=(96, 102, 110), width=2)
    dr.text((32, 386), "本案产出：工业风机械蝎蝽 Final (Mech_Pikeman Carbon) — 4 种涂装 × (_south / _east / _north) 同场检视", fill=(240, 242, 245), font=f_sub)

    for li, (liv_key, liv_cn, _) in enumerate(LIVERIES):
        cx0 = 32 + li * 392
        dr.rectangle([cx0, 418, cx0 + 378, 944], fill=(58, 61, 66) if li % 2 else (73, 66, 56), outline=(106, 112, 120))
        dr.text((cx0 + 10, 426), f"{liv_cn} ({liv_key})", fill=(240, 244, 248), font=f_sub)
        paste_centered(board, sprites[(liv_key, "south")], (cx0 + 8, 452, cx0 + 370, 686), target_px=226)
        dr.text((cx0 + 14, 456), "_south", fill=(200, 208, 216), font=f_lbl)
        paste_centered(board, sprites[(liv_key, "east")], (cx0 + 6, 694, cx0 + 190, 936), target_px=176)
        dr.text((cx0 + 12, 698), "_east", fill=(200, 208, 216), font=f_lbl)
        paste_centered(board, sprites[(liv_key, "north")], (cx0 + 190, 694, cx0 + 372, 936), target_px=176)
        dr.text((cx0 + 196, 698), "_north", fill=(200, 208, 216), font=f_lbl)

    board.save(out_path, format="PNG", optimize=True)


def build_detail_closeups(sprites: dict[tuple[str, str], Image.Image], out_path: Path):
    f_title = load_font(20, bold=True)
    f_sub = load_font(14, bold=True)
    f_lbl = load_font(12, bold=False)

    W, H = 1560, 940
    board = Image.new("RGB", (W, H), (30, 33, 37))
    dr = ImageDraw.Draw(board)
    dr.text((24, 16), "工业风机械蝎蝽 Final · 3× 像素级局部结构特写质检板 (Nearest-Neighbor Pixel Audit)", fill=(238, 242, 246), font=f_title)
    dr.text((24, 46), "检验项：紧凑无浮空坦克爆反阵列 (ERA) ｜ 遮阳窄缝碉堡三格观察窗 ｜ _east 外八字北翼远足 + 拱形腹甲 + 三负重轮 ｜ 零杂线红白肩甲", fill=(170, 178, 188), font=f_lbl)

    crops = [
        ("1. 黑铁 _south：窄缝碉堡观察窗 + 紧凑双颊爆反装甲架", ("BlackIron", "south"), (126, 290, 386, 434)),
        ("2. 军绿迷彩 _east：干净圆堡斜顶 + 3/4 椭圆座圈 + 侧裙与贴坡爆反", ("GreenCamo", "east"), (100, 92, 474, 304)),
        ("3. 沙漠迷彩 _east：远近四履带足接地错位 + 低矮重坦悬挂台车", ("DesertCamo", "east"), (36, 280, 466, 436)),
        ("4. 红白机甲风 _south：零穿线红V肩甲 + 12面圆堡与武器座圈", ("RedWhiteMecha", "south"), (102, 98, 410, 288)),
        ("5. 红白机甲风 _north：红白对称尾舱、双百叶格栅与后双联爆反", ("RedWhiteMecha", "north"), (128, 300, 384, 436)),
        ("6. 红白机甲风 _east：翠青机甲观察窗、贴坡前爆反与前履带足", ("RedWhiteMecha", "east"), (264, 96, 480, 436)),
    ]

    COLS = 3
    CW, CH = 496, 412
    for idx, (title, key, crop_box) in enumerate(crops):
        r, c = divmod(idx, COLS)
        x0 = 24 + c * (CW + 12)
        y0 = 82 + r * (CH + 16)
        dr.rectangle([x0, y0, x0 + CW, y0 + CH], fill=(64, 60, 53), outline=(104, 110, 118), width=2)
        dr.text((x0 + 10, y0 + 8), title, fill=(238, 242, 246), font=f_sub)
        sub = sprites[key].crop(crop_box)
        zoom = sub.resize((sub.width * 3, sub.height * 3), Image.Resampling.NEAREST)
        if zoom.width > CW - 16 or zoom.height > CH - 46:
            s = min((CW - 16) / sub.width, (CH - 46) / sub.height)
            zoom = sub.resize((int(round(sub.width * s)), int(round(sub.height * s))), Image.Resampling.NEAREST)
        px = x0 + (CW - zoom.width) // 2
        py = y0 + 36 + (CH - 42 - zoom.height) // 2
        board.paste(zoom, (px, py), zoom)

    board.save(out_path, format="PNG", optimize=True)


# ---------------------------------------------------------------------------
# Main Pipeline & Cross-Process Determinism Verification
# ---------------------------------------------------------------------------


def build_dual_stance_board(
    sprites_braced: dict[tuple[str, str], Image.Image],
    sprites_moving: dict[tuple[str, str], Image.Image],
    out_path: Path,
):
    f_title = load_font(20, bold=True)
    f_sub = load_font(14, bold=True)
    f_lbl = load_font(12, bold=False)

    terrains = [
        ("RimWorld 板岩地砖", (56, 60, 65)),
        ("RimWorld 泥地地表", (76, 67, 56)),
        ("RimWorld 荒漠沙地", (146, 130, 102)),
        ("RimWorld 极地雪原", (196, 204, 210)),
    ]

    W = 1660
    H = 92 + len(LIVERIES) * 282
    board = Image.new("RGB", (W, H), (28, 31, 35))
    dr = ImageDraw.Draw(board)
    dr.text((24, 16), "扬子龟 (IndustrialPikeman) · 静止八字驻定态 vs 行进四足平行态 & 正侧视爆反/观察窗对齐总览板", fill=(238, 242, 246), font=f_title)
    dr.text((24, 48), "静止/开火：四足八字外展抓地抗后坐力 ｜ 行进中：四足自动转正 0° 共轨平行推进 ｜ 正/侧/背三视图观察窗与 3+3+2 爆反腰线 1:1 严格对齐", fill=(168, 176, 186), font=f_lbl)

    for row_idx, (liv_key, liv_cn, liv_en) in enumerate(LIVERIES):
        ry0 = 84 + row_idx * 282
        bg_name, bg_col = terrains[row_idx]
        txt_col = (26, 30, 34) if row_idx >= 2 else (238, 242, 246)
        dr.rectangle([20, ry0, W - 20, ry0 + 268], fill=bg_col, outline=(88, 94, 102), width=2)
        dr.text((32, ry0 + 8), f"{row_idx + 1}. {liv_cn} ({liv_en})  —  {bg_name}", fill=txt_col, font=f_sub)

        cols = [
            ("静止驻定 _south", sprites_braced[(liv_key, "south")]),
            ("行进平行 _Moving_south", sprites_moving[(liv_key, "south")]),
            ("静止驻定 _east (爆反对齐)", sprites_braced[(liv_key, "east")]),
            ("行进平行 _Moving_east", sprites_moving[(liv_key, "east")]),
            ("静止驻定 _north", sprites_braced[(liv_key, "north")]),
            ("行进平行 _Moving_north", sprites_moving[(liv_key, "north")]),
        ]
        for ci, (clbl, cim) in enumerate(cols):
            tx0 = 32 + ci * 266
            ty0 = ry0 + 36
            dr.rectangle([tx0, ty0, tx0 + 254, ty0 + 222], outline=(105, 110, 118), width=1)
            paste_centered(board, cim, (tx0, ty0 + 18, tx0 + 254, ty0 + 220), target_px=196)
            dr.text((tx0 + 8, ty0 + 4), clbl, fill=txt_col, font=f_lbl)

    board.save(out_path, format="PNG", optimize=True)


def build_all(out_root: Path, textures_only: bool = False) -> dict:
    final_dir = out_root / "final"
    final_dir.mkdir(parents=True, exist_ok=True)

    render_fns = {
        "south": render_south,
        "north": render_north,
        "east": render_east,
    }

    sprites: dict[tuple[str, str], Image.Image] = {}
    sprites_moving: dict[tuple[str, str], Image.Image] = {}
    metrics_report: dict[str, dict] = {}

    for stance in STANCES:
        for liv_key, liv_cn, liv_en in LIVERIES:
            pal = PALETTES[liv_key]
            for ori in ORIENTATIONS:
                suffix = "_Moving" if stance == "moving" else ""
                fname = f"MechPikeman_{liv_key}{suffix}_{ori}.png"
                fpath = final_dir / fname
                cv = render_fns[ori](pal, liv_key, stance=stance)
                im, m = finalize_sprite(cv)
                del cv
                gc.collect()
                im.save(fpath, format="PNG", optimize=False, compress_level=9)
                raw = fpath.read_bytes()
                m["file"] = f"final/{fname}"
                m["livery"] = liv_key
                m["livery_cn"] = liv_cn
                m["stance"] = stance
                m["orientation"] = ori
                m["bytes"] = len(raw)
                m["sha256"] = hashlib.sha256(raw).hexdigest()
                if stance == "moving":
                    sprites_moving[(liv_key, ori)] = im
                else:
                    sprites[(liv_key, ori)] = im
                metrics_report[fname] = m

    alpha_consistency = {}
    for stance, sp_map in [("braced", sprites), ("moving", sprites_moving)]:
        for ori in ORIENTATIONS:
            ref_a = np.array(sp_map[(LIVERIES[0][0], ori)])[:, :, 3]
            same = all(
                np.array_equal(ref_a, np.array(sp_map[(lk, ori)])[:, :, 3])
                for lk, _, _ in LIVERIES[1:]
            )
            assert same, f"Alpha mismatch across liveries on {stance} _{ori}"
            alpha_consistency[f"{stance}_{ori}"] = True

    metrics_payload = {
        "generator": "generate_mech_pikeman_carbon.py",
        "version": "v4-dual-stance",
        "canvas_size": [OUT_SIZE, OUT_SIZE],
        "supersample_factor": K,
        "outer_outline_px": OUTER_OUTLINE_PX,
        "alpha_consistent_across_liveries": alpha_consistency,
        "sprites": metrics_report,
    }
    (out_root / "texture_metrics.json").write_text(
        json.dumps(metrics_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    if not textures_only:
        build_showcase_multibg(sprites, out_root / "Pikeman_Showcase_MultiBG.png")
        build_dms_cinders_lineup(sprites, out_root / "Pikeman_DMS_Cinders_Lineup.png")
        build_detail_closeups(sprites, out_root / "Pikeman_Detail_Closeups.png")
        build_dual_stance_board(sprites, sprites_moving, out_root / "Pikeman_DualStance_Showcase.png")

    return metrics_payload


def run_determinism_check(script_path: Path, main_out: Path) -> dict:
    hashes_main = {}
    for p in sorted((main_out / "final").glob("*.png")):
        hashes_main[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()

    with tempfile.TemporaryDirectory(prefix="pikeman_det_") as tmp:
        tmp_dir = Path(tmp)
        isolated_script = tmp_dir / script_path.name
        isolated_script.write_bytes(script_path.read_bytes())
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = "4099"
        res = subprocess.run(
            [sys.executable, "-B", str(isolated_script), "--textures-only", "--out-dir", str(tmp_dir)],
            capture_output=True,
            text=True,
            env=env,
            timeout=180,
        )
        assert res.returncode == 0, f"Isolated run failed: {res.stderr}"
        hashes_iso = {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((tmp_dir / "final").glob("*.png"))
        }

    assert hashes_main == hashes_iso, "Determinism SHA256 mismatch!"
    det = {
        "verified": True,
        "python": platform.python_version(),
        "pillow": PIL.__version__,
        "numpy": np.__version__,
        "opencv": cv2.__version__,
        "isolated_hashseed": "4099",
        "sprite_count": len(hashes_main),
        "sha256": hashes_main,
    }
    (main_out / "determinism_report.json").write_text(
        json.dumps(det, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return det


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=ROOT)
    ap.add_argument("--textures-only", action="store_true")
    ap.add_argument("--skip-det", action="store_true")
    args = ap.parse_args()

    build_all(args.out_dir, textures_only=args.textures_only)
    if not args.textures_only and not args.skip_det:
        run_determinism_check(Path(__file__).resolve(), args.out_dir)


if __name__ == "__main__":
    main()
