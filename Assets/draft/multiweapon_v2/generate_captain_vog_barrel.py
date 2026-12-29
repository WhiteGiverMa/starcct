#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
JBL-40D 'Captain' Compact Arm-Integrated 40mm VOG Grenade Barrel & Ammo Icons Generator.
Imports PolyCanvas, PALETTES, and SSAA helpers from generate_tracked_sentry_v2.py
to guarantee 100% color-triad, outline, and zero-halo parity with Captain's 3 hull liveries.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
from PIL import Image, ImageDraw

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import generate_tracked_sentry_v2 as v2  # noqa: E402

MOD_ROOT = Path(r"G:\dev\starcct")
WEAP_OUT = MOD_ROOT / "Textures" / "Things" / "Item" / "Equipment" / "WeaponRanged"
ICON_OUT = MOD_ROOT / "Textures" / "UI" / "Icons"
HULL_DIR = MOD_ROOT / "Textures" / "Things" / "Pawn" / "Mech" / "Captain"
PREVIEW_OUT = SCRIPT_DIR / "captain_vog_preview.png"


def render_captain_vog40_barrel(pal: dict, livery_key: str) -> v2.PolyCanvas:
    """
    Compact sci-fi left-arm integrated 40mm VOG grenade launcher barrel.
    1024 design space @ 4x SSAA -> downsampled to 512x512.
    Pivot is LOCKED at (512, 512) -> (256, 256) in 512px space so RimWorld rotates
    cleanly around the left shoulder/elbow trunnion without offset drift.
    """
    cv = v2.PolyCanvas(1024, 4)
    cx, cy = 512.0, 512.0

    # 1. Pure arm-integrated 40mm barrel pod (no external underslung magazine/drum)

    # 2. Rear armored elbow/shoulder trunnion collar & hydraulic recoil cap (x = 342..474)
    # Compact rear recoil damper cap
    cv.add_matte_cylinder_h(
        344.0, 412.0, cy, 34.0, 36.0,
        pal["gun_hi"], pal["gun_mid"], pal["gun_low"], sep_px=0.0,
    )
    r_ec, m_ec = cv.add_assembly(
        v2.machined_box(336.0, cy - 38.0, 360.0, cy + 38.0, 6.0, 0.0, 0.0, 6.0),
        pal["chassis_low"], sep_px=0.0,
    )
    cv.fill_facet(r_ec, m_ec, v2.rect_pts(336.0, cy - 38.0, 360.0, cy - 18.0), pal["chassis_mid"])

    # Heavy shoulder-arm trunnion mounting block (x = 408..496, centered near pivot)
    cuff_pts = [
        (408, cy - 66), (438, cy - 78), (496, cy - 78),
        (496, cy + 78), (438, cy + 78), (408, cy + 66),
    ]
    r_cf, m_cf = cv.add_assembly(cuff_pts, pal["chassis_mid"], pal["sep"], sep_px=2.6)
    cv.fill_facet(r_cf, m_cf, [(408, cy - 66), (438, cy - 78), (496, cy - 78), (496, cy - 52), (408, cy - 52)], pal["chassis_hi"])
    cv.fill_facet(r_cf, m_cf, [(408, cy + 50), (496, cy + 50), (496, cy + 78), (438, cy + 78), (408, cy + 66)], pal["chassis_low"])
    cv.fill_facet(r_cf, m_cf, v2.rect_pts(422.0, cy - 22.0, 444.0, cy + 22.0), pal["cavity"])

    # 3. Stout 40mm Launcher Barrel & Reinforced Muzzle Ring (x = 738..868, stubby & thick!)
    cv.add_matte_cylinder_h(
        734.0, 834.0, cy, 42.0, 40.5,
        pal["gun_hi"], pal["gun_mid"], pal["gun_low"], sep_px=0.0,
    )
    # Subtle barrel reinforcement rib
    r_br, m_br = cv.add_assembly(
        v2.machined_box(768.0, cy - 45.0, 790.0, cy + 45.0, 2.0, 2.0, 2.0, 2.0),
        pal["chassis_mid"], pal["sep"], sep_px=2.2,
    )
    cv.fill_facet(r_br, m_br, v2.rect_pts(768.0, cy - 45.0, 790.0, cy - 26.0), pal["chassis_hi"])
    cv.fill_facet(r_br, m_br, v2.rect_pts(768.0, cy + 26.0, 790.0, cy + 45.0), pal["chassis_low"])

    # Thick 40mm muzzle collar / blast lip (x = 826..870, height = 104px)
    muz_pts = [
        (826, cy - 48), (840, cy - 54), (864, cy - 54), (872, cy - 44),
        (872, cy + 44), (864, cy + 54), (840, cy + 54), (826, cy + 48),
    ]
    r_mz, m_mz = cv.add_assembly(muz_pts, pal["gun_mid"], pal["sep"], sep_px=2.8)
    cv.fill_facet(r_mz, m_mz, [(826, cy - 48), (840, cy - 54), (864, cy - 54), (872, cy - 44), (872, cy - 28), (826, cy - 26)], pal["gun_hi"])
    cv.fill_facet(r_mz, m_mz, [(826, cy + 26), (872, cy + 28), (872, cy + 44), (864, cy + 54), (840, cy + 54), (826, cy + 48)], pal["gun_low"])
    # 2 compact side gas vents on muzzle collar
    cv.fill_facet(r_mz, m_mz, v2.rect_pts(844.0, cy - 22.0, 858.0, cy - 5.0), pal["cavity"])
    cv.fill_facet(r_mz, m_mz, v2.rect_pts(844.0, cy + 5.0, 858.0, cy + 22.0), pal["cavity"])

    # 4. Main Arm-Integrated Armored Forearm Shroud (x = 468..748, y = 434..588)
    shroud_pts = [
        (468, cy - 68), (496, cy - 82), (718, cy - 82), (748, cy - 62),
        (748, cy + 62), (718, cy + 78), (492, cy + 78), (468, cy + 64),
    ]
    r_sh, m_sh = cv.add_assembly(shroud_pts, pal["body_mid"], pal["sep"], sep_px=3.0, tier_val=1)
    # Top sloped bevel + bottom shadow bevel
    cv.fill_facet(r_sh, m_sh, [(468, cy - 68), (496, cy - 82), (718, cy - 82), (748, cy - 62), (748, cy - 48), (468, cy - 48)], pal["body_hi"], tier_val=0)
    cv.fill_facet(r_sh, m_sh, [(468, cy + 48), (748, cy + 48), (748, cy + 62), (718, cy + 78), (492, cy + 78), (468, cy + 64)], pal["body_low"], tier_val=2)

    if livery_key == "RedWhiteMecha":
        cv.fill_facet(r_sh, m_sh, [(468, cy - 68), (544, cy - 82), (528, cy - 48), (468, cy - 48)], pal["sec_hi"])
        cv.fill_facet(r_sh, m_sh, [(680, cy - 82), (718, cy - 82), (748, cy - 62), (748, cy + 62), (718, cy + 78), (686, cy + 78)], pal["sec_mid"])

    cv.apply_camo(r_sh, m_sh, pal, [
        ("dark", [(470, cy - 66), (596, cy - 82), (572, cy + 36), (470, cy + 28)]),
        ("sand", [(624, cy - 82), (746, cy - 52), (732, cy + 64), (636, cy + 42)]),
    ])

    # Subtle panel seam + same-layer ordnance stencil bar + cooling slots
    cv.stroke_seam(r_sh, m_sh, [(686, cy - 78), (686, cy + 74)], v2.scale_rgb(pal["body_mid"], 0.78), 2.6)
    cv.fill_facet(r_sh, m_sh, [(652, cy - 38), (670, cy - 38), (662, cy + 34), (644, cy + 34)], pal["stencil"], opacity=0.92)

    # Machined trunnion pivot disc centered strictly at (512, 512)
    cv.fill_circle_clipped(r_sh, m_sh, cx, cy, 28.0, pal["chassis_mid"])
    cv.fill_circle_clipped(r_sh, m_sh, cx, cy, 19.0, pal["chassis_hi"])
    cv.stroke_seam(r_sh, m_sh, [(cx - 13.0, cy + 13.0), (cx + 13.0, cy - 13.0)], pal["chassis_low"], 6.0)

    # Compact recessed breech ejection port (forward of trunnion, x = 556..636)
    cv.fill_facet(r_sh, m_sh, v2.machined_box(556.0, cy - 26.0, 636.0, cy + 16.0, 3.0, 3.0, 3.0, 3.0), pal["cavity"])
    cv.fill_facet(r_sh, m_sh, v2.rect_pts(564.0, cy - 18.0, 626.0, cy + 10.0), pal["bolt_steel"])
    cv.fill_facet(r_sh, m_sh, v2.rect_pts(564.0, cy - 18.0, 626.0, cy - 11.0), v2.scale_rgb(pal["bolt_steel"], 1.12))

    # 3 crisp lower cooling louvres
    for lx in (560.0, 582.0, 604.0):
        cv.stroke_seam(r_sh, m_sh, [(lx, cy + 54), (lx + 8.0, cy + 70)], pal["cavity"], 4.4)

    # 5. Low-profile top grenade sight / ballistic lug (x = 524..646, y = 408..434)
    lug_pts = [(528, cy - 100), (546, cy - 110), (632, cy - 110), (646, cy - 96), (646, cy - 81), (528, cy - 81)]
    lug_col = pal["chassis_mid"] if livery_key == "RedWhiteMecha" else pal["sec_mid"]
    r_lg, m_lg = cv.add_assembly(lug_pts, lug_col, pal["sep"], sep_px=2.5)
    cv.fill_facet(r_lg, m_lg, [(528, cy - 100), (546, cy - 110), (632, cy - 110), (642, cy - 99), (528, cy - 99)], v2.scale_rgb(lug_col, 1.16))
    cv.fill_facet(r_lg, m_lg, v2.rect_pts(620.0, cy - 103.0, 644.0, cy - 85.0), pal["optic_ink"])
    cv.fill_facet(r_lg, m_lg, v2.rect_pts(624.0, cy - 100.0, 636.0, cy - 95.0), pal["optic_glint"])

    return cv


def render_vog_ammo_icon(emp: bool) -> Image.Image:
    """Generates a crisp 128x128 Gizmo icon for 40mm VOG Frag or EMP grenade (4x SSAA)."""
    S = 512
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Dark military metallic casing + colored warhead band
    if not emp:
        band_hi = (224, 92, 68, 255)
        band_mid = (188, 62, 46, 255)
        accent = (242, 196, 88, 255)
        body_mid = (78, 86, 74, 255)
        body_hi = (102, 112, 96, 255)
        body_low = (52, 58, 50, 255)
    else:
        band_hi = (92, 196, 238, 255)
        band_mid = (52, 146, 196, 255)
        accent = (168, 234, 255, 255)
        body_mid = (68, 78, 90, 255)
        body_hi = (92, 104, 118, 255)
        body_low = (46, 54, 64, 255)

    brass_mid = (168, 142, 86, 255)
    brass_hi = (198, 172, 112, 255)
    brass_low = (124, 102, 58, 255)
    outline = (16, 18, 20, 255)

    # Draw vertical 40mm VOG grenade cartridge rotated slightly (-28 deg) for classic RimWorld icon readability
    base = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    bd = ImageDraw.Draw(base)

    cx = 256
    # Outer silhouette first (thick black border)
    def draw_shell(pad: int, fill_override=None):
        # Nose ogive (y = 84..216)
        bd.ellipse([cx - 72 - pad, 84 - pad, cx + 72 + pad, 260 + pad], fill=fill_override or body_mid)
        # Main cylindrical grenade body (y = 172..322)
        bd.rectangle([cx - 72 - pad, 172 - pad, cx + 72 + pad, 324 + pad], fill=fill_override or body_mid)
        # Lower 40mm brass driving band / case (y = 324..416)
        bd.rectangle([cx - 76 - pad, 320 - pad, cx + 76 + pad, 412 + pad], fill=fill_override or brass_mid)
        # Case rim (y = 408..430)
        bd.rectangle([cx - 82 - pad, 404 - pad, cx + 82 + pad, 428 + pad], fill=fill_override or brass_low)

    draw_shell(14, outline)
    draw_shell(0, None)

    # Highlight & shadow facets on body
    bd.rectangle([cx - 56, 172, cx - 22, 320], fill=body_hi)
    bd.rectangle([cx + 28, 172, cx + 72, 320], fill=body_low)
    bd.pieslice([cx - 72, 84, cx + 72, 260], 195, 255, fill=body_hi)
    bd.pieslice([cx - 72, 84, cx + 72, 260], 295, 355, fill=body_low)

    # Fuse tip
    bd.rectangle([cx - 24, 82, cx + 24, 108], fill=(138, 142, 148, 255))
    bd.rectangle([cx - 18, 86, cx - 2, 104], fill=(176, 180, 186, 255))

    # Colored ordnance identification band (y = 176..226)
    bd.rectangle([cx - 72, 178, cx + 72, 224], fill=band_mid)
    bd.rectangle([cx - 56, 178, cx - 18, 224], fill=band_hi)
    # Thin crisp separator seams
    bd.rectangle([cx - 72, 174, cx + 72, 180], fill=(24, 26, 29, 255))
    bd.rectangle([cx - 72, 224, cx + 72, 230], fill=(24, 26, 29, 255))
    bd.rectangle([cx - 76, 318, cx + 76, 326], fill=(24, 26, 29, 255))

    # Brass case shading
    bd.rectangle([cx - 58, 326, cx - 24, 404], fill=brass_hi)
    bd.rectangle([cx + 30, 326, cx + 76, 404], fill=brass_low)

    # Frag vs EMP motif on middle band (y = 240..308)
    if not emp:
        # Subtle frag scoring grid lines + warm warning diamond
        for gy in (252, 274, 296):
            bd.line([(cx - 68, gy), (cx + 68, gy)], fill=(34, 38, 34, 255), width=5)
        for gx in (cx - 42, cx - 14, cx + 14, cx + 42):
            bd.line([(gx, 234), (gx, 314)], fill=(34, 38, 34, 255), width=5)
        bd.polygon([(cx, 246), (cx + 22, 274), (cx, 302), (cx - 22, 274)], fill=accent)
    else:
        # Crisp electric bolt emblem
        bolt = [
            (cx + 8, 236), (cx - 22, 276), (cx - 2, 276),
            (cx - 12, 312), (cx + 24, 268), (cx + 3, 268),
        ]
        bd.polygon(bolt, fill=accent)

    rot = base.rotate(-26.0, resample=Image.Resampling.BICUBIC, expand=False)
    out = rot.resize((128, 128), Image.Resampling.LANCZOS)
    arr = np.array(out)
    # Enforce zero transparent RGB and zero semitransparent non-black halo
    a = arr[:, :, 3]
    arr[a == 0, :3] = 0
    semi = (a > 0) & (a < 255)
    arr[semi, :3] = 0
    return Image.fromarray(arr, mode="RGBA")


def main() -> None:
    WEAP_OUT.mkdir(parents=True, exist_ok=True)
    ICON_OUT.mkdir(parents=True, exist_ok=True)

    barrels: Dict[str, Image.Image] = {}
    for lkey, _, _ in v2.LIVERIES:
        pal = v2.PALETTES[lkey]
        cv = render_captain_vog40_barrel(pal, lkey)
        _, im_512 = cv.export_sprites(out_sizes=(1024, 512), outer_outline_design=10.8, concave_protect_design=18.0)
        out_path = WEAP_OUT / f"CaptainVOG40_{lkey}.png"
        im_512.save(out_path, format="PNG", compress_level=9)
        m = v2.audit_rgba_sprite(im_512)
        assert m["transparent_rgb_nonzero"] == 0, f"Halo in {out_path}"
        assert m["semitransparent_nonblack"] == 0, f"Semi halo in {out_path}"
        barrels[lkey] = im_512
        print(f"OK: {out_path.name} bbox={m['bbox']} luma={m['median_luma']:.1f}")

    frag_icon = render_vog_ammo_icon(emp=False)
    emp_icon = render_vog_ammo_icon(emp=True)
    frag_icon.save(ICON_OUT / "VOG40_Ammo_Frag.png", format="PNG", compress_level=9)
    emp_icon.save(ICON_OUT / "VOG40_Ammo_EMP.png", format="PNG", compress_level=9)
    print("OK: VOG40_Ammo_Frag.png & VOG40_Ammo_EMP.png")

    # Build a compact verification sheet (BlackIron/GreenCamo/RedWhiteMecha barrels + South/East/West/North mounted poses + icons)
    W, H = 1200, 620
    board = Image.new("RGBA", (W, H), (36, 40, 46, 255))
    bd = ImageDraw.Draw(board)
    font = v2.get_font(16, bold=True)

    # Top row: 3 standalone barrels + 2 icons
    for i, (lkey, cname, _) in enumerate(v2.LIVERIES):
        x0 = 20 + i * 280
        bd.rectangle([x0, 20, x0 + 260, 270], fill=(78, 84, 92), outline=(22, 24, 28), width=2)
        v2.paste_fit(board, barrels[lkey], (x0 + 8, 28, x0 + 252, 240), pad=4)
        bd.text((x0 + 12, 244), f"CaptainVOG40_{lkey}", fill=(235, 238, 242), font=font)

    # Icons panel
    bd.rectangle([860, 20, 1180, 270], fill=(64, 70, 78), outline=(22, 24, 28), width=2)
    board.paste(frag_icon, (895, 76), frag_icon)
    board.paste(emp_icon, (1035, 76), emp_icon)
    bd.text((905, 218), "VOG Frag", fill=(235, 238, 242), font=font)
    bd.text((1045, 218), "VOG EMP", fill=(235, 238, 242), font=font)

    # Bottom row: Captain BlackIron South / East / West / North with compact VOG40 integrated on left arm
    body_map = {
        ori: Image.open(HULL_DIR / f"BlackIron_{ori}.png").convert("RGBA")
        for ori in ("south", "north", "east")
    }
    poses = [
        ("south", body_map["south"], (366.0, 226.0), 156.0, True),
        ("east", body_map["east"], (292.0, 212.0), 90.0, False),
        ("west", body_map["east"].transpose(Image.Transpose.FLIP_LEFT_RIGHT), (512.0 - 252.0, 232.0), 270.0, True),
        ("north", body_map["north"], (146.0, 244.0), 346.0, False),
    ]
    scale_vog = 1.25 / 1.85
    for idx, (pname, body_im, anchor, aim_deg, in_front) in enumerate(poses):
        x0 = 20 + idx * 290
        bd.rectangle([x0, 290, x0 + 275, 595], fill=(84, 92, 82), outline=(22, 24, 28), width=2)
        comp = Image.new("RGBA", (600, 600), (0, 0, 0, 0))
        ox = oy = 44
        if not in_front:
            v2.place_weapon_layer(comp, barrels["BlackIron"], (ox + anchor[0], oy + anchor[1]), scale_vog, aim_deg, (256.0, 256.0))
        comp.alpha_composite(body_im, (ox, oy))
        if in_front:
            v2.place_weapon_layer(comp, barrels["BlackIron"], (ox + anchor[0], oy + anchor[1]), scale_vog, aim_deg, (256.0, 256.0))
        v2.paste_fit(board, comp, (x0 + 8, 298, x0 + 267, 560), pad=4)
        bd.text((x0 + 12, 566), f"Captain ({pname}) + VOG40", fill=(235, 238, 242), font=font)

    board.save(PREVIEW_OUT, format="PNG", compress_level=9)
    print(f"OK: Preview saved to {PREVIEW_OUT}")


if __name__ == "__main__":
    main()
