"""CS/LR49 9mm Integrally Suppressed Sniper Rifle — Oracle Carbon Final (High-Contrast Cylindrical).

RimWorld 1.7 / Dead Man's Switch (DMS) Native-Style 512x512 RGBA Weapon Sprites.

Design Synthesis (Carbon Final — Silky Cylindrical Volume + Wide Dynamic Range):
  1. Best-of-Both-Worlds Cylindrical Metalwork (Silky Smooth + Wide Tonal Span):
     - Integral 9mm circular suppressor, wrapped dual muzzle ring grooves,
       protruding gas-regulator plug, LongScope tube / ocular / zoom collar /
       conical objective bell / vertical elevation turret, ShortScope ocular /
       rounded tubular housing / elevation knobs, and forward-folded bipod
       tubes / locking collar / inner rod / rubber pod use an analytic C-infinity
       satin-gunmetal cylinder BRDF on the 8x float32 subpixel lattice.
     - Widened luminance span (~37..112 on suppressor, 75-level dynamic range
       with grounded ~68 dark-gunsteel median, +21 top-tangent 3D roll-off,
       spirited upper-quarter satin highlight ribbon, deep core shadow, and
       subtle +3 underside bounce wrap) — eliminating both hexagonal hard bands
       AND pale/washed-out mid-grey flatness.
  2. Crisp Planar Structural Depth & Anti-Chalky Military Finishes:
     - Flat surfaces (receiver, magazine, handguard side wall, rubber buttpad)
       stay clean and free of artificial vertical/horizontal facet creases while
       restoring strong structural value separation between top 45-deg machined
       chamfers, main armor coat, deepened lower receiver, and grounded stock
       underside / magwell / waffle-pocket shadows.
     - All 3 finishes (TacticalBlack, OliveTactical, DesertTan) are calibrated
       with rich shadow anchors and high-chroma midtones (avoiding greyed-out
       black iron or chalky/pinkish olive & sand).
  3. Preserved Geometric Fidelity & RimWorld / DMS Hard QA Guarantees:
     - Exact 90-degree orthographic CAD 04 registration (x = 20.0..492.0),
       exact 84.2000 px 90-degree rigid-body folded bipod with 4-6 px pure
       alpha == 0 gap below the suppressor, ~6 px bold DMS outer black contour,
       strict black-matted AA (semi_nonblack == 0, trans_rgb_nonzero == 0),
       deep_black_interior_px == 0, and byte-exact multi-process determinism.

Usage:
    python -B generate_cslr49_carbon.py
    python -B generate_cslr49_carbon.py --textures-only
    python -B generate_cslr49_carbon.py --verify-determinism
"""

from __future__ import annotations

import argparse
from functools import lru_cache
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)

SCRIPT = Path(__file__).resolve()
ROOT = SCRIPT.parent
FINAL_DIR = ROOT / "final"
PREV_PALE_DIR = ROOT / "prev_round_pale"
ARCHIVE_HEX_DIR = ROOT.parent.parent / "archive" / "cslr49_carbon_prev"

REFS_DIR = ROOT.parent / "cslr49_refs"
ASTRA_DIR = ROOT.parent / "cslr49_astra"
NEON_DIR = ROOT.parent / "cslr49_neon"
DMS_WEAPONS_DIR = Path(r"G:\dev\starcct\Ref\DMS-Core\1.7\Textures\Things\Weapons")
STARCCT_WEAPONS_DIR = Path(r"G:\dev\starcct\Textures\Things\Item\Equipment\WeaponRanged")

# Canvas & 8x Supersampled Band Lattice
N = 512
SS = 8
TRIM = 134  # Vertical band [134..378] -> 244 px height (1952 subpixels)
H = (N - 2 * TRIM) * SS
W = N * SS

# Master Affine Mapping from CAD Frame 04 (x_src 18..1568 -> x_512 20..492)
S = 472.0 / 1550.0
ORIGIN = np.array([793.0, 446.5], dtype=np.float64)
CENTRE = np.array([256.0, 256.0 - TRIM], dtype=np.float64)

# DMS-Calibrated Outline Radii (in 512px canvas units)
OUTLINE_OUTER = 5.85     # Bold True-DMS outer black contour (~6px solid straight edge)
OUTLINE_CUTOUT = 1.75    # Crisp internal aperture rim (scope window & trigger guard)
OUTLINE_TRIGGER = 1.10   # Trigger blade rim inside guard aperture
AA_HALF = 0.50           # 1px crisp antialiasing ramp

# Rigid-Body Bipod Kinematic Constants (512px canvas coordinates, excluding black outline)
LEG_LEN = 84.20
PIVOT = np.array([364.30, (772.0 - ORIGIN[1]) * S + N / 2.0 - LEG_LEN], dtype=np.float64)
TURN = np.array([[0.0, 1.0], [-1.0, 0.0]], dtype=np.float64)  # Exact +90 deg (+Y -> +X)

SCOPES = ("LongScope", "ShortScope")
STYLES = {
    "TacticalBlack": ("战术黑铁", "TACTICAL BLACK", "474749"),
    "OliveTactical": ("橄榄军绿", "OLIVE TACTICAL", "53613c"),
    "DesertTan":     ("荒漠沙色", "DESERT TAN",     "8f7752"),
}
VARIANTS = [
    (sc, st, f"CSLR49_{sc}_{st}.png")
    for sc in SCOPES
    for st in STYLES
]

# ---------------------------------------------------------------------------
# High-Contrast Flat Palettes (Deep Shadows, Grounded Midtones, Spirited Highs)
# ---------------------------------------------------------------------------

METAL = {
    "air":          "000000",  # Transparent / pure black outline matte
    "seam":         "1d1d1f",  # (29,29,31) Deep assembly division groove & port cavity
    "rubber":       "272729",  # (39,39,41) Deep matte rubber buttpad, mag waffle pockets, heel
    "dark_metal":   "313133",  # (49,49,51) Rail base, grip frame, mount clamp shadow
    "iron":         "3f3f41",  # (63,63,65) Flat magazine slab, cantilever bridge, grip side flat
    "gunsteel":     "4e4e50",  # (78,78,80) Medium steel hardware accent
    "bolt_plate":   "757578",  # (117,117,120) Flat brushed bolt carrier main plate
    "light_steel":  "6d6d70",  # (109,109,112) Crisp Picatinny rail lug tops & trigger face
    "bright_steel": "8e8e92",  # (142,142,146) Spirited top catch edge on brushed bolt plate
}

FINISH = {
    "TacticalBlack": {
        "slot":   "1d1d1f",  # (29,29,31) Deep M-LOK slots & >>> chevrons
        "low":    "2e2e30",  # (46,46,48) Grounded stock underside bevel, pockets & magwell recess
        "base":   "39393b",  # (57,57,59) Deepened lower receiver & folding hinge block
        "relief": "3c3c3e",  # (60,60,62) Crisp milled upper-receiver flat relief pocket
        "coat":   "474749",  # (71,71,73) Rich dark gunmetal main armor slab (never pale grey!)
        "crown":  "6d6d70",  # (109,109,112) Lively satin-metallic top 45-deg machined chamfer
    },
    "OliveTactical": {
        "slot":   "1c2115",  # (28,33,21) Deep oil-drab slot cavity
        "low":    "323b24",  # (50,59,36) Deep forest-olive underside shadow & stock pockets
        "base":   "404b2e",  # (64,75,46) Grounded dark OD lower receiver & hinge
        "relief": "465233",  # (70,82,51) Crisp milled upper relief pocket
        "coat":   "53613c",  # (83,97,60) High-chroma military olive drab (zero chalky sage!)
        "crown":  "788b56",  # (120,139,86) Sunlit olive top chamfer with preserved green-gold chroma
    },
    "DesertTan": {
        "slot":   "2b2318",  # (43,35,24) Deep burnt-earth slot cavity
        "low":    "594931",  # (89,73,49) Deep Coyote-brown underside shadow & stock pockets
        "base":   "6f5b3e",  # (111,91,62) Rich dark Coyote FDE lower receiver & hinge
        "relief": "796444",  # (121,100,68) Crisp milled upper relief pocket
        "coat":   "8f7752",  # (143,119,82) Warm golden-earth FDE armor slab (zero pinkish chalk!)
        "crown":  "ba9d6f",  # (186,157,111) Lively sunlit desert-sand top chamfer
    },
}

PALETTE_KEYS = tuple((METAL | FINISH["TacticalBlack"]).keys())
IDS = {name: idx for idx, name in enumerate(PALETTE_KEYS)}

GRP_NONE = 0
GRP_UPPER_FRONT = 1  # Suppressor & front handguard underside
GRP_BIPOD = 2        # Forward-folded bipod assembly
GRP_TRIGGER = 3      # Trigger blade inside trigger guard hole


def rgb_tuple(hex_str: str) -> tuple[int, int, int]:
    return tuple(bytes.fromhex(hex_str.lstrip("#")))


def require(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(msg)


@lru_cache(1024)
def parse_pts(expr: str) -> np.ndarray:
    return np.fromstring(expr, sep=" ", dtype=np.float64).reshape(-1, 2)


def as_pts(shape) -> np.ndarray:
    return parse_pts(shape) if isinstance(shape, str) else np.asarray(shape, dtype=np.float64)


def src_from_512(pts_512) -> np.ndarray:
    arr = np.asarray(pts_512, dtype=np.float64)
    return (arr - N / 2.0) / S + ORIGIN


def src_x_from_subpx(ix: np.ndarray) -> np.ndarray:
    return ((ix.astype(np.float64) + 0.5) / SS - CENTRE[0]) / S + ORIGIN[0]


def src_y_from_subpx(iy: np.ndarray) -> np.ndarray:
    return ((iy.astype(np.float64) + 0.5) / SS - CENTRE[1]) / S + ORIGIN[1]


def rect_src(x0: float, y0: float, x1: float, y1: float) -> np.ndarray:
    return np.array(((x0, y0), (x1, y0), (x1, y1), (x0, y1)), dtype=np.float64)


def chamfer_rect_src(x0: float, y0: float, x1: float, y1: float, c: float) -> np.ndarray:
    return np.array([
        (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
        (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
    ], dtype=np.float64)


def disk_src(cx: float, cy: float, r: float, steps: int = 64) -> np.ndarray:
    t = np.linspace(0.0, math.tau, steps, endpoint=False)
    return np.column_stack((cx + np.cos(t) * r, cy + np.sin(t) * r))


def raster_patch(shape, pen_src: float = 0.0, closed: bool = False):
    """Rasterize one crisp polygon/polyline in CAD-04 coordinates onto the 8x subpixel grid."""
    pts = ((as_pts(shape) - ORIGIN) * S + CENTRE) * SS - 0.5
    w = max(1, round(pen_src * S * SS)) if pen_src > 0 else 0
    pad = 2 + int(math.ceil(w * 0.5))
    lo = np.maximum(np.floor(pts.min(axis=0)).astype(int) - pad, 0)
    hi = np.minimum(np.ceil(pts.max(axis=0)).astype(int) + pad + 1, (W, H))
    if hi[0] <= lo[0] or hi[1] <= lo[1]:
        return None, None
    mask = np.zeros((hi[1] - lo[1], hi[0] - lo[0]), dtype=np.uint8)
    v = np.rint(pts - lo).astype(np.int32)
    if pen_src > 0:
        cv2.polylines(mask, [v], closed, 255, w, lineType=cv2.LINE_8)
    else:
        cv2.fillPoly(mask, [v], 255, lineType=cv2.LINE_8)
    return np.s_[lo[1]:hi[1], lo[0]:hi[0]], mask


# ---------------------------------------------------------------------------
# High-Dynamic-Range Silky Satin-Gunmetal Cylinder BRDF (C-infinity Smooth)
# ---------------------------------------------------------------------------


def matte_cylinder_weight(t: np.ndarray) -> np.ndarray:
    """Evaluate smooth [0..1] lighting weight across cylinder cross-section t in [0, 1].

    Combines a grounded Half-Lambert hemispherical falloff (power 4.2, pulling the
    cylinder equator down to rich dark gunsteel instead of pale grey), a focused
    satin-anodized metallic highlight ribbon along the upper quarter (t ~ 0.20),
    clear 3D top-tangent roll-off at t = 0.0, deep weighted core shadow around
    t ~ 0.85, and a subtle underside ambient bounce wrap at t -> 1.0.
    """
    tc = np.clip(t, 0.0, 1.0)
    ny = 1.88 * (tc - 0.5)
    nz = np.sqrt(np.maximum(1e-6, 1.0 - ny * ny))

    ndotl = -0.57 * ny + 0.822 * nz
    diffuse = (0.5 * ndotl + 0.5) ** 4.10
    satin = 0.30 * ((0.5 * (-0.54 * ny + 0.842 * nz) + 0.5) ** 10.5)
    bounce = 0.15 * (np.maximum(0.0, (tc - 0.62) / 0.38) ** 2.5)

    raw = diffuse + satin + bounce
    # Unclipped normalization across [0, 1] (min ~0.145 at t~0.86, max ~1.298 at t~0.21)
    return np.clip((raw - 0.143) / (1.300 - 0.143), 0.0, 1.0).astype(np.float32)


def shade_rgb_from_weight(
    w: np.ndarray,
    rgb_shadow: tuple[float, float, float],
    rgb_mid: tuple[float, float, float],
    rgb_high: tuple[float, float, float],
) -> np.ndarray:
    """Smooth quadratic Bernstein ramp through (shadow, mid, high) with wide metallic contrast."""
    sh = np.asarray(rgb_shadow, dtype=np.float32)
    md = np.asarray(rgb_mid, dtype=np.float32)
    hi = np.asarray(rgb_high, dtype=np.float32)
    w0 = 0.50
    ctrl = (md - ((1.0 - w0) ** 2) * sh - (w0 ** 2) * hi) / (2.0 * w0 * (1.0 - w0))
    ww = w[..., None]
    om = 1.0 - ww
    rgb = (om * om) * sh + (2.0 * ww * om) * ctrl + (ww * ww) * hi
    return np.clip(rgb, 26.0, 245.0).astype(np.float32)


# Rich, wide-dynamic-range neutral gunsteel ramps (deep shadows + grounded mids + spirited highs)
MAT_SUPPRESSOR = ((36.0, 36.0, 37.5), (68.0, 68.0, 69.5), (113.0, 113.0, 115.0))
MAT_SCOPE_TUBE = ((35.0, 35.0, 36.5), (66.0, 66.0, 67.5), (110.0, 110.0, 112.0))
MAT_INNER_ROD  = ((40.0, 40.0, 41.5), (74.0, 74.0, 76.0), (118.0, 118.0, 120.0))
MAT_DARK_ANOD  = ((29.0, 29.0, 30.5), (51.0, 51.0, 52.5), (86.0, 86.0, 88.0))
MAT_RUBBER_CYL = ((28.0, 28.0, 29.0), (41.0, 41.0, 42.5), (58.0, 58.0, 59.5))
MAT_MOUNT_RING = ((36.0, 36.0, 37.5), (61.0, 61.0, 62.5), (95.0, 95.0, 97.0))


class CarbonCanvas:
    """Hybrid 8x supersampled canvas: crisp high-depth flat planes + wide-DR smooth cylinders."""

    def __init__(self, base: "CarbonCanvas | None" = None):
        if base is None:
            self.mat = np.zeros((H, W), dtype=np.uint8)
            self.grp = np.zeros((H, W), dtype=np.uint8)
            self.cyl_mask = np.zeros((H, W), dtype=bool)
            self.cyl_rgb = np.zeros((H, W, 3), dtype=np.float32)
        else:
            self.mat = base.mat.copy()
            self.grp = base.grp.copy()
            self.cyl_mask = base.cyl_mask.copy()
            self.cyl_rgb = base.cyl_rgb.copy()

    def paint(self, shape, col: str, pen_src: float = 0.0, closed: bool = False, group: int = GRP_NONE):
        sl, mask = raster_patch(shape, pen_src=pen_src, closed=closed)
        if sl is None:
            return
        hit = mask > 0
        cid = IDS[col]
        self.mat[sl][hit] = cid
        self.cyl_mask[sl][hit] = False
        if cid == 0:
            self.grp[sl][hit] = GRP_NONE
        elif group != GRP_NONE:
            self.grp[sl][hit] = group

    def paint_clipped(self, shape, col: str, clip_mask_bool: np.ndarray):
        sl, mask = raster_patch(shape)
        if sl is None:
            return
        hit = (mask > 0) & clip_mask_bool[sl]
        self.mat[sl][hit] = IDS[col]
        self.cyl_mask[sl][hit] = False

    def box(self, x0: float, y0: float, x1: float, y1: float, col: str, group: int = GRP_NONE):
        self.paint(rect_src(x0, y0, x1, y1), col, group=group)

    def cbox(self, x0: float, y0: float, x1: float, y1: float, c: float, col: str, group: int = GRP_NONE):
        self.paint(chamfer_rect_src(x0, y0, x1, y1, c), col, group=group)

    def paint_512(self, pts_512, col: str, group: int = GRP_NONE):
        self.paint(src_from_512(pts_512), col, group=group)

    def paint_cylinder_h(
        self,
        shape,
        y_top_fn,
        y_bot_fn,
        mat_ramp: tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]],
        group: int = GRP_NONE,
        axial_mod_fn=None,
    ) -> None:
        """Shade a horizontal cylinder or flared cone smoothly in float32 on the 8x subpixel grid."""
        sl, mask = raster_patch(shape)
        if sl is None:
            return
        hit = mask > 0
        ys_idx, xs_idx = np.nonzero(hit)
        if len(xs_idx) == 0:
            return

        abs_x = xs_idx + sl[1].start
        abs_y = ys_idx + sl[0].start
        x_src = src_x_from_subpx(abs_x)
        y_src = src_y_from_subpx(abs_y)

        yt = y_top_fn(x_src) if callable(y_top_fn) else float(y_top_fn)
        yb = y_bot_fn(x_src) if callable(y_bot_fn) else float(y_bot_fn)
        t = (y_src - yt) / np.maximum(1e-4, yb - yt)

        w = matte_cylinder_weight(t)
        rgb = shade_rgb_from_weight(w, *mat_ramp)
        if axial_mod_fn is not None:
            rgb = np.clip(rgb * axial_mod_fn(x_src, t)[:, None], 26.0, 245.0).astype(np.float32)

        self.mat[sl][hit] = IDS["gunsteel"]
        self.cyl_mask[sl][hit] = True
        self.cyl_rgb[sl][hit] = rgb
        if group != GRP_NONE:
            self.grp[sl][hit] = group

    def paint_cylinder_v(
        self,
        shape,
        x_left: float,
        x_right: float,
        y_top: float,
        mat_ramp: tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]],
        cap_bevel_src: float = 5.0,
        group: int = GRP_NONE,
    ) -> None:
        """Shade a vertical cylindrical turret/knob smoothly left-to-right with a crisp top bevel."""
        sl, mask = raster_patch(shape)
        if sl is None:
            return
        hit = mask > 0
        ys_idx, xs_idx = np.nonzero(hit)
        if len(xs_idx) == 0:
            return

        abs_x = xs_idx + sl[1].start
        abs_y = ys_idx + sl[0].start
        x_src = src_x_from_subpx(abs_x)
        y_src = src_y_from_subpx(abs_y)

        tx = np.clip((x_src - x_left) / max(1e-4, x_right - x_left), 0.0, 1.0)
        nx = 1.88 * (tx - 0.5)
        nz = np.sqrt(np.maximum(1e-6, 1.0 - nx * nx))
        ndotl = -0.52 * nx + 0.854 * nz
        w = np.clip(((0.5 * ndotl + 0.5) ** 3.4 - 0.14) / 0.86, 0.0, 1.0).astype(np.float32)
        if cap_bevel_src > 0:
            cap_boost = 0.24 * np.clip(1.0 - (y_src - y_top) / cap_bevel_src, 0.0, 1.0)
            w = np.clip(w + cap_boost, 0.0, 1.0).astype(np.float32)

        rgb = shade_rgb_from_weight(w, *mat_ramp)
        self.mat[sl][hit] = IDS["dark_metal"]
        self.cyl_mask[sl][hit] = True
        self.cyl_rgb[sl][hit] = rgb
        if group != GRP_NONE:
            self.grp[sl][hit] = group

    def paint_bipod_tube_512(
        self,
        world_pts_512: np.ndarray,
        u_radius_px: float,
        mat_ramp: tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]],
        v_ao_range: tuple[float, float] | None = None,
    ) -> None:
        """Shade a 90-degree folded bipod cylindrical segment smoothly across its radial diameter."""
        sl, mask = raster_patch(src_from_512(world_pts_512))
        if sl is None:
            return
        hit = mask > 0
        ys_idx, xs_idx = np.nonzero(hit)
        if len(xs_idx) == 0:
            return

        abs_x = xs_idx + sl[1].start
        abs_y = ys_idx + sl[0].start
        x_512 = (abs_x.astype(np.float64) + 0.5) / SS
        y_512 = (abs_y.astype(np.float64) + 0.5) / SS + TRIM

        t = (y_512 - (PIVOT[1] - u_radius_px)) / max(1e-4, 2.0 * u_radius_px)
        w = matte_cylinder_weight(t)
        rgb = shade_rgb_from_weight(w, *mat_ramp)

        if v_ao_range is not None:
            v_coord = x_512 - PIVOT[0]
            v0, v_falloff = v_ao_range
            ao = 1.0 - 0.18 * np.exp(-np.maximum(0.0, v_coord - v0) / max(0.5, v_falloff))
            rgb = np.clip(rgb * ao[:, None], 26.0, 245.0).astype(np.float32)

        self.mat[sl][hit] = IDS["gunsteel"]
        self.cyl_mask[sl][hit] = True
        self.cyl_rgb[sl][hit] = rgb
        self.grp[sl][hit] = GRP_BIPOD

    def paint_bevel_disk(
        self,
        cx: float,
        cy: float,
        r: float,
        mat_ramp: tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]],
        group: int = GRP_NONE,
    ) -> None:
        """Shade a circular turret cap or pivot pin with a rich matte axial bevel."""
        sl, mask = raster_patch(disk_src(cx, cy, r))
        if sl is None:
            return
        hit = mask > 0
        ys_idx, xs_idx = np.nonzero(hit)
        if len(xs_idx) == 0:
            return
        abs_x = xs_idx + sl[1].start
        abs_y = ys_idx + sl[0].start
        dx = (src_x_from_subpx(abs_x) - cx) / max(1e-4, r)
        dy = (src_y_from_subpx(abs_y) - cy) / max(1e-4, r)
        rr = np.sqrt(dx * dx + dy * dy)
        w = np.clip(0.56 - 0.30 * dy - 0.15 * dx - 0.22 * (rr ** 2.4), 0.0, 1.0).astype(np.float32)
        rgb = shade_rgb_from_weight(w, *mat_ramp)
        self.mat[sl][hit] = IDS["gunsteel"]
        self.cyl_mask[sl][hit] = True
        self.cyl_rgb[sl][hit] = rgb
        if group != GRP_NONE:
            self.grp[sl][hit] = group

    def build_alpha_and_fill_crevices(self) -> np.ndarray:
        """Synthesize bold 5.85px DMS outer outline while preserving internal cutouts & bipod gap."""
        fg = self.mat != 0
        outside = (~fg).astype(np.uint8)
        _, bg_labels = cv2.connectedComponents(outside, connectivity=8)
        ext_label = bg_labels[0, 0]
        holes = (bg_labels != 0) & (bg_labels != ext_label)

        trig = self.grp == GRP_TRIGGER
        solid_no_trig = fg & (~trig)
        filled_hull = solid_no_trig | holes

        dist_ext = ndimage.distance_transform_edt(~filled_hull) / float(SS)
        dist_in_hole = ndimage.distance_transform_edt(holes) / float(SS)
        dist_trig = ndimage.distance_transform_edt(~trig) / float(SS)

        upper_front = self.grp == GRP_UPPER_FRONT
        bipod_part = self.grp == GRP_BIPOD
        d_up = ndimage.distance_transform_edt(~upper_front) / float(SS)
        d_bi = ndimage.distance_transform_edt(~bipod_part) / float(SS)
        in_channel = (d_up < 14.5) & (d_bi < 14.5)
        local_span = d_up + d_bi
        eff_outer = np.where(
            in_channel,
            np.minimum(OUTLINE_OUTER, np.maximum(2.15, 0.25 * local_span)),
            OUTLINE_OUTER,
        )

        alpha_ext = np.clip((eff_outer + AA_HALF - dist_ext) / (2.0 * AA_HALF), 0.0, 1.0)
        alpha_hole = np.clip((OUTLINE_CUTOUT + AA_HALF - dist_in_hole) / (2.0 * AA_HALF), 0.0, 1.0)
        alpha_trig = np.clip((OUTLINE_TRIGGER + AA_HALF - dist_trig) / (2.0 * AA_HALF), 0.0, 1.0)

        alpha_ss = np.where(holes, np.maximum(alpha_hole, alpha_trig), alpha_ext)
        alpha_u8 = np.clip(np.rint(alpha_ss * 255.0), 0, 255).astype(np.uint8)

        opaque_depth = ndimage.distance_transform_edt(alpha_u8 == 255) / float(SS)
        max_allowed = np.where(holes, OUTLINE_CUTOUT + 0.30, eff_outer + 0.30)
        pooled_crevice = (~fg) & (alpha_u8 == 255) & (opaque_depth > max_allowed)
        self.mat[pooled_crevice] = IDS["seam"]
        self.cyl_mask[pooled_crevice] = False

        return alpha_u8

    def render(self, style: str, alpha_ss: np.ndarray, scale: int = 1) -> Image.Image:
        palette_map = METAL | FINISH[style]
        lut = np.array([rgb_tuple(palette_map[k]) for k in PALETTE_KEYS], dtype=np.float32)

        rgb_ss = lut[self.mat]
        rgb_ss[self.cyl_mask] = self.cyl_rgb[self.cyl_mask]

        target_w = N * scale
        target_h_band = (N - 2 * TRIM) * scale
        out = np.zeros((N * scale, N * scale, 4), dtype=np.uint8)
        band = out[TRIM * scale : (N - TRIM) * scale]

        band[:, :, 3] = cv2.resize(alpha_ss, (target_w, target_h_band), interpolation=cv2.INTER_AREA)
        rgb_down = cv2.resize(rgb_ss, (target_w, target_h_band), interpolation=cv2.INTER_AREA)
        band[:, :, :3] = np.clip(np.rint(rgb_down), 0, 255).astype(np.uint8)

        band[band[:, :, 3] < 255, :3] = 0
        return Image.fromarray(out, mode="RGBA")


# ---------------------------------------------------------------------------
# Rigid-Body Equal-Length Tactical Bipod (Single Hull Definition -> 90 deg Turn)
# ---------------------------------------------------------------------------

BIPOD_SEGMENTS = (
    # Outer leg main barrel (deep satin gunsteel round tube)
    (MAT_SCOPE_TUBE, 3.7, (2.0, 5.0), [(-3.7, 0.0), (3.7, 0.0), (3.7, 51.5), (-3.7, 51.5)]),
    # Locking collar sleeve (contrasting machined cylindrical sleeve)
    (MAT_DARK_ANOD, 4.7, None, [(-4.7, 51.5), (4.7, 51.5), (4.7, 63.0), (-4.7, 63.0)]),
    # Inner telescoping rod (brighter steel rod with crisp axial AO emerging from collar)
    (MAT_INNER_ROD, 2.8, (63.0, 2.2), [(-2.8, 63.0), (2.8, 63.0), (2.8, 77.2), (-2.8, 77.2)]),
    # Rounded deep-matte rubber ski-foot pod (exact toe at v = LEG_LEN = 84.20)
    (MAT_RUBBER_CYL, 6.4, None, [
        (-6.4, 76.8), (-3.8, 78.4), (3.8, 78.4), (6.4, 76.8),
        (6.4, 81.4), (4.6, LEG_LEN - 0.25), (2.2, LEG_LEN),
        (-2.2, LEG_LEN), (-4.6, LEG_LEN - 0.25), (-6.4, 81.4),
    ]),
)


def iter_bipod_leg(folded: bool):
    for ramp, u_rad, v_ao, pts in BIPOD_SEGMENTS:
        v = np.asarray(pts, dtype=np.float64)
        world = PIVOT + (v @ TURN.T if folded else v)
        yield ramp, u_rad, v_ao, world


def verify_bipod_kinematics() -> dict:
    down = np.vstack([pts for *_, pts in iter_bipod_leg(False)])
    fwd = np.vstack([pts for *_, pts in iter_bipod_leg(True)])
    rel_d = down - PIVOT
    rel_f = fwd - PIVOT
    r_d = np.linalg.norm(rel_d, axis=1)
    r_f = np.linalg.norm(rel_f, axis=1)
    max_err = float(np.max(np.abs(r_d - r_f)))
    dot_err = float(np.max(np.abs(np.sum(rel_d * rel_f, axis=1))))
    require(np.allclose(rel_f, rel_d @ TURN.T, rtol=0.0, atol=1e-10) and max_err < 1e-10, "Non-rigid rotation")
    require(dot_err < 1e-9, "Bipod rotation angle is not 90 degrees")

    toe_down = down[down[:, 1] == down[:, 1].max()].mean(axis=0)
    toe_fwd = fwd[fwd[:, 0] == fwd[:, 0].max()].mean(axis=0)
    len_d = float(np.linalg.norm(toe_down - PIVOT))
    len_f = float(np.linalg.norm(toe_fwd - PIVOT))
    require(np.allclose([len_d, len_f], [LEG_LEN, LEG_LEN], rtol=0.0, atol=1e-8), "Leg length drift")

    return {
        "pivot_xy_px": PIVOT.round(4).tolist(),
        "deployed_end_xy_px": toe_down.round(4).tolist(),
        "folded_end_xy_px": toe_fwd.round(4).tolist(),
        "deployed_length_px": round(len_d, 4),
        "folded_length_px": round(len_f, 4),
        "delta_length_px": round(abs(len_d - len_f), 9),
        "rotation_degrees": 90.0,
        "checked_vertices": int(len(r_d)),
        "max_vertex_radius_error_px": round(max_err, 10),
        "muzzle_x_px": 492.0,
        "folded_toe_to_muzzle_px": round(float(492.0 - toe_fwd[0]), 4),
    }


# ---------------------------------------------------------------------------
# CS/LR49 Geometry: Grounded High-Depth Flat Armor + Wide-DR Smooth Cylinders
# ---------------------------------------------------------------------------


def draw_stock(c: CarbonCanvas) -> None:
    """CAD 04 concave cheek comb, strong underside shadow bevel & solid flat rubber buttpad."""
    stock_poly = (
        "18 362 24 356 54 356 66 364 296 364 346 356 377 343 399 327 "
        "404 327 404 448 142 448 122 454 112 470 96 541 86 555 44 555 37 547"
    )
    # Deep grounded underside bevel ("low") restored to full CAD lower-strut thickness (y=425..448)!
    c.paint(stock_poly, "low")
    stock_mask = c.mat != 0

    # Clean flat main stock beam + crisp lively top cheek chamfer
    c.paint_clipped(
        "52 363 296 363 346 355 377 342 404 326 404 425 132 425 110 436 93 484 66 484",
        "coat",
        stock_mask,
    )
    c.paint_clipped(
        "52 363 296 363 346 355 377 342 404 326 404 340 376 354 344 367 296 376 54 376",
        "crown",
        stock_mask,
    )

    # Two deep, crisp flat DMS recesses in stock beam
    c.paint_clipped("78 392 198 392 192 414 82 414", "low", stock_mask)
    c.paint_clipped("218 392 338 392 330 414 212 414", "low", stock_mask)

    # Continuous deep-matte flat rubber buttpad (zero horizontal half-cut!)
    c.paint_clipped("16 354 53 354 78 558 32 558", "rubber", stock_mask)
    c.paint_clipped("50 354 57 354 81 558 74 558", "seam", stock_mask)

    # Vertical folding hinge knuckle (deepened base + crisp top chamfer + grounded bottom shadow)
    c.paint_clipped(rect_src(375, 326, 381, 449), "seam", stock_mask)
    c.paint_clipped(rect_src(381, 326, 404, 449), "base", stock_mask)
    c.paint_clipped(rect_src(381, 425, 404, 449), "low", stock_mask)
    c.paint_clipped(rect_src(381, 326, 404, 340), "crown", stock_mask)


def draw_lower_and_mag(c: CarbonCanvas) -> None:
    """Grounded pistol grip, open trigger guard, and deep-pocket crease-free flat 2x3 magazine."""
    # Pistol grip (deep frame + clean straight-edged side flat + dark rubber heel)
    c.paint(
        "432 435 560 442 544 518 523 522 485 624 479 652 474 660 "
        "397 630 397 618 463 498 468 480 462 461 445 450",
        "dark_metal",
    )
    c.paint("477 476 527 478 471 623 417 603 472 500", "iron")
    c.paint("400 611 482 639 478 654 474 660 397 630 397 618", "rubber")

    # Trigger guard frame & open transparent window
    c.paint("530 452 678 448 670 470 655 490 638 522 598 530 578 530 534 520", "low")
    c.paint("536 456 668 452 652 485 635 515 598 522 579 522 540 514", "base")
    c.paint(
        "554 473 563 465 630 465 640 475 636 505 626 514 594 520 563 514 554 505",
        "air",
    )
    c.paint("572 462 590 462 587 480 594 493 582 491 576 481", "dark_metal", group=GRP_TRIGGER)
    c.paint("574 463 583 463 585 481 592 492 583 490 577 481", "light_steel", group=GRP_TRIGGER)
    c.paint("644 470 660 469 638 531 631 531 635 511", "rubber")

    # Curved 9mm Polymer Magazine: clean uniform flat slab (zero vertical bevel ridges!)
    # with deep-contrast 2x3 waffle pockets & grounded magwell insertion shadow
    c.paint(
        "663 444 789 449 797 539 809 608 823 662 820 676 714 698 695 679 674 567",
        "iron",
    )

    def mag_uv(u: float, v: float) -> np.ndarray:
        return np.array([
            681.0 + 105.0 * u + 13.0 * v + 21.0 * v * v,
            470.0 + 210.0 * v - u * (2.0 + 25.0 * v),
        ], dtype=np.float64)

    for v0, vh in ((0.07, 0.22), (0.37, 0.23), (0.68, 0.23)):
        for u0 in (0.07, 0.54):
            uw = 0.36
            cell = np.array([
                mag_uv(u0, v0),
                mag_uv(u0 + uw, v0),
                mag_uv(u0 + uw, v0 + vh),
                mag_uv(u0, v0 + vh),
            ])
            c.paint(cell, "rubber")

    c.paint("664 456 790 456 791 476 668 480", "seam")
    c.paint("692 677 826 654 831 677 719 703 695 698", "seam")
    c.paint("695 680 826 657 830 675 719 700 697 696", "rubber")


def draw_receiver(c: CarbonCanvas) -> None:
    """Crisp 3-tier planar hierarchy: spirited top chamfer, rich flat upper, deepened lower!"""
    c.box(402, 326, 408, 448, "seam")
    # Deepened lower receiver ("base") + grounded lower underside shadow rim ("low")
    c.paint(
        "406 328 844 328 844 446 832 448 822 462 677 462 673 476 648 476 "
        "638 464 458 464 446 450 406 448",
        "base",
    )
    c.paint("406 440 448 440 460 455 638 455 648 468 673 468 673 476 648 476 638 464 458 464 446 450 406 448", "low")

    # Upper receiver rich flat armor slab + spirited 4px top machined 45-deg chamfer ("crown")
    c.paint("406 330 843 330 843 403 640 403 624 412 406 412", "coat")
    c.box(406, 330, 843, 343, "crown")

    # Bold structural seam dividing upper and lower receiver
    c.paint("406 409 624 409 652 462 644 462 618 416 406 416", "seam")
    c.box(644, 400, 843, 407, "seam")

    # Milled upper relief pocket: clean flat step with clear tonal readability
    c.cbox(450, 353, 638, 388, 3.0, "relief")

    # Ejection port: deep cavity + vibrant flat brushed-steel bolt plate with crisp top catchlight
    c.cbox(666, 345, 794, 390, 4.0, "seam")
    c.box(675, 351, 784, 384, "bolt_plate")
    c.box(675, 351, 784, 357, "bright_steel")
    c.box(746, 351, 752, 384, "dark_metal")

    # Deepened magwell recess & crisp selector switch
    c.cbox(680, 415, 766, 454, 3.0, "low")
    c.paint(disk_src(536, 438, 10.5), "low")
    c.paint("510 432 538 434 542 439 538 443 510 439", "seam")
    c.paint("511 433 537 434 540 438 511 437", "iron")


def draw_handguard_and_suppressor(c: CarbonCanvas) -> None:
    """Wide-DR silky satin circular suppressor + deep annular grooves + crisp flat M-LOK shroud."""
    # 1. Massive 9mm Integral Circular Suppressor (x_src = 1046..1568, y_src = 351..435)
    def suppressor_axial_mod(x_src: np.ndarray, t: np.ndarray) -> np.ndarray:
        y_src_est = 351.0 + t * (435.0 - 351.0)
        in_lower_zone = np.clip((y_src_est - 372.0) / 14.0, 0.0, 1.0)
        dx_from_nose = np.maximum(0.0, x_src - 1244.0)
        ao_hood = 1.0 - 0.16 * in_lower_zone * np.exp(-dx_from_nose / 13.0)
        ao_gas = 1.0 - 0.14 * np.exp(-np.maximum(0.0, x_src - 1048.0) / 10.0)
        # Two deep, crisp concave annular muzzle grooves + subtle turned-metal rim sparkle
        g1 = np.exp(-((x_src - 1524.5) / 4.4) ** 2)
        g2 = np.exp(-((x_src - 1547.5) / 4.4) ** 2)
        groove_well = 1.0 - 0.50 * np.maximum(g1, g2)
        r1 = np.exp(-((np.abs(x_src - 1524.5) - 6.8) / 2.2) ** 2)
        r2 = np.exp(-((np.abs(x_src - 1547.5) - 6.8) / 2.2) ** 2)
        rim_boost = 1.0 + 0.075 * np.maximum(r1, r2)
        return (ao_hood * ao_gas * groove_well * rim_boost).astype(np.float32)

    c.paint_cylinder_h(
        rect_src(1046, 351, 1568, 435),
        y_top_fn=351.0,
        y_bot_fn=435.0,
        mat_ramp=MAT_SUPPRESSOR,
        group=GRP_UPPER_FRONT,
        axial_mod_fn=suppressor_axial_mod,
    )

    # 2. Protruding Cylindrical Gas-Regulator Plug (x_src = 1014..1048, y_src = 338..372)
    c.paint_cylinder_h(
        rect_src(1014, 338, 1048, 372),
        y_top_fn=338.0,
        y_bot_fn=372.0,
        mat_ramp=MAT_DARK_ANOD,
        axial_mod_fn=lambda x, _t: (1.0 - 0.15 * np.exp(-np.maximum(0.0, x - 1016.0) / 7.0)).astype(np.float32),
    )

    # 3. Clean separation seam where flat handguard shroud wraps around round suppressor
    c.box(841, 330, 847, 446, "seam")
    c.paint(
        "1022 369 1226 374 1252 384 1252 418 1236 436 1228 436 1242 414 1242 390 1022 378",
        "seam",
        group=GRP_UPPER_FRONT,
    )

    # 4. Flat-Sided Stepped M-LOK Handguard Shroud (crisp top chamfer + clean flat wall + deep bottom bevel)
    c.paint(
        "846 330 1016 330 1016 367 1026 376 1222 380 1246 388 "
        "1246 415 1233 438 846 438",
        "low",
        group=GRP_UPPER_FRONT,
    )
    c.paint(
        "846 330 1016 330 1016 367 1026 376 1222 380 1246 388 "
        "1246 419 846 419",
        "coat",
    )
    c.box(846, 330, 1016, 343, "crown")
    c.paint("1024 376 1222 380 1245 388 1245 394 1024 388", "crown")

    for sx in (865, 941):
        c.cbox(sx, 350, sx + 55, 364, 3.0, "slot")

    for cx in (863, 889, 915):
        c.paint([
            (cx, 381), (cx + 13, 381), (cx + 23, 395),
            (cx + 13, 409), (cx, 409), (cx + 10, 395),
        ], "slot")

    for sx in (958, 1050, 1142):
        c.cbox(sx, 390, sx + 66, 406, 3.5, "slot")

    # Deep grounded lower handguard rail bar
    c.paint("846 438 1230 438 1220 454 846 454", "dark_metal", group=GRP_UPPER_FRONT)
    c.box(846, 437, 1229, 441, "seam", group=GRP_UPPER_FRONT)


def draw_rails(c: CarbonCanvas) -> None:
    """Smooth DMS outer rail contour + high-contrast metallic rail lug blocks."""
    c.box(406, 320, 1016, 331, "dark_metal")
    c.box(406, 329, 1016, 332, "seam")
    for rx in range(418, 1000, 68):
        c.box(rx, 320, min(rx + 44, 1006), 328, "light_steel")


def draw_folded_bipod(c: CarbonCanvas) -> None:
    """Crisp machined rail clamp + wide-DR smoothly shaded round 90-deg folded bipod tubes."""
    c.paint("1120 452 1194 452 1194 486 1180 518 1124 518 1118 504", "dark_metal", group=GRP_BIPOD)
    c.box(1124, 454, 1190, 463, "iron", group=GRP_BIPOD)

    for ramp, u_rad, v_ao, world_pts in iter_bipod_leg(folded=True):
        c.paint_bipod_tube_512(world_pts, u_rad, ramp, v_ao_range=v_ao)

    c.cbox(1122, 474, 1184, 518, 6.0, "dark_metal", group=GRP_BIPOD)
    c.box(1125, 474, 1181, 480, "iron", group=GRP_BIPOD)
    px_src, py_src = src_from_512(PIVOT)
    c.paint_bevel_disk(px_src, py_src, 11.5, MAT_INNER_ROD, group=GRP_BIPOD)


def draw_long_scope(c: CarbonCanvas) -> None:
    """CS/OS18 Long Sniper Scope: rich satin-gunmetal cylindrical tubes + crisp cantilever mount."""
    c.paint_cylinder_h(rect_src(330, 205, 348, 266), 205.0, 266.0, MAT_RUBBER_CYL)
    c.paint_cylinder_h(
        rect_src(348, 205, 414, 266),
        205.0,
        266.0,
        MAT_SCOPE_TUBE,
        axial_mod_fn=lambda x, _t: (
            1.0 - 0.14 * np.exp(-np.maximum(0.0, 414.0 - x) / 6.0)
        ).astype(np.float32),
    )

    c.paint_cylinder_h(rect_src(414, 202, 446, 268), 202.0, 268.0, MAT_DARK_ANOD)

    def tube_ao(x: np.ndarray, _t: np.ndarray) -> np.ndarray:
        ao = np.ones_like(x, dtype=np.float32)
        for edge in (446.0, 536.0, 570.0, 598.0, 656.0, 668.0, 702.0):
            ao *= 1.0 - 0.14 * np.exp(-np.abs(x - edge) / 5.5)
        return ao.astype(np.float32)

    c.paint_cylinder_h(rect_src(446, 213, 712, 259), 213.0, 259.0, MAT_SCOPE_TUBE, axial_mod_fn=tube_ao)

    def bell_y_top(x: np.ndarray) -> np.ndarray:
        return np.where(x < 752.0, 213.0 - 13.0 * (x - 710.0) / 42.0, 200.0)

    def bell_y_bot(x: np.ndarray) -> np.ndarray:
        return np.where(x < 752.0, 259.0 + 11.0 * (x - 710.0) / 42.0, 270.0)

    c.paint_cylinder_h(
        "710 213 752 200 773 200 773 270 752 270 710 259",
        bell_y_top,
        bell_y_bot,
        MAT_SCOPE_TUBE,
        axial_mod_fn=lambda x, _t: (1.0 - 0.12 * np.exp(-np.abs(x - 772.0) / 5.0)).astype(np.float32),
    )
    c.paint_cylinder_h(rect_src(772, 200, 788, 270), 200.0, 270.0, MAT_DARK_ANOD)

    c.paint(
        "536 258 570 258 570 293 626 293 666 269 668 258 702 258 "
        "702 275 652 301 670 301 674 307 674 320 530 320 530 304 536 299",
        "iron",
    )
    c.box(530, 309, 674, 320, "dark_metal")
    c.paint_cylinder_h(rect_src(536, 206, 570, 265), 206.0, 265.0, MAT_MOUNT_RING)
    c.paint_cylinder_h(rect_src(668, 206, 702, 265), 206.0, 265.0, MAT_MOUNT_RING)

    c.cbox(598, 205, 656, 267, 4.0, "seam")
    c.cbox(600, 206, 654, 265, 3.0, "dark_metal")
    c.paint_cylinder_v(rect_src(607, 165, 647, 206), 607.0, 647.0, 165.0, MAT_DARK_ANOD, cap_bevel_src=6.5)
    c.paint_bevel_disk(627.0, 236.0, 19.5, MAT_INNER_ROD)


def draw_short_scope(c: CarbonCanvas) -> None:
    """CAD 04 ShortScope: rich wide-DR rounded tubular sight body + flat skeletonized riser."""
    c.paint(
        "585 282 608 282 604 309 660 309 649 282 675 282 677 309 "
        "688 312 688 320 585 320",
        "iron",
    )
    c.box(585, 311, 688, 320, "dark_metal")

    c.paint_cylinder_h(rect_src(509, 220, 525, 280), 220.0, 280.0, MAT_RUBBER_CYL)
    c.paint_cylinder_h(rect_src(525, 220, 548, 280), 220.0, 280.0, MAT_SCOPE_TUBE)

    def short_y_top(x: np.ndarray) -> np.ndarray:
        return np.where(x < 592.0, 217.0, np.where(x < 606.0, 217.0 - 5.0 * (x - 592.0) / 14.0, 212.0))

    def short_y_bot(x: np.ndarray) -> np.ndarray:
        return np.where(x < 590.0, 281.0, np.where(x < 602.0, 281.0 + 3.0 * (x - 590.0) / 12.0, 284.0))

    c.paint_cylinder_h(
        "548 217 592 217 606 212 718 212 718 284 602 284 590 281 548 281",
        short_y_top,
        short_y_bot,
        MAT_SCOPE_TUBE,
        axial_mod_fn=lambda x, _t: (
            (1.0 - 0.14 * np.exp(-np.abs(x - 598.0) / 3.5))
            * (1.0 - 0.11 * np.exp(-np.abs(x - 717.0) / 4.5))
        ).astype(np.float32),
    )
    c.paint_cylinder_h(
        "717 212 731 212 735 216 735 280 731 284 717 284",
        212.0,
        284.0,
        MAT_DARK_ANOD,
    )

    c.paint_bevel_disk(626.0, 250.0, 14.0, MAT_INNER_ROD)
    c.paint_cylinder_v(rect_src(599, 202, 648, 213), 599.0, 648.0, 202.0, MAT_DARK_ANOD, cap_bevel_src=3.5)
    c.paint_cylinder_v(rect_src(608, 189, 639, 203), 608.0, 639.0, 189.0, MAT_MOUNT_RING, cap_bevel_src=4.5)


def build_all_sprites(make_4x: bool = True):
    base = CarbonCanvas()
    draw_stock(base)
    draw_lower_and_mag(base)
    draw_receiver(base)
    draw_handguard_and_suppressor(base)
    draw_folded_bipod(base)
    draw_rails(base)

    sprites_1x: dict[tuple[str, str], Image.Image] = {}
    sprites_4x: dict[tuple[str, str], Image.Image] = {}

    for scope in SCOPES:
        c = CarbonCanvas(base)
        if scope == "LongScope":
            draw_long_scope(c)
        else:
            draw_short_scope(c)
        alpha_ss = c.build_alpha_and_fill_crevices()
        for style in STYLES:
            sprites_1x[(scope, style)] = c.render(style, alpha_ss, scale=1)
            if make_4x:
                sprites_4x[(scope, style)] = c.render(style, alpha_ss, scale=4)

    return sprites_1x, sprites_4x


# ---------------------------------------------------------------------------
# Hard Pixel QA, Cylindrical Smoothness & Dynamic-Range Audit
# ---------------------------------------------------------------------------


def audit_suppressor_cylinder(rgb: np.ndarray) -> dict:
    """Verify suppressor cross-section (x=405..465, y=228..251) is BOTH silky-smooth AND high-contrast."""
    patch = rgb[228:252, 405:465].astype(np.float64)
    lum_profile = (0.2126 * patch[:, :, 0] + 0.7152 * patch[:, :, 1] + 0.0722 * patch[:, :, 2]).mean(axis=1)
    dy = np.abs(np.diff(lum_profile))
    d2y = np.abs(np.diff(lum_profile, n=2))
    max_row_step = float(dy.max())
    max_curvature_kink = float(d2y.max())
    peak_row_idx = int(np.argmax(lum_profile))
    dyn_span = float(lum_profile.max() - lum_profile.min())
    med_lum = float(np.median(lum_profile))

    # 1) Smoothness invariant: zero hexagonal cliff (hex prism had step ~ 24.0 and kink ~ 24.0!)
    require(max_row_step <= 11.0 and max_curvature_kink <= 4.5,
            f"Suppressor prism step/kink too high: step={max_row_step:.2f}, kink={max_curvature_kink:.2f}")
    # 2) Wide dynamic range & grounded dark-gunmetal median invariant (prev pale round had span=48, median=92!)
    require(dyn_span >= 68.0 and 60.0 <= med_lum <= 76.0,
            f"Suppressor dynamic range too narrow or pale: span={dyn_span:.1f}, med={med_lum:.1f}")
    # 3) Clear 3D top-tangent roll-off invariant
    require(2 <= peak_row_idx <= 8 and lum_profile[peak_row_idx] > lum_profile[0] + 14.0,
            f"Suppressor lacks 3D top roll-off: profile={lum_profile.round(1).tolist()}")

    return {
        "y_range_px": [228, 251],
        "mean_lum_profile": [round(float(v), 2) for v in lum_profile],
        "dynamic_span_lum": round(dyn_span, 2),
        "median_lum": round(med_lum, 2),
        "min_max_lum": [round(float(lum_profile.min()), 2), round(float(lum_profile.max()), 2)],
        "max_adjacent_row_jump": round(max_row_step, 3),
        "max_second_diff_kink": round(max_curvature_kink, 3),
        "highlight_crest_offset_px": peak_row_idx,
        "top_rolloff_delta": round(float(lum_profile[peak_row_idx] - lum_profile[0]), 2),
        "bottom_bounce_delta": round(float(lum_profile[-1] - lum_profile.min()), 2),
    }


def analyze_texture(im: Image.Image) -> dict:
    arr = np.asarray(im, dtype=np.uint8)
    require(arr.shape == (512, 512, 4), f"Unexpected shape {arr.shape}")
    rgb = arr[:, :, :3]
    a = arr[:, :, 3]

    trans_rgb_nonzero = int(np.any(rgb[a == 0] != 0, axis=1).sum())
    semi_mask = (a > 0) & (a < 255)
    semi_nonblack = int(np.any(rgb[semi_mask] != 0, axis=1).sum())
    semi_px = int(semi_mask.sum())

    ys, xs = np.where(a > 0)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    bw = bbox[2] - bbox[0] + 1
    bh = bbox[3] - bbox[1] + 1

    topo = {}
    for thresh, key in ((1, "ge_1"), (128, "ge_128"), (255, "eq_255")):
        fg_t = (a >= thresh).astype(np.uint8)
        bg_t = (1 - fg_t).astype(np.uint8)
        fg_cc4, _ = cv2.connectedComponents(fg_t, connectivity=4)
        fg_cc8, _ = cv2.connectedComponents(fg_t, connectivity=8)
        bg_cc4, _ = cv2.connectedComponents(bg_t, connectivity=4)
        bg_cc8, _ = cv2.connectedComponents(bg_t, connectivity=8)
        topo[key] = {
            "fg_cc4": int(fg_cc4 - 1),
            "fg_cc8": int(fg_cc8 - 1),
            "transparent_regions_cc4": int(bg_cc4 - 1),
            "transparent_regions_cc8": int(bg_cc8 - 1),
        }

    pure_black_opaque = (a == 255) & (rgb.max(axis=2) == 0)
    dist_from_non_opaque = ndimage.distance_transform_edt(a == 255)
    max_black_depth = float(dist_from_non_opaque[pure_black_opaque].max()) if np.any(pure_black_opaque) else 0.0
    deep_black_interior_px = int((pure_black_opaque & (dist_from_non_opaque > 9.5)).sum())

    colored = (a == 255) & (rgb.max(axis=2) > 22)
    lum = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]
    deep_col = ndimage.binary_erosion(colored, iterations=2)
    dx = np.abs(lum[:, 1:] - lum[:, :-1])
    dy = np.abs(lum[1:, :] - lum[:-1, :])
    mx = deep_col[:, 1:] & deep_col[:, :-1]
    my = deep_col[1:, :] & deep_col[:-1, :]
    diffs = np.concatenate([dx[mx], dy[my]])

    maxc = rgb.max(axis=2)
    edge_runs = []
    for x in range(512):
        col_ys = np.where(a[:, x] >= 128)[0]
        if len(col_ys) < 14:
            continue
        k = 0
        while k < len(col_ys) and col_ys[k] == col_ys[0] + k and maxc[col_ys[k], x] <= 22:
            k += 1
        if 2 <= k <= 12 and k < len(col_ys) and maxc[col_ys[k], x] > 30:
            edge_runs.append(k)

    gap_cols = []
    for x in range(394, 449):
        air_px = int((a[250:272, x] == 0).sum())
        gap_cols.append(air_px)

    cyl_audit = audit_suppressor_cylinder(rgb)
    p5, p10, p50, p90, p95 = np.percentile(lum[colored], [5, 10, 50, 90, 95])
    b_minus_r = float(np.median(rgb[colored, 2].astype(float) - rgb[colored, 0].astype(float)))

    require(trans_rgb_nonzero == 0, "Non-zero RGB in alpha==0 pixels")
    require(semi_nonblack == 0, "Non-black RGB in semi-transparent AA pixels")
    require(deep_black_interior_px == 0, f"Found {deep_black_interior_px} deep interior pure-black pixels")
    for k, tv in topo.items():
        require(tv["fg_cc4"] == 1 and tv["fg_cc8"] == 1, f"Disconnected foreground at {k}: {tv}")
        require(
            tv["transparent_regions_cc4"] == 3 and tv["transparent_regions_cc8"] == 3,
            f"Expected 3 transparent regions (bg + scope window + trigger guard) at {k}, got {tv}",
        )
    require(min(gap_cols) >= 4, f"Suppressor-bipod transparent gap too narrow: min={min(gap_cols)} px")

    return {
        "size": [512, 512],
        "bbox": bbox,
        "bbox_wh": [bw, bh],
        "aspect_ratio": round(bw / bh, 3),
        "trans_rgb_nonzero": trans_rgb_nonzero,
        "semi_nonblack": semi_nonblack,
        "semi_aa_px": semi_px,
        "deep_black_interior_px": deep_black_interior_px,
        "max_pure_black_depth_px": round(max_black_depth, 3),
        "clean_edge_outline_px_median": float(np.median(edge_runs)),
        "suppressor_bipod_min_air_gap_px": int(min(gap_cols)),
        "suppressor_bipod_shaft_air_gap_px": int(np.median(gap_cols[:45])),
        "suppressor_cylinder_audit": cyl_audit,
        "interior_flat_lt1_pct": round(float((diffs < 1.0).mean() * 100.0), 2),
        "interior_edge_gt6_pct": round(float((diffs > 6.0).mean() * 100.0), 2),
        "interior_grad_mean": round(float(diffs.mean()), 3),
        "lum_p10_p50_p90": [round(float(p10), 2), round(float(p50), 2), round(float(p90), 2)],
        "lum_p5_p95_span": [round(float(p5), 2), round(float(p95), 2), round(float(p95 - p5), 2)],
        "median_B_minus_R": round(b_minus_r, 2),
        "topology": topo,
    }


# ---------------------------------------------------------------------------
# Presentation & Visual QA Comparison Boards (Including 3-Stage Evolution Plate!)
# ---------------------------------------------------------------------------

FONT_DIR = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
BG_PAGE = "#f1f2ee"
INK_MAIN = "#1c262b"
INK_SUB = "#526068"
INK_LINE = "#c5ccc8"
ACCENT = "#b24724"


@lru_cache(48)
def load_font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    mapping = {
        "title": "bahnschrift.ttf",
        "cn": "msyh.ttc",
        "bold": "msyhbd.ttc",
        "mono": "consola.ttf",
        "mbold": "consolab.ttf",
    }
    return ImageFont.truetype(str(FONT_DIR / mapping[kind]), size)


def draw_text(im: Image.Image, x: float, y: float, text: str, size: int = 16, kind: str = "cn", color: str = INK_MAIN, anchor: str = "lm"):
    if not text.isascii() and kind in ("mono", "mbold", "title"):
        kind = "bold" if kind in ("mbold", "title") else "cn"
    ImageDraw.Draw(im).text((x, y), text, fill=color, font=load_font(kind, size), anchor=anchor)


def fill_rect(im: Image.Image, x: int, y: int, w: int, h: int, color):
    ImageDraw.Draw(im).rectangle((x, y, x + w - 1, y + h - 1), fill=color)


def paste_tile(dest: Image.Image, sprite: Image.Image, cx: int, cy: int, tile_size: int = 512):
    s = sprite if tile_size == sprite.width else sprite.resize((tile_size, tile_size), Image.Resampling.LANCZOS)
    bbox = s.getbbox()
    if not bbox:
        return
    crop = s.crop(bbox)
    dest.paste(crop, (int(round(cx - s.width / 2.0 + bbox[0])), int(round(cy - s.height / 2.0 + bbox[1]))), crop)


def make_terrain_strip(w: int, h: int, kind: str = "mud", seed: int = 4917) -> Image.Image:
    rng = np.random.default_rng(seed)
    base = np.array([112.0, 96.0, 74.0] if kind == "mud" else [88.0, 102.0, 62.0], dtype=np.float32)
    lum = np.zeros((h, w), dtype=np.float32)
    for step, amp in ((96, 4.5), (32, 3.0), (12, 1.8)):
        n = rng.standard_normal((2 + h // step, 2 + w // step)).astype(np.float32)
        lum += cv2.resize(n, (w, h), interpolation=cv2.INTER_CUBIC) * amp
    rgb = np.clip(base[None, None, :] + lum[:, :, None] * np.array([1.0, 0.92, 0.78]), 0, 255).astype(np.uint8)
    return Image.fromarray(rgb, mode="RGB")


def make_header(w: int, h: int, plate_tag: str, title: str, subtitle: str) -> Image.Image:
    im = Image.new("RGB", (w, h), BG_PAGE)
    fill_rect(im, 40, 32, 10, 58, ACCENT)
    draw_text(im, 66, 61, "CS/LR49", 48, "title", INK_MAIN)
    fill_rect(im, 286, 34, 1, 54, INK_LINE)
    draw_text(im, 308, 46, title, 24, "bold", INK_MAIN)
    draw_text(im, 308, 78, subtitle, 14, "mono", INK_SUB)
    draw_text(im, w - 40, 46, "ORACLE CARBON FINAL  /  HIGH-DR CYLINDRICAL", 15, "mbold", INK_MAIN, "rm")
    draw_text(im, w - 40, 78, plate_tag, 14, "mono", ACCENT, "rm")
    fill_rect(im, 40, 108, w - 80, 2, INK_MAIN)
    return im


def draw_split_card(board: Image.Image, x: int, y: int, w: int, h: int, title: str, badge: str, sprite: Image.Image, highlight: bool = False):
    border_col = ACCENT if highlight else "#b8c0bc"
    bw = 3 if highlight else 1
    fill_rect(board, x - bw, y - bw, w + 2 * bw, h + 2 * bw, border_col)
    fill_rect(board, x, y, w, h, "#e6e8e4")
    fill_rect(board, x, y + h // 2 + 12, w, h - (h // 2 + 12), "#6e614d")
    fill_rect(board, x, y, w, 30, "#eef0ec" if not highlight else "#f9ece6")
    draw_text(board, x + 12, y + 15, title, 14, "bold", ACCENT if highlight else INK_MAIN)
    draw_text(board, x + w - 12, y + 15, badge, 12, "mono", INK_SUB, "rm")
    paste_tile(board, sprite, x + w // 2, y + (h + 26) // 2, 512)


def build_cylindrical_fix_compare_board(
    sprites: dict[tuple[str, str], Image.Image],
    out_path: Path,
) -> None:
    """3-Stage Evolution Board: ① Old Hex Prism vs ② Prev Pale Round vs ③ Final High-DR Vibrant Round!"""
    hex_dir = ARCHIVE_HEX_DIR / "final"
    pale_dir = PREV_PALE_DIR / "final"

    hex_lb = Image.open(hex_dir / "CSLR49_LongScope_TacticalBlack.png").convert("RGBA")
    hex_lo = Image.open(hex_dir / "CSLR49_LongScope_OliveTactical.png").convert("RGBA")
    hex_ld = Image.open(hex_dir / "CSLR49_LongScope_DesertTan.png").convert("RGBA")

    pale_lb = Image.open(pale_dir / "CSLR49_LongScope_TacticalBlack.png").convert("RGBA") if pale_dir.exists() else hex_lb
    pale_lo = Image.open(pale_dir / "CSLR49_LongScope_OliveTactical.png").convert("RGBA") if pale_dir.exists() else hex_lo
    pale_ld = Image.open(pale_dir / "CSLR49_LongScope_DesertTan.png").convert("RGBA") if pale_dir.exists() else hex_ld

    cur_lb = sprites[("LongScope", "TacticalBlack")]
    cur_lo = sprites[("LongScope", "OliveTactical")]
    cur_ld = sprites[("LongScope", "DesertTan")]

    def sup_profile(im):
        arr = np.asarray(im)[228:252, 405:465, :3].astype(np.float64)
        return (0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]).mean(axis=1)

    p_hex = sup_profile(hex_lb)
    p_pale = sup_profile(pale_lb)
    p_cur = sup_profile(cur_lb)

    w, h = 1800, 2120
    board = make_header(
        w, h, "PLATE FIX / 3-STAGE EVOLUTION",
        "三阶段进化对比：丝滑圆筒 × 宽广深浅色阶（鱼与熊掌兼得核验）",
        "STAGE 1 (OLD 3-BAND HEX PRISM)  vs  STAGE 2 (PREV PALE ROUND)  vs  STAGE 3 (FINAL HIGH-CONTRAST VIBRANT ROUND)",
    )

    # Row 1 & 2: 3-Column Dark-Slate Full-Rifle Evolution across TacticalBlack, OliveTactical, DesertTan
    cw, ch = 556, 226
    xs = (40, 622, 1204)
    y = 128

    stage_rows = [
        [
            ("① 旧版硬棱 · 黑铁（3段硬折线像六棱柱）", f"SPAN {p_hex.min():.0f}..{p_hex.max():.0f} | KINK 24", hex_lb, False),
            ("② 上轮圆润 · 黑铁（圆润但色阶变窄偏灰浅）", f"SPAN {p_pale.min():.0f}..{p_pale.max():.0f} | MED {np.median(p_pale):.0f}", pale_lb, False),
            ("③ 本轮终版 · 黑铁（丝滑圆润 + 深浅分明有金属劲）", f"SPAN {p_cur.min():.0f}..{p_cur.max():.0f} | MED {np.median(p_cur):.0f}", cur_lb, True),
        ],
        [
            ("① 旧版硬棱 · 军绿（消音管硬折棱 + 弹匣竖棱）", "OLD HEX | OLIVE", hex_lo, False),
            ("② 上轮圆润 · 军绿（消音管偏浅、暗面偏灰）", "PREV PALE | OLIVE", pale_lo, False),
            ("③ 本轮终版 · 军绿（浓郁军绿不发粉 + 深邃炮钢圆筒）", "RICH OD + SATIN STEEL", cur_lo, True),
        ],
        [
            ("① 旧版硬棱 · 沙色（消音管硬折棱 + 托底横切线）", "OLD HEX | DESERT", hex_ld, False),
            ("② 上轮圆润 · 沙色（沙色略偏浅粉、下机匣层次弱）", "PREV PALE | DESERT", pale_ld, False),
            ("③ 本轮终版 · 沙色（暖金狼棕不发粉 + 强明暗体积感）", "COYOTE FDE + SATIN STEEL", cur_ld, True),
        ],
    ]

    for cards in stage_rows:
        for c_idx, (lbl, badge, sp, hi) in enumerate(cards):
            x = xs[c_idx]
            bw = 3 if hi else 1
            fill_rect(board, x - bw, y - bw, cw + 2 * bw, ch + 2 * bw, ACCENT if hi else "#8e989c")
            fill_rect(board, x, y, cw, ch, "#1b2028")
            fill_rect(board, x, y, cw, 30, "#f9ece6" if hi else "#e5e8e6")
            draw_text(board, x + 10, y + 15, lbl, 13, "bold", ACCENT if hi else INK_MAIN)
            draw_text(board, x + cw - 10, y + 15, badge, 11, "mono", INK_SUB, "rm")
            paste_tile(board, sp, x + cw // 2, y + 30 + (ch - 30) // 2, 512)
        y += ch + 16

    # Section 2: 4x Red-Circle Suppressor Focus (3 Stages) + 3-Curve Luminance Dynamic Range Chart
    y += 8
    draw_text(board, 40, y, "红圈消音器 & 圆管脚架 4× 像素特写 + 实测截面色阶曲线对比（既无阶梯硬棱，又把灰度动态范围从 48 拉宽至 75）", 18, "bold", INK_MAIN)
    fill_rect(board, 40, y + 22, w - 80, 1, INK_LINE)
    y += 36

    sup_box = (374, 216, 500, 290)  # 126 x 74 -> 4x = 504 x 296
    zw, zh = 126 * 4, 74 * 4
    for idx, (cap, sp, hi) in enumerate([
        ("01  ① 旧版硬棱 4×（3 道生硬平行折线）", hex_lb, False),
        ("02  ② 上轮偏浅版 4×（圆润但中灰过宽、暗部下不去）", pale_lb, False),
        ("03  ③ 本轮高活力终版 4×（丝滑圆润 + 亮脊有神 + 暗部深沉）", cur_lb, True),
    ]):
        x = 40 + idx * (zw + 18)
        draw_text(board, x, y, cap, 13, "bold", ACCENT if hi else INK_SUB)
        zy = y + 20
        fill_rect(board, x - 2, zy - 2, zw + 4, zh + 4, ACCENT if hi else "#9aa3a6")
        fill_rect(board, x, zy, zw, zh, "#1b2028")
        sub4 = sp.crop(sup_box).resize((zw, zh), Image.Resampling.NEAREST)
        board.paste(sub4, (x, zy), sub4)

    # Right panel: 3-Curve Suppressor Luminance Cross-Section L(y)
    px_plot = 40 + 3 * (zw + 18)
    pw = w - 40 - px_plot
    ph = zh
    draw_text(board, px_plot, y, "04  消音器截面色阶曲线", 13, "bold", INK_MAIN)
    py_plot = y + 20
    fill_rect(board, px_plot - 1, py_plot - 1, pw + 2, ph + 2, "#9aa3a6")
    fill_rect(board, px_plot, py_plot, pw, ph, "#ffffff")

    d = ImageDraw.Draw(board)
    gx0, gy0, gw, gh = px_plot + 18, py_plot + 62, pw - 32, ph - 100
    fill_rect(board, gx0, gy0, gw, gh, "#f6f7f5")
    for lv in (35, 60, 85, 115):
        lx = int(round(gx0 + (lv - 30.0) / 90.0 * gw))
        d.line([(lx, gy0), (lx, gy0 + gh)], fill="#dce1de", width=1)
        draw_text(board, lx, gy0 + gh + 13, str(lv), 10, "mono", INK_SUB, "mm")

    def curve_pts(prof):
        return [
            (float(gx0 + (val - 30.0) / 90.0 * gw), float(gy0 + (i / max(1, len(prof) - 1)) * gh))
            for i, val in enumerate(prof)
        ]

    d.line(curve_pts(p_hex), fill="#95a0a6", width=2)
    d.line(curve_pts(p_pale), fill="#3b82a6", width=3)
    d.line(curve_pts(p_cur), fill=ACCENT, width=4)
    draw_text(board, gx0, py_plot + 14, "灰: ① 旧版硬阶梯 (58..100)", 11, "cn", "#6b767d")
    draw_text(board, gx0, py_plot + 30, "蓝: ② 上轮偏浅版 (52..100)", 11, "cn", "#2c6b8a")
    draw_text(board, gx0, py_plot + 46, f"红: ③ 本轮终版 ({p_cur.min():.0f}..{p_cur.max():.0f})", 11, "bold", ACCENT)
    draw_text(board, gx0 + gw // 2, py_plot + ph - 14, "亮度 L(y) 跨度对比", 11, "cn", INK_SUB, "mm")

    # Section 3: 4x Red-Line Stock Underside / Lower Receiver / Magazine Depth Check (Stage 2 Pale vs Stage 3 Rich!)
    y = py_plot + zh + 30
    draw_text(board, 40, y, "红线标注区（枪托底暗面 + 上/下机匣纵深 + 瞄具镜筒 + 弹匣凹格）4× 直面对照：上轮偏浅版 vs 本轮深浅分明终版", 18, "bold", INK_MAIN)
    fill_rect(board, 40, y + 22, w - 80, 1, INK_LINE)
    y += 36

    # Crop covering Stock underside + Lower/Upper Receiver + Scope + Top of Mag: (18, 166, 286, 326) -> 268 x 160 @ 3x = 804 x 480 (or 212 x 126 @ 4x = 848 x 504!)
    rear_box = (20, 198, 232, 322)  # 212 x 124 -> 4x = 848 x 496! Exact 4x integer nearest-neighbor!
    for idx, (cap, sp, hi) in enumerate([
        ("05  ② 上一轮偏浅版 4×：枪托下方暗边偏窄偏浅，上/下机匣与弹匣凹格灰度拉不开", pale_lb, False),
        ("06  ③ 本轮高活力终版 4×：顶倒角亮边有神、主平面沉稳、枪托底缘与下机匣深邃立体、镜筒圆润饱满", cur_lb, True),
    ]):
        x = 40 + idx * 872
        sub = sp.crop(rear_box)
        z4 = sub.resize((sub.width * 4, sub.height * 4), Image.Resampling.NEAREST)
        draw_text(board, x, y, cap, 14, "bold", ACCENT if hi else INK_SUB)
        zy = y + 20
        fill_rect(board, x - 2, zy - 2, z4.width + 4, z4.height + 4, ACCENT if hi else "#9aa3a6")
        fill_rect(board, x, zy, z4.width, z4.height, "#1b2028")
        board.paste(z4, (x, zy), z4)

    # Bottom Strip: 96px & 64px RimWorld Mud Check across all 6 Final Variants + Stage 2 Pale
    y += 124 * 4 + 34
    strip_w = w - 80
    mud = make_terrain_strip(strip_w, 122, "mud", seed=4955)
    board.paste(mud, (40, y))
    draw_text(board, 54, y + 16, "96 PX / 64 PX · 环世界泥地实测（暗部沉得下去且不糊黑团，高光有金属神采，六款色彩饱满不发粉）", 13, "bold", "#f5efe2")
    mud_items = [
        ("上轮黑铁(96)", pale_lb, 96, False),
        ("终版长黑铁(96)", cur_lb, 96, True),
        ("终版短黑铁(96)", sprites[("ShortScope", "TacticalBlack")], 96, True),
        ("终版长军绿(96)", cur_lo, 96, True),
        ("终版短军绿(96)", sprites[("ShortScope", "OliveTactical")], 96, True),
        ("终版长沙色(96)", cur_ld, 96, True),
        ("终版短沙色(96)", sprites[("ShortScope", "DesertTan")], 96, True),
        ("终版黑铁(64)", cur_lb, 64, True),
        ("终版军绿(64)", cur_lo, 64, True),
        ("终版沙色(64)", cur_ld, 64, True),
    ]
    sx_step = strip_w // len(mud_items)
    for i, (mlbl, msp, msz, mhi) in enumerate(mud_items):
        cx = 40 + i * sx_step + sx_step // 2
        paste_tile(board, msp, cx, y + 64, msz)
        draw_text(board, cx, y + 108, mlbl, 12, "bold" if mhi else "cn", "#ffd59e" if mhi else "#dcd6ca", "mm")

    board.save(out_path, format="PNG", compress_level=9)


def build_pk_and_dms_board(
    sprites: dict[tuple[str, str], Image.Image],
    textures_meta: dict[str, dict],
    out_path: Path,
) -> None:
    """Plate 01: 3-Way Final PK (Carbon Final vs Astra v2 vs Neon v4) + True DMS Originals + 96/64px."""
    w, h = 1720, 2060
    board = make_header(
        w, h, "PLATE 01 / 04",
        "三路终审 PK 与真 DMS 原版军械库同框实测",
        "CARBON FINAL (HIGH-DR CYLINDRICAL) vs ASTRA v2 vs NEON v4 + 6 ORIGINAL DMS-CORE WEAPONS",
    )

    astra_long = Image.open(ASTRA_DIR / "final" / "CSLR49_Astra_LongScope_TacticalBlack.png").convert("RGBA")
    astra_short = Image.open(ASTRA_DIR / "final" / "CSLR49_Astra_ShortScope_TacticalBlack.png").convert("RGBA")
    astra_olive = Image.open(ASTRA_DIR / "final" / "CSLR49_Astra_LongScope_OliveTactical.png").convert("RGBA")
    neon_long = Image.open(NEON_DIR / "final" / "CSLR49_LongScope_TacticalBlack.png").convert("RGBA")
    neon_short = Image.open(NEON_DIR / "final" / "CSLR49_ShortScope_TacticalBlack.png").convert("RGBA")
    neon_olive = Image.open(NEON_DIR / "final" / "CSLR49_LongScope_OliveTactical.png").convert("RGBA")

    m_lb = textures_meta["CSLR49_LongScope_TacticalBlack.png"]
    m_lo = textures_meta["CSLR49_LongScope_OliveTactical.png"]
    ca = m_lb["suppressor_cylinder_audit"]

    cw, ch = 528, 224
    xs = (40, 596, 1152)

    rows_pk = [
        [
            ("Carbon Final（定稿） · 长瞄黑铁", f"RIM {m_lb['clean_edge_outline_px_median']:.0f}px | CYL {ca['min_max_lum'][0]:.0f}..{ca['min_max_lum'][1]:.0f}", sprites[("LongScope", "TacticalBlack")], True),
            ("Astra v2 · 长瞄黑铁（形体准但过碎）", "RIM 4px | MICRO-NOISE", astra_long, False),
            ("Neon v4 · 长瞄黑铁（描边偏细/导轨齿碎）", "RIM 3.5px | WIRE BEVELS", neon_long, False),
        ],
        [
            ("Carbon Final（定稿） · 短瞄黑铁", "CAD 04 1:1 | HIGH-DR CYL", sprites[("ShortScope", "TacticalBlack")], True),
            ("Astra v2 · 短瞄黑铁", "CAD 04 1:1 | MICRO-NOISE", astra_short, False),
            ("Neon v4 · 短瞄黑铁", "THIN RIM | WIRE BEVELS", neon_short, False),
        ],
        [
            ("Carbon Final（定稿） · 长瞄军绿", f"RIM {m_lo['clean_edge_outline_px_median']:.0f}px | RICH OD", sprites[("LongScope", "OliveTactical")], True),
            ("Astra v2 · 长瞄军绿", "ASTRA OLIVE", astra_olive, False),
            ("Neon v4 · 长瞄军绿", "NEON OLIVE", neon_olive, False),
        ],
    ]

    y = 128
    for cards in rows_pk:
        for col_idx, (t, b, sp, hi) in enumerate(cards):
            draw_split_card(board, xs[col_idx], y, cw, ch, t, b, sp, highlight=hi)
        y += ch + 20

    draw_text(board, 40, y + 14, "真 DMS（失能机关 1.7）官方原厂武器贴图 1:1 原尺寸对照（检验描边厚重感、深浅色阶与色温统一性）", 18, "bold", INK_MAIN)
    fill_rect(board, 40, y + 34, w - 80, 1, INK_LINE)
    y += 48

    dms_refs = [
        ("DMS_MarksmanRifle.png（真 DMS 精确射手步枪）", "RIM 8px | B-R 0.0", DMS_WEAPONS_DIR / "DMS_MarksmanRifle.png"),
        ("DMS_AntiMaterialRifle.png（真 DMS 反器材步枪）", "RIM 7px | B-R 0.0", DMS_WEAPONS_DIR / "DMS_AntiMaterialRifle.png"),
        ("DMS_BattleRifle.png（真 DMS 战斗步枪）", "RIM 7px | B-R +1.0", DMS_WEAPONS_DIR / "DMS_BattleRifle.png"),
        ("DMS_AssaultRifle.png（真 DMS 突击步枪）", "RIM 7px | B-R 0.0", DMS_WEAPONS_DIR / "DMS_AssaultRifle.png"),
        ("DMS_HeavyMachineGun.png（真 DMS 重机枪）", "RIM 9px | B-R +1.0", DMS_WEAPONS_DIR / "DMS_HeavyMachineGun.png"),
        ("CSLR4.png（本项目现有狙击步枪标杆）", "RIM 5px | STARCCT", STARCCT_WEAPONS_DIR / "CSLR4.png"),
    ]
    loaded_dms = []
    for idx, (t, b, p) in enumerate(dms_refs):
        sp = Image.open(p).convert("RGBA")
        loaded_dms.append((t.split("（")[0], sp))
        cx = xs[idx % 3]
        cy = y + (idx // 3) * (ch + 18)
        draw_split_card(board, cx, cy, cw, ch, t, b, sp, highlight=False)

    y += 2 * (ch + 18) + 14

    draw_text(board, 40, y + 12, "RimWorld 游戏内手持 / 地面掉落真实尺度混排盲测（96 px 与 64 px · 泥地 / 草地 / 浅色装备栏）", 18, "bold", INK_MAIN)
    fill_rect(board, 40, y + 32, w - 80, 1, INK_LINE)
    y += 44

    lineup_items = [
        ("Carbon 长瞄", sprites[("LongScope", "TacticalBlack")], True),
        ("Carbon 短瞄", sprites[("ShortScope", "TacticalBlack")], True),
        ("Carbon 军绿", sprites[("LongScope", "OliveTactical")], True),
        ("Astra 长瞄", astra_long, False),
        ("Neon 长瞄", neon_long, False),
        ("DMS Marksman", loaded_dms[0][1], False),
        ("DMS AntiMat", loaded_dms[1][1], False),
        ("DMS Battle", loaded_dms[2][1], False),
        ("DMS Assault", loaded_dms[3][1], False),
        ("CSLR4 标杆", loaded_dms[5][1], False),
    ]

    strip_w = w - 80
    step_x = strip_w // len(lineup_items)

    mud_strip = make_terrain_strip(strip_w, 126, "mud", seed=4901)
    board.paste(mud_strip, (40, y))
    draw_text(board, 54, y + 16, "96 PX · 环世界压实泥地 (RimWorld Mud Terrain)", 13, "bold", "#f5efe2")
    for i, (lbl, sp, hi) in enumerate(lineup_items):
        cx = 40 + step_x * i + step_x // 2
        paste_tile(board, sp, cx, y + 64, 96)
        draw_text(board, cx, y + 112, lbl, 13, "bold" if hi else "cn", "#ffd59e" if hi else "#ece6da", "mm")
    y += 136

    grass_strip = make_terrain_strip(strip_w, 114, "grass", seed=4902)
    board.paste(grass_strip, (40, y))
    draw_text(board, 54, y + 15, "64 PX · 环世界草地缩放极限辨识度 (Grass 1x Pawn Scale)", 13, "bold", "#f5efe2")
    for i, (lbl, sp, hi) in enumerate(lineup_items):
        cx = 40 + step_x * i + step_x // 2
        paste_tile(board, sp, cx, y + 58, 64)
        draw_text(board, cx, y + 100, lbl, 12, "bold" if hi else "cn", "#ffd59e" if hi else "#ece6da", "mm")
    y += 124

    fill_rect(board, 40, y, strip_w, 108, "#e3e6e1")
    draw_text(board, 54, y + 15, "64 PX · 浅色装备栏 UI 对照 (Light Inventory Slot)", 13, "bold", INK_SUB)
    for i, (lbl, sp, hi) in enumerate(lineup_items):
        cx = 40 + step_x * i + step_x // 2
        paste_tile(board, sp, cx, y + 54, 64)
        draw_text(board, cx, y + 95, lbl, 12, "bold" if hi else "cn", ACCENT if hi else INK_SUB, "mm")

    board.save(out_path, format="PNG", compress_level=9)


def build_showcase_board(sprites: dict[tuple[str, str], Image.Image], out_path: Path) -> None:
    """Plate 02: Full 6-Variant Showcase across multi-backgrounds & 144/96/64px scales."""
    w, h = 1360, 1740
    board = make_header(
        w, h, "PLATE 02 / 04",
        "六款定稿全览与多尺度辨识度矩阵（高动态范围圆润精修）",
        "6 FINAL SPRITES (512x512 RGBA, RIGHT-FACING +X)  ·  LIGHT / DARK / TERRAIN & 144 / 96 / 64 PX",
    )

    col_xs = (40, 708)
    cw, ch = 612, 232
    for idx, sc in enumerate(SCOPES):
        title_cn = "长瞄准镜型  CS/OS18 LongScope" if idx == 0 else "短瞄准镜型  CAD Prism ShortScope"
        draw_text(board, col_xs[idx], 132, title_cn, 19, "bold", INK_MAIN)
        fill_rect(board, col_xs[idx], 152, cw, 2, INK_MAIN)

    y = 166
    for s_idx, (st_key, (st_cn, st_en, _)) in enumerate(STYLES.items()):
        for c_idx, sc in enumerate(SCOPES):
            code = f"{'AB'[c_idx]}{s_idx + 1}"
            draw_split_card(
                board,
                col_xs[c_idx],
                y,
                cw,
                ch,
                f"{code} · {st_cn}  ({st_en})",
                f"CSLR49_{sc}_{st_key}.png",
                sprites[(sc, st_key)],
                highlight=(s_idx == 0),
            )
        y += ch + 18

    y += 10
    draw_text(board, 40, y, "多背景 × 游戏内三档缩放检验（144 px / 96 px / 64 px 完整 512 画布等比缩放）", 18, "bold", INK_MAIN)
    fill_rect(board, 40, y + 22, w - 80, 1, INK_LINE)
    y += 36

    bgs = [
        ("浅色界面 (Light UI)", "#e4e7e2", INK_MAIN),
        ("暗色军械库 (Dark Arsenal UI)", "#1b2028", "#e8ecee"),
        ("环世界泥地 (RimWorld Dirt)", "mud", "#f5efe2"),
    ]
    band_h = 226
    for bg_label, bg_spec, txt_col in bgs:
        if bg_spec == "mud":
            board.paste(make_terrain_strip(w - 80, band_h, "mud", seed=4999), (40, y))
        else:
            fill_rect(board, 40, y, w - 80, band_h, bg_spec)
        draw_text(board, 56, y + 18, bg_label, 14, "bold", txt_col)

        for c_idx, sc in enumerate(SCOPES):
            ox = col_xs[c_idx]
            scale_centers = (ox + 205, ox + 392, ox + 534)
            tag = "LONG" if c_idx == 0 else "SHORT"
            for scx, px_n in zip(scale_centers, (144, 96, 64)):
                draw_text(board, scx, y + 40, f"{px_n} PX ({tag})", 12, "mono", txt_col, "mm")
            for s_idx, (st_key, (st_cn, _, sw_hex)) in enumerate(STYLES.items()):
                ry = y + 80 + s_idx * 52
                fill_rect(board, ox + 16, ry - 6, 14, 12, "#" + sw_hex)
                draw_text(board, ox + 38, ry, st_cn, 13, "cn", txt_col)
                for scx, px_n in zip(scale_centers, (144, 96, 64)):
                    paste_tile(board, sprites[(sc, st_key)], scx, ry, px_n)
        y += band_h + 14

    board.save(out_path, format="PNG", compress_level=9)


def build_ortho_bipod_board(sprites_4x: dict[tuple[str, str], Image.Image], out_path: Path) -> None:
    """Plate 03: CAD 04 1:1 Orthographic Overlay & 90-Degree Equal-Length Rigid Bipod Proof."""
    kin = verify_bipod_kinematics()
    ref_im = Image.open(REFS_DIR / "04_cslr49_cad_side_ortho_short_scope.png").convert("RGB")

    view_w, view_h = 1280, 500
    z = view_w / float(N)
    y_start = 160.0
    inv_scale = 1.0 / (S * z)
    crop_cad = ref_im.crop((17, 185, 1570, 774))
    off = ORIGIN + (np.array([0.0, y_start]) - N / 2.0) / S - np.array([17.0, 185.0])
    cad_panel = crop_cad.transform(
        (view_w, view_h),
        Image.Transform.AFFINE,
        (inv_scale, 0.0, float(off[0]), 0.0, inv_scale, float(off[1])),
        resample=Image.Resampling.BICUBIC,
        fillcolor="white",
    )

    sp4 = sprites_4x[("ShortScope", "TacticalBlack")].crop((0, int(4 * y_start), 4 * N, int(4 * (y_start + 200))))
    art_rgba = sp4.resize((view_w, view_h), Image.Resampling.LANCZOS)
    art_panel = Image.new("RGB", (view_w, view_h), "white")
    art_panel.paste(art_rgba, (0, 0), art_rgba)

    cad_mask = np.asarray(cad_panel.convert("L")) < 165
    rgba_arr = np.asarray(art_rgba)
    fg_mask = rgba_arr[:, :, 3] >= 128
    paint_mask = fg_mask & (rgba_arr[:, :, :3].max(axis=2) > 22)

    legend = [
        ("重合骨架", "#30474f"),
        ("贴图色块（收折脚架）", "#bf4b26"),
        ("CAD 独有（展开脚架）", "#257aa1"),
        ("DMS 厚实黑描边", "#b2bec2"),
    ]
    code = np.select([paint_mask & cad_mask, paint_mask, cad_mask, fg_mask], [0, 1, 2, 3], default=4)
    pal = np.array([rgb_tuple(c) for _, c in legend] + [(255, 255, 255)], dtype=np.uint8)
    delta_panel = Image.fromarray(pal[code], mode="RGB")

    w, h = view_w + 80, 1940
    board = make_header(
        w, h, "PLATE 03 / 04",
        "CAD 04 正交轮廓叠合与 90° 刚体脚架等长旋转核验",
        "1:1 ORTHOGRAPHIC REGISTRATION (X = 20..492 PX)  ·  EXACT 90-DEGREE RIGID BIPOD KINEMATICS",
    )

    panels = [
        ("01  CAD 04 正交原图（脚架展开基准）", cad_panel),
        ("02  Carbon Final 短瞄黑铁（高动态范围圆润消音器 + 前收折圆管脚架 · 2.5×）", art_panel),
        ("03  像素级正交叠合 + 90° 刚体等长圆弧核验", delta_panel),
    ]
    for idx, (ptitle, pim) in enumerate(panels):
        py = 152 + idx * 556
        draw_text(board, 40, py - 20, ptitle, 18, "bold", INK_MAIN)
        if idx == 2:
            for li, (lname, lcol) in enumerate(legend):
                lx = w - 40 - (4 - li) * 195
                fill_rect(board, lx, py - 27, 16, 13, lcol)
                draw_text(board, lx + 24, py - 20, lname, 14, "cn", INK_SUB)
        board.paste(pim, (40, py))
        fill_rect(board, 39, py - 1, view_w + 2, 1, INK_LINE)
        fill_rect(board, 39, py + view_h, view_w + 2, 1, INK_LINE)

        if idx == 2:
            def to_screen(xy):
                return np.array([40.0 + xy[0] * z, py + (xy[1] - y_start) * z])

            c_pt = to_screen(kin["pivot_xy_px"])
            d_pt = to_screen(kin["deployed_end_xy_px"])
            f_pt = to_screen(kin["folded_end_xy_px"])
            rad = float(np.linalg.norm(d_pt - c_pt))

            d = ImageDraw.Draw(board)
            arc_pts = [
                tuple((c_pt + rad * np.array([math.cos(t), math.sin(t)])).tolist())
                for t in np.linspace(0.0, math.pi / 2.0, 120)
            ]
            d.line(arc_pts, fill="white", width=6)
            d.line(arc_pts, fill="#1c262b", width=3)
            d.line([tuple(c_pt), tuple(d_pt)], fill="#257aa1", width=3)
            d.line([tuple(c_pt), tuple(f_pt)], fill="#bf4b26", width=3)
            for pt, col in ((c_pt, "#1c262b"), (d_pt, "#257aa1"), (f_pt, "#bf4b26")):
                d.ellipse((pt[0] - 6, pt[1] - 6, pt[0] + 6, pt[1] + 6), fill=col, outline="white", width=2)

            draw_text(board, c_pt[0] + 18, c_pt[1] + 74, f"90.0° 刚体旋转 (R = {kin['folded_length_px']:.2f} px)", 15, "bold", INK_MAIN)
            draw_text(board, w - 52, f_pt[1] - 24, f"收折末端 ({kin['folded_end_xy_px'][0]:.1f}, {kin['folded_end_xy_px'][1]:.2f}) · {kin['folded_length_px']:.2f} px", 14, "bold", "#bf4b26", "rm")
            draw_text(board, d_pt[0] - 18, d_pt[1] - 14, f"展开末端长 {kin['deployed_length_px']:.2f} px", 15, "bold", "#257aa1", "rm")

    by = 1825
    fill_rect(board, 40, by, view_w, 82, "#e4e7e2")
    stats = [
        ("共用枢轴坐标", f"({kin['pivot_xy_px'][0]:.2f}, {kin['pivot_xy_px'][1]:.2f}) px"),
        ("展开 / 收折刚体轴长", f"{kin['deployed_length_px']:.2f} px  /  {kin['folded_length_px']:.2f} px (Δ = 0.0000 px)"),
        ("收折尖端距消音管前端", f"492.0 - {kin['folded_end_xy_px'][0]:.1f} = {kin['folded_toe_to_muzzle_px']:.1f} px"),
    ]
    for si, (sk, sv) in enumerate(stats):
        sx = 64 + si * 425
        draw_text(board, sx, by + 24, sk, 14, "cn", INK_SUB)
        draw_text(board, sx, by + 54, sv, 18, "bold", INK_MAIN)

    board.save(out_path, format="PNG", compress_level=9)


def build_closeups_board(sprites: dict[tuple[str, str], Image.Image], out_path: Path) -> None:
    """Plate 04: True 4x Nearest-Neighbor Pixel Audit (High-DR Cylindrical + Crisp Flat Planes)."""
    w, h = 1640, 1960
    board = make_header(
        w, h, "PLATE 04 / 04",
        "4× 真实像素级最近邻特写检查（宽色阶圆筒、深浅块面、厚描边与透明镂空）",
        "4x NEAREST-NEIGHBOR PIXEL AUDIT FROM ACTUAL 512x512 PNGs  ·  HIGH-CONTRAST SATIN CYLINDERS",
    )

    dms_mr = Image.open(DMS_WEAPONS_DIR / "DMS_MarksmanRifle.png").convert("RGBA")
    astra_l = Image.open(ASTRA_DIR / "final" / "CSLR49_Astra_LongScope_TacticalBlack.png").convert("RGBA")

    crops = [
        ("01  Carbon 长瞄宽色阶圆润镜筒与斜撑桥座（缎面亮脊 + 深邃暗部 + 竖圆柱顶钮）", sprites[("LongScope", "TacticalBlack")], (118, 156, 314, 248)),
        ("02  真 DMS 原厂参照：DMS_MarksmanRifle 瞄具与机匣（标尺：外描边权重与深浅对比）", dms_mr, (130, 196, 326, 288)),
        ("03  Carbon 短瞄圆润镜身与快拆桥座镂空（严格 90° 正交端面 / 深浅饱满圆筒体）", sprites[("ShortScope", "TacticalBlack")], (148, 168, 344, 260)),
        ("04  对比 Astra v2 同部位（可见过密导轨锯齿、刻度线、螺丝点与偏细外描边）", astra_l, (118, 156, 314, 248)),
        ("05  Carbon 浓郁军绿机匣与深凹格 2×3 弹匣（不发粉浓郁 OD + 上下机匣深浅分明）", sprites[("LongScope", "OliveTactical")], (124, 214, 320, 342)),
        ("06  Carbon 暖金沙色枪托与深邃托底暗缘（狼棕底暗面扎实、一体平整橡胶托底）", sprites[("ShortScope", "DesertTan")], (8, 212, 204, 340)),
        ("07  Carbon 平整阶梯护木对比高光泽度圆筒消音器（平面装甲 vs 缎面金属圆管）", sprites[("ShortScope", "OliveTactical")], (262, 210, 458, 296)),
        ("08  Carbon 宽色阶圆润一体消音器、深环形双槽与圆管脚架（37..112 色阶跨度 + 4-6px 净空隙）", sprites[("LongScope", "TacticalBlack")], (310, 216, 506, 302)),
    ]

    cols_x = (40, 848)
    y_cursor = [142, 142]
    for idx, (ctitle, src_im, box) in enumerate(crops):
        col = idx % 2
        x = cols_x[col]
        y = y_cursor[col]
        sub = src_im.crop(box)
        zoom = sub.resize((sub.width * 4, sub.height * 4), Image.Resampling.NEAREST)
        draw_text(board, x, y, ctitle, 14, "bold", ACCENT if "Carbon" in ctitle else INK_SUB)
        zy = y + 20
        zw, zh = zoom.size
        chk = np.indices((zh // 8 + 1, zw // 8 + 1)).sum(axis=0) % 2
        chk_gray = np.where(chk == 0, 224, 236).astype(np.uint8)
        chk_tile = np.repeat(np.repeat(chk_gray, 8, axis=0), 8, axis=1)[:zh, :zw]
        chk_im = Image.fromarray(np.dstack([chk_tile, chk_tile, chk_tile]), mode="RGB")
        chk_im.paste(zoom, (0, 0), zoom)
        fill_rect(board, x - 1, zy - 1, zw + 2, zh + 2, "#aeb6b2")
        board.paste(chk_im, (x, zy))
        y_cursor[col] = zy + zh + 30

    board.save(out_path, format="PNG", compress_level=9)


# ---------------------------------------------------------------------------
# Entrypoint, Metrics Export & Multi-Process Determinism Verification
# ---------------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate_once(out_root: Path, textures_only: bool = False) -> dict:
    final_dir = out_root / "final"
    final_dir.mkdir(parents=True, exist_ok=True)

    kin = verify_bipod_kinematics()
    sprites_1x, sprites_4x = build_all_sprites(make_4x=not textures_only)

    textures_meta = {}
    for sc, st, fname in VARIANTS:
        fpath = final_dir / fname
        im = sprites_1x[(sc, st)]
        im.save(fpath, format="PNG", compress_level=9)
        info = analyze_texture(Image.open(fpath))
        info["sha256"] = sha256_file(fpath)
        info["bytes"] = fpath.stat().st_size
        textures_meta[fname] = info

    for sc in SCOPES:
        a_ref = np.asarray(Image.open(final_dir / f"CSLR49_{sc}_TacticalBlack.png"))[:, :, 3]
        for st in ("OliveTactical", "DesertTan"):
            a_cur = np.asarray(Image.open(final_dir / f"CSLR49_{sc}_{st}.png"))[:, :, 3]
            require(np.array_equal(a_ref, a_cur), f"Alpha mismatch across finishes for {sc}")

    metrics_payload = {
        "all_passed": True,
        "generator": "generate_cslr49_carbon.py",
        "version": "Oracle Carbon Final (High-Contrast Cylindrical)",
        "ssaa_per_axis": SS,
        "nominal_outer_outline_px": OUTLINE_OUTER,
        "nominal_cutout_outline_px": OUTLINE_CUTOUT,
        "bipod_kinematics": kin,
        "textures": textures_meta,
    }
    (out_root / "texture_metrics.json").write_text(
        json.dumps(metrics_payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    if not textures_only:
        build_pk_and_dms_board(sprites_1x, textures_meta, out_root / "cslr49_pk_dms_lineup.png")
        build_showcase_board(sprites_1x, out_root / "cslr49_showcase.png")
        build_ortho_bipod_board(sprites_4x, out_root / "cslr49_ortho_bipod_proof.png")
        build_closeups_board(sprites_1x, out_root / "cslr49_closeups.png")
        if (ARCHIVE_HEX_DIR / "final").exists() and (PREV_PALE_DIR / "final").exists():
            build_cylindrical_fix_compare_board(sprites_1x, out_root / "cslr49_cylindrical_fix_compare.png")

    return metrics_payload


def run_determinism_verification(target_root: Path) -> dict:
    """Spawn two independent Python subprocesses with distinct PYTHONHASHSEEDs and verify byte-exact SHA-256."""
    runs = []
    for seed in ("101", "9973"):
        with tempfile.TemporaryDirectory(prefix="cslr49_carbon_det_") as tmp:
            tmp_path = Path(tmp)
            env = os.environ.copy()
            env["PYTHONHASHSEED"] = seed
            cmd = [
                sys.executable,
                "-B",
                str(SCRIPT),
                "--textures-only",
                "--out-dir",
                str(tmp_path),
            ]
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True, check=True)
            hashes = {}
            for _, _, fname in VARIANTS:
                hashes[fname] = sha256_file(tmp_path / "final" / fname)
            hashes["texture_metrics.json"] = sha256_file(tmp_path / "texture_metrics.json")
            runs.append({"pythonhashseed": seed, "sha256": hashes, "stdout": proc.stdout.strip()})

    primary_hashes = {
        fname: sha256_file(target_root / "final" / fname) for _, _, fname in VARIANTS
    }
    primary_hashes["texture_metrics.json"] = sha256_file(target_root / "texture_metrics.json")

    byte_identical = (
        runs[0]["sha256"] == runs[1]["sha256"] == primary_hashes
    )
    require(byte_identical, "Determinism check failed across independent subprocess runs!")

    report = {
        "byte_exact_deterministic": True,
        "independent_subprocess_runs": 2,
        "hash_seeds_tested": ["101", "9973"],
        "verified_files": primary_hashes,
        "runs": runs,
    }
    (target_root / "determinism_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate CS/LR49 Carbon Final RimWorld/DMS textures.")
    parser.add_argument("--textures-only", action="store_true", help="Generate only final/*.png and texture_metrics.json.")
    parser.add_argument("--verify-determinism", action="store_true", help="Run dual independent subprocess SHA-256 check.")
    parser.add_argument("--out-dir", type=Path, default=ROOT, help="Output directory (defaults to script folder).")
    args = parser.parse_args()

    out_root = args.out_dir.resolve()
    generate_once(out_root, textures_only=args.textures_only)
    if args.verify_determinism:
        run_determinism_verification(out_root)


if __name__ == "__main__":
    main()
