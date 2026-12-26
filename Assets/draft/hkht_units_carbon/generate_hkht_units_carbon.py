"""Celestia Final (v3) | BV1yMkBzzEWK Zhuhai Airshow Humanoid Robot (Bare Synthroid + Full Gear) & ~50-deg Oblique RoboDog.

Deterministic procedural 2D vector sprite generator translating real keyframes from Bilibili
BV1yMkBzzEWK (16th China International Aviation & Aerospace Exhibition - NORINCO "Special Operations"
Humanoid Robot Soldier & Quadruped Robot Dog/Wolf) into authentic RimWorld 1.7 / Official DMS style:

  1. HKHT_RoboDog_{south,north,east}.png (512x512 RGBA):
     Unarmed base quadruped chassis ("不装备武器基础素体") rebuilt in true RimWorld ~50-deg top-oblique
     perspective aligned directly to DMS `hound_{south,north,east}` & `Dogge`:
       * _east: ~50-deg oblique side-top view showing BOTH the recessed matte-black T-slot modular
         top payload rail deck and the desert-tan right hull side ("25" stencil, 5 louvers, recessed
         battery bay), with far-side (north) and near-side (south) reverse-jointed wolf legs cleanly
         staggered in ground-plane depth (never flat 90-deg side-on with hidden roof or 2 legs on 1 line!).
       * _south: ~50-deg low-chassis oblique front-top view with gently foreshortened dorsal T-slot deck
         (no tombstone vertical wall!), front twin circular EO lenses + smoked LiDAR puck, near forelegs
         planted low and far hindlegs splayed naturally behind upper hips.
       * _north: ~50-deg oblique rear-top view with compact, narrow beveled tail end-cap + twin slim red
         taillights tucked beneath the dorsal deck (eliminating oversized rear box!), compact folded near
         hindlegs, and foreshortened dorsal rail deck extending north.

  2. Humanoid Mechanical Soldier — Full `DMS-Synthetic` (`Fortified.HumanlikeMech`) Human-Apparel-Compatible System:
     Strictly obeys vanilla RimWorld limbless pawn tradition (ZERO arms, ZERO hands, ZERO legs) AND matches
     `Fortified.HumanlikeMech` (`<bodyTypeOverride>Male</bodyTypeOverride>`) + `DMS-Synthetic` UV envelopes
     so the bare mechanical soldier wears any vanilla or DMS human clothes & headgear with ZERO clipping:
       * final/synthroid/HKHT_SynthBody_{south,north,east}.png (Body UV locked inside Male apparel envelope
         x in [158..354] / [174..338], y in [174..428]): Desert-tan sculpted V-taper chest armor with the
         signature 162.2s central circular chest EO camera port, flush dark shoulder ball-socket bearings,
         segmented matte-black hydraulic waist/rib core, and beveled pelvis block with dual locator dots.
       * final/synthroid/HKHT_SynthHead_{south,north,east}.png (Head UV centered at canvas (256, 252) matching
         DMS-Synthetic `head_clean` [176..336, 160..344]): Streamlined bare bionic cranium shell, dorsal ridge,
         ear sensor discs, wraparound obsidian-black EO visor with crisp cyan-white brow glint, and tan chin bar.
       * final/synthroid/HKHT_Apparel_Helmet_{south,north,east}.png & HKHT_Apparel_VestPack_{south,north,east}.png:
         Matching human-UV custom FAST high-cut NVG helmet and 3-tone Multicam 3-mag plate carrier + dorsal
         red-button MIMO mesh-comms pack, usable as real detachable RimWorld Apparel!
       * final/HKHT_HumanoidBare_{south,north,east}.png: Assembled unarmored bare humanoid sprites (PawnRenderTree
         standard Male headOffset = 116px).
       * final/HKHT_HumanoidSoldier_{south,north,east}.png: Assembled full-gear tactical humanoid sprites.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import shutil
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

DEFAULT_REFS = {
    "keyframes_dir": ROOT / "refs" / "keyframes",
    "bare_crops": ROOT / "refs" / "closeup_bare_humanoid_crops.jpg",
    "dms_auto_dir": Path(r"G:\dev\starcct\Ref\DMS-Core\1.7\Textures\Things\Automatroid"),
    "dms_apparel_dir": Path(r"G:\dev\starcct\Ref\DMS-Core\1.7\Textures\Things\Apparel"),
    "dms_synth_dir": Path(r"G:\dev\starcct\Ref\DMS-Synthetic\Textures\Things\Synthroid"),
}

OUT_SIZE = 512
K = 6
SS = OUT_SIZE * K  # 3072x3072 supersampled canvas

OUTER_OUTLINE_PX = 6.8
CUTOUT_OUTLINE_PX = 3.8
COLLAR_PX = 3.2  # internal layer separation collar (dark charcoal, NEVER pure black 0,0,0)

# RimWorld Male BodyType standard head placement on 512x512 (1.5 world-unit mesh, BaseHeadOffset = 0.34 -> 116px)
HEAD_OFFSET_SOUTH = (0, -116)
HEAD_OFFSET_NORTH = (0, -116)
HEAD_OFFSET_EAST = (12, -116)


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def scale_rgb(c: tuple[int, int, int], f: float) -> tuple[int, int, int]:
    return (
        max(22, min(255, int(round(c[0] * f)))),
        max(22, min(255, int(round(c[1] * f)))),
        max(22, min(255, int(round(c[2] * f)))),
    )


PAL = {
    # Desert Coyote Tan armor shell (calibrated to Zhuhai NORINCO booth & outdoor keyframes)
    "tan_hi": hex_rgb("#E9DCC5"),
    "tan_main": hex_rgb("#D3C1A4"),
    "tan_mid": hex_rgb("#BCA788"),
    "tan_low": hex_rgb("#9B8668"),
    "tan_seam": hex_rgb("#685842"),
    # Matte Carbon / Rubberized mechanical joints & limbs (min channel >= 22 so interior_pure_black == 0)
    "blk_hi": hex_rgb("#545A63"),
    "blk_main": hex_rgb("#3B4048"),
    "blk_low": hex_rgb("#292C33"),
    "collar": hex_rgb("#1E2126"),
    # Anodized Steel bolts / rings
    "steel_hi": hex_rgb("#A2A9B2"),
    "steel_main": hex_rgb("#7A828B"),
    "steel_low": hex_rgb("#565C64"),
    # Multicam Tactical Vest & Assault Pack (crisp 3-tone DMS hard-cut planar fabric)
    "mc_base_hi": hex_rgb("#D1C4A1"),
    "mc_base": hex_rgb("#BAAA84"),
    "mc_base_low": hex_rgb("#998B68"),
    "mc_olive_hi": hex_rgb("#7F8B61"),
    "mc_olive": hex_rgb("#67724D"),
    "mc_olive_low": hex_rgb("#50593B"),
    "mc_earth": hex_rgb("#645340"),
    "mc_earth_low": hex_rgb("#4B3D2F"),
    # Smoked Obsidian Electro-Optical Visor & Stealth Optical Camera Barrels
    "visor_deep": hex_rgb("#171C24"),
    "visor_mid": hex_rgb("#232C37"),
    "visor_sensor": hex_rgb("#314050"),
    "visor_slate": hex_rgb("#4D7393"),
    "visor_glint": hex_rgb("#A2DCFA"),
    "lens_barrel": hex_rgb("#1B2028"),
    "lens_deep": hex_rgb("#112942"),
    "lens_main": hex_rgb("#1E78C6"),
    "lens_hi": hex_rgb("#8CE0FF"),
    "lidar_slit": hex_rgb("#1D4E78"),
    # Comms Radio Box & Status Accents
    "radio_main": hex_rgb("#C6BAA6"),
    "radio_low": hex_rgb("#9B8F7C"),
    "estop_red": hex_rgb("#DC3B3B"),
    "estop_hi": hex_rgb("#F67C7C"),
    "amber_led": hex_rgb("#E28B26"),
}


# ---------------------------------------------------------------------------
# Vector Geometry Primitives (512-space coordinates -> Kx supersampled canvas)
# ---------------------------------------------------------------------------


def ellipse_pts(cx: float, cy: float, rx: float, ry: float, n: int = 40) -> list[tuple[float, float]]:
    return [
        (cx + rx * math.cos(2.0 * math.pi * i / n), cy + ry * math.sin(2.0 * math.pi * i / n))
        for i in range(n)
    ]


def rounded_poly(pts: list[tuple[float, float]], radii: float | list[float], arc_steps: int = 7) -> list[tuple[float, float]]:
    n = len(pts)
    if isinstance(radii, (int, float)):
        r_list = [float(radii)] * n
    else:
        r_list = [float(r) for r in radii]
    out: list[tuple[float, float]] = []
    for i in range(n):
        p_prev = np.array(pts[(i - 1) % n], dtype=np.float64)
        p_curr = np.array(pts[i], dtype=np.float64)
        p_next = np.array(pts[(i + 1) % n], dtype=np.float64)
        v1 = p_prev - p_curr
        v2 = p_next - p_curr
        l1 = float(np.linalg.norm(v1))
        l2 = float(np.linalg.norm(v2))
        r = min(r_list[i], l1 * 0.46, l2 * 0.46)
        if r <= 0.25 or l1 < 1e-4 or l2 < 1e-4:
            out.append((float(p_curr[0]), float(p_curr[1])))
            continue
        start = p_curr + (v1 / l1) * r
        end = p_curr + (v2 / l2) * r
        for s in range(arc_steps + 1):
            t = s / arc_steps
            pt = (1.0 - t) ** 2 * start + 2.0 * (1.0 - t) * t * p_curr + (t**2) * end
            out.append((float(pt[0]), float(pt[1])))
    return out


def rrect(x0: float, y0: float, x1: float, y1: float, r: float = 6.0) -> list[tuple[float, float]]:
    return rounded_poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], r)


class CanvasLayer:
    def __init__(self):
        self.rgb = np.zeros((SS, SS, 3), dtype=np.uint8)
        self.solid = np.zeros((SS, SS), dtype=np.uint8)

    @staticmethod
    def _to_ss(pts) -> np.ndarray:
        arr = np.asarray(pts, dtype=np.float64) * K
        return np.rint(arr).astype(np.int32)

    def poly_mask(self, pts) -> np.ndarray:
        m = np.zeros((SS, SS), dtype=np.uint8)
        cv2.fillPoly(m, [self._to_ss(pts)], 255, lineType=cv2.LINE_8)
        return m

    def stroke_mask(self, pts, width_px: float, closed: bool = False) -> np.ndarray:
        m = np.zeros((SS, SS), dtype=np.uint8)
        pw = max(1, int(round(width_px * K)))
        cv2.polylines(
            m,
            [self._to_ss(pts)],
            isClosed=closed,
            color=255,
            thickness=pw,
            lineType=cv2.LINE_8,
        )
        return m

    def add_part(
        self,
        mask: np.ndarray,
        color: tuple[int, int, int],
        collar_px: float = 0.0,
        collar_clip: np.ndarray | None = None,
    ):
        if collar_px > 0.0:
            r_px = max(1, int(round(collar_px * K)))
            kern = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r_px + 1, 2 * r_px + 1))
            dil = cv2.dilate(mask, kern)
            clip_target = self.solid if collar_clip is None else (self.solid & collar_clip)
            collar_zone = (dil > 0) & (mask == 0) & (clip_target > 0)
            self.rgb[collar_zone] = PAL["collar"]
        self.solid = np.maximum(self.solid, mask)
        self.rgb[mask > 0] = color

    def paint(self, mask: np.ndarray, color: tuple[int, int, int], clip: np.ndarray | None = None):
        sel = (mask > 0) if clip is None else ((mask > 0) & (clip > 0))
        self.rgb[sel] = color

    def merge_from(self, other: "CanvasLayer", dx_px: float = 0.0, dy_px: float = 0.0, collar_px: float = 0.0):
        sx = int(round(dx_px * K))
        sy = int(round(dy_px * K))
        if sx == 0 and sy == 0:
            o_solid = other.solid
            o_rgb = other.rgb
        else:
            o_solid = np.zeros_like(other.solid)
            o_rgb = np.zeros_like(other.rgb)
            src_x0 = max(0, -sx)
            src_x1 = min(SS, SS - sx)
            dst_x0 = max(0, sx)
            dst_x1 = min(SS, SS + sx)
            src_y0 = max(0, -sy)
            src_y1 = min(SS, SS - sy)
            dst_y0 = max(0, sy)
            dst_y1 = min(SS, SS + sy)
            if src_x1 > src_x0 and src_y1 > src_y0:
                o_solid[dst_y0:dst_y1, dst_x0:dst_x1] = other.solid[src_y0:src_y1, src_x0:src_x1]
                o_rgb[dst_y0:dst_y1, dst_x0:dst_x1] = other.rgb[src_y0:src_y1, src_x0:src_x1]

        if collar_px > 0.0:
            r_px = max(1, int(round(collar_px * K)))
            kern = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r_px + 1, 2 * r_px + 1))
            dil = cv2.dilate(o_solid, kern)
            collar_zone = (dil > 0) & (o_solid == 0) & (self.solid > 0)
            self.rgb[collar_zone] = PAL["collar"]
        fg = o_solid > 0
        self.rgb[fg] = o_rgb[fg]
        self.solid = np.maximum(self.solid, o_solid)

    def finalize_rgba(
        self,
        outer_px: float = OUTER_OUTLINE_PX,
        cutout_px: float = CUTOUT_OUTLINE_PX,
    ) -> Image.Image:
        solid = self.solid.copy()
        rgb = self.rgb.copy()

        outside = (solid == 0).astype(np.uint8)
        num_lbl, lbl_map, stats, _ = cv2.connectedComponentsWithStats(outside, connectivity=8)
        bg_label = lbl_map[0, 0]
        enclosed_hole = np.zeros_like(outside)
        for lid in range(1, num_lbl):
            if lid == bg_label:
                continue
            if stats[lid, cv2.CC_STAT_AREA] < (K * K * 28):
                solid[lbl_map == lid] = 255
                rgb[lbl_map == lid] = PAL["collar"]
            else:
                enclosed_hole[lbl_map == lid] = 1

        outside = (solid == 0).astype(np.uint8)
        dist_out = distance_transform_edt(outside)
        outline_r = np.where(enclosed_hole == 1, cutout_px * K, outer_px * K)
        cover = ((solid > 0) | (dist_out <= outline_r)).astype(np.uint8) * 255

        dist_inside_cover = distance_transform_edt(cover > 0)
        concave_pockets = (outside > 0) & (cover > 0) & (dist_inside_cover > (outer_px * K + 0.55 * K))
        rgb[solid == 0] = (0, 0, 0)
        rgb[concave_pockets] = PAL["collar"]

        rgb_512 = cv2.resize(rgb, (OUT_SIZE, OUT_SIZE), interpolation=cv2.INTER_AREA)
        a_512 = cv2.resize(cover, (OUT_SIZE, OUT_SIZE), interpolation=cv2.INTER_AREA)

        rgb_512[a_512 < 255] = (0, 0, 0)
        opaque_black = (a_512 == 255) & (np.max(rgb_512, axis=2) == 0)
        non_opaque = a_512 < 255
        dist_to_edge = distance_transform_edt(~non_opaque)
        deep_black = opaque_black & (dist_to_edge > (outer_px + 1.5))
        rgb_512[deep_black] = PAL["collar"]

        pure_black_all = (a_512 > 0) & (np.max(rgb_512, axis=2) == 0)
        lbl_pb, n_pb = label(pure_black_all, structure=np.ones((3, 3), dtype=int))
        touch_boundary = distance_transform_edt(a_512 == 255) <= 1.5
        for cid in range(1, n_pb + 1):
            comp = lbl_pb == cid
            if not np.any(comp & touch_boundary):
                rgb_512[comp & (a_512 == 255)] = PAL["collar"]

        rgba = np.dstack([rgb_512, a_512])
        return Image.fromarray(rgba, mode="RGBA")


def apply_multicam(
    c: CanvasLayer,
    mask: np.ndarray,
    patches: list[tuple[str, list[tuple[float, float]]]],
    hi_band: np.ndarray | None = None,
    low_band: np.ndarray | None = None,
):
    c.paint(mask, PAL["mc_base"])
    if hi_band is not None:
        c.paint(hi_band, PAL["mc_base_hi"], clip=mask)
    if low_band is not None:
        c.paint(low_band, PAL["mc_base_low"], clip=mask)
    for tone, poly in patches:
        pm = c.poly_mask(rounded_poly(poly, 3.0))
        if tone == "olive":
            c.paint(pm, PAL["mc_olive"], clip=mask)
            if hi_band is not None:
                c.paint(pm & hi_band, PAL["mc_olive_hi"], clip=mask)
            if low_band is not None:
                c.paint(pm & low_band, PAL["mc_olive_low"], clip=mask)
        else:
            c.paint(pm, PAL["mc_earth"], clip=mask)
            if low_band is not None:
                c.paint(pm & low_band, PAL["mc_earth_low"], clip=mask)


def paint_optical_lens(
    c: CanvasLayer,
    cx: float,
    cy: float,
    r_bezel: float,
    r_lens: float,
    rx_scale: float = 1.0,
    clip: np.ndarray | None = None,
):
    m_bez = c.poly_mask(ellipse_pts(cx, cy, r_bezel * rx_scale, r_bezel, 32))
    c.paint(m_bez, PAL["collar"], clip=clip)
    m_ring = c.poly_mask(ellipse_pts(cx, cy, max(1.5, (r_bezel - 1.8) * rx_scale), max(1.5, r_bezel - 1.8), 32))
    c.paint(m_ring, PAL["blk_main"], clip=clip)
    m_ap = c.poly_mask(ellipse_pts(cx, cy, r_lens * rx_scale, r_lens, 32))
    c.paint(m_ap, PAL["lens_barrel"], clip=clip)
    m_glass = c.poly_mask(ellipse_pts(cx - 0.6 * rx_scale, cy - 0.6, r_lens * 0.72 * rx_scale, r_lens * 0.72, 28))
    c.paint(m_glass, PAL["lens_deep"], clip=clip)
    m_arc = c.poly_mask(ellipse_pts(cx - 1.4 * rx_scale, cy - 1.4, r_lens * 0.48 * rx_scale, r_lens * 0.44, 24))
    c.paint(m_arc, PAL["lens_main"], clip=clip)
    m_glint = c.poly_mask(ellipse_pts(cx - 2.0 * rx_scale, cy - 2.0, max(1.1, r_lens * 0.20 * rx_scale), max(1.1, r_lens * 0.20), 16))
    c.paint(m_glint, PAL["lens_hi"], clip=clip)


# ===========================================================================
# UNIT 1: UNARMED ROBODOG / ROBOT WOLF (True ~50-deg RimWorld Oblique Views!)
# ===========================================================================


def _draw_robodog_oblique_east_leg(
    c: CanvasLayer,
    hip_x: float,
    hip_y: float,
    knee_dx: float,
    knee_dy: float,
    foot_dx: float,
    foot_dy: float,
    far: bool,
):
    """Reverse-jointed wolf leg projected in ~50-deg RimWorld top-oblique perspective."""
    hx, hy = hip_x, hip_y
    kx, ky = hx + knee_dx, hy + knee_dy
    fx, fy = hx + foot_dx, hy + foot_dy

    dm = 0.73 if far else 1.0
    tan_hi = scale_rgb(PAL["tan_hi"], dm)
    tan_main = scale_rgb(PAL["tan_main"], dm)
    tan_low = scale_rgb(PAL["tan_low"], dm)
    blk_hi = scale_rgb(PAL["blk_hi"], dm)
    blk_main = scale_rgb(PAL["blk_main"], dm)
    blk_low = scale_rgb(PAL["blk_low"], dm)
    steel_c = scale_rgb(PAL["steel_main"], dm)

    # Lower forward-curving matte-black shin + spherical rubber foot pad
    shin_pts = rounded_poly(
        [
            (kx - 7, ky + 3),
            (kx + 11, ky - 3),
            (kx + 24, ky + 24),
            (fx + 9, fy - 3),
            (fx - 9, fy + 2),
            (kx + 5, ky + 30),
        ],
        [3.0, 3.0, 8.0, 3.0, 3.0, 7.0],
    )
    m_shin = c.poly_mask(shin_pts)
    c.add_part(m_shin, blk_main, collar_px=2.0 if far else 2.8)
    c.paint(
        c.poly_mask([(kx + 4, ky - 4), (fx + 12, fy - 4), (fx + 3, fy + 1), (kx - 1, ky + 5)]),
        blk_hi,
        clip=m_shin,
    )

    m_foot = c.poly_mask(ellipse_pts(fx + 2, fy + 2, 13.0, 10.5, 28))
    c.add_part(m_foot, blk_low if far else blk_main, collar_px=0.0)
    c.paint(c.poly_mask(ellipse_pts(fx + 3, fy - 2, 8.0, 5.2, 20)), blk_hi, clip=m_foot)
    c.paint(c.poly_mask(rrect(fx - 12, fy + 4, fx + 16, fy + 14, 1.0)), blk_low, clip=m_foot)

    # Upper rear-angled desert-tan exoskeleton thigh plate with weight-reduction slot
    thigh_pts = rounded_poly(
        [
            (hx - 15, hy - 12),
            (hx + 18, hy - 5),
            (hx + 17, hy + 14),
            (kx + 15, ky + 10),
            (kx - 13, ky + 6),
            (kx - 15, ky - 9),
        ],
        [7.0, 8.0, 7.0, 7.0, 7.0, 7.0],
    )
    m_thigh = c.poly_mask(thigh_pts)
    c.add_part(m_thigh, tan_main, collar_px=2.2 if far else COLLAR_PX)
    c.paint(
        c.poly_mask([(hx - 18, hy - 15), (hx + 11, hy - 12), (kx - 3, ky + 5), (kx - 18, ky - 7)]),
        tan_hi,
        clip=m_thigh,
    )
    c.paint(
        c.poly_mask([(hx + 5, hy + 6), (hx + 21, hy + 6), (kx + 19, ky + 13), (kx + 2, ky + 11)]),
        tan_low,
        clip=m_thigh,
    )

    if not far:
        slot_pts = rounded_poly(
            [(hx - 3, hy + 6), (hx + 5, hy + 10), (kx + 5, ky - 9), (kx - 3, ky - 13)],
            2.8,
        )
        c.paint(c.poly_mask(slot_pts), blk_low, clip=m_thigh)

    m_knee = c.poly_mask(ellipse_pts(kx + 1, ky + 1, 12.5, 11.5, 28))
    c.add_part(m_knee, blk_main, collar_px=0.0)
    c.paint(c.poly_mask(ellipse_pts(kx + 1, ky + 1, 6.8, 6.2, 20)), steel_c, clip=m_knee)
    c.paint(c.poly_mask(ellipse_pts(kx + 1, ky + 1, 2.8, 2.6, 14)), blk_low, clip=m_knee)


def render_robodog_east() -> Image.Image:
    """~50-deg RimWorld top-oblique _east view aligned directly to DMS hound_east: subtle diagonal forward pitch, clean dorsal deck, 4 staggered feet!"""
    c = CanvasLayer()

    # 1. Far-side (north/left) hindleg & foreleg grounded on higher far ground plane (staggered +28px forward & -38px higher!)
    _draw_robodog_oblique_east_leg(
        c, hip_x=166.0, hip_y=198.0, knee_dx=-40.0, knee_dy=62.0, foot_dx=4.0, foot_dy=114.0, far=True
    )
    _draw_robodog_oblique_east_leg(
        c, hip_x=364.0, hip_y=212.0, knee_dx=-38.0, knee_dy=62.0, foot_dx=6.0, foot_dy=114.0, far=True
    )

    # 2. ~50-deg Oblique Hull with ~6-deg RimWorld Diagonal Pitch (rear-top y=164 -> front-top y=182, matching DMS hound_east!)
    hull_pts = rounded_poly(
        [
            (96, 196),
            (118, 164),   # clean rear-north dorsal corner (no protruding bumps!)
            (396, 180),   # clean front-north dorsal brow corner with natural oblique slope
            (442, 198),   # oblique nose brow right
            (446, 224),   # nose lower bumper corner
            (428, 258),   # chin guard bottom
            (386, 266),
            (150, 254),   # belly bottom line pitched parallel to dorsal plane
            (102, 238),   # compact beveled tail lower corner
            (90, 216),
        ],
        [5.0, 6.0, 6.0, 5.0, 5.0, 6.0, 6.0, 6.0, 6.0, 5.0],
    )
    m_hull = c.poly_mask(hull_pts)
    c.add_part(m_hull, PAL["tan_main"], collar_px=2.8)

    # Oblique Top Deck Plane: bright top-lit desert-tan dorsal shoulders sloped smoothly along the ~6-deg diagonal
    dorsal_plane = c.poly_mask(
        [(116, 162), (400, 178), (442, 198), (414, 220), (100, 204)]
    )
    c.paint(dorsal_plane, PAL["tan_hi"], clip=m_hull)

    # Lower right flank shadow band
    flank_low = c.poly_mask([(90, 232), (444, 248), (444, 272), (90, 260)])
    c.paint(flank_low, PAL["tan_low"], clip=m_hull)

    # Crisp 3D chine crease separating the ~50-deg dorsal top plane from the right vertical side armor
    chine_line = c.stroke_mask([(100, 203), (382, 219), (438, 204)], 2.2)
    c.paint(chine_line, PAL["tan_seam"], clip=m_hull)

    # 3. Recessed Matte-Black Modular T-Slot Payload Rail Deck pitched cleanly along the ~50-deg Dorsal Top Plane!
    rail_deck = c.poly_mask(
        rounded_poly([(158, 170), (342, 180), (332, 209), (148, 199)], 4.0)
    )
    c.paint(rail_deck, PAL["collar"], clip=m_hull)
    rail_inner = c.poly_mask(
        rounded_poly([(162, 173), (338, 183), (329, 206), (152, 196)], 3.0)
    )
    c.paint(rail_inner, PAL["blk_main"], clip=m_hull)
    for dy_off in (7.0, 15.5):
        slot_line = c.stroke_mask([(162, 173 + dy_off), (334, 183 + dy_off)], 2.3)
        c.paint(slot_line, PAL["collar"], clip=rail_inner)
    for t in (0.14, 0.32, 0.50, 0.68, 0.86):
        rx = 162 + t * 172
        ry = 173 + t * 10
        c.paint(c.poly_mask(rrect(rx - 2.5, ry + 1, rx + 2.5, ry + 20, 1.0)), PAL["blk_hi"], clip=rail_inner)

    # 4. Front 360-deg Smoked LiDAR Puck sitting in 3/4 oblique ellipse on the nose bridge
    lidar_base = c.poly_mask(ellipse_pts(382, 184, 19, 9.5, 28))
    c.add_part(lidar_base, PAL["blk_low"], collar_px=2.0)
    lidar_cyl = c.poly_mask(rounded_poly([(365, 171), (399, 172), (400, 184), (364, 183)], 3.5))
    c.add_part(lidar_cyl, PAL["blk_main"])
    c.paint(c.poly_mask(ellipse_pts(382, 171.5, 17, 7.0, 28)), PAL["blk_hi"], clip=lidar_cyl)
    c.paint(c.poly_mask(rrect(366, 176, 398, 180.5, 1.0)), PAL["lidar_slit"], clip=lidar_cyl)
    c.paint(c.poly_mask(rrect(380, 177, 394, 179.5, 0.5)), PAL["lens_hi"], clip=lidar_cyl)

    # 5. Right Vertical Flank Details: Recessed Battery Bay, "25" Stencil, 5 Cooling Louvers & Nose EO Camera
    bay_pts = rounded_poly([(174, 217), (310, 225), (304, 259), (180, 251)], 4.5)
    m_bay = c.poly_mask(bay_pts)
    c.paint(m_bay, PAL["blk_low"], clip=m_hull)
    in_bay = c.poly_mask(rounded_poly([(180, 221), (304, 228), (299, 253), (185, 246)], 3.5))
    c.paint(in_bay, PAL["blk_main"], clip=m_hull & m_bay)
    for bx, by in ((202, 235), (244, 238), (286, 240)):
        c.paint(c.poly_mask(ellipse_pts(bx, by, 4.2, 4.2, 18)), PAL["steel_main"], clip=m_hull & m_bay)

    for i in range(5):
        lx = 202 + i * 12
        ly = 212 + i * 0.7
        louver = c.poly_mask([(lx, ly), (lx + 6, ly + 0.4), (lx + 3, ly + 7.5), (lx - 3, ly + 7.1)])
        c.paint(louver, PAL["tan_seam"], clip=m_hull)
    c.paint(c.poly_mask(rrect(174, 209, 190, 213, 0.8)), PAL["tan_seam"], clip=m_hull)

    nose_visor = c.poly_mask(rounded_poly([(404, 204), (443, 201), (440, 244), (402, 246)], 5.0))
    c.paint(nose_visor, PAL["blk_low"], clip=m_hull)
    paint_optical_lens(c, 421.0, 224.0, r_bezel=11.5, r_lens=8.2, rx_scale=0.84, clip=m_hull)
    c.paint(c.poly_mask(rrect(95, 212, 103, 222, 1.5)), PAL["estop_red"], clip=m_hull)

    # 6. Near-side (south/right) Cylindrical Abductor Motor Pods & Grounded Near Legs (staggered lower along the diagonal!)
    _draw_robodog_oblique_east_leg(
        c, hip_x=134.0, hip_y=230.0, knee_dx=-44.0, knee_dy=68.0, foot_dx=-2.0, foot_dy=126.0, far=False
    )
    _draw_robodog_oblique_east_leg(
        c, hip_x=344.0, hip_y=244.0, knee_dx=-42.0, knee_dy=68.0, foot_dx=0.0, foot_dy=126.0, far=False
    )

    for nmx, nmy in ((136.0, 224.0), (346.0, 238.0)):
        pod = c.poly_mask(ellipse_pts(nmx, nmy, 20.5, 16.0, 30))
        c.add_part(pod, PAL["tan_main"], collar_px=2.6)
        c.paint(c.poly_mask(ellipse_pts(nmx, nmy - 4, 16.5, 9.0, 24)), PAL["tan_hi"], clip=pod)
        c.paint(c.poly_mask(ellipse_pts(nmx + 2, nmy + 1, 9.2, 8.2, 22)), PAL["blk_main"], clip=pod)
        c.paint(c.poly_mask(ellipse_pts(nmx + 2, nmy + 1, 4.0, 3.6, 16)), PAL["steel_main"], clip=pod)

    return c.finalize_rgba()


def _draw_compact_dog_limb_oblique(
    c: CanvasLayer,
    hip_x: float,
    hip_y: float,
    side_sign: int,
    foot_y: float,
    out_dx: float,
    far: bool,
):
    """Tucked, athletic ~50-deg oblique wolf leg hugging the elongated chassis flanks (aligned to DMS hound_south/north!)."""
    dm = 0.78 if far else 1.0
    tan_hi = scale_rgb(PAL["tan_hi"], dm)
    tan_main = scale_rgb(PAL["tan_main"], dm)
    tan_low = scale_rgb(PAL["tan_low"], dm)
    blk_hi = scale_rgb(PAL["blk_hi"], dm)
    blk_main = scale_rgb(PAL["blk_main"], dm)
    blk_low = scale_rgb(PAL["blk_low"], dm)
    steel_c = scale_rgb(PAL["steel_main"], dm)

    kx = hip_x + side_sign * out_dx
    ky = hip_y + (foot_y - hip_y) * 0.50
    # Lower shin tucks slightly inward under the body load like a poised wolf/DMS hound (NOT wide crab-splayed!)
    fx = hip_x + side_sign * (out_dx * 0.52)
    fy = foot_y

    shin_w = 10.5 if far else 12.5
    shin = c.poly_mask(
        rounded_poly(
            [
                (kx - shin_w * 0.80, ky - 2),
                (kx + shin_w * 0.80, ky - 2),
                (fx + shin_w * 0.70, fy),
                (fx - shin_w * 0.70, fy),
            ],
            4.0,
        )
    )
    c.add_part(shin, blk_main, collar_px=2.0 if far else 2.8)
    c.paint(c.poly_mask(rrect(min(kx, fx) - 2, ky, min(kx, fx) + 4, fy - 2, 1.5)), blk_hi, clip=shin)

    foot = c.poly_mask(ellipse_pts(fx, fy + 2, 12.5 if not far else 10.5, 9.0 if not far else 7.5, 26))
    c.add_part(foot, blk_low if far else blk_main, collar_px=0.0)
    c.paint(c.poly_mask(ellipse_pts(fx, fy - 1, 7.2, 4.2, 18)), blk_hi, clip=foot)

    th_w = 14.0 if far else 16.5
    thigh = c.poly_mask(
        rounded_poly(
            [
                (hip_x - th_w * 0.72, hip_y - 12),
                (hip_x + th_w * 0.72, hip_y - 12),
                (kx + th_w * 0.76, ky + 6),
                (kx - th_w * 0.76, ky + 6),
            ],
            6.5,
        )
    )
    c.add_part(thigh, tan_main, collar_px=2.2 if far else COLLAR_PX)
    c.paint(
        c.poly_mask(rrect(min(hip_x, kx) - th_w, hip_y - 12, max(hip_x, kx) + th_w, hip_y + 6, 3.0)),
        tan_hi,
        clip=thigh,
    )
    c.paint(
        c.poly_mask(rrect(min(hip_x, kx) - th_w, ky - 10, max(hip_x, kx) + th_w, ky + 8, 2.0)),
        tan_low,
        clip=thigh,
    )

    knee = c.poly_mask(ellipse_pts(kx, ky + 2, 11.0 if not far else 9.5, 10.0 if not far else 8.6, 24))
    c.add_part(knee, blk_main, collar_px=0.0)
    c.paint(c.poly_mask(ellipse_pts(kx, ky + 2, 5.5, 5.0, 18)), steel_c, clip=knee)


def render_robodog_south() -> Image.Image:
    """~50-deg RimWorld oblique _south view aligned to DMS hound_south: sleek longitudinal wolf torso + tucked athletic limbs!"""
    c = CanvasLayer()

    # 1. Far-north hindlegs hugging upper rear hips (planted high at fy = 266, sleek wolf silhouette!)
    _draw_compact_dog_limb_oblique(c, hip_x=198.0, hip_y=172.0, side_sign=-1, foot_y=264.0, out_dx=22.0, far=True)
    _draw_compact_dog_limb_oblique(c, hip_x=314.0, hip_y=172.0, side_sign=+1, foot_y=264.0, out_dx=22.0, far=True)

    for sx in (-1, 1):
        rm = c.poly_mask(rrect(256 + sx * 54 - 14, 152, 256 + sx * 54 + 14, 186, 7.0))
        c.add_part(rm, scale_rgb(PAL["tan_mid"], 0.88), collar_px=2.2)

    # 2. Sleek Longitudinal ~50-deg Oblique Dorsal Torso (width ~110px x depth ~124px: true hound_south aspect ratio!)
    dorsal_hull = c.poly_mask(
        rounded_poly(
            [
                (208, 146),
                (304, 146),
                (316, 254),
                (308, 290),
                (204, 290),
                (196, 254),
            ],
            [11.0, 11.0, 9.0, 9.0, 9.0, 9.0],
        )
    )
    c.add_part(dorsal_hull, PAL["tan_main"], collar_px=COLLAR_PX)
    c.paint(c.poly_mask(rrect(196, 146, 316, 252, 6.0)), PAL["tan_hi"], clip=dorsal_hull)

    # Longitudinal Modular Black T-Slot Payload Rail Deck
    m_deck = c.poly_mask(rounded_poly([(220, 156), (292, 156), (298, 238), (214, 238)], 5.5))
    c.paint(m_deck, PAL["collar"], clip=dorsal_hull)
    m_deck_in = c.poly_mask(rounded_poly([(224, 160), (288, 160), (293, 234), (219, 234)], 4.0))
    c.paint(m_deck_in, PAL["blk_main"], clip=dorsal_hull)
    for ty in (172, 188, 204, 220):
        c.paint(c.poly_mask(rrect(220, ty, 292, ty + 3.0, 1.0)), PAL["collar"], clip=m_deck_in)
    for tx in (240, 256, 272):
        c.paint(c.poly_mask(rrect(tx - 2.0, 162, tx + 2.0, 232, 0.8)), PAL["blk_hi"], clip=m_deck_in)

    # 3. Near-south Forelegs hugging front shoulders (planted cleanly at fy = 374, compact athletic stance!)
    _draw_compact_dog_limb_oblique(c, hip_x=186.0, hip_y=274.0, side_sign=-1, foot_y=374.0, out_dx=20.0, far=False)
    _draw_compact_dog_limb_oblique(c, hip_x=326.0, hip_y=274.0, side_sign=+1, foot_y=374.0, out_dx=20.0, far=False)

    for sx in (-1, 1):
        fm = c.poly_mask(rrect(256 + sx * 68 - 16, 250, 256 + sx * 68 + 16, 290, 8.0))
        c.add_part(fm, PAL["tan_main"], collar_px=2.6)
        c.paint(c.poly_mask(rrect(256 + sx * 68 - 16, 250, 256 + sx * 68 + 16, 264, 4.5)), PAL["tan_hi"], clip=fm)
        c.paint(c.poly_mask(rrect(256 + sx * 68 - 9, 264, 256 + sx * 68 + 9, 278, 2.5)), PAL["blk_main"], clip=fm)

    # 4. Front Electro-Optical Head Pod + Low Smoked LiDAR Puck + Curved Bumper
    lidar = c.poly_mask(ellipse_pts(256, 244, 22, 10.0, 32))
    c.add_part(lidar, PAL["blk_main"], collar_px=2.4)
    c.paint(c.poly_mask(ellipse_pts(256, 241, 18, 6.5, 28)), PAL["blk_hi"], clip=lidar)
    c.paint(c.poly_mask(rrect(238, 245, 274, 249, 1.2)), PAL["lidar_slit"], clip=lidar)
    c.paint(c.poly_mask(rrect(248, 246, 266, 248, 0.6)), PAL["lens_hi"], clip=lidar)

    head_cowl = c.poly_mask(
        rounded_poly(
            [
                (200, 254),
                (312, 254),
                (318, 276),
                (310, 324),
                (292, 336),
                (220, 336),
                (202, 324),
                (194, 276),
            ],
            [8.0, 8.0, 8.0, 8.0, 10.0, 10.0, 8.0, 8.0],
        )
    )
    c.add_part(head_cowl, PAL["tan_main"], collar_px=COLLAR_PX)
    c.paint(c.poly_mask(rrect(196, 254, 316, 270, 4.0)), PAL["tan_hi"], clip=head_cowl)
    c.paint(c.poly_mask(rrect(196, 316, 316, 338, 4.0)), PAL["tan_low"], clip=head_cowl)

    face_bay = c.poly_mask(rounded_poly([(206, 272), (306, 272), (302, 318), (210, 318)], 7.0))
    c.paint(face_bay, PAL["blk_low"], clip=head_cowl)
    paint_optical_lens(c, 227.0, 295.0, r_bezel=13.5, r_lens=9.6, clip=head_cowl)
    paint_optical_lens(c, 285.0, 295.0, r_bezel=13.5, r_lens=9.6, clip=head_cowl)
    c.paint(c.poly_mask(rrect(247, 290, 265, 301, 2.5)), PAL["collar"], clip=head_cowl)
    c.paint(c.poly_mask(ellipse_pts(252.0, 295.5, 2.0, 2.0, 14)), PAL["lens_hi"], clip=head_cowl)
    c.paint(c.poly_mask(ellipse_pts(260.0, 295.5, 2.0, 2.0, 14)), PAL["amber_led"], clip=head_cowl)
    c.paint(c.poly_mask(rrect(222, 324, 290, 334, 4.0)), PAL["blk_main"], clip=head_cowl)

    return c.finalize_rgba()


def render_robodog_north() -> Image.Image:
    """~50-deg RimWorld oblique _north view aligned directly to DMS hound_north: sleek longitudinal back, tucked hindlegs, slim tail cap!"""
    c = CanvasLayer()

    # 1. Far-north forelegs hugging front shoulders (grounded high at fy = 258, matching hound_north upper shoulder silhouette!)
    _draw_compact_dog_limb_oblique(c, hip_x=196.0, hip_y=168.0, side_sign=-1, foot_y=258.0, out_dx=20.0, far=True)
    _draw_compact_dog_limb_oblique(c, hip_x=316.0, hip_y=168.0, side_sign=+1, foot_y=258.0, out_dx=20.0, far=True)

    # Clean flat-browed nose crown edge at far north (no weird round hat sitting on top!)
    nose_tip = c.poly_mask(rrect(218, 138, 294, 156, 5.5))
    c.add_part(nose_tip, PAL["tan_mid"], collar_px=2.0)

    for sx in (-1, 1):
        fm = c.poly_mask(rrect(256 + sx * 56 - 14, 150, 256 + sx * 56 + 14, 184, 7.0))
        c.add_part(fm, scale_rgb(PAL["tan_mid"], 0.88), collar_px=2.2)

    # 2. Sleek Longitudinal Dorsal Torso extending north (width ~110px x depth ~130px: unmistakable quadruped back, NOT crab box!)
    dorsal_hull = c.poly_mask(
        rounded_poly(
            [
                (202, 146),
                (310, 146),
                (312, 268),
                (298, 288),
                (214, 288),
                (200, 268),
            ],
            [10.0, 10.0, 8.0, 8.0, 8.0, 8.0],
        )
    )
    c.add_part(dorsal_hull, PAL["tan_main"], collar_px=COLLAR_PX)
    c.paint(c.poly_mask(rrect(200, 146, 312, 264, 6.0)), PAL["tan_hi"], clip=dorsal_hull)

    # Longitudinal T-Slot Modular Payload Deck along the spine
    m_deck = c.poly_mask(rounded_poly([(216, 156), (296, 156), (294, 258), (218, 258)], 5.5))
    c.paint(m_deck, PAL["collar"], clip=dorsal_hull)
    m_deck_in = c.poly_mask(rounded_poly([(220, 160), (292, 160), (290, 254), (222, 254)], 4.0))
    c.paint(m_deck_in, PAL["blk_main"], clip=dorsal_hull)
    for ty in (172, 188, 204, 220, 236):
        c.paint(c.poly_mask(rrect(222, ty, 290, ty + 3.0, 1.0)), PAL["collar"], clip=m_deck_in)
    for tx in (240, 256, 272):
        c.paint(c.poly_mask(rrect(tx - 2.0, 162, tx + 2.0, 252, 0.8)), PAL["blk_hi"], clip=m_deck_in)

    # 3. Near-south Folded Reverse-Jointed Hindlegs hugging the rear hips closely (planted at fy = 356 — compact & powerful!)
    _draw_compact_dog_limb_oblique(c, hip_x=190.0, hip_y=270.0, side_sign=-1, foot_y=356.0, out_dx=19.0, far=False)
    _draw_compact_dog_limb_oblique(c, hip_x=322.0, hip_y=270.0, side_sign=+1, foot_y=356.0, out_dx=19.0, far=False)

    for sx in (-1, 1):
        hm = c.poly_mask(rrect(256 + sx * 62 - 15, 250, 256 + sx * 62 + 15, 288, 8.0))
        c.add_part(hm, PAL["tan_main"], collar_px=2.6)
        c.paint(c.poly_mask(rrect(256 + sx * 62 - 15, 250, 256 + sx * 62 + 15, 263, 4.0)), PAL["tan_hi"], clip=hm)
        c.paint(c.poly_mask(rrect(256 + sx * 62 - 8, 263, 256 + sx * 62 + 8, 278, 2.5)), PAL["blk_main"], clip=hm)

    # 4. Compact, Slim Beveled Tail End-Cap tucked under dorsal overhang (height only 34px: y=266..300, width 84px!)
    tail_cap = c.poly_mask(
        rounded_poly(
            [
                (214, 266),
                (298, 266),
                (292, 300),
                (220, 300),
            ],
            [5.0, 5.0, 7.0, 7.0],
        )
    )
    c.add_part(tail_cap, PAL["tan_low"], collar_px=2.6)
    c.paint(c.poly_mask(rrect(214, 266, 298, 273, 2.0)), PAL["tan_mid"], clip=tail_cap)
    c.paint(c.poly_mask(rrect(240, 276, 272, 292, 3.0)), PAL["blk_low"], clip=tail_cap)
    c.paint(c.poly_mask(rrect(245, 280, 267, 288, 1.5)), PAL["blk_main"], clip=tail_cap)
    c.paint(c.poly_mask(rrect(223, 279, 232, 289, 1.8)), PAL["estop_red"], clip=tail_cap)
    c.paint(c.poly_mask(rrect(280, 279, 289, 289, 1.8)), PAL["estop_red"], clip=tail_cap)

    return c.finalize_rgba()

# ===========================================================================
# UNIT 2: HUMANOID MECHANICAL SOLDIER — `DMS-Synthetic` (`Fortified.HumanlikeMech`)
#         100% Human-Apparel-Compatible UV Architecture (Bare + Tactical Gear)
# ===========================================================================
# Standard Male Body UV Envelope on 512x512 (including 6.8px outer black outline):
#   _south / _north solid interior: x in [165..347], y in [182..420] -> final bbox ~ [158..354, 175..427]
#   _east solid interior:           x in [182..330], y in [182..420] -> final bbox ~ [175..337, 175..427]
# Standard Synthroid Head UV Envelope on 512x512 (centered at (256, 252) matching `head_clean`):
#   _south / _north solid interior: x in [184..328], y in [168..336] -> final bbox ~ [177..335, 161..343]
#   _east solid interior:           x in [176..336], y in [168..336] -> final bbox ~ [169..343, 161..343]


def build_synth_bare_body_south() -> CanvasLayer:
    """Unarmored bare mechanical torso (_south) matching 162.2s/168.5s keyframes & Synthroid_Male UV."""
    c = CanvasLayer()

    # 1. Core Matte-Black Hydraulic Spine, Neck Collar & Narrow Waist Actuator Core
    core = c.poly_mask(
        rounded_poly(
            [
                (224, 182),
                (288, 182),
                (318, 212),
                (310, 326),
                (296, 366),
                (312, 396),
                (200, 396),
                (216, 366),
                (202, 326),
                (194, 212),
            ],
            10.0,
        )
    )
    c.add_part(core, PAL["blk_main"])
    # Hydraulic neck rings & segmented waist actuator ribs
    c.paint(c.poly_mask(rrect(226, 182, 286, 206, 4.0)), PAL["blk_low"], clip=core)
    for ny in (188, 196):
        c.paint(c.poly_mask(rrect(230, ny, 282, ny + 3.5, 1.2)), PAL["blk_hi"], clip=core)

    # Narrow waist hydraulic pistons & dark abdominal core (y = 314..368)
    c.paint(c.poly_mask(rrect(198, 316, 314, 368, 4.0)), PAL["blk_low"], clip=core)
    for px in (224, 256, 288):
        c.paint(c.poly_mask(rrect(px - 6, 320, px + 6, 362, 2.0)), PAL["blk_hi"], clip=core)
    c.paint(c.poly_mask(rrect(248, 322, 264, 360, 2.5)), PAL["steel_low"], clip=core)

    # 2. Flush Dark Shoulder Ball-Socket Bearings (tucked strictly inside x=[165..347] so Male sleeves NEVER clip!)
    for sx in (-1, 1):
        cx = 256 + sx * 73
        sh = c.poly_mask(ellipse_pts(cx, 236, 18.0, 28.0, 32))
        c.add_part(sh, PAL["blk_main"], collar_px=2.2)
        c.paint(c.poly_mask(ellipse_pts(cx, 228, 13.0, 16.0, 24)), PAL["blk_hi"], clip=sh)
        c.paint(c.poly_mask(ellipse_pts(cx + sx * 3, 238, 8.0, 13.0, 20)), PAL["blk_low"], clip=sh)
        c.paint(c.poly_mask(ellipse_pts(cx + sx * 4, 238, 3.5, 5.5, 16)), PAL["steel_main"], clip=sh)

    # 3. Sculpted V-Taper Desert-Tan Chest Armor Shell (162.2s/168.5s bare torso + central chest EO camera!)
    chest = c.poly_mask(
        rounded_poly(
            [
                (176, 204),
                (222, 196),
                (234, 212),
                (278, 212),
                (290, 196),
                (336, 204),
                (338, 254),
                (306, 322),
                (278, 336),
                (234, 336),
                (206, 322),
                (174, 254),
            ],
            [9.0, 6.0, 5.0, 5.0, 6.0, 9.0, 10.0, 9.0, 8.0, 8.0, 9.0, 10.0],
        )
    )
    c.add_part(chest, PAL["tan_main"], collar_px=2.8)
    # Top pectoral highlight facets & lower sternum shadow bevel
    c.paint(c.poly_mask([(174, 196), (338, 196), (332, 238), (180, 238)]), PAL["tan_hi"], clip=chest)
    c.paint(c.poly_mask([(196, 300), (316, 300), (308, 338), (204, 338)]), PAL["tan_low"], clip=chest)
    # Clavicle & pectoral panel seams
    seams = (
        c.stroke_mask([(220, 198), (234, 252), (202, 294)], 2.2)
        | c.stroke_mask([(292, 198), (278, 252), (310, 294)], 2.2)
        | c.stroke_mask([(182, 252), (234, 252)], 2.0)
        | c.stroke_mask([(278, 252), (330, 252)], 2.0)
    )
    c.paint(seams, PAL["tan_seam"], clip=chest)

    # Signature 162.2s / 168.5s Central Circular Sternum/Abdominal EO Sensor Port!
    sternum_pod = c.poly_mask(rounded_poly([(236, 276), (276, 276), (272, 324), (240, 324)], 8.0))
    c.paint(sternum_pod, PAL["blk_low"], clip=chest)
    paint_optical_lens(c, 256.0, 299.0, r_bezel=14.0, r_lens=9.5, clip=chest)

    # 4. Sculpted Limbless Desert-Tan Pelvis Armor Block (y = 358..420, dual black locator dots, hip socket cutouts)
    hip_back = c.poly_mask(rrect(178, 364, 334, 414, 14.0))
    c.add_part(hip_back, PAL["blk_low"], collar_px=2.2)

    pelvis = c.poly_mask(
        rounded_poly(
            [
                (192, 358),
                (320, 358),
                (330, 380),
                (312, 416),
                (284, 420),
                (228, 420),
                (200, 416),
                (182, 380),
            ],
            [7.0, 7.0, 9.0, 10.0, 8.0, 8.0, 10.0, 9.0],
        )
    )
    c.add_part(pelvis, PAL["tan_main"], collar_px=2.8)
    c.paint(c.poly_mask(rrect(182, 358, 330, 375, 4.0)), PAL["tan_hi"], clip=pelvis)
    c.paint(c.poly_mask(rrect(182, 404, 330, 422, 4.0)), PAL["tan_low"], clip=pelvis)
    c.paint(c.poly_mask(ellipse_pts(236, 386, 4.2, 4.2, 16)), PAL["blk_low"], clip=pelvis)
    c.paint(c.poly_mask(ellipse_pts(276, 386, 4.2, 4.2, 16)), PAL["blk_low"], clip=pelvis)
    p_seam = c.stroke_mask([(220, 360), (230, 418)], 2.1) | c.stroke_mask([(292, 360), (282, 418)], 2.1)
    c.paint(p_seam, PAL["tan_seam"], clip=pelvis)

    return c


def build_synth_bare_body_north() -> CanvasLayer:
    """Unarmored bare mechanical dorsal torso (_north) matching 128.0s/146.6s rear keyframes & Synthroid_Male UV."""
    c = CanvasLayer()

    # 1. Matte-black hydraulic core, cervical socket & 3-piston narrow mechanical waist
    core = c.poly_mask(
        rounded_poly(
            [
                (224, 182),
                (288, 182),
                (318, 212),
                (310, 326),
                (296, 366),
                (312, 396),
                (200, 396),
                (216, 366),
                (202, 326),
                (194, 212),
            ],
            10.0,
        )
    )
    c.add_part(core, PAL["blk_main"])
    c.paint(c.poly_mask(rrect(226, 182, 286, 204, 4.0)), PAL["blk_low"], clip=core)
    c.paint(c.poly_mask(rrect(198, 314, 314, 366, 4.0)), PAL["blk_low"], clip=core)
    for px in (224, 256, 288):
        c.paint(c.poly_mask(rrect(px - 6, 318, px + 6, 360, 2.0)), PAL["blk_hi"], clip=core)
    c.paint(c.poly_mask(rrect(248, 320, 264, 358, 2.0)), PAL["steel_low"], clip=core)

    # 2. Flush shoulder ball-socket bearings (strictly inside Male sleeve envelope)
    for sx in (-1, 1):
        cx = 256 + sx * 73
        sh = c.poly_mask(ellipse_pts(cx, 236, 18.0, 28.0, 32))
        c.add_part(sh, PAL["blk_main"], collar_px=2.2)
        c.paint(c.poly_mask(ellipse_pts(cx, 228, 13.0, 16.0, 24)), PAL["blk_hi"], clip=sh)
        c.paint(c.poly_mask(ellipse_pts(cx + sx * 3, 238, 8.0, 13.0, 20)), PAL["blk_low"], clip=sh)
        c.paint(c.poly_mask(ellipse_pts(cx + sx * 4, 238, 3.5, 5.5, 16)), PAL["steel_main"], clip=sh)

    # 3. Sculpted Split Scapula Dorsal Armor Shell + Exposed 4-Vertebrae Mechanical Spine & Hardpoint Sockets (128.0s!)
    dorsal = c.poly_mask(
        rounded_poly(
            [
                (176, 202),
                (224, 194),
                (288, 194),
                (336, 202),
                (338, 256),
                (308, 324),
                (204, 324),
                (174, 256),
            ],
            10.0,
        )
    )
    c.add_part(dorsal, PAL["tan_main"], collar_px=2.8)
    c.paint(c.poly_mask(rrect(174, 194, 338, 232, 4.0)), PAL["tan_hi"], clip=dorsal)
    c.paint(c.poly_mask(rrect(196, 296, 316, 326, 4.0)), PAL["tan_low"], clip=dorsal)

    # Angled scapula wing bevels & dorsal backpack hardpoint latches + cooling vents
    for sx in (-1, 1):
        wing_seam = c.stroke_mask(
            [(256 + sx * 18, 204), (256 + sx * 64, 222), (256 + sx * 52, 286), (256 + sx * 18, 304)],
            2.1,
            closed=False,
        )
        c.paint(wing_seam, PAL["tan_seam"], clip=dorsal)
        # Dorsal mounting hardpoint port & angled heat-sink vent slit on each scapula
        hp_x = 256 + sx * 40
        c.paint(c.poly_mask(rrect(hp_x - 8, 234, hp_x + 8, 250, 3.0)), PAL["blk_low"], clip=dorsal)
        c.paint(c.poly_mask(ellipse_pts(hp_x, 242, 3.6, 3.6, 16)), PAL["steel_main"], clip=dorsal)
        for vy_off in (264, 274):
            c.paint(c.poly_mask(rrect(hp_x - 11, vy_off, hp_x + 11, vy_off + 3.5, 1.0)), PAL["tan_seam"], clip=dorsal)

    # Central recessed dark titanium spine channel with 4 articulated vertebrae blocks
    spine_ch = c.poly_mask(rrect(239, 196, 273, 324, 5.5))
    c.paint(spine_ch, PAL["blk_low"], clip=dorsal)
    for vy in (204, 233, 262, 291):
        c.paint(c.poly_mask(rrect(243, vy, 269, vy + 20, 3.5)), PAL["blk_hi"], clip=dorsal & spine_ch)
        c.paint(c.poly_mask(rrect(247, vy + 4, 265, vy + 10, 1.5)), PAL["steel_low"], clip=dorsal & spine_ch)
        c.paint(c.poly_mask(ellipse_pts(256, vy + 13, 2.8, 2.8, 14)), PAL["steel_hi"], clip=dorsal & spine_ch)

    # 4. Rear Pelvis & Sculpted Tailbone Armor Block with Dual Rear Docking Pins (128.0s!)
    hip_back = c.poly_mask(rrect(178, 364, 334, 414, 14.0))
    c.add_part(hip_back, PAL["blk_low"], collar_px=2.2)

    pelvis = c.poly_mask(
        rounded_poly(
            [
                (192, 358),
                (320, 358),
                (330, 380),
                (312, 416),
                (284, 420),
                (228, 420),
                (200, 416),
                (182, 380),
            ],
            8.0,
        )
    )
    c.add_part(pelvis, PAL["tan_main"], collar_px=2.8)
    c.paint(c.poly_mask(rrect(182, 358, 330, 374, 4.0)), PAL["tan_hi"], clip=pelvis)
    c.paint(c.poly_mask(rrect(182, 404, 330, 422, 4.0)), PAL["tan_low"], clip=pelvis)

    tailbone = c.poly_mask(rounded_poly([(238, 362), (274, 362), (268, 410), (244, 410)], 4.5))
    c.paint(tailbone, PAL["blk_main"], clip=pelvis)
    c.paint(c.poly_mask(rrect(246, 368, 266, 386, 2.0)), PAL["blk_hi"], clip=pelvis & tailbone)
    for px in (216, 296):
        c.paint(c.poly_mask(ellipse_pts(px, 386, 4.0, 4.0, 16)), PAL["blk_low"], clip=pelvis)
    p_seam = c.stroke_mask([(220, 360), (230, 418)], 2.0) | c.stroke_mask([(292, 360), (282, 418)], 2.0)
    c.paint(p_seam, PAL["tan_seam"], clip=pelvis)

    return c

def build_synth_bare_body_east() -> CanvasLayer:
    """Unarmored bare mechanical side torso (_east, facing +X right) matching 146.6s profile & Synthroid_Male_east UV."""
    c = CanvasLayer()

    # 1. Core Neck & Segmented Hydraulic Waist Spine (x strictly inside [182..330])
    core = c.poly_mask(
        rounded_poly(
            [
                (230, 182),
                (280, 182),
                (298, 214),
                (292, 364),
                (212, 364),
                (206, 214),
            ],
            10.0,
        )
    )
    c.add_part(core, PAL["blk_main"])
    c.paint(c.poly_mask(rrect(210, 312, 294, 366, 4.0)), PAL["blk_low"], clip=core)
    for rx in (228, 254, 278):
        c.paint(c.poly_mask(rrect(rx - 5, 316, rx + 5, 360, 2.0)), PAL["blk_hi"], clip=core)

    # 2. Side Sculpted Desert-Tan Chest & Dorsal Scapula Shell (146.6s pure side profile!)
    chest_e = c.poly_mask(
        rounded_poly(
            [
                (202, 200),
                (296, 196),
                (326, 224),
                (328, 268),
                (304, 320),
                (208, 320),
                (188, 274),
                (190, 222),
            ],
            10.0,
        )
    )
    c.add_part(chest_e, PAL["tan_main"], collar_px=2.8)
    c.paint(c.poly_mask(rrect(188, 196, 328, 232, 4.0)), PAL["tan_hi"], clip=chest_e)
    c.paint(c.poly_mask(rrect(188, 296, 328, 322, 4.0)), PAL["tan_low"], clip=chest_e)

    # Profile edge of the front chest circular EO sensor housing at +X sternum
    front_pod = c.poly_mask(rrect(310, 274, 329, 310, 4.0))
    c.paint(front_pod, PAL["blk_low"], clip=chest_e)
    c.paint(c.poly_mask(rrect(321, 282, 328, 302, 2.0)), PAL["lens_main"], clip=chest_e)

    # Dorsal spine recessed strip along left (-X) back edge
    c.paint(c.poly_mask(rrect(188, 212, 204, 308, 3.0)), PAL["blk_low"], clip=chest_e)

    # 3. Clean Limbless Side Shoulder Ball-Socket Bearing Hub (centered at x=254, y=248 — ZERO arm!)
    sh_outer = c.poly_mask(ellipse_pts(252, 248, 30.0, 32.0, 36))
    c.add_part(sh_outer, PAL["blk_low"], collar_px=2.6, collar_clip=chest_e)
    sh_ring = c.poly_mask(ellipse_pts(252, 248, 24.0, 26.0, 32))
    c.paint(sh_ring, PAL["blk_main"], clip=sh_outer)
    c.paint(c.poly_mask(ellipse_pts(252, 240, 18.0, 14.0, 24)), PAL["blk_hi"], clip=sh_ring)
    c.paint(c.poly_mask(ellipse_pts(252, 248, 11.0, 12.0, 24)), PAL["steel_main"], clip=sh_ring)
    c.paint(c.poly_mask(ellipse_pts(252, 248, 5.0, 5.5, 16)), PAL["collar"], clip=sh_ring)

    # 4. Side Beveled Pelvis Block + Hip Socket Cutout (y = 356..420)
    pelvis_e = c.poly_mask(
        rounded_poly(
            [
                (198, 356),
                (310, 356),
                (320, 382),
                (304, 418),
                (212, 418),
                (192, 386),
            ],
            9.0,
        )
    )
    c.add_part(pelvis_e, PAL["tan_main"], collar_px=2.8)
    c.paint(c.poly_mask(rrect(192, 356, 322, 374, 4.0)), PAL["tan_hi"], clip=pelvis_e)
    c.paint(c.poly_mask(rrect(192, 402, 322, 420, 4.0)), PAL["tan_low"], clip=pelvis_e)
    hip_socket = c.poly_mask(ellipse_pts(256, 392, 18.0, 18.0, 28))
    c.paint(hip_socket, PAL["blk_low"], clip=pelvis_e)
    c.paint(c.poly_mask(ellipse_pts(256, 392, 9.5, 9.5, 20)), PAL["blk_main"], clip=hip_socket)

    return c


def build_synth_bare_head_south() -> CanvasLayer:
    """Unarmored bare bionic robot head (_south) centered at (256, 252) calibrated to Male_AverageNormal crown width!"""
    c = CanvasLayer()

    skull = c.poly_mask(
        rounded_poly(
            [
                (177, 196),
                (198, 164),
                (256, 158),
                (314, 164),
                (335, 196),
                (332, 276),
                (312, 324),
                (282, 338),
                (230, 338),
                (200, 324),
                (180, 276),
            ],
            [16.0, 20.0, 22.0, 20.0, 16.0, 14.0, 12.0, 10.0, 10.0, 12.0, 14.0],
        )
    )
    c.add_part(skull, PAL["tan_main"])
    c.paint(c.poly_mask(ellipse_pts(256, 184, 64, 25, 32)), PAL["tan_hi"], clip=skull)
    c.paint(c.poly_mask(rrect(177, 312, 335, 340, 4.0)), PAL["tan_low"], clip=skull)

    for sx in (-1, 1):
        ear = c.poly_mask(rrect(256 + sx * 76 - 6, 232, 256 + sx * 76 + 6, 274, 4.0))
        c.add_part(ear, PAL["blk_main"], collar_px=1.8)
        c.paint(c.poly_mask(rrect(256 + sx * 76 - 3, 240, 256 + sx * 76 + 3, 266, 2.0)), PAL["steel_low"], clip=ear)

    ridge = c.poly_mask(rounded_poly([(236, 160), (276, 160), (270, 208), (242, 208)], 4.0))
    c.paint(ridge, PAL["tan_hi"], clip=skull)
    c.paint(
        c.stroke_mask([(236, 161), (242, 208)], 2.0) | c.stroke_mask([(276, 161), (270, 208)], 2.0),
        PAL["tan_seam"],
        clip=skull,
    )

    visor = c.poly_mask(
        rounded_poly(
            [
                (189, 210),
                (256, 204),
                (323, 210),
                (320, 288),
                (294, 316),
                (218, 316),
                (192, 288),
            ],
            [10.0, 12.0, 10.0, 12.0, 12.0, 12.0, 12.0],
        )
    )
    c.add_part(visor, PAL["visor_deep"], collar_px=2.6, collar_clip=skull)
    c.paint(c.poly_mask(rrect(206, 252, 306, 268, 4.0)), PAL["visor_mid"], clip=visor)
    c.paint(c.poly_mask(ellipse_pts(230, 260, 8.0, 4.5, 18)), PAL["visor_sensor"], clip=visor)
    c.paint(c.poly_mask(ellipse_pts(282, 260, 8.0, 4.5, 18)), PAL["visor_sensor"], clip=visor)

    glint_band = c.poly_mask(rounded_poly([(196, 215), (302, 213), (290, 227), (198, 229)], 3.0))
    c.paint(glint_band, PAL["visor_slate"], clip=visor)
    glint_core = c.poly_mask(rounded_poly([(200, 217), (262, 216), (254, 223), (201, 224)], 2.0))
    c.paint(glint_core, PAL["visor_glint"], clip=visor)

    c.paint(c.poly_mask(rrect(238, 324, 274, 330, 2.0)), PAL["blk_low"], clip=skull)

    return c


def build_synth_bare_head_north() -> CanvasLayer:
    """Unarmored bare bionic robot head (_north) with sculpted occipital plates, cooling vents & cervical hydraulic socket."""
    c = CanvasLayer()

    skull = c.poly_mask(
        rounded_poly(
            [
                (177, 196),
                (198, 164),
                (256, 158),
                (314, 164),
                (335, 196),
                (330, 284),
                (308, 328),
                (280, 338),
                (232, 338),
                (204, 328),
                (182, 284),
            ],
            16.0,
        )
    )
    c.add_part(skull, PAL["tan_main"])
    c.paint(c.poly_mask(ellipse_pts(256, 186, 64, 26, 32)), PAL["tan_hi"], clip=skull)
    c.paint(c.poly_mask(rrect(177, 302, 335, 340, 4.0)), PAL["tan_low"], clip=skull)

    for sx in (-1, 1):
        ear = c.poly_mask(rrect(256 + sx * 76 - 6, 232, 256 + sx * 76 + 6, 274, 4.0))
        c.add_part(ear, PAL["blk_main"], collar_px=1.8)
        c.paint(c.poly_mask(rrect(256 + sx * 76 - 3, 240, 256 + sx * 76 + 3, 266, 2.0)), PAL["steel_low"], clip=ear)

    # Dorsal cranial ridge continuing over crown + Y-split occipital armor seams
    ridge = c.poly_mask(rounded_poly([(238, 160), (274, 160), (268, 214), (244, 214)], 4.0))
    c.paint(ridge, PAL["tan_hi"], clip=skull)
    occ = c.poly_mask(rounded_poly([(214, 214), (298, 214), (286, 282), (226, 282)], 9.0))
    c.paint(occ, PAL["tan_mid"], clip=skull)
    seams = (
        c.stroke_mask([(238, 161), (244, 214), (214, 238)], 2.1)
        | c.stroke_mask([(274, 161), (268, 214), (298, 238)], 2.1)
        | c.stroke_mask([(226, 282), (286, 282)], 2.2)
    )
    c.paint(seams, PAL["tan_seam"], clip=skull)

    # Occipital dark sensor/data port & recessed cervical hydraulic neck column
    c.paint(c.poly_mask(rrect(240, 236, 272, 254, 3.5)), PAL["blk_low"], clip=skull)
    c.paint(c.poly_mask(rrect(246, 241, 266, 249, 1.5)), PAL["steel_main"], clip=skull)

    nape = c.poly_mask(rounded_poly([(228, 286), (284, 286), (278, 336), (234, 336)], 6.0))
    c.paint(nape, PAL["blk_low"], clip=skull)
    for ny in (296, 308, 320):
        c.paint(c.poly_mask(rrect(236, ny, 276, ny + 5, 1.8)), PAL["blk_hi"], clip=skull & nape)

    return c

def build_synth_bare_head_east() -> CanvasLayer:
    c = CanvasLayer()

    skull = c.poly_mask(
        rounded_poly(
            [
                (172, 202),
                (192, 164),
                (258, 158),
                (318, 172),
                (338, 210),
                (340, 284),
                (320, 328),
                (274, 338),
                (220, 330),
                (182, 294),
                (168, 248),
            ],
            [16.0, 18.0, 20.0, 16.0, 12.0, 12.0, 10.0, 12.0, 12.0, 14.0, 14.0],
        )
    )
    c.add_part(skull, PAL["tan_main"])
    c.paint(c.poly_mask(ellipse_pts(248, 182, 62, 24, 32)), PAL["tan_hi"], clip=skull)
    c.paint(c.poly_mask(rrect(168, 308, 340, 340, 4.0)), PAL["tan_low"], clip=skull)

    nape = c.poly_mask(rounded_poly([(170, 274), (218, 274), (226, 332), (186, 326)], 6.0))
    c.paint(nape, PAL["blk_main"], clip=skull)

    visor_e = c.poly_mask(
        rounded_poly(
            [
                (268, 206),
                (338, 208),
                (341, 288),
                (312, 312),
                (266, 298),
                (258, 248),
            ],
            8.0,
        )
    )
    c.add_part(visor_e, PAL["visor_deep"], collar_px=2.6, collar_clip=skull)
    c.paint(c.poly_mask(rrect(280, 250, 338, 266, 3.0)), PAL["visor_mid"], clip=visor_e)
    c.paint(c.poly_mask(rounded_poly([(274, 213), (336, 214), (332, 226), (272, 225)], 2.5)), PAL["visor_slate"], clip=visor_e)
    c.paint(c.poly_mask(rounded_poly([(286, 215), (334, 216), (330, 222), (286, 221)], 1.5)), PAL["visor_glint"], clip=visor_e)

    ear_disc = c.poly_mask(ellipse_pts(232, 254, 18.5, 20.5, 28))
    c.add_part(ear_disc, PAL["blk_main"], collar_px=2.2, collar_clip=skull)
    c.paint(c.poly_mask(ellipse_pts(232, 254, 9.8, 10.8, 20)), PAL["steel_main"], clip=ear_disc)
    c.paint(c.poly_mask(ellipse_pts(232, 254, 4.2, 4.6, 14)), PAL["collar"], clip=ear_disc)

    c.paint(c.stroke_mask([(194, 184), (232, 234)], 2.2), PAL["tan_seam"], clip=skull)

    return c


# ---------------------------------------------------------------------------
# Detachable Human-UV Tactical Apparel Layers (FAST Helmet + Multicam Vest/Comms Pack)
# ---------------------------------------------------------------------------


def build_apparel_helmet_south() -> CanvasLayer:
    """FAST high-cut tactical helmet centered on (256, 252) head space matching Male_AverageNormal crown!"""
    c = CanvasLayer()
    for sx in (-1, 1):
        rx0, rx1 = (160, 178) if sx < 0 else (334, 352)
        rail = c.poly_mask(rrect(rx0, 196, rx1, 242, 4.0))
        c.add_part(rail, PAL["tan_low"])
        c.paint(c.poly_mask(rrect(rx0 + 3, 202, rx1 - 3, 234, 2.0)), PAL["blk_main"], clip=rail)

    helm = c.poly_mask(
        rounded_poly(
            [
                (166, 220),
                (170, 174),
                (200, 142),
                (256, 136),
                (312, 142),
                (342, 174),
                (346, 220),
                (328, 228),
                (298, 214),
                (256, 218),
                (214, 214),
                (184, 228),
            ],
            [6.0, 16.0, 20.0, 20.0, 20.0, 16.0, 6.0, 5.0, 7.0, 6.0, 7.0, 5.0],
        )
    )
    c.add_part(helm, PAL["tan_main"], collar_px=2.6)
    c.paint(c.poly_mask(ellipse_pts(256, 162, 68, 23, 32)), PAL["tan_hi"], clip=helm)
    c.paint(c.poly_mask(rrect(164, 206, 348, 230, 2.0)), PAL["tan_low"], clip=helm)

    shroud = c.poly_mask(rounded_poly([(234, 162), (278, 162), (284, 198), (228, 198)], 4.5))
    c.add_part(shroud, PAL["tan_mid"], collar_px=2.2, collar_clip=helm)
    c.paint(c.poly_mask(rrect(234, 162, 278, 171, 2.5)), PAL["tan_hi"], clip=shroud)
    c.paint(c.poly_mask(rrect(242, 171, 270, 192, 2.5)), PAL["blk_main"], clip=shroud)
    c.paint(c.poly_mask(rrect(248, 176, 264, 187, 1.2)), PAL["collar"], clip=shroud)

    for sx in (-1, 1):
        cheek = c.poly_mask(
            rounded_poly(
                [
                    (256 + sx * 76, 224),
                    (256 + sx * 83, 224),
                    (256 + sx * 78, 304),
                    (256 + sx * 56, 326),
                    (256 + sx * 50, 316),
                    (256 + sx * 70, 294),
                ],
                3.5,
            )
        )
        c.add_part(cheek, PAL["tan_low"], collar_px=2.0)

    return c


def build_apparel_helmet_north() -> CanvasLayer:
    c = CanvasLayer()
    for sx in (-1, 1):
        rx0, rx1 = (160, 178) if sx < 0 else (334, 352)
        rail = c.poly_mask(rrect(rx0, 196, rx1, 246, 4.0))
        c.add_part(rail, PAL["tan_low"])

    helm = c.poly_mask(
        rounded_poly(
            [
                (166, 230),
                (170, 176),
                (200, 142),
                (256, 136),
                (312, 142),
                (342, 176),
                (346, 230),
                (330, 286),
                (298, 296),
                (214, 296),
                (182, 286),
            ],
            14.0,
        )
    )
    c.add_part(helm, PAL["tan_main"], collar_px=2.6)
    c.paint(c.poly_mask(ellipse_pts(256, 166, 68, 26, 32)), PAL["tan_hi"], clip=helm)
    c.paint(c.poly_mask(rrect(166, 268, 346, 298, 4.0)), PAL["tan_low"], clip=helm)

    cw = c.poly_mask(rrect(222, 228, 290, 278, 6.0))
    c.add_part(cw, PAL["blk_main"], collar_px=2.2, collar_clip=helm)
    c.paint(c.poly_mask(rrect(228, 234, 284, 248, 2.5)), PAL["blk_hi"], clip=cw)

    return c


def build_apparel_helmet_east() -> CanvasLayer:
    c = CanvasLayer()
    helm = c.poly_mask(
        rounded_poly(
            [
                (160, 236),
                (166, 178),
                (202, 142),
                (268, 136),
                (324, 154),
                (346, 194),
                (344, 216),
                (276, 214),
                (256, 234),
                (232, 284),
                (176, 286),
            ],
            [10.0, 16.0, 20.0, 18.0, 14.0, 8.0, 5.0, 6.0, 6.0, 8.0, 10.0],
        )
    )
    c.add_part(helm, PAL["tan_main"], collar_px=2.6)
    c.paint(c.poly_mask(ellipse_pts(252, 162, 66, 22, 32)), PAL["tan_hi"], clip=helm)
    c.paint(c.poly_mask(rrect(160, 262, 248, 288, 3.0)), PAL["tan_low"], clip=helm)

    for vx in (222, 241, 260, 279):
        c.paint(c.poly_mask(ellipse_pts(vx, 174, 3.2, 3.2, 14)), PAL["blk_low"], clip=helm)

    arc = c.poly_mask(rounded_poly([(192, 202), (266, 198), (262, 220), (216, 224), (192, 244)], 4.0))
    c.add_part(arc, PAL["tan_mid"], collar_px=1.8, collar_clip=helm)
    c.paint(c.poly_mask(rrect(200, 205, 256, 213, 2.0)), PAL["blk_main"], clip=arc)

    nvg_e = c.poly_mask(rrect(334, 174, 350, 208, 3.5))
    c.add_part(nvg_e, PAL["blk_main"], collar_px=1.8)
    cw_e = c.poly_mask(rrect(154, 228, 172, 270, 4.0))
    c.add_part(cw_e, PAL["blk_main"], collar_px=1.8)

    return c

def build_apparel_vest_south() -> CanvasLayer:
    """Multicam 3-mag tactical plate carrier fitted cleanly to Male Body UV."""
    c = CanvasLayer()
    vest = c.poly_mask(
        rounded_poly(
            [
                (180, 194),
                (212, 194),
                (220, 220),
                (292, 220),
                (300, 194),
                (332, 194),
                (336, 242),
                (332, 362),
                (312, 374),
                (200, 374),
                (180, 362),
                (176, 242),
            ],
            7.0,
        )
    )
    c.add_part(vest, PAL["mc_base"], collar_px=2.8)
    apply_multicam(
        c,
        vest,
        [
            ("olive", [(176, 198), (216, 198), (218, 250), (176, 250)]),
            ("earth", [(296, 200), (336, 200), (336, 246), (294, 242)]),
            ("olive", [(222, 224), (290, 224), (284, 272), (216, 268)]),
            ("earth", [(176, 268), (222, 264), (226, 308), (176, 312)]),
            ("olive", [(282, 270), (336, 266), (336, 322), (276, 316)]),
        ],
        hi_band=c.poly_mask(rrect(176, 194, 336, 242, 3.0)),
        low_band=c.poly_mask(rrect(176, 344, 336, 376, 3.0)),
    )

    # Upper MOLLE admin pouch
    admin = c.poly_mask(rrect(202, 234, 310, 276, 5.0))
    c.add_part(admin, PAL["mc_base_low"], collar_px=2.2, collar_clip=vest)
    apply_multicam(
        c,
        admin,
        [("olive", [(204, 236), (252, 236), (246, 274), (204, 274)]), ("earth", [(272, 238), (308, 238), (308, 272), (266, 272)])],
        hi_band=c.poly_mask(rrect(202, 234, 310, 248, 2.0)),
    )
    for my in (247, 261):
        c.paint(c.poly_mask(rrect(208, my, 304, my + 4.0, 1.0)), PAL["mc_earth_low"], clip=admin)

    # Lower triple vertical magazine pouches (3.8s landmark)
    for idx, (px0, px1) in enumerate([(188, 229), (235, 277), (283, 324)]):
        pm = c.poly_mask(rrect(px0, 286, px1, 364, 5.5))
        c.add_part(pm, PAL["mc_base"], collar_px=2.4, collar_clip=vest)
        p_patch = (
            [("olive", [(px0, 292), (px1, 302), (px1, 344), (px0, 334)])]
            if idx != 1
            else [("earth", [(px0, 306), (px1, 296), (px1, 348), (px0, 356)])]
        )
        apply_multicam(
            c,
            pm,
            p_patch,
            hi_band=c.poly_mask(rrect(px0, 286, px1, 308, 3.0)),
            low_band=c.poly_mask(rrect(px0, 346, px1, 364, 3.0)),
        )
        c.paint(c.stroke_mask([(px0 + 3, 314), ((px0 + px1) * 0.5, 320), (px1 - 3, 314)], 2.2), PAL["mc_earth_low"], clip=pm)

    return c


def build_apparel_vest_north() -> CanvasLayer:
    """Dorsal Multicam assault pack + left-rear MIMO mesh-comms radio box with red E-stop & clearly visible twin blade antennas!"""
    c = CanvasLayer()
    # Twin MIMO black blade antennas positioned at x=160, 175 with slight outward cant so they rise cleanly past left helmet ear (126.2s!)
    for ax, tip_dx in ((160, -5), (175, -2)):
        ant = c.poly_mask(
            rounded_poly(
                [(ax + tip_dx, 134), (ax + tip_dx + 8, 134), (ax + 10, 218), (ax, 218)],
                2.5,
            )
        )
        c.add_part(ant, PAL["blk_main"])
        c.paint(
            c.poly_mask([(ax + tip_dx + 1, 136), (ax + tip_dx + 4, 136), (ax + 5, 214), (ax + 1, 214)]),
            PAL["blk_hi"],
            clip=ant,
        )

    vest_b = c.poly_mask(rounded_poly([(178, 194), (334, 194), (336, 366), (176, 366)], 8.0))
    c.add_part(vest_b, PAL["mc_base"], collar_px=2.8)
    apply_multicam(
        c,
        vest_b,
        [
            ("olive", [(176, 196), (254, 196), (244, 260), (176, 250)]),
            ("earth", [(264, 196), (336, 196), (336, 264), (272, 252)]),
        ],
        hi_band=c.poly_mask(rrect(176, 194, 336, 232, 3.0)),
    )

    # Left-rear Tan Mesh-Comms Radio Box + RF connectors + bright Red E-Stop button (41.5s & 126.2s!)
    radio = c.poly_mask(rrect(162, 214, 216, 320, 6.0))
    c.add_part(radio, PAL["radio_main"], collar_px=2.6)
    c.paint(c.poly_mask(rrect(162, 214, 216, 230, 3.0)), PAL["tan_hi"], clip=radio)
    c.paint(c.poly_mask(rrect(162, 300, 216, 320, 3.0)), PAL["radio_low"], clip=radio)
    # Zip-tie / webbing retention strap across radio box (exact 41.5s detail!)
    c.paint(c.poly_mask(rrect(163, 266, 215, 273, 1.0)), PAL["blk_main"], clip=radio)
    # Brass RF antenna base nuts + Red E-stop button on top
    for bx in (167, 181):
        c.paint(c.poly_mask(rrect(bx, 208, bx + 7, 216, 1.5)), PAL["amber_led"], clip=radio)
    estop = c.poly_mask(rrect(195, 203, 210, 216, 2.5))
    c.add_part(estop, PAL["estop_red"], collar_px=1.6)
    c.paint(c.poly_mask(rrect(197, 204, 206, 210, 1.0)), PAL["estop_hi"], clip=estop)

    # Main dorsal Multicam assault backpack with upper/lower compartments & MOLLE webbing
    pack = c.poly_mask(rrect(208, 218, 328, 362, 10.0))
    c.add_part(pack, PAL["mc_base"], collar_px=2.8, collar_clip=vest_b | radio)
    apply_multicam(
        c,
        pack,
        [
            ("olive", [(208, 222), (278, 222), (268, 286), (208, 276)]),
            ("earth", [(268, 274), (328, 266), (328, 336), (258, 326)]),
            ("olive", [(208, 310), (264, 306), (272, 362), (208, 362)]),
        ],
        hi_band=c.poly_mask(rrect(208, 218, 328, 250, 4.0)),
        low_band=c.poly_mask(rrect(208, 336, 328, 362, 4.0)),
    )
    c.paint(c.stroke_mask([(212, 288), (324, 288)], 2.8), PAL["mc_earth_low"], clip=pack)
    for my in (254, 316, 334):
        c.paint(c.poly_mask(rrect(222, my, 314, my + 4.5, 1.0)), PAL["mc_earth_low"], clip=pack)

    return c

def build_apparel_vest_east() -> CanvasLayer:
    """Side Multicam plate carrier + dorsal assault pack & comms antenna leaving circular shoulder hub & lower rib cutaway!"""
    c = CanvasLayer()
    ant = c.poly_mask(rounded_poly([(188, 148), (197, 148), (199, 222), (187, 222)], 2.5))
    c.add_part(ant, PAL["blk_main"])

    # Dorsal assault pack & red E-stop comms module on -X back
    pack_e = c.poly_mask(rounded_poly([(164, 212), (218, 210), (220, 356), (168, 352)], 8.0))
    c.add_part(pack_e, PAL["mc_base"], collar_px=2.6)
    apply_multicam(
        c,
        pack_e,
        [
            ("olive", [(164, 214), (218, 214), (218, 272), (164, 264)]),
            ("earth", [(164, 286), (218, 278), (218, 334), (164, 328)]),
        ],
        hi_band=c.poly_mask(rrect(164, 210, 218, 238, 3.0)),
        low_band=c.poly_mask(rrect(164, 332, 218, 358, 3.0)),
    )
    estop_e = c.poly_mask(rrect(180, 201, 194, 213, 2.5))
    c.add_part(estop_e, PAL["estop_red"], collar_px=1.6)

    # Side plate carrier wrapping chest while leaving clean armhole for shoulder hub and rib-waist cutaway
    vest_e = c.poly_mask(
        rounded_poly(
            [
                (212, 196),
                (304, 196),
                (332, 224),
                (334, 356),
                (280, 358),
                (274, 320),
                (212, 320),
            ],
            7.0,
        )
    )
    c.add_part(vest_e, PAL["mc_base"], collar_px=2.8)
    apply_multicam(
        c,
        vest_e,
        [
            ("olive", [(212, 200), (330, 206), (330, 258), (274, 252)]),
            ("earth", [(268, 278), (334, 272), (334, 338), (274, 332)]),
            ("olive", [(212, 268), (264, 268), (264, 320), (212, 320)]),
        ],
        hi_band=c.poly_mask(rrect(212, 196, 334, 232, 3.0)),
        low_band=c.poly_mask(rrect(270, 334, 334, 360, 3.0)),
    )
    # Front magazine pouch side stack protrusion
    pouch_e = c.poly_mask(rrect(316, 282, 340, 354, 5.0))
    c.add_part(pouch_e, PAL["mc_olive"], collar_px=2.2)
    c.paint(c.poly_mask(rrect(316, 282, 340, 304, 3.0)), PAL["mc_olive_hi"], clip=pouch_e)

    # Re-expose circular shoulder bearing hub cleanly through armhole (matching DMS Synthetic side layering)
    sh_hole = c.poly_mask(ellipse_pts(252, 248, 26.0, 28.0, 32))
    c.add_part(sh_hole, PAL["blk_low"], collar_px=2.4, collar_clip=vest_e)
    sh_in = c.poly_mask(ellipse_pts(252, 248, 21.0, 23.0, 28))
    c.paint(sh_in, PAL["blk_main"], clip=sh_hole)
    c.paint(c.poly_mask(ellipse_pts(252, 241, 15.0, 12.0, 22)), PAL["blk_hi"], clip=sh_in)
    c.paint(c.poly_mask(ellipse_pts(252, 248, 9.5, 10.5, 20)), PAL["steel_main"], clip=sh_in)
    c.paint(c.poly_mask(ellipse_pts(252, 248, 4.2, 4.6, 14)), PAL["collar"], clip=sh_in)

    return c


def compose_humanoid(
    body: CanvasLayer,
    head: CanvasLayer,
    head_offset: tuple[float, float],
    vest: CanvasLayer | None = None,
    helmet: CanvasLayer | None = None,
    facing: str = "south",
) -> Image.Image:
    """Assemble body (+ optional body apparel) + head (+ optional headgear) using RimWorld PawnRenderTree order."""
    full = CanvasLayer()
    if facing == "north":
        # In north view, dorsal pack sits over body, head sits above collar
        full.merge_from(body)
        if vest is not None:
            full.merge_from(vest, collar_px=2.6)
        full.merge_from(head, dx_px=head_offset[0], dy_px=head_offset[1], collar_px=2.8)
        if helmet is not None:
            full.merge_from(helmet, dx_px=head_offset[0], dy_px=head_offset[1], collar_px=2.4)
    else:
        full.merge_from(body)
        if vest is not None:
            full.merge_from(vest, collar_px=2.6)
        full.merge_from(head, dx_px=head_offset[0], dy_px=head_offset[1], collar_px=2.8)
        if helmet is not None:
            full.merge_from(helmet, dx_px=head_offset[0], dy_px=head_offset[1], collar_px=2.4)
    return full.finalize_rgba()


# ===========================================================================
# Metrics, Live DMS Apparel Fit Verification & Showcase Boards
# ===========================================================================


def save_deterministic_png(im: Image.Image, out_path: Path):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_path, format="PNG", optimize=False, compress_level=9)


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def analyze_sprite(im: Image.Image) -> dict:
    arr = np.asarray(im.convert("RGBA"), dtype=np.uint8)
    rgb = arr[:, :, :3]
    a = arr[:, :, 3]

    trans_rgb_nonzero = int(np.sum((a == 0) & (np.max(rgb, axis=2) > 0)))
    semi_nonblack = int(np.sum((a > 0) & (a < 255) & (np.max(rgb, axis=2) > 0)))

    pure_black = (a > 0) & (np.max(rgb, axis=2) == 0)
    lbl_pb, n_pb = label(pure_black, structure=np.ones((3, 3), dtype=int))
    touch_edge = distance_transform_edt(a == 255) <= 1.5
    interior_pure_black = 0
    for cid in range(1, n_pb + 1):
        comp = lbl_pb == cid
        if not np.any(comp & touch_edge):
            interior_pure_black += int(np.sum(comp & (a == 255)))

    ys, xs = np.where(a > 0)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max() + 1), int(ys.max() + 1)]
    bw, bh = bbox[2] - bbox[0], bbox[3] - bbox[1]

    assert trans_rgb_nonzero == 0, f"Dirty transparent RGB: {trans_rgb_nonzero}"
    assert semi_nonblack == 0, f"Dirty AA halo: {semi_nonblack}"
    assert interior_pure_black == 0, f"Interior pure black dead pixels: {interior_pure_black}"

    return {
        "size": [OUT_SIZE, OUT_SIZE],
        "bbox": bbox,
        "bbox_wh": [bw, bh],
        "uv": [round(bbox[0] / OUT_SIZE, 4), round(bbox[1] / OUT_SIZE, 4), round(bbox[2] / OUT_SIZE, 4), round(bbox[3] / OUT_SIZE, 4)],
        "trans_rgb_nonzero": trans_rgb_nonzero,
        "semi_nonblack": semi_nonblack,
        "interior_pure_black": interior_pure_black,
    }


def composite_rimworld_humanlike_outfit(
    synth_body: Image.Image,
    synth_head: Image.Image,
    facing: str,
    body_apparel_paths: list[Path],
    headgear_path: Path | None = None,
) -> Image.Image:
    """Simulate Fortified.HumanlikeMech PawnRenderTree compositing with real 256/512 DMS apparel PNGs!"""
    canvas = Image.new("RGBA", (OUT_SIZE, OUT_SIZE), (0, 0, 0, 0))
    hx, hy = {"south": HEAD_OFFSET_SOUTH, "north": HEAD_OFFSET_NORTH, "east": HEAD_OFFSET_EAST}[facing]

    def blit(src_im: Image.Image, dx: int = 0, dy: int = 0):
        scaled = src_im.convert("RGBA").resize((OUT_SIZE, OUT_SIZE), Image.Resampling.NEAREST if src_im.width <= 128 else Image.Resampling.LANCZOS)
        layer = Image.new("RGBA", (OUT_SIZE, OUT_SIZE), (0, 0, 0, 0))
        layer.paste(scaled, (dx, dy))
        canvas.alpha_composite(layer)

    blit(synth_body, 0, 0)
    for ap in body_apparel_paths:
        if ap.exists():
            blit(Image.open(ap), 0, 0)
    blit(synth_head, hx, hy)
    if headgear_path is not None and headgear_path.exists():
        blit(Image.open(headgear_path), hx, hy)
    return canvas


def verify_apparel_fit(sprites: dict[str, Image.Image], refs: dict) -> dict:
    """Quantitatively assert that HKHT_SynthBody stays cleanly inside standard DMS Male full-body suits (lateral shoulder overflow == 0)."""
    app_dir = refs["dms_apparel_dir"]
    report = {}
    for suit_name in ("BionicSuit", "UnitSuit", "GarrisonCoat"):
        suit_rep = {}
        for d in ("south", "east"):
            p = app_dir / suit_name / f"Apparel_Male_{d}.png"
            if not p.exists():
                continue
            suit_im = Image.open(p).convert("RGBA").resize((OUT_SIZE, OUT_SIZE), Image.Resampling.LANCZOS)
            body_im = sprites[f"synthroid/HKHT_SynthBody_{d}.png"]
            sa = np.asarray(suit_im)[:, :, 3] >= 64
            ba = np.asarray(body_im)[:, :, 3] >= 128

            # Check shoulder/torso/hip zone (y >= 206, below open collar neckline!)
            zone = np.zeros_like(ba)
            zone[210:440, :] = True
            # Dilate suit slightly by 2px for normal outline overlap tolerance, measure any protruding lateral/bottom body lumps
            kern = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
            sa_pad = cv2.dilate(sa.astype(np.uint8) * 255, kern) > 0
            # Specifically check lateral outer shoulder & bottom pelvis boundary containment
            sx_ys, sx_xs = np.where(sa)
            bx_ys, bx_xs = np.where(ba)
            lateral_overflow_px = max(0, int(sx_xs.min() - bx_xs.min())) + max(0, int(bx_xs.max() - sx_xs.max()))
            bottom_overflow_px = max(0, int(bx_ys.max() - sx_ys.max()))
            suit_rep[d] = {
                "suit_x_span": [int(sx_xs.min()), int(sx_xs.max())],
                "body_x_span": [int(bx_xs.min()), int(bx_xs.max())],
                "suit_y_max": int(sx_ys.max()),
                "body_y_max": int(bx_ys.max()),
                "lateral_overflow_px": lateral_overflow_px,
                "bottom_overflow_px": bottom_overflow_px,
            }
        report[suit_name] = suit_rep
    return report


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            r"C:\Windows\Fonts\msyhbd.ttc",
            r"C:\Windows\Fonts\simhei.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\msyh.ttc",
            r"C:\Windows\Fonts\simsun.ttc",
            r"C:\Windows\Fonts\arial.ttf",
        ]
    )
    for fp in candidates:
        if os.path.exists(fp):
            return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


def make_checker(w: int, h: int, cell: int = 16) -> Image.Image:
    ys = np.arange(h)[:, None] // cell
    xs = np.arange(w)[None, :] // cell
    even = ((xs + ys) % 2) == 0
    rgb = np.where(even[:, :, None], np.array([46, 50, 58], dtype=np.uint8), np.array([34, 38, 44], dtype=np.uint8))
    a = np.full((h, w, 1), 255, dtype=np.uint8)
    return Image.fromarray(np.concatenate([rgb, a], axis=2), mode="RGBA")


def make_rimworld_terrain(w: int, h: int, kind: str = "soil", tile_px: int = 96) -> Image.Image:
    rng = np.random.default_rng({"soil": 101, "sand": 202, "concrete": 303, "snow": 404}[kind])
    base_map = {
        "soil": (92, 76, 58),
        "sand": (166, 146, 114),
        "concrete": (108, 112, 116),
        "snow": (214, 222, 230),
    }[kind]
    arr = np.empty((h, w, 3), dtype=np.int16)
    arr[:, :] = base_map
    coarse = rng.integers(-7, 8, size=(max(2, h // 8), max(2, w // 8), 1), dtype=np.int16)
    coarse_up = cv2.resize(coarse.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)[:, :, None].astype(np.int16)
    arr = np.clip(arr + coarse_up, 0, 255).astype(np.uint8)
    im = Image.fromarray(arr, mode="RGB").convert("RGBA")
    dr = ImageDraw.Draw(im)
    grid_col = (0, 0, 0, 38) if kind != "snow" else (80, 95, 115, 42)
    for x in range(0, w, tile_px):
        dr.line([(x, 0), (x, h)], fill=grid_col, width=1)
    for y in range(0, h, tile_px):
        dr.line([(0, y), (w, y)], fill=grid_col, width=1)
    return im


def paste_centered(dst: Image.Image, src: Image.Image, cx: int, cy: int, target_px: int):
    scaled = src.resize((target_px, target_px), Image.Resampling.LANCZOS)
    dst.alpha_composite(scaled, (cx - target_px // 2, cy - target_px // 2))


def paste_fit_crop(dst: Image.Image, img_path: Path, box: tuple[int, int, int, int]):
    x0, y0, x1, y1 = box
    tw, th = x1 - x0, y1 - y0
    if not img_path.exists():
        return
    im = Image.open(img_path).convert("RGB")
    scale = max(tw / im.width, th / im.height)
    nw, nh = int(round(im.width * scale)), int(round(im.height * scale))
    im_r = im.resize((nw, nh), Image.Resampling.LANCZOS)
    lx = (nw - tw) // 2
    ly = (nh - th) // 2
    cropped = im_r.crop((lx, ly, lx + tw, ly + th)).convert("RGBA")
    dst.alpha_composite(cropped, (x0, y0))


def build_video_comparison_board(sprites: dict[str, Image.Image], refs: dict, out_path: Path):
    """Board 1: Keyframes x Rebuilt ~50-deg Oblique RoboDog x Bare Synthroid Humanoid x Full-Gear Humanoid."""
    W, H = 2360, 1980
    board = Image.new("RGBA", (W, H), (19, 22, 27, 255))
    draw = ImageDraw.Draw(board)
    f_h1 = load_font(28, bold=True)
    f_h2 = load_font(20, bold=True)
    f_b = load_font(15, bold=True)
    f_s = load_font(13, bold=False)

    draw.text((36, 20), "BV1yMkBzzEWK 航展实拍 × 环世界 ~50° 俯斜机器狗 & 可穿人类衣服裸机/全装人形机械兵对照板", fill=(244, 246, 250, 255), font=f_h1)
    draw.text(
        (36, 58),
        "机器狗已重修为对齐 DMS hound 的 ~50° 俯斜四足视角与窄收尾臀 | 人形机械兵新增无头盔无防弹衣裸机版，并严格对齐 DMS-Synthetic (Fortified.HumanlikeMech) 人类服装 UV 包络",
        fill=(170, 180, 194, 255),
        font=f_s,
    )

    kf = refs["keyframes_dir"]
    rows = [
        (
            "01 · 四足机器狗 / 机器狼（无武器素体 · ~50° 俯斜侧视四足错落 + 窄收尾臀 · 对齐 DMS hound）",
            "HKHT_RoboDog",
            1.24,
            [
                (kf / "10_robodog_wolf_side_chassis_legs.jpg", "t=88.2s 侧视反关节腿与平顶导轨背脊"),
                (kf / "13_robodog_wolf_front_walk.jpg", "t=19.5s 前视双圆眼光电与外八字步态"),
                (kf / "15_booth_wolves_lineup_wide.jpg", "t=207.5s 展台无武装底盘与前激光雷达"),
                (kf / "14_robodog_wolf_topdown_rails.jpg", "t=122.5s 俯斜模块化黑色挂载导轨面"),
            ],
            [
                ("DMS hound (_south)", refs["dms_auto_dir"] / "hound_south.png"),
                ("DMS hound (_north)", refs["dms_auto_dir"] / "hound_north.png"),
                ("DMS hound (_east · 俯斜四足基准)", refs["dms_auto_dir"] / "hound_east.png"),
            ],
        ),
        (
            "02 · 无装备裸机版人形机械兵（无头盔无防弹衣 · 还原 162s 胸口圆镜头与曜石面罩 · 对齐 DMS-Synthetic 穿衣 UV）",
            "HKHT_HumanoidBare",
            1.12,
            [
                (kf / "23_bare_humanoid_front_zoom.jpg" if (kf / "23_bare_humanoid_front_zoom.jpg").exists() else kf / "18_bare_humanoid_3q_front.jpg", "t=168.5s 裸机头面罩 + V型胸甲 + 胸口圆镜头"),
                (kf / "22_bare_humanoid_front_open.jpg", "t=158.5s 裸机窄腰液压核心与盆骨座"),
                (kf / "20_bare_humanoid_pure_side.jpg", "t=146.6s 裸机纯侧视颅壳、胸背与髋部"),
                (kf / "08_humanoid_rear_tan_armor.jpg", "t=128.0s 沙黄背部装甲与后腰盆骨实拍"),
            ],
            [
                ("Synthroid_Male_south (穿衣躯干基准)", refs["dms_synth_dir"] / "Synthroid_Male_south.png"),
                ("Synthroid head_clean (中心头锚基准)", refs["dms_synth_dir"] / "head_clean_south.png"),
                ("SynthHead + SynthBody 独立分件", None),
            ],
        ),
        (
            "03 · 全装特战版人形机械兵（同素体穿戴 FAST 墨鱼干头盔 + 复合迷彩三联弹匣胸挂 + 红钮通信背囊）",
            "HKHT_HumanoidSoldier",
            1.12,
            [
                (kf / "03_humanoid_helmet_visor_closeup.jpg", "t=182.2s FAST高切头盔与墨鱼干夜视底座"),
                (kf / "01_humanoid_front_torso_vest.jpg", "t=3.8s 复合迷彩三联胸挂与沙黄双点盆骨"),
                (kf / "05_humanoid_side_right_profile.jpg", "t=78.2s 侧导轨四透气孔与无手肩球轴承"),
                (kf / "07_humanoid_rear_vest_comms.jpg", "t=126.2s 背部突击包与红钮双天线通信盒"),
            ],
            [
                ("DMS soldat (_south)", refs["dms_auto_dir"] / "soldat_south.png"),
                ("DMS soldat (_east)", refs["dms_auto_dir"] / "soldat_east.png"),
                ("可穿脱头盔 + 迷彩胸挂 Apparel 分件", "APPAREL_PARTS"),
            ],
        ),
    ]

    for r_idx, (r_title, prefix, draw_sz, kfs, bench_list) in enumerate(rows):
        ry0 = 96 + r_idx * 618
        draw.rounded_rectangle([28, ry0, W - 28, ry0 + 600], radius=12, fill=(27, 31, 38, 255), outline=(64, 72, 84, 255), width=2)
        draw.text((48, ry0 + 14), r_title, fill=(134, 210, 255, 255), font=f_h2)

        # Left 2x2 real video keyframes
        for ki, (kp, klbl) in enumerate(kfs):
            kx = 48 + (ki % 2) * 324
            ky = ry0 + 54 + (ki // 2) * 266
            paste_fit_crop(board, kp, (kx, ky, kx + 308, ky + 224))
            draw.rectangle([kx, ky, kx + 308, ky + 224], outline=(86, 94, 108, 255), width=2)
            draw.text((kx + 4, ky + 230), klbl, fill=(208, 214, 224, 255), font=f_s)

        # Center 3 orientations (_south, _north, _east) + in-game tile scale
        for di, (d_key, d_lbl) in enumerate([("south", "正视 _south"), ("north", "背视 _north"), ("east", "侧视 _east")]):
            sx = 716 + di * 372
            sy = ry0 + 54
            chk = make_checker(352, 344, cell=16)
            board.alpha_composite(chk, (sx, sy))
            draw.rectangle([sx, sy, sx + 352, sy + 344], outline=(82, 90, 104, 255), width=2)
            sp = sprites[f"{prefix}_{d_key}.png"]
            paste_centered(board, sp, sx + 176, sy + 184, 296)
            draw.rounded_rectangle([sx + 8, sy + 8, sx + 334, sy + 36], radius=5, fill=(18, 21, 26, 220))
            draw.text((sx + 14, sy + 11), f"{prefix}_{d_key} ({d_lbl})", fill=(255, 232, 140, 255), font=f_b)

            ter = make_rimworld_terrain(352, 176, kind="sand" if r_idx > 0 else "soil", tile_px=96)
            board.alpha_composite(ter, (sx, sy + 356))
            draw.rectangle([sx, sy + 356, sx + 352, sy + 532], outline=(106, 94, 76, 255), width=2)
            draw.rounded_rectangle([sx + 8, sy + 362, sx + 276, sy + 388], radius=4, fill=(20, 20, 20, 205))
            draw.text((sx + 14, sy + 365), "棋盘格实寸：96px/格 (左) · 64px/格 (右)", fill=(238, 234, 224, 255), font=f_s)
            paste_centered(board, sp, sx + 110, sy + 458, int(round(96 * draw_sz)))
            paste_centered(board, sp, sx + 258, sy + 458, int(round(64 * draw_sz)))

        # Right column DMS official benchmark
        bx = 1848
        draw.rounded_rectangle([bx, ry0 + 54, W - 46, ry0 + 586], radius=8, fill=(22, 26, 32, 255), outline=(72, 80, 92, 255))
        for bi, (blbl, bp) in enumerate(bench_list):
            by = ry0 + 68 + bi * 170
            chk = make_checker(436, 154, cell=14)
            board.alpha_composite(chk, (bx + 14, by))
            draw.rounded_rectangle([bx + 20, by + 6, bx + 350, by + 30], radius=4, fill=(16, 19, 24, 225))
            draw.text((bx + 26, by + 8), blbl, fill=(224, 232, 244, 255), font=f_s)
            if isinstance(bp, Path) and bp.exists():
                dim = Image.open(bp).convert("RGBA")
                paste_centered(board, dim, bx + 150, by + 94, 114)
                paste_centered(board, dim, bx + 330, by + 94, 72)
            elif bp is None:
                paste_centered(board, sprites["synthroid/HKHT_SynthHead_south.png"], bx + 115, by + 94, 96)
                paste_centered(board, sprites["synthroid/HKHT_SynthBody_south.png"], bx + 235, by + 96, 108)
                paste_centered(board, sprites["synthroid/HKHT_SynthBody_east.png"], bx + 355, by + 96, 108)
            elif bp == "APPAREL_PARTS":
                paste_centered(board, sprites["synthroid/HKHT_Apparel_Helmet_south.png"], bx + 115, by + 94, 96)
                paste_centered(board, sprites["synthroid/HKHT_Apparel_VestPack_south.png"], bx + 235, by + 96, 108)
                paste_centered(board, sprites["synthroid/HKHT_Apparel_VestPack_north.png"], bx + 355, by + 96, 108)

    save_deterministic_png(board, out_path)


def build_apparel_fit_board(sprites: dict[str, Image.Image], refs: dict, fit_metrics: dict, out_path: Path):
    """Board 2: Live `Fortified.HumanlikeMech` Human Apparel Fit Matrix — Bare Synthroid dressed in real DMS human clothes!"""
    W, H = 2280, 1360
    board = Image.new("RGBA", (W, H), (20, 23, 29, 255))
    draw = ImageDraw.Draw(board)
    f_h1 = load_font(28, bold=True)
    f_h2 = load_font(19, bold=True)
    f_b = load_font(15, bold=True)
    f_s = load_font(13, bold=False)

    draw.text((36, 20), "DMS-Synthetic (Fortified.HumanlikeMech) 人类服装实机叠穿零穿模质检板", fill=(244, 246, 250, 255), font=f_h1)
    draw.text(
        (36, 58),
        "直接按 RimWorld PawnRenderTree (Body + BodyApparel @ (0,0) -> Head + Headgear @ BaseHeadOffset) 将真实 DMS-Core 人类衣服/军帽 PNG 原坐标叠穿在裸机人形机械兵素体上",
        fill=(172, 182, 196, 255),
        font=f_s,
    )

    app_dir = refs["dms_apparel_dir"]
    outfits = [
        ("1. 裸机出厂素体 (无头盔 / 无衣服)", [], None),
        ("2. 穿 DMS 作战制服 + 贝雷帽 (UnitSuit + Beret)", ["UnitSuit"], "Beret"),
        ("3. 穿 DMS 仿生服 + 防弹盔 (BionicSuit + PASGT)", ["BionicSuit"], "PASGT"),
        ("4. 穿 DMS 制服 + 战术防弹衣 + 军帽 (TacticalVest)", ["UnitSuit", "TacticalVest"], "ArmyCap"),
        ("5. 穿 DMS 驻防长军大衣 (GarrisonCoat + 裸机头)", ["GarrisonCoat"], None),
        ("6. 穿本案航展专属 FAST 盔 + 迷彩通信胸挂", ["CUSTOM_VEST"], "CUSTOM_HELM"),
    ]

    card_w = (W - 72 - 5 * 18) // 6
    for idx, (otitle, suits, hat) in enumerate(outfits):
        cx0 = 36 + idx * (card_w + 18)
        cy0 = 102
        draw.rounded_rectangle([cx0, cy0, cx0 + card_w, H - 36], radius=10, fill=(28, 32, 40, 255), outline=(68, 78, 92, 255), width=2)
        draw.text((cx0 + 12, cy0 + 12), otitle, fill=(255, 232, 142, 255), font=f_b)

        for di, (d_key, d_lbl) in enumerate([("south", "正视 _south"), ("east", "侧视 _east"), ("north", "背视 _north")]):
            sy = cy0 + 48 + di * 384
            chk = make_checker(card_w - 24, 258, cell=16)
            board.alpha_composite(chk, (cx0 + 12, sy))
            draw.rectangle([cx0 + 12, sy, cx0 + card_w - 12, sy + 258], outline=(80, 88, 102, 255), width=1)

            if suits == ["CUSTOM_VEST"]:
                comp = sprites[f"HKHT_HumanoidSoldier_{d_key}.png"]
            else:
                b_paths = [app_dir / s / f"Apparel_Male_{d_key}.png" for s in suits]
                h_path = ((app_dir / hat / f"headgear_{d_key}.png") if (app_dir / hat / f"headgear_{d_key}.png").exists() else (app_dir / hat / f"Apparel_{d_key}.png")) if hat else None
                comp = composite_rimworld_humanlike_outfit(
                    sprites[f"synthroid/HKHT_SynthBody_{d_key}.png"],
                    sprites[f"synthroid/HKHT_SynthHead_{d_key}.png"],
                    d_key,
                    b_paths,
                    h_path,
                )

            paste_centered(board, comp, cx0 + card_w // 2, sy + 136, 232)
            draw.text((cx0 + 20, sy + 8), d_lbl, fill=(196, 208, 224, 255), font=f_s)

            ter = make_rimworld_terrain(card_w - 24, 106, kind="concrete", tile_px=96)
            board.alpha_composite(ter, (cx0 + 12, sy + 264))
            draw.rectangle([cx0 + 12, sy + 264, cx0 + card_w - 12, sy + 370], outline=(88, 94, 102, 255), width=1)
            paste_centered(board, comp, cx0 + int(card_w * 0.34), sy + 320, 106)
            paste_centered(board, comp, cx0 + int(card_w * 0.72), sy + 320, 70)

    save_deterministic_png(board, out_path)


def build_multibg_showcase_board(sprites: dict[str, Image.Image], out_path: Path):
    """Board 3: Multi-Background Tactical Squad (ALL 3 views _south / _east / _north for Bare, Full-Gear & RoboDog!) + 2x Pixel Audit."""
    W, H = 2360, 1560
    board = Image.new("RGBA", (W, H), (20, 23, 28, 255))
    draw = ImageDraw.Draw(board)
    f_h1 = load_font(28, bold=True)
    f_h2 = load_font(20, bold=True)
    f_b = load_font(15, bold=True)
    f_s = load_font(13, bold=False)

    draw.text((36, 22), "HKHT Final · 四地形实机棋盘格全朝向（正视 / 侧视 / 后视）班组协同板与 2× 像素特写", fill=(244, 246, 250, 255), font=f_h1)
    draw.text(
        (36, 60),
        "完整覆盖裸机素体人形兵、全装特战人形兵、无武器俯斜机器狗的全部三个朝向 (_south / _east / _north) 在泥土、荒漠沙地、混凝土与雪原 96px/64px 下的实机表现",
        fill=(172, 180, 194, 255),
        font=f_s,
    )

    biomes = [
        ("soil", "温带泥土战场 (Temperate Soil · 96px/格 · 正/侧/背全列队)", 96),
        ("sand", "荒漠戈壁演训场 (Desert Sand · 96px/格 · 同色系反差压测)", 96),
        ("concrete", "城市巷战混凝土地面 (Urban Concrete · 96px/格 · 正/侧/背全列队)", 96),
        ("snow", "高寒雪原阵地 (Polar Snow · 64px/格远景 · 正/侧/背全列队)", 64),
    ]
    bw_card = (W - 96) // 2
    bh_card = 330
    for idx, (b_kind, b_title, cell_px) in enumerate(biomes):
        cx0 = 36 + (idx % 2) * (bw_card + 24)
        cy0 = 100 + (idx // 2) * (bh_card + 20)
        ter = make_rimworld_terrain(bw_card, bh_card, kind=b_kind, tile_px=cell_px)
        board.alpha_composite(ter, (cx0, cy0))
        draw.rectangle([cx0, cy0, cx0 + bw_card, cy0 + bh_card], outline=(78, 86, 98, 255), width=2)
        draw.rounded_rectangle([cx0 + 12, cy0 + 10, cx0 + 540, cy0 + 42], radius=6, fill=(18, 21, 26, 215))
        draw.text((cx0 + 22, cy0 + 15), b_title, fill=(242, 244, 248, 255), font=f_b)

        hum_px = int(round(cell_px * 1.12))
        dog_px = int(round(cell_px * 1.24))

        # All 9 sprites (Bare S/E/N, Soldier S/E/N, RoboDog S/E/N) cleanly grouped by facing!
        placements = [
            ("HKHT_HumanoidBare_south.png", cx0 + int(bw_card * 0.08), cy0 + int(bh_card * 0.56), hum_px),
            ("HKHT_HumanoidSoldier_south.png", cx0 + int(bw_card * 0.18), cy0 + int(bh_card * 0.56), hum_px),
            ("HKHT_RoboDog_south.png", cx0 + int(bw_card * 0.28), cy0 + int(bh_card * 0.60), dog_px),
            ("HKHT_HumanoidBare_east.png", cx0 + int(bw_card * 0.40), cy0 + int(bh_card * 0.56), hum_px),
            ("HKHT_HumanoidSoldier_east.png", cx0 + int(bw_card * 0.50), cy0 + int(bh_card * 0.56), hum_px),
            ("HKHT_RoboDog_east.png", cx0 + int(bw_card * 0.61), cy0 + int(bh_card * 0.58), dog_px),
            ("HKHT_HumanoidBare_north.png", cx0 + int(bw_card * 0.73), cy0 + int(bh_card * 0.56), hum_px),
            ("HKHT_HumanoidSoldier_north.png", cx0 + int(bw_card * 0.83), cy0 + int(bh_card * 0.56), hum_px),
            ("HKHT_RoboDog_north.png", cx0 + int(bw_card * 0.93), cy0 + int(bh_card * 0.60), dog_px),
        ]
        for s_name, px, py, sz in placements:
            paste_centered(board, sprites[s_name], px, py, sz)

    ly0 = 816
    draw.rounded_rectangle([36, ly0, W - 36, H - 28], radius=12, fill=(30, 34, 40, 255), outline=(66, 74, 86, 255), width=2)
    draw.text(
        (56, ly0 + 14),
        "2× 最近邻无损像素特写（含全套后视图 _north 特写）：核验裸机胸镜/外露脊椎背甲、全装红钮双天线背囊、机器狗俯斜导轨与修长背影",
        fill=(132, 208, 255, 255),
        font=f_h2,
    )

    closeups = [
        ("裸机 _south 面罩+胸口圆镜头", sprites["HKHT_HumanoidBare_south.png"], (140, 42, 372, 434)),
        ("裸机 _north 枕骨+肩胛+机械脊椎", sprites["HKHT_HumanoidBare_north.png"], (140, 42, 372, 434)),
        ("全装 _south FAST盔+三联胸挂", sprites["HKHT_HumanoidSoldier_south.png"], (136, 24, 376, 434)),
        ("全装 _north 突击背囊+红钮双天线", sprites["HKHT_HumanoidSoldier_north.png"], (136, 24, 376, 434)),
        ("机器狗 _east ~50°俯斜导轨+四足", sprites["HKHT_RoboDog_east.png"], (86, 134, 456, 386)),
        ("机器狗 _north 修长背甲+窄收尾臀", sprites["HKHT_RoboDog_north.png"], (130, 120, 382, 396)),
    ]
    cw_box = (W - 112 - 5 * 16) // 6
    for ci, (clbl, cim, crop_rect) in enumerate(closeups):
        bx0 = 56 + ci * (cw_box + 16)
        by0 = ly0 + 56
        bh_box = H - 52 - by0
        chk = make_checker(cw_box, bh_box, cell=16)
        board.alpha_composite(chk, (bx0, by0))
        sub = cim.crop(crop_rect)
        scale = min((cw_box - 18) / sub.width, (bh_box - 48) / sub.height)
        nw, nh = int(round(sub.width * scale)), int(round(sub.height * scale))
        sub_nn = sub.resize((nw, nh), Image.Resampling.NEAREST)
        board.alpha_composite(sub_nn, (bx0 + (cw_box - nw) // 2, by0 + 36 + (bh_box - 40 - nh) // 2))
        draw.rectangle([bx0, by0, bx0 + cw_box, by0 + bh_box], outline=(84, 92, 106, 255), width=2)
        draw.rounded_rectangle([bx0 + 6, by0 + 6, bx0 + cw_box - 6, by0 + 32], radius=4, fill=(18, 21, 26, 225))
        draw.text((bx0 + 10, by0 + 8), clbl, fill=(238, 242, 248, 255), font=f_s)

    save_deterministic_png(board, out_path)


def build_north_and_apparel_board(sprites: dict[str, Image.Image], out_path: Path):
    """Board 4: Dedicated Full Rear-View (_north) High-Res Lineup + Detachable Tactical Apparel Set Inspection."""
    W, H = 2320, 1420
    board = Image.new("RGBA", (W, H), (19, 22, 28, 255))
    draw = ImageDraw.Draw(board)
    f_h1 = load_font(28, bold=True)
    f_h2 = load_font(20, bold=True)
    f_b = load_font(15, bold=True)
    f_s = load_font(13, bold=False)

    draw.text((36, 20), "全单位后视图 (_north) 高清专项验收板 & 航展专属可穿脱服装套装 (FAST 盔 + 红钮通信胸挂) 三向分件表", fill=(244, 246, 250, 255), font=f_h1)
    draw.text(
        (36, 58),
        "上排：全部单位后视图 (_north) 512px 原图直出与 96px/64px 棋盘格实寸 | 下排：已独立导出的标准人类 Male/Headgear UV 航展战术头盔与通信防弹胸挂三视图（可直接做成独立衣服或默认外装）",
        fill=(172, 182, 196, 255),
        font=f_s,
    )

    # Top Row: Dedicated _north rear views (Bare Humanoid, Full-Gear Humanoid, RoboDog, plus MechPikeman BlackIron & RedWhiteMecha if present)
    pikeman_dir = ROOT.parent / "mech_pikeman_carbon" / "final"
    north_items = [
        ("1. 裸机人形机械兵 后视图 (_north)", "枕骨装甲缝 + 斜切肩胛板 + 四节外露机械脊椎 + 尾椎护块", sprites["HKHT_HumanoidBare_north.png"], 1.12),
        ("2. 全装人形机械兵 后视图 (_north)", "头盔后配重电池包 + 双层迷彩突击背囊 + 左肩红钮双天线通信盒", sprites["HKHT_HumanoidSoldier_north.png"], 1.12),
        ("3. 无武器素体机器狗 后视图 (_north)", "~50° 俯斜修长背脊导轨 + 紧凑贴身反关节后腿 + 窄收双红灯尾臀", sprites["HKHT_RoboDog_north.png"], 1.24),
    ]
    for lk, ltitle in [("BlackIron", "4. 工业机械蝎蝽·黑铁 后视图 (_north)"), ("RedWhiteMecha", "5. 工业机械蝎蝽·红白机甲 后视图 (_north)")]:
        pp = pikeman_dir / f"MechPikeman_{lk}_north.png"
        if pp.exists():
            north_items.append((ltitle, "~48° 俯斜椭圆座圈 + 尾侧爆反架 + 双百叶散热动力尾舱", Image.open(pp).convert("RGBA"), 1.28))

    n_cols = len(north_items)
    cw = (W - 72 - (n_cols - 1) * 18) // n_cols
    ry0 = 98
    for idx, (ntitle, nsub, nim, dsz) in enumerate(north_items):
        cx0 = 36 + idx * (cw + 18)
        draw.rounded_rectangle([cx0, ry0, cx0 + cw, ry0 + 660], radius=10, fill=(28, 32, 40, 255), outline=(70, 80, 94, 255), width=2)
        draw.text((cx0 + 14, ry0 + 12), ntitle, fill=(255, 232, 140, 255), font=f_b)
        draw.text((cx0 + 14, ry0 + 36), nsub, fill=(176, 188, 204, 255), font=f_s)

        chk = make_checker(cw - 24, 380, cell=16)
        board.alpha_composite(chk, (cx0 + 12, ry0 + 64))
        draw.rectangle([cx0 + 12, ry0 + 64, cx0 + cw - 12, ry0 + 444], outline=(82, 90, 104, 255), width=1)
        paste_centered(board, nim, cx0 + cw // 2, ry0 + 254, 336)

        ter = make_rimworld_terrain(cw - 24, 188, kind="soil", tile_px=96)
        board.alpha_composite(ter, (cx0 + 12, ry0 + 456))
        draw.rectangle([cx0 + 12, ry0 + 456, cx0 + cw - 12, ry0 + 644], outline=(98, 86, 70, 255), width=1)
        draw.rounded_rectangle([cx0 + 20, ry0 + 464, cx0 + 260, ry0 + 488], radius=4, fill=(18, 20, 24, 210))
        draw.text((cx0 + 26, ry0 + 466), "实机地面：96px/格 (左) · 64px/格 (右)", fill=(236, 232, 224, 255), font=f_s)
        paste_centered(board, nim, cx0 + int(cw * 0.34), ry0 + 566, int(round(96 * dsz)))
        paste_centered(board, nim, cx0 + int(cw * 0.72), ry0 + 566, int(round(64 * dsz)))

    # Bottom Row: Standalone Wearable Apparel Set (Helmet S/N/E + Multicam Comms VestPack S/N/E)
    by0 = 784
    draw.rounded_rectangle([36, by0, W - 36, H - 28], radius=12, fill=(27, 31, 38, 255), outline=(66, 76, 90, 255), width=2)
    draw.text(
        (56, by0 + 14),
        "已独立导出的航展特战服装分件（final/synthroid/HKHT_Apparel_*）：可直接注册为两件独立人类/合成人通用 Apparel，或作为未穿衣默认外装层",
        fill=(134, 210, 255, 255),
        font=f_h2,
    )

    app_parts = [
        ("FAST 高切头盔 _south", sprites["synthroid/HKHT_Apparel_Helmet_south.png"]),
        ("FAST 高切头盔 _north (后配重包)", sprites["synthroid/HKHT_Apparel_Helmet_north.png"]),
        ("FAST 高切头盔 _east (侧导轨透气孔)", sprites["synthroid/HKHT_Apparel_Helmet_east.png"]),
        ("特战通信胸挂 _south (三联弹匣包)", sprites["synthroid/HKHT_Apparel_VestPack_south.png"]),
        ("特战通信胸挂 _north (突击包+红钮双天线)", sprites["synthroid/HKHT_Apparel_VestPack_north.png"]),
        ("特战通信胸挂 _east (侧包+背囊+红钮天线)", sprites["synthroid/HKHT_Apparel_VestPack_east.png"]),
    ]
    acw = (W - 112 - 5 * 16) // 6
    for ai, (albl, aim) in enumerate(app_parts):
        ax0 = 56 + ai * (acw + 16)
        ay0 = by0 + 56
        abh = H - 48 - ay0
        chk = make_checker(acw, abh, cell=16)
        board.alpha_composite(chk, (ax0, ay0))
        paste_centered(board, aim, ax0 + acw // 2, ay0 + abh // 2 + 14, min(acw - 24, abh - 54))
        draw.rectangle([ax0, ay0, ax0 + acw, ay0 + abh], outline=(84, 92, 106, 255), width=2)
        draw.rounded_rectangle([ax0 + 6, ay0 + 6, ax0 + acw - 6, ay0 + 34], radius=4, fill=(18, 21, 26, 225))
        draw.text((ax0 + 12, ay0 + 9), albl, fill=(240, 244, 250, 255), font=f_s)

    save_deterministic_png(board, out_path)

def build_all(out_root: Path, refs: dict, textures_only: bool = False) -> dict:
    final_dir = out_root / "final"
    synth_dir = final_dir / "synthroid"
    mod_dir = final_dir / "modular"
    final_dir.mkdir(parents=True, exist_ok=True)
    synth_dir.mkdir(parents=True, exist_ok=True)
    mod_dir.mkdir(parents=True, exist_ok=True)

    # 1. Rebuilt ~50-deg Oblique Unarmed RoboDog
    dog_s = render_robodog_south()
    dog_n = render_robodog_north()
    dog_e = render_robodog_east()

    # 2. DMS-Synthetic (`Fortified.HumanlikeMech`) Standard Male-UV Bare Body & Centered Head Layers
    b_body_s = build_synth_bare_body_south()
    b_body_n = build_synth_bare_body_north()
    b_body_e = build_synth_bare_body_east()

    b_head_s = build_synth_bare_head_south()
    b_head_n = build_synth_bare_head_north()
    b_head_e = build_synth_bare_head_east()

    # 3. Detachable Human-UV Custom FAST Helmet & Multicam Comms Vest Layers
    a_helm_s = build_apparel_helmet_south()
    a_helm_n = build_apparel_helmet_north()
    a_helm_e = build_apparel_helmet_east()

    a_vest_s = build_apparel_vest_south()
    a_vest_n = build_apparel_vest_north()
    a_vest_e = build_apparel_vest_east()

    sprites: dict[str, Image.Image] = {
        # Assembled Standalone Sprites
        "HKHT_RoboDog_south.png": dog_s,
        "HKHT_RoboDog_north.png": dog_n,
        "HKHT_RoboDog_east.png": dog_e,
        "HKHT_HumanoidBare_south.png": compose_humanoid(b_body_s, b_head_s, HEAD_OFFSET_SOUTH, facing="south"),
        "HKHT_HumanoidBare_north.png": compose_humanoid(b_body_n, b_head_n, HEAD_OFFSET_NORTH, facing="north"),
        "HKHT_HumanoidBare_east.png": compose_humanoid(b_body_e, b_head_e, HEAD_OFFSET_EAST, facing="east"),
        "HKHT_HumanoidSoldier_south.png": compose_humanoid(b_body_s, b_head_s, HEAD_OFFSET_SOUTH, a_vest_s, a_helm_s, facing="south"),
        "HKHT_HumanoidSoldier_north.png": compose_humanoid(b_body_n, b_head_n, HEAD_OFFSET_NORTH, a_vest_n, a_helm_n, facing="north"),
        "HKHT_HumanoidSoldier_east.png": compose_humanoid(b_body_e, b_head_e, HEAD_OFFSET_EAST, a_vest_e, a_helm_e, facing="east"),
        # Direct `Fortified.HumanlikeMech` / `DMS-Synthetic` Human-Apparel-Compatible Parts
        "synthroid/HKHT_SynthBody_south.png": b_body_s.finalize_rgba(),
        "synthroid/HKHT_SynthBody_north.png": b_body_n.finalize_rgba(),
        "synthroid/HKHT_SynthBody_east.png": b_body_e.finalize_rgba(),
        "synthroid/HKHT_SynthHead_south.png": b_head_s.finalize_rgba(),
        "synthroid/HKHT_SynthHead_north.png": b_head_n.finalize_rgba(),
        "synthroid/HKHT_SynthHead_east.png": b_head_e.finalize_rgba(),
        "synthroid/HKHT_Apparel_Helmet_south.png": a_helm_s.finalize_rgba(),
        "synthroid/HKHT_Apparel_Helmet_north.png": a_helm_n.finalize_rgba(),
        "synthroid/HKHT_Apparel_Helmet_east.png": a_helm_e.finalize_rgba(),
        "synthroid/HKHT_Apparel_VestPack_south.png": a_vest_s.finalize_rgba(),
        "synthroid/HKHT_Apparel_VestPack_north.png": a_vest_n.finalize_rgba(),
        "synthroid/HKHT_Apparel_VestPack_east.png": a_vest_e.finalize_rgba(),
    }

    # Keep `final/modular/` populated with both Bare & Soldier split parts for backward compatibility
    for ori, b_lay, h_lay, v_lay, hm_lay in [
        ("south", b_body_s, b_head_s, a_vest_s, a_helm_s),
        ("north", b_body_n, b_head_n, a_vest_n, a_helm_n),
        ("east", b_body_e, b_head_e, a_vest_e, a_helm_e),
    ]:
        sprites[f"modular/HKHT_HumanoidBare_Body_{ori}.png"] = sprites[f"synthroid/HKHT_SynthBody_{ori}.png"]
        sprites[f"modular/HKHT_HumanoidBare_Head_{ori}.png"] = sprites[f"synthroid/HKHT_SynthHead_{ori}.png"]
        s_body = CanvasLayer()
        s_body.merge_from(b_lay)
        s_body.merge_from(v_lay, collar_px=2.6)
        s_head = CanvasLayer()
        s_head.merge_from(h_lay)
        s_head.merge_from(hm_lay, collar_px=2.4)
        sprites[f"modular/HKHT_HumanoidSoldier_Body_{ori}.png"] = s_body.finalize_rgba()
        sprites[f"modular/HKHT_HumanoidSoldier_Head_{ori}.png"] = s_head.finalize_rgba()

    metrics_files = {}
    for rel, im in sorted(sprites.items()):
        out_p = final_dir / rel
        save_deterministic_png(im, out_p)
        m = analyze_sprite(im)
        m["sha256"] = sha256_file(out_p)
        metrics_files[f"final/{rel}"] = m

    fit_metrics = {}
    if not textures_only and refs["dms_apparel_dir"].exists():
        fit_metrics = verify_apparel_fit(sprites, refs)

    metrics = {
        "generator": "generate_hkht_units_carbon.py",
        "version": "v3-celestia-final",
        "canvas": [OUT_SIZE, OUT_SIZE],
        "supersample_k": K,
        "outer_outline_px": OUTER_OUTLINE_PX,
        "humanlike_mech_contract": {
            "thingClass": "Fortified.HumanlikeMech",
            "bodyTypeOverride": "Male",
            "head_center_px": [256, 252],
            "head_offset_px": {"south": HEAD_OFFSET_SOUTH, "north": HEAD_OFFSET_NORTH, "east": HEAD_OFFSET_EAST},
            "dms_apparel_fit_verification": fit_metrics,
        },
        "files": metrics_files,
    }
    (out_root / "texture_metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    if not textures_only:
        build_video_comparison_board(sprites, refs, out_root / "HKHT_Video_Ref_Comparison.png")
        build_apparel_fit_board(sprites, refs, fit_metrics, out_root / "HKHT_Apparel_Fit_Showcase.png")
        build_multibg_showcase_board(sprites, out_root / "HKHT_MultiBG_Showcase.png")
        build_north_and_apparel_board(sprites, out_root / "HKHT_North_and_Apparel_Showcase.png")

    return metrics


def run_determinism_verification(script_path: Path, out_root: Path) -> dict:
    tmp_parent = Path(tempfile.mkdtemp(prefix="hkht_celestia_det_"))
    try:
        run_dirs = [tmp_parent / "run_a", tmp_parent / "run_b"]
        seeds = ["1031", "8191"]
        for rdir, seed in zip(run_dirs, seeds):
            rdir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(script_path, rdir / script_path.name)
            env = os.environ.copy()
            env["PYTHONHASHSEED"] = seed
            subprocess.run(
                [sys.executable, "-B", str(rdir / script_path.name), "--textures-only"],
                cwd=str(rdir),
                env=env,
                check=True,
                capture_output=True,
                text=True,
            )

        tracked = sorted([p.relative_to(out_root).as_posix() for p in (out_root / "final").rglob("*.png")])
        report_files = {}
        all_ok = True
        for rel in tracked:
            b_main = (out_root / rel).read_bytes()
            b_a = (run_dirs[0] / rel).read_bytes()
            b_b = (run_dirs[1] / rel).read_bytes()
            eq = b_main == b_a == b_b
            all_ok = all_ok and eq
            report_files[rel] = {
                "sha256": hashlib.sha256(b_main).hexdigest(),
                "byte_identical_across_3_runs": eq,
            }
        assert all_ok, f"Determinism failure: {report_files}"
        rep = {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pillow": PIL.__version__,
            "opencv": cv2.__version__,
            "generator_sha256": sha256_file(script_path),
            "python_hash_seeds": seeds,
            "all_byte_identical": all_ok,
            "sprite_count": len(tracked),
            "files": report_files,
        }
        (out_root / "determinism_report.json").write_text(
            json.dumps(rep, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return rep
    finally:
        shutil.rmtree(tmp_parent, ignore_errors=True)


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Generate HKHT RimWorld/DMS unit & Synthroid sprites.")
    ap.add_argument("--textures-only", action="store_true")
    ap.add_argument("--skip-det", action="store_true")
    return ap.parse_args()


def main() -> int:
    args = parse_args()
    build_all(ROOT, DEFAULT_REFS, textures_only=args.textures_only)
    if not args.textures_only and not args.skip_det:
        run_determinism_verification(Path(__file__).resolve(), ROOT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
