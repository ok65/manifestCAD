import importlib.util
import math
from pathlib import Path
import unittest

from manifestcad.model_3d import Build123dGenerator
from manifestcad.parametric_model import ParametricModel


@unittest.skipUnless(importlib.util.find_spec("build123d"), "optional build123d not installed")
class LBracketTests(unittest.TestCase):
    def test_bracket_and_perpendicular_hole_patterns(self):
        from build123d import GeomType

        path = Path(__file__).resolve().parents[1] / "examples" / "l_bracket.json"
        model = ParametricModel.load(path, generator=Build123dGenerator())
        self.assertEqual(model.cursor, 6)
        blank = (80 + 60 - 6) * 6 * 40
        pattern = 4 * math.pi * 3.25 ** 2 * 6
        for cursor, count in [(2, 0), (4, 1), (6, 2)]:
            with self.subTest(cursor=cursor):
                part = model.output_model(cursor=cursor)
                self.assertTrue(part.is_valid)
                self.assertEqual(len(part.solids()), 1)
                self.assertAlmostEqual(part.volume, blank - count * pattern, places=6)

        for actual, expected in zip(part.bounding_box().size, (80, 40, 60)):
            self.assertAlmostEqual(actual, expected, places=6)
        bores = [face for face in part.faces() if face.geom_type == GeomType.CYLINDER]
        self.assertEqual(len(bores), 8)
        axes = []
        for face in bores:
            self.assertAlmostEqual(face.radius, 3.25)
            self.assertAlmostEqual(face.area, 2 * math.pi * 3.25 * 6)
            axes.append(tuple(round(abs(v), 6) for v in face.axis_of_rotation.direction))
        self.assertCountEqual(axes, [(0, 0, 1)] * 4 + [(1, 0, 0)] * 4)
