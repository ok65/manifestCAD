import importlib.util
import math
import unittest

from manifestcad.parametric_model import ParametricModel
from manifestcad.model_3d import Build123dGenerator, GeometryError


@unittest.skipUnless(importlib.util.find_spec("build123d"), "optional build123d not installed")
class GeometryTests(unittest.TestCase):
    def setUp(self):
        self.model = ParametricModel(generator=Build123dGenerator())
        self.box = self.model.add_operation("box", {"dimensions": [10, 10, 10]})
        self.sketch = self.model.add_operation("sketch", {
            "plane": {"feature": self.box, "entity": "face_top"},
            "geometry": [{"type": "circle", "id": "c1", "centre": [5, 5], "radius": 2}],
            "constraints": [],
        })
        self.cut = self.model.add_operation("extrude", {
            "profile": self.sketch, "mode": "subtract", "depth": 10, "direction": "reverse",
        })

    def test_real_solid_and_rollback(self):
        shape = self.model.output_model()
        self.assertTrue(shape.is_valid)
        self.assertAlmostEqual(shape.volume, 1000 - 40 * math.pi, places=6)
        self.model.rollback()
        self.assertAlmostEqual(self.model.output_model().volume, 1000, places=6)
        self.model.rollforward()
        self.assertAlmostEqual(self.model.output_model().volume, shape.volume, places=6)

    def test_parametric_regeneration(self):
        self.model.update_operation_parameters(self.box, {"dimensions": [20, 10, 10]})
        self.assertAlmostEqual(self.model.output_model().volume, 2000 - 40 * math.pi, places=6)

    def test_missing_reference_reported(self):
        self.model.remove_operation(self.sketch)
        with self.assertRaises(GeometryError):
            self.model.output_model()

    def test_step_export(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from build123d import export_step, import_step
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "part.step"
            export_step(self.model.output_model(), path)
            reloaded = import_step(path)
            self.assertAlmostEqual(reloaded.volume, 1000 - 40 * math.pi, places=6)
