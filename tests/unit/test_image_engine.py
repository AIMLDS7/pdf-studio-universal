from __future__ import annotations

import unittest

import numpy as np
from PIL import Image, ImageDraw

from universal_document_studio.core.image_engine import (
    apply_redactions,
    curve_correct,
    detect_document_quad,
    enhance_document_image,
    order_quad,
    perspective_warp,
    polygon_mask_crop,
)


def make_test_page_image() -> Image.Image:
    img = Image.new("RGB", (900, 1200), "#b7b7b7")
    d = ImageDraw.Draw(img)
    d.polygon([(100, 110), (790, 70), (820, 1080), (125, 1120)], fill="white", outline="black", width=8)
    d.text((220, 240), "DOCUMENT STUDIO TEST", fill="black")
    d.text((220, 310), "CONFIDENTIAL SAMPLE TEXT", fill="black")
    return img


class ImageEngineTests(unittest.TestCase):
    def test_order_quad_returns_tl_tr_br_bl(self):
        pts = np.array([[100, 100], [10, 10], [100, 10], [10, 100]], dtype=np.float32)
        ordered = order_quad(pts)
        # TL should be smallest sum (10,10)
        self.assertAlmostEqual(ordered[0][0], 10, delta=1)
        self.assertAlmostEqual(ordered[0][1], 10, delta=1)
        # BR should be largest sum (100,100)
        self.assertAlmostEqual(ordered[2][0], 100, delta=1)
        self.assertAlmostEqual(ordered[2][1], 100, delta=1)

    def test_detect_document_quad_finds_synthetic_page(self):
        img = make_test_page_image()
        quad = detect_document_quad(img)
        self.assertIsNotNone(quad)
        self.assertEqual(len(quad), 4)
        for x, y in quad:
            self.assertGreaterEqual(x, 0.0)
            self.assertLessEqual(x, 1.0)
            self.assertGreaterEqual(y, 0.0)
            self.assertLessEqual(y, 1.0)

    def test_perspective_warp_produces_reasonable_size(self):
        img = make_test_page_image()
        quad = detect_document_quad(img)
        warped = perspective_warp(img, quad)
        self.assertGreater(warped.width, 300)
        self.assertGreater(warped.height, 300)

    def test_polygon_mask_crop_clips_outside(self):
        img = make_test_page_image()
        poly = ((.2, .02), (.8, .02), (.98, .2), (.98, .8), (.8, .98), (.2, .98), (.02, .8), (.02, .2))
        result = polygon_mask_crop(img, poly)
        self.assertGreater(result.width, 100)
        self.assertGreater(result.height, 100)
        # Corners outside the polygon should be white
        self.assertEqual(result.getpixel((0, 0)), (255, 255, 255))

    def test_curve_correct_noop_when_zero(self):
        img = make_test_page_image()
        out = curve_correct(img, 0.0, 0.0)
        self.assertEqual(out.size, img.size)
        # should be identical pixels for zero curve
        self.assertEqual(list(out.tobytes())[:30], list(img.tobytes())[:30])

    def test_curve_correct_changes_pixels(self):
        img = make_test_page_image()
        out = curve_correct(img, 0.04, -0.03)
        self.assertEqual(out.size, img.size)
        # Not identical (some pixels should move)
        diff = np.abs(np.asarray(out, dtype=np.int16) - np.asarray(img, dtype=np.int16)).sum()
        self.assertGreater(diff, 0)

    def test_enhancement_returns_rgb_same_size(self):
        img = make_test_page_image()
        out = enhance_document_image(img, {"grayscale": True, "contrast": True, "sharpen": True})
        self.assertEqual(out.mode, "RGB")
        self.assertEqual(out.size, img.size)

    def test_redaction_is_irreversible_black_fill(self):
        img = Image.new("RGB", (200, 200), "white")
        out = apply_redactions(img, [(0.2, 0.2, 0.6, 0.6)])
        # inside redaction
        self.assertEqual(out.getpixel((60, 60)), (0, 0, 0))
        # outside redaction remains white
        self.assertEqual(out.getpixel((10, 10)), (255, 255, 255))

    def test_redaction_ignores_invalid_rects(self):
        img = Image.new("RGB", (100, 100), "white")
        out = apply_redactions(img, [(0.5, 0.5, 0.5, 0.5), None, "bad", (0.1, 0.1, 0.2, 0.2)])
        self.assertEqual(out.getpixel((15, 15)), (0, 0, 0))
        self.assertEqual(out.getpixel((80, 80)), (255, 255, 255))


if __name__ == "__main__":
    unittest.main()
