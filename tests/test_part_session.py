import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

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
