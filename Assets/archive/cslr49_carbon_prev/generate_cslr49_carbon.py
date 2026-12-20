"""CS/LR49 9mm Integrally Suppressed Sniper Rifle — Oracle Carbon Final.

RimWorld 1.7 / Dead Man's Switch (DMS) Native-Style 512x512 RGBA Weapon Sprites.

Design Synthesis (Carbon Final):
  1. Geometric & Structural Fidelity (from CAD 04 & Zhuhai Airshow 01/02):
     - Exact 90-degree orthographic side profile mapped 1:1 to CAD 04
       (painted body x = 20.0..492.0, S = 472 / 1550 px/src_px).
     - Forward-raked buttpad, concave upward-sweeping cheek comb, vertical
       folding hinge, stepped M-LOK handguard with protruding gas-regulator
       plug, massive 9mm integral suppressor with dual front ring grooves,
       curved 9mm reinforced polymer magazine, swept cantilever LongScope
       (CS/OS18) mount, and CAD-exact ShortScope prism sight with skeletonized
       riser mount.
     - Single-definition 90-degree rigid-body rotated forward-folded bipod:
       pivot (364.30, 270.92), deployed toe (364.30, 355.12), folded toe
       (448.50, 270.92), exact rigid length 84.2000 px (delta = 0.000000000 px),
       maintaining a clean continuous alpha == 0 air gap below the suppressor.
  2. True RimWorld / DMS Visual Grammar & Decisive Subtraction:
     - Bold DMS/RimWorld outer black silhouette outline (6.15 px nominal radius ->
       6-7 px solid black outer contour, matching real DMS weapon lineup weight
       at 512px, 96px, and 64px) paired with smart concave gap preservation and
       crisp 1.80 px internal aperture cutouts.
     - Pure discrete palette-ID block adjacency on an 8x supersampled lattice
       (zero internal 1px dark wrapper boxes around sub-parts, zero random pixel
       grain, zero Lanczos overshoot halos, >82% dead-flat interior neighbor
       pixels — matching DMS_MarksmanRifle / DMS_AntiMaterialRifle blockiness).
     - Aggressive subtraction of non-RimWorld micro-noise: removed buzz-saw
       36-tooth Picatinny outer silhouettes (replaced with smooth DMS outer
       contour + bold wide rail blocks), removed turret ruler micro-ticks,
       ring clamp screw dots, oblique blue lens protrusion, left-side-mirrored
       micro-text and bright magwell sticker, 18 grip serration ticks, 9 buttpad
       scratches, 3rd row of cramped bottom handguard slots, and 1px wire rims.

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
    "TacticalBlack": ("战术黑铁", "TACTICAL BLACK", "4c4c4d"),
    "OliveTactical": ("橄榄军绿", "OLIVE TACTICAL", "5c6649"),
    "DesertTan":     ("荒漠沙色", "DESERT TAN",     "9c8566"),
}
VARIANTS = [
    (sc, st, f"CSLR49_{sc}_{st}.png")
    for sc in SCOPES
    for st in STYLES
]

# ---------------------------------------------------------------------------
# True DMS-Calibrated Discrete Flat Palettes (Dead-Neutral Charcoal B-R ~ 0.0)
# ---------------------------------------------------------------------------

METAL = {
    "air":          "000000",  # Transparent / pure black outline matte
    "seam":         "202021",  # (32,32,33) Major assembly division groove & port cavity
    "rubber":       "2e2e2f",  # (46,46,47) Buttpad, mag pockets/heel, bipod ski-foot
    "dark_metal":   "3a3a3b",  # (58,58,59) Rails, grip body, tube shadow band, mag frame
    "iron":         "474748",  # (71,71,72) Mag surface, scope mount/rings, grip panel, bipod
    "gunsteel":     "525253",  # (82,82,83) Suppressor & scope broad flat mid-band
    "light_steel":  "646465",  # (100,100,101) Suppressor & scope top band, rail blocks, mount hi
    "bright_steel": "787879",  # (120,120,121) Brushed bolt carrier upper flat
}

FINISH = {
    "TacticalBlack": {
        "slot":  "222223",  # (34,34,35) Handguard M-LOK slots & >>> chevrons
        "low":   "373738",  # (55,55,56) Lower bevels, stock pockets, magwell recess
        "base":  "434344",  # (67,67,68) Lower receiver main face, upper relief slab
        "coat":  "4e4e4f",  # (78,78,79) Main flat side armor plane (stock/upper/handguard)
        "crown": "646465",  # (100,100,101) Crisp top light-catching chamfer plane
    },
    "OliveTactical": {
        "slot":  "24281d",  # (36,40,29)
        "low":   "3f4632",  # (63,70,50)
        "base":  "4f583e",  # (79,88,62)
        "coat":  "5e684a",  # (94,104,74) Grounded military OD green
        "crown": "78845e",  # (120,132,94)
    },
    "DesertTan": {
        "slot":  "3a3125",  # (58,49,37)
        "low":   "6e5d46",  # (110,93,70)
        "base":  "877357",  # (135,115,87)
        "coat":  "9e8767",  # (158,135,103) Matte military FDE / Coyote sand
        "crown": "b9a07d",  # (185,160,125)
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


def rect_src(x0: float, y0: float, x1: float, y1: float) -> np.ndarray:
    return np.array(((x0, y0), (x1, y0), (x1, y1), (x0, y1)), dtype=np.float64)


def chamfer_rect_src(x0: float, y0: float, x1: float, y1: float, c: float) -> np.ndarray:
    return np.array([
        (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
        (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
    ], dtype=np.float64)


def disk_src(cx: float, cy: float, r: float, steps: int = 48) -> np.ndarray:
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


class CarbonCanvas:
    """Discrete palette-ID supersampled canvas with exact EDT DMS outline synthesis."""

    def __init__(self, base: "CarbonCanvas | None" = None):
        if base is None:
            self.mat = np.zeros((H, W), dtype=np.uint8)
            self.grp = np.zeros((H, W), dtype=np.uint8)
        else:
            self.mat = base.mat.copy()
            self.grp = base.grp.copy()

    def paint(self, shape, col: str, pen_src: float = 0.0, closed: bool = False, group: int = GRP_NONE):
        sl, mask = raster_patch(shape, pen_src=pen_src, closed=closed)
        if sl is None:
            return
        hit = mask > 0
        cid = IDS[col]
        self.mat[sl][hit] = cid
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

    def box(self, x0: float, y0: float, x1: float, y1: float, col: str, group: int = GRP_NONE):
        self.paint(rect_src(x0, y0, x1, y1), col, group=group)

    def cbox(self, x0: float, y0: float, x1: float, y1: float, c: float, col: str, group: int = GRP_NONE):
        self.paint(chamfer_rect_src(x0, y0, x1, y1, c), col, group=group)

    def paint_512(self, pts_512, col: str, group: int = GRP_NONE):
        self.paint(src_from_512(pts_512), col, group=group)

    def build_alpha_and_fill_crevices(self) -> np.ndarray:
        """Synthesize bold 6.15px DMS outer outline while preserving internal cutouts & bipod gap."""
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

        # Smart concave channel width limit ONLY inside the suppressor <-> folded bipod channel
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

        # Return bridged exterior V-notch pockets deeper than outline width to DMS dark seam
        opaque_depth = ndimage.distance_transform_edt(alpha_u8 == 255) / float(SS)
        max_allowed = np.where(holes, OUTLINE_CUTOUT + 0.30, eff_outer + 0.30)
        pooled_crevice = (~fg) & (alpha_u8 == 255) & (opaque_depth > max_allowed)
        self.mat[pooled_crevice] = IDS["seam"]

        return alpha_u8

    def render(self, style: str, alpha_ss: np.ndarray, scale: int = 1) -> Image.Image:
        palette_map = METAL | FINISH[style]
        lut = np.array([rgb_tuple(palette_map[k]) for k in PALETTE_KEYS], dtype=np.uint8)

        target_w = N * scale
        target_h_band = (N - 2 * TRIM) * scale
        out = np.zeros((N * scale, N * scale, 4), dtype=np.uint8)
        band = out[TRIM * scale : (N - TRIM) * scale]

        band[:, :, 3] = cv2.resize(alpha_ss, (target_w, target_h_band), interpolation=cv2.INTER_AREA)
        for ch in range(3):
            band[:, :, ch] = cv2.resize(lut[:, ch][self.mat], (target_w, target_h_band), interpolation=cv2.INTER_AREA)

        band[band[:, :, 3] < 255, :3] = 0
        return Image.fromarray(out, mode="RGBA")


# ---------------------------------------------------------------------------
# Rigid-Body Equal-Length Tactical Bipod (Pure DMS Flat Block Adjacency)
# ---------------------------------------------------------------------------

# Pure DMS 2-tone block adjacency (zero thin 1px wrapper boxes around collar or foot!)
BIPOD_LEG_FACES: tuple[tuple[str, list[tuple[float, float]]], ...] = (
    # Outer leg main barrel (clean 2-band DMS flat cylinder)
    ("dark_metal", [(-3.7, 0.0), (3.7, 0.0), (3.7, 52.0), (-3.7, 52.0)]),
    ("gunsteel",   [(-0.5, 4.0), (3.7, 4.0), (3.7, 52.0), (-0.5, 52.0)]),
    # Bold locking collar block (contrasting flat iron + light_steel top, zero wrapper ring)
    ("dark_metal", [(-4.7, 51.5), (4.7, 51.5), (4.7, 63.0), (-4.7, 63.0)]),
    ("iron",       [(-1.0, 51.5), (4.7, 51.5), (4.7, 63.0), (-1.0, 63.0)]),
    ("light_steel",[(1.6, 51.5),  (4.7, 51.5), (4.7, 63.0), (1.6, 63.0)]),
    # Inner telescoping leg rod (2 flat tiers)
    ("dark_metal", [(-2.8, 63.0), (2.8, 63.0), (2.8, 77.2), (-2.8, 77.2)]),
    ("light_steel",[(-0.2, 63.0), (2.8, 63.0), (2.8, 77.2), (-0.2, 77.2)]),
    # Bold tactical ski-foot pad (exact toe at v = LEG_LEN = 84.20)
    ("rubber",     [(-6.4, 76.8), (-3.8, 78.4), (3.8, 78.4), (6.4, 76.8),
                    (6.4, 81.4), (4.6, LEG_LEN - 0.25), (2.2, LEG_LEN),
                    (-2.2, LEG_LEN), (-4.6, LEG_LEN - 0.25), (-6.4, 81.4)]),
    ("iron",       [(-1.2, 78.4), (3.8, 78.4), (6.4, 76.8), (6.4, 81.0),
                    (4.2, 82.2), (-1.2, 82.2)]),
)


def iter_bipod_leg(folded: bool):
    for col, pts in BIPOD_LEG_FACES:
        v = np.asarray(pts, dtype=np.float64)
        world = PIVOT + (v @ TURN.T if folded else v)
        yield col, world


def verify_bipod_kinematics() -> dict:
    down = np.vstack([pts for _, pts in iter_bipod_leg(False)])
    fwd = np.vstack([pts for _, pts in iter_bipod_leg(True)])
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
# CS/LR49 Component Geometry (CAD 04 Locked + Pure DMS Flat Block Adjacency)
# ---------------------------------------------------------------------------


def draw_stock(c: CarbonCanvas) -> None:
    """CAD 04 exact concave cheek comb & angled buttpad, 2 pure flat DMS pockets."""
    stock_poly = (
        "18 362 24 356 54 356 66 364 296 364 346 356 377 343 399 327 "
        "404 327 404 448 142 448 122 454 112 470 96 541 86 555 44 555 37 547"
    )
    c.paint(stock_poly, "low")
    stock_mask = c.mat != 0

    # Broad flat side coat plane & crisp top cheek comb (crown) reaching outer boundary cleanly
    c.paint_clipped(
        "52 363 296 363 346 355 377 342 404 326 404 426 132 426 110 436 94 480 68 480",
        "coat",
        stock_mask,
    )
    c.paint_clipped(
        "52 363 296 363 346 355 377 342 404 326 404 347 375 360 342 373 296 379 55 379",
        "crown",
        stock_mask,
    )

    # Two bold, pure single-value flat DMS recesses (like DMS_MarksmanRifle stock pockets!)
    c.paint_clipped("78 393 198 393 192 414 82 414", "low", stock_mask)
    c.paint_clipped("218 393 338 393 330 414 212 414", "low", stock_mask)

    # Forward-raked rubber buttpad (clipped strictly to stock silhouette, zero protruding heel!)
    c.paint_clipped("16 354 53 354 78 558 32 558", "rubber", stock_mask)
    c.paint_clipped("16 354 47 354 58 446 22 446", "dark_metal", stock_mask)
    c.paint_clipped("50 354 57 354 81 558 74 558", "seam", stock_mask)

    # Vertical folding hinge knuckle (clean flat block + single internal seam line)
    c.paint_clipped(rect_src(375, 326, 381, 449), "seam", stock_mask)
    c.paint_clipped(rect_src(381, 326, 404, 449), "base", stock_mask)
    c.paint_clipped(rect_src(381, 326, 404, 353), "crown", stock_mask)


def draw_lower_and_mag(c: CarbonCanvas) -> None:
    """CAD 04 locked grip, open trigger guard, and pure flat 2x3 DMS curved magazine."""
    # Pistol grip (tightened CAD 04 front finger undercut at x_src=468, 2 pure flat planes)
    c.paint(
        "432 435 560 442 544 518 523 522 485 624 479 652 474 660 "
        "397 630 397 618 463 498 468 480 462 461 445 450",
        "dark_metal",
    )
    c.paint("476 476 534 476 530 508 513 514 471 623 418 603 469 503", "iron")
    # Solid rubber grip heel block (zero thin wrapper ring)
    c.paint("400 611 482 639 478 654 474 660 397 630 397 618", "rubber")

    # Trigger guard frame & open transparent window
    c.paint("530 452 678 448 670 470 655 490 638 522 598 530 578 530 534 520", "low")
    c.paint("536 456 668 452 652 485 635 515 598 523 579 523 540 515", "base")
    c.paint(
        "554 473 563 465 630 465 640 475 636 505 626 514 594 520 563 514 554 505",
        "air",
    )
    # Chunky flat trigger shoe & CAD-slimmed paddle mag release
    c.paint("572 462 590 462 587 480 594 493 582 491 576 481", "dark_metal", group=GRP_TRIGGER)
    c.paint("574 463 582 463 584 481 591 492 583 490 577 481", "light_steel", group=GRP_TRIGGER)
    c.paint("644 470 660 469 638 531 631 531 635 511", "rubber")

    # Curved 9mm Polymer Magazine (pure DMS block contrast, zero wrapper rings, zero white wires)
    c.paint(
        "663 444 789 449 797 539 809 608 823 662 820 676 714 698 695 679 674 567",
        "iron",
    )
    # Subtle rear shadow band & front light-catch strip (3 clean vertical planes across curved mag)
    c.paint("663 444 700 446 720 694 714 698 695 679 674 567", "dark_metal")
    c.paint("773 458 789 458 797 542 809 612 822 662 806 666 787 558", "gunsteel")

    def mag_uv(u: float, v: float) -> np.ndarray:
        return np.array([
            683.0 + 103.0 * u + 13.0 * v + 21.0 * v * v,
            470.0 + 210.0 * v - u * (2.0 + 25.0 * v),
        ], dtype=np.float64)

    for v0, vh in ((0.07, 0.22), (0.37, 0.23), (0.68, 0.23)):
        for u0 in (0.07, 0.54):
            uw = 0.35
            cell = np.array([
                mag_uv(u0, v0),
                mag_uv(u0 + uw, v0),
                mag_uv(u0 + uw, v0 + vh),
                mag_uv(u0, v0 + vh),
            ])
            c.paint(cell, "rubber")

    # Top magwell insertion shadow & bold solid rubber floorplate
    c.paint("666 456 790 456 791 476 670 480", "seam")
    c.paint("692 677 826 654 831 677 719 703 695 698", "rubber")


def draw_receiver(c: CarbonCanvas) -> None:
    """Pure DMS monolithic receiver planes: NO wireframe border boxes on relief slab or magwell!"""
    # Receiver master block
    c.box(402, 326, 408, 448, "seam")
    c.paint(
        "406 328 844 328 844 446 832 448 822 462 677 462 673 476 648 476 "
        "638 464 458 464 446 450 406 448",
        "base",
    )
    # Upper receiver broad flat side coat + crisp top chamfer crown
    c.paint("406 330 843 330 843 403 640 403 624 412 406 412", "coat")
    c.box(406, 330, 843, 353, "crown")

    # Single bold DMS dark structural seam dividing upper and lower receiver
    c.paint("406 409 624 409 652 462 644 462 618 416 406 416", "seam")
    c.box(644, 400, 843, 407, "seam")

    # Rear upper relief slab: ONE clean solid flat block (zero dark outline frame!)
    c.cbox(448, 353, 640, 386, 3.0, "base")

    # Ejection port: clean dark pocket + bold 2-block flat steel bolt (DMS_MarksmanRifle style!)
    c.cbox(666, 344, 794, 389, 4.0, "seam")
    c.box(675, 350, 784, 383, "gunsteel")
    c.box(675, 350, 784, 366, "bright_steel")
    c.box(745, 350, 752, 383, "dark_metal")

    # Magwell recess: ONE calm solid flat block (zero double-ring box, zero white sticker!)
    c.cbox(680, 415, 766, 454, 3.0, "low")

    # Simple DMS flat selector switch
    c.paint(disk_src(536, 438, 10.5), "low")
    c.paint("510 432 538 434 542 439 538 443 510 439", "dark_metal")


def draw_handguard_and_suppressor(c: CarbonCanvas) -> None:
    """Pure 3-band flat DMS suppressor + stepped handguard touching outer outline cleanly."""
    # 1. Massive 9mm Integral Suppressor (x_src = 1046..1568, y_src = 351..435)
    c.box(1046, 351, 1568, 435, "dark_metal", group=GRP_UPPER_FRONT)
    c.box(1046, 351, 1568, 410, "gunsteel", group=GRP_UPPER_FRONT)
    c.box(1046, 351, 1568, 376, "light_steel", group=GRP_UPPER_FRONT)

    # Clean DMS muzzle dual grooves (2 crisp solid dark bands, zero fussy sub-slivers)
    for gx in (1520, 1543):
        c.box(gx, 351, gx + 10, 435, "rubber", group=GRP_UPPER_FRONT)
        c.box(gx, 410, gx + 10, 435, "seam", group=GRP_UPPER_FRONT)

    # 2. Protruding Gas-Regulator Plug (clean 2-tone steel block, zero dark wrapper ring)
    c.box(1014, 338, 1048, 372, "dark_metal")
    c.box(1014, 338, 1048, 353, "light_steel")

    # 3. Internal-only dark separation seam where handguard overlaps suppressor & receiver
    c.box(841, 330, 847, 446, "seam")
    c.paint("1022 369 1226 374 1252 384 1252 418 1236 436 1228 436 1242 414 1242 390 1022 378", "seam", group=GRP_UPPER_FRONT)

    # 4. Stepped M-LOK Handguard Chassis (reaches outer black outline directly without seam double-lining!)
    c.paint(
        "846 330 1016 330 1016 367 1026 376 1222 380 1246 388 "
        "1246 415 1233 438 846 438",
        "low",
        group=GRP_UPPER_FRONT,
    )
    c.paint(
        "846 330 1016 330 1016 367 1026 376 1222 380 1246 388 "
        "1246 414 846 414",
        "coat",
    )
    c.box(846, 330, 1016, 350, "crown")
    c.paint("1024 376 1222 380 1245 388 1245 394 1024 389", "crown")

    # Upper rear step: 2 bold flat dark M-LOK slots
    for sx in (865, 941):
        c.cbox(sx, 353, sx + 55, 366, 3.0, "slot")

    # Mid band rear: 3 bold muzzle-facing >>> chevrons
    for cx in (863, 889, 915):
        c.paint([
            (cx, 381), (cx + 13, 381), (cx + 23, 395),
            (cx + 13, 409), (cx, 409), (cx + 10, 395),
        ], "slot")

    # Mid band forward: 3 bold horizontal M-LOK slots
    for sx in (958, 1050, 1142):
        c.cbox(sx, 389, sx + 66, 405, 3.5, "slot")

    # Solid lower handguard rail bar (smooth DMS bottom contour, zero buzz-saw teeth)
    c.paint("846 438 1230 438 1220 454 846 454", "dark_metal", group=GRP_UPPER_FRONT)
    c.box(846, 437, 1229, 441, "seam", group=GRP_UPPER_FRONT)


def draw_rails(c: CarbonCanvas) -> None:
    """Smooth DMS outer rail contour + bold wide rectangular rail blocks."""
    c.box(406, 320, 1016, 331, "dark_metal")
    c.box(406, 329, 1016, 332, "seam")
    for rx in range(418, 1000, 68):
        c.box(rx, 320, min(rx + 44, 1006), 328, "light_steel")


def draw_folded_bipod(c: CarbonCanvas) -> None:
    """Pure DMS block-shaded clamp + exact 90-deg rigid-rotated forward-folded bipod."""
    # Under-rail mount clamp block (no seam wrapper box)
    c.paint("1120 452 1194 452 1194 486 1180 518 1124 518 1118 504", "dark_metal", group=GRP_BIPOD)
    c.box(1124, 454, 1190, 466, "iron", group=GRP_BIPOD)

    # Exact 90-degree rotated rigid leg polygons
    for col, world_pts in iter_bipod_leg(folded=True):
        c.paint_512(world_pts, col, group=GRP_BIPOD)

    # Clean flat pivot saddle & single bold flat pivot circle (like DMS_AntiMaterialRifle!)
    c.cbox(1122, 474, 1184, 518, 6.0, "dark_metal", group=GRP_BIPOD)
    c.box(1124, 474, 1182, 488, "iron", group=GRP_BIPOD)
    px_src, py_src = src_from_512(PIVOT)
    c.paint(disk_src(px_src, py_src, 11.0), "light_steel", group=GRP_BIPOD)


def draw_long_scope(c: CarbonCanvas) -> None:
    """CS/OS18 Long Sniper Scope in true DMS_MarksmanRifle monolithic mount-vs-tube contrast!"""
    # 1. Scope Tube & Bell FIRST (dark_metal / gunsteel / light_steel 3-band flat cylinder)
    # Ocular bell + zoom step (x_src = 330..452)
    c.box(330, 205, 452, 266, "dark_metal")
    c.box(330, 205, 452, 247, "gunsteel")
    c.box(330, 205, 452, 222, "light_steel")
    c.box(330, 205, 348, 266, "rubber")
    c.box(414, 202, 446, 268, "dark_metal")
    c.box(414, 202, 446, 245, "iron")
    c.box(414, 202, 446, 220, "light_steel")

    # Main 30mm tube (x_src = 452..712)
    c.box(452, 213, 712, 259, "dark_metal")
    c.box(452, 213, 712, 245, "gunsteel")
    c.box(452, 213, 712, 226, "light_steel")

    # Flared objective bell (x_src = 710..788, flat square 90-deg front hood)
    c.paint("710 213 752 200 788 200 788 270 752 270 710 259", "dark_metal")
    c.paint("710 213 752 200 788 200 788 249 750 249 710 245", "gunsteel")
    c.paint("710 213 752 200 788 200 788 220 752 220 710 226", "light_steel")
    c.box(772, 200, 788, 270, "rubber")
    c.box(772, 200, 788, 248, "dark_metal")

    # 2. Unified Monolithic DMS Mount + Rings (contrasting flat steel block, ZERO 1px seam boxes!)
    # Swept cantilever bridge + rail clamp (faithful to 01/02 photo, open trapezoidal window!)
    c.paint(
        "536 206 570 206 570 293 626 293 666 269 668 206 702 206 "
        "702 275 652 301 670 301 674 307 674 320 530 320 530 304 536 299",
        "iron",
    )
    # Subtle 2-tier DMS flat value split on rings & mount base (no dark wrapper lines!)
    c.box(536, 206, 570, 226, "light_steel")
    c.box(668, 206, 702, 226, "light_steel")
    c.box(530, 309, 674, 320, "dark_metal")

    # 3. Clean DMS Central Turret Block & Single Solid Windage Circle (exact DMS_MarksmanRifle grammar!)
    c.cbox(598, 205, 656, 267, 4.0, "dark_metal")
    c.box(607, 165, 647, 206, "dark_metal")
    c.box(607, 165, 647, 182, "iron")
    # Single clean flat circle for windage cap (zero concentric bullseye rings!)
    c.paint(disk_src(627, 236, 19.5), "light_steel")


def draw_short_scope(c: CarbonCanvas) -> None:
    """CAD 04 Exact Compact Prism Sight: unified DMS blocks + 1:1 CAD top turret step."""
    # 1. Skeletonized Riser Mount (x_src = 584..688, open center transparent cutout!)
    c.paint(
        "585 282 608 282 604 309 660 309 649 282 675 282 677 309 "
        "688 312 688 320 585 320",
        "iron",
    )
    c.box(585, 311, 688, 320, "dark_metal")

    # 2. Rear Ocular Step (x_src = 509..548, y_src = 220..280)
    c.box(509, 220, 548, 280, "dark_metal")
    c.box(509, 220, 548, 258, "gunsteel")
    c.box(509, 220, 548, 235, "light_steel")
    c.box(509, 220, 525, 280, "rubber")

    # 3. Main Chunky Faceted Prism Housing (x_src = 548..735, y_src = 212..284)
    c.paint(
        "548 217 592 217 606 212 731 212 735 216 735 280 731 284 602 284 590 281 548 281",
        "dark_metal",
    )
    c.paint(
        "548 217 592 217 606 212 731 212 735 216 735 260 604 260 592 263 548 263",
        "gunsteel",
    )
    c.paint(
        "548 217 592 217 606 212 731 212 735 216 735 233 606 233 592 236 548 236",
        "light_steel",
    )
    # Front hood band (clean flat vertical block, zero blue glass protrusion)
    c.box(717, 212, 735, 284, "rubber")
    c.box(717, 212, 735, 258, "dark_metal")
    c.box(717, 212, 735, 233, "iron")

    # Clean single vertical step & single flat windage circle (zero concentric bullseye!)
    c.box(596, 215, 601, 283, "dark_metal")
    c.paint(disk_src(626, 250, 13.5), "light_steel")

    # CAD 04 exact 2-step top elevation turret (y_src = 189..213)
    c.box(599, 202, 648, 213, "dark_metal")
    c.box(608, 189, 639, 203, "iron")
    c.box(608, 189, 639, 196, "light_steel")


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
# Hard Pixel QA & DMS Style Alignment Metrics
# ---------------------------------------------------------------------------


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

    p10, p50, p90 = np.percentile(lum[colored], [10, 50, 90])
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
        "interior_flat_lt1_pct": round(float((diffs < 1.0).mean() * 100.0), 2),
        "interior_edge_gt6_pct": round(float((diffs > 6.0).mean() * 100.0), 2),
        "interior_grad_mean": round(float(diffs.mean()), 3),
        "lum_p10_p50_p90": [round(float(p10), 2), round(float(p50), 2), round(float(p90), 2)],
        "median_B_minus_R": round(b_minus_r, 2),
        "topology": topo,
    }


# ---------------------------------------------------------------------------
# Presentation & Visual QA Comparison Boards (Zero Tofu, Clean Typography)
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
    # Automatically promote mono/title fonts to CJK-safe Microsoft YaHei when text contains non-ASCII
    if not text.isascii() and kind in ("mono", "mbold", "title"):
        kind = "bold" if kind in ("mbold", "title") else "cn"
    ImageDraw.Draw(im).text((x, y), text, fill=color, font=load_font(kind, size), anchor=anchor)


def fill_rect(im: Image.Image, x: int, y: int, w: int, h: int, color):
    ImageDraw.Draw(im).rectangle((x, y, x + w - 1, y + h - 1), fill=color)


def paste_tile(dest: Image.Image, sprite: Image.Image, cx: int, cy: int, tile_size: int = 512):
    """Scale full 512x512 tile first (matching RimWorld drawSize behavior), then paste centered."""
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


def make_header(w: int, h: int, plate_no: int, title: str, subtitle: str) -> Image.Image:
    im = Image.new("RGB", (w, h), BG_PAGE)
    fill_rect(im, 40, 32, 10, 58, ACCENT)
    draw_text(im, 66, 61, "CS/LR49", 48, "title", INK_MAIN)
    fill_rect(im, 286, 34, 1, 54, INK_LINE)
    draw_text(im, 308, 46, title, 24, "bold", INK_MAIN)
    draw_text(im, 308, 78, subtitle, 14, "mono", INK_SUB)
    draw_text(im, w - 40, 46, "ORACLE CARBON FINAL  /  RIMWORLD 1.7 + DMS", 15, "mbold", INK_MAIN, "rm")
    draw_text(im, w - 40, 78, f"PLATE 0{plate_no} / 04", 14, "mono", ACCENT, "rm")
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


def build_pk_and_dms_board(
    sprites: dict[tuple[str, str], Image.Image],
    textures_meta: dict[str, dict],
    out_path: Path,
) -> None:
    """Plate 01: 3-Way Final PK (Carbon Final vs Astra v2 vs Neon v4) + True DMS Originals + 96/64px."""
    w, h = 1720, 2060
    board = make_header(
        w, h, 1,
        "三路终审 PK 与真 DMS 原版军械库同框实测",
        "CARBON FINAL vs ASTRA v2 vs NEON v4 + 6 ORIGINAL DMS-CORE WEAPONS (1:1 512PX & 96PX / 64PX IN-GAME)",
    )

    astra_long = Image.open(ASTRA_DIR / "final" / "CSLR49_Astra_LongScope_TacticalBlack.png").convert("RGBA")
    astra_short = Image.open(ASTRA_DIR / "final" / "CSLR49_Astra_ShortScope_TacticalBlack.png").convert("RGBA")
    astra_olive = Image.open(ASTRA_DIR / "final" / "CSLR49_Astra_LongScope_OliveTactical.png").convert("RGBA")
    neon_long = Image.open(NEON_DIR / "final" / "CSLR49_LongScope_TacticalBlack.png").convert("RGBA")
    neon_short = Image.open(NEON_DIR / "final" / "CSLR49_ShortScope_TacticalBlack.png").convert("RGBA")
    neon_olive = Image.open(NEON_DIR / "final" / "CSLR49_LongScope_OliveTactical.png").convert("RGBA")

    m_lb = textures_meta["CSLR49_LongScope_TacticalBlack.png"]
    m_sb = textures_meta["CSLR49_ShortScope_TacticalBlack.png"]
    m_lo = textures_meta["CSLR49_LongScope_OliveTactical.png"]

    cw, ch = 528, 224
    xs = (40, 596, 1152)

    rows_pk = [
        [
            ("Carbon Final（定稿） · 长瞄黑铁", f"RIM {m_lb['clean_edge_outline_px_median']:.0f}px | FLAT {m_lb['interior_flat_lt1_pct']:.0f}%", sprites[("LongScope", "TacticalBlack")], True),
            ("Astra v2 · 长瞄黑铁（形体准但过碎）", "RIM 4px | FLAT 58%", astra_long, False),
            ("Neon v4 · 长瞄黑铁（色温准但描边细/齿碎）", "RIM 3.5px | FLAT 54%", neon_long, False),
        ],
        [
            ("Carbon Final（定稿） · 短瞄黑铁", f"CAD 04 1:1 | FLAT {m_sb['interior_flat_lt1_pct']:.0f}%", sprites[("ShortScope", "TacticalBlack")], True),
            ("Astra v2 · 短瞄黑铁", "CAD 04 1:1 | MICRO-NOISE", astra_short, False),
            ("Neon v4 · 短瞄黑铁", "THIN RIM | WIRE BEVELS", neon_short, False),
        ],
        [
            ("Carbon Final（定稿） · 长瞄军绿", f"RIM {m_lo['clean_edge_outline_px_median']:.0f}px | DMS OD", sprites[("LongScope", "OliveTactical")], True),
            ("Astra v2 · 长瞄军绿", "ASTRA OLIVE", astra_olive, False),
            ("Neon v4 · 长瞄军绿", "NEON OLIVE", neon_olive, False),
        ],
    ]

    y = 128
    for cards in rows_pk:
        for col_idx, (t, b, sp, hi) in enumerate(cards):
            draw_split_card(board, xs[col_idx], y, cw, ch, t, b, sp, highlight=hi)
        y += ch + 20

    draw_text(board, 40, y + 14, "真 DMS（失能机关 1.7）官方原厂武器贴图 1:1 原尺寸对照（检验描边厚重感、纯色块硬拼粒度与色温统一性）", 18, "bold", INK_MAIN)
    fill_rect(board, 40, y + 34, w - 80, 1, INK_LINE)
    y += 48

    dms_refs = [
        ("DMS_MarksmanRifle.png（真 DMS 精确射手步枪）", "RIM 8px | FLAT 90%", DMS_WEAPONS_DIR / "DMS_MarksmanRifle.png"),
        ("DMS_AntiMaterialRifle.png（真 DMS 反器材步枪）", "RIM 7px | FLAT 89%", DMS_WEAPONS_DIR / "DMS_AntiMaterialRifle.png"),
        ("DMS_BattleRifle.png（真 DMS 战斗步枪）", "RIM 7px | FLAT 93%", DMS_WEAPONS_DIR / "DMS_BattleRifle.png"),
        ("DMS_AssaultRifle.png（真 DMS 突击步枪）", "RIM 7px | FLAT 92%", DMS_WEAPONS_DIR / "DMS_AssaultRifle.png"),
        ("DMS_HeavyMachineGun.png（真 DMS 重机枪）", "RIM 9px | FLAT 87%", DMS_WEAPONS_DIR / "DMS_HeavyMachineGun.png"),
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
        w, h, 2,
        "六款定稿全览与多尺度辨识度矩阵",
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
        ("暗色军械库 (Dark Arsenal UI)", "#23282c", "#e8ecee"),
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
        w, h, 3,
        "CAD 04 正交轮廓叠合与 90° 刚体脚架等长旋转核验",
        "1:1 ORTHOGRAPHIC REGISTRATION (X = 20..492 PX)  ·  EXACT 90-DEGREE RIGID BIPOD KINEMATICS",
    )

    panels = [
        ("01  CAD 04 正交原图（脚架展开基准）", cad_panel),
        ("02  Carbon Final 短瞄黑铁（脚架前收折 · 2.5×）", art_panel),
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
    """Plate 04: True 4x Nearest-Neighbor Pixel Audit (all 8 panels unclipped!)."""
    w, h = 1640, 1960
    board = make_header(
        w, h, 4,
        "4× 真实像素级最近邻特写检查（纯色块硬拼、厚描边与透明镂空审计）",
        "4x NEAREST-NEIGHBOR PIXEL AUDIT FROM ACTUAL 512x512 PNGs  ·  CARBON FINAL vs TRUE DMS BENCHMARK",
    )

    dms_mr = Image.open(DMS_WEAPONS_DIR / "DMS_MarksmanRifle.png").convert("RGBA")
    astra_l = Image.open(ASTRA_DIR / "final" / "CSLR49_Astra_LongScope_TacticalBlack.png").convert("RGBA")

    crops = [
        ("01  Carbon 长瞄与一体式斜撑桥座（对齐真 DMS 纯色块硬拼：无内部黑线框/无碎刻度）", sprites[("LongScope", "TacticalBlack")], (118, 156, 314, 248)),
        ("02  真 DMS 原厂参照：DMS_MarksmanRifle 瞄具与机匣（标尺：厚外描边 + 2~3 阶纯色块）", dms_mr, (130, 196, 326, 288)),
        ("03  Carbon 短瞄与快拆桥座镂空（严格 90° 方形端面 / CAD 04 顶钮 / 零蓝镜片）", sprites[("ShortScope", "TacticalBlack")], (148, 168, 344, 260)),
        ("04  对比 Astra v2 同部位（可见过密导轨锯齿、刻度线、螺丝点与偏细外描边）", astra_l, (118, 156, 314, 248)),
        ("05  Carbon 军绿机匣、极简握把与 2×3 平涂弹匣（无线框补丁 / 无白边线 / 无防滑碎齿）", sprites[("LongScope", "OliveTactical")], (124, 214, 320, 342)),
        ("06  Carbon 沙色双梁枪托与斜切橡胶托底（2 块纯平凹槽 + CAD 04 贴合托顶曲线）", sprites[("ShortScope", "DesertTan")], (8, 212, 204, 340)),
        ("07  Carbon 护木 >>> 三连箭纹与大间距 M-LOK 槽（色块直抵厚黑外描边、无双层内黑线）", sprites[("ShortScope", "OliveTactical")], (262, 210, 458, 296)),
        ("08  Carbon 收折脚架真透明间隙与消音管双环槽（6px 厚描边体系下仍保持 4-6px 净空气间隙）", sprites[("LongScope", "TacticalBlack")], (310, 216, 506, 302)),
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
        "version": "Oracle Carbon Final",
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
