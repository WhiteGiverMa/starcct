"""Pixel & world-space geometry regression for 2.5D wall-mounted holo signboard."""

import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
TEXTURES = ROOT / "Textures/Things/Building/WallHoloSignboard"

BASE_DRAW = 1.0
HOLO_DRAW = 2.6
BASE_OFFSETS = {
    "north": (0.0, 0.66),
    "south": (0.0, -0.40),
    "east": (0.40, 0.08),
    "west": (-0.40, 0.08),
}
HOLO_OFFSETS = {
    "north": (0.0, 1.17),
    "south": (0.0, 0.08),
    "east": (0.39, 0.56),
    "west": (-0.39, 0.56),
}


def world_bbox(image: Image.Image, draw_size: float, offset: tuple[float, float]):
    bbox = image.getchannel("A").getbbox()
    assert bbox is not None
    w, h = image.size
    ox, oz = offset
    wx0 = ox + (bbox[0] - w / 2) * draw_size / w
    wx1 = ox + (bbox[2] - w / 2) * draw_size / w
    wz0 = oz + (h / 2 - bbox[3]) * draw_size / h
    wz1 = oz + (h / 2 - bbox[1]) * draw_size / h
    return (wx0, wz0, wx1, wz1)


class WallSignboardGeometryTests(unittest.TestCase):
    def test_four_directions_are_distinct_25d_views_and_clean_alpha(self):
        for layer in ("Base", "Hologram"):
            imgs = {
                d: Image.open(TEXTURES / f"WallHoloSignboard{layer}_{d}.png").convert("RGBA")
                for d in ("north", "south", "east", "west")
            }
            self.assertNotEqual(imgs["north"].tobytes(), imgs["south"].tobytes())
            self.assertNotEqual(imgs["east"].tobytes(), imgs["west"].tobytes())
            for d, im in imgs.items():
                with self.subTest(layer=layer, direction=d):
                    bbox = im.getchannel("A").getbbox()
                    self.assertIsNotNone(bbox)
                    # No canvas edge clipping
                    self.assertGreater(bbox[0], 0)
                    self.assertGreater(bbox[1], 0)
                    self.assertLess(bbox[2], im.width)
                    self.assertLess(bbox[3], im.height)
                    # Transparent pixels must carry zero RGB
                    raw = im.tobytes()
                    bad_transparent = sum(
                        1
                        for i in range(0, len(raw), 4)
                        if raw[i + 3] == 0 and (raw[i] or raw[i + 1] or raw[i + 2])
                    )
                    self.assertEqual(bad_transparent, 0)

    def test_bases_are_centered_for_minification_and_flush_with_wall_borders(self):
        for d in ("north", "south", "east", "west"):
            im = Image.open(TEXTURES / f"WallHoloSignboardBase_{d}.png").convert("RGBA")
            bbox = im.getchannel("A").getbbox()
            cx = 0.5 * (bbox[0] + bbox[2])
            cy = 0.5 * (bbox[1] + bbox[3])
            with self.subTest(direction=d, check="centered_in_canvas"):
                self.assertAlmostEqual(cx, 128.0, delta=6.0)
                self.assertAlmostEqual(cy, 128.0, delta=6.0)

        # North base sits squarely on the north wall's south facade [0.50..0.90]
        nb = world_bbox(Image.open(TEXTURES / "WallHoloSignboardBase_north.png"), BASE_DRAW, BASE_OFFSETS["north"])
        self.assertGreaterEqual(nb[1], 0.49)
        self.assertLessEqual(nb[3], 0.88)

        # South base backs flush against z = -0.50 without invading south wall roof
        sb = world_bbox(Image.open(TEXTURES / "WallHoloSignboardBase_south.png"), BASE_DRAW, BASE_OFFSETS["south"])
        self.assertGreaterEqual(sb[1], -0.51)
        self.assertLessEqual(sb[3], -0.30)

        # East base backs flush against x = +0.50 without invading east wall core
        eb = world_bbox(Image.open(TEXTURES / "WallHoloSignboardBase_east.png"), BASE_DRAW, BASE_OFFSETS["east"])
        self.assertLessEqual(eb[2], 0.51)
        self.assertGreaterEqual(eb[0], 0.29)

        # West base backs flush against x = -0.50 without invading west wall core
        wb = world_bbox(Image.open(TEXTURES / "WallHoloSignboardBase_west.png"), BASE_DRAW, BASE_OFFSETS["west"])
        self.assertGreaterEqual(wb[0], -0.51)
        self.assertLessEqual(wb[2], -0.29)

    def test_holograms_rise_upright_from_emitter_slots(self):
        nh = world_bbox(Image.open(TEXTURES / "WallHoloSignboardHologram_north.png"), HOLO_DRAW, HOLO_OFFSETS["north"])
        self.assertGreater(nh[3] - nh[1], 1.0)
        self.assertLessEqual(nh[2] - nh[0], 1.15)

        sh = world_bbox(Image.open(TEXTURES / "WallHoloSignboardHologram_south.png"), HOLO_DRAW, HOLO_OFFSETS["south"])
        self.assertGreater(sh[1], -0.45)  # never drops onto south wall roof
        self.assertGreater(sh[3] - sh[1], 0.85)

        eh = world_bbox(Image.open(TEXTURES / "WallHoloSignboardHologram_east.png"), HOLO_DRAW, HOLO_OFFSETS["east"])
        self.assertLessEqual(eh[2], 0.50)
        self.assertGreaterEqual(eh[0], 0.25)  # compact corridor footprint

        wh = world_bbox(Image.open(TEXTURES / "WallHoloSignboardHologram_west.png"), HOLO_DRAW, HOLO_OFFSETS["west"])
        self.assertGreaterEqual(wh[0], -0.50)
        self.assertLessEqual(wh[2], -0.25)


if __name__ == "__main__":
    unittest.main()
