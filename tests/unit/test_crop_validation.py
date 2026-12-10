from __future__ import annotations

import unittest

from universal_document_studio.ui.crop_editor import validate_polygon_points, validate_quad_points


class CropValidationTests(unittest.TestCase):
    def test_valid_quad(self):
        ok, msg = validate_quad_points(((0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9)))
        self.assertTrue(ok, msg)

    def test_quad_wrong_count(self):
        ok, _ = validate_quad_points(((0.1, 0.1), (0.9, 0.1), (0.9, 0.9)))
        self.assertFalse(ok)

    def test_quad_too_small(self):
        ok, _ = validate_quad_points(((0.1, 0.1), (0.11, 0.1), (0.11, 0.11), (0.1, 0.11)))
        self.assertFalse(ok)

    def test_quad_out_of_bounds(self):
        ok, _ = validate_quad_points(((-0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9)))
        self.assertFalse(ok)

    def test_valid_polygon(self):
        poly = ((.2, .02), (.8, .02), (.98, .2), (.98, .8), (.8, .98), (.2, .98), (.02, .8), (.02, .2))
        ok, msg = validate_polygon_points(poly)
        self.assertTrue(ok, msg)

    def test_polygon_too_few_points(self):
        ok, _ = validate_polygon_points(((0.1, 0.1), (0.9, 0.1), (0.9, 0.9)))
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
