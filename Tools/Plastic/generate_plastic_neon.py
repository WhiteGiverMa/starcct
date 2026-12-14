"""Neon food-grade PP textures. Run generate_granule_bags.py for both variants.

Paint at 8x resolution. The Euclidean distance transform creates the black
outline on the combined silhouette. Cool blue-grey shading defines the
internal seams, ribs, folds and roll rings.
"""

from __future__ import annotations

import math
import random

import cv2
import numpy as np
from PIL import Image
from scipy.ndimage import binary_fill_holes, distance_transform_edt

OUT_SIZE = 256
K = 8  # 8x supersampling -> 2048x2048 working canvas
SS = OUT_SIZE * K
SUB_SHIFT = 4
SUB_MUL = float(1 << SUB_SHIFT)

# Unified Food-Grade PP (Polypropylene) Cool Industrial Palette (RGB 0..255)
PP_SPEC = (247, 252, 253)  # Crisp cool highlight
PP_LIGHT = (230, 241, 245)  # Lit PP surface
PP_MID = (200, 218, 226)  # Main PP body tone
PP_COOL = (168, 191, 203)  # Secondary facet / shaded film
PP_DEEP = (126, 152, 167)  # Deep fold / stack side shadow
PP_SEAM = (86, 110, 125)  # Crisp soft internal seam / crease (never black)
PP_DARK_AO = (58, 78, 92)  # Deepest internal contact shadow / cavity

# PP Granule Pellets (milky translucent white-grey)
PELLET_HI = (250, 253, 254)
PELLET_MID = (226, 237, 241)
PELLET_SHADE = (172, 191, 202)
PELLET_GAP = (92, 114, 128)  # Soft cool grey interstitial shadow (no black holes)

# Industrial Food-Grade HDPE/PP Tote (clean cool slate-blue industrial bin)
TOTE_RIM_HI = (232, 241, 245)
TOTE_RIM_MID = (198, 215, 224)
TOTE_LEFT_TOP = (194, 212, 222)
TOTE_LEFT_BOT = (164, 186, 198)
TOTE_RIGHT_TOP = (144, 167, 181)
TOTE_RIGHT_BOT = (116, 139, 154)
TOTE_INNER_L = (128, 150, 164)
TOTE_INNER_R = (98, 119, 133)
TOTE_RIB_HI = (214, 228, 236)
TOTE_RIB_SH = (106, 129, 144)
TOTE_PLATE = (216, 228, 235)

# Industrial Kraft/Cardboard Roll Core (subtle warm neutral accent against cool PP)
CORE_LIGHT = (198, 177, 147)
CORE_MID = (166, 144, 115)
CORE_DARK = (126, 107, 83)
CORE_HOLE = (74, 64, 54)


# ---------------------------------------------------------------------------
# 2D Affine Geometry Helpers
# ---------------------------------------------------------------------------


def _S(pts) -> np.ndarray:
    arr = np.asarray(pts, dtype=np.float64) * (K * SUB_MUL)
    return np.round(arr).astype(np.int32)


def transform_pts(pts, cx: float, cy: float, tx: float, ty: float, deg: float = 0.0, scale: float = 1.0):
    rad = math.radians(deg)
    ca, sa = math.cos(rad), math.sin(rad)
    out = []
    for x, y in pts:
        dx = (x - cx) * scale
        dy = (y - cy) * scale
        rx = dx * ca - dy * sa + tx
        ry = dx * sa + dy * ca + ty
        out.append((rx, ry))
    return out


def rounded_rect_pts(x0: float, y0: float, x1: float, y1: float, r: float, steps: int = 10):
    r = min(r, (x1 - x0) * 0.45, (y1 - y0) * 0.45)
    corners = [
        (x1 - r, y0 + r, -90.0, 0.0),
        (x1 - r, y1 - r, 0.0, 90.0),
        (x0 + r, y1 - r, 90.0, 180.0),
        (x0 + r, y0 + r, 180.0, 270.0),
    ]
    pts = []
    for cx, cy, a0, a1 in corners:
        for i in range(steps + 1):
            ang = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return pts


def ellipse_pts(
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    angle_deg: float = 0.0,
    steps: int = 64,
    a0: float = 0.0,
    a1: float = 360.0,
):
    rad_rot = math.radians(angle_deg)
    cr, sr = math.cos(rad_rot), math.sin(rad_rot)
    pts = []
    n = steps if abs((a1 - a0) - 360.0) < 1e-6 else steps + 1
    for i in range(n):
        t = math.radians(a0 + (a1 - a0) * i / steps)
        lx = rx * math.cos(t)
        ly = ry * math.sin(t)
        pts.append((cx + lx * cr - ly * sr, cy + lx * sr + ly * cr))
    return pts


def cubic_bezier(p0, p1, p2, p3, steps: int = 24):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def quad_bezier(p0, p1, p2, steps: int = 20):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt**2 * p0[0] + 2 * mt * t * p1[0] + t**2 * p2[0]
        y = mt**2 * p0[1] + 2 * mt * t * p1[1] + t**2 * p2[1]
        pts.append((x, y))
    return pts


# ---------------------------------------------------------------------------
# High-Res Vector Canvas (2048x2048 float32 RGB + uint8 Silhouette, bbox-sliced)
# ---------------------------------------------------------------------------


class VectorCanvas:
    def __init__(self):
        self.rgb = np.zeros((SS, SS, 3), dtype=np.float32)
        self.sil = np.zeros((SS, SS), dtype=np.uint8)
        ys = (np.arange(SS, dtype=np.float32) + 0.5) / K
        xs = (np.arange(SS, dtype=np.float32) + 0.5) / K
        self.gx = xs[None, :]
        self.gy = ys[:, None]

    def _pts_bbox(self, pts, pad_design: float = 2.0):
        arr = np.asarray(pts, dtype=np.float64)
        x0 = max(0, int(math.floor((arr[:, 0].min() - pad_design) * K)))
        y0 = max(0, int(math.floor((arr[:, 1].min() - pad_design) * K)))
        x1 = min(SS, int(math.ceil((arr[:, 0].max() + pad_design) * K)) + 1)
        y1 = min(SS, int(math.ceil((arr[:, 1].max() + pad_design) * K)) + 1)
        return x0, y0, x1, y1

    def poly_mask(self, pts) -> np.ndarray:
        m = np.zeros((SS, SS), dtype=np.uint8)
        cv2.fillPoly(m, [_S(pts)], 255, lineType=cv2.LINE_AA, shift=SUB_SHIFT)
        return m

    def line_mask(self, pts, width: float, closed: bool = False) -> np.ndarray:
        m = np.zeros((SS, SS), dtype=np.uint8)
        px = max(1, int(round(width * K)))
        cv2.polylines(
            m, [_S(pts)], isClosed=closed, color=255, thickness=px, lineType=cv2.LINE_AA, shift=SUB_SHIFT
        )
        return m

    def paint_mask(
        self,
        mask: np.ndarray,
        color,
        opacity: float = 1.0,
        add_sil: bool = True,
        clip_mask: np.ndarray | None = None,
        bbox: tuple[int, int, int, int] | None = None,
    ):
        if bbox is not None:
            x0, y0, x1, y1 = bbox
            if x1 <= x0 or y1 <= y0:
                return
            sub_m = mask[y0:y1, x0:x1]
            if clip_mask is not None:
                sub_m = np.minimum(sub_m, clip_mask[y0:y1, x0:x1])
        else:
            if clip_mask is not None:
                mask = np.minimum(mask, clip_mask)
            ys, xs = np.where(mask > 0)
            if len(xs) == 0:
                return
            y0, y1 = int(ys.min()), int(ys.max()) + 1
            x0, x1 = int(xs.min()), int(xs.max()) + 1
            sub_m = mask[y0:y1, x0:x1]

        a = (sub_m.astype(np.float32) / 255.0) * opacity
        sub_rgb = self.rgb[y0:y1, x0:x1]
        if isinstance(color, (tuple, list)):
            col = np.array(color, dtype=np.float32)[None, None, :]
            self.rgb[y0:y1, x0:x1] = sub_rgb * (1.0 - a[:, :, None]) + col * a[:, :, None]
        else:
            self.rgb[y0:y1, x0:x1] = sub_rgb * (1.0 - a[:, :, None]) + color[y0:y1, x0:x1] * a[:, :, None]
        if add_sil:
            self.sil[y0:y1, x0:x1] = np.maximum(self.sil[y0:y1, x0:x1], sub_m)

    def paint_poly(
        self, pts, color, opacity: float = 1.0, add_sil: bool = True, clip_mask: np.ndarray | None = None
    ) -> np.ndarray:
        x0, y0, x1, y1 = self._pts_bbox(pts)
        m = self.poly_mask(pts)
        self.paint_mask(
            m, color, opacity=opacity, add_sil=add_sil, clip_mask=clip_mask, bbox=(x0, y0, x1, y1)
        )
        return m

    def paint_gradient_poly(
        self,
        pts,
        p0,
        p1,
        col0,
        col1,
        opacity: float = 1.0,
        add_sil: bool = True,
        clip_mask: np.ndarray | None = None,
        gamma: float = 1.0,
    ) -> np.ndarray:
        x0, y0, x1, y1 = self._pts_bbox(pts)
        m = self.poly_mask(pts)
        if x1 <= x0 or y1 <= y0:
            return m
        sub_m = m[y0:y1, x0:x1]
        if clip_mask is not None:
            sub_m = np.minimum(sub_m, clip_mask[y0:y1, x0:x1])
            m[y0:y1, x0:x1] = sub_m
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        denom = max(dx * dx + dy * dy, 1e-6)
        gx = self.gx[:, x0:x1]
        gy = self.gy[y0:y1, :]
        t = ((gx - p0[0]) * dx + (gy - p0[1]) * dy) / denom
        t = np.clip(t, 0.0, 1.0)
        if gamma != 1.0:
            t = np.power(t, gamma)
        c0 = np.array(col0, dtype=np.float32)
        c1 = np.array(col1, dtype=np.float32)
        grad = c0[None, None, :] * (1.0 - t[:, :, None]) + c1[None, None, :] * t[:, :, None]
        a = (sub_m.astype(np.float32) / 255.0) * opacity
        sub = self.rgb[y0:y1, x0:x1]
        self.rgb[y0:y1, x0:x1] = sub * (1.0 - a[:, :, None]) + grad * a[:, :, None]
        if add_sil:
            self.sil[y0:y1, x0:x1] = np.maximum(self.sil[y0:y1, x0:x1], sub_m)
        return m

    def stroke(
        self,
        pts,
        color,
        width: float,
        closed: bool = False,
        opacity: float = 1.0,
        clip_mask: np.ndarray | None = None,
        add_sil: bool = False,
    ):
        x0, y0, x1, y1 = self._pts_bbox(pts, pad_design=width + 2.0)
        m = self.line_mask(pts, width, closed=closed)
        self.paint_mask(
            m, color, opacity=opacity, add_sil=add_sil, clip_mask=clip_mask, bbox=(x0, y0, x1, y1)
        )
        return m

    def soft_shadow(
        self,
        pts,
        color=PP_DARK_AO,
        opacity: float = 0.25,
        blur_design: float = 3.5,
        clip_mask: np.ndarray | None = None,
    ):
        x0, y0, x1, y1 = self._pts_bbox(pts, pad_design=blur_design * 2.5 + 2.0)
        m = self.poly_mask(pts)
        ksize = int(round(blur_design * K)) | 1
        if ksize >= 3 and x1 > x0 and y1 > y0:
            sub = m[y0:y1, x0:x1]
            m[y0:y1, x0:x1] = cv2.GaussianBlur(sub, (ksize, ksize), sigmaX=blur_design * K * 0.45)
        self.paint_mask(m, color, opacity=opacity, add_sil=False, clip_mask=clip_mask, bbox=(x0, y0, x1, y1))

    def composite_256(self, outline_design: float = 2.95) -> Image.Image:
        """Apply smooth Euclidean black outer contour & downsample to 256x256 RGBA.

        Guarantees:
          - trans_rgb_nonzero == 0
          - semi_nonblack == 0 (all 0 < a < 255 pixels have RGB == (0,0,0))
        """
        solid = binary_fill_holes(self.sil >= 128)
        dist = distance_transform_edt(~solid)

        outline_px = outline_design * K
        alpha_hi = np.clip(outline_px + 0.5 - dist, 0.0, 1.0).astype(np.float32)

        sil_f = self.sil.astype(np.float32) / 255.0
        rgb_hi = np.clip(self.rgb * sil_f[:, :, None], 0.0, 255.0).astype(np.uint8)

        rgb_256 = np.array(
            Image.fromarray(rgb_hi, mode="RGB").resize((OUT_SIZE, OUT_SIZE), Image.Resampling.LANCZOS),
            dtype=np.uint8,
        )

        alpha_256_f = cv2.resize(alpha_hi, (OUT_SIZE, OUT_SIZE), interpolation=cv2.INTER_AREA)
        alpha_256 = np.round(alpha_256_f * 255.0).astype(np.uint8)
        alpha_256[alpha_256 < 6] = 0
        alpha_256[alpha_256 > 249] = 255

        # Enforce strict RimWorld black-matted AA invariants
        non_opaque = alpha_256 < 255
        rgb_256[non_opaque] = 0

        rgba = np.dstack([rgb_256, alpha_256])
        return Image.fromarray(rgba, mode="RGBA")


# ---------------------------------------------------------------------------
# Shared Primitive: PP Pellet & Sealed Granule Pouch
# ---------------------------------------------------------------------------


def _draw_pellet(
    canvas: VectorCanvas,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    angle_deg: float,
    brightness: float = 1.0,
    clip_mask=None,
):
    """Draw a single smooth, rounded industrial PP resin pellet with crisp UL lighting."""
    pts = ellipse_pts(cx, cy, rx, ry, angle_deg=angle_deg, steps=22)
    # Soft interstitial shadow halo slightly offset bottom-right (gives 64px readability)
    sh_pts = ellipse_pts(cx + 0.85, cy + 1.05, rx * 1.15, ry * 1.15, angle_deg=angle_deg, steps=18)
    canvas.paint_poly(sh_pts, PELLET_GAP, opacity=0.52, add_sil=False, clip_mask=clip_mask)

    c_hi = tuple(min(255.0, v * brightness) for v in PELLET_HI)
    c_sh = tuple(min(255.0, v * brightness) for v in PELLET_SHADE)
    p0 = (cx - rx * 0.72, cy - ry * 0.82)
    p1 = (cx + rx * 0.82, cy + ry * 0.82)
    m = canvas.paint_gradient_poly(pts, p0, p1, c_hi, c_sh, opacity=1.0, add_sil=False, clip_mask=clip_mask)

    spec_pts = ellipse_pts(
        cx - rx * 0.28, cy - ry * 0.28, rx * 0.44, ry * 0.36, angle_deg=angle_deg, steps=14
    )
    canvas.paint_poly(
        spec_pts, (254, 255, 255), opacity=0.60 * min(1.0, brightness), add_sil=False, clip_mask=m
    )


def _draw_pouch(
    canvas: VectorCanvas,
    tx: float,
    ty: float,
    deg: float,
    scale: float,
    seed: int,
    depth_shade: float = 1.0,
    industrial_bag: bool = False,
):
    """Draw a clean, modern food-grade PP heat-sealed granule pouch or industrial bag."""
    rng = random.Random(seed)
    w = 88.0 if industrial_bag else 74.0
    h = 114.0 if industrial_bag else 108.0
    hw, hh = w * 0.5, h * 0.5

    def X(pts):
        return transform_pts(pts, 0.0, 0.0, tx, ty, deg=deg, scale=scale)

    def scale_col(c, factor=depth_shade):
        return tuple(max(0.0, min(255.0, v * factor)) for v in c)

    top_y = -hh
    seal_y = -hh + (17.5 if industrial_bag else 15.5)
    bot_y = hh
    bulge = 3.8 if industrial_bag else 2.6

    outer_local = []
    outer_local.extend([(-hw + 2.5, top_y), (hw - 2.5, top_y)])
    notch_y = top_y + 9.2
    outer_local.extend(
        [
            (hw, top_y + 2.5),
            (hw, notch_y - 1.5),
            (hw - 2.8, notch_y),
            (hw, notch_y + 1.5),
            (hw, seal_y),
        ]
    )
    outer_local.extend(
        cubic_bezier(
            (hw, seal_y),
            (hw + bulge, seal_y + h * 0.25),
            (hw + bulge * 1.15, bot_y - h * 0.22),
            (hw - 3.0, bot_y - 5.0),
            steps=16,
        )[1:]
    )
    outer_local.extend(
        quad_bezier(
            (hw - 3.0, bot_y - 5.0),
            (0.0, bot_y + 4.5),
            (-hw + 3.0, bot_y - 5.0),
            steps=16,
        )[1:]
    )
    outer_local.extend(
        cubic_bezier(
            (-hw + 3.0, bot_y - 5.0),
            (-hw - bulge * 1.15, bot_y - h * 0.22),
            (-hw - bulge, seal_y + h * 0.25),
            (-hw, seal_y),
            steps=16,
        )[1:]
    )
    outer_local.extend(
        [
            (-hw, notch_y + 1.5),
            (-hw + 2.8, notch_y),
            (-hw, notch_y - 1.5),
            (-hw, top_y + 2.5),
        ]
    )

    outer_pts = X(outer_local)
    # 1. Base translucent bag interior fill
    bag_mask = canvas.paint_gradient_poly(
        outer_pts,
        X([(-hw, -hh)])[0],
        X([(hw, hh)])[0],
        scale_col(PP_LIGHT),
        scale_col(PP_COOL),
        opacity=1.0,
        add_sil=True,
    )

    # 2. Inner chamber recessed shade
    chamber_local = rounded_rect_pts(-hw + 5.5, seal_y + 4.5, hw - 5.5, bot_y - 7.0, r=7.0, steps=8)
    chamber_mask = canvas.paint_gradient_poly(
        X(chamber_local),
        X([(-hw, seal_y)])[0],
        X([(hw, bot_y)])[0],
        scale_col((202, 219, 228)),
        scale_col((146, 169, 184)),
        opacity=0.88,
        add_sil=False,
        clip_mask=bag_mask,
    )

    # 3. Granule fill mound inside the pouch
    fill_top = seal_y + (17.5 if industrial_bag else 20.0)
    mound_local = [(-hw + 4.5, bot_y - 4.0), (-hw + 4.5, fill_top + 6.0)]
    mound_local.extend(
        quad_bezier(
            (-hw + 4.5, fill_top + 6.0),
            (-2.0, fill_top - 5.5),
            (hw - 4.5, fill_top + 5.0),
            steps=16,
        )[1:]
    )
    mound_local.append((hw - 4.5, bot_y - 4.0))
    mound_mask = canvas.paint_gradient_poly(
        X(mound_local),
        X([(-hw, fill_top)])[0],
        X([(hw, bot_y)])[0],
        scale_col((162, 183, 195)),
        scale_col((112, 134, 148)),
        opacity=0.94,
        add_sil=False,
        clip_mask=chamber_mask,
    )

    # Generate well-spaced PP pellets inside the mound
    pellets = []
    rows = 7 if industrial_bag else 6
    cols = 7 if industrial_bag else 6
    y_start = fill_top + 3.0
    y_end = bot_y - 11.5
    for r in range(rows):
        ty_row = r / max(1, rows - 1)
        py = y_start + ty_row * (y_end - y_start)
        row_span = (hw - 10.5) * (0.86 + 0.14 * math.sin(ty_row * math.pi))
        c_count = cols - (1 if r == 0 else 0)
        for c in range(c_count):
            u = (c + 0.5) / c_count * 2.0 - 1.0
            px = u * row_span + rng.uniform(-2.6, 2.6)
            py_j = py + rng.uniform(-2.2, 2.2)
            arch_y = fill_top + 5.5 * (px / max(1.0, hw - 8.0)) ** 2
            if py_j < arch_y:
                py_j = arch_y + rng.uniform(0.5, 2.5)
            prx = rng.uniform(4.5, 5.7) * (0.94 if industrial_bag else 1.0)
            pry = rng.uniform(3.2, 4.2) * (0.94 if industrial_bag else 1.0)
            pang = rng.uniform(-42.0, 42.0)
            lit = 1.04 - 0.14 * ty_row - 0.08 * (u * 0.5 + 0.5)
            pellets.append((py_j, px, prx, pry, pang, lit * depth_shade))

    pellets.sort(key=lambda item: item[0])
    for py_j, px, prx, pry, pang, lit in pellets:
        pt_w = X([(px, py_j)])[0]
        _draw_pellet(
            canvas,
            pt_w[0],
            pt_w[1],
            prx * scale,
            pry * scale,
            angle_deg=pang + deg,
            brightness=lit,
            clip_mask=mound_mask,
        )

    # 4. Translucent PP film overlay over pellets (light touch so pellets stay legible at 64px)
    canvas.paint_gradient_poly(
        outer_pts,
        X([(-hw, -hh)])[0],
        X([(hw, hh)])[0],
        scale_col(PP_SPEC),
        scale_col(PP_COOL),
        opacity=0.16,
        add_sil=False,
        clip_mask=bag_mask,
    )

    sheen_local = [
        (-hw + 7.0, seal_y + 4.0),
        (-hw + 30.0, seal_y + 4.0),
        (-hw + 13.0, bot_y - 10.0),
        (-hw + 4.0, bot_y - 10.0),
    ]
    canvas.paint_gradient_poly(
        X(sheen_local),
        X([(-hw + 7.0, seal_y)])[0],
        X([(-hw + 30.0, bot_y)])[0],
        scale_col(PP_SPEC),
        scale_col(PP_LIGHT),
        opacity=0.30,
        add_sil=False,
        clip_mask=chamber_mask,
    )

    gusset_local = [
        (-hw + 8.0, bot_y - 14.0),
        (0.0, bot_y - 9.0),
        (hw - 8.0, bot_y - 14.0),
        (hw - 4.0, bot_y - 4.0),
        (0.0, bot_y + 4.0),
        (-hw + 4.0, bot_y - 4.0),
    ]
    canvas.paint_poly(X(gusset_local), scale_col(PP_DEEP), opacity=0.25, add_sil=False, clip_mask=bag_mask)

    # 5. Crisp industrial heat-seal header strip + zipper track
    seal_box = [(-hw, top_y), (hw, top_y), (hw, seal_y), (-hw, seal_y)]
    canvas.paint_gradient_poly(
        X(seal_box),
        X([(-hw, top_y)])[0],
        X([(hw, seal_y)])[0],
        scale_col((222, 236, 242)),
        scale_col((172, 194, 206)),
        opacity=0.90,
        add_sil=False,
        clip_mask=bag_mask,
    )
    crimp_n = 15 if industrial_bag else 12
    for i in range(crimp_n):
        cx_l = -hw + 5.0 + (w - 10.0) * i / max(1, crimp_n - 1)
        canvas.stroke(
            X([(cx_l, top_y + 2.2), (cx_l, top_y + 7.8)]),
            scale_col(PP_SEAM),
            width=1.15 * scale,
            opacity=0.50,
            clip_mask=bag_mask,
        )
    canvas.stroke(
        X([(-hw + 2.0, seal_y), (hw - 2.0, seal_y)]),
        scale_col(PP_SEAM),
        width=1.9 * scale,
        opacity=0.72,
        clip_mask=bag_mask,
    )
    canvas.stroke(
        X([(-hw + 3.0, seal_y + 1.9), (hw - 3.0, seal_y + 1.9)]),
        scale_col(PP_SPEC),
        width=1.25 * scale,
        opacity=0.68,
        clip_mask=bag_mask,
    )

    # Minimal clean industrial grade stripe for _c large bags (zero text/clutter)
    if industrial_bag:
        band_y0 = seal_y + 5.5
        band_y1 = seal_y + 12.2
        band_local = [(-hw + 6.5, band_y0), (hw - 6.5, band_y0), (hw - 6.5, band_y1), (-hw + 6.5, band_y1)]
        canvas.paint_gradient_poly(
            X(band_local),
            X([(-hw, band_y0)])[0],
            X([(hw, band_y0)])[0],
            scale_col((136, 165, 181)),
            scale_col((104, 132, 149)),
            opacity=0.75,
            add_sil=False,
            clip_mask=bag_mask,
        )
        tick_local = [
            (-hw + 10.0, band_y0 + 1.8),
            (-hw + 24.5, band_y0 + 1.8),
            (-hw + 24.5, band_y1 - 1.8),
            (-hw + 10.0, band_y1 - 1.8),
        ]
        canvas.paint_poly(X(tick_local), scale_col(PP_SPEC), opacity=0.78, add_sil=False, clip_mask=bag_mask)

    # 6. Welded side edges & crisp soft internal separation border (zero black)
    canvas.stroke(
        X([(-hw + 4.0, seal_y + 2.0), (-hw + 4.0, bot_y - 7.0)]),
        scale_col(PP_SPEC),
        width=1.4 * scale,
        opacity=0.58,
        clip_mask=bag_mask,
    )
    canvas.stroke(
        X([(hw - 4.0, seal_y + 2.0), (hw - 4.0, bot_y - 7.0)]),
        scale_col(PP_SEAM),
        width=1.6 * scale,
        opacity=0.52,
        clip_mask=bag_mask,
    )
    canvas.stroke(
        outer_pts,
        scale_col((78, 102, 118)),
        width=2.1 * scale,
        closed=True,
        opacity=0.72,
        clip_mask=bag_mask,
    )

    return outer_pts, bag_mask


# ---------------------------------------------------------------------------
# Family 1: PlasticGranule_{a,b,c,d}
# Calibrated coverage progression: ~0.125 < ~0.255 < ~0.395 < ~0.575
# ---------------------------------------------------------------------------


def render_granule_a() -> Image.Image:
    cv = VectorCanvas()
    _draw_pouch(cv, tx=128.0, ty=129.0, deg=-7.5, scale=0.95, seed=101, depth_shade=1.0, industrial_bag=False)
    return cv.composite_256(outline_design=2.9)


def render_granule_b() -> Image.Image:
    cv = VectorCanvas()
    # Back-left pouch (deeper tone for crisp 64px depth separation)
    _, m_bl = _draw_pouch(
        cv, tx=95.0, ty=109.0, deg=-19.0, scale=0.90, seed=201, depth_shade=0.85, industrial_bag=False
    )
    # Back-right pouch
    _, m_br = _draw_pouch(
        cv, tx=160.0, ty=113.0, deg=16.5, scale=0.90, seed=202, depth_shade=0.88, industrial_bag=False
    )
    # Clean soft cast shadow from front pouch onto back pouches
    back_mask = np.maximum(m_bl, m_br)
    sh_pts = transform_pts(rounded_rect_pts(-38, -55, 38, 55, 8), 0, 0, 130.0, 148.0, deg=-3.0, scale=0.94)
    cv.soft_shadow(sh_pts, color=PP_DARK_AO, opacity=0.45, blur_design=5.8, clip_mask=back_mask)
    # Front-center pouch
    _draw_pouch(cv, tx=126.0, ty=143.0, deg=-3.0, scale=0.94, seed=203, depth_shade=1.0, industrial_bag=False)
    return cv.composite_256(outline_design=2.95)


def render_granule_c() -> Image.Image:
    cv = VectorCanvas()
    # Three fuller industrial granule bags with clear depth tiers
    _, m_bl = _draw_pouch(
        cv, tx=91.0, ty=105.0, deg=-14.0, scale=1.04, seed=301, depth_shade=0.84, industrial_bag=True
    )
    _, m_br = _draw_pouch(
        cv, tx=163.0, ty=109.0, deg=13.5, scale=1.04, seed=302, depth_shade=0.88, industrial_bag=True
    )
    back_mask = np.maximum(m_bl, m_br)
    sh_pts = transform_pts(rounded_rect_pts(-45, -58, 45, 58, 10), 0, 0, 131.0, 149.0, deg=-2.5, scale=1.08)
    cv.soft_shadow(sh_pts, color=PP_DARK_AO, opacity=0.48, blur_design=6.8, clip_mask=back_mask)
    _draw_pouch(cv, tx=127.0, ty=144.0, deg=-2.5, scale=1.08, seed=303, depth_shade=1.0, industrial_bag=True)
    return cv.composite_256(outline_design=3.0)


def render_granule_d() -> Image.Image:
    """Clean, disciplined isometric food-grade industrial open tote brimming with PP pellets."""
    cv = VectorCanvas()
    rng = random.Random(404)

    # Generous full-sized industrial tote (coverage ~0.575, safe margins >=12px)
    top_n = (130.0, 26.0)
    top_w = (17.0, 74.0)
    top_s = (126.0, 129.0)
    top_e = (239.0, 79.0)

    bot_w = (26.0, 181.0)
    bot_s = (126.0, 234.0)
    bot_e = (230.0, 184.0)

    rim_h = 16.5
    rim_w_b = (top_w[0], top_w[1] + rim_h)
    rim_s_b = (top_s[0], top_s[1] + rim_h)
    rim_e_b = (top_e[0], top_e[1] + rim_h)

    in_n = (130.0, 38.0)
    in_w = (34.0, 78.0)
    in_s = (126.0, 118.0)
    in_e = (222.0, 81.0)

    # 1. Back rim & inner walls
    top_outer_poly = [top_n, top_e, top_s, top_w]
    cv.paint_gradient_poly(top_outer_poly, top_w, top_e, TOTE_RIM_HI, TOTE_RIM_MID, opacity=1.0, add_sil=True)

    inner_poly = [in_n, in_e, in_s, in_w]
    inner_mask = cv.paint_poly(inner_poly, TOTE_INNER_R, opacity=1.0, add_sil=True)
    cv.paint_poly(
        [in_n, in_w, (in_w[0], in_w[1] + 26), (in_n[0], in_n[1] + 30)],
        TOTE_INNER_L,
        opacity=1.0,
        add_sil=False,
        clip_mask=inner_mask,
    )
    cv.paint_poly(
        [in_n, in_e, (in_e[0], in_e[1] + 26), (in_n[0], in_n[1] + 30)],
        TOTE_INNER_R,
        opacity=1.0,
        add_sil=False,
        clip_mask=inner_mask,
    )

    # 2. Heaped PP granule mound rising gracefully above the rim opening
    mound_arch = cubic_bezier(
        (in_w[0] + 1.0, in_w[1] - 0.5),
        (76.0, 15.0),
        (178.0, 17.0),
        (in_e[0] - 1.0, in_e[1] - 0.5),
        steps=30,
    )
    mound_poly = mound_arch + [in_s]
    mound_mask = cv.paint_gradient_poly(
        mound_poly,
        (90.0, 34.0),
        (190.0, 116.0),
        (194, 211, 220),
        (124, 146, 160),
        opacity=1.0,
        add_sil=True,
    )

    # Dense uniform industrial PP resin pellets across the mound
    pellets = []
    for gy_i in range(16):
        v = gy_i / 15.0
        half_span = 88.0 * math.sin(v * math.pi * 0.92 + 0.14)
        base_y = 36.0 + v * 78.0
        n_cols = max(6, int(round(half_span / 5.7)))
        for gx_i in range(n_cols):
            u = ((gx_i + 0.5) / n_cols) * 2.0 - 1.0
            px = 128.0 + u * half_span + rng.uniform(-3.1, 3.1)
            dome = max(0.0, 1.0 - (u * u * 0.84 + ((v - 0.48) * 1.9) ** 2))
            py = base_y - dome * 15.5 + rng.uniform(-2.5, 2.5)
            prx = rng.uniform(5.0, 6.4)
            pry = rng.uniform(3.5, 4.6)
            pang = rng.uniform(-55.0, 55.0)
            lit = 0.87 + 0.17 * dome - 0.08 * u - 0.05 * v
            pellets.append((py, px, prx, pry, pang, lit))

    pellets.sort(key=lambda p: p[0])
    for py, px, prx, pry, pang, lit in pellets:
        _draw_pellet(cv, px, py, prx, pry, angle_deg=pang, brightness=lit, clip_mask=mound_mask)

    cv.stroke([in_w, in_s, in_e], PP_DARK_AO, width=4.0, opacity=0.34, clip_mask=mound_mask)

    # 3. Front-left and front-right outer walls
    wall_l_poly = [(top_w[0] + 5.0, top_w[1] + rim_h - 1.0), (top_s[0], top_s[1] + rim_h - 1.0), bot_s, bot_w]
    wall_r_poly = [(top_s[0], top_s[1] + rim_h - 1.0), (top_e[0] - 5.0, top_e[1] + rim_h - 1.0), bot_e, bot_s]

    wl_mask = cv.paint_gradient_poly(
        wall_l_poly, (24, 88), (125, 232), TOTE_LEFT_TOP, TOTE_LEFT_BOT, opacity=1.0, add_sil=True
    )
    wr_mask = cv.paint_gradient_poly(
        wall_r_poly, (126, 128), (232, 224), TOTE_RIGHT_TOP, TOTE_RIGHT_BOT, opacity=1.0, add_sil=True
    )

    def quad_pt(p_tl, p_tr, p_br, p_bl, u: float, v: float):
        tx0 = p_tl[0] * (1 - u) + p_tr[0] * u
        ty0 = p_tl[1] * (1 - u) + p_tr[1] * u
        bx0 = p_bl[0] * (1 - u) + p_br[0] * u
        by0 = p_bl[1] * (1 - u) + p_br[1] * u
        return (tx0 * (1 - v) + bx0 * v, ty0 * (1 - v) + by0 * v)

    for wall_pts, w_mask, is_left in [
        (wall_l_poly, wl_mask, True),
        (wall_r_poly, wr_mask, False),
    ]:
        p_tl, p_tr, p_br, p_bl = wall_pts
        # Shadow cast underneath top rim lip
        rim_sh = [
            quad_pt(p_tl, p_tr, p_br, p_bl, 0.0, 0.0),
            quad_pt(p_tl, p_tr, p_br, p_bl, 1.0, 0.0),
            quad_pt(p_tl, p_tr, p_br, p_bl, 1.0, 0.11),
            quad_pt(p_tl, p_tr, p_br, p_bl, 0.0, 0.11),
        ]
        cv.paint_poly(rim_sh, PP_DARK_AO, opacity=0.30, add_sil=False, clip_mask=w_mask)

        # 3 vertical industrial structural ribs
        for u_rib in (0.19, 0.50, 0.81):
            w_u = 0.033
            rib_f = [
                quad_pt(p_tl, p_tr, p_br, p_bl, u_rib - w_u, 0.06),
                quad_pt(p_tl, p_tr, p_br, p_bl, u_rib + w_u, 0.06),
                quad_pt(p_tl, p_tr, p_br, p_bl, u_rib + w_u, 0.93),
                quad_pt(p_tl, p_tr, p_br, p_bl, u_rib - w_u, 0.93),
            ]
            rib_s = [
                quad_pt(p_tl, p_tr, p_br, p_bl, u_rib + w_u, 0.07),
                quad_pt(p_tl, p_tr, p_br, p_bl, u_rib + w_u + 0.028, 0.07),
                quad_pt(p_tl, p_tr, p_br, p_bl, u_rib + w_u + 0.028, 0.93),
                quad_pt(p_tl, p_tr, p_br, p_bl, u_rib + w_u, 0.93),
            ]
            hi_c = TOTE_RIB_HI if is_left else (166, 188, 201)
            sh_c = TOTE_RIB_SH if is_left else (88, 110, 125)
            cv.paint_poly(rib_f, hi_c, opacity=0.60, add_sil=False, clip_mask=w_mask)
            cv.paint_poly(rib_s, sh_c, opacity=0.58, add_sil=False, clip_mask=w_mask)

        # Recessed industrial handgrip slot
        grip = [
            quad_pt(p_tl, p_tr, p_br, p_bl, 0.29, 0.16),
            quad_pt(p_tl, p_tr, p_br, p_bl, 0.71, 0.16),
            quad_pt(p_tl, p_tr, p_br, p_bl, 0.71, 0.28),
            quad_pt(p_tl, p_tr, p_br, p_bl, 0.29, 0.28),
        ]
        grip_top_sh = [
            quad_pt(p_tl, p_tr, p_br, p_bl, 0.29, 0.16),
            quad_pt(p_tl, p_tr, p_br, p_bl, 0.71, 0.16),
            quad_pt(p_tl, p_tr, p_br, p_bl, 0.71, 0.22),
            quad_pt(p_tl, p_tr, p_br, p_bl, 0.29, 0.22),
        ]
        cv.paint_poly(
            grip,
            (112, 134, 149) if is_left else (84, 104, 119),
            opacity=0.85,
            add_sil=False,
            clip_mask=w_mask,
        )
        cv.paint_poly(grip_top_sh, PP_DARK_AO, opacity=0.58, add_sil=False, clip_mask=w_mask)
        cv.stroke(
            [grip[3], grip[2]],
            TOTE_RIM_HI if is_left else TOTE_LEFT_BOT,
            width=1.5,
            opacity=0.68,
            clip_mask=w_mask,
        )

        # Clean molded industrial plaque on left wall (no text/clutter)
        if is_left:
            plaque = [
                quad_pt(p_tl, p_tr, p_br, p_bl, 0.28, 0.44),
                quad_pt(p_tl, p_tr, p_br, p_bl, 0.74, 0.44),
                quad_pt(p_tl, p_tr, p_br, p_bl, 0.74, 0.73),
                quad_pt(p_tl, p_tr, p_br, p_bl, 0.28, 0.73),
            ]
            cv.paint_poly(plaque, TOTE_PLATE, opacity=0.76, add_sil=False, clip_mask=w_mask)
            cv.stroke(plaque, PP_SEAM, width=1.25, closed=True, opacity=0.52, clip_mask=w_mask)

        foot = [
            quad_pt(p_tl, p_tr, p_br, p_bl, 0.0, 0.89),
            quad_pt(p_tl, p_tr, p_br, p_bl, 1.0, 0.89),
            quad_pt(p_tl, p_tr, p_br, p_bl, 1.0, 1.0),
            quad_pt(p_tl, p_tr, p_br, p_bl, 0.0, 1.0),
        ]
        cv.paint_poly(
            foot, TOTE_RIB_SH if is_left else (90, 112, 126), opacity=0.38, add_sil=False, clip_mask=w_mask
        )

    # 4. Crisp front rolled rim flange
    rim_top_l = [top_w, top_s, in_s, in_w]
    rim_top_r = [top_s, top_e, in_e, in_s]
    cv.paint_gradient_poly(rim_top_l, top_w, top_s, TOTE_RIM_HI, (214, 228, 236), opacity=1.0, add_sil=True)
    cv.paint_gradient_poly(
        rim_top_r, top_s, top_e, (202, 218, 228), (180, 200, 212), opacity=1.0, add_sil=True
    )

    rim_face_l = [top_w, top_s, rim_s_b, rim_w_b]
    rim_face_r = [top_s, top_e, rim_e_b, rim_s_b]
    cv.paint_gradient_poly(
        rim_face_l, top_w, rim_s_b, (202, 219, 228), (180, 201, 213), opacity=1.0, add_sil=True
    )
    cv.paint_gradient_poly(
        rim_face_r, top_s, rim_e_b, (154, 176, 190), (132, 155, 170), opacity=1.0, add_sil=True
    )

    # Specular bevels & soft cool seams
    cv.stroke([top_w, top_s, top_e], PP_SPEC, width=1.7, opacity=0.78)
    cv.stroke([in_w, in_s, in_e], PP_SEAM, width=1.5, opacity=0.60)
    cv.stroke([top_s, bot_s], PP_SEAM, width=1.7, opacity=0.52)
    cv.stroke([rim_w_b, rim_s_b, rim_e_b], PP_SEAM, width=1.5, opacity=0.60)

    return cv.composite_256(outline_design=3.0)


# ---------------------------------------------------------------------------
# Family 2: PlasticSheet_{a,b,c,d}
# Calibrated coverage progression: ~0.155 < ~0.250 < ~0.380 < ~0.560
# ---------------------------------------------------------------------------


def _draw_film_sheet(
    canvas: VectorCanvas,
    pts,
    light_col,
    shade_col,
    edge_hi=PP_SPEC,
    edge_sh=PP_SEAM,
    opacity: float = 0.90,
    curl_corner: bool = False,
):
    """Draw a clean, crisp translucent cool-cyan-white PP film sheet with optional lifted corner."""
    if not curl_corner:
        m = canvas.paint_gradient_poly(
            pts, pts[0], pts[2], light_col, shade_col, opacity=opacity, add_sil=True
        )
        sheen = [
            (pts[0][0] * 0.72 + pts[1][0] * 0.28, pts[0][1] * 0.72 + pts[1][1] * 0.28),
            (pts[0][0] * 0.42 + pts[1][0] * 0.58, pts[0][1] * 0.42 + pts[1][1] * 0.58),
            (pts[3][0] * 0.35 + pts[2][0] * 0.65, pts[3][1] * 0.35 + pts[2][1] * 0.65),
            (pts[3][0] * 0.68 + pts[2][0] * 0.32, pts[3][1] * 0.68 + pts[2][1] * 0.32),
        ]
        canvas.paint_poly(sheen, PP_SPEC, opacity=0.30, add_sil=False, clip_mask=m)
        canvas.stroke([pts[3], pts[0], pts[1]], edge_hi, width=1.7, opacity=0.84, clip_mask=m)
        canvas.stroke([pts[1], pts[2], pts[3]], edge_sh, width=1.8, opacity=0.72, clip_mask=m)
        return m

    # Sheet with gently curled front-right corner (pts[2])
    p0, p1, p2, p3 = pts
    h_a = (p1[0] * 0.32 + p2[0] * 0.68, p1[1] * 0.32 + p2[1] * 0.68)
    h_b = (p3[0] * 0.34 + p2[0] * 0.66, p3[1] * 0.34 + p2[1] * 0.66)
    tip = (p2[0] - 16.5, p2[1] - 19.5)

    body_pts = [p0, p1, h_a, h_b, p3]
    m = canvas.paint_gradient_poly(body_pts, p0, p2, light_col, shade_col, opacity=opacity, add_sil=True)
    sheen = [
        (p0[0] * 0.70 + p1[0] * 0.30, p0[1] * 0.70 + p1[1] * 0.30),
        (p0[0] * 0.38 + p1[0] * 0.62, p0[1] * 0.38 + p1[1] * 0.62),
        (p3[0] * 0.32 + p2[0] * 0.68, p3[1] * 0.32 + p2[1] * 0.68),
        (p3[0] * 0.65 + p2[0] * 0.35, p3[1] * 0.65 + p2[1] * 0.35),
    ]
    canvas.paint_poly(sheen, PP_SPEC, opacity=0.36, add_sil=False, clip_mask=m)
    canvas.stroke([p3, p0, p1], edge_hi, width=1.8, opacity=0.88, clip_mask=m)
    canvas.stroke([p1, h_a], edge_sh, width=1.7, opacity=0.68, clip_mask=m)
    canvas.stroke([h_b, p3], edge_sh, width=1.7, opacity=0.68, clip_mask=m)

    # Clear triangular shadow beneath curled film flap
    sh_flap = [h_a, h_b, (tip[0] - 5.0, tip[1] + 6.5)]
    canvas.soft_shadow(sh_flap, color=PP_DARK_AO, opacity=0.38, blur_design=3.6, clip_mask=m)

    edge_a = quad_bezier(h_a, ((h_a[0] + tip[0]) * 0.5 + 3.5, (h_a[1] + tip[1]) * 0.5 - 2.5), tip, steps=14)
    edge_b = quad_bezier(tip, ((h_b[0] + tip[0]) * 0.5 - 2.5, (h_b[1] + tip[1]) * 0.5 + 3.5), h_b, steps=14)
    flap_pts = edge_a + edge_b[1:]
    m_flap = canvas.paint_gradient_poly(
        flap_pts,
        tip,
        ((h_a[0] + h_b[0]) * 0.5, (h_a[1] + h_b[1]) * 0.5),
        PP_SPEC,
        (158, 184, 198),
        opacity=0.96,
        add_sil=True,
    )
    canvas.stroke([h_a, h_b], PP_SEAM, width=1.5, opacity=0.62, clip_mask=m)
    canvas.stroke(flap_pts, PP_SEAM, width=1.3, closed=True, opacity=0.58, clip_mask=m_flap)
    canvas.stroke(edge_a, PP_SPEC, width=1.4, opacity=0.80, clip_mask=m_flap)
    return np.maximum(m, m_flap)


def render_sheet_a() -> Image.Image:
    """Three gracefully staggered translucent PP film sheets with a crisp lifted corner."""
    cv = VectorCanvas()
    base_rect = [(-49, -31), (49, -31), (49, 31), (-49, 31)]

    # Bottom sheet (cooler cyan-grey tint to emphasize layered translucency)
    s1 = transform_pts(base_rect, 0, 0, 121.0, 142.0, deg=-19.0, scale=1.02)
    m1 = _draw_film_sheet(cv, s1, (198, 218, 228), (154, 180, 194), opacity=0.95)

    # Middle sheet
    s2 = transform_pts(base_rect, 0, 0, 134.0, 131.0, deg=10.5, scale=1.02)
    cv.soft_shadow(
        [(p[0] + 1.8, p[1] + 3.5) for p in s2], color=PP_DARK_AO, opacity=0.30, blur_design=3.8, clip_mask=m1
    )
    m2 = _draw_film_sheet(cv, s2, (216, 232, 240), (172, 196, 210), opacity=0.90)

    # Top sheet (crisp translucent ice-white with lifted corner)
    s3 = transform_pts(base_rect, 0, 0, 126.0, 118.0, deg=-5.0, scale=1.04)
    cv.soft_shadow(
        [(p[0] + 1.8, p[1] + 4.0) for p in s3],
        color=PP_DARK_AO,
        opacity=0.32,
        blur_design=4.0,
        clip_mask=np.maximum(m1, m2),
    )
    _draw_film_sheet(cv, s3, (236, 246, 250), (192, 214, 226), opacity=0.92, curl_corner=True)

    return cv.composite_256(outline_design=2.9)


def render_sheet_b() -> Image.Image:
    """Neat industrial stack of ~12 translucent PP sheets with refined layered edges."""
    cv = VectorCanvas()

    # Refined slightly sleeker industrial sheet stack (coverage ~0.250)
    t_n = (132.0, 62.0)
    t_e = (210.0, 106.0)
    t_s = (124.0, 154.0)
    t_w = (46.0, 110.0)
    stack_h = 40.0

    b_w = (t_w[0], t_w[1] + stack_h)
    b_s = (t_s[0], t_s[1] + stack_h)
    b_e = (t_e[0], t_e[1] + stack_h)

    left_face = [t_w, t_s, b_s, b_w]
    right_face = [t_s, t_e, b_e, b_s]

    m_l = cv.paint_gradient_poly(
        left_face, t_w, b_s, (198, 216, 226), (156, 179, 193), opacity=1.0, add_sil=True
    )
    m_r = cv.paint_gradient_poly(
        right_face, t_s, b_e, (158, 181, 195), (120, 144, 160), opacity=1.0, add_sil=True
    )

    # Crisp alternating sheet-layer striations (high 64px legibility, zero black lines)
    n_layers = 10
    for i in range(1, n_layers):
        dy = stack_h * i / n_layers
        p_lw = (t_w[0], t_w[1] + dy)
        p_ls = (t_s[0], t_s[1] + dy)
        p_re = (t_e[0], t_e[1] + dy)
        cv.stroke([p_lw, p_ls], (102, 126, 141), width=1.6, opacity=0.80, clip_mask=m_l)
        cv.stroke(
            [(p_lw[0], p_lw[1] + 1.5), (p_ls[0], p_ls[1] + 1.5)],
            (228, 240, 246),
            width=1.1,
            opacity=0.62,
            clip_mask=m_l,
        )
        cv.stroke([p_ls, p_re], (76, 99, 114), width=1.6, opacity=0.85, clip_mask=m_r)
        cv.stroke(
            [(p_ls[0], p_ls[1] + 1.5), (p_re[0], p_re[1] + 1.5)],
            (184, 205, 217),
            width=1.05,
            opacity=0.55,
            clip_mask=m_r,
        )

    cv.stroke([t_s, b_s], PP_SEAM, width=1.7, opacity=0.68)

    # Top sheet surface (broad soft UL key light)
    top_face = [t_n, t_e, t_s, t_w]
    m_top = cv.paint_gradient_poly(
        top_face, t_w, t_e, (238, 247, 250), (194, 214, 226), opacity=1.0, add_sil=True
    )

    sheen = [
        (t_w[0] * 0.55 + t_n[0] * 0.45, t_w[1] * 0.55 + t_n[1] * 0.45),
        (t_w[0] * 0.25 + t_n[0] * 0.75, t_w[1] * 0.25 + t_n[1] * 0.75),
        (t_s[0] * 0.25 + t_e[0] * 0.75, t_s[1] * 0.25 + t_e[1] * 0.75),
        (t_s[0] * 0.58 + t_e[0] * 0.42, t_s[1] * 0.58 + t_e[1] * 0.42),
    ]
    cv.paint_poly(sheen, PP_SPEC, opacity=0.38, add_sil=False, clip_mask=m_top)

    # Subtle micro-lifted top-right corner accent
    h_a = (t_n[0] * 0.24 + t_e[0] * 0.76, t_n[1] * 0.24 + t_e[1] * 0.76)
    h_b = (t_s[0] * 0.26 + t_e[0] * 0.74, t_s[1] * 0.26 + t_e[1] * 0.74)
    tip = (t_e[0] - 8.5, t_e[1] - 8.0)
    cv.soft_shadow(
        [h_a, h_b, (tip[0] - 2.5, tip[1] + 3.0)],
        color=PP_DARK_AO,
        opacity=0.28,
        blur_design=2.6,
        clip_mask=m_top,
    )
    flap = [h_a, tip, h_b]
    m_fl = cv.paint_gradient_poly(flap, tip, h_b, PP_SPEC, (166, 190, 204), opacity=0.94, add_sil=True)
    cv.stroke(flap, PP_SEAM, width=1.1, closed=True, opacity=0.45, clip_mask=m_fl)

    cv.stroke([t_w, t_n, h_a], PP_SPEC, width=1.7, opacity=0.84, clip_mask=m_top)
    cv.stroke([t_w, t_s, h_b], PP_SPEC, width=1.45, opacity=0.62, clip_mask=m_top)

    return cv.composite_256(outline_design=2.95)


def _render_film_roll(
    cx_f: float,
    cy_f: float,
    cx_b: float,
    cy_b: float,
    rx: float,
    ry: float,
    tilt_deg: float,
    core_ratio: float,
    hole_ratio: float,
    n_rings: int,
    tail_len: float,
    tail_drop: float,
    outline_design: float = 3.0,
) -> Image.Image:
    """Shared high-precision industrial PP film roll renderer for _c (half roll) and _d (heavy roll)."""
    cv = VectorCanvas()

    ax = cx_b - cx_f
    ay = cy_b - cy_f
    alen = math.hypot(ax, ay)
    ux, uy = ax / alen, ay / alen
    nx, ny = uy, -ux
    if ny > 0:
        nx, ny = -nx, -ny

    rad = math.radians(tilt_deg)
    cr, sr = math.cos(rad), math.sin(rad)

    def ell_pt(cx, cy, t, scale=1.0):
        lx = rx * scale * math.cos(t)
        ly = ry * scale * math.sin(t)
        return (cx + lx * cr - ly * sr, cy + lx * sr + ly * cr)

    A = rx * (cr * nx + sr * ny)
    B = ry * (-sr * nx + cr * ny)
    t_top = math.atan2(B, A)
    t_bot = t_top + math.pi

    p_ft = ell_pt(cx_f, cy_f, t_top)
    p_fb = ell_pt(cx_f, cy_f, t_bot)
    p_bb = ell_pt(cx_b, cy_b, t_bot)

    # 1. Trailing translucent PP film tongue unrolling cleanly along roll width
    tx_dir, ty_dir = -nx, -ny
    t_f_end = (p_fb[0] + tx_dir * tail_len, p_fb[1] + ty_dir * tail_len + tail_drop)
    t_b_end = (p_bb[0] + tx_dir * tail_len, p_bb[1] + ty_dir * tail_len + tail_drop)
    t_f_root = (p_fb[0] - tx_dir * 4.5, p_fb[1] - ty_dir * 4.5)
    t_b_root = (p_bb[0] - tx_dir * 4.5, p_bb[1] - ty_dir * 4.5)

    edge_front = quad_bezier(
        t_f_root,
        ((t_f_root[0] + t_f_end[0]) * 0.5, (t_f_root[1] + t_f_end[1]) * 0.5 + tail_drop * 0.20),
        t_f_end,
        steps=16,
    )
    edge_back = quad_bezier(
        t_b_end,
        ((t_b_root[0] + t_b_end[0]) * 0.5, (t_b_root[1] + t_b_end[1]) * 0.5 + tail_drop * 0.20),
        t_b_root,
        steps=16,
    )
    tail_poly = edge_front + edge_back
    m_tail = cv.paint_gradient_poly(
        tail_poly,
        t_f_root,
        t_b_end,
        (228, 240, 246),
        (184, 206, 218),
        opacity=1.0,
        add_sil=True,
    )
    mid_f = ((t_f_root[0] + t_f_end[0]) * 0.5, (t_f_root[1] + t_f_end[1]) * 0.5)
    mid_b = ((t_b_root[0] + t_b_end[0]) * 0.5, (t_b_root[1] + t_b_end[1]) * 0.5)
    cv.stroke([mid_f, mid_b], PP_SPEC, width=8.5, opacity=0.28, clip_mask=m_tail)
    cv.stroke([t_f_end, t_b_end], PP_SPEC, width=2.0, opacity=0.84, clip_mask=m_tail)
    cv.stroke(edge_front, PP_SEAM, width=1.5, opacity=0.52, clip_mask=m_tail)

    # Cast shadow from cylinder underside onto tongue root
    sh_band = [
        t_f_root,
        t_b_root,
        (t_b_root[0] + tx_dir * (tail_len * 0.45), t_b_root[1] + ty_dir * (tail_len * 0.45)),
        (t_f_root[0] + tx_dir * (tail_len * 0.45), t_f_root[1] + ty_dir * (tail_len * 0.45)),
    ]
    cv.soft_shadow(sh_band, color=PP_DARK_AO, opacity=0.38, blur_design=5.8, clip_mask=m_tail)

    # 2. Cylindrical roll body (smooth multi-stop industrial cylindrical shading)
    t_mid1 = t_top + math.pi * 0.5
    p_m1 = ell_pt(cx_b, cy_b, t_mid1)
    if (p_m1[0] - cx_b) * ux + (p_m1[1] - cy_b) * uy >= 0:
        back_arc_ts = [t_top + math.pi * i / 36.0 for i in range(37)]
    else:
        back_arc_ts = [t_top - math.pi * i / 36.0 for i in range(37)]

    back_arc = [ell_pt(cx_b, cy_b, t) for t in back_arc_ts]
    front_arc = [ell_pt(cx_f, cy_f, t) for t in reversed(back_arc_ts)]
    body_poly = back_arc + front_arc
    m_body = cv.paint_poly(body_poly, PP_MID, opacity=1.0, add_sil=True)

    ys, xs = np.where(m_body > 0)
    if len(xs) > 0:
        y0, y1 = int(ys.min()), int(ys.max()) + 1
        x0, x1 = int(xs.min()), int(xs.max()) + 1
        gx = cv.gx[:, x0:x1]
        gy = cv.gy[y0:y1, :]
        r_eff = (p_ft[0] - cx_f) * nx + (p_ft[1] - cy_f) * ny
        s = ((gx - cx_f) * nx + (gy - cy_f) * ny) / max(abs(r_eff), 1e-4)
        s = np.clip(s, -1.0, 1.0)

        highlight = np.exp(-(((s - 0.42) / 0.35) ** 2))
        upper_tone = np.clip((s + 1.0) * 0.5, 0.0, 1.0)
        bounce = np.exp(-(((s + 0.85) / 0.22) ** 2)) * 0.15

        u_ax = ((gx - cx_f) * ux + (gy - cy_f) * uy) / max(alen, 1e-4)
        u_ax = np.clip(u_ax, 0.0, 1.0)
        ax_mod = 1.02 - 0.055 * u_ax

        c_sh = np.array((136, 160, 175), dtype=np.float32)
        c_mid = np.array((202, 220, 229), dtype=np.float32)
        c_hi = np.array((246, 251, 253), dtype=np.float32)

        t_base = np.power(upper_tone, 0.86)
        col = c_sh[None, None, :] * (1.0 - t_base[:, :, None]) + c_mid[None, None, :] * t_base[:, :, None]
        col = col * (1.0 - 0.66 * highlight[:, :, None]) + c_hi[None, None, :] * (
            0.66 * highlight[:, :, None]
        )
        col = col + np.array((24, 30, 35), dtype=np.float32)[None, None, :] * bounce[:, :, None]
        col = np.clip(col * ax_mod[:, :, None], 0.0, 255.0)

        a = (m_body[y0:y1, x0:x1].astype(np.float32) / 255.0)[:, :, None]
        cv.rgb[y0:y1, x0:x1] = cv.rgb[y0:y1, x0:x1] * (1.0 - a) + col * a

    # Subtle longitudinal film-lap seam line along the upper roll body
    lap_t = t_top + (0.28 if (p_m1[0] - cx_b) * ux + (p_m1[1] - cy_b) * uy >= 0 else -0.28)
    cv.stroke(
        [ell_pt(cx_f, cy_f, lap_t), ell_pt(cx_b, cy_b, lap_t)],
        PP_SEAM,
        width=1.15,
        opacity=0.25,
        clip_mask=m_body,
    )

    # 3. Front end-face (concentric PP film layers + industrial kraft roll core)
    face_pts = ellipse_pts(cx_f, cy_f, rx, ry, angle_deg=tilt_deg, steps=72)
    m_face = cv.paint_gradient_poly(
        face_pts,
        (cx_f - rx * 0.72, cy_f - ry * 0.72),
        (cx_f + rx * 0.82, cy_f + ry * 0.82),
        (236, 245, 248),
        (174, 195, 207),
        opacity=1.0,
        add_sil=True,
    )

    cv.stroke(face_pts, PP_SEAM, width=1.9, closed=True, opacity=0.64, clip_mask=m_face)
    cv.stroke(
        ellipse_pts(cx_f, cy_f, rx - 1.6, ry - 1.6, angle_deg=tilt_deg, steps=64),
        PP_SPEC,
        width=1.25,
        closed=True,
        opacity=0.58,
        clip_mask=m_face,
    )

    # Concentric wound film rings (crisp cool-grey grooves + soft bright layer edges)
    for i in range(1, n_rings + 1):
        frac = core_ratio + (0.94 - core_ratio) * (i / (n_rings + 1))
        ring_pts = ellipse_pts(cx_f, cy_f, rx * frac, ry * frac, angle_deg=tilt_deg, steps=64)
        cv.stroke(ring_pts, (114, 138, 153), width=1.35, closed=True, opacity=0.68, clip_mask=m_face)
        if i % 2 == 1:
            ring_hi = ellipse_pts(
                cx_f, cy_f, rx * (frac + 0.018), ry * (frac + 0.018), angle_deg=tilt_deg, steps=64
            )
            cv.stroke(ring_hi, PP_SPEC, width=0.95, closed=True, opacity=0.40, clip_mask=m_face)

    # Industrial kraft-paper/cardboard roll core
    core_outer = ellipse_pts(cx_f, cy_f, rx * core_ratio, ry * core_ratio, angle_deg=tilt_deg, steps=56)
    m_core = cv.paint_gradient_poly(
        core_outer,
        (cx_f - rx * core_ratio, cy_f - ry * core_ratio),
        (cx_f + rx * core_ratio, cy_f + ry * core_ratio),
        CORE_LIGHT,
        CORE_DARK,
        opacity=1.0,
        add_sil=False,
        clip_mask=m_face,
    )
    cv.stroke(core_outer, (104, 88, 70), width=1.4, closed=True, opacity=0.76, clip_mask=m_face)

    # Inner hollow tube cavity
    hole_pts = ellipse_pts(cx_f, cy_f, rx * hole_ratio, ry * hole_ratio, angle_deg=tilt_deg, steps=48)
    m_hole = cv.paint_gradient_poly(
        hole_pts,
        (cx_f + rx * hole_ratio * 0.6, cy_f + ry * hole_ratio * 0.6),
        (cx_f - rx * hole_ratio * 0.6, cy_f - ry * hole_ratio * 0.6),
        CORE_MID,
        CORE_HOLE,
        opacity=1.0,
        add_sil=False,
        clip_mask=m_core,
    )
    deep_hole = ellipse_pts(
        cx_f - rx * hole_ratio * 0.22,
        cy_f - ry * hole_ratio * 0.20,
        rx * hole_ratio * 0.85,
        ry * hole_ratio * 0.85,
        angle_deg=tilt_deg,
        steps=40,
    )
    cv.paint_poly(deep_hole, CORE_HOLE, opacity=0.76, add_sil=False, clip_mask=m_hole)
    cv.stroke(hole_pts, (86, 74, 60), width=1.25, closed=True, opacity=0.70, clip_mask=m_core)

    return cv.composite_256(outline_design=outline_design)


def render_sheet_c() -> Image.Image:
    """Half-used angled industrial PP film roll (~ -28 deg, coverage ~0.38)."""
    return _render_film_roll(
        cx_f=64.0,
        cy_f=158.0,
        cx_b=192.0,
        cy_b=86.0,
        rx=30.0,
        ry=46.0,
        tilt_deg=-29.0,
        core_ratio=0.47,
        hole_ratio=0.30,
        n_rings=4,
        tail_len=27.0,
        tail_drop=6.0,
        outline_design=3.0,
    )


def render_sheet_d() -> Image.Image:
    """Heavy full-wound industrial PP film roll (coverage ~0.56, well-centered with safe margins)."""
    return _render_film_roll(
        cx_f=80.0,
        cy_f=142.0,
        cx_b=176.0,
        cy_b=82.0,
        rx=52.0,
        ry=71.0,
        tilt_deg=-26.0,
        core_ratio=0.29,
        hole_ratio=0.18,
        n_rings=7,
        tail_len=36.0,
        tail_drop=9.0,
        outline_design=3.0,
    )


PNG_OPTIONS = {"optimize": False}
RENDERERS = {
    "PlasticGranule_a": render_granule_a,
    "PlasticGranule_b": render_granule_b,
    "PlasticGranule_c": render_granule_c,
    "PlasticGranule_d": render_granule_d,
    "PlasticSheet_a": render_sheet_a,
    "PlasticSheet_b": render_sheet_b,
    "PlasticSheet_c": render_sheet_c,
    "PlasticSheet_d": render_sheet_d,
}
