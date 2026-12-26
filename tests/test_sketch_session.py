import importlib.util
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from manifestcad.model_3d import Build123dGenerator, GeometryError
from manifestcad.parametric_model import FileConflictError, ParametricModel
from manifestcad.ui.window.part_session import PartSession


@unittest.skipUnless(importlib.util.find_spec("build123d"), "optional build123d not installed")
class SketchSessionTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "part.json"
        ParametricModel.create(self.path)
        self.session = PartSession(self.path)
        self.plane = {"type": "datum", "name": "XZ"}

    def test_empty_sketch_autosaves_at_cursor_and_preserves_future_history(self):
        later = self.session.create_sketch(self.plane)
        self.session.model.rollback()
        self.session.reload()
        first = self.session.create_sketch(self.plane)
        model = ParametricModel.load(self.path)
        self.assertEqual(model.cursor, 1)
        self.assertEqual([op["id"] for op in model.operations], [first, later])
        self.assertEqual([op["name"] for op in model.operations], ["Sketch 2", "Sketch 1"])
        self.assertTrue(model.get_operation(first)["enabled"])
        self.assertEqual(model.get_operation(first)["parameters"], {
            "plane": self.plane, "geometry": [], "constraints": [],
        })
        self.assertEqual(self.session.result.profiles[first].faces, ())
        self.assertNotIn(later, self.session.result.profiles)
        model.add_operation("extrude", {"profile": first, "depth": 1, "mode": "add"})
        with self.assertRaisesRegex(GeometryError, "empty sketch"):
            Build123dGenerator().build(model.active_document())

    def test_circles_keep_ids_and_local_coordinates_after_reload(self):
        sketch = self.session.create_sketch(self.plane)
        self.session.add_circle(sketch, (3, 4), 5)
        original = self.session.model.get_operation(sketch)["parameters"]["geometry"][0]
        self.assertTrue(original["id"])
        self.assertEqual(original, {
            "id": original["id"], "type": "circle", "centre": [3, 4],
            "radius": 5, "constraint": "default",
        })
        self.session.add_circle(sketch, (3, 4), 2)
        self.session.reload()
        parameters = self.session.model.get_operation(sketch)["parameters"]
        outer, inner = parameters["geometry"]
        self.assertEqual(outer, original)
        self.assertNotEqual(outer["id"], inner["id"])
        self.assertEqual(parameters["constraints"], [])
        face, = self.session.result.profiles[sketch].faces
        self.assertAlmostEqual(face.area, 21 * math.pi)
        for actual, expected in zip(face.center(), (3, 0, 4)):
            self.assertAlmostEqual(actual, expected)

    def test_failed_regeneration_and_conflicts_keep_last_successful_build(self):
        sketch = self.session.create_sketch(self.plane)
        self.session.add_circle(sketch, (0, 0), 3)
        before = self.session.model.document
        result = self.session.result
        saved = self.path.read_bytes()
        with self.assertRaises(GeometryError):
            self.session.create_sketch({"type": "datum", "name": "unknown"})
        with self.assertRaisesRegex(GeometryError, "intersect"):
            self.session.add_circle(sketch, (3, 0), 2)
        self.assertEqual(self.path.read_bytes(), saved)
        self.path.write_bytes(b"external edit")
        with self.assertRaises(FileConflictError):
            self.session.add_circle(sketch, (0, 0), 1)
        with self.assertRaises(FileConflictError):
            self.session.create_sketch(self.plane)
        self.assertEqual(self.path.read_bytes(), b"external edit")
        self.assertEqual(self.session.model.document, before)
        self.assertIs(self.session.result, result)

    def test_unsupported_constraints_are_rejected(self):
        sketch = self.session.create_sketch(self.plane)
        circle = {"type": "circle", "centre": [0, 0], "radius": 1, "constraint": "fixed"}
        for parameters in [
            {"plane": self.plane, "geometry": [], "constraints": [{}]},
            {"plane": self.plane, "geometry": [circle]},
        ]:
            with self.subTest(parameters=parameters), self.assertRaisesRegex(GeometryError, "constraint"):
                self.session.edit(sketch, name="Sketch", enabled=True,
                                  parameters_json=json.dumps(parameters))
