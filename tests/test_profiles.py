import importlib.util
import json
import math
import unittest

from manifestcad.parametric_model import ParametricModel
from manifestcad.model_3d import Build123dGenerator, GeometryError


def circle(entity_id, radius, centre=(0, 0)):
    return {"type": "circle", "id": entity_id, "centre": list(centre), "radius": radius}


def line(start, end):
    return {"type": "line", "start": list(start), "end": list(end)}


@unittest.skipUnless(importlib.util.find_spec("build123d"), "optional build123d not installed")
class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.generator = Build123dGenerator()
        self.model = ParametricModel(generator=self.generator)

    def sketch(self, geometry, *, plane=None, constraints=None):
        return self.model.add_operation("sketch", {
            "plane": plane or {"type": "datum", "name": "XY"},
            "geometry": geometry,
            "constraints": constraints or [],
        })

    def profile(self, sketch_id):
        return self.generator.build(self.model.active_document()).profiles[sketch_id]

    def faces(self, sketch_id):
        return self.profile(sketch_id).faces

    def test_open_chain_reloads_on_xz_plane_then_closes(self):
        chain = [line((1, 2), (5, 2)), line((5, 2), (5, 6))]
        sketch = self.sketch(chain, plane={"type": "datum", "name": "XZ"})
        document = json.loads(json.dumps(self.model.document))
        self.model = ParametricModel(document=document, generator=self.generator)
        profile = self.profile(sketch)
        self.assertEqual(profile.faces, ())
        first, second = profile.open_edges
        self.assertEqual(tuple(first.start_point()), (1, 0, 2))
        self.assertEqual(tuple(first.end_point()), (5, 0, 2))
        self.assertEqual(tuple(second.end_point()), (5, 0, 6))
        self.assertIsNone(self.model.output_model())
        self.model.update_operation_parameters(sketch, {
            "geometry": chain + [line((5, 6), (1, 6)), line((1, 6), (1, 2))],
        })
        closed = self.profile(sketch)
        self.assertEqual(closed.open_edges, ())
        self.assertAlmostEqual(closed.faces[0].area, 16)

    def test_open_tail_preserves_completed_square(self):
        sketch = self.sketch([
            line((0, 0), (4, 0)), line((4, 0), (4, 4)),
            line((4, 4), (0, 4)), line((0, 4), (0, 0)),
            line((0, 0), (-1, 0)), line((-1, 0), (-1, 2)),
        ])
        profile = self.profile(sketch)
        face, = profile.faces
        self.assertAlmostEqual(face.area, 16)
        self.assertEqual([edge.length for edge in profile.open_edges], [1, 2])

    def test_extrusion_rejects_open_edges_even_alongside_valid_loop(self):
        edge = line((1, 0), (3, 0))
        for geometry in [[edge], [circle("disc", 1), edge]]:
            with self.subTest(geometry=geometry):
                sketch = self.sketch(geometry)
                profile = self.profile(sketch)
                self.assertEqual(len(profile.faces), len(geometry) - 1)
                self.assertEqual(len(profile.open_edges), 1)
                feature = self.model.add_operation("extrude", {
                    "profile": sketch, "mode": "add", "depth": 1,
                })
                with self.assertRaisesRegex(GeometryError, "open edges") as error:
                    self.model.output_model()
                self.assertIn(sketch, str(error.exception))
                self.model.remove_operation(feature)
                self.model.remove_operation(sketch)

    def test_three_nested_circles_cut_ring_and_island(self):
        box = self.model.add_operation("box", {"dimensions": [12, 12, 5]})
        sketch = self.sketch([
            circle("middle", 3, (6, 6)),
            circle("inner", 1, (6, 6)),
            circle("outer", 5, (6, 6)),
        ], plane={"feature": box, "entity": "face_top"})
        faces = self.faces(sketch)
        self.assertEqual(len(faces), 2)
        island, ring = sorted(faces, key=lambda face: face.area)
        self.assertAlmostEqual(island.area, math.pi)
        self.assertAlmostEqual(ring.area, (25 - 9) * math.pi)
        self.model.add_operation("extrude", {
            "profile": sketch, "mode": "subtract", "depth": 2, "direction": "reverse",
        })
        self.assertAlmostEqual(self.model.output_model().volume, 12 * 12 * 5 - 2 * 17 * math.pi)

    def test_rectangle_with_holes_ignores_crossing_construction_line(self):
        sketch = self.sketch([
            {"type": "rectangle", "id": "plate", "centre": [0, 0], "width": 12, "height": 6},
            circle("left", 1, (-3, 0)),
            circle("right", 2, (3, 0)),
            {"type": "line", "id": "axis", "start": [-8, 0], "end": [8, 0], "construction": True},
        ])
        (face,) = self.faces(sketch)
        self.assertEqual(len(face.inner_wires()), 2)
        self.assertAlmostEqual(face.area, 72 - 5 * math.pi)
        self.model.add_operation("extrude", {"profile": sketch, "mode": "add", "depth": 3})
        self.assertAlmostEqual(self.model.output_model().volume, 3 * face.area)

    def test_mixed_edge_order_and_direction_preserve_semicircular_end(self):
        sketch = self.sketch([
            {"type": "line", "id": "top", "start": [0, 4], "end": [6, 4]},
            {"type": "line", "id": "bottom", "start": [6, 0], "end": [0, 0]},
            {"type": "arc", "id": "cap", "start": [6, 4], "mid": [8, 2], "end": [6, 0]},
            {"type": "line", "id": "left", "start": [0, 4], "end": [0, 0]},
        ])
        (face,) = self.faces(sketch)
        self.assertAlmostEqual(face.area, 24 + 2 * math.pi)
        self.model.add_operation("extrude", {"profile": sketch, "mode": "add", "depth": 2})
        solid = self.model.output_model()
        self.assertAlmostEqual(solid.volume, 2 * (24 + 2 * math.pi))
        self.assertAlmostEqual(solid.bounding_box().max.Z, 2)

    def test_one_cut_uses_all_disjoint_discs(self):
        box = self.model.add_operation("box", {"dimensions": [12, 8, 5]})
        sketch = self.sketch([
            circle("left", 1, (3, 4)),
            circle("right", 2, (9, 4)),
        ], plane={"feature": box, "entity": "face_top"})
        self.assertEqual(len(self.faces(sketch)), 2)
        self.model.add_operation("extrude", {
            "profile": sketch, "mode": "subtract", "depth": 5, "direction": "reverse",
        })
        solid = self.model.output_model()
        self.assertTrue(solid.is_valid)
        self.assertAlmostEqual(solid.volume, 12 * 8 * 5 - 5 * math.pi * (1 + 4))

    def test_reject_ambiguous_boundaries(self):
        cases = {
            "loop with a diagonal": [
                line((0, 0), (4, 0)), line((4, 0), (4, 4)),
                line((4, 4), (0, 4)), line((0, 4), (0, 0)),
                line((0, 0), (4, 4)),
            ],
            "crossing loops": [circle("a", 2), circle("b", 2, (3, 0))],
            "touching loops": [circle("a", 2), circle("b", 2, (4, 0))],
            "self-crossing loop": [
                {"type": "line", "id": "a", "start": [0, 0], "end": [4, 4]},
                {"type": "line", "id": "b", "start": [4, 4], "end": [0, 4]},
                {"type": "line", "id": "c", "start": [0, 4], "end": [4, 0]},
                {"type": "line", "id": "d", "start": [4, 0], "end": [0, 0]},
            ],
        }
        for label, geometry in cases.items():
            with self.subTest(label=label):
                sketch = self.sketch(geometry)
                with self.assertRaises(GeometryError) as error:
                    self.faces(sketch)
                self.assertIn(sketch, str(error.exception))
                self.model.remove_operation(sketch)

    def test_unsupported_constraints_are_reported_and_preserved(self):
        constraints = [{"type": "horizontal", "line": "axis"}]
        sketch = self.sketch([
            circle("disc", 2),
            {"type": "line", "id": "axis", "start": [0, 0], "end": [3, 1], "construction": True},
        ], constraints=constraints)
        with self.assertRaisesRegex(GeometryError, "constraint"):
            self.faces(sketch)
        self.assertEqual(self.model.get_operation(sketch)["parameters"]["constraints"], constraints)
