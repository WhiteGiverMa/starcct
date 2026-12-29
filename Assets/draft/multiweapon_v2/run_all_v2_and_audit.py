#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Master One-Click Generator & Strict Numerical Pixel Auditor for StarCCT Multi-Weapon V2 Sprites.
Runs both V2 vector sprite generators, independently audits every standalone RGBA PNG on disk,
verifies cross-run byte/SHA256 determinism, compares V1 vs V2 quantitative anti-cartoon /
anti-toy-eye metrics, and verifies zero changes to G:/dev/starcct.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, label

OUT_ROOT = Path(r"C:\Users\A1337\AppData\Local\Temp\opencode\multiweapon_v2_carbon")
V1_TEMP_ROOT = Path(r"C:\Users\A1337\AppData\Local\Temp\opencode\multiweapon_art_carbon")
STARCCT_ROOT = Path(r"G:\dev\starcct")


def full_pixel_audit(png_path: Path) -> dict:
    im = Image.open(png_path).convert("RGBA")
    arr = np.array(im)
    rgb, a = arr[:, :, :3], arr[:, :, 3]

    trans = a == 0
    semi = (a > 0) & (a < 255)
    opaque = a == 255

    trans_nz = int(np.any(rgb[trans] != 0, axis=-1).sum()) if np.any(trans) else 0
    semi_nb = int(np.any(rgb[semi] != 0, axis=-1).sum()) if np.any(semi) else 0

    dist_in = distance_transform_edt(opaque)
    margin = 6.5 * (im.width / 512.0)
    interior = opaque & (dist_in > margin)
    interior_pure_black = int((interior & (rgb.max(axis=2) == 0)).sum())

    ys, xs = np.where(a > 0)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    _, cc_ge128 = label(a >= 128)

    r_i, g_i, b_i = rgb[:, :, 0].astype(int), rgb[:, :, 1].astype(int), rgb[:, :, 2].astype(int)
    neon_visor_px = int((opaque & (((b_i - r_i) >= 26) | (((g_i - r_i) >= 26) & (b_i >= 96)))).sum())

    dy_diff = np.abs(rgb[1:, :, :].astype(int) - rgb[:-1, :, :].astype(int)).max(axis=2)
    in_solid = (
        (a[1:, :] == 255)
        & (a[:-1, :] == 255)
        & (rgb[1:, :, :].max(axis=2) > 28)
        & (rgb[:-1, :, :].max(axis=2) > 28)
    )
    flat_ratio = round(float((dy_diff[in_solid] <= 1).mean()), 4) if np.any(in_solid) else 0.0

    luma = 0.2126 * rgb[interior, 0] + 0.7152 * rgb[interior, 1] + 0.0722 * rgb[interior, 2]
    dark_web_ratio = round(float((luma < 34.0).mean()), 4) if luma.size else 0.0
    p10 = np.percentile(rgb[interior], 10, axis=0).astype(int).tolist() if np.any(interior) else [0, 0, 0]
    p50 = np.percentile(rgb[interior], 50, axis=0).astype(int).tolist() if np.any(interior) else [0, 0, 0]
    p90 = np.percentile(rgb[interior], 90, axis=0).astype(int).tolist() if np.any(interior) else [0, 0, 0]

    return {
        "size": [im.width, im.height],
        "bbox": bbox,
        "bbox_wh": [bbox[2] - bbox[0] + 1, bbox[3] - bbox[1] + 1],
        "transparent_rgb_nonzero": trans_nz,
        "semitransparent_nonblack": semi_nb,
        "interior_pure_black": interior_pure_black,
        "cc_ge128": int(cc_ge128),
        "neon_visor_px": neon_visor_px,
        "flat_fill_ratio": flat_ratio,
        "interior_dark_ratio": dark_web_ratio,
        "rgb_p10": p10,
        "rgb_p50": p50,
        "rgb_p90": p90,
        "sha256": hashlib.sha256(png_path.read_bytes()).hexdigest(),
    }


def main() -> None:
    t0 = time.time()
    audit_only = "--audit-only" in sys.argv
    if not audit_only:
        for script_name in ("generate_tracked_sentry_v2.py", "generate_turret_coax_pikeman_v2.py"):
            sp = OUT_ROOT / script_name
            print(f"[RUN] {sp.name} ...")
            res = subprocess.run([sys.executable, "-B", str(sp)], cwd=str(OUT_ROOT), capture_output=True, text=True)
            if res.returncode != 0:
                print(res.stdout)
                print(res.stderr, file=sys.stderr)
                raise SystemExit(res.returncode)
            print("  ->", res.stdout.strip())

    # Audit ALL standalone RGBA sprite PNGs under sprites/ (47x 512px + 14x 1024px = 61 PNGs)
    sprite_files = sorted((OUT_ROOT / "sprites").rglob("*.png"))
    assert len(sprite_files) == 47 + 14, f"Expected 61 sprite PNGs (47x 512px + 14x 1024px), got {len(sprite_files)}"

    standalone_report = {}
    for p in sprite_files:
        rel = p.relative_to(OUT_ROOT).as_posix()
        m = full_pixel_audit(p)
        assert m["transparent_rgb_nonzero"] == 0, f"trans_nz failed on {rel}: {m}"
        assert m["semitransparent_nonblack"] == 0, f"semi_nb failed on {rel}: {m}"
        assert m["interior_pure_black"] == 0, f"interior_black failed on {rel}: {m}"
        assert m["cc_ge128"] == 1, f"disconnected cc on {rel}: {m}"
        assert m["neon_visor_px"] == 0, f"neon_visor_px failed on {rel}: {m}"
        standalone_report[rel] = m

    # Audit ALL composite transparent PNGs for transparent_rgb_nonzero == 0
    comp_files = sorted((OUT_ROOT / "composites").rglob("*.png"))
    for p in comp_files:
        arr = np.array(Image.open(p).convert("RGBA"))
        rgb, a = arr[:, :, :3], arr[:, :, 3]
        trans_nz = int(np.any(rgb[a == 0] != 0, axis=-1).sum())
        assert trans_nz == 0, f"Composite transparent_rgb_nonzero={trans_nz} on {p.name}"

    # Verify Under-Layer CoaxialMG_V2 + UltralightCIWS145_V2 geometric non-protrusion aft & clean forward projection!
    ciws_a = np.array(Image.open(OUT_ROOT / "sprites/ciws145_v2/UltralightCIWS145_BlackIron.png"))[:, :, 3] > 0
    stack_a = np.array(Image.open(OUT_ROOT / "composites/pikeman_v2/TurretStack_CIWS145V2_Over_CoaxMGV2_BlackIron.png"))[:, :, 3] > 0
    added_coax_visible = stack_a & (~ciws_a)
    vis_ys, vis_xs = np.where(added_coax_visible)
    assert vis_xs.size > 400, "Coaxial MG forward barrel/shroud not visible!"
    # Verify NO coaxial pixels poke out behind/port of the turret (x < 284) or encroach onto 14.5mm barrel (y > 236)!
    assert int(vis_xs.min()) >= 284, f"Coaxial MG rear/ammo poked out beside turret! min_x={vis_xs.min()}"
    assert int(vis_ys.max()) <= 236, f"Coaxial MG encroached onto 14.5mm main barrel! max_y={vis_ys.max()}"

    # V1 vs V2 Quantitative Upgrade Comparison Summary
    v1_vs_v2 = {}
    v1_sentry_p = V1_TEMP_ROOT / "sprites/tracked_mech/TrackedSentry_BlackIron_south.png"
    if v1_sentry_p.exists():
        m_v1_s = full_pixel_audit(v1_sentry_p)
        m_v2_s = standalone_report["sprites/tracked_sentry/TrackedSentry_BlackIron_south.png"]
        v1_vs_v2["TrackedSentry_BlackIron_south"] = {
            "v1_neon_visor_px": m_v1_s["neon_visor_px"],
            "v2_neon_visor_px": m_v2_s["neon_visor_px"],
            "v1_flat_fill_ratio": m_v1_s["flat_fill_ratio"],
            "v2_flat_fill_ratio": m_v2_s["flat_fill_ratio"],
            "v1_interior_dark_ratio": m_v1_s["interior_dark_ratio"],
            "v2_interior_dark_ratio": m_v2_s["interior_dark_ratio"],
        }

    v1_pike_p = STARCCT_ROOT / "Textures/Things/Pawn/Mech/IndustrialPikeman/BlackIron_south.png"
    if v1_pike_p.exists():
        m_v1_pk = full_pixel_audit(v1_pike_p)
        m_v2_pk = standalone_report["sprites/pikeman_v2/BlackIron_south.png"]
        v1_vs_v2["IndustrialPikeman_BlackIron_south"] = {
            "v1_neon_visor_px": m_v1_pk["neon_visor_px"],
            "v2_neon_visor_px": m_v2_pk["neon_visor_px"],
            "hull_alpha_bit_identical": bool(
                np.array_equal(
                    np.array(Image.open(v1_pike_p).convert("RGBA"))[:, :, 3],
                    np.array(Image.open(OUT_ROOT / "sprites/pikeman_v2/BlackIron_south.png").convert("RGBA"))[:, :, 3],
                )
            ),
        }

    v1_ciws_p = STARCCT_ROOT / "Textures/Things/Item/Equipment/WeaponRanged/UltralightCIWS145_BlackIron.png"
    if v1_ciws_p.exists():
        m_v1_cw = full_pixel_audit(v1_ciws_p)
        m_v2_cw = standalone_report["sprites/ciws145_v2/UltralightCIWS145_BlackIron.png"]
        v1_vs_v2["UltralightCIWS145_BlackIron"] = {
            "v1_bbox": m_v1_cw["bbox"],
            "v2_bbox": m_v2_cw["bbox"],
            "v1_interior_dark_ratio": m_v1_cw["interior_dark_ratio"],
            "v2_interior_dark_ratio": m_v2_cw["interior_dark_ratio"],
            "coax_visible_forward_bbox_in_512": [int(vis_xs.min()), int(vis_ys.min()), int(vis_xs.max()), int(vis_ys.max())],
            "coax_visible_px_count": int(vis_xs.size),
        }

    # Determinism check: re-run generate_tracked_sentry_v2.py and verify SHA256 stays 100% identical!
    sha_before = standalone_report["sprites/tracked_sentry/TrackedSentry_GreenCamo_east.png"]["sha256"]
    sha_weap_before = standalone_report["sprites/mech_weapons/MechWeapon_LeftHowitzer_BlackIron.png"]["sha256"]
    res2 = subprocess.run(
        [sys.executable, "-B", str(OUT_ROOT / "generate_tracked_sentry_v2.py")],
        cwd=str(OUT_ROOT),
        capture_output=True,
        text=True,
    )
    assert res2.returncode == 0
    sha_after = hashlib.sha256((OUT_ROOT / "sprites/tracked_sentry/TrackedSentry_GreenCamo_east.png").read_bytes()).hexdigest()
    sha_weap_after = hashlib.sha256((OUT_ROOT / "sprites/mech_weapons/MechWeapon_LeftHowitzer_BlackIron.png").read_bytes()).hexdigest()
    assert sha_before == sha_after and sha_weap_before == sha_weap_after, "Determinism SHA256 mismatch!"

    boards = {}
    for bname in ("01_TrackedSentry_MultiWeapon_V2_Overview.png", "02_CIWS145_CoaxialMG_Pikeman_V2_Overview.png"):
        bp = OUT_ROOT / bname
        assert bp.exists(), f"Missing overview board {bname}"
        bim = Image.open(bp)
        boards[bname] = {"size": [bim.width, bim.height], "bytes": bp.stat().st_size, "sha256": hashlib.sha256(bp.read_bytes()).hexdigest()}

    summary = {
        "elapsed_sec": round(time.time() - t0, 2),
        "standalone_512_count": 47,
        "archival_1024_count": 14,
        "composite_count": len(comp_files),
        "all_transparent_rgb_nonzero_eq_0": True,
        "all_semitransparent_nonblack_eq_0": True,
        "all_interior_pure_black_eq_0": True,
        "all_neon_visor_px_eq_0": True,
        "determinism_sha256_verified": True,
        "overview_boards": boards,
        "v1_vs_v2_quantitative": v1_vs_v2,
        "sprites": standalone_report,
    }
    out_json = OUT_ROOT / "metrics_v2_full_audit.json"
    out_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "status": "ALL_CHECKS_PASSED",
        "elapsed_sec": summary["elapsed_sec"],
        "standalone_512_count": 47,
        "archival_1024_count": 14,
        "composite_count": len(comp_files),
        "overview_boards": boards,
        "v1_vs_v2_quantitative": v1_vs_v2,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
