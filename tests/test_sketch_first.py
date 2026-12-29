import importlib.util
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from manifestcad.parametric_model import ParametricModel
from manifestcad.model_3d import Build123dGenerator, BuildResult, GeometryError


@unittest.skipUnless(importlib.util.find_spec("build123d"), "optional build123d not installed")
class SketchFirstTests(unittest.TestCase):
    def setUp(self):
        self.generator = Build123dGenerator()
        self.model = ParametricModel(generator=self.generator)
        self.circle = {"type": "circle", "id": "rim", "centre": [3, 4], "radius": 2}
        self.sketch = self.model.add_operation("sketch", {
            "plane": {"type": "datum", "name": "XY"},
            "geometry": [self.circle],
        }, operation_id="outline")

    def build(self, cursor=None):
        return self.generator.build(self.model.active_document(cursor=cursor))

    def test_circle_extrusion_and_cut_retain_analytic_walls_and_rims(self):
        from build123d import GeomType

        self.model.add_operation("extrude", {"profile": self.sketch, "mode": "add", "depth": 5})
        bore = self.model.add_operation("sketch", {
            "plane": {"type": "datum", "name": "XY"},
            "geometry": [{**self.circle, "radius": 1}],
        })
        self.model.add_operation("extrude", {"profile": bore, "mode": "subtract", "depth": 6})

        for cursor, radii in ((2, [2]), (4, [1, 2])):
            with self.subTest(cursor=cursor):
                part = self.build(cursor).solid
                walls = part.faces().filter_by(GeomType.CYLINDER)
                rims = part.edges().filter_by(GeomType.CIRCLE)
                self.assertCountEqual([face.radius for face in walls], radii)
                self.assertCountEqual([edge.radius for edge in rims], radii * 2)

    def test_edit_history_and_reopen(self):
        self.assertEqual(self.build(0).profiles, {})
        initial = self.build()
        self.assertIsInstance(initial, BuildResult)
        self.assertIsNone(initial.solid)
        self.assertIsNone(self.model.output_model())
        self.assertAlmostEqual(initial.profiles[self.sketch].faces[0].area, 4 * math.pi)
        feature = self.model.add_operation("extrude", {
            "profile": self.sketch, "mode": "add", "depth": 5,
        })
        self.assertEqual(self.build().solid_id, feature)
        self.assertAlmostEqual(self.model.output_model().volume, 20 * math.pi)

        with TemporaryDirectory() as directory:
            path = Path(directory) / "part.json"
            self.model.save(path)
            self.model.update_operation_parameters(self.sketch, {
                "geometry": [{**self.circle, "radius": 3}],
            })
            self.assertAlmostEqual(self.model.output_model().volume, 45 * math.pi)
            self.model.rollback()
            rolled_back = self.build()
            self.assertIsNone(rolled_back.solid)
            self.assertIsNone(rolled_back.solid_id)
            self.assertAlmostEqual(rolled_back.profiles["outline"].faces[0].area, 9 * math.pi)
            self.model.rollforward()
            reopened = ParametricModel.load(path, generator=self.generator)
            self.assertEqual(reopened.document, self.model.document)
            self.assertTrue(reopened.output_model().is_valid)
            self.assertAlmostEqual(reopened.output_model().volume, 45 * math.pi)

    def test_reassign_datum_and_regenerate_in_local_coordinates(self):
        self.model.add_operation("extrude", {"profile": self.sketch, "mode": "add", "depth": 7})
        for name, centre in [("XY", (3, 4, 3.5)), ("XZ", (3, -3.5, 4)), ("YZ", (3.5, 3, 4))]:
            with self.subTest(plane=name):
                self.model.update_operation_parameters(self.sketch, {
                    "plane": {"type": "datum", "name": name},
                })
                result = self.build()
                self.assertAlmostEqual(result.solid.volume, 28 * math.pi)
                for actual, expected in zip(result.solid.bounding_box().center(), centre):
                    self.assertAlmostEqual(actual, expected, places=6)

    def test_reference_must_be_an_earlier_enabled_box_top(self):
        box = self.model.add_operation("box", {
            "position": [10, 20, 30], "dimensions": [10, 10, 4],
        }, index=0)
        ref = {"feature": box, "entity": "face_top"}
        self.model.update_operation_parameters(self.sketch, {"plane": ref})
        result = self.build()
        self.assertIs(result.profiles[self.sketch].plane, result.reference_planes[box, "face_top"])
        self.assertAlmostEqual(result.profiles[self.sketch].faces[0].center().Z, 34)
        self.model.edit_operation(box, enabled=False)
        with self.assertRaisesRegex(GeometryError, "outline"):
            self.build()
        self.model.remove_operation(box)
        self.model.add_operation("box", {"dimensions": [1, 1, 1]}, operation_id=box)
        with self.assertRaisesRegex(GeometryError, "outline"):
            self.build()

    def test_extrusion_cannot_consume_later_or_disabled_sketch(self):
        params = {"profile": self.sketch, "mode": "add", "depth": 5}
        feature = self.model.add_operation("extrude", params, index=0)
        with self.assertRaisesRegex(GeometryError, "outline"):
            self.build()
        self.model.remove_operation(feature)
        self.model.add_operation("extrude", params)
        self.model.edit_operation(self.sketch, enabled=False)
        with self.assertRaisesRegex(GeometryError, "outline"):
            self.build()

    def test_invalid_sketch_inputs(self):
        for changes in [
            {"plane": {"type": "datum", "name": "unknown"}},
            {"plane": {"type": "datum", "name": "XY", "feature": "later"}},
            {"geometry": {}},
            {"geometry": [self.circle, {**self.circle, "centre": [10, 10]}]},
            {"geometry": [{**self.circle, "radius": 0}]},
            {"geometry": [{**self.circle, "construction": "true"}]},
            {"geometry": [{"type": "rectangle", "centre": [0, 0], "width": -2, "height": 1}]},
        ]:
            with self.subTest(changes=changes):
                model = ParametricModel(document=self.model.document)
                model.update_operation_parameters(self.sketch, changes)
                with self.assertRaisesRegex(GeometryError, "outline"):
                    self.generator.build(model.active_document())

    def test_disconnected_addition_reports_single_body_limit(self):
        self.model.update_operation_parameters(self.sketch, {
            "geometry": [self.circle, {**self.circle, "id": "second", "centre": [12, 4]}],
        })
        self.model.add_operation("extrude", {"profile": self.sketch, "mode": "add", "depth": 1})
        with self.assertRaisesRegex(GeometryError, "one solid"):
            self.build()
