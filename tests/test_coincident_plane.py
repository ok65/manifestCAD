import importlib.util
import json
import math
from pathlib import Path
import unittest

from manifestcad.model_3d import Build123dGenerator, GeometryError
from manifestcad.model_3d.sketches.placement import coincident_plane
from manifestcad.parametric_model import ParametricModel


@unittest.skipUnless(importlib.util.find_spec("build123d"), "optional build123d not installed")
class CoincidentPlaneTests(unittest.TestCase):
    def setUp(self):
        from build123d import Axis

        self.generator = Build123dGenerator()
        self.model = ParametricModel(generator=self.generator)
        self.box = self.model.add_operation("box", {"dimensions": [10, 20, 5]})
        top = self.model.output_model().faces().sort_by(Axis.Z)[-1]
        self.ref = coincident_plane(self.box, top)
        self.sketch = self.model.add_operation("sketch", {
            "plane": self.ref,
            "geometry": [{"type": "circle", "centre": [3, 4], "radius": 1}],
        })

    def test_top_plane_survives_resizing_in_plane(self):
        self.assertEqual(json.loads(json.dumps(self.ref)), {
            "type": "coincident", "feature": self.box, "origin": [0, 0, 5],
            "normal": [0, 0, 1], "x_dir": [1, 0, 0],
        })
        self.model.update_operation_parameters(self.box, {"dimensions": [12, 20, 5]})
        result = self.generator.build(self.model.active_document())
        self.assertEqual(tuple(result.profiles[self.sketch].plane.origin), (0, 0, 5))

    def test_sloped_face_keeps_its_outward_normal_and_projected_origin(self):
        from build123d import Axis, Face, Vector

        face = Face.make_rect(4, 5).rotate(Axis.Y, 35).translate((10, 20, 30))
        ref = coincident_plane("sloped", face)
        normal = Vector(*ref["normal"])
        origin = Vector(*ref["origin"])
        self.assertEqual(normal, face.normal_at())
        self.assertAlmostEqual(normal.dot(origin - face.center()), 0)
        self.assertAlmostEqual(normal.dot(Vector(*ref["x_dir"])), 0)
        self.assertAlmostEqual(origin.cross(normal).length, 0)

    def test_missing_disabled_moved_and_later_supports(self):
        self.model.edit_operation(self.box, enabled=False)
        with self.assertRaisesRegex(GeometryError, self.sketch):
            self.model.output_model()
        self.model.edit_operation(self.box, enabled=True, parameters={"dimensions": [10, 20, 6]})
        with self.assertRaisesRegex(GeometryError, "moved"):
            self.model.output_model()
        self.model.remove_operation(self.box)
        with self.assertRaisesRegex(GeometryError, self.sketch):
            self.model.output_model()
        self.model.add_operation("box", {"dimensions": [10, 20, 5]}, operation_id=self.box)
        with self.assertRaisesRegex(GeometryError, self.sketch):
            self.model.output_model()

    def test_reject_curved_support_and_invalid_frames(self):
        from build123d import GeomType, Solid

        curved = Solid.make_cylinder(2, 5).faces().filter_by(GeomType.CYLINDER)[0]
        with self.assertRaisesRegex(ValueError, "planar"):
            coincident_plane(self.box, curved)
        for change in ({"normal": [0, 0, 0]}, {"x_dir": [0, 0, 1]}, {"origin": [0, 0]}):
            with self.subTest(change=change):
                self.model.update_operation_parameters(self.sketch, {"plane": self.ref | change})
                with self.assertRaisesRegex(GeometryError, self.sketch):
                    self.model.output_model()

    def test_bracket_cut_on_an_earlier_extrusions_upright_face(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "l_bracket.json"
        model = ParametricModel(document=json.loads(path.read_bytes()), generator=self.generator)
        blank = model.output_model(cursor=2)
        upright = next(face for face in blank.faces() if abs(face.center().X - 6) < 1e-6)
        ref = coincident_plane("bracket", upright)
        self.assertEqual(ref["origin"], [6, 0, 0])
        self.assertEqual(ref["x_dir"], [0, 1, 0])
        before = model.output_model().volume
        sketch = model.add_operation("sketch", {
            "plane": ref,
            "geometry": [{"type": "circle", "centre": [20, 30], "radius": 2}],
        })
        model.add_operation("extrude", {
            "profile": sketch, "mode": "subtract", "depth": 6, "direction": "reverse",
        })
        self.assertAlmostEqual(model.output_model().volume, before - 24 * math.pi, places=6)
