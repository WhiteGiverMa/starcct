#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
StarCCT Multi-Weapon Mechanoid System — V2 Sprite Generator (Groups 3 & 4)
  Group 3A: Roof Remote Defense Station V2 (`UltralightCIWS145_<Livery>.png`, 4 Liveries)
            - Keeps 100% complete standalone roof turret silhouette (pivot locked at 256,256; ZERO notches cut for sub-weapons!)
            - Breaks up V1's dead flat 282x148 port gray slab into 3 sculpted mechanical tiers:
                1. Exposed multi-tier slewing-ring lip & forward/aft trunnion cradle shoulders
                2. 4-plane stealth-chamfered programmable-ammo cassette with dual recessed cam-latch slots & ribs
                3. Elevated stepped armored feed bridge & link-ejection chute separated by crisp elevation shadow drop
            - Elevates the rear-top Cross Flat-Panel AESA Radar in 3D top-down relief:
                * Recessed pedestal shadow cavity + twin hydraulic elevation actuator struts underneath
                * Visible angled 3D dark T/R electronics rear housing with heat-sink fin slots behind the tilted array
                * Directional 4-quadrant sky-lit tilted radome array face + beveled frame
            - De-toyed dark ink-coated EO/IR optical apertures on starboard forward gimbal pod.

  Group 3B: Universal Self-Contained Coaxial Sub-Weapon V2 (`CoaxialMG_<Livery>.png`, 4 Liveries)
            - 100% complete, self-contained, centered standalone top-down weapon sprite (complete rear buffer/solenoid,
              complete polyhedral receiver, compact port-side ammo cassette, ventilated shroud, fluted barrel & flash hider;
              ZERO cutouts or asymmetric tie-arms!)
            - When composited onto Yangtze Turtle's roof turret, placed directly on the LOWER Z-layer (below main turret)
              at a port-forward local offset: rear receiver & ammo box tuck naturally beneath the main turret while the
              ventilated shroud, barrel, and flash suppressor project cleanly forward!

  Group 4:  Yangtze Turtle (`IndustrialPikeman`) "De-Toy-Eye" Synchronized Upgrade (`<Livery>[_Moving]_<south|north|east>.png`)
            - Preserves 100% bit-identical outer hull/track alpha silhouette & 4 liveries x dual stances (24 PNGs)
            - Replaces bright sky-blue/cyan toy windshield & yellow/red bumper bulbs with deep ink-coated 3-prism
              armored periscope dark vision slits and military blackout louvers.

Hard Invariants:
  - Output exclusively under C:/Users/A1337/AppData/Local/Temp/opencode/multiweapon_v2_carbon/
  - Zero modifications to G:/dev/starcct
  - All standalone RGBA PNGs enforce transparent_rgb_nonzero == 0 and semitransparent_nonblack == 0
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

from generate_tracked_sentry_v2 import (
    LayoutAuditor,
    PolyCanvas,
    audit_rgba_sprite,
    chamfer_rect,
    draw_stage,
    get_font,
    hex_rgb,
    machined_box,
    paste_fit,
    rect_pts,
    reg_ngon,
    scale_rgb,
)

cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)

STARCCT_TEX = Path(r"G:\dev\starcct\Textures")
V1_PIKEMAN_DIR = STARCCT_TEX / "Things" / "Pawn" / "Mech" / "IndustrialPikeman"
V1_CIWS_DIR = STARCCT_TEX / "Things" / "Item" / "Equipment" / "WeaponRanged"

OUT_ROOT = Path(r"C:\Users\A1337\AppData\Local\Temp\opencode\multiweapon_v2_carbon")
CIWS_V2_DIR = OUT_ROOT / "sprites" / "ciws145_v2"
CIWS_V2_1024_DIR = OUT_ROOT / "sprites" / "ciws145_v2_1024"
COAX_V2_DIR = OUT_ROOT / "sprites" / "coaxial_mg_v2"
COAX_V2_1024_DIR = OUT_ROOT / "sprites" / "coaxial_mg_v2_1024"
PIKEMAN_V2_DIR = OUT_ROOT / "sprites" / "pikeman_v2"
COMP_DIR = OUT_ROOT / "composites" / "pikeman_v2"

LIVERIES_4 = [
    ("BlackIron", "黑铁涂装", "Cold-Forged Matte Black-Iron"),
    ("GreenCamo", "军绿迷彩", "PLA Woodland Splinter Camo"),
    ("DesertCamo", "沙漠迷彩", "Arid Gobi Splinter Camo"),
    ("RedWhiteMecha", "红白机甲", "Ceramic Titanium & Deep Crimson"),
]
ORIENTATIONS = ["south", "north", "east"]
STANCES = ["braced", "moving"]

# Under-layer local offset & scale for universal standalone CoaxialMG_V2 under UltralightCIWS145_V2 (in 512px turret space):
# Main turret drawSize = 2.05; standalone CoaxialMG drawSize = 1.13 -> scale ratio = 1.13 / 2.05 = 0.55
COAX_UNDER_SCALE = 0.55
COAX_UNDER_CENTER_512 = (306.0, 218.0)  # Rear receiver & ammo box 100% tucked under turret; front shroud & barrel emerge ahead!


# ===========================================================================
# Palettes for Roof Defense Station V2 & Universal Coaxial MG V2
# ===========================================================================
def get_turret_palette(livery: str) -> dict:
    if livery == "BlackIron":
        return {
            "sep": (22, 24, 27),
            "base_dark": (44, 47, 50),
            "base_mid": (58, 62, 66),
            "plate_mid": (74, 78, 83),
            "plate_mid_plus": (83, 88, 93),
            "plate_light": (93, 98, 103),
            "radome": (114, 119, 124),
            "radome_rim": (80, 84, 89),
            "radome_grid": (88, 92, 97),
            "gun_dark": (36, 38, 41),
            "gun_mid": (52, 55, 59),
            "gun_hi": (70, 74, 79),
            "bolt_steel": (96, 100, 105),
            "cavity": (24, 26, 29),
            "optic_ink": (20, 24, 28),
            "optic_coat": (32, 38, 44),
            "optic_glint": (74, 88, 98),
            "accent": (152, 50, 44),
            "coil_accent": (148, 116, 58),
            "camo": None,
        }
    if livery == "GreenCamo":
        return {
            "sep": (21, 24, 20),
            "base_dark": hex_rgb("#3B4330"),
            "base_mid": hex_rgb("#4D573E"),
            "plate_mid": hex_rgb("#636E4E"),
            "plate_mid_plus": hex_rgb("#6F7B58"),
            "plate_light": hex_rgb("#7C8863"),
            "radome": hex_rgb("#9AA382"),
            "radome_rim": hex_rgb("#6D7757"),
            "radome_grid": hex_rgb("#7B8465"),
            "gun_dark": (36, 39, 36),
            "gun_mid": (51, 55, 51),
            "gun_hi": (69, 73, 69),
            "bolt_steel": (92, 96, 90),
            "cavity": (24, 26, 24),
            "optic_ink": (20, 25, 27),
            "optic_coat": (31, 39, 41),
            "optic_glint": (74, 90, 92),
            "accent": hex_rgb("#B5AC86"),
            "coil_accent": hex_rgb("#AE9E72"),
            "camo": {
                "dark": (hex_rgb("#546042"), hex_rgb("#434D34"), hex_rgb("#333B28"), hex_rgb("#4B563B")),
                "sand": (hex_rgb("#96916B"), hex_rgb("#827E5B"), hex_rgb("#666347"), hex_rgb("#8C8863")),
            },
        }
    if livery == "DesertCamo":
        return {
            "sep": (26, 22, 19),
            "base_dark": hex_rgb("#705D46"),
            "base_mid": hex_rgb("#8A755A"),
            "plate_mid": hex_rgb("#A89476"),
            "plate_mid_plus": hex_rgb("#B4A081"),
            "plate_light": hex_rgb("#C1AB8D"),
            "radome": hex_rgb("#D0C1A8"),
            "radome_rim": hex_rgb("#9B876B"),
            "radome_grid": hex_rgb("#AC997E"),
            "gun_dark": (38, 38, 36),
            "gun_mid": (53, 53, 50),
            "gun_hi": (71, 71, 68),
            "bolt_steel": (96, 95, 91),
            "cavity": (25, 24, 22),
            "optic_ink": (21, 25, 28),
            "optic_coat": (33, 38, 42),
            "optic_glint": (76, 88, 94),
            "accent": hex_rgb("#5A4836"),
            "coil_accent": hex_rgb("#94724C"),
            "camo": {
                "dark": (hex_rgb("#8D6E4C"), hex_rgb("#7A5E40"), hex_rgb("#5E4831"), hex_rgb("#846646")),
                "sand": (hex_rgb("#70805A"), hex_rgb("#5F6D4C"), hex_rgb("#49543A"), hex_rgb("#687753")),
            },
        }
    if livery == "RedWhiteMecha":
        return {
            "sep": (23, 25, 29),
            "base_dark": hex_rgb("#76211F"),
            "base_mid": hex_rgb("#9C2D2A"),
            "plate_mid": hex_rgb("#B8C0C8"),
            "plate_mid_plus": hex_rgb("#C4CCD4"),
            "plate_light": hex_rgb("#D0D7DE"),
            "radome": hex_rgb("#DCE2E8"),
            "radome_rim": hex_rgb("#9BA4AF"),
            "radome_grid": hex_rgb("#ACB5C0"),
            "gun_dark": (37, 40, 44),
            "gun_mid": (52, 56, 61),
            "gun_hi": (70, 75, 81),
            "bolt_steel": (102, 107, 113),
            "cavity": (24, 26, 30),
            "optic_ink": (20, 26, 29),
            "optic_coat": (31, 40, 43),
            "optic_glint": (76, 94, 98),
            "accent": hex_rgb("#9C2D2A"),
            "coil_accent": hex_rgb("#BA8534"),
            "camo": None,
        }
    raise ValueError(livery)


# ===========================================================================
# GROUP 3A: Roof Remote Defense Station V2 (`UltralightCIWS145`, 1024 @ 4x SSAA)
# ===========================================================================
def build_ciws145_v2(livery: str) -> Tuple[Image.Image, Image.Image]:
    """Rebuilds UltralightCIWS145 with deep multi-tier mechanical relief (pivot = 512, 512)."""
    pal = get_turret_palette(livery)
    cv = PolyCanvas(1024, 4)
    cx, cy = 512.0, 512.0

    # --- TIER 0: Exposed Lower Circular/16-Gon Turret Slewing Ring Lip & Clamping Lugs ---
    # Peeks cleanly around the octagonal cradle corners to break up the flat outer slab!
    ring_outer = reg_ngon(474.0, cy, 152.0, 148.0, n=16, phase_deg=11.25)
    r_rng, m_rng = cv.add_assembly(ring_outer, pal["gun_dark"], pal["sep"], sep_px=0.0, tier_val=2)
    cv.fill_facet(r_rng, m_rng, rect_pts(318.0, 360.0, 628.0, 430.0), pal["gun_mid"], tier_val=1)
    # Recessed slewing bearing raceway moat + 6 perimeter clamping lugs
    cv.fill_facet(r_rng, m_rng, reg_ngon(474.0, cy, 139.0, 135.0, n=16, phase_deg=11.25), pal["cavity"])
    for ang_d in (42.0, 138.0, 218.0, 318.0):
        rad = math.radians(ang_d)
        lx = 474.0 + 143.0 * math.cos(rad)
        ly = cy + 139.0 * math.sin(rad)
        cv.fill_circle_clipped(r_rng, m_rng, lx, ly, 7.5, pal["bolt_steel"])
        cv.fill_circle_clipped(r_rng, m_rng, lx, ly, 3.0, pal["cavity"])

    # --- TIER 1: Sculpted Octagonal Stealth Turret Cradle (Rear Servo Bustle + Forward Trunnion Saddle) ---
    cradle_pts = [
        (304, 424), (352, 378), (576, 378), (626, 428),
        (626, 596), (576, 646), (352, 646), (304, 600),
    ]
    r_crd, m_crd = cv.add_assembly(cradle_pts, pal["base_mid"], pal["sep"], sep_px=2.2, tier_val=1)
    # Port-upper lit bevel & starboard-lower shadow bevel
    cv.fill_facet(r_crd, m_crd, [(304, 424), (352, 378), (576, 378), (620, 422), (352, 408)], scale_rgb(pal["base_mid"], 1.16), tier_val=0)
    cv.fill_facet(r_crd, m_crd, [(304, 600), (352, 646), (576, 646), (626, 596), (576, 616), (352, 616)], pal["base_dark"], tier_val=2)

    # Exposed forward-port trunnion cheek structure (x = 566..624, y = 386..478) & aft servo bustle block
    cv.fill_facet(r_crd, m_crd, [(566, 384), (622, 428), (622, 476), (566, 476)], pal["gun_mid"])
    cv.fill_facet(r_crd, m_crd, rect_pts(580.0, 412.0, 612.0, 424.0), pal["cavity"])
    cv.fill_facet(r_crd, m_crd, rect_pts(580.0, 434.0, 612.0, 446.0), pal["cavity"])
    # Rear-port & rear-starboard stepped power/servo deck + cooling louvers
    cv.fill_facet(r_crd, m_crd, rect_pts(304.0, 436.0, 366.0, 590.0), pal["base_dark"])
    for gy in (604.0, 616.0, 628.0):
        cv.fill_facet(r_crd, m_crd, rect_pts(364.0, gy - 3.0, 428.0, gy + 3.0), pal["cavity"])

    # --- TIER 2A: Sculpted Multi-Plane Port-Side Programmable-Ammo Cassette (x = 294..472, y = 338..474) ---
    # Breaks V1's single 282x148 flat gray slab into an angled polyhedral magazine box + exposed cradle corners!
    cassette_pts = [
        (294, 374), (328, 338), (464, 338), (474, 348),
        (474, 468), (458, 476), (314, 476), (294, 456),
    ]
    r_cas, m_cas = cv.add_assembly(cassette_pts, pal["plate_mid"], pal["sep"], sep_px=2.6, tier_val=1)
    # Plane 1: Steep outer-port lit stealth slope (y = 338..370)
    cv.fill_facet(r_cas, m_cas, [(294, 374), (328, 338), (464, 338), (474, 348), (474, 368), (326, 368)], pal["plate_light"], tier_val=0)
    # Plane 2: Aft angled chamfer facet (x = 294..330)
    cv.fill_facet(r_cas, m_cas, [(294, 374), (326, 368), (326, 448), (294, 456)], pal["plate_mid_plus"], tier_val=3)
    # Plane 3: Inner downward shadow slope toward central receiver (y = 448..476)
    cv.fill_facet(r_cas, m_cas, [(294, 456), (326, 448), (474, 448), (474, 468), (458, 476), (314, 476)], pal["base_dark"], tier_val=2)

    cv.apply_camo(r_cas, m_cas, pal, [
        ("dark", [(296, 344), (392, 338), (376, 468), (296, 452)]),
        ("sand", [(408, 346), (474, 358), (472, 464), (398, 448)]),
    ])

    # Dual deep-charcoal quick-release cam-latch slots + machined steel latch tongues + ribs & stencil bar
    for lx in (350.0, 416.0):
        cv.fill_facet(r_cas, m_cas, rect_pts(lx, 356.0, lx + 26.0, 373.0), pal["cavity"])
        cv.fill_facet(r_cas, m_cas, rect_pts(lx + 5.0, 358.0, lx + 21.0, 366.0), pal["bolt_steel"])
    cv.stroke_seam(r_cas, m_cas, [(396, 370), (396, 446)], scale_rgb(pal["plate_mid"], 0.77), 2.6)
    # Recessed dark ammo-bus channel
    cv.fill_facet(r_cas, m_cas, rect_pts(344.0, 424.0, 448.0, 433.0), pal["cavity"])
    cv.fill_facet(r_cas, m_cas, rect_pts(348.0, 426.0, 376.0, 431.0), pal["coil_accent"])
    cv.fill_facet(r_cas, m_cas, rect_pts(310.0, 378.0, 321.0, 442.0), pal["accent"], opacity=0.92)

    # --- TIER 2B: Stepped Higher-Elevation Armored Feed Bridge & Link-Ejection Chute (x = 472..574, y = 368..486) ---
    # Deep charcoal step shadow trench at x = 468..476 separating lower cassette from elevated feed bridge!
    cv.fill_facet(r_cas, m_cas, rect_pts(466.0, 344.0, 474.0, 474.0), pal["cavity"])

    bridge_pts = [
        (474, 372), (542, 372), (574, 402),
        (574, 486), (474, 486),
    ]
    r_brg, m_brg = cv.add_assembly(bridge_pts, pal["plate_mid_plus"], pal["sep"], sep_px=2.6, tier_val=3)
    # Angled port feed-chute ramp (y = 372..410) + raised flat top feed-pawl cover deck (y = 410..480)
    cv.fill_facet(r_brg, m_brg, [(474, 372), (542, 372), (574, 402), (474, 408)], pal["plate_mid"], tier_val=1)
    cv.fill_facet(r_brg, m_brg, machined_box(482.0, 410.0, 566.0, 482.0, 3.0, 3.0, 2.0, 2.0), pal["plate_light"], tier_val=0)
    cv.apply_camo(r_brg, m_brg, pal, [
        ("sand", [(476, 372), (558, 382), (546, 456), (476, 444)]),
    ])
    # Forward link-ejection slot + feed-cover hinge pins + ~0.78x step seam
    cv.stroke_seam(r_brg, m_brg, [(482, 410), (566, 410)], scale_rgb(pal["plate_mid"], 0.76), 2.4)
    cv.fill_facet(r_brg, m_brg, rect_pts(534.0, 382.0, 562.0, 398.0), pal["cavity"])
    for hx in (496.0, 542.0):
        cv.fill_facet(r_brg, m_brg, rect_pts(hx, 472.0, hx + 14.0, 485.0), pal["gun_mid"])

    # --- TIER 2C: Articulated Starboard-Forward (+Y) Gimbaled EO/IR Sight Pod (x = 458..618, y = 538..656) ---
    eo_pts = [
        (458, 538), (604, 538), (618, 552),
        (618, 636), (598, 656), (472, 656), (458, 642),
    ]
    r_eo, m_eo = cv.add_assembly(eo_pts, pal["plate_mid"], pal["sep"], sep_px=2.6, tier_val=1)
    cv.fill_facet(r_eo, m_eo, rect_pts(458.0, 538.0, 614.0, 556.0), pal["plate_light"], tier_val=0)
    cv.fill_facet(r_eo, m_eo, rect_pts(458.0, 634.0, 618.0, 656.0), pal["base_dark"], tier_val=2)
    cv.apply_camo(r_eo, m_eo, pal, [
        ("dark", [(476, 544), (604, 544), (616, 648), (492, 648)]),
    ])
    # Azimuth/elevation gimbal neck slot at rear + raised top armor cap
    cv.fill_facet(r_eo, m_eo, rect_pts(466.0, 554.0, 480.0, 636.0), pal["cavity"])
    cv.fill_facet(r_eo, m_eo, machined_box(486.0, 556.0, 590.0, 632.0, 3.0, 3.0, 3.0, 3.0), pal["plate_light"])
    cv.stroke_seam(r_eo, m_eo, [(536, 558), (536, 630)], scale_rgb(pal["plate_mid"], 0.78), 2.2)

    # Recessed De-Toyed Deep Ink-Coated Dual Optical/FLIR Windows (zero bright blue!)
    cv.fill_facet(r_eo, m_eo, rect_pts(590.0, 556.0, 618.0, 632.0), pal["cavity"])
    # Upper wide FLIR window + lower laser rangefinder window
    cv.fill_facet(r_eo, m_eo, rect_pts(596.0, 563.0, 615.0, 594.0), pal["optic_ink"])
    cv.fill_facet(r_eo, m_eo, rect_pts(597.0, 582.0, 614.0, 593.0), pal["optic_coat"])
    cv.fill_facet(r_eo, m_eo, rect_pts(598.0, 565.0, 608.0, 571.0), pal["optic_glint"])
    cv.fill_facet(r_eo, m_eo, rect_pts(596.0, 602.0, 615.0, 625.0), pal["optic_ink"])
    cv.fill_facet(r_eo, m_eo, rect_pts(598.0, 604.0, 606.0, 609.0), pal["optic_glint"])

    # --- TIER 3: Central 14.5x114mm KPV Heavy Machine Gun, Frustum Shroud & Perforated Barrel (x = 272..1002) ---
    # Orthogonal stepped breech buffer block (x = 272..366)
    r_tl, m_tl = cv.add_assembly(machined_box(272.0, cy - 23.0, 366.0, cy + 23.0, 4.0, 0.0, 0.0, 4.0), pal["gun_dark"], pal["sep"], sep_px=2.3)
    cv.fill_facet(r_tl, m_tl, rect_pts(272.0, cy - 23.0, 366.0, cy - 10.0), pal["gun_mid"])
    cv.fill_facet(r_tl, m_tl, rect_pts(284.0, cy - 5.0, 326.0, cy + 6.0), pal["cavity"])

    # Main KPV receiver housing (x = 366..614)
    r_rv, m_rv = cv.add_assembly(rect_pts(366.0, cy - 27.0, 614.0, cy + 27.0), pal["gun_mid"], pal["sep"], sep_px=2.6)
    cv.fill_facet(r_rv, m_rv, rect_pts(366.0, cy - 27.0, 614.0, cy - 15.0), pal["gun_hi"])
    cv.fill_facet(r_rv, m_rv, rect_pts(366.0, cy + 15.0, 614.0, cy + 27.0), pal["gun_dark"])
    cv.fill_facet(r_rv, m_rv, rect_pts(454.0, cy - 11.5, 596.0, cy + 11.5), pal["cavity"])
    cv.fill_facet(r_rv, m_rv, rect_pts(464.0, cy - 7.5, 588.0, cy + 7.5), pal["gun_dark"])
    cv.fill_facet(r_rv, m_rv, rect_pts(524.0, cy - 4.5, 584.0, cy + 4.5), pal["bolt_steel"])

    # Faceted Frustum Root Shroud (x = 614..722)
    frustum_pts = [(614, cy - 33.0), (722, cy - 19.5), (722, cy + 19.5), (614, cy + 33.0)]
    r_fr, m_fr = cv.add_assembly(frustum_pts, pal["plate_mid"], pal["sep"], sep_px=2.4)
    cv.fill_facet(r_fr, m_fr, [(614, cy - 33.0), (722, cy - 19.5), (722, cy - 8.0), (614, cy - 14.0)], pal["plate_light"])
    cv.fill_facet(r_fr, m_fr, [(614, cy + 14.0), (722, cy + 8.0), (722, cy + 19.5), (614, cy + 33.0)], pal["base_dark"])
    cv.fill_facet(r_fr, m_fr, [(630, cy - 5.0), (706, cy - 3.8), (706, cy + 3.8), (630, cy + 5.0)], pal["cavity"])

    # Perforated Cooling Jacket (x = 722..844) + 14.5mm Heavy Barrel (x = 844..944) + Fuze Coil + Brake
    r_jk, m_jk = cv.add_matte_cylinder_h(722.0, 844.0, cy, 16.0, 16.0, pal["gun_hi"], pal["gun_mid"], pal["gun_dark"], pal["sep"], sep_px=2.0)
    for hx in (742.0, 768.0, 794.0, 820.0):
        cv.fill_facet(r_jk, m_jk, rect_pts(hx - 4.8, cy - 4.4, hx + 4.8, cy + 4.4), pal["cavity"])

    cv.add_matte_cylinder_h(844.0, 944.0, cy, 11.8, 11.0, pal["gun_hi"], pal["gun_mid"], pal["gun_dark"], pal["sep"], sep_px=1.9)

    r_pg, m_pg = cv.add_assembly(rect_pts(886.0, cy - 15.2, 926.0, cy + 15.2), pal["base_mid"], pal["sep"], sep_px=2.0)
    cv.fill_facet(r_pg, m_pg, rect_pts(886.0, cy - 15.2, 926.0, cy - 6.5), pal["plate_light"])
    cv.fill_facet(r_pg, m_pg, rect_pts(886.0, cy + 6.5, 926.0, cy + 15.2), pal["gun_dark"])
    cv.fill_facet(r_pg, m_pg, rect_pts(902.0, cy - 15.2, 910.0, cy + 15.2), pal["coil_accent"])

    r_mb, m_mb = cv.add_assembly(chamfer_rect(944.0, cy - 17.2, 1002.0, cy + 17.2, 3.0), pal["gun_mid"], pal["sep"], sep_px=2.0)
    cv.fill_facet(r_mb, m_mb, rect_pts(944.0, cy - 17.2, 1002.0, cy - 8.5), pal["gun_hi"])
    cv.fill_facet(r_mb, m_mb, rect_pts(944.0, cy + 8.5, 1002.0, cy + 17.2), pal["gun_dark"])
    for px in (955.0, 976.0):
        cv.fill_facet(r_mb, m_mb, rect_pts(px, cy - 8.8, px + 11.0, cy + 8.8), pal["cavity"])

    # --- TIER 4: 3D Elevated Tilted Cross Flat-Panel AESA Radar (Pedestal Shadow Cavity + 3D Back-Box + Tilted Array) ---
    # 4A. Deep charcoal elevation pedestal shadow cavity cast onto cradle/receiver deck (-X/+Y directional overhang!)
    pedestal_well = chamfer_rect(310.0, 480.0, 444.0, 620.0, 6.0)
    cv.add_assembly(pedestal_well, pal["cavity"], pal["sep"], sep_px=0.0)

    # Twin hydraulic elevation actuator struts connecting rear bustle to tilted radar back-housing
    for sy in (506.0, 576.0):
        r_st, m_st = cv.add_assembly(rect_pts(298.0, sy - 6.5, 340.0, sy + 6.5), pal["gun_dark"], sep_px=0.0)
        cv.fill_facet(r_st, m_st, rect_pts(314.0, sy - 3.5, 340.0, sy + 3.5), pal["bolt_steel"])

    # 4B. Visible 3D angled rear T/R electronics housing & heat-sink fins behind (-X) the tilted radome face
    tr_back_pts = [
        (314, 486), (344, 474),
        (344, 608), (314, 598),
    ]
    r_trb, m_trb = cv.add_assembly(tr_back_pts, pal["gun_mid"], pal["sep"], sep_px=2.2)
    cv.fill_facet(r_trb, m_trb, [(314, 486), (344, 474), (344, 502), (314, 508)], pal["gun_hi"])
    cv.fill_facet(r_trb, m_trb, [(314, 574), (344, 582), (344, 608), (314, 598)], pal["gun_dark"])
    for hy in (514.0, 532.0, 550.0, 568.0):
        cv.fill_facet(r_trb, m_trb, rect_pts(317.0, hy - 2.6, 338.0, hy + 2.6), pal["cavity"])

    # 4C. Tilted Square AESA Radome Bezel & 4-Quadrant Sky-Lit Dielectric Array Face (x = 336..450, y = 470..608)
    aesa_bezel = chamfer_rect(336.0, 470.0, 450.0, 608.0, 5.5)
    r_af, m_af = cv.add_assembly(aesa_bezel, pal["radome_rim"], pal["sep"], sep_px=2.8)
    # Lit top-port & forward-right bevel edges (radar tilted upward & forward toward +X/-Y!)
    cv.fill_facet(r_af, m_af, [(336, 470), (450, 470), (450, 596), (436, 596), (436, 484), (336, 484)], scale_rgb(pal["radome_rim"], 1.18))
    # Dark bottom-starboard & aft bevel overhang
    cv.fill_facet(r_af, m_af, [(336, 592), (450, 592), (450, 608), (336, 608)], pal["base_dark"])
    cv.fill_facet(r_af, m_af, rect_pts(336.0, 484.0, 348.0, 608.0), pal["base_dark"])

    # Inner tilted AESA array face (x = 348..438, y = 482..594) with 4-quadrant directional tilt shading!
    f_x0, f_y0, f_x1, f_y1 = 348.0, 482.0, 438.0, 594.0
    f_mx, f_my = 0.5 * (f_x0 + f_x1), 0.5 * (f_y0 + f_y1)
    cv.fill_facet(r_af, m_af, chamfer_rect(f_x0, f_y0, f_x1, f_y1, 3.0), pal["radome"])
    # Upper-forward quadrant catches strongest sky reflection; lower-aft quadrant slightly deeper
    cv.fill_facet(r_af, m_af, rect_pts(f_mx, f_y0, f_x1, f_my), scale_rgb(pal["radome"], 1.09))
    cv.fill_facet(r_af, m_af, rect_pts(f_x0, f_y0, f_mx, f_my), scale_rgb(pal["radome"], 1.04))
    cv.fill_facet(r_af, m_af, rect_pts(f_x0, f_my, f_mx, f_y1), scale_rgb(pal["radome"], 0.94))

    # Crisp cross microstrip seam + subtle upper/right catchlight & 4 corner calibration tabs (ZERO inner black!)
    cv.stroke_seam(r_af, m_af, [(f_mx, f_y0 + 3.0), (f_mx, f_y1 - 3.0)], scale_rgb(pal["radome_grid"], 0.88), 2.6)
    cv.stroke_seam(r_af, m_af, [(f_x0 + 3.0, f_my), (f_x1 - 3.0, f_my)], scale_rgb(pal["radome_grid"], 0.88), 2.6)
    cv.stroke_seam(r_af, m_af, [(f_mx + 2.4, f_y0 + 4.0), (f_mx + 2.4, f_y1 - 4.0)], scale_rgb(pal["radome"], 1.11), 1.6)
    for cx_c, cy_c in ((f_x0 + 7.0, f_y0 + 7.0), (f_x1 - 7.0, f_y0 + 7.0), (f_x0 + 7.0, f_y1 - 7.0), (f_x1 - 7.0, f_y1 - 7.0)):
        cv.fill_facet(r_af, m_af, rect_pts(cx_c - 3.0, cy_c - 3.0, cx_c + 3.0, cy_c + 3.0), pal["radome_rim"])

    im_1024, im_512 = cv.export_sprites(out_sizes=(1024, 512), outer_outline_design=10.6, concave_protect_design=18.0)
    return im_1024, im_512


# ===========================================================================
# GROUP 3B: Universal Self-Contained Coaxial Sub-Weapon V2 (`CoaxialMG`, 1024 @ 4x SSAA)
#   100% Complete Centered Top-Down Sprite (Zero Cutouts, Zero Asymmetric Tie-Arms!)
# ===========================================================================
def build_coaxial_mg_v2(livery: str) -> Tuple[Image.Image, Image.Image]:
    """Builds a 100% complete, self-contained, centered top-down Coaxial MG sprite."""
    pal = get_turret_palette(livery)
    cv = PolyCanvas(1024, 4)
    cy = 520.0  # Bore axis slightly below 512 so receiver + port ammo box center cleanly around y=512!

    # 1. Rear Orthogonal Hydraulic Buffer & Solenoid Firing Unit (x = 128..252)
    r_bf, m_bf = cv.add_matte_cylinder_h(
        128.0, 206.0, cy, 19.0, 21.0,
        pal["gun_hi"], pal["gun_mid"], pal["gun_dark"], sep_px=0.0,
    )
    cv.fill_facet(r_bf, m_bf, rect_pts(128.0, cy - 19.0, 144.0, cy + 19.0), pal["gun_dark"])

    sol_pts = machined_box(198.0, cy - 36.0, 254.0, cy + 36.0, 5.0, 0.0, 0.0, 5.0)
    r_sl, m_sl = cv.add_assembly(sol_pts, pal["gun_dark"], sep_px=0.0)
    cv.fill_facet(r_sl, m_sl, rect_pts(198.0, cy - 36.0, 254.0, cy - 18.0), pal["gun_mid"])
    cv.fill_facet(r_sl, m_sl, rect_pts(210.0, cy - 6.0, 242.0, cy + 6.0), pal["coil_accent"])

    # 2. Compact Self-Contained Port-Side (-Y) Programmable Box Ammo Cassette (x = 282..486, y = 406..474)
    box_pts = [
        (282, 430), (306, 406), (462, 406), (486, 428),
        (486, 474), (282, 474),
    ]
    r_bx, m_bx = cv.add_assembly(box_pts, pal["plate_mid"], pal["sep"], sep_px=0.0, tier_val=1)
    cv.fill_facet(r_bx, m_bx, [(282, 430), (306, 406), (462, 406), (486, 428), (282, 428)], pal["plate_light"], tier_val=0)
    cv.fill_facet(r_bx, m_bx, rect_pts(282.0, 456.0, 486.0, 474.0), pal["base_dark"], tier_val=2)
    cv.apply_camo(r_bx, m_bx, pal, [
        ("dark", [(316, 406), (398, 406), (382, 474), (302, 474)]),
    ])
    cv.fill_facet(r_bx, m_bx, rect_pts(368.0, 416.0, 398.0, 428.0), pal["cavity"])
    cv.fill_facet(r_bx, m_bx, rect_pts(374.0, 418.0, 392.0, 424.0), pal["bolt_steel"])
    cv.stroke_seam(r_bx, m_bx, [(416, 410), (416, 470)], scale_rgb(pal["plate_mid"], 0.77), 2.4)
    cv.fill_facet(r_bx, m_bx, rect_pts(298.0, 418.0, 310.0, 462.0), pal["accent"], opacity=0.92)

    # 3. Tapered Ventilated Barrel Shroud + Fluted Heavy Coaxial Barrel + Gas Block + Slotted Flash Suppressor (x = 532..896)
    cv.add_matte_cylinder_h(688.0, 834.0, cy, 15.0, 13.8, pal["gun_hi"], pal["gun_mid"], pal["gun_dark"], sep_px=0.0)

    # Quick-change gas regulator collar (x = 758..788)
    r_gc, m_gc = cv.add_assembly(machined_box(758.0, cy - 19.5, 788.0, cy + 19.5, 2.0, 2.0, 2.0, 2.0), pal["base_mid"], pal["sep"], sep_px=2.2)
    cv.fill_facet(r_gc, m_gc, rect_pts(758.0, cy - 19.5, 788.0, cy - 8.0), pal["plate_light"])
    cv.fill_facet(r_gc, m_gc, rect_pts(758.0, cy + 8.0, 788.0, cy + 19.5), pal["gun_dark"])
    cv.fill_facet(r_gc, m_gc, rect_pts(770.0, cy - 19.5, 777.0, cy + 19.5), pal["coil_accent"])

    # Tapered slotted coaxial flash suppressor (x = 830..898, distinct silhouette vs 14.5mm rectangular brake!)
    fh_pts = [
        (830, cy - 18.5), (846, cy - 21.5), (886, cy - 18.0), (898, cy - 12.0),
        (898, cy + 12.0), (886, cy + 18.0), (846, cy + 21.5), (830, cy + 18.5),
    ]
    r_fh, m_fh = cv.add_assembly(fh_pts, pal["gun_mid"], pal["sep"], sep_px=2.2)
    cv.fill_facet(r_fh, m_fh, [(830, cy - 18.5), (846, cy - 21.5), (886, cy - 18.0), (886, cy - 8.0), (830, cy - 8.0)], pal["gun_hi"])
    cv.fill_facet(r_fh, m_fh, [(830, cy + 8.0), (886, cy + 8.0), (886, cy + 18.0), (846, cy + 21.5), (830, cy + 18.5)], pal["gun_dark"])
    cv.fill_facet(r_fh, m_fh, rect_pts(848.0, cy - 6.5, 882.0, cy + 6.5), pal["cavity"])

    # Polygonal ventilated cooling shroud (x = 530..690, 4 bold dark cooling slots)
    shroud_pts = [(530, cy - 33.0), (690, cy - 25.0), (690, cy + 25.0), (530, cy + 33.0)]
    r_sh, m_sh = cv.add_assembly(shroud_pts, pal["gun_mid"], pal["sep"], sep_px=2.4)
    cv.fill_facet(r_sh, m_sh, [(530, cy - 33.0), (690, cy - 25.0), (690, cy - 10.5), (530, cy - 14.0)], pal["gun_hi"])
    cv.fill_facet(r_sh, m_sh, [(530, cy + 14.0), (690, cy + 10.5), (690, cy + 25.0), (530, cy + 33.0)], pal["gun_dark"])
    cv.fill_facet(r_sh, m_sh, rect_pts(530.0, cy - 33.0, 552.0, cy + 33.0), pal["base_mid"])
    cv.stroke_seam(r_sh, m_sh, [(552, cy - 31), (552, cy + 31)], pal["cavity"], 2.4)
    for vx in (568.0, 598.0, 628.0, 658.0):
        cv.fill_facet(r_sh, m_sh, rect_pts(vx, cy - 7.5, vx + 16.0, cy + 7.5), pal["cavity"])

    # 4. Complete Polyhedral Top-Down Armored Receiver Housing (x = 248..534, y = 468..572)
    recv_pts = [
        (248, cy - 42), (272, cy - 52), (512, cy - 52), (534, cy - 36),
        (534, cy + 36), (512, cy + 52), (272, cy + 52), (248, cy + 42),
    ]
    r_rc, m_rc = cv.add_assembly(recv_pts, pal["plate_mid"], pal["sep"], sep_px=2.8, tier_val=1)
    cv.fill_facet(r_rc, m_rc, [(248, cy - 42), (272, cy - 52), (512, cy - 52), (534, cy - 36), (248, cy - 28)], pal["plate_light"], tier_val=0)
    cv.fill_facet(r_rc, m_rc, [(248, cy + 28), (534, cy + 36), (512, cy + 52), (272, cy + 52), (248, cy + 42)], pal["base_dark"], tier_val=2)

    cv.apply_camo(r_rc, m_rc, pal, [
        ("dark", [(266, cy - 52), (376, cy - 52), (354, cy + 22), (256, cy + 18)]),
        ("sand", [(406, cy - 26), (524, cy - 44), (524, cy + 44), (420, cy + 42)]),
    ])
    # Top feed-pawl cover slab + recessed bolt track (pure tonal blocks, zero closed black lines!)
    cv.fill_facet(r_rc, m_rc, rect_pts(326.0, cy - 42.0, 488.0, cy - 18.0), pal["plate_light"])
    cv.fill_facet(r_rc, m_rc, rect_pts(296.0, cy - 14.0, 502.0, cy + 14.0), pal["cavity"])
    cv.fill_facet(r_rc, m_rc, rect_pts(304.0, cy - 10.0, 494.0, cy + 10.0), pal["gun_dark"])
    cv.fill_facet(r_rc, m_rc, rect_pts(388.0, cy - 5.5, 482.0, cy + 5.5), pal["bolt_steel"])

    # Starboard charging-handle slider lug (self-contained detail)
    r_ch, m_ch = cv.add_assembly(machined_box(406.0, cy + 50.0, 456.0, cy + 65.0, 0.0, 0.0, 3.5, 3.5), pal["gun_mid"], pal["sep"], sep_px=2.0)
    cv.fill_facet(r_ch, m_ch, rect_pts(416.0, cy + 55.0, 446.0, cy + 61.0), pal["cavity"])

    im_1024, im_512 = cv.export_sprites(out_sizes=(1024, 512), outer_outline_design=11.0, concave_protect_design=18.0)
    return im_1024, im_512


def composite_turret_under_stack_512(
    ciws_v2_512: Image.Image,
    coax_standalone_512: Image.Image,
    recoil_px_512: int = 0,
) -> Image.Image:
    """Mounts the 100% standalone centered CoaxialMG_V2 directly on the LOWER Z-layer (Z < Main Turret)
    at port-forward local offset `COAX_UNDER_CENTER_512` (318, 208) scaled by `COAX_UNDER_SCALE` (0.56).
    Rear receiver & ammo box tuck cleanly under UltralightCIWS145_V2 while shroud & barrel project forward!
    """
    out = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    c_sz = max(1, int(round(512 * COAX_UNDER_SCALE)))
    coax_s = coax_standalone_512.resize((c_sz, c_sz), Image.Resampling.LANCZOS)
    px = int(round(COAX_UNDER_CENTER_512[0] - c_sz / 2.0)) - recoil_px_512
    py = int(round(COAX_UNDER_CENTER_512[1] - c_sz / 2.0))

    # Z-Order: Lower Layer = Standalone CoaxialMG_V2; Upper Layer = UltralightCIWS145_V2
    out.alpha_composite(coax_s, (px, py))
    out.alpha_composite(ciws_v2_512, (0, 0))

    arr = np.array(out)
    arr[arr[:, :, 3] == 0, :3] = 0
    return Image.fromarray(arr, mode="RGBA")


# ===========================================================================
# GROUP 4: Yangtze Turtle (`IndustrialPikeman`) "De-Toy-Eye" Synchronized Upgrade
#   Loads generate_mech_pikeman_carbon.py geometry 1:1 (preserving 100% bit-identical
#   hull/track alpha silhouettes & socket offsets) and upgrades the front observation
#   casemate window & bumper/tail bulbs to deep ink-coated 3-prism tank periscope slits!
# ===========================================================================
def build_de_toyed_pikeman_v2_sprites() -> Tuple[Dict[Tuple[str, str, str], Image.Image], Dict[str, dict]]:
    import importlib.util

    src_path = Path(r"G:\dev\starcct\Assets\draft\mech_pikeman_carbon\generate_mech_pikeman_carbon.py")
    spec = importlib.util.spec_from_file_location("pikeman_v1_mod", src_path)
    assert spec is not None and spec.loader is not None
    pmod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pmod)

    # Dark ink-coated anti-reflection tank periscope palette overrides (zero neon sky-blue, zero red LED!)
    OPTIC_OVERRIDES = {
        "BlackIron": {
            "visor_deep": (19, 23, 27),
            "visor_main": (29, 34, 40),
            "visor_hi": (72, 84, 94),
            "tail_light": (42, 45, 49),
        },
        "GreenCamo": {
            "visor_deep": (19, 24, 26),
            "visor_main": (29, 36, 38),
            "visor_hi": (72, 86, 88),
            "tail_light": (42, 46, 41),
        },
        "DesertCamo": {
            "visor_deep": (21, 24, 27),
            "visor_main": (32, 37, 41),
            "visor_hi": (76, 86, 92),
            "tail_light": (52, 48, 44),
        },
        "RedWhiteMecha": {
            "visor_deep": (19, 24, 28),
            "visor_main": (29, 37, 41),
            "visor_hi": (74, 90, 95),
            "tail_light": (48, 52, 57),
        },
    }

    def upgrade_south_periscope(cv, pal: dict) -> None:
        """Overpaints V1's wide sky-blue windshield & yellow bulbs (add_alpha=False -> 100% identical hull silhouette!)
        with a recessed 3-prism deep ink-coated armored periscope array + blackout louvers.
        """
        # Repaint clean visor_housing face inside (202..310, 329..385) before carving narrow armored periscope slits
        cv.fill_poly(pmod.rect_pts(203.0, 330.0, 309.0, 383.0), pal["sec_main"], add_alpha=False)
        cv.fill_poly(pmod.rect_pts(203.0, 375.0, 309.0, 385.0), pal["sec_low"], add_alpha=False)

        # Deep recessed armored periscope embrasure (narrower ballistic height y = 337..356 vs V1's tall y = 334..360)
        cv.fill_poly(pmod.chamfer_rect(209.0, 336.0, 303.0, 356.5, 2.5), pal["recess"], add_alpha=False)
        cv.fill_poly(pmod.rect_pts(211.5, 338.5, 300.5, 354.0), pal["sec_low"], add_alpha=False)

        # 3 narrow deep ink-coated tank periscope prisms separated by thick armored mullions
        prisms = [
            (214.0, 236.5),
            (243.0, 269.0),
            (275.5, 298.0),
        ]
        for px0, px1 in prisms:
            cv.fill_poly(pmod.rect_pts(px0, 340.0, px1, 352.0), pal["visor_deep"], add_alpha=False)
            cv.fill_poly(pmod.rect_pts(px0 + 0.8, 346.5, px1 - 0.8, 351.2), pal["visor_main"], add_alpha=False)
            # Tiny restrained anti-reflective slate glint at upper-left prism corner
            gw = min(8.5, (px1 - px0) * 0.38)
            cv.fill_poly(
                [(px0 + 1.2, 341.0), (px0 + 1.2 + gw, 341.0), (px0 + gw - 0.8, 343.3), (px0 + 1.2, 343.3)],
                pal["visor_hi"],
                add_alpha=False,
            )

        # Thick armored vertical mullions with subtle top catchlight
        for mx0, mx1 in ((236.5, 243.0), (269.0, 275.5)):
            cv.fill_poly(pmod.rect_pts(mx0, 337.0, mx1, 355.5), pal["sec_main"], add_alpha=False)
            cv.fill_poly(pmod.rect_pts(mx0, 337.0, mx1, 340.0), pal["sec_hi"], add_alpha=False)

        # Armored military blackout louver slots replacing V1's two bright yellow bumper lights (lx = 216, 296)
        for lx in (216.0, 296.0):
            cv.fill_poly(pmod.rect_pts(lx - 6.5, 369.5, lx + 6.5, 377.0), pal["recess"], add_alpha=False)
            cv.fill_poly(pmod.rect_pts(lx - 5.0, 371.5, lx + 5.0, 374.2), pal["metal_low"], add_alpha=False)

    def upgrade_east_periscope(cv, pal: dict) -> None:
        """Overpaints V1's _east sky-blue front window, yellow front bulb, and red rear bulb (add_alpha=False)."""
        cv.fill_poly([(410, 233), (458, 233), (460, 266), (410, 267)], pal["sec_main"], add_alpha=False)
        # Narrowed recessed 2-prism armored periscope embrasure facing +X
        cv.fill_poly([(413, 238), (456, 238), (457, 254.5), (413, 254.5)], pal["recess"], add_alpha=False)
        for px0, px1 in ((415.5, 433.5), (439.5, 454.5)):
            cv.fill_poly(pmod.rect_pts(px0, 240.5, px1, 252.0), pal["visor_deep"], add_alpha=False)
            cv.fill_poly(pmod.rect_pts(px0 + 0.6, 246.8, px1 - 0.6, 251.2), pal["visor_main"], add_alpha=False)
            gw = min(6.5, (px1 - px0) * 0.42)
            cv.fill_poly(
                [(px0 + 1.0, 241.3), (px0 + 1.0 + gw, 241.3), (px0 + gw - 0.6, 243.5), (px0 + 1.0, 243.5)],
                pal["visor_hi"],
                add_alpha=False,
            )
        cv.fill_poly(pmod.rect_pts(433.5, 238.5, 439.5, 254.0), pal["sec_main"], add_alpha=False)

        # Replace front yellow rectangle (440..449, 272..278) & rear red tail light (64..74, 274..281) with dark blackout slits
        cv.fill_poly(pmod.rect_pts(439.0, 271.5, 449.5, 278.5), pal["recess"], add_alpha=False)
        cv.fill_poly(pmod.rect_pts(440.5, 273.5, 448.0, 276.0), pal["metal_low"], add_alpha=False)
        cv.fill_poly(pmod.rect_pts(63.5, 273.5, 74.5, 281.5), pal["recess"], add_alpha=False)
        cv.fill_poly(pmod.rect_pts(65.0, 275.8, 73.0, 278.8), pal["metal_low"], add_alpha=False)

    def upgrade_north_blackout(cv, pal: dict) -> None:
        """Replaces V1's _north bright red tail lamps with military blackout slits (add_alpha=False)."""
        for tx in (208.0, 304.0):
            cv.fill_poly(pmod.rect_pts(tx - 7.5, 384.0, tx + 7.5, 391.0), pal["recess"], add_alpha=False)
            cv.fill_poly(pmod.rect_pts(tx - 5.5, 386.2, tx + 5.5, 388.8), pal["metal_low"], add_alpha=False)

    sprites_out: Dict[Tuple[str, str, str], Image.Image] = {}
    metrics_out: Dict[str, dict] = {}

    render_fns = {
        "south": (pmod.render_south, upgrade_south_periscope),
        "north": (pmod.render_north, upgrade_north_blackout),
        "east": (pmod.render_east, upgrade_east_periscope),
    }

    for stance in STANCES:
        for lkey, lzh, _ in LIVERIES_4:
            pal = dict(pmod.PALETTES[lkey])
            pal.update(OPTIC_OVERRIDES[lkey])
            for ori in ORIENTATIONS:
                r_fn, up_fn = render_fns[ori]
                cv = r_fn(pal, lkey, stance=stance)
                up_fn(cv, pal)
                im, _m_old = pmod.finalize_sprite(cv)
                del cv
                gc.collect()

                mv_tag = "_Moving" if stance == "moving" else ""
                fname = f"{lkey}{mv_tag}_{ori}.png"
                fpath = PIKEMAN_V2_DIR / fname
                im.save(fpath, format="PNG", compress_level=9)

                m = audit_rgba_sprite(im)
                # Verify 100% bit-identical outer hull alpha silhouette against deployed V1 texture!
                v1_p = V1_PIKEMAN_DIR / fname
                if v1_p.exists():
                    v1_a = np.array(Image.open(v1_p).convert("RGBA"))[:, :, 3]
                    v2_a = np.array(im)[:, :, 3]
                    alpha_exact = bool(np.array_equal(v1_a, v2_a))
                    assert alpha_exact, f"Pikeman hull alpha drifted on {fname}!"
                    m["v1_hull_alpha_identical"] = alpha_exact

                m["sha256"] = hashlib.sha256(fpath.read_bytes()).hexdigest()
                m["path"] = str(fpath)
                metrics_out[fname] = m
                sprites_out[(lkey, stance, ori)] = im

    return sprites_out, metrics_out


def composite_pikeman_v2_full(
    hull_map: Dict[Tuple[str, str, str], Image.Image],
    livery: str,
    facing: str,
    moving: bool,
    aim_deg: Optional[float],
    turret_512: Image.Image,
) -> Image.Image:
    stance = "moving" if moving else "braced"
    base_f = "east" if facing == "west" else facing
    hull = hull_map[(livery, stance, base_f)]
    if facing == "west":
        hull = hull.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

    C = 680
    cx, cy = C // 2, C // 2
    out = Image.new("RGBA", (C, C), (0, 0, 0, 0))
    out.alpha_composite(hull, (cx - 256, cy - 256))

    px_per_cell = 512.0 / 2.25
    sockets = {
        "north": (0.0, 0.3252, 0.0),
        "east": (-0.0527, 0.3955, 90.0),
        "south": (0.0, 0.3164, 180.0),
        "west": (0.0527, 0.3955, 270.0),
    }
    sx, sz, def_ang = sockets[facing]
    ang = def_ang if aim_deg is None else aim_deg

    t_px = int(round(512.0 * (2.05 / 2.25)))
    if t_px % 2 == 1:
        t_px += 1
    t_scaled = turret_512.resize((t_px, t_px), Image.Resampling.LANCZOS)
    t_rot = t_scaled.rotate(90.0 - ang, resample=Image.Resampling.BICUBIC, expand=True)

    sock_x = cx + int(round(sx * px_per_cell))
    sock_y = cy - int(round(sz * px_per_cell))
    out.alpha_composite(t_rot, (sock_x - t_rot.width // 2, sock_y - t_rot.height // 2))

    bb = out.getchannel("A").getbbox()
    if bb:
        p = 8
        out = out.crop((max(0, bb[0] - p), max(0, bb[1] - p), min(C, bb[2] + p), min(C, bb[3] + p)))
    arr = np.array(out)
    arr[arr[:, :, 3] == 0, :3] = 0
    return Image.fromarray(arr, mode="RGBA")


# ===========================================================================
# Overview Contact Sheet 02 Builder (with Built-In Zero-Overlap LayoutAuditor)
# ===========================================================================
def draw_pivot_stage(
    board: Image.Image,
    box: Tuple[int, int, int, int],
    bg_rgb: Tuple[int, int, int] = (84, 94, 108),
    show_pivot: bool = False,
) -> None:
    draw_stage(board, box, bg_rgb=bg_rgb)
    if show_pivot:
        d = ImageDraw.Draw(board)
        cx, cy = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
        d.ellipse((cx - 16, cy - 16, cx + 16, cy + 16), outline=(230, 178, 74, 170), width=1)


def build_overview_board_02(
    ciws_v1: Dict[str, Image.Image],
    ciws_v2: Dict[str, Image.Image],
    coax_v2: Dict[str, Image.Image],
    turret_stacks: Dict[str, Image.Image],
    pikeman_v2: Dict[Tuple[str, str, str], Image.Image],
    out_path: Path,
) -> None:
    W = 1960
    H = 2860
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
    d.rectangle((34, 22, 1340, 26), fill=(230, 178, 74, 255))
    d.rectangle((1340, 22, 1650, 26), fill=(110, 212, 232, 255))
    d.rectangle((1650, 22, W - 34, 26), fill=(212, 66, 56, 255))
    aud.draw_text(
        d, (50, 36),
        "星际茶餐厅 · 多武器机械族 V2 精灵总览 02 // 车顶防卫站 V2 层次重塑 + 独立同轴副武器下层挂载 + 扬子龟去玩具眼",
        (242, 246, 252, 255), f_h1,
    )
    aud.draw_text(
        d, (50, 78),
        "防卫站 V2：不挖缺口让位 · 打破左舷 282×148 死板平板（斜切供弹仓+进弹桥台阶+锁扣深槽+外露回转座圈）+ 十字雷达底座阴影腔与 3D 仰角折面  |  同轴副武器：100% 完整单件下层偏左叠放",
        (168, 180, 198, 255), f_r,
    )

    y = 138

    # --- SECTION 1: UltralightCIWS145 V1 vs V2 Structural Hierarchy Comparison (4 Liveries) ---
    d.rounded_rectangle((32, y, 40, y + 28), radius=2, fill=(230, 178, 74, 255))
    aud.draw_text(
        d, (50, y + 2),
        "一、车顶远程防卫站 V1 vs V2 机械层次对比（不挖缺口让位 · 打破左舷单一平板 + 补齐十字相控阵雷达俯仰底座阴影腔与 3D 背舱）",
        (242, 246, 252, 255), f_h2,
    )
    y += 36

    d.rounded_rectangle((32, y, W - 32, y + 468), radius=8, fill=(29, 36, 46, 255), outline=(58, 70, 88, 255), width=1)
    cw4 = (W - 64 - 28 - 3 * 16) // 4
    for li, (lkey, lzh, _) in enumerate(LIVERIES_4):
        cx0 = 46 + li * (cw4 + 16)
        cx1 = cx0 + cw4
        aud.draw_text(d, (cx0 + 4, y + 10), f"{lzh} ({lkey})", (242, 246, 252, 255), f_b, max_x=cx1)

        # V1 Rear/Core Crop (showing flat 282x148 port plate & flat radar) vs V2 Rear/Core Crop
        draw_pivot_stage(board, (cx0, y + 36, cx1, y + 224), bg_rgb=(74, 82, 94))
        paste_fit(board, ciws_v1[lkey].crop((136, 158, 396, 344)), (cx0, y + 36, cx1, y + 224), pad=8, crop_a=False, max_scale=2.2)
        aud.draw_text(d, (cx0 + 4, y + 228), "V1 现役转塔核心特写：左舷大平板 + 雷达无支座厚度", (218, 160, 146, 255), f_s, max_x=cx1)

        draw_pivot_stage(board, (cx0, y + 252, cx1, y + 440), bg_rgb=(74, 82, 94))
        paste_fit(board, ciws_v2[lkey].crop((136, 158, 396, 344)), (cx0, y + 252, cx1, y + 440), pad=8, crop_a=False, max_scale=2.2)
        aud.draw_text(d, (cx0 + 4, y + 444), "V2 重塑特写：供弹仓/进弹桥台阶/外露座圈 + 3D 雷达阴影座", (118, 232, 148, 255), f_s, max_x=cx1)

    y += 486

    # --- SECTION 2: 100% Standalone Universal CoaxialMG V2 + Lower-Z-Layer Combined Turret Stack ---
    d.rounded_rectangle((32, y, 40, y + 28), radius=2, fill=(110, 212, 232, 255))
    aud.draw_text(
        d, (50, y + 2),
        "二、独立通用同轴副武器精灵 V2（100% 完整居中自包含单件） + 车顶下层偏左舷叠放合体预览（Z-order < 主转塔 · 零挖坑零让位）",
        (242, 246, 252, 255), f_h2,
    )
    y += 36

    d.rounded_rectangle((32, y, W - 32, y + 446), radius=8, fill=(29, 36, 46, 255), outline=(58, 70, 88, 255), width=1)
    for li, (lkey, lzh, _) in enumerate(LIVERIES_4):
        cx0 = 46 + li * (cw4 + 16)
        cx1 = cx0 + cw4
        draw_pivot_stage(board, (cx0, y + 14, cx1, y + 166))
        paste_fit(board, coax_v2[lkey], (cx0, y + 14, cx1, y + 166), pad=12)
        aud.draw_text(d, (cx0 + 4, y + 170), f"完整独立单件：CoaxialMG_{lkey}.png (居中自包含)", (238, 200, 120, 255), f_s, max_x=cx1)

        draw_pivot_stage(board, (cx0, y + 196, cx1, y + 414), show_pivot=True)
        paste_fit(board, turret_stacks[lkey], (cx0, y + 196, cx1, y + 414), pad=6, crop_a=False, max_scale=0.84)
        aud.draw_text(d, (cx0 + 4, y + 419), "下层叠放合体：后半机匣自然藏于主塔下 · 前半护筒身管探出", (164, 218, 240, 255), f_s, max_x=cx1)

    y += 464

    # --- SECTION 3: Yangtze Turtle (IndustrialPikeman) V1 Toy Window vs V2 Deep Ink Periscope Close-Up ---
    d.rounded_rectangle((32, y, 40, y + 28), radius=2, fill=(82, 224, 112, 255))
    aud.draw_text(
        d, (50, y + 2),
        "三、扬子龟车首「去玩具眼」同步改良同框特写（V1 亮天蓝大窗+黄红小彩灯 vs V2 深墨色镀膜三棱周视潜望暗窗+防空百叶暗槽）",
        (242, 246, 252, 255), f_h2,
    )
    y += 36

    d.rounded_rectangle((32, y, W - 32, y + 258), radius=8, fill=(29, 36, 46, 255), outline=(58, 70, 88, 255), width=1)
    head_cmps = []
    for lkey, lzh in [("BlackIron", "黑铁"), ("GreenCamo", "军绿"), ("DesertCamo", "沙漠"), ("RedWhiteMecha", "红白")]:
        v1_s_p = V1_PIKEMAN_DIR / f"{lkey}_south.png"
        v1_s = Image.open(v1_s_p).convert("RGBA") if v1_s_p.exists() else pikeman_v2[(lkey, "braced", "south")]
        v2_s = pikeman_v2[(lkey, "braced", "south")]
        head_cmps.append((f"{lzh} V1 (天蓝玩具窗+黄灯)", v1_s.crop((142, 286, 370, 418)), (218, 160, 146, 255)))
        head_cmps.append((f"{lzh} V2 (深墨三棱潜望窗)", v2_s.crop((142, 286, 370, 418)), (118, 232, 148, 255)))

    cw8 = (W - 64 - 28 - 7 * 10) // 8
    for hi, (htitle, himg, hcol) in enumerate(head_cmps):
        hx0 = 46 + hi * (cw8 + 10)
        hx1 = hx0 + cw8
        draw_stage(board, (hx0, y + 14, hx1, y + 220), bg_rgb=(70, 78, 90))
        paste_fit(board, himg, (hx0, y + 14, hx1, y + 220), pad=6, crop_a=False, max_scale=2.2, nearest=True)
        aud.draw_text(d, (hx0 + 2, y + 228), htitle, hcol, f_s, max_x=hx1 + 4)

    y += 276

    # --- SECTION 4: 4 Liveries x 6 In-Game Poses Matrix on De-Toyed Yangtze Turtle V2 ---
    d.rounded_rectangle((32, y, 40, y + 28), radius=2, fill=(212, 66, 56, 255))
    aud.draw_text(
        d, (50, y + 2),
        "四、去玩具眼版扬子龟 V2 + 车顶防卫站 V2 + 下层叠放通用同轴副武器 V2 四涂装 × 全向/双姿态实装矩阵",
        (242, 246, 252, 255), f_h2,
    )
    y += 36

    poses = [
        ("south", False, 180.0, "南向驻定 (180° 深墨潜望窗)"),
        ("east", False, 90.0, "东向驻定 (90° 八字足)"),
        ("east", True, 90.0, "东向行进 (Moving 平行足)"),
        ("north", False, 0.0, "北向推进 (0° 去尾彩灯)"),
        ("west", False, 270.0, "西向推进 (270° 纯旋转)"),
        ("south", True, 126.0, "行进斜向索敌 (126° 越界检验)"),
    ]
    terrains = [
        (58, 63, 69),
        (68, 76, 60),
        (116, 102, 80),
        (64, 70, 80),
    ]

    row_h = 278
    cw6 = (W - 64 - 28 - 5 * 12) // 6
    for li, (lkey, lzh, _) in enumerate(LIVERIES_4):
        ry0 = y + li * (row_h + 12)
        ry1 = ry0 + row_h
        d.rounded_rectangle((32, ry0, W - 32, ry1), radius=8, fill=(29, 36, 46, 255), outline=(58, 70, 88, 255), width=1)
        aud.draw_text(
            d, (48, ry0 + 8),
            f"{lzh} ({lkey}) — 去玩具眼扬子龟 V2 (2.25) + 车顶防卫站 V2 (2.05 上层) + 完整独立同轴机枪 V2 (1.15 下层偏左挂载)",
            (242, 246, 252, 255), f_b,
        )

        for pi, (pfacing, pmov, pang, plbl) in enumerate(poses):
            bx0 = 46 + pi * (cw6 + 12)
            bx1 = bx0 + cw6
            draw_stage(board, (bx0, ry0 + 34, bx1, ry0 + 244), bg_rgb=terrains[li])
            comp = composite_pikeman_v2_full(pikeman_v2, lkey, pfacing, pmov, pang, turret_stacks[lkey])
            paste_fit(board, comp, (bx0, ry0 + 34, bx1, ry0 + 244), pad=8, shadow=True)
            aud.draw_text(d, (bx0 + 4, ry0 + 249), plbl, (216, 224, 236, 255), f_s, max_x=bx1)

    fy = y + 4 * (row_h + 12) + 4
    d.line([(32, fy), (W - 32, fy)], fill=(58, 70, 88, 255), width=1)
    aud.draw_text(
        d, (32, fy + 8),
        "V2 质量校验：全部独立精灵 PNG 满足 transparent_rgb_nonzero == 0 & semitransparent_nonblack == 0 & 车体 Alpha 100% 零偏移，未修改 G:\\dev\\starcct 任何文件。",
        (132, 146, 166, 255), f_s,
    )
    board.convert("RGB").save(out_path, format="PNG", optimize=True)


def main() -> None:
    for d in (CIWS_V2_DIR, CIWS_V2_1024_DIR, COAX_V2_DIR, COAX_V2_1024_DIR, PIKEMAN_V2_DIR, COMP_DIR):
        d.mkdir(parents=True, exist_ok=True)

    ciws_v1: Dict[str, Image.Image] = {}
    ciws_v2: Dict[str, Image.Image] = {}
    coax_v2: Dict[str, Image.Image] = {}
    turret_stacks: Dict[str, Image.Image] = {}
    metrics: Dict[str, dict] = {}

    # 1. Generate Group 3A (UltralightCIWS145 V2) & Group 3B (CoaxialMG V2) across 4 liveries
    for lkey, lzh, _ in LIVERIES_4:
        v1_p = V1_CIWS_DIR / f"UltralightCIWS145_{lkey}.png"
        ciws_1024, ciws_512 = build_ciws145_v2(lkey)
        fn_ciws = f"UltralightCIWS145_{lkey}.png"
        fp_ciws = CIWS_V2_DIR / fn_ciws
        ciws_512.save(fp_ciws, format="PNG", compress_level=9)
        ciws_1024.save(CIWS_V2_1024_DIR / fn_ciws, format="PNG", compress_level=9)
        audit_rgba_sprite(ciws_1024)
        m_ciws = audit_rgba_sprite(ciws_512)
        m_ciws["sha256"] = hashlib.sha256(fp_ciws.read_bytes()).hexdigest()
        m_ciws["path"] = str(fp_ciws)
        metrics[f"ciws145_v2/{fn_ciws}"] = m_ciws
        ciws_v2[lkey] = ciws_512
        ciws_v1[lkey] = Image.open(v1_p).convert("RGBA") if v1_p.exists() else ciws_512

        coax_1024, coax_512 = build_coaxial_mg_v2(lkey)
        fn_coax = f"CoaxialMG_{lkey}.png"
        fp_coax = COAX_V2_DIR / fn_coax
        coax_512.save(fp_coax, format="PNG", compress_level=9)
        coax_1024.save(COAX_V2_1024_DIR / fn_coax, format="PNG", compress_level=9)
        audit_rgba_sprite(coax_1024)
        m_coax = audit_rgba_sprite(coax_512)
        m_coax["sha256"] = hashlib.sha256(fp_coax.read_bytes()).hexdigest()
        m_coax["path"] = str(fp_coax)
        metrics[f"coaxial_mg_v2/{fn_coax}"] = m_coax
        coax_v2[lkey] = coax_512

        t_stack = composite_turret_under_stack_512(ciws_512, coax_512)
        t_stack.save(COMP_DIR / f"TurretStack_CIWS145V2_Over_CoaxMGV2_{lkey}.png", format="PNG", compress_level=9)
        turret_stacks[lkey] = t_stack

    # Verify alpha silhouette consistency across all 4 liveries for CIWS V2 and CoaxialMG V2
    for smap, slbl in ((ciws_v2, "UltralightCIWS145_V2"), (coax_v2, "CoaxialMG_V2")):
        a_ref = np.array(smap[LIVERIES_4[0][0]])[:, :, 3]
        for lkey, _, _ in LIVERIES_4[1:]:
            assert np.array_equal(a_ref, np.array(smap[lkey])[:, :, 3]), f"{slbl} alpha mismatch: {lkey}"

    # 2. Generate Group 4 (De-Toyed IndustrialPikeman V2: 4 liveries x 2 stances x 3 orientations = 24 PNGs)
    pikeman_v2, pikeman_metrics = build_de_toyed_pikeman_v2_sprites()
    for k, v in pikeman_metrics.items():
        metrics[f"pikeman_v2/{k}"] = v

    # 3. Save 24 full mounted composites (4 liveries x 6 poses)
    for lkey, _, _ in LIVERIES_4:
        for ptag, pfacing, pmov, pang in [
            ("south_braced", "south", False, 180.0),
            ("east_braced", "east", False, 90.0),
            ("east_moving", "east", True, 90.0),
            ("north_braced", "north", False, 0.0),
            ("west_braced", "west", False, 270.0),
            ("south_moving_aim126", "south", True, 126.0),
        ]:
            c_im = composite_pikeman_v2_full(pikeman_v2, lkey, pfacing, pmov, pang, turret_stacks[lkey])
            c_im.save(COMP_DIR / f"PikemanV2_FullMounted_{lkey}_{ptag}.png", format="PNG", compress_level=9)

    # 4. Build Overview Contact Sheet 02
    board_p = OUT_ROOT / "02_CIWS145_CoaxialMG_Pikeman_V2_Overview.png"
    build_overview_board_02(ciws_v1, ciws_v2, coax_v2, turret_stacks, pikeman_v2, board_p)

    (OUT_ROOT / "metrics_turret_coax_pikeman_v2.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"OK: Generated {len(metrics)} standalone 512px V2 sprites (+8 archival 1024px turrets/weapons), 28 composites, and {board_p}")


if __name__ == "__main__":
    main()
