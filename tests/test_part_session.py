import importlib.util
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from manifestcad.model_3d.sketches.placement import coincident_plane
from manifestcad.parametric_model import DocumentError, FileConflictError


@unittest.skipUnless(importlib.util.find_spec("build123d"), "optional build123d not installed")
class PartSessionTests(unittest.TestCase):
    def setUp(self):
        from manifestcad.ui.window.part_session import PartSession

        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "part.json"
        example = Path(__file__).resolve().parents[1] / "examples" / "l_bracket.json"
        self.original = example.read_bytes()
        self.path.write_bytes(self.original)
        self.session = PartSession(self.path)

    def test_boss_and_through_hole_survive_reload(self):
        session = self.session
        before = session.result.solid.volume
        for mode, radius, depth, direction, name, change in (
            ("add", 4, 3, "forward", "Extrude 1", 48),
            ("subtract", 2, 9, "reverse", "Cut 1", -36),
        ):
            # The bracket's upright is taller than the foot. Pick the foot or boss.
            top = next(face for face in session.result.solid.faces()
                       if face.is_planar and face.normal_at().Z > 0.99
                       and abs(face.center().Z - (6 if mode == "add" else 9)) < 1e-6)
            sketch = session.create_sketch(coincident_plane(session.result.solid_id, top))
            session.add_circle(sketch, (40, 20), radius)
            self.assertEqual(session.available_profiles, {sketch})
            feature = session.create_feature(sketch, mode, depth, direction)
            session.reload()
            self.assertEqual(session.result.solid_id, feature)
            self.assertEqual(session.model.get_operation(feature)["name"], name)
            self.assertEqual(session.available_profiles, set())
            before += change * math.pi
            self.assertAlmostEqual(session.result.solid.volume, before, places=6)

    def test_seek_rebuilds_the_active_history_and_retains_later_operations(self):
        session = self.session
        operations = session.model.operations
        volume = session.result.solid.volume
        session.seek(4)
        self.assertEqual(session.result.solid_id, "foot_cut")
        self.assertNotIn("upright_profile", session.result.profiles)
        self.assertGreater(session.result.solid.volume, volume)
        session.reload()
        self.assertEqual(session.model.cursor, 4)
        self.assertEqual(session.model.operations, operations)
        session.seek(0)
        self.assertIsNone(session.result.solid)
        self.assertFalse(session.result.profiles)
        session.seek(len(operations))
        self.assertEqual(session.result.solid_id, "upright_cut")
        self.assertAlmostEqual(session.result.solid.volume, volume)
        self.assertEqual(session.model.operations, operations)

    def test_failed_rollforward_preserves_cursor_geometry_and_file(self):
        session = self.session
        session.seek(4)
        cut = session.model.get_operation("upright_cut")
        session.edit(cut["id"], name=cut["name"], enabled=True,
                     parameters_json=json.dumps(dict(cut["parameters"], depth=-1)))
        saved = self.path.read_bytes()
        result = session.result
        with self.assertRaisesRegex(ValueError, "positive"):
            session.seek(6)
        self.assertEqual(session.model.cursor, 4)
        self.assertIs(session.result, result)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_rolled_back_cut_still_owns_its_sketch(self):
        session = self.session
        session.seek(session.model.cursor - 1)
        self.assertIn("upright_profile", session.result.profiles)
        self.assertNotIn("upright_profile", session.available_profiles)
        with self.assertRaisesRegex(DocumentError, "already used"):
            session.create_feature("upright_profile", "subtract", 6, "forward")

    def test_cut_explains_disconnected_or_removed_material_by_name(self):
        for radius, message in ((21, "split the solid into two or more pieces, leaving floating solids"),
                                (50, "remove the entire solid")):
            with self.subTest(radius=radius):
                sketch = self.session.create_sketch({"type": "datum", "name": "XY"})
                self.session.add_circle(sketch, (40, 20), radius)
                saved = self.path.read_bytes()
                with self.assertRaisesRegex(ValueError, f"^Cut 1: This cut would {message}"):
                    self.session.create_feature(sketch, "subtract", 70, "forward")
                self.assertEqual(self.path.read_bytes(), saved)

    def test_invalid_features_preserve_model_geometry_and_file(self):
        session = self.session
        sketch = session.create_sketch({"type": "datum", "name": "XY"})
        session.add_circle(sketch, (40, 20), 2)
        before = session.model.document
        result = session.result
        saved = self.path.read_bytes()
        for profile, mode, depth, direction, error in (
            ("foot_profile", "add", 10, "forward", "already used"),
            (sketch, "subtract", 0, "forward", "positive"),
            (sketch, "subtract", 6, "reverse", "no effect"),
            (sketch, "add", 3, "forward", "no effect"),
        ):
            with self.subTest(mode=mode, depth=depth), self.assertRaisesRegex(ValueError, error):
                session.create_feature(profile, mode, depth, direction)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(session.model.document, before)
        self.assertIs(session.result, result)

    def test_invalid_edits_preserve_model_geometry_and_file(self):
        before = self.session.model.document
        result = self.session.result
        cut = self.session.model.get_operation("upright_cut")["parameters"]
        for parameters in ("{", "[]", '{"depth":3,"depth":5}', json.dumps(dict(cut, depth=-1))):
            with self.subTest(parameters=parameters), self.assertRaises(ValueError):
                self.session.edit("upright_cut", name="Changed", enabled=True,
                                  parameters_json=parameters)
        with self.assertRaisesRegex(DocumentError, "Foot holes"):
            self.session.edit("upright_cut", name="Shared", enabled=False,
                              parameters_json=json.dumps(dict(cut, profile="foot_profile")))
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertEqual(self.session.model.document, before)
        self.assertIs(self.session.result, result)

    def test_external_change_requires_reload_before_edit(self):
        result = self.session.result
        self.path.write_bytes(b"{")
        with self.assertRaises(ValueError):
            self.session.reload()
        cut = self.session.model.get_operation("upright_cut")["parameters"]
        with self.assertRaises(FileConflictError):
            self.session.edit("upright_cut", name="Changed", enabled=False,
                              parameters_json=json.dumps(cut))
        self.assertEqual(self.path.read_bytes(), b"{")
        self.assertIs(self.session.result, result)
        self.assertTrue(self.session.model.get_operation("upright_cut")["enabled"])
