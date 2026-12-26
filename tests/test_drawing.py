import math
import unittest

from manifestcad.model_3d.sketches.drawing import make_entity, sketch_nodes


class DrawingTests(unittest.TestCase):
    def test_line_keeps_both_points(self):
        self.assertEqual(make_entity("line", "corner", (1, 2), (-3, 5)), {
            "type": "line", "start": [1, 2], "end": [-3, 5],
        })

    def test_centred_shapes(self):
        self.assertEqual(make_entity("circle", "centred", (2, 1), (-1, 5)), {
            "type": "circle", "centre": [2, 1], "radius": 5,
        })
        self.assertEqual(make_entity("square", "centred", (2, 1), (-1, 5)), {
            "type": "rectangle", "centre": [2, 1], "width": 8, "height": 8,
        })

    def test_corner_square_is_axis_aligned_in_each_quadrant(self):
        for end, centre in [
            ((7, 3), [4.5, 3.5]), ((0, 6), [-0.5, 3.5]),
            ((-3, 0), [-0.5, -1.5]), ((4, -4), [4.5, -1.5]),
        ]:
            with self.subTest(end=end):
                self.assertEqual(make_entity("square", "corner", (2, 1), end), {
                    "type": "rectangle", "centre": centre, "width": 5, "height": 5,
                })

    def test_circle_uses_exact_opposite_corners_in_any_direction(self):
        for corner in [(9, 3), (-9, 3), (-9, -3), (9, -3), (0, 6), (6, 0), (6, 6)]:
            with self.subTest(corner=corner):
                start = (2, 1)
                end = (2 + corner[0], 1 + corner[1])
                circle = make_entity("circle", "corner", start, end)
                self.assertEqual(circle["centre"], [2 + corner[0] / 2, 1 + corner[1] / 2])
                self.assertAlmostEqual(2 * math.sqrt(2) * circle["radius"], math.dist(start, end))
                self.assertEqual(circle, make_entity("circle", "corner", end, start))

    def test_zero_size_previews(self):
        for mode in ("centred", "corner"):
            for tool in ("line", "square", "circle"):
                entity = make_entity(tool, mode, (2, 3), (2, 3))
                self.assertEqual(sketch_nodes([entity]), [(2, 3)])

    def test_nodes_include_construction_points_and_shared_points_once(self):
        nodes = sketch_nodes([
            {"type": "rectangle", "centre": [1, 2], "width": 4, "height": 6},
            {"type": "circle", "centre": [2, 2], "radius": 1},
            {"type": "line", "start": [3, 5], "end": [4, 6], "construction": True},
            {"type": "arc", "start": [4, 6], "mid": [5, 7], "end": [6, 6]},
        ])
        self.assertCountEqual(nodes, [
            (1, 2), (-1, -1), (3, -1), (-1, 5), (3, 5),
            (2, 2), (4, 6), (5, 7), (6, 6),
        ])
