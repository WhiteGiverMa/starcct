#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
StarCCT Multi-Weapon Mechanoid System — V2 Sprite Generator (Groups 1 & 2)
  Group 1: Tracked Humanoid Mechanoid V2 (`TrackedSentry_<Livery>_<south|north|east>.png`)
           - Preserves approved V1 silhouette & proportions (humanoid torso + slewing waist + twin crawler chassis)
           - Monolithic burly polyhedral sloped chest carapace (DMS_Mech_Molot volume, ZERO internal closed black outlines)
           - De-toyed cold polyhedral sensor head with deep ink-coated narrow optical slit & offset dual dark lenses
           - Zero fender/bumper colored toy lights; 70% clean 3-tier matte polyhedral planes + 30% staggered orthogonal
             gunmetal joint/tail interlocks, deep charcoal cavities (RGB 25-29), and ~0.78x tonal panel seams.
  Group 2: Universal Self-Contained Mech Weapons V2 (`MechWeapon_LeftHowitzer` & `MechWeapon_RightSMG`)
           - 100% standalone, self-contained 2D sprites (strict 90-deg orthogonal +X, zero cutouts/notches for other gear)
           - Aligned directly to generate_ztz100_cannon.py & generate_bullpup_amr_family.py matte gunmetal triads
             and rear orthogonal breech blockwork; zero white plastic tube rims, zero Lego closed black boxes.

Hard Invariants:
  - Output exclusively under C:/Users/A1337/AppData/Local/Temp/opencode/multiweapon_v2_carbon/
  - Zero modifications to G:/dev/starcct
  - Deterministic SSAA vector rendering
  - All RGBA PNGs enforce transparent_rgb_nonzero == 0 and semitransparent_nonblack == 0
"""

from __future__ import annotations

import gc
import hashlib
import json
import math
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import distance_transform_edt, label

cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)

OUT_ROOT = Path(r"C:\Users\A1337\AppData\Local\Temp\opencode\multiweapon_v2_carbon")
V1_ROOT = Path(r"C:\Users\A1337\AppData\Local\Temp\opencode\multiweapon_art_carbon")

MECH_DIR = OUT_ROOT / "sprites" / "tracked_sentry"
WEAP_DIR = OUT_ROOT / "sprites" / "mech_weapons"
WEAP_1024_DIR = OUT_ROOT / "sprites" / "mech_weapons_1024"
COMP_DIR = OUT_ROOT / "composites" / "tracked_sentry"

LIVERIES = [
    ("BlackIron", "工业黑铁", "Cold-Forged Matte Gunmetal"),
    ("GreenCamo", "军绿迷彩", "PLA / Ordnance Splinter Olive"),
    ("RedWhiteMecha", "红白机甲", "Ceramic Titanium & Deep Crimson"),
]
ORIENTATIONS = ["south", "north", "east"]


def hex_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def scale_rgb(rgb: Tuple[int, int, int], factor: float, floor_val: int = 22) -> Tuple[int, int, int]:
    return (
        max(floor_val, min(255, int(round(rgb[0] * factor)))),
        max(floor_val, min(255, int(round(rgb[1] * factor)))),
        max(floor_val, min(255, int(round(rgb[2] * factor)))),
    )


# ---------------------------------------------------------------------------
# Palettes calibrated directly to generate_ztz100_cannon.py & bullpup_amr_family.py
# ---------------------------------------------------------------------------
PALETTES: Dict[str, dict] = {
    "BlackIron": {
        "body_hi": (95, 98, 101),
        "body_mid_plus": (84, 87, 90),
        "body_mid": (74, 76, 79),
        "body_low": (54, 56, 59),
        "sec_hi": (78, 80, 83),
        "sec_mid": (60, 62, 65),
        "sec_low": (44, 46, 49),
        "chassis_hi": (102, 105, 108),
        "chassis_mid": (66, 68, 71),
        "chassis_low": (48, 50, 53),
        "track_hi": (54, 57, 60),
        "track_mid": (39, 42, 45),
        "track_low": (29, 31, 34),
        "gun_hi": (82, 84, 87),
        "gun_mid": (63, 65, 68),
        "gun_low": (45, 47, 50),
        "bolt_steel": (94, 97, 100),
        "sep": (24, 26, 29),       # #181A1D major assembly overlap line
        "cavity": (26, 28, 31),    # RGB 24~30 deep charcoal shadow slot
        "optic_ink": (21, 25, 29),
        "optic_coat": (33, 39, 45),
        "optic_glint": (76, 90, 100),
        "stencil": (152, 128, 76),
        "ordnance_band": (146, 52, 44),
        "camo": None,
    },
    "GreenCamo": {
        "body_hi": (102, 110, 88),
        "body_mid_plus": (91, 99, 78),
        "body_mid": (80, 88, 69),
        "body_low": (60, 67, 52),
        "sec_hi": (82, 90, 72),
        "sec_mid": (64, 71, 56),
        "sec_low": (47, 53, 42),
        "chassis_hi": (98, 103, 92),
        "chassis_mid": (64, 68, 60),
        "chassis_low": (47, 51, 45),
        "track_hi": (53, 56, 52),
        "track_mid": (39, 42, 39),
        "track_low": (29, 31, 29),
        "gun_hi": (78, 82, 76),
        "gun_mid": (59, 63, 58),
        "gun_low": (43, 46, 42),
        "bolt_steel": (90, 94, 88),
        "sep": (23, 26, 22),
        "cavity": (25, 28, 24),
        "optic_ink": (21, 26, 28),
        "optic_coat": (32, 40, 42),
        "optic_glint": (76, 92, 94),
        "stencil": (162, 156, 124),
        "ordnance_band": (148, 116, 58),
        "camo": {
            # Indexed by tier: 0=hi, 1=mid, 2=low, 3=mid_plus
            "dark": ((74, 84, 62), (58, 67, 49), (44, 51, 37), (66, 76, 56)),
            "sand": ((122, 118, 94), (102, 98, 77), (78, 75, 58), (112, 108, 86)),
        },
    },
    "RedWhiteMecha": {
        "body_hi": (222, 227, 233),
        "body_mid_plus": (206, 212, 219),
        "body_mid": (188, 195, 203),
        "body_low": (150, 157, 166),
        "sec_hi": (184, 60, 56),
        "sec_mid": (152, 45, 42),
        "sec_low": (112, 32, 30),
        "chassis_hi": (110, 115, 121),
        "chassis_mid": (72, 77, 83),
        "chassis_low": (51, 55, 60),
        "track_hi": (56, 60, 65),
        "track_mid": (40, 43, 47),
        "track_low": (29, 32, 35),
        "gun_hi": (84, 89, 95),
        "gun_mid": (64, 68, 74),
        "gun_low": (45, 49, 54),
        "bolt_steel": (102, 107, 113),
        "sep": (24, 26, 30),
        "cavity": (26, 28, 32),
        "optic_ink": (20, 26, 29),
        "optic_coat": (31, 41, 44),
        "optic_glint": (78, 98, 102),
        "stencil": (182, 138, 64),
        "ordnance_band": (182, 138, 64),
        "camo": None,
    },
}


# ---------------------------------------------------------------------------
# Geometric Helpers
# ---------------------------------------------------------------------------
def rect_pts(x0: float, y0: float, x1: float, y1: float) -> List[Tuple[float, float]]:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def machined_box(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    c_tl: float = 0.0,
    c_tr: float = 0.0,
    c_br: float = 0.0,
    c_bl: float = 0.0,
) -> List[Tuple[float, float]]:
    lim = min(abs(x1 - x0) * 0.48, abs(y1 - y0) * 0.48)
    tl, tr, br, bl = min(c_tl, lim), min(c_tr, lim), min(c_br, lim), min(c_bl, lim)
    pts: List[Tuple[float, float]] = []
    pts.extend([(x0, y0 + tl), (x0 + tl, y0)] if tl > 0.1 else [(x0, y0)])
    pts.extend([(x1 - tr, y0), (x1, y0 + tr)] if tr > 0.1 else [(x1, y0)])
    pts.extend([(x1, y1 - br), (x1 - br, y1)] if br > 0.1 else [(x1, y1)])
    pts.extend([(x0 + bl, y1), (x0, y1 - bl)] if bl > 0.1 else [(x0, y1)])
    return pts


def chamfer_rect(x0: float, y0: float, x1: float, y1: float, c: float) -> List[Tuple[float, float]]:
    return machined_box(x0, y0, x1, y1, c, c, c, c)


def reg_ngon(cx: float, cy: float, rx: float, ry: float, n: int = 12, phase_deg: float = 15.0) -> List[Tuple[float, float]]:
    return [
        (
            cx + rx * math.cos(math.radians(phase_deg + 360.0 * i / n)),
            cy + ry * math.sin(math.radians(phase_deg + 360.0 * i / n)),
        )
        for i in range(n)
    ]


# ---------------------------------------------------------------------------
# Hard-Planar Polyhedral Supersampled Vector Engine (Zero Closed Inner Black Loops!)
# ---------------------------------------------------------------------------
class PolyCanvas:
    """Deterministic SSAA vector canvas supporting:
      - Under-dilation #181A1D separation ONLY where distinct major assemblies overlap
      - Pure zero-outline polyhedral planar facets (hi / mid_plus / mid / low)
      - Tier-preserving faceted camo & ~0.78x same-hue open structural seams
      - Concave-protected pure-black outer contour & strict black-matted AA export
    """

    def __init__(self, design_sz: int, ss_factor: int) -> None:
        self.design_sz = design_sz
        self.k = ss_factor
        self.ss = design_sz * ss_factor
        self.rgb = np.zeros((self.ss, self.ss, 3), dtype=np.float32)
        self.sil = np.zeros((self.ss, self.ss), dtype=np.uint8)
        self.tier = np.full((self.ss, self.ss), 255, dtype=np.uint8)

    def _pts_ss(self, pts: Sequence[Tuple[float, float]], dx: float = 0.0, dy: float = 0.0) -> np.ndarray:
        arr = np.asarray([(x + dx, y + dy) for x, y in pts], dtype=np.float64) * (self.k * 16.0)
        return np.round(arr).astype(np.int32)

    def _roi(self, pts: Sequence[Tuple[float, float]], pad_design: float = 5.0) -> Tuple[int, int, int, int]:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        p = int(math.ceil(pad_design * self.k)) + 4
        x0 = max(0, int(math.floor(min(xs) * self.k)) - p)
        y0 = max(0, int(math.floor(min(ys) * self.k)) - p)
        x1 = min(self.ss, int(math.ceil(max(xs) * self.k)) + p)
        y1 = min(self.ss, int(math.ceil(max(ys) * self.k)) + p)
        return x0, y0, x1, y1

    def poly_mask_full(self, pts: Sequence[Tuple[float, float]]) -> np.ndarray:
        m = np.zeros((self.ss, self.ss), dtype=np.uint8)
        cv2.fillPoly(m, [self._pts_ss(pts)], 255, lineType=cv2.LINE_AA, shift=4)
        return m

    def _blend_roi(
        self,
        x0: int,
        y0: int,
        x1: int,
        y1: int,
        m: np.ndarray,
        color: Tuple[int, int, int],
        opacity: float = 1.0,
        tier_val: Optional[int] = None,
    ) -> None:
        if not np.any(m):
            return
        a = ((m.astype(np.float32) / 255.0) * opacity)[:, :, None]
        col = np.array(color, dtype=np.float32)[None, None, :]
        sub = self.rgb[y0:y1, x0:x1]
        sub[:] = sub * (1.0 - a) + col * a
        if tier_val is not None:
            t_sub = self.tier[y0:y1, x0:x1]
            t_sub[:] = np.where(m >= 128, tier_val, t_sub)

    def add_assembly(
        self,
        pts: Sequence[Tuple[float, float]],
        base_color: Tuple[int, int, int],
        sep_color: Tuple[int, int, int] = (24, 26, 29),
        sep_px: float = 1.5,
        tier_val: int = 1,
    ) -> Tuple[Tuple[int, int, int, int], np.ndarray]:
        """Adds a major physical assembly with optional under-dilation #181A1D overlap boundary."""
        x0, y0, x1, y1 = self._roi(pts, pad_design=sep_px + 4.0)
        m = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
        cv2.fillPoly(m, [self._pts_ss(pts, -x0 / self.k, -y0 / self.k)], 255, lineType=cv2.LINE_AA, shift=4)

        if sep_px > 0.05:
            kr = max(1, int(round(sep_px * self.k)))
            ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kr * 2 + 1, kr * 2 + 1))
            dil = cv2.dilate(m, ker)
            under = np.minimum(dil, self.sil[y0:y1, x0:x1])
            if np.any(under):
                self._blend_roi(x0, y0, x1, y1, under, sep_color, opacity=1.0)

        self._blend_roi(x0, y0, x1, y1, m, base_color, opacity=1.0, tier_val=tier_val)
        np.maximum(self.sil[y0:y1, x0:x1], m, out=self.sil[y0:y1, x0:x1])
        return (x0, y0, x1, y1), m

    def add_circle_assembly(
        self,
        cx: float,
        cy: float,
        r: float,
        base_color: Tuple[int, int, int],
        sep_color: Tuple[int, int, int] = (24, 26, 29),
        sep_px: float = 0.0,
        add_sil: bool = True,
    ) -> None:
        x0, y0, x1, y1 = self._roi([(cx - r, cy - r), (cx + r, cy + r)], pad_design=sep_px + 3.0)
        m = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
        cv2.circle(
            m,
            (int(round((cx * self.k - x0) * 16.0)), int(round((cy * self.k - y0) * 16.0))),
            max(1, int(round(r * self.k * 16.0))),
            255,
            thickness=-1,
            lineType=cv2.LINE_AA,
            shift=4,
        )
        if sep_px > 0.05:
            kr = max(1, int(round(sep_px * self.k)))
            ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kr * 2 + 1, kr * 2 + 1))
            under = np.minimum(cv2.dilate(m, ker), self.sil[y0:y1, x0:x1])
            if np.any(under):
                self._blend_roi(x0, y0, x1, y1, under, sep_color, opacity=1.0)
        if not add_sil:
            m = np.minimum(m, self.sil[y0:y1, x0:x1])
        self._blend_roi(x0, y0, x1, y1, m, base_color, opacity=1.0)
        if add_sil:
            np.maximum(self.sil[y0:y1, x0:x1], m, out=self.sil[y0:y1, x0:x1])

    def fill_facet(
        self,
        parent_roi: Tuple[int, int, int, int],
        parent_mask: np.ndarray,
        pts: Sequence[Tuple[float, float]],
        color: Tuple[int, int, int],
        tier_val: Optional[int] = None,
        opacity: float = 1.0,
    ) -> None:
        """Fills a sharp zero-outline polyhedral facet or detail clipped strictly to parent_mask."""
        x0, y0, x1, y1 = parent_roi
        fm = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
        cv2.fillPoly(fm, [self._pts_ss(pts, -x0 / self.k, -y0 / self.k)], 255, lineType=cv2.LINE_AA, shift=4)
        fm = np.minimum(fm, parent_mask)
        self._blend_roi(x0, y0, x1, y1, fm, color, opacity=opacity, tier_val=tier_val)

    def fill_circle_clipped(
        self,
        parent_roi: Tuple[int, int, int, int],
        parent_mask: np.ndarray,
        cx: float,
        cy: float,
        r: float,
        color: Tuple[int, int, int],
    ) -> None:
        x0, y0, x1, y1 = parent_roi
        cm = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
        cv2.circle(
            cm,
            (int(round((cx * self.k - x0) * 16.0)), int(round((cy * self.k - y0) * 16.0))),
            max(1, int(round(r * self.k * 16.0))),
            255,
            thickness=-1,
            lineType=cv2.LINE_AA,
            shift=4,
        )
        cm = np.minimum(cm, parent_mask)
        self._blend_roi(x0, y0, x1, y1, cm, color, opacity=1.0)

    def stroke_seam(
        self,
        parent_roi: Tuple[int, int, int, int],
        parent_mask: np.ndarray,
        pts: Sequence[Tuple[float, float]],
        color: Tuple[int, int, int],
        width_design: float,
        closed: bool = False,
        opacity: float = 1.0,
    ) -> None:
        """Open ~0.78x tonal seam line clipped strictly inside parent_mask (NEVER closed black outline)."""
        if width_design <= 0.05:
            return
        x0, y0, x1, y1 = parent_roi
        lm = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
        cv2.polylines(
            lm,
            [self._pts_ss(pts, -x0 / self.k, -y0 / self.k)],
            isClosed=closed,
            color=255,
            thickness=max(1, int(round(width_design * self.k))),
            lineType=cv2.LINE_AA,
            shift=4,
        )
        lm = np.minimum(lm, parent_mask)
        self._blend_roi(x0, y0, x1, y1, lm, color, opacity=opacity)

    def apply_camo(
        self,
        parent_roi: Tuple[int, int, int, int],
        parent_mask: np.ndarray,
        pal: dict,
        patches: Sequence[Tuple[str, Sequence[Tuple[float, float]]]],
        depth_mul: float = 1.0,
    ) -> None:
        """Tier-aware faceted camo: automatically preserves 3D plane lighting across ridges."""
        if pal["camo"] is None:
            return
        x0, y0, x1, y1 = parent_roi
        t_roi = self.tier[y0:y1, x0:x1]
        for tone_key, pts in patches:
            tones = pal["camo"][tone_key]
            pm = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
            cv2.fillPoly(pm, [self._pts_ss(pts, -x0 / self.k, -y0 / self.k)], 255, lineType=cv2.LINE_AA, shift=4)
            pm = np.minimum(pm, parent_mask)
            if not np.any(pm):
                continue
            for t_idx in (0, 1, 2, 3):
                sub_m = np.where(t_roi == t_idx, pm, 0).astype(np.uint8)
                if np.any(sub_m):
                    self._blend_roi(x0, y0, x1, y1, sub_m, scale_rgb(tones[t_idx], depth_mul), opacity=0.94)

    def add_matte_cylinder_h(
        self,
        x0: float,
        x1: float,
        yc: float,
        r0: float,
        r1: Optional[float],
        col_hi: Tuple[int, int, int],
        col_mid: Tuple[int, int, int],
        col_low: Tuple[int, int, int],
        sep_color: Tuple[int, int, int] = (24, 26, 29),
        sep_px: float = 0.0,
    ) -> Tuple[Tuple[int, int, int, int], np.ndarray]:
        """Matte cold-forged gunmetal barrel/cylinder (subtle upper plane + lower shadow, ZERO white edge trim)."""
        if r1 is None:
            r1 = r0
        pts = [(x0, yc - r0), (x1, yc - r1), (x1, yc + r1), (x0, yc + r0)]
        roi, m = self.add_assembly(pts, col_mid, sep_color=sep_color, sep_px=sep_px, tier_val=1)
        # Upper lit facet inset slightly from very top edge so there is ZERO bright plastic rim
        hi_pts = [
            (x0, yc - r0 * 0.86),
            (x1, yc - r1 * 0.86),
            (x1, yc - r1 * 0.30),
            (x0, yc - r0 * 0.30),
        ]
        lo_pts = [
            (x0, yc + r0 * 0.36),
            (x1, yc + r1 * 0.36),
            (x1, yc + r1),
            (x0, yc + r0),
        ]
        self.fill_facet(roi, m, hi_pts, col_hi, tier_val=0)
        self.fill_facet(roi, m, lo_pts, col_low, tier_val=2)
        return roi, m

    def export_sprites(
        self,
        out_sizes: Tuple[int, ...] = (512,),
        outer_outline_design: float = 5.6,
        concave_protect_design: float = 10.5,
        inner_hole_design: float = 2.4,
    ) -> List[Image.Image]:
        fg_ss = self.sil >= 128

        bg_u8 = (~fg_ss).astype(np.uint8)
        _n_lbl, labels = cv2.connectedComponents(bg_u8, connectivity=4)
        ext_bg = labels == int(labels[0, 0])
        holes_bg = (~fg_ss) & (~ext_bg)

        ys_any = np.any(fg_ss, axis=1)
        xs_any = np.any(fg_ss, axis=0)
        pad = int(math.ceil((outer_outline_design + concave_protect_design + 4.0) * self.k))
        ry0 = max(0, int(np.argmax(ys_any)) - pad)
        ry1 = min(self.ss, int(self.ss - np.argmax(ys_any[::-1])) + pad)
        rx0 = max(0, int(np.argmax(xs_any)) - pad)
        rx1 = min(self.ss, int(self.ss - np.argmax(xs_any[::-1])) + pad)

        fg_sub = fg_ss[ry0:ry1, rx0:rx1]
        ext_sub = ext_bg[ry0:ry1, rx0:rx1]
        holes_sub = holes_bg[ry0:ry1, rx0:rx1]

        dist_out = distance_transform_edt(~fg_sub)
        open_seed = ext_sub & (dist_out >= (concave_protect_design * self.k))
        dist_to_open = distance_transform_edt(~open_seed)

        eff_out_ss = np.where(
            dist_to_open <= ((concave_protect_design + outer_outline_design) * self.k),
            outer_outline_design * self.k,
            outer_outline_design * 0.58 * self.k,
        )

        dist_in = distance_transform_edt(fg_sub)
        outer_band = ext_sub & (dist_out <= eff_out_ss)
        hole_band = holes_sub & (dist_out <= (inner_hole_design * self.k))
        inner_rim = fg_sub & (dist_in <= (1.20 * self.k))

        total_sub = fg_sub | outer_band | hole_band

        rgb_u8 = np.zeros((self.ss, self.ss, 3), dtype=np.uint8)
        rgb_sub = np.clip(np.rint(self.rgb[ry0:ry1, rx0:rx1]), 0, 255).astype(np.uint8)
        interior = fg_sub & (~inner_rim)
        too_dark = interior & (rgb_sub.max(axis=2) < 20)
        if np.any(too_dark):
            rgb_sub[too_dark] = (24, 26, 29)
        rgb_sub[outer_band | hole_band | inner_rim] = (0, 0, 0)
        rgb_sub[~total_sub] = (0, 0, 0)
        rgb_u8[ry0:ry1, rx0:rx1] = rgb_sub

        total_mask_u8 = np.zeros((self.ss, self.ss), dtype=np.uint8)
        total_mask_u8[ry0:ry1, rx0:rx1] = np.where(total_sub, 255, 0).astype(np.uint8)

        results: List[Image.Image] = []
        for out_sz in out_sizes:
            if self.ss % out_sz == 0:
                f = self.ss // out_sz
                a_f = (total_mask_u8.astype(np.float32) / 255.0).reshape(out_sz, f, out_sz, f).mean(axis=(1, 3))
                r_f = rgb_u8.astype(np.float32).reshape(out_sz, f, out_sz, f, 3).mean(axis=(1, 3))
                out_a = np.clip(np.rint(a_f * 255.0), 0, 255).astype(np.uint8)
                out_rgb = np.zeros((out_sz, out_sz, 3), dtype=np.uint8)
                opaque = out_a == 255
                if np.any(opaque):
                    out_rgb[opaque] = np.clip(np.rint(r_f[opaque]), 0, 255).astype(np.uint8)
            else:
                out_a = cv2.resize(total_mask_u8, (out_sz, out_sz), interpolation=cv2.INTER_AREA)
                out_rgb = cv2.resize(rgb_u8, (out_sz, out_sz), interpolation=cv2.INTER_AREA)
                out_rgb[out_a < 255] = 0
                opaque = out_a == 255

            dist_op = distance_transform_edt(opaque)
            margin_px = 6.2 * (out_sz / 512.0)
            deep_blk = opaque & (dist_op > margin_px) & (out_rgb.max(axis=2) == 0)
            if np.any(deep_blk):
                out_rgb[deep_blk] = (25, 27, 30)

            results.append(Image.fromarray(np.dstack([out_rgb, out_a]), mode="RGBA"))
        return results


def audit_rgba_sprite(im: Image.Image) -> dict:
    arr = np.array(im)
    rgb, a = arr[:, :, :3], arr[:, :, 3]
    trans = a == 0
    semi = (a > 0) & (a < 255)
    opaque = a == 255

    trans_nz = int(np.any(rgb[trans] != 0, axis=-1).sum()) if np.any(trans) else 0
    semi_nb = int(np.any(rgb[semi] != 0, axis=-1).sum()) if np.any(semi) else 0

    dist_in = distance_transform_edt(opaque)
    margin = 6.5 * (im.width / 512.0)
    pure_black = opaque & (rgb.max(axis=2) == 0)
    interior_black = int((pure_black & (dist_in > margin)).sum())

    ys, xs = np.where(a > 0)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    _, cc_ge128 = label(a >= 128)

    mask_int = opaque & (rgb.max(axis=2) >= 22) & (dist_in > margin)
    dy_diff = np.abs(rgb[1:, :, :].astype(int) - rgb[:-1, :, :].astype(int)).max(axis=2)
    in_solid = (
        (a[1:, :] == 255)
        & (a[:-1, :] == 255)
        & (rgb[1:, :, :].max(axis=2) > 28)
        & (rgb[:-1, :, :].max(axis=2) > 28)
    )
    flat_ratio = round(float((dy_diff[in_solid] <= 1).mean()), 3) if np.any(in_solid) else 0.0

    # Neon / toy cyan-blue pixel count check
    r_i, g_i, b_i = rgb[:, :, 0].astype(int), rgb[:, :, 1].astype(int), rgb[:, :, 2].astype(int)
    neon_visor_px = int((opaque & (((b_i - r_i) >= 26) | (((g_i - r_i) >= 26) & (b_i >= 96)))).sum())

    luma = 0.2126 * rgb[mask_int, 0] + 0.7152 * rgb[mask_int, 1] + 0.0722 * rgb[mask_int, 2]
    dark_line_ratio = round(float((luma < 34.0).mean()), 4) if luma.size else 0.0
    rgb_p50 = np.percentile(rgb[mask_int], 50, axis=0).astype(int).tolist() if np.any(mask_int) else [0, 0, 0]

    assert trans_nz == 0, f"transparent_rgb_nonzero={trans_nz}"
    assert semi_nb == 0, f"semitransparent_nonblack={semi_nb}"
    assert interior_black == 0, f"interior_pure_black={interior_black}"
    assert cc_ge128 == 1, f"disconnected silhouette cc={cc_ge128}"
    assert neon_visor_px == 0, f"neon_visor_px={neon_visor_px} (toy visor detected!)"

    return {
        "size": [im.width, im.height],
        "bbox": bbox,
        "bbox_wh": [bbox[2] - bbox[0] + 1, bbox[3] - bbox[1] + 1],
        "opaque_px": int(opaque.sum()),
        "semi_px": int(semi.sum()),
        "transparent_rgb_nonzero": trans_nz,
        "semitransparent_nonblack": semi_nb,
        "interior_pure_black": interior_black,
        "cc_ge128": int(cc_ge128),
        "flat_fill_ratio": flat_ratio,
        "interior_dark_ratio": dark_line_ratio,
        "neon_visor_px": neon_visor_px,
        "rgb_p50": rgb_p50,
        "median_luma": round(float(np.median(luma)), 2) if luma.size else 0.0,
    }


# ===========================================================================
# GROUP 1: Tracked Humanoid Mechanoid V2 (`TrackedSentry`, 512x512 @ 6x SSAA)
# ===========================================================================
def _draw_track_pod_v2_frontal(
    cv: PolyCanvas,
    cx: float,
    y0: float,
    y1: float,
    w: float,
    pal: dict,
    livery_key: str,
    side_sign: int,
    is_south: bool,
) -> None:
    hw = 0.5 * w
    x0, x1 = cx - hw, cx + hw

    # 1. Orthogonal final-drive axle housing (staggered dark/mid gunmetal blocks, zero closed black loops)
    ax_x0 = x1 - 4.0 if side_sign < 0 else x0 - 18.0
    ax_x1 = x1 + 18.0 if side_sign < 0 else x0 + 4.0
    r_ax, m_ax = cv.add_assembly(rect_pts(ax_x0, y0 + 44.0, ax_x1, y1 - 30.0), pal["chassis_mid"], sep_px=0.0)
    cv.fill_facet(r_ax, m_ax, rect_pts(ax_x0, y0 + 44.0, ax_x1, y0 + 58.0), pal["chassis_hi"], tier_val=0)
    cv.fill_facet(r_ax, m_ax, rect_pts(ax_x0, y1 - 46.0, ax_x1, y1 - 30.0), pal["chassis_low"], tier_val=2)
    cv.fill_facet(r_ax, m_ax, rect_pts(ax_x0 + 4.0, y0 + 64.0, ax_x1 - 4.0, y0 + 72.0), pal["cavity"])

    # 2. Heavy crawler belt body + outer grouser lugs (unified assembly, zero closed outline inside)
    belt_pts = chamfer_rect(x0, y0 + 4.0, x1, y1, 7.5)
    r_blt, m_blt = cv.add_assembly(belt_pts, pal["track_mid"], pal["sep"], sep_px=1.4, tier_val=1)
    cv.fill_facet(r_blt, m_blt, rect_pts(x0, y0 + 4.0, cx - 8.0, y1), pal["track_hi"], tier_val=0)
    cv.fill_facet(r_blt, m_blt, rect_pts(cx + 12.0, y0 + 4.0, x1, y1), pal["track_low"], tier_val=2)

    lug_x0, lug_x1 = (x0 - 3.0, x0 + 1.5) if side_sign < 0 else (x1 - 1.5, x1 + 3.0)
    for ty in np.linspace(y0 + 22.0, y1 - 16.0, 6):
        cv.add_assembly(rect_pts(lug_x0, ty - 4.0, lug_x1, ty + 4.0), pal["track_low"], sep_px=0.0)

    # Exposed lower tread grouser bars & central guide-tooth channel (pure tonal contrast + cavity slots)
    tread_ys = [y1 - 46.0, y1 - 33.0, y1 - 20.0, y1 - 8.0] if is_south else [y1 - 42.0, y1 - 29.0, y1 - 16.0, y1 - 6.0]
    for ty in tread_ys:
        cv.fill_facet(r_blt, m_blt, rect_pts(x0 + 5.5, ty - 2.6, x1 - 5.5, ty + 2.4), pal["cavity"])
        cv.fill_facet(r_blt, m_blt, rect_pts(x0 + 6.5, ty - 4.6, x1 - 6.5, ty - 2.6), pal["track_hi"])
    cv.fill_facet(r_blt, m_blt, rect_pts(cx - 2.2, y1 - 52.0, cx + 2.2, y1 - 3.0), pal["cavity"])

    # 3. Monolithic 3-plane angular mudguard / track fender (zero closed black box on mudflap tip!)
    f_y1 = y1 - 54.0 if is_south else y1 - 48.0
    fender_pts = machined_box(x0 + 3.0, y0, x1 - 3.0, f_y1, c_tl=6.0, c_tr=6.0, c_br=3.5, c_bl=3.5)
    f_hi = pal["body_hi"] if livery_key == "RedWhiteMecha" else pal["sec_hi"]
    f_mid = pal["body_mid"] if livery_key == "RedWhiteMecha" else pal["sec_mid"]
    f_low = pal["body_low"] if livery_key == "RedWhiteMecha" else pal["sec_low"]

    r_fn, m_fn = cv.add_assembly(fender_pts, f_mid, pal["sep"], sep_px=1.45, tier_val=1)
    # Top sloped deck plane + outer shadow slope + lower mudguard apron plane (pure planar folds!)
    cv.fill_facet(r_fn, m_fn, rect_pts(x0, y0, x1, y0 + 26.0), f_hi, tier_val=0)
    if side_sign < 0:
        cv.fill_facet(r_fn, m_fn, rect_pts(x0, y0 + 26.0, x0 + 16.0, f_y1), f_hi, tier_val=0)
        cv.fill_facet(r_fn, m_fn, rect_pts(x1 - 15.0, y0 + 26.0, x1, f_y1), f_low, tier_val=2)
    else:
        cv.fill_facet(r_fn, m_fn, rect_pts(x0, y0 + 26.0, x0 + 15.0, f_y1), f_hi, tier_val=0)
        cv.fill_facet(r_fn, m_fn, rect_pts(x1 - 16.0, y0 + 26.0, x1, f_y1), f_low, tier_val=2)

    cv.apply_camo(
        r_fn, m_fn, pal,
        [("dark" if side_sign < 0 else "sand", [(x0, y0 + 16.0), (x1, y0 + 6.0), (x1, y0 + 44.0), (x0, y0 + 54.0)])],
    )

    # Flush lower mudguard apron step (crimson on RedWhiteMecha, darker secondary on military coats; ~0.78x seam)
    apron_col = pal["sec_mid"] if livery_key == "RedWhiteMecha" else f_low
    cv.fill_facet(r_fn, m_fn, rect_pts(x0, f_y1 - 17.0, x1, f_y1), apron_col, tier_val=2)
    cv.stroke_seam(r_fn, m_fn, [(x0 + 4.0, f_y1 - 17.0), (x1 - 4.0, f_y1 - 17.0)], scale_rgb(f_mid, 0.78), 1.4)


def render_tracked_sentry_south(pal: dict, livery_key: str) -> PolyCanvas:
    cv = PolyCanvas(512, 6)

    # 1. Rear-left matte gunmetal blade antenna (viewer's right = mech's left-rear; muted tip, zero toy yellow!)
    r_ant, m_ant = cv.add_assembly(rect_pts(304.0, 62.0, 309.5, 124.0), pal["chassis_mid"], sep_px=0.0)
    cv.fill_facet(r_ant, m_ant, rect_pts(304.0, 62.0, 306.5, 124.0), pal["chassis_hi"])
    cv.fill_facet(r_ant, m_ant, rect_pts(303.5, 62.0, 310.0, 70.0), pal["gun_low"])

    # 2. Twin Heavy Track Pods
    _draw_track_pod_v2_frontal(cv, 142.0, 282.0, 434.0, 72.0, pal, livery_key, side_sign=-1, is_south=True)
    _draw_track_pod_v2_frontal(cv, 370.0, 282.0, 434.0, 72.0, pal, livery_key, side_sign=+1, is_south=True)

    # 3. Monolithic 3-Plane Lower Hull Glacis & Dozer Apron (ZERO closed black box inside, ZERO bumper toy bulbs!)
    lower_tub = [
        (190, 282), (322, 282),
        (330, 348), (314, 412),
        (198, 412), (182, 348),
    ]
    r_tub, m_tub = cv.add_assembly(lower_tub, pal["body_mid"], pal["sep"], sep_px=1.55, tier_val=1)
    # Plane A: Upper glacis deck (y = 282..322)
    cv.fill_facet(r_tub, m_tub, [(190, 282), (322, 282), (327, 322), (185, 322)], pal["body_hi"], tier_val=0)
    # Plane B: Mid prow wedge (y = 322..354, left slightly brighter than right)
    cv.fill_facet(r_tub, m_tub, [(185, 322), (256, 322), (256, 354), (182, 348)], pal["body_mid_plus"], tier_val=3)
    # Plane C: Lower inward-angled dozer blade apron (y = 354..412)
    dozer_col = pal["sec_mid"] if livery_key == "RedWhiteMecha" else pal["body_low"]
    cv.fill_facet(r_tub, m_tub, [(182, 348), (256, 354), (330, 348), (314, 412), (198, 412)], dozer_col, tier_val=2)

    cv.apply_camo(r_tub, m_tub, pal, [
        ("dark", [(184, 298), (252, 284), (242, 348), (182, 342)]),
        ("sand", [(266, 312), (330, 298), (328, 360), (274, 356)]),
    ])
    # Single ~0.78x ridge seam along glacis-dozer fold + dark recessed radiator & blackout slots
    cv.stroke_seam(r_tub, m_tub, [(185, 349), (256, 354), (327, 349)], scale_rgb(pal["body_mid"], 0.78), 1.5)
    cv.fill_facet(r_tub, m_tub, rect_pts(226.0, 366.0, 286.0, 378.0), pal["cavity"])
    cv.fill_facet(r_tub, m_tub, rect_pts(230.0, 370.5, 282.0, 373.5), pal["chassis_low"])
    # Armored blackout sensor/hook recesses (NO yellow bulbs!) + machined gunmetal tow shackles
    for lx in (208.0, 304.0):
        cv.fill_facet(r_tub, m_tub, rect_pts(lx - 7.0, 383.0, lx + 7.0, 388.5), pal["cavity"])
        cv.fill_facet(r_tub, m_tub, rect_pts(lx - 5.5, 384.5, lx + 5.5, 387.0), pal["chassis_mid"])
        r_lg, m_lg = cv.add_assembly(chamfer_rect(lx - 7.5, 403.0, lx + 7.5, 421.0, 2.5), pal["chassis_mid"], pal["sep"], sep_px=1.2)
        cv.fill_facet(r_lg, m_lg, rect_pts(lx - 7.5, 403.0, lx + 7.5, 409.0), pal["chassis_hi"])
        cv.fill_facet(r_lg, m_lg, rect_pts(lx - 3.0, 412.0, lx + 3.0, 417.0), pal["cavity"])

    # 4. Orthogonal Faceted Slewing Waist Turret Ring & Interlocking Hydraulic Abdomen (30% mechanical grey interlock!)
    waist_pts = reg_ngon(256.0, 283.0, 66.0, 18.0, n=12, phase_deg=15.0)
    r_wst, m_wst = cv.add_assembly(waist_pts, pal["chassis_mid"], pal["sep"], sep_px=1.4, tier_val=1)
    cv.fill_facet(r_wst, m_wst, rect_pts(188.0, 265.0, 268.0, 284.0), pal["chassis_hi"], tier_val=0)
    cv.fill_facet(r_wst, m_wst, rect_pts(268.0, 280.0, 326.0, 302.0), pal["chassis_low"], tier_val=2)
    cv.fill_facet(r_wst, m_wst, reg_ngon(256.0, 279.0, 53.0, 12.5, n=12, phase_deg=15.0), pal["cavity"])

    abdomen_pts = [(196, 242), (316, 242), (305, 280), (207, 280)]
    r_abd, m_abd = cv.add_assembly(abdomen_pts, pal["chassis_low"], sep_px=0.0, tier_val=2)
    # Central staggered orthogonal spine piston & flanking dark actuator channels (zero black outline!)
    cv.fill_facet(r_abd, m_abd, rect_pts(238.0, 244.0, 274.0, 279.0), pal["chassis_mid"])
    cv.fill_facet(r_abd, m_abd, rect_pts(242.0, 244.0, 256.0, 279.0), pal["chassis_hi"])
    for ry in (253.0, 265.0):
        cv.fill_facet(r_abd, m_abd, rect_pts(206.0, ry, 234.0, ry + 5.0), pal["cavity"])
        cv.fill_facet(r_abd, m_abd, rect_pts(278.0, ry, 306.0, ry + 5.0), pal["cavity"])

    # Flanking Orthogonal Weapon Gimbal Trunnion Blocks (underneath pauldrons)
    for sx in (144.0, 368.0):
        r_gm, m_gm = cv.add_assembly(chamfer_rect(sx - 20.0, 206.0, sx + 20.0, 248.0, 4.5), pal["track_mid"], pal["sep"], sep_px=1.3)
        cv.fill_facet(r_gm, m_gm, rect_pts(sx - 20.0, 206.0, sx + 20.0, 220.0), pal["track_hi"])
        cv.fill_circle_clipped(r_gm, m_gm, sx, 229.0, 10.5, pal["chassis_mid"])
        cv.fill_circle_clipped(r_gm, m_gm, sx, 229.0, 4.8, pal["cavity"])

    # 5. MONOLITHIC POLYHEDRAL SLOPED CHEST CARAPACE (DMS_Mech_Molot burly volume, ZERO internal black boxes!)
    chest_pts = [
        (182, 152), (330, 152),
        (354, 178), (344, 238),
        (312, 256), (200, 256),
        (168, 238), (158, 178),
    ]
    r_ch, m_ch = cv.add_assembly(chest_pts, pal["body_mid"], pal["sep"], sep_px=1.65, tier_val=1)

    # Pure flat polyhedral planes meeting edge-to-edge without any outline:
    # Plane 1: Broad upper sloped clavicle / glacis deck (y = 152..188)
    upper_glacis = [(182, 152), (330, 152), (352, 184), (302, 190), (210, 190), (160, 184)]
    cv.fill_facet(r_ch, m_ch, upper_glacis, pal["body_hi"], tier_val=0)

    # Plane 2: Central forward hexagonal ballistic prow breastplate (x = 202..310, y = 190..234)
    center_prow = [(210, 190), (302, 190), (310, 213), (298, 234), (214, 234), (202, 213)]
    cv.fill_facet(r_ch, m_ch, center_prow, pal["body_mid_plus"], tier_val=3)

    # Plane 3: Right angled pectoral cheek slope (viewer-right shadow side)
    right_cheek = [(302, 190), (352, 184), (354, 196), (344, 238), (298, 234), (310, 213)]
    cv.fill_facet(r_ch, m_ch, right_cheek, scale_rgb(pal["body_mid"], 0.88), tier_val=1)

    # Plane 4: Lower under-chest tumblehome shadow plane (y = 234..256)
    under_chest = [(168, 238), (214, 234), (298, 234), (344, 238), (312, 256), (200, 256)]
    cv.fill_facet(r_ch, m_ch, under_chest, pal["body_low"], tier_val=2)

    if livery_key == "RedWhiteMecha":
        # Clean flush crimson collar yokes & lower sternum trim (zero black outline around color transitions!)
        cv.fill_facet(r_ch, m_ch, [(182, 152), (222, 152), (204, 184), (160, 180)], pal["sec_hi"])
        cv.fill_facet(r_ch, m_ch, [(290, 152), (330, 152), (352, 180), (308, 184)], pal["sec_hi"])
        cv.fill_facet(r_ch, m_ch, [(214, 234), (298, 234), (290, 250), (222, 250)], pal["sec_low"])

    cv.apply_camo(r_ch, m_ch, pal, [
        ("dark", [(158, 166), (232, 152), (218, 222), (160, 230)]),
        ("sand", [(278, 152), (354, 174), (344, 238), (292, 218)]),
    ])

    # Subtle ~0.78x armor weld seams + same-layer stencil bar + 2 recessed dark composite latch slots
    cv.stroke_seam(r_ch, m_ch, [(210, 154), (210, 189)], scale_rgb(pal["body_hi"], 0.80), 1.35)
    cv.stroke_seam(r_ch, m_ch, [(302, 154), (302, 189)], scale_rgb(pal["body_hi"], 0.80), 1.35)
    cv.fill_facet(r_ch, m_ch, [(220, 198), (233, 198), (227, 226), (214, 226)], pal["stencil"], opacity=0.92)
    cv.fill_facet(r_ch, m_ch, rect_pts(264.0, 206.0, 294.0, 211.5), pal["cavity"])
    cv.fill_facet(r_ch, m_ch, rect_pts(264.0, 218.0, 286.0, 223.0), scale_rgb(pal["body_mid"], 0.76))
    for lx0 in (220.0, 274.0):
        cv.fill_facet(r_ch, m_ch, rect_pts(lx0, 238.0, lx0 + 18.0, 243.5), pal["cavity"])

    # 6. Heavy Polyhedral Shoulder Pauldrons (fine #181A1D under-seam ONLY where overlapping chest!)
    p_hi = pal["sec_hi"] if livery_key == "RedWhiteMecha" else pal["body_hi"]
    p_mid = pal["sec_mid"] if livery_key == "RedWhiteMecha" else pal["body_mid"]
    p_low = pal["sec_low"] if livery_key == "RedWhiteMecha" else pal["body_low"]

    pauldron_r = [(126, 160), (172, 154), (176, 214), (118, 220), (116, 182)]
    r_pr, m_pr = cv.add_assembly(pauldron_r, p_mid, pal["sep"], sep_px=1.55, tier_val=1)
    cv.fill_facet(r_pr, m_pr, [(126, 160), (172, 154), (174, 180), (116, 182)], p_hi, tier_val=0)
    cv.fill_facet(r_pr, m_pr, [(118, 202), (175, 198), (176, 214), (118, 220)], p_low, tier_val=2)

    pauldron_l = [(340, 154), (386, 160), (398, 182), (394, 222), (336, 214)]
    r_pl, m_pl = cv.add_assembly(pauldron_l, p_mid, pal["sep"], sep_px=1.55, tier_val=1)
    cv.fill_facet(r_pl, m_pl, [(340, 154), (386, 160), (398, 182), (338, 180)], p_hi, tier_val=0)
    cv.fill_facet(r_pl, m_pl, [(337, 198), (395, 204), (394, 222), (336, 214)], p_low, tier_val=2)
    # Reinforced ordnance shoulder rib on Left/Howitzer shoulder (viewer-right, zero black outline)
    cv.fill_facet(r_pl, m_pl, [(350, 168), (384, 172), (384, 179), (350, 175)], pal["stencil"] if livery_key == "RedWhiteMecha" else p_low)

    # 7. Orthogonal Neck Ring & De-Toyed Cold Polyhedral Sensor Head (y = 86..162)
    r_nk, m_nk = cv.add_assembly(chamfer_rect(222.0, 146.0, 290.0, 168.0, 3.5), pal["chassis_low"], pal["sep"], sep_px=1.3)
    cv.fill_facet(r_nk, m_nk, rect_pts(234.0, 148.0, 278.0, 164.0), pal["chassis_mid"])
    cv.fill_facet(r_nk, m_nk, rect_pts(244.0, 156.0, 268.0, 162.0), pal["cavity"])

    # Flush ear comms pods (integrated cleanly behind head flanks)
    for ex0, ex1, e_col in ((197.0, 212.0, pal["sec_mid"]), (300.0, 315.0, pal["sec_low"])):
        r_ep, m_ep = cv.add_assembly(chamfer_rect(ex0, 114.0, ex1, 144.0, 2.5), e_col, sep_px=0.0)
        cv.fill_facet(r_ep, m_ep, rect_pts(ex0, 114.0, ex1, 123.0), pal["sec_hi"])

    head_pts = [
        (222, 86), (290, 86),
        (306, 106), (304, 146),
        (286, 160), (226, 160),
        (208, 146), (206, 106),
    ]
    r_hd, m_hd = cv.add_assembly(head_pts, pal["body_mid"], pal["sep"], sep_px=1.55, tier_val=1)
    # Polyhedral helmet facets (top crown + split angled stealth brow + cheek planes + chin slope)
    cv.fill_facet(r_hd, m_hd, [(222, 86), (290, 86), (304, 108), (208, 108)], pal["body_hi"], tier_val=0)
    cv.fill_facet(r_hd, m_hd, [(206, 108), (256, 108), (256, 123), (206, 121)], pal["body_mid_plus"], tier_val=3)
    cv.fill_facet(r_hd, m_hd, [(256, 108), (306, 108), (306, 121), (256, 123)], pal["body_mid"], tier_val=1)
    cv.fill_facet(r_hd, m_hd, [(280, 121), (306, 121), (304, 146), (286, 160), (274, 160)], pal["body_low"], tier_val=2)
    cv.fill_facet(r_hd, m_hd, [(208, 142), (304, 142), (286, 160), (226, 160)], pal["body_low"], tier_val=2)
    cv.stroke_seam(r_hd, m_hd, [(208, 122.0), (256, 123.5), (304, 122.0)], scale_rgb(pal["body_mid"], 0.76), 1.4)

    # DE-TOYED DEEP INK-COATED NARROW OPTICAL SLIT + OFFSET DUAL DARK APERTURE LENSES
    cv.fill_facet(r_hd, m_hd, chamfer_rect(214.0, 123.5, 298.0, 138.5, 2.0), pal["cavity"])
    # Left-center narrow armored periscope slit (deep ink-black + smoked coat + tiny muted slate glint)
    cv.fill_facet(r_hd, m_hd, rect_pts(218.0, 126.5, 265.0, 135.0), pal["optic_ink"])
    cv.fill_facet(r_hd, m_hd, rect_pts(219.0, 130.5, 264.0, 134.5), pal["optic_coat"])
    cv.fill_facet(r_hd, m_hd, [(220.0, 127.2), (231.0, 127.2), (228.5, 129.5), (220.0, 129.5)], pal["optic_glint"])
    # Armored sensor divider block + offset dual dark targeter lenses on right side
    cv.fill_facet(r_hd, m_hd, rect_pts(265.5, 124.0, 272.0, 138.0), pal["sec_low"])
    for lx, lr in ((279.0, 4.4), (290.5, 3.6)):
        cv.fill_circle_clipped(r_hd, m_hd, lx, 131.0, lr, pal["optic_ink"])
        cv.fill_circle_clipped(r_hd, m_hd, lx - 1.1, 129.8, 1.3, pal["optic_glint"])

    # Chin dark armored louver slit
    cv.fill_facet(r_hd, m_hd, rect_pts(240.0, 148.0, 272.0, 153.0), pal["cavity"])

    return cv


def render_tracked_sentry_north(pal: dict, livery_key: str) -> PolyCanvas:
    cv = PolyCanvas(512, 6)

    # 1. Left-rear matte blade antenna (viewer's LEFT in _north)
    r_ant, m_ant = cv.add_assembly(rect_pts(202.5, 62.0, 208.0, 124.0), pal["chassis_mid"], sep_px=0.0)
    cv.fill_facet(r_ant, m_ant, rect_pts(202.5, 62.0, 205.0, 124.0), pal["chassis_hi"])
    cv.fill_facet(r_ant, m_ant, rect_pts(202.0, 62.0, 208.5, 70.0), pal["gun_low"])

    # 2. Twin Heavy Track Pods (Rear)
    _draw_track_pod_v2_frontal(cv, 142.0, 282.0, 434.0, 72.0, pal, livery_key, side_sign=-1, is_south=False)
    _draw_track_pod_v2_frontal(cv, 370.0, 282.0, 434.0, 72.0, pal, livery_key, side_sign=+1, is_south=False)

    # 3. Rear Lower Hull Tub & Recessed Exhaust Louvers (ZERO bright red toy tail bulbs!)
    lower_rear = [
        (190, 282), (322, 282),
        (330, 348), (314, 412),
        (198, 412), (182, 348),
    ]
    r_lr, m_lr = cv.add_assembly(lower_rear, pal["sec_mid"], pal["sep"], sep_px=1.55, tier_val=1)
    cv.fill_facet(r_lr, m_lr, [(190, 282), (322, 282), (327, 326), (185, 326)], pal["sec_hi"], tier_val=0)
    cv.fill_facet(r_lr, m_lr, [(184, 368), (328, 368), (314, 412), (198, 412)], pal["sec_low"], tier_val=2)

    cv.fill_facet(r_lr, m_lr, chamfer_rect(218.0, 340.0, 294.0, 380.0, 3.0), pal["cavity"])
    for gy in (349.0, 360.0, 371.0):
        cv.fill_facet(r_lr, m_lr, rect_pts(224.0, gy - 1.8, 288.0, gy + 1.8), pal["chassis_low"])

    for tx in (208.0, 304.0):
        # Recessed military blackout slot instead of toy red bulb
        cv.fill_facet(r_lr, m_lr, rect_pts(tx - 7.0, 386.0, tx + 7.0, 392.0), pal["cavity"])
        cv.fill_facet(r_lr, m_lr, rect_pts(tx - 5.0, 387.8, tx + 5.0, 390.2), pal["chassis_mid"])
        r_lg, m_lg = cv.add_assembly(chamfer_rect(tx - 7.5, 402.0, tx + 7.5, 420.0, 2.5), pal["chassis_mid"], pal["sep"], sep_px=1.2)
        cv.fill_facet(r_lg, m_lg, rect_pts(tx - 7.5, 402.0, tx + 7.5, 408.0), pal["chassis_hi"])
        cv.fill_facet(r_lg, m_lg, rect_pts(tx - 3.0, 411.0, tx + 3.0, 416.0), pal["cavity"])

    # 4. Waist Slewing Ring & Orthogonal Rear Spine
    waist_pts = reg_ngon(256.0, 283.0, 66.0, 18.0, n=12, phase_deg=15.0)
    r_wst, m_wst = cv.add_assembly(waist_pts, pal["chassis_mid"], pal["sep"], sep_px=1.4)
    cv.fill_facet(r_wst, m_wst, rect_pts(188.0, 265.0, 268.0, 284.0), pal["chassis_hi"])
    cv.fill_facet(r_wst, m_wst, rect_pts(268.0, 280.0, 326.0, 302.0), pal["chassis_low"])

    r_abd, m_abd = cv.add_assembly([(196, 242), (316, 242), (305, 280), (207, 280)], pal["chassis_low"], sep_px=0.0)
    cv.fill_facet(r_abd, m_abd, rect_pts(238.0, 244.0, 274.0, 279.0), pal["chassis_mid"])

    for sx in (144.0, 368.0):
        r_gm, m_gm = cv.add_assembly(chamfer_rect(sx - 20.0, 206.0, sx + 20.0, 248.0, 4.5), pal["track_mid"], pal["sep"], sep_px=1.3)
        cv.fill_circle_clipped(r_gm, m_gm, sx, 229.0, 10.5, pal["chassis_mid"])
        cv.fill_circle_clipped(r_gm, m_gm, sx, 229.0, 4.8, pal["cavity"])

    # 5. Monolithic Back Carapace + Shoulder Pauldrons + Orthogonal Dorsal Reactor Pack
    back_pts = [
        (182, 152), (330, 152),
        (354, 178), (344, 238),
        (312, 256), (200, 256),
        (168, 238), (158, 178),
    ]
    r_bk, m_bk = cv.add_assembly(back_pts, pal["body_mid"], pal["sep"], sep_px=1.6, tier_val=1)
    cv.fill_facet(r_bk, m_bk, [(182, 152), (330, 152), (352, 184), (160, 184)], pal["body_hi"], tier_val=0)
    cv.fill_facet(r_bk, m_bk, [(168, 232), (344, 232), (312, 256), (200, 256)], pal["body_low"], tier_val=2)
    cv.apply_camo(r_bk, m_bk, pal, [
        ("sand", [(158, 166), (228, 152), (212, 224), (160, 232)]),
        ("dark", [(282, 152), (354, 176), (344, 238), (294, 220)]),
    ])

    p_hi = pal["sec_hi"] if livery_key == "RedWhiteMecha" else pal["body_hi"]
    p_mid = pal["sec_mid"] if livery_key == "RedWhiteMecha" else pal["body_mid"]
    p_low = pal["sec_low"] if livery_key == "RedWhiteMecha" else pal["body_low"]
    r_pl, m_pl = cv.add_assembly([(126, 160), (172, 154), (176, 214), (118, 222), (114, 182)], p_mid, pal["sep"], sep_px=1.55)
    cv.fill_facet(r_pl, m_pl, [(126, 160), (172, 154), (174, 180), (114, 182)], p_hi)
    cv.fill_facet(r_pl, m_pl, [(118, 202), (175, 198), (176, 214), (118, 222)], p_low)
    cv.fill_facet(r_pl, m_pl, [(128, 172), (162, 168), (162, 175), (128, 179)], pal["stencil"] if livery_key == "RedWhiteMecha" else p_low)

    r_pr, m_pr = cv.add_assembly([(340, 154), (386, 160), (396, 182), (394, 220), (336, 214)], p_mid, pal["sep"], sep_px=1.55)
    cv.fill_facet(r_pr, m_pr, [(340, 154), (386, 160), (396, 182), (338, 180)], p_hi)
    cv.fill_facet(r_pr, m_pr, [(337, 198), (395, 204), (394, 220), (336, 214)], p_low)

    # Dorsal Reactor Pack (clean polyhedral shell + orthogonal central spine lock + twin dark louver bays)
    pk_hi = pal["body_hi"] if livery_key == "RedWhiteMecha" else pal["sec_hi"]
    pk_mid = pal["body_mid"] if livery_key == "RedWhiteMecha" else pal["sec_mid"]
    pk_low = pal["body_low"] if livery_key == "RedWhiteMecha" else pal["sec_low"]
    r_pk, m_pk = cv.add_assembly(chamfer_rect(192.0, 168.0, 320.0, 260.0, 8.0), pk_mid, pal["sep"], sep_px=1.55)
    cv.fill_facet(r_pk, m_pk, rect_pts(192.0, 168.0, 320.0, 188.0), pk_hi)
    cv.fill_facet(r_pk, m_pk, rect_pts(192.0, 240.0, 320.0, 260.0), pk_low)

    for gx0 in (203.0, 277.0):
        cv.fill_facet(r_pk, m_pk, chamfer_rect(gx0, 184.0, gx0 + 32.0, 244.0, 2.5), pal["cavity"])
        for gy in (194.0, 206.0, 218.0, 230.0):
            cv.fill_facet(r_pk, m_pk, rect_pts(gx0 + 4.0, gy - 1.8, gx0 + 28.0, gy + 1.8), pal["chassis_low"])

    # Central orthogonal reactor core clamp (zero black outline!)
    clamp_col = pal["sec_mid"] if livery_key == "RedWhiteMecha" else pal["chassis_mid"]
    cv.fill_facet(r_pk, m_pk, chamfer_rect(243.0, 180.0, 269.0, 248.0, 2.5), clamp_col)
    cv.fill_facet(r_pk, m_pk, rect_pts(247.0, 184.0, 265.0, 196.0), pal["chassis_hi"])
    cv.fill_facet(r_pk, m_pk, rect_pts(253.5, 202.0, 258.5, 234.0), pal["stencil"])

    # 6. Neck & Polyhedral Rear Occiput Head (no red toy LED!)
    r_nk, m_nk = cv.add_assembly(chamfer_rect(222.0, 146.0, 290.0, 168.0, 3.5), pal["chassis_low"], pal["sep"], sep_px=1.3)
    cv.fill_facet(r_nk, m_nk, rect_pts(234.0, 148.0, 278.0, 162.0), pal["chassis_mid"])

    for ex0, ex1, e_col in ((197.0, 212.0, pal["sec_mid"]), (300.0, 315.0, pal["sec_low"])):
        cv.add_assembly(chamfer_rect(ex0, 114.0, ex1, 144.0, 2.5), e_col, sep_px=0.0)

    head_b = [(222, 86), (290, 86), (306, 106), (304, 148), (286, 160), (226, 160), (208, 148), (206, 106)]
    r_hb, m_hb = cv.add_assembly(head_b, pal["body_mid"], pal["sep"], sep_px=1.55)
    cv.fill_facet(r_hb, m_hb, [(222, 86), (290, 86), (304, 108), (208, 108)], pal["body_hi"])
    cv.fill_facet(r_hb, m_hb, [(208, 140), (304, 140), (286, 160), (226, 160)], pal["body_low"])
    cv.fill_facet(r_hb, m_hb, chamfer_rect(228.0, 121.0, 284.0, 136.0, 2.5), pal["cavity"])
    cv.fill_facet(r_hb, m_hb, rect_pts(234.0, 126.0, 278.0, 131.0), pal["chassis_mid"])

    return cv


def render_tracked_sentry_east(pal: dict, livery_key: str) -> PolyCanvas:
    """~48-deg RimWorld oblique side view facing +X (East), 1:1 height-aligned with _south & _north."""
    cv = PolyCanvas(512, 6)

    # 1. Far-side (North / Left) Track Assembly on far ground plane (depth_mul = 0.75)
    dm = 0.75
    fx0, fy0, fw, fh = 132.0, 274.0, 246.0, 114.0
    fx1, fy1 = fx0 + fw, fy0 + fh
    far_belt = [
        (fx0 + 18, fy0 + 22), (fx1 - 14, fy0 + 20),
        (fx1 + 4, fy0 + 50), (fx1 - 24, fy1),
        (fx0 + 24, fy1), (fx0 - 2, fy0 + 54),
    ]
    cv.add_assembly(far_belt, scale_rgb(pal["track_mid"], dm), pal["sep"], sep_px=0.0)

    f_hi = scale_rgb(pal["body_hi"] if livery_key == "RedWhiteMecha" else pal["sec_hi"], dm)
    f_mid = scale_rgb(pal["body_mid"] if livery_key == "RedWhiteMecha" else pal["sec_mid"], dm)
    far_fender = [(fx0 + 16, fy0 + 4), (fx1 - 16, fy0 + 4), (fx1 + 6, fy0 + 34), (fx0 - 2, fy0 + 34)]
    r_ff, m_ff = cv.add_assembly(far_fender, f_mid, pal["sep"], sep_px=1.2)
    cv.fill_facet(r_ff, m_ff, rect_pts(fx0, fy0 + 4, fx1, fy0 + 16), f_hi)
    apron_far = scale_rgb(pal["sec_mid"] if livery_key == "RedWhiteMecha" else pal["sec_low"], dm)
    cv.fill_facet(r_ff, m_ff, [(fx1 - 36, fy0 + 4), (fx1 - 16, fy0 + 4), (fx1 + 6, fy0 + 34), (fx1 - 26, fy0 + 34)], apron_far)

    # 2. Monolithic 3-Plane Lower Hull Tub (sloped front glacis +X, rear exhaust -X, ZERO toy bulbs!)
    hull_tub = [
        (118, 286), (144, 268), (344, 268),
        (394, 298), (398, 336), (370, 362),
        (126, 362), (108, 332),
    ]
    r_ht, m_ht = cv.add_assembly(hull_tub, pal["body_mid"], pal["sep"], sep_px=1.55, tier_val=1)
    cv.fill_facet(r_ht, m_ht, [(144, 268), (344, 268), (394, 298), (118, 298)], pal["body_hi"], tier_val=0)
    cv.fill_facet(r_ht, m_ht, [(344, 268), (394, 298), (398, 336), (350, 326)], pal["body_mid_plus"], tier_val=3)
    cv.fill_facet(r_ht, m_ht, [(108, 326), (398, 326), (370, 362), (126, 362)], pal["body_low"], tier_val=2)
    cv.stroke_seam(r_ht, m_ht, [(124, 326), (394, 326)], scale_rgb(pal["body_mid"], 0.78), 1.4)

    # Front gunmetal tow shackle & dark blackout slot (no amber bulb); rear exhaust louvers (no red bulb)
    r_fl, m_fl = cv.add_assembly(chamfer_rect(392.0, 324.0, 410.0, 344.0, 3.0), pal["chassis_mid"], pal["sep"], sep_px=1.2)
    cv.fill_facet(r_fl, m_fl, rect_pts(392.0, 324.0, 410.0, 331.0), pal["chassis_hi"])
    cv.fill_facet(r_ht, m_ht, rect_pts(372.0, 308.0, 386.0, 315.0), pal["cavity"])
    cv.fill_facet(r_ht, m_ht, rect_pts(118.0, 296.0, 142.0, 328.0), pal["cavity"])
    for gy in (304.0, 313.0, 322.0):
        cv.fill_facet(r_ht, m_ht, rect_pts(122.0, gy - 1.5, 138.0, gy + 1.5), pal["chassis_low"])

    # 3. Waist Slewing Ring & Orthogonal Hydraulic Abdomen
    waist_e = reg_ngon(252.0, 279.0, 68.0, 16.5, n=12, phase_deg=15.0)
    r_we, m_we = cv.add_assembly(waist_e, pal["chassis_mid"], pal["sep"], sep_px=1.4)
    cv.fill_facet(r_we, m_we, rect_pts(182.0, 262.0, 286.0, 279.0), pal["chassis_hi"])
    cv.fill_facet(r_we, m_we, rect_pts(252.0, 279.0, 322.0, 296.0), pal["chassis_low"])

    r_ab, m_ab = cv.add_assembly([(204, 238), (304, 238), (298, 278), (210, 278)], pal["chassis_low"], sep_px=0.0)
    cv.fill_facet(r_ab, m_ab, rect_pts(234.0, 240.0, 274.0, 276.0), pal["chassis_mid"])
    for ry in (250.0, 263.0):
        cv.fill_facet(r_ab, m_ab, rect_pts(214.0, ry, 290.0, ry + 4.5), pal["cavity"])

    # 4. Far-side (Left) Shoulder Pauldron peeking slightly forward
    p_hi = pal["sec_hi"] if livery_key == "RedWhiteMecha" else pal["body_hi"]
    p_mid = pal["sec_mid"] if livery_key == "RedWhiteMecha" else pal["body_mid"]
    p_low = pal["sec_low"] if livery_key == "RedWhiteMecha" else pal["body_low"]
    cv.add_assembly([(266, 154), (322, 158), (336, 186), (274, 194)], scale_rgb(p_mid, 0.78), pal["sep"], sep_px=1.2)

    # 5. Dorsal Reactor Backpack (-X) + Monolithic Polyhedral Side/Front Chest Carapace (+X, Molot mass!)
    pk_hi = pal["body_hi"] if livery_key == "RedWhiteMecha" else pal["sec_hi"]
    pk_mid = pal["body_mid"] if livery_key == "RedWhiteMecha" else pal["sec_mid"]
    pk_low = pal["body_low"] if livery_key == "RedWhiteMecha" else pal["sec_low"]
    pack_e = [(146, 168), (198, 164), (198, 252), (156, 252), (142, 236)]
    r_pk, m_pk = cv.add_assembly(pack_e, pk_mid, pal["sep"], sep_px=1.45)
    cv.fill_facet(r_pk, m_pk, rect_pts(142.0, 164.0, 198.0, 184.0), pk_hi)
    cv.fill_facet(r_pk, m_pk, rect_pts(142.0, 234.0, 198.0, 252.0), pk_low)
    cv.fill_facet(r_pk, m_pk, chamfer_rect(153.0, 184.0, 184.0, 236.0, 2.5), pal["cavity"])
    for gy in (193.0, 205.0, 217.0, 229.0):
        cv.fill_facet(r_pk, m_pk, rect_pts(157.0, gy - 1.8, 180.0, gy + 1.8), pal["chassis_low"])

    # Monolithic burly chest carapace (merged torso + prow into ONE unbroken polyhedral shell, ZERO internal black loops!)
    torso_e = [
        (194, 152), (306, 152),
        (346, 188), (348, 222),
        (326, 252), (194, 252),
    ]
    r_te, m_te = cv.add_assembly(torso_e, pal["body_mid"], pal["sep"], sep_px=1.6, tier_val=1)
    # Plane 1: Broad sloped upper chest glacis (y = 152..190)
    cv.fill_facet(r_te, m_te, [(194, 152), (306, 152), (346, 188), (288, 192), (194, 184)], pal["body_hi"], tier_val=0)
    # Plane 2: Forward ballistic prow face (+X, x = 288..348)
    cv.fill_facet(r_te, m_te, [(288, 192), (346, 188), (348, 222), (294, 232)], pal["body_mid_plus"], tier_val=3)
    # Plane 3: Under-chest tumblehome slope (y = 222..252)
    cv.fill_facet(r_te, m_te, [(194, 232), (294, 232), (348, 222), (326, 252), (194, 252)], pal["body_low"], tier_val=2)

    if livery_key == "RedWhiteMecha":
        cv.fill_facet(r_te, m_te, [(194, 152), (238, 152), (222, 182), (194, 182)], pal["sec_hi"])
        cv.fill_facet(r_te, m_te, [(294, 232), (348, 222), (332, 244), (292, 244)], pal["sec_low"])

    cv.apply_camo(r_te, m_te, pal, [
        ("dark", [(194, 160), (262, 152), (246, 218), (194, 226)]),
        ("sand", [(278, 172), (348, 188), (342, 246), (272, 236)]),
    ])
    cv.fill_facet(r_te, m_te, [(306, 198), (334, 200), (331, 208), (304, 206)], pal["stencil"], opacity=0.92)
    cv.fill_facet(r_te, m_te, rect_pts(302.0, 236.0, 322.0, 241.5), pal["cavity"])

    # Near-side Weapon Gimbal Hub & Polyhedral Shoulder Pauldron
    r_ge, m_ge = cv.add_assembly(chamfer_rect(222.0, 202.0, 274.0, 248.0, 5.5), pal["track_mid"], pal["sep"], sep_px=1.4)
    cv.fill_circle_clipped(r_ge, m_ge, 248.0, 226.0, 12.0, pal["chassis_mid"])
    cv.fill_circle_clipped(r_ge, m_ge, 248.0, 226.0, 5.2, pal["cavity"])

    near_pauldron = [(210, 164), (282, 162), (294, 188), (286, 212), (206, 212), (200, 186)]
    r_np, m_np = cv.add_assembly(near_pauldron, p_mid, pal["sep"], sep_px=1.6)
    cv.fill_facet(r_np, m_np, [(210, 164), (282, 162), (292, 184), (200, 186)], p_hi)
    cv.fill_facet(r_np, m_np, [(204, 198), (290, 198), (286, 212), (206, 212)], p_low)

    # 6. Matte Blade Antenna, Orthogonal Neck & De-Toyed Cold Polyhedral Sensor Head facing +X
    r_ant, m_ant = cv.add_assembly(rect_pts(204.0, 62.0, 209.5, 124.0), pal["chassis_mid"], sep_px=0.0)
    cv.fill_facet(r_ant, m_ant, rect_pts(204.0, 62.0, 206.5, 124.0), pal["chassis_hi"])
    cv.fill_facet(r_ant, m_ant, rect_pts(203.5, 62.0, 210.0, 70.0), pal["gun_low"])

    r_nk, m_nk = cv.add_assembly(chamfer_rect(226.0, 144.0, 286.0, 166.0, 3.5), pal["chassis_low"], pal["sep"], sep_px=1.3)
    cv.fill_facet(r_nk, m_nk, rect_pts(238.0, 146.0, 274.0, 160.0), pal["chassis_mid"])

    head_e = [
        (218, 86), (296, 86),
        (328, 110), (326, 144),
        (300, 158), (222, 158),
        (206, 142), (206, 106),
    ]
    r_he, m_he = cv.add_assembly(head_e, pal["body_mid"], pal["sep"], sep_px=1.55, tier_val=1)
    cv.fill_facet(r_he, m_he, [(218, 86), (296, 86), (324, 110), (206, 110)], pal["body_hi"], tier_val=0)
    cv.fill_facet(r_he, m_he, [(276, 110), (328, 110), (328, 122), (278, 123)], pal["body_mid_plus"], tier_val=3)
    cv.fill_facet(r_he, m_he, [(206, 140), (326, 140), (300, 158), (222, 158)], pal["body_low"], tier_val=2)

    # Flush side ear sensor blister (pure tonal plane + ~0.78x seam, zero closed black box!)
    cv.fill_facet(r_he, m_he, chamfer_rect(232.0, 114.0, 266.0, 142.0, 3.0), pal["sec_mid"])
    cv.fill_facet(r_he, m_he, rect_pts(232.0, 114.0, 266.0, 121.0), pal["sec_hi"])
    cv.fill_facet(r_he, m_he, rect_pts(240.0, 126.0, 258.0, 131.0), pal["cavity"])

    # De-toyed deep ink-coated narrow optical slit facing +X
    cv.fill_facet(r_he, m_he, [(284, 123.5), (326, 123.5), (325, 138.0), (284, 138.0)], pal["cavity"])
    cv.fill_facet(r_he, m_he, [(288, 126.5), (323, 126.5), (322, 135.0), (288, 135.0)], pal["optic_ink"])
    cv.fill_facet(r_he, m_he, [(289, 130.5), (322, 130.5), (321, 134.5), (289, 134.5)], pal["optic_coat"])
    cv.fill_facet(r_he, m_he, [(290, 127.2), (302, 127.2), (299, 129.5), (290, 129.5)], pal["optic_glint"])
    cv.fill_facet(r_he, m_he, rect_pts(306.0, 124.0, 310.5, 137.5), pal["sec_low"])

    # 7. Near-side (South / Right) Heavy Rockered Assault Caterpillar Track Bogie (y = 308..434)
    nx0, ny0, nw, nh = 110.0, 308.0, 274.0, 126.0
    nx1, ny1 = nx0 + nw, ny0 + nh

    near_belt = [
        (nx0 + 18, ny0 + 26), (nx1 - 14, ny0 + 24),
        (nx1 + 6, ny0 + 54), (nx1 - 26, ny1),
        (nx0 + 26, ny1), (nx0 - 4, ny0 + 58),
    ]
    r_nb, m_nb = cv.add_assembly(near_belt, pal["track_mid"], pal["sep"], sep_px=1.6)
    cv.fill_facet(r_nb, m_nb, rect_pts(nx0, ny0 + 24, nx1, ny0 + 44), pal["track_hi"])
    cv.fill_facet(r_nb, m_nb, rect_pts(nx0, ny1 - 14, nx1, ny1), pal["track_low"])

    for gx in np.linspace(nx0 + 32.0, nx1 - 42.0, 7):
        cv.add_assembly(rect_pts(gx, ny1 - 2.5, gx + 10.5, ny1 + 3.5), pal["track_low"], sep_px=0.0)

    # Recessed dark suspension bay + orthogonal torsion bogie beam + clean flat-shaded roadwheels
    bay = [(nx0 + 18, ny0 + 48), (nx1 - 18, ny0 + 46), (nx1 - 32, ny1 - 11), (nx0 + 32, ny1 - 11)]
    cv.fill_facet(r_nb, m_nb, bay, pal["cavity"])
    cv.fill_facet(r_nb, m_nb, chamfer_rect(nx0 + 34.0, ny0 + 62.0, nx1 - 34.0, ny1 - 24.0, 3.0), pal["chassis_low"])
    cv.fill_facet(r_nb, m_nb, rect_pts(nx0 + 38.0, ny0 + 64.0, nx1 - 38.0, ny0 + 72.0), pal["chassis_mid"])

    wheels = [
        (nx0 + 30.0, ny0 + 58.0, 13.0),
        (nx1 - 30.0, ny0 + 55.0, 14.0),
        (nx0 + 74.0, ny1 - 22.0, 11.8),
        (nx0 + 137.0, ny1 - 22.0, 11.8),
        (nx0 + 200.0, ny1 - 22.0, 11.8),
    ]
    for wx, wy, wr in wheels:
        cv.fill_circle_clipped(r_nb, m_nb, wx, wy, wr, pal["chassis_low"])
        cv.fill_circle_clipped(r_nb, m_nb, wx, wy - 0.8, wr * 0.68, pal["chassis_mid"])
        cv.fill_circle_clipped(r_nb, m_nb, wx, wy, wr * 0.30, pal["cavity"])

    # Monolithic 3-plane Side-Skirt Track Fender (zero closed black box around front mudguard cap!)
    near_fender = [
        (nx0 + 16, ny0 + 2), (nx1 - 16, ny0 + 2),
        (nx1 + 8, ny0 + 34), (nx1 - 4, ny0 + 44),
        (nx0 + 6, ny0 + 44), (nx0 - 4, ny0 + 32),
    ]
    nf_hi = pal["body_hi"] if livery_key == "RedWhiteMecha" else pal["sec_hi"]
    nf_mid = pal["body_mid"] if livery_key == "RedWhiteMecha" else pal["sec_mid"]
    nf_low = pal["body_low"] if livery_key == "RedWhiteMecha" else pal["sec_low"]
    r_nf, m_nf = cv.add_assembly(near_fender, nf_mid, pal["sep"], sep_px=1.55, tier_val=1)
    cv.fill_facet(r_nf, m_nf, [(nx0 + 16, ny0 + 2), (nx1 - 16, ny0 + 2), (nx1 + 4, ny0 + 18), (nx0, ny0 + 18)], nf_hi, tier_val=0)
    cv.fill_facet(r_nf, m_nf, rect_pts(nx0 - 4, ny0 + 34, nx1 + 8, ny0 + 44), nf_low, tier_val=2)

    cv.apply_camo(r_nf, m_nf, pal, [
        ("dark", [(nx0 + 54, ny0), (nx0 + 132, ny0), (nx0 + 114, ny0 + 46), (nx0 + 38, ny0 + 46)]),
        ("sand", [(nx0 + 168, ny0), (nx0 + 228, ny0), (nx0 + 212, ny0 + 46), (nx0 + 152, ny0 + 46)]),
    ])
    cap_col = pal["sec_mid"] if livery_key == "RedWhiteMecha" else nf_low
    cv.fill_facet(
        r_nf, m_nf,
        [(nx1 - 42, ny0 + 2), (nx1 - 16, ny0 + 2), (nx1 + 8, ny0 + 34), (nx1 - 4, ny0 + 44), (nx1 - 34, ny0 + 44)],
        cap_col,
    )
    cv.stroke_seam(r_nf, m_nf, [(nx1 - 42, ny0 + 4), (nx1 - 34, ny0 + 43)], scale_rgb(nf_mid, 0.76), 1.4)

    return cv


# ===========================================================================
# GROUP 2: Standalone Universal Mech Weapons V2 (1024x1024 @ 4x SSAA -> 512 & 1024)
#   100% self-contained silhouettes, zero cutouts/notches, ZTZ100 + MechAMR style!
# ===========================================================================
def render_left_howitzer_v2(pal: dict, livery_key: str) -> PolyCanvas:
    """57mm Mechanoid Short-Recoil Assault Howitzer (1024 design space @ 4x SSAA = 4096x4096)."""
    cv = PolyCanvas(1024, 4)
    cy = 492.0  # -> 246.0 in 512px space

    # 1. Underslung Heavy 6-Round Ordnance Box/Drum Cassette (x = 332..540, y = 554..718)
    mag_pts = [
        (334, 552), (538, 552),
        (544, 578), (530, 698),
        (506, 718), (360, 718),
        (338, 696), (328, 578),
    ]
    r_mag, m_mag = cv.add_assembly(mag_pts, pal["sec_mid"], pal["sep"], sep_px=0.0, tier_val=1)
    # Right forward lit chamfer + left shadow chamfer + darker top feed collar + heavy bottom bumper
    cv.fill_facet(r_mag, m_mag, [(506, 552), (544, 578), (530, 698), (496, 718)], pal["sec_hi"], tier_val=0)
    cv.fill_facet(r_mag, m_mag, [(328, 578), (366, 552), (374, 718), (338, 696)], pal["sec_low"], tier_val=2)
    cv.fill_facet(r_mag, m_mag, rect_pts(328.0, 552.0, 544.0, 580.0), pal["chassis_low"])
    cv.stroke_seam(r_mag, m_mag, [(330, 580), (542, 580)], scale_rgb(pal["sec_mid"], 0.76), 2.4)
    # 3 bold un-outlined stamped drum ribs (exact bullpup_amr_family.py technique!)
    for rx in (384.0, 434.0, 484.0):
        cv.fill_facet(r_mag, m_mag, rect_pts(rx - 12.0, 594.0, rx + 12.0, 676.0), scale_rgb(pal["sec_low"], 0.86))
        cv.fill_facet(r_mag, m_mag, rect_pts(rx + 7.0, 594.0, rx + 12.0, 676.0), scale_rgb(pal["sec_mid"], 1.09))
    cv.fill_facet(r_mag, m_mag, rect_pts(334.0, 682.0, 536.0, 696.0), pal["ordnance_band"], opacity=0.92)
    cv.fill_facet(r_mag, m_mag, rect_pts(336.0, 698.0, 532.0, 718.0), pal["gun_low"])

    # 2. Rear 30% Staggered Orthogonal Breech, Hydraulic Buffer & Trunnion Column (ZTZ100 + Integrated_20mm DNA!)
    # Rear hydraulic recoil buffer cylinder (x = 80..172) + stepped end cap (NO white plastic rim!)
    cv.add_matte_cylinder_h(
        80.0, 174.0, cy - 14.0, 25.0, 26.5,
        pal["gun_hi"], pal["gun_mid"], pal["gun_low"], sep_px=0.0,
    )
    r_cap, m_cap = cv.add_assembly(machined_box(76.0, cy - 34.0, 96.0, cy + 6.0, 4.0, 0.0, 0.0, 4.0), pal["gun_low"], sep_px=0.0)
    cv.fill_facet(r_cap, m_cap, rect_pts(76.0, cy - 34.0, 96.0, cy - 22.0), pal["gun_mid"])

    # Lower rear solenoid firing & power bus block (x = 98..174)
    r_sol, m_sol = cv.add_assembly(machined_box(98.0, cy + 16.0, 174.0, cy + 58.0, 4.0, 0.0, 0.0, 6.0), pal["chassis_mid"], sep_px=0.0)
    cv.fill_facet(r_sol, m_sol, rect_pts(98.0, cy + 44.0, 174.0, cy + 58.0), pal["chassis_low"])
    cv.fill_facet(r_sol, m_sol, rect_pts(112.0, cy + 31.0, 160.0, cy + 39.0), pal["cavity"])

    # Vertical stepped breech block & trunnion mounting column (x = 170..278)
    breech_tail = [
        (170, cy - 64), (212, cy - 64), (212, cy - 76), (278, cy - 76),
        (278, cy + 76), (212, cy + 76), (212, cy + 66), (170, cy + 66),
    ]
    r_bt, m_bt = cv.add_assembly(breech_tail, pal["chassis_mid"], sep_px=0.0)
    cv.fill_facet(r_bt, m_bt, rect_pts(170.0, cy - 64.0, 212.0, cy + 66.0), pal["chassis_low"])
    cv.fill_facet(r_bt, m_bt, rect_pts(178.0, cy - 42.0, 204.0, cy + 18.0), pal["chassis_mid"])
    cv.fill_facet(r_bt, m_bt, rect_pts(182.0, cy + 26.0, 204.0, cy + 46.0), pal["cavity"])
    cv.fill_facet(r_bt, m_bt, rect_pts(212.0, cy - 76.0, 278.0, cy - 56.0), pal["chassis_hi"])
    cv.fill_facet(r_bt, m_bt, rect_pts(212.0, cy + 54.0, 278.0, cy + 76.0), pal["gun_low"])
    cv.stroke_seam(r_bt, m_bt, [(212, cy - 64), (212, cy + 66)], pal["cavity"], 2.8)
    # ZTZ100-style machined steel trunnion coupling disc + diagonal locking slot (pivot = 244, 492 -> 122, 246 in 512px)
    cv.fill_circle_clipped(r_bt, m_bt, 245.0, cy, 23.0, pal["chassis_hi"])
    cv.stroke_seam(r_bt, m_bt, [(230.0, cy + 15.0), (260.0, cy - 15.0)], pal["chassis_low"], 6.5)

    # 3. Under-Barrel Recoil Sleigh Cradle & Front Yoke Support (x = 548..792)
    cradle_pts = [
        (546, 548), (792, 548), (798, 558),
        (766, 584), (566, 584), (546, 568),
    ]
    r_crd, m_crd = cv.add_assembly(cradle_pts, pal["chassis_mid"], pal["sep"], sep_px=2.6)
    cv.fill_facet(r_crd, m_crd, rect_pts(546.0, 570.0, 798.0, 584.0), pal["chassis_low"])
    # Deep charcoal recessed truss slot (crisp truss look without clogging at small zoom)
    cv.fill_facet(r_crd, m_crd, [(612, 554), (748, 554), (734, 569), (612, 569)], pal["cavity"])

    # 4. Heavy Stepped Matte 57mm Barrel + Massive Double-Baffle Artillery Muzzle Brake (x = 602..994)
    # Rear heavy barrel section + stepped forward tube (matte gunmetal, ZERO white edge trim!)
    r_b1, m_b1 = cv.add_matte_cylinder_h(
        602.0, 790.0, cy, 33.0, 31.5,
        pal["gun_hi"], pal["gun_mid"], pal["gun_low"], sep_px=0.0,
    )
    r_b2, m_b2 = cv.add_matte_cylinder_h(
        788.0, 888.0, cy, 28.5, 27.0,
        pal["gun_hi"], pal["gun_mid"], pal["gun_low"], sep_px=0.0,
    )
    cv.stroke_seam(r_b1, m_b1, [(788.0, cy - 32.0), (788.0, cy + 32.0)], scale_rgb(pal["gun_low"], 0.78), 3.2)
    cv.fill_facet(r_b2, m_b2, rect_pts(802.0, cy - 3.5, 874.0, cy + 3.0), pal["gun_low"])

    # Massive angular double-baffle artillery muzzle brake (x = 884..994, height = 126px in 1024 -> 63px in 512)
    brake_pts = [
        (884, cy - 48), (908, cy - 63), (982, cy - 63), (994, cy - 47),
        (994, cy + 47), (982, cy + 63), (908, cy + 63), (884, cy + 48),
    ]
    r_mb, m_mb = cv.add_assembly(brake_pts, pal["gun_mid"], pal["sep"], sep_px=2.8)
    cv.fill_facet(r_mb, m_mb, [(884, cy - 48), (908, cy - 63), (982, cy - 63), (994, cy - 47), (994, cy - 34), (884, cy - 30)], pal["gun_hi"])
    cv.fill_facet(r_mb, m_mb, [(884, cy + 30), (994, cy + 34), (994, cy + 47), (982, cy + 63), (908, cy + 63), (884, cy + 48)], pal["gun_low"])
    for bx0 in (908.0, 948.0):
        baffle = [(bx0 + 4.0, cy - 36.0), (bx0 + 25.0, cy - 36.0), (bx0 + 20.0, cy + 36.0), (bx0 - 1.0, cy + 36.0)]
        cv.fill_facet(r_mb, m_mb, baffle, pal["cavity"])

    # 5. Over-Barrel Polygonal Hydropneumatic Recuperator + Front Barrel Yoke Collar (x = 600..788)
    recup_pts = [(600, 404), (776, 408), (788, 420), (788, 458), (600, 458)]
    r_rc, m_rc = cv.add_assembly(recup_pts, pal["body_mid"], pal["sep"], sep_px=2.6, tier_val=1)
    cv.fill_facet(r_rc, m_rc, [(600, 404), (776, 408), (788, 420), (600, 420)], pal["body_hi"], tier_val=0)
    cv.fill_facet(r_rc, m_rc, rect_pts(600.0, 444.0, 788.0, 458.0), pal["body_low"], tier_val=2)
    cv.fill_facet(r_rc, m_rc, rect_pts(636.0, 425.0, 732.0, 435.0), pal["ordnance_band"], opacity=0.90)

    # Machined front barrel yoke tying recuperator, barrel, and recoil sleigh
    yoke_pts = machined_box(742.0, 402.0, 776.0, 554.0, 3.0, 4.5, 4.5, 3.0)
    r_yk, m_yk = cv.add_assembly(yoke_pts, pal["chassis_mid"], pal["sep"], sep_px=2.8)
    cv.fill_facet(r_yk, m_yk, rect_pts(742.0, 402.0, 776.0, 424.0), pal["chassis_hi"])
    cv.fill_facet(r_yk, m_yk, rect_pts(742.0, 532.0, 776.0, 554.0), pal["chassis_low"])
    cv.stroke_seam(r_yk, m_yk, [(746, 458), (772, 458)], pal["cavity"], 2.6)
    cv.fill_facet(r_yk, m_yk, rect_pts(753.0, 478.0, 765.0, 506.0), pal["cavity"])

    # 6. Main 70% Polyhedral Artillery Receiver Housing (x = 276..608, y = 400..562; ZERO internal black boxes!)
    recv_pts = [
        (276, 412), (304, 400), (576, 400), (608, 418),
        (608, 544), (582, 562), (296, 562), (276, 546),
    ]
    r_rv, m_rv = cv.add_assembly(recv_pts, pal["body_mid"], pal["sep"], sep_px=3.0, tier_val=1)
    # 3 clean flat polyhedral planes (top sloped deck, wide flat side, lower angled bevel)
    cv.fill_facet(r_rv, m_rv, [(276, 412), (304, 400), (576, 400), (608, 418), (608, 434), (276, 434)], pal["body_hi"], tier_val=0)
    cv.fill_facet(r_rv, m_rv, [(276, 530), (608, 530), (608, 544), (582, 562), (296, 562), (276, 546)], pal["body_low"], tier_val=2)

    if livery_key == "RedWhiteMecha":
        cv.fill_facet(r_rv, m_rv, [(276, 412), (336, 400), (320, 434), (276, 434)], pal["sec_hi"])

    cv.apply_camo(r_rv, m_rv, pal, [
        ("dark", [(278, 418), (424, 400), (398, 524), (278, 512)]),
        ("sand", [(466, 400), (606, 428), (592, 548), (484, 526)]),
    ])

    # Same-layer stencil stripe, ~0.78x bulkhead seam, and 3 ZTZ100-style lower vent louvres
    cv.fill_facet(r_rv, m_rv, [(298, 446), (316, 446), (308, 518), (290, 518)], pal["stencil"], opacity=0.92)
    cv.stroke_seam(r_rv, m_rv, [(556, 404), (556, 558)], scale_rgb(pal["body_mid"], 0.78), 2.6)
    for lx in (314.0, 332.0, 350.0):
        cv.stroke_seam(r_rv, m_rv, [(lx, 536), (lx + 7.0, 552)], pal["cavity"], 4.2)

    # Artillery breech sliding wedge & dark charcoal ejection port (bullpup_amr_family bolt style!)
    cv.fill_facet(r_rv, m_rv, machined_box(366.0, 456.0, 524.0, 510.0, 3.0, 3.0, 3.0, 3.0), pal["cavity"])
    cv.fill_facet(r_rv, m_rv, rect_pts(376.0, 468.0, 512.0, 504.0), pal["bolt_steel"])
    cv.fill_facet(r_rv, m_rv, rect_pts(376.0, 468.0, 512.0, 475.0), scale_rgb(pal["bolt_steel"], 1.10))
    for fx in (410.0, 448.0, 484.0):
        cv.fill_facet(r_rv, m_rv, [(fx - 4, 504), (fx + 5, 468), (fx + 12, 468), (fx + 3, 504)], pal["gun_low"])

    # 7. Sleek Top Ballistic Rangefinder / FCS Bridge (deep ink-coated dark lens, zero neon!)
    r_br, m_br = cv.add_assembly(rect_pts(314.0, 386.0, 522.0, 402.0), pal["chassis_low"], pal["sep"], sep_px=2.4)
    cv.fill_facet(r_br, m_br, rect_pts(338.0, 392.0, 446.0, 401.0), pal["cavity"])

    fcs_pts = [(342, 354), (362, 344), (496, 344), (512, 358), (512, 388), (342, 388)]
    fcs_col = pal["sec_mid"] if livery_key != "RedWhiteMecha" else pal["chassis_mid"]
    r_fc, m_fc = cv.add_assembly(fcs_pts, fcs_col, pal["sep"], sep_px=2.6)
    cv.fill_facet(r_fc, m_fc, [(342, 354), (362, 344), (496, 344), (508, 355), (342, 355)], scale_rgb(fcs_col, 1.16))
    cv.fill_facet(r_fc, m_fc, rect_pts(484.0, 353.0, 511.0, 381.0), pal["cavity"])
    cv.fill_facet(r_fc, m_fc, rect_pts(488.0, 356.0, 509.0, 378.0), pal["optic_ink"])
    cv.fill_facet(r_fc, m_fc, rect_pts(490.0, 358.0, 503.0, 364.0), pal["optic_glint"])

    return cv


def render_right_smg_v2(pal: dict, livery_key: str) -> PolyCanvas:
    """Mechanoid Compact High-ROF Heavy SMG / PDW (1024 design space @ 4x SSAA = 4096x4096)."""
    cv = PolyCanvas(1024, 4)
    cy = 492.0  # -> 246.0 in 512px space

    # 1. Forward-Raked Extended Quad-Stack Steel Magazine (x = 494..612, y = 538..726)
    mag_pts = [
        (494, 536), (576, 536),
        (614, 706), (596, 724),
        (536, 724), (522, 704),
    ]
    r_mg, m_mg = cv.add_assembly(mag_pts, pal["track_hi"], pal["sep"], sep_px=0.0)
    cv.fill_facet(r_mg, m_mg, [(558, 536), (576, 536), (614, 706), (594, 718)], pal["chassis_mid"])
    cv.fill_facet(r_mg, m_mg, [(494, 536), (514, 536), (546, 718), (522, 704)], pal["track_low"])
    cv.fill_facet(r_mg, m_mg, rect_pts(490.0, 536.0, 582.0, 560.0), pal["track_mid"])
    # 2 clean un-outlined longitudinal stamped ribs
    for off_x in (518.0, 546.0):
        rib = [(off_x, 574), (off_x + 15, 574), (off_x + 44, 694), (off_x + 29, 694)]
        cv.fill_facet(r_mg, m_mg, rib, pal["track_low"])
        hi_r = [(off_x + 11, 574), (off_x + 15, 574), (off_x + 44, 694), (off_x + 40, 694)]
        cv.fill_facet(r_mg, m_mg, hi_r, pal["chassis_mid"])
    # Matte gunmetal magazine floorplate + subdued witness mark
    cv.fill_facet(r_mg, m_mg, [(522, 702), (612, 702), (614, 724), (534, 724)], pal["gun_low"])
    cv.fill_facet(r_mg, m_mg, [(546, 708), (592, 708), (594, 715), (548, 715)], pal["stencil"], opacity=0.88)

    # 2. Rear 30% Staggered Servo-Trunnion & Recoil Buffer Tail (x = 186..312, Integrated_127mm family DNA!)
    cv.add_matte_cylinder_h(
        188.0, 270.0, cy - 10.0, 20.0, 21.5,
        pal["gun_hi"], pal["gun_mid"], pal["gun_low"], sep_px=0.0,
    )
    cv.add_assembly(machined_box(184.0, cy - 26.0, 200.0, cy + 6.0, 3.0, 0.0, 0.0, 3.0), pal["gun_low"], sep_px=0.0)

    r_sl, m_sl = cv.add_assembly(machined_box(202.0, cy + 14.0, 270.0, cy + 48.0, 3.0, 0.0, 0.0, 5.0), pal["chassis_mid"], sep_px=0.0)
    cv.fill_facet(r_sl, m_sl, rect_pts(202.0, cy + 36.0, 270.0, cy + 48.0), pal["chassis_low"])
    cv.fill_facet(r_sl, m_sl, rect_pts(214.0, cy + 25.0, 256.0, cy + 32.0), pal["cavity"])

    r_bp, m_bp = cv.add_assembly(machined_box(268.0, cy - 60.0, 312.0, cy + 58.0, 4.0, 2.0, 2.0, 4.0), pal["chassis_low"], sep_px=0.0)
    cv.fill_facet(r_bp, m_bp, rect_pts(268.0, cy - 60.0, 312.0, cy - 42.0), pal["chassis_mid"])
    cv.fill_circle_clipped(r_bp, m_bp, 290.0, cy, 16.5, pal["chassis_hi"])
    cv.fill_circle_clipped(r_bp, m_bp, 290.0, cy, 6.5, pal["cavity"])

    # 3. Compact Stepped SMG Barrel & Linear Slotted Flash Suppressor (x = 828..954)
    cv.add_matte_cylinder_h(
        826.0, 902.0, cy - 6.0, 17.5, 16.5,
        pal["gun_hi"], pal["gun_mid"], pal["gun_low"], sep_px=0.0,
    )
    fh_pts = machined_box(898.0, cy - 26.0, 956.0, cy + 14.0, 2.5, 5.0, 5.0, 2.5)
    r_fh, m_fh = cv.add_assembly(fh_pts, pal["chassis_mid"], pal["sep"], sep_px=2.6)
    cv.fill_facet(r_fh, m_fh, rect_pts(898.0, cy - 26.0, 956.0, cy - 14.0), pal["chassis_hi"])
    cv.fill_facet(r_fh, m_fh, rect_pts(898.0, cy + 2.0, 956.0, cy + 14.0), pal["gun_low"])
    for fx in (914.0, 934.0):
        cv.fill_facet(r_fh, m_fh, rect_pts(fx, cy - 14.0, fx + 10.0, cy + 2.0), pal["cavity"])

    # 4. Slotted Milled Barrel Shroud & Integrated Handstop (x = 670..830, 3 bold horizontal lightening slots!)
    shroud_pts = [
        (670, cy - 48), (822, cy - 45), (832, cy - 32),
        (832, cy + 28), (796, cy + 48), (670, cy + 32),
    ]
    sh_hi = pal["sec_hi"] if livery_key == "RedWhiteMecha" else pal["body_hi"]
    sh_mid = pal["sec_mid"] if livery_key == "RedWhiteMecha" else pal["body_mid"]
    sh_low = pal["sec_low"] if livery_key == "RedWhiteMecha" else pal["body_low"]
    r_sh, m_sh = cv.add_assembly(shroud_pts, sh_mid, pal["sep"], sep_px=2.6)
    cv.fill_facet(r_sh, m_sh, [(670, cy - 48), (822, cy - 45), (832, cy - 32), (670, cy - 28)], sh_hi)
    cv.fill_facet(r_sh, m_sh, [(670, cy + 14), (832, cy + 14), (832, cy + 28), (796, cy + 48), (670, cy + 32)], sh_low)
    # Barrel nut collar band at rear of shroud (~0.78x seam, zero closed black loop!)
    cv.fill_facet(r_sh, m_sh, rect_pts(670.0, cy - 48.0, 690.0, cy + 34.0), pal["gun_mid"])
    cv.stroke_seam(r_sh, m_sh, [(690, cy - 46), (690, cy + 33)], pal["cavity"], 2.4)
    for vx in (708.0, 748.0, 788.0):
        cv.fill_facet(r_sh, m_sh, rect_pts(vx, cy - 18.0, vx + 24.0, cy - 4.0), pal["cavity"])

    # 5. Monolithic Milled Upper & Lower Receiver Assembly (x = 310..672, ZERO internal black loop between upper/lower!)
    recv_pts = [
        (310, cy - 54), (334, cy - 64), (660, cy - 64), (672, cy - 48),
        (672, cy + 12), (604, cy + 12), (590, cy + 62), (480, cy + 62),
        (450, cy + 44), (310, cy + 44),
    ]
    r_rc, m_rc = cv.add_assembly(recv_pts, pal["body_mid"], pal["sep"], sep_px=3.0, tier_val=1)
    # Upper receiver top deck lit facet
    cv.fill_facet(r_rc, m_rc, [(310, cy - 54), (334, cy - 64), (660, cy - 64), (672, cy - 48), (672, cy - 40), (310, cy - 40)], pal["body_hi"], tier_val=0)
    # Lower receiver & magwell block (flush tonal division + ~0.78x parting seam, zero black loop!)
    cv.fill_facet(r_rc, m_rc, rect_pts(310.0, cy + 6.0, 614.0, cy + 64.0), pal["sec_mid"], tier_val=2)
    cv.fill_facet(r_rc, m_rc, rect_pts(310.0, cy + 32.0, 614.0, cy + 64.0), pal["sec_low"], tier_val=2)

    cv.apply_camo(r_rc, m_rc, pal, [
        ("dark", [(314, cy - 64), (446, cy - 64), (424, cy + 6), (314, cy + 6)]),
        ("sand", [(504, cy - 64), (656, cy - 64), (640, cy + 6), (488, cy + 6)]),
    ])
    cv.stroke_seam(r_rc, m_rc, [(312, cy + 6), (604, cy + 6)], scale_rgb(pal["sec_low"], 0.78), 2.6)
    for px in (338.0, 566.0):
        cv.fill_circle_clipped(r_rc, m_rc, px, cy + 22.0, 4.8, pal["chassis_low"])

    # Ejection port + machined bolt carrier + charging handle track
    cv.fill_facet(r_rc, m_rc, machined_box(448.0, cy - 32.0, 574.0, cy - 10.0, 2.5, 2.5, 2.5, 2.5), pal["cavity"])
    cv.fill_facet(r_rc, m_rc, rect_pts(456.0, cy - 27.0, 542.0, cy - 12.0), pal["bolt_steel"])
    cv.fill_facet(r_rc, m_rc, rect_pts(574.0, cy - 23.0, 636.0, cy - 17.0), pal["cavity"])
    cv.fill_facet(r_rc, m_rc, rect_pts(616.0, cy - 28.0, 634.0, cy - 12.0), pal["gun_low"])
    cv.fill_facet(r_rc, m_rc, [(334, cy - 36), (350, cy - 36), (344, cy - 6), (328, cy - 6)], pal["stencil"], opacity=0.92)

    # 6. Low-Profile Micro-FCS / Reflex Sight Housing (deep ink-coated dark lens, zero neon!)
    optic_pts = [(384, cy - 92), (404, cy - 104), (498, cy - 104), (514, cy - 88), (514, cy - 63), (384, cy - 63)]
    opt_col = pal["chassis_mid"] if livery_key == "RedWhiteMecha" else pal["sec_mid"]
    r_op, m_op = cv.add_assembly(optic_pts, opt_col, pal["sep"], sep_px=2.5)
    cv.fill_facet(r_op, m_op, [(384, cy - 92), (404, cy - 104), (498, cy - 104), (510, cy - 91), (384, cy - 91)], scale_rgb(opt_col, 1.16))
    cv.fill_facet(r_op, m_op, rect_pts(488.0, cy - 95.0, 513.0, cy - 70.0), pal["cavity"])
    cv.fill_facet(r_op, m_op, rect_pts(492.0, cy - 92.0, 511.0, cy - 73.0), pal["optic_ink"])
    cv.fill_facet(r_op, m_op, rect_pts(494.0, cy - 90.0, 505.0, cy - 84.0), pal["optic_glint"])

    return cv


# ===========================================================================
# Multi-Weapon Assembled Composites (RimWorld DrawEquipmentAiming Parity)
# ===========================================================================
def place_weapon_layer(
    canvas: Image.Image,
    weapon_512: Image.Image,
    anchor_xy: Tuple[float, float],
    scale_ratio: float,
    rimworld_aim_deg: float,
    pivot_in_512: Tuple[float, float],
) -> None:
    ang = rimworld_aim_deg % 360.0
    src = weapon_512
    px, py = pivot_in_512
    if 180.0 < ang < 360.0:
        src = weapon_512.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        py = 512.0 - py

    nw = max(1, int(round(512 * scale_ratio)))
    src_s = src.resize((nw, nw), Image.Resampling.LANCZOS)
    spx, spy = px * scale_ratio, py * scale_ratio

    rad_max = int(math.ceil(max(spx, nw - spx, spy, nw - spy))) + 4
    box_sz = rad_max * 2
    padded = Image.new("RGBA", (box_sz, box_sz), (0, 0, 0, 0))
    padded.alpha_composite(src_s, (int(round(rad_max - spx)), int(round(rad_max - spy))))

    pil_ccw = 90.0 - ang
    rot = padded.rotate(pil_ccw, resample=Image.Resampling.BICUBIC, expand=False)
    ax, ay = anchor_xy
    canvas.alpha_composite(rot, (int(round(ax - rad_max)), int(round(ay - rad_max))))


def composite_tracked_sentry_equipped(
    body_map: Dict[str, Image.Image],
    howitzer_512: Image.Image,
    smg_512: Image.Image,
    pose: str,
) -> Image.Image:
    C = 700
    ox = (C - 512) // 2
    oy = (C - 512) // 2
    out = Image.new("RGBA", (C, C), (0, 0, 0, 0))

    s_how = 1.46 / 1.65
    s_smg = 1.12 / 1.65
    piv_how = (122.0, 246.0)
    piv_smg = (145.0, 246.0)

    if pose == "east":
        body = body_map["east"]
        place_weapon_layer(out, howitzer_512, (ox + 296.0, oy + 210.0), s_how, 89.0, piv_how)
        out.alpha_composite(body, (ox, oy))
        place_weapon_layer(out, smg_512, (ox + 248.0, oy + 236.0), s_smg, 91.0, piv_smg)
    elif pose == "west":
        body = body_map["east"].transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        place_weapon_layer(out, smg_512, (ox + 512.0 - 296.0, oy + 212.0), s_smg, 271.0, piv_smg)
        out.alpha_composite(body, (ox, oy))
        place_weapon_layer(out, howitzer_512, (ox + 512.0 - 248.0, oy + 232.0), s_how, 269.0, piv_how)
    elif pose == "south":
        body = body_map["south"]
        out.alpha_composite(body, (ox, oy))
        place_weapon_layer(out, smg_512, (ox + 140.0, oy + 230.0), s_smg, 204.0, piv_smg)
        place_weapon_layer(out, howitzer_512, (ox + 372.0, oy + 226.0), s_how, 156.0, piv_how)
    elif pose == "north":
        body = body_map["north"]
        place_weapon_layer(out, howitzer_512, (ox + 134.0, oy + 248.0), s_how, 346.0, piv_how)
        place_weapon_layer(out, smg_512, (ox + 378.0, oy + 252.0), s_smg, 14.0, piv_smg)
        out.alpha_composite(body, (ox, oy))
    elif pose == "combat_se":
        body = body_map["south"]
        out.alpha_composite(body, (ox, oy))
        place_weapon_layer(out, smg_512, (ox + 150.0, oy + 240.0), s_smg, 124.0, piv_smg)
        place_weapon_layer(out, howitzer_512, (ox + 368.0, oy + 232.0), s_how, 114.0, piv_how)
    else:
        raise ValueError(pose)

    bb = out.getchannel("A").getbbox()
    if bb:
        p = 10
        out = out.crop((max(0, bb[0] - p), max(0, bb[1] - p), min(C, bb[2] + p), min(C, bb[3] + p)))
    arr = np.array(out)
    arr[arr[:, :, 3] == 0, :3] = 0
    return Image.fromarray(arr, mode="RGBA")


# ===========================================================================
# Overview Contact Sheet 01 Builder (with Built-In Zero-Overlap LayoutAuditor)
# ===========================================================================
def get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    p = r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc"
    if Path(p).exists():
        return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


class LayoutAuditor:
    """Verifies zero text overlap and zero canvas boundary overflow on overview sheets."""

    def __init__(self, w: int, h: int) -> None:
        self.w = w
        self.h = h
        self.text_boxes: List[Tuple[str, Tuple[int, int, int, int]]] = []

    def draw_text(
        self,
        draw: ImageDraw.ImageDraw,
        xy: Tuple[int, int],
        text: str,
        fill: Tuple[int, int, int, int],
        font: ImageFont.FreeTypeFont,
        max_x: Optional[int] = None,
    ) -> None:
        bb = draw.textbbox(xy, text, font=font)
        assert bb[0] >= 0 and bb[1] >= 0 and bb[2] <= self.w and bb[3] <= self.h, f"Text out of canvas: {text} {bb}"
        if max_x is not None:
            assert bb[2] <= max_x, f"Text '{text}' overflowed box right edge ({bb[2]} > {max_x})"
        for prev_txt, pbb in self.text_boxes:
            ix0, iy0 = max(bb[0], pbb[0]), max(bb[1], pbb[1])
            ix1, iy1 = min(bb[2], pbb[2]), min(bb[3], pbb[3])
            if ix1 > ix0 + 1 and iy1 > iy0 + 1:
                raise AssertionError(f"Layout overlap between '{text}' {bb} and '{prev_txt}' {pbb}")
        self.text_boxes.append((text, bb))
        draw.text(xy, text, fill=fill, font=font)


def draw_stage(board: Image.Image, box: Tuple[int, int, int, int], bg_rgb: Tuple[int, int, int] = (84, 94, 108)) -> None:
    d = ImageDraw.Draw(board)
    x0, y0, x1, y1 = box
    d.rounded_rectangle(box, radius=6, fill=(*bg_rgb, 255), outline=(116, 128, 146, 255), width=1)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    d.line([(x0 + 8, cy), (x1 - 8, cy)], fill=(102, 114, 130, 115), width=1)
    d.line([(cx, y0 + 8), (cx, y1 - 8)], fill=(102, 114, 130, 115), width=1)


def paste_fit(
    board: Image.Image,
    sprite: Image.Image,
    box: Tuple[int, int, int, int],
    pad: int = 10,
    crop_a: bool = True,
    max_scale: float = 2.4,
    nearest: bool = False,
    shadow: bool = False,
) -> None:
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    src = sprite
    if crop_a:
        bb = src.getchannel("A").getbbox()
        if bb:
            src = src.crop(bb)
    sc = min((bw - 2 * pad) / max(1, src.width), (bh - 2 * pad) / max(1, src.height), max_scale)
    nw = max(1, int(round(src.width * sc)))
    nh = max(1, int(round(src.height * sc)))
    rs_mode = Image.Resampling.NEAREST if nearest else Image.Resampling.LANCZOS
    im_s = src.resize((nw, nh), rs_mode)
    px = x0 + (bw - nw) // 2
    py = y0 + (bh - nh) // 2
    if shadow:
        sh = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        sw = int(nw * 0.72)
        sh_h = max(8, int(nh * 0.11))
        scx, scy = bw // 2, (bh + nh) // 2 - max(2, sh_h // 3)
        sd.ellipse((scx - sw // 2, scy - sh_h // 2, scx + sw // 2, scy + sh_h // 2), fill=(8, 10, 14, 78))
        board.alpha_composite(sh, (x0, y0))
    board.alpha_composite(im_s, (px, py))


def build_overview_board_01(
    bodies: Dict[Tuple[str, str], Image.Image],
    howitzers: Dict[str, Image.Image],
    smgs: Dict[str, Image.Image],
    composites: Dict[Tuple[str, str], Image.Image],
    out_path: Path,
) -> None:
    W = 1960
    H = 2660
    board = Image.new("RGBA", (W, H), (20, 24, 30, 255))
    d = ImageDraw.Draw(board)
    aud = LayoutAuditor(W, H)

    for gx in range(0, W, 32):
        d.line([(gx, 0), (gx, H)], fill=(27, 32, 40, 255), width=1)
    for gy in range(0, H, 32):
        d.line([(0, gy), (W, gy)], fill=(27, 32, 40, 255), width=1)

    f_h1 = get_font(27, bold=True)
    f_h2 = get_font(19, bold=True)
    f_b = get_font(14, bold=True)
    f_r = get_font(13, bold=False)
    f_s = get_font(12, bold=False)

    # Header
    d.rounded_rectangle((32, 20, W - 32, 122), radius=8, fill=(28, 35, 44, 255), outline=(60, 72, 90, 255), width=1)
    d.rectangle((34, 22, 1340, 26), fill=(212, 66, 56, 255))
    d.rectangle((1340, 22, 1650, 26), fill=(230, 178, 74, 255))
    d.rectangle((1650, 22, W - 34, 26), fill=(82, 224, 112, 255))
    aud.draw_text(
        d, (50, 36),
        "星际茶餐厅 · 多武器机械族 V2 精灵总览 01 // 履带人形机兵 (TrackedSentry) + 左右手独立通用装备",
        (242, 246, 252, 255), f_h1,
    )
    aud.draw_text(
        d, (50, 78),
        "V2 美术升级：整块多面体斜切胸甲（零内部闭合黑线） |  冷峻深墨色镀膜窄缝传感器头 + 去挡泥板彩灯  |  对齐 105mm 红炮/反器材枪族哑光金属色阶与尾部正交咬合",
        (168, 180, 198, 255), f_r,
    )

    y = 138

    # --- SECTION 0: V1 vs V2 Close-Up Upgrade Strip (De-Cartoon / De-Toy-Eye / De-Plastic) ---
    d.rounded_rectangle((32, y, 40, y + 28), radius=2, fill=(110, 212, 232, 255))
    aud.draw_text(
        d, (50, y + 2),
        "零、V1 试稿 vs V2 升级局部像素放大对比（去内部积木黑框 · 去荧光青护目镜与黄灯 · 去管身塑料白边）",
        (242, 246, 252, 255), f_h2,
    )
    y += 36

    d.rounded_rectangle((32, y, W - 32, y + 264), radius=8, fill=(29, 36, 46, 255), outline=(58, 70, 88, 255), width=1)
    v1_body_s_p = V1_ROOT / "sprites" / "tracked_mech" / "TrackedSentry_BlackIron_south.png"
    v1_how_p = V1_ROOT / "sprites" / "tracked_mech_weapons" / "MechWeapon_LeftHowitzer_BlackIron.png"
    v1_body_s = Image.open(v1_body_s_p).convert("RGBA") if v1_body_s_p.exists() else bodies[("BlackIron", "south")]
    v1_how = Image.open(v1_how_p).convert("RGBA") if v1_how_p.exists() else howitzers["BlackIron"]

    cmp_cards = [
        ("V1 旧版正面头胸 (荧光大眼 + 闭合黑框胸块)", v1_body_s.crop((150, 80, 362, 266)), (74, 82, 94), (218, 160, 146, 255)),
        ("V2 新版正面头胸 (深墨镀膜窄缝 + 整块多面体胸甲)", bodies[("BlackIron", "south")].crop((150, 80, 362, 266)), (74, 82, 94), (118, 232, 148, 255)),
        ("V1 旧版底盘前脸 (亮黄示廓彩灯 + 双层闭合黑框)", v1_body_s.crop((110, 274, 402, 436)), (74, 82, 94), (218, 160, 146, 255)),
        ("V2 新版底盘前脸 (军用防空暗槽 + 三折面斜切首上)", bodies[("BlackIron", "south")].crop((110, 274, 402, 436)), (74, 82, 94), (118, 232, 148, 255)),
        ("V1 vs V2 左手榴弹炮对比 (上V1亮边黑框 / 下V2哑光咬合)", None, (74, 82, 94), (238, 200, 120, 255)),
    ]
    cw5 = (W - 64 - 28 - 4 * 12) // 5
    for ci, (ctitle, cimg, cbg, ccol) in enumerate(cmp_cards):
        cx0 = 46 + ci * (cw5 + 12)
        cx1 = cx0 + cw5
        draw_stage(board, (cx0, y + 12, cx1, y + 224), bg_rgb=cbg)
        if cimg is not None:
            paste_fit(board, cimg, (cx0, y + 12, cx1, y + 224), pad=8, crop_a=False, max_scale=2.2, nearest=True)
        else:
            paste_fit(board, v1_how, (cx0, y + 14, cx1, y + 116), pad=6)
            paste_fit(board, howitzers["BlackIron"], (cx0, y + 120, cx1, y + 222), pad=6)
        aud.draw_text(d, (cx0 + 4, y + 232), ctitle, ccol, f_s, max_x=cx1 + 4)

    y += 282

    # --- SECTION 1: TrackedSentry V2 Bare Body 3-Views x 3 Liveries ---
    d.rounded_rectangle((32, y, 40, y + 28), radius=2, fill=(212, 66, 56, 255))
    aud.draw_text(
        d, (50, y + 2),
        "一、履带人形机兵本体 V2 三视图 × 三套涂装对比（TrackedSentry · 512×512 RGBA · 整块多面体胸甲 + 深墨窄缝光学头）",
        (242, 246, 252, 255), f_h2,
    )
    y += 36

    liv_w = (W - 64 - 2 * 16) // 3
    for li, (lkey, lzh, len_t) in enumerate(LIVERIES):
        lx0 = 32 + li * (liv_w + 16)
        lx1 = lx0 + liv_w
        d.rounded_rectangle((lx0, y, lx1, y + 496), radius=8, fill=(29, 36, 46, 255), outline=(58, 70, 88, 255), width=1)
        acc = [(110, 212, 232), (82, 224, 112), (212, 66, 56)][li]
        d.rounded_rectangle((lx0 + 12, y + 12, lx0 + 17, y + 44), radius=2, fill=(*acc, 255))
        aud.draw_text(d, (lx0 + 26, y + 10), f"{lzh} ({lkey}) · {len_t}", (242, 246, 252, 255), f_b, max_x=lx1 - 10)
        aud.draw_text(d, (lx0 + 26, y + 31), "70% 平直三阶折面 + 30% 关节正交灰块咬合 · 零内部闭合黑线", (154, 168, 186, 255), f_s, max_x=lx1 - 10)

        draw_stage(board, (lx0 + 14, y + 56, lx1 - 14, y + 250))
        paste_fit(board, bodies[(lkey, "east")], (lx0 + 14, y + 56, lx1 - 14, y + 250), pad=10, shadow=True)
        aud.draw_text(d, (lx0 + 18, y + 254), f"TrackedSentry_{lkey}_east.png (~48° 俯斜视侧向)", (208, 218, 232, 255), f_s, max_x=lx1 - 10)

        hw2 = (liv_w - 28 - 12) // 2
        for si, (ori, ozh) in enumerate([("south", "南向正视 _south"), ("north", "北向背视 _north")]):
            sx0 = lx0 + 14 + si * (hw2 + 12)
            draw_stage(board, (sx0, y + 280, sx0 + hw2, y + 464))
            paste_fit(board, bodies[(lkey, ori)], (sx0, y + 280, sx0 + hw2, y + 464), pad=10, shadow=True)
            aud.draw_text(d, (sx0 + 6, y + 468), f"{ozh} ({lkey})", (208, 218, 232, 255), f_s, max_x=sx0 + hw2)

    y += 514

    # --- SECTION 2: Universal Self-Contained Left & Right Mech Weapons V2 ---
    d.rounded_rectangle((32, y, 40, y + 28), radius=2, fill=(230, 178, 74, 255))
    aud.draw_text(
        d, (50, y + 2),
        "二、左右手独立通用机兵装备精灵 V2（100% 完整自包含轮廓 · 不挖缺口让位 · 哑光枪铁色阶 + 尾部正交咬合 · 鲜明体量阶梯）",
        (242, 246, 252, 255), f_h2,
    )
    y += 36

    d.rounded_rectangle((32, y, W - 32, y + 382), radius=8, fill=(29, 36, 46, 255), outline=(58, 70, 88, 255), width=1)
    cw3 = (W - 64 - 28 - 2 * 16) // 3
    for li, (lkey, lzh, _) in enumerate(LIVERIES):
        cx0 = 46 + li * (cw3 + 16)
        cx1 = cx0 + cw3
        draw_stage(board, (cx0, y + 14, cx1, y + 164))
        paste_fit(board, howitzers[lkey], (cx0, y + 14, cx1, y + 164), pad=12)
        aud.draw_text(
            d, (cx0 + 6, y + 168),
            f"左手重型榴弹炮 V2 · MechWeapon_LeftHowitzer_{lkey}.png (drawSize 1.46)",
            (238, 200, 120, 255), f_s, max_x=cx1,
        )

        draw_stage(board, (cx0, y + 198, cx1, y + 348))
        how_bb = howitzers[lkey].getchannel("A").getbbox()
        smg_bb = smgs[lkey].getchannel("A").getbbox()
        how_sc = min((cw3 - 24) / (how_bb[2] - how_bb[0]), (150 - 24) / (how_bb[3] - how_bb[1]))
        smg_sc = how_sc * (1.12 / 1.46)
        smg_crop = smgs[lkey].crop(smg_bb)
        sw = max(1, int(round(smg_crop.width * smg_sc)))
        sh = max(1, int(round(smg_crop.height * smg_sc)))
        board.alpha_composite(
            smg_crop.resize((sw, sh), Image.Resampling.LANCZOS),
            (cx0 + (cw3 - sw) // 2, y + 198 + (150 - sh) // 2),
        )
        aud.draw_text(
            d, (cx0 + 6, y + 352),
            f"右手重型冲锋枪 V2 · MechWeapon_RightSMG_{lkey}.png (drawSize 1.12 同标尺对比)",
            (164, 218, 240, 255), f_s, max_x=cx1,
        )

    y += 400

    # --- SECTION 3: Full Dual-Weapon Assembled Matrix + In-Game Zoom ---
    d.rounded_rectangle((32, y, 40, y + 28), radius=2, fill=(82, 224, 112, 255))
    aud.draw_text(
        d, (50, y + 2),
        "三、双武器实装挂载合成与游戏内缩略验证（四向正反手前后叠层切换 + 南东向双火线齐射 + 128px/76px 实机地形可读性）",
        (242, 246, 252, 255), f_h2,
    )
    y += 36

    row_h = 336
    terrains = [
        ("板岩地面", (58, 63, 69)),
        ("泥地地表", (78, 69, 58)),
        ("荒漠沙地", (140, 124, 98)),
    ]
    poses_meta = [
        ("south", "南向待机 (_south)", "右冲锋枪居左 · 左榴弹炮居右"),
        ("east", "东向推进 (_east)", "远侧左榴弹炮置后 · 近侧右冲锋枪置前"),
        ("west", "西向推进 (_west)", "层级互换：近侧左榴弹炮置前 · 右冲锋枪置后"),
        ("north", "北向背视 (_north)", "双武器退居肩部耳轴下层 (Z < Body)"),
        ("combat_se", "南东向双武器齐射", "114°/124° 双火线协同压制"),
    ]

    for li, (lkey, lzh, _) in enumerate(LIVERIES):
        ry0 = y + li * (row_h + 12)
        ry1 = ry0 + row_h
        d.rounded_rectangle((32, ry0, W - 32, ry1), radius=8, fill=(29, 36, 46, 255), outline=(58, 70, 88, 255), width=1)
        aud.draw_text(
            d, (48, ry0 + 9),
            f"{lzh} ({lkey}) — TrackedSentry V2 (drawSize 1.65) + LeftHowitzer V2 (1.46) + RightSMG V2 (1.12)",
            (242, 246, 252, 255), f_b,
        )

        pw = 296
        for pi, (pkey, ptitle, pnote) in enumerate(poses_meta):
            px0 = 46 + pi * (pw + 12)
            px1 = px0 + pw
            draw_stage(board, (px0, ry0 + 36, px1, ry0 + 282))
            paste_fit(board, composites[(lkey, pkey)], (px0, ry0 + 36, px1, ry0 + 282), pad=10, shadow=True)
            aud.draw_text(d, (px0 + 4, ry0 + 287), ptitle, (232, 238, 246, 255), f_b, max_x=px1)
            aud.draw_text(d, (px0 + 4, ry0 + 309), pnote, (148, 162, 180, 255), f_s, max_x=px1)

        tx0 = 46 + 5 * (pw + 12)
        tx1 = W - 46
        t_lbl, t_rgb = terrains[li]
        d.rounded_rectangle((tx0, ry0 + 36, tx1, ry0 + 282), radius=6, fill=(*t_rgb, 255), outline=(110, 120, 134, 255), width=1)
        paste_fit(board, composites[(lkey, "east")], (tx0 + 6, ry0 + 44, tx0 + 170, ry0 + 206), pad=4, max_scale=0.38, shadow=True)
        paste_fit(board, composites[(lkey, "south")], (tx0 + 168, ry0 + 50, tx1 - 6, ry0 + 194), pad=4, max_scale=0.28, shadow=True)
        paste_fit(board, composites[(lkey, "combat_se")], (tx0 + 72, ry0 + 184, tx1 - 12, ry0 + 278), pad=2, max_scale=0.20, shadow=True)
        aud.draw_text(d, (tx0 + 6, ry0 + 287), f"实机地形缩放 ({t_lbl})", (232, 238, 246, 255), f_b, max_x=tx1)
        aud.draw_text(d, (tx0 + 6, ry0 + 309), "128px 标准镜头 / 76px 远景辨识", (148, 162, 180, 255), f_s, max_x=tx1)

    fy = y + 3 * (row_h + 12) + 4
    d.line([(32, fy), (W - 32, fy)], fill=(58, 70, 88, 255), width=1)
    aud.draw_text(
        d, (32, fy + 8),
        "V2 质量校验：全部独立精灵 PNG 满足 transparent_rgb_nonzero == 0 & semitransparent_nonblack == 0 & neon_visor_px == 0，未修改 G:\\dev\\starcct 任何文件。",
        (132, 146, 166, 255), f_s,
    )
    board.convert("RGB").save(out_path, format="PNG", optimize=True)


def main() -> None:
    for d in (MECH_DIR, WEAP_DIR, WEAP_1024_DIR, COMP_DIR):
        d.mkdir(parents=True, exist_ok=True)

    render_body_fns = {
        "south": render_tracked_sentry_south,
        "north": render_tracked_sentry_north,
        "east": render_tracked_sentry_east,
    }

    bodies: Dict[Tuple[str, str], Image.Image] = {}
    howitzers: Dict[str, Image.Image] = {}
    smgs: Dict[str, Image.Image] = {}
    composites: Dict[Tuple[str, str], Image.Image] = {}
    metrics: Dict[str, dict] = {}

    for lkey, lzh, _ in LIVERIES:
        pal = PALETTES[lkey]
        body_map: Dict[str, Image.Image] = {}
        for ori in ORIENTATIONS:
            cv = render_body_fns[ori](pal, lkey)
            im512 = cv.export_sprites(out_sizes=(512,), outer_outline_design=5.6, concave_protect_design=10.8)[0]
            del cv
            gc.collect()
            fn = f"TrackedSentry_{lkey}_{ori}.png"
            fp = MECH_DIR / fn
            im512.save(fp, format="PNG", compress_level=9)
            m = audit_rgba_sprite(im512)
            m["sha256"] = hashlib.sha256(fp.read_bytes()).hexdigest()
            m["path"] = str(fp)
            metrics[fn] = m
            bodies[(lkey, ori)] = im512
            body_map[ori] = im512

        # Left-Hand Assault Howitzer V2 (1024 & 512)
        cv_h = render_left_howitzer_v2(pal, lkey)
        im_h1024, im_h512 = cv_h.export_sprites(out_sizes=(1024, 512), outer_outline_design=10.8, concave_protect_design=18.0)
        del cv_h
        fn_h = f"MechWeapon_LeftHowitzer_{lkey}.png"
        fp_h = WEAP_DIR / fn_h
        im_h512.save(fp_h, format="PNG", compress_level=9)
        im_h1024.save(WEAP_1024_DIR / fn_h, format="PNG", compress_level=9)
        audit_rgba_sprite(im_h1024)
        mh = audit_rgba_sprite(im_h512)
        mh["sha256"] = hashlib.sha256(fp_h.read_bytes()).hexdigest()
        mh["path"] = str(fp_h)
        metrics[fn_h] = mh
        howitzers[lkey] = im_h512

        # Right-Hand Compact Heavy SMG V2 (1024 & 512)
        cv_s = render_right_smg_v2(pal, lkey)
        im_s1024, im_s512 = cv_s.export_sprites(out_sizes=(1024, 512), outer_outline_design=10.8, concave_protect_design=18.0)
        del cv_s
        fn_s = f"MechWeapon_RightSMG_{lkey}.png"
        fp_s = WEAP_DIR / fn_s
        im_s512.save(fp_s, format="PNG", compress_level=9)
        im_s1024.save(WEAP_1024_DIR / fn_s, format="PNG", compress_level=9)
        audit_rgba_sprite(im_s1024)
        ms = audit_rgba_sprite(im_s512)
        ms["sha256"] = hashlib.sha256(fp_s.read_bytes()).hexdigest()
        ms["path"] = str(fp_s)
        metrics[fn_s] = ms
        smgs[lkey] = im_s512
        gc.collect()

        # Dual-Weapon Assembled Composites
        for pose in ("south", "east", "west", "north", "combat_se"):
            comp = composite_tracked_sentry_equipped(body_map, im_h512, im_s512, pose)
            fn_c = f"TrackedSentry_V2_Equipped_{lkey}_{pose}.png"
            fp_c = COMP_DIR / fn_c
            comp.save(fp_c, format="PNG", compress_level=9)
            composites[(lkey, pose)] = comp

    # Verify identical outer alpha silhouettes across all 3 liveries
    for ori in ORIENTATIONS:
        a_ref = np.array(bodies[(LIVERIES[0][0], ori)])[:, :, 3]
        for lkey, _, _ in LIVERIES[1:]:
            assert np.array_equal(a_ref, np.array(bodies[(lkey, ori)])[:, :, 3]), f"Body alpha mismatch: {lkey} {ori}"

    for wmap, wlbl in ((howitzers, "Howitzer"), (smgs, "SMG")):
        a_ref = np.array(wmap[LIVERIES[0][0]])[:, :, 3]
        for lkey, _, _ in LIVERIES[1:]:
            assert np.array_equal(a_ref, np.array(wmap[lkey])[:, :, 3]), f"{wlbl} alpha mismatch: {lkey}"

    board_p = OUT_ROOT / "01_TrackedSentry_MultiWeapon_V2_Overview.png"
    build_overview_board_01(bodies, howitzers, smgs, composites, board_p)

    (OUT_ROOT / "metrics_tracked_sentry_v2.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"OK: Generated {len(metrics)} standalone 512px V2 sprites (+6 archival 1024px weapons), {len(composites)} composites, and {board_p}")


if __name__ == "__main__":
    main()
