import math
import unittest
from copy import deepcopy
from importlib.util import find_spec
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from manifestcad.model_3d.sketches.fillet import corner, fillet


def line(a, b):
    return {"type": "line", "start": list(a), "end": list(b)}


class FilletTests(unittest.TestCase):
    def test_regular_polygon_keeps_its_untrimmed_outline(self):
        from manifestcad.model_3d.sketches.drawing import shape_lines
        from manifestcad.model_3d.sketches.solver import validate, solve
        from manifestcad.model_3d.sketches.constraints import check_schema

        edges, links = shape_lines("polygon", None, (2, 1), (12, 1), sides=5)
        trimmed, items = fillet(edges, links, 0, 1, 1.25)
        check_schema(trimmed, items)
        validate(trimmed, items)
        items[-1]["value"] = 1.5
        solved = solve(trimmed, items)
        validate(solved, items)
        self.assertEqual(sum(c["type"] == "regular" for c in items), 1)
        self.assertAlmostEqual(math.dist(solved[2]["start"], solved[2]["end"]),
                               math.dist(solved[4]["start"], solved[4]["end"]), places=5)

    @unittest.skipUnless(find_spec("build123d"), "optional build123d not installed")
    def test_session_radius_edit_keeps_both_tangencies_after_reload(self):
        from build123d import GeomType
        from manifestcad.model_3d.sketches.constraints import arc_centre
        from manifestcad.model_3d.sketches.drawing import shape_lines
        from manifestcad.parametric_model import ParametricModel
        from manifestcad.ui.window.part_session import PartSession

        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "fillet.json"
        ParametricModel.create(path)
        session = PartSession(path)
        sketch = session.create_sketch({"type": "datum", "name": "XY"})
        edges, links = shape_lines("rectangle", "corner", (0, 0), (14, 8))
        session.add_entities(sketch, edges, links=links)
        session.fillet_corner(sketch, 3, 0, 1.5)
        parameters = session.model.get_operation(sketch)["parameters"]
        arc_id = parameters["geometry"][4]["id"]
        items = parameters["constraints"]
        radius, = [c for c in items if c["type"] == "radius"]
        self.assertEqual(radius["value"], 1.5)
        radius["value"] = 3
        session.set_constraints(sketch, items)
        session.reload()
        saved = session.model.get_operation(sketch)["parameters"]
        self.assertEqual(saved["constraints"], items)
        arc = saved["geometry"][4]
        self.assertEqual(arc["id"], arc_id)
        centre = arc_centre(arc["start"], arc["mid"], arc["end"])
        for line_index, part, tip in ((3, "end", "start"), (0, "start", "end")):
            edge = saved["geometry"][line_index]
            self.assertLess(math.dist(edge[part], arc[tip]), 1e-6)
            self.assertAlmostEqual(math.dist(centre, arc[tip]), 3, places=6)
            direction = [end-start for start, end in zip(edge["start"], edge["end"])]
            radial = [p-c for p, c in zip(arc[tip], centre)]
            self.assertAlmostEqual(sum(d*r for d, r in zip(direction, radial)), 0, places=5)
        face, = session.result.profiles[sketch].faces
        rim, = face.edges().filter_by(GeomType.CIRCLE)
        self.assertAlmostEqual(rim.radius, 3, places=6)

    @unittest.skipUnless(find_spec("build123d"), "optional build123d not installed")
    def test_every_corner_of_a_constrained_square_yields_one_closed_profile(self):
        from build123d import Plane
        from manifestcad.model_3d.sketches.drawing import shape_lines
        from manifestcad.model_3d.sketches.profile_builder import build_profile

        geometry, constraints = shape_lines("square", "corner", (3, 4), (13, 14))
        for i in range(4):
            with self.subTest(i=i):
                edges, links = fillet(geometry, constraints, i, (i+1) % 4, 2)
                self.assertEqual(sum(c["type"] == "equal" for c in links), 1)
                profile = build_profile({"geometry": edges, "constraints": links}, Plane.XY)
                self.assertEqual(len(profile.faces), 1)
                self.assertFalse(profile.open_edges)
                self.assertAlmostEqual(profile.faces[0].area, 100 - 4 + math.pi)

    def test_refuses_to_discard_a_shape_relation(self):
        geometry = [line((0, 0), (4, 0)), line((0, 0), (0, 4)), line((8, 0), (12, 0))]
        for kind, indices in (("equal", [0, 2]), ("regular", [0, 1, 2])):
            relation = {"type": kind, "refs": [[index, "body"] for index in indices]}
            with self.assertRaisesRegex(ValueError, "constraint"):
                fillet(geometry, [relation], 0, 1, 1)

    def test_trim_replaces_the_corner_and_preserves_directions_and_remote_links(self):
        geometry = [line((-8, 0), (0, 0)), line((0, 0), (0, 6)), line((0, 6), (-8, 0))]
        geometry[0]["id"] = "base"
        constraints = [
            {"type": "horizontal", "refs": [[0, "start"], [0, "end"]]},
            {"type": "vertical", "refs": [[1, "start"], [1, "end"]]},
            {"type": "coincident", "refs": [[1, "end"], [2, "start"]]},
            {"type": "coincident", "refs": [[1, "start"], [0, "end"]]},
        ]
        original = deepcopy((geometry, constraints))
        result, items = fillet(geometry, constraints, 0, 1, 2)
        self.assertEqual((geometry, constraints), original)
        self.assertEqual(result[0]["id"], "base")
        self.assertEqual(result[2], geometry[2])
        self.assertEqual(items[:3], constraints[:3])
        self.assertNotIn(constraints[3], items)
        arc = result[3]
        self.assertEqual(arc["type"], "arc")
        self.assertEqual(result[0]["end"], arc["start"])
        self.assertEqual(result[1]["start"], arc["end"])
        self.assertAlmostEqual(arc["start"][0], -2)
        self.assertAlmostEqual(arc["end"][1], 2)
        self.assertAlmostEqual(arc["mid"][0], -2 + math.sqrt(2))
        self.assertAlmostEqual(arc["mid"][1], 2 - math.sqrt(2))
        self.assertIn({"type": "radius", "refs": [[3, "body"]], "value": 2}, items)
        for i, part, tip in ((0, "end", "start"), (1, "start", "end")):
            self.assertIn({"type": "coincident", "refs": [[i, part], [3, tip]]}, items)
            self.assertIn({"type": "tangent", "refs": [[i, "body"], [3, tip]]}, items)

    def test_either_orientation_at_acute_and_obtuse_corners(self):
        origin = (11, -7)
        for angle, first, second in product((35, -120), ("start", "end"), ("start", "end")):
            with self.subTest(angle=angle, first=first, second=second):
                a, b = math.radians(angle), math.radians(abs(angle)/2)
                ray = math.cos(a), math.sin(a)
                far = origin[0]+16*ray[0], origin[1]+16*ray[1]
                geometry = [line(origin, (23, -7)), line(origin, far)]
                for entity, shared in zip(geometry, (first, second)):
                    if shared == "end":
                        entity["start"], entity["end"] = entity["end"], entity["start"]
                radius = 3
                self.assertAlmostEqual(corner(geometry, 0, 1).limit, 12*math.tan(b))
                result, _ = fillet(geometry, [], 1, 0, radius)
                arc = result[2]
                self.assertEqual(arc["start"], result[1][second])
                self.assertEqual(arc["end"], result[0][first])
                centre = origin[0] + radius/math.tan(b), origin[1] + math.copysign(radius, a)
                for key in ("start", "mid", "end"):
                    self.assertAlmostEqual(math.dist(centre, arc[key]), radius)
                normal = [v-p for v, p in zip(centre, arc["start"])]
                self.assertAlmostEqual(sum(d*n for d, n in zip(ray, normal)), 0)

    def test_excludes_unrelated_or_read_only_lines(self):
        geometry = [line((0, 0), (4, 0))]
        for other in (line((0, 0), (-4, 0)), line((0, 1), (0, 2)), line((0, 0), (0, 0)),
                      {**line((0, 0), (0, 6)), "construction": True},
                      {**line((0, 0), (0, 6)), "source": {"feature": "base"}}, {"type": "arc"}):
            self.assertIsNone(corner([*geometry, other], 0, 1))
        self.assertIsNone(corner(geometry, 0, 0))

    def test_invalid_radius_or_bound_shared_endpoint_rejected(self):
        geometry = [line((0, 0), (4, 0)), line((0, 0), (0, 8))]
        for radius in (0, -1, math.nan, math.inf, 4, 5):
            with self.assertRaises(ValueError):
                fillet(geometry, [], 0, 1, radius)
        with self.assertRaisesRegex(ValueError, "corner"):
            fillet(geometry, [{"type": "fix", "refs": [[0, "start"]], "point": [0, 0]}], 0, 1, 1)
