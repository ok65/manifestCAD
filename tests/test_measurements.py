import importlib.util
import math
import unittest

from manifestcad.model_3d import GeometryPick
from manifestcad.model_3d.selection.measurements import dimension_path, inspect_options


def pick(shape):
    return GeometryPick.from_native("body", shape.wrapped)


@unittest.skipUnless(importlib.util.find_spec("build123d"), "optional build123d not installed")
class MeasurementTests(unittest.TestCase):
    def test_selection_takes_priority_over_hover(self):
        from build123d import Edge, Face

        face = pick(Face.make_rect(3, 4))
        edge = pick(Edge.make_line((0, 0, 2), (3, 4, 2)))
        self.assertEqual(inspect_options(None, ()), {})
        self.assertEqual(inspect_options(None, (face,)), {"Area": "Area  12.00 mm²"})
        self.assertEqual(inspect_options(face, (), units="in"), {"Area": "Area  12.00 in²"})
        self.assertEqual(inspect_options(edge, (face,)), {"Area": "Area  12.00 mm²"})
        self.assertEqual(inspect_options(face, (edge,)), {"Length": "Length  5.00 mm"})
        self.assertEqual(inspect_options(None, (face, edge)), {"Distance": "Distance  2.00 mm"})

    def test_radii_and_curved_faces(self):
        from build123d import Edge, GeomType, Solid

        arc = pick(Edge.make_circle(5, end_angle=180))
        radius, _, _ = dimension_path("Radius", (arc,))
        self.assertAlmostEqual(radius.length, 5)
        self.assertAlmostEqual(arc.shape.distance_to(radius.position_at(1)), 0)
        self.assertEqual(inspect_options(arc, ()), {
            "Length": "Length  15.71 mm", "Radius": "Radius  5.00 mm",
        })
        cylinder = Solid.make_cylinder(3, 4)
        side = pick(cylinder.faces().filter_by(GeomType.CYLINDER)[0])
        cap = pick(cylinder.faces().filter_by(GeomType.PLANE)[0])
        self.assertEqual(inspect_options(None, (side,)), {"Area": "Area  75.40 mm²"})
        self.assertEqual(inspect_options(None, (side, cap)), {"Distance": "Distance  0.00 mm"})

    def test_parallel_planes_use_minimum_surface_distance(self):
        from build123d import Axis, Face

        face = Face.make_rect(3, 4)
        # The faces are 4 apart vertically with a 3-unit gap between their projections.
        opposite = face.rotate(Axis.X, 180).translate((6, 0, 4))
        curve, _, _ = dimension_path("Distance", (pick(face), pick(opposite)))
        self.assertAlmostEqual(curve.length, 5)
        self.assertAlmostEqual(face.distance_to(curve.position_at(0)), 0)
        self.assertAlmostEqual(opposite.distance_to(curve.position_at(1)), 0)
        self.assertEqual(inspect_options(None, (pick(face), pick(opposite))), {
            "Distance": "Distance  5.00 mm",
        })

    def test_two_selected_planes_use_smaller_angle(self):
        from build123d import Axis, Face

        face = Face.make_rect(3, 4)
        tilted = face.rotate(Axis.X, 120)
        arc, guides, midpoint = dimension_path("Angle", (pick(face), pick(tilted)))
        self.assertAlmostEqual(arc.length / arc.radius, math.pi / 3)
        self.assertEqual(len(guides), 2)
        self.assertAlmostEqual((arc.position_at(0.5) - midpoint).length, 0)
        for guide, plane in zip(guides, (face, tilted)):
            self.assertAlmostEqual(plane.distance_to(guide.position_at(1)), 0)
        self.assertEqual(inspect_options(pick(Face.make_rect(1, 1)), (pick(face), pick(tilted))), {
            "Angle": "Angle  60.00°",
        })

    def test_vertices_and_ambiguous_selection(self):
        from build123d import Edge, Vertex

        origin = Vertex(0, 0, 0)
        point = pick(origin)
        edge = pick(Edge.make_line((0, 0, 0), (0, 0, 3)))
        path, guides, anchor = dimension_path("Distance", (point, edge))
        self.assertIsNone(path)
        self.assertEqual(tuple(anchor), (0, 0, 0))
        other = pick(Vertex(3, 4, 0))
        self.assertEqual(inspect_options(other, (pick(origin),)), {})
        self.assertEqual(inspect_options(None, (pick(origin), pick(origin))), {})
        self.assertEqual(inspect_options(pick(origin), (pick(origin), other)), {
            "Distance": "Distance  5.00 mm",
        })
        self.assertEqual(inspect_options(other, (pick(origin), other, pick(Vertex(1, 0, 0)))), {})
