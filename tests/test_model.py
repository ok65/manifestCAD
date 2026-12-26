import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from manifestcad import DocumentError, FileConflictError, ParametricModel


class RecordingGenerator:
    def generate(self, document):
        # Stand-in for a future build123d adapter.
        result = [op["id"] for op in document["operations"] if op["enabled"]]
        document["operations"].clear()
        return result


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "part.json"
        self.model = ParametricModel.create(self.path, name="Test part", generator=RecordingGenerator())

    def add(self, kind, **params):
        return self.model.add_operation(kind, params)

    def test_create_and_load(self):
        self.assertEqual(self.model.document, ParametricModel.load(self.path).document)
        self.assertEqual(self.model.metadata["name"], "Test part")

    def test_autosave_add_edit_remove(self):
        op = self.add("box", width=10)
        self.model.update_operation_parameters(op, {"width": 20})
        self.model.edit_operation(op, name="Base", enabled=False)
        loaded = ParametricModel.load(self.path)
        self.assertEqual(loaded.get_operation(op)["parameters"], {"width": 20})
        self.assertFalse(loaded.get_operation(op)["enabled"])
        self.assertEqual(loaded.get_operation(op)["name"], "Base")
        self.model.remove_operation(op)
        self.assertEqual(ParametricModel.load(self.path).operations, [])
        self.assertEqual(self.model.cursor, 0)

    def test_rollback_forward(self):
        a, b, c = self.add("box"), self.add("sketch"), self.add("extrude")
        self.assertEqual(self.model.rollback(2), 1)
        self.assertEqual(self.model.output_model(), [a])
        self.assertEqual(self.model.operation_count, 3)
        self.assertEqual(ParametricModel.load(self.path).cursor, 1)
        self.assertEqual(self.model.rollforward(), 2)
        self.assertEqual(self.model.output_model(), [a, b])
        self.assertEqual(self.model.rollforward(10), 3)
        self.assertEqual(self.model.output_model(), [a, b, c])
        self.assertEqual(self.model.rollback(10), 0)

    def test_insert_mid_history(self):
        a, b = self.add("box"), self.add("extrude")
        self.model.rollback()
        s = self.add("sketch")
        self.assertEqual([o["id"] for o in self.model.operations], [a, s, b])
        self.assertEqual(self.model.output_model(), [a, s])
        self.model.rollforward()
        self.assertEqual(self.model.output_model(), [a, s, b])

    def test_remove_before_and_after_cursor(self):
        a, b, c = self.add("box"), self.add("sketch"), self.add("extrude")
        self.model.seek(2)
        self.model.remove_operation(c)
        self.assertEqual(self.model.cursor, 2)
        self.model.remove_operation(a)
        self.assertEqual(self.model.cursor, 1)
        self.assertEqual(self.model.output_model(), [b])

    def test_insert_after_cursor(self):
        a, b = self.add("box"), self.add("extrude")
        self.model.seek(1)
        s = self.model.add_operation("sketch", index=2)
        self.assertEqual(self.model.cursor, 1)
        self.assertEqual(self.model.output_model(cursor=3), [a,b,s])

    def test_output_is_detached_and_does_not_change_cursor(self):
        a, b = self.add("box"), self.add("sketch")
        self.model.seek(1)
        saved = self.path.read_bytes()
        self.assertEqual(self.model.output_model(cursor=2), [a, b])
        self.assertEqual(self.model.cursor, 1)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.model.operation_count, 2)

    def test_suppressed_operations(self):
        a, b = self.add("box"), self.add("sketch")
        self.model.edit_operation(a, enabled=False)
        self.assertEqual(self.model.output_model(), [b])
        self.assertFalse(self.model.active_document()["operations"][0]["enabled"])

    def test_no_generator(self):
        with self.assertRaises(RuntimeError):
            ParametricModel().output_model()

    def test_detached_data(self):
        params = {"nested": [1]}
        op = self.model.add_operation("sketch", params)
        params["nested"].append(2)
        self.model.get_operation(op)["parameters"]["nested"].append(3)
        self.model.operations.clear()
        self.assertEqual(self.model.get_operation(op)["parameters"], {"nested": [1]})

    def test_collision_and_invalid_data(self):
        self.add("box")
        before = self.model.document
        with self.assertRaises(DocumentError):
            self.model.add_operation("box", operation_id=before["operations"][0]["id"])
        with self.assertRaises(DocumentError):
            self.add("box", width=float("nan"))
        with self.assertRaises(DocumentError):
            self.add("box", width=(1, 2))
        self.assertEqual(self.model.document, before)

    def test_external_change_and_reload(self):
        external = ParametricModel.load(self.path)
        external.add_operation("box", {"width": 10})
        with self.assertRaises(FileConflictError):
            self.add("sketch")
        self.assertEqual(self.model.operation_count, 0)
        self.model.reload()
        self.assertEqual(self.model.operation_count, 1)
        self.add("sketch")
        self.assertEqual(ParametricModel.load(self.path).operation_count, 2)

    def test_external_deletion(self):
        self.path.unlink()
        with self.assertRaises(FileConflictError):
            self.add("box")
        self.assertFalse(self.path.exists())
        self.assertEqual(self.model.operation_count, 0)

    def test_invalid_reload_leaves_memory_unchanged(self):
        self.add("box")
        old = self.model.document
        self.path.write_text("invalid json")
        with self.assertRaises(DocumentError):
            self.model.reload()
        self.assertEqual(self.model.document, old)

    def test_failed_write_leaves_memory_and_disk_unchanged(self):
        old = self.model.document
        raw = self.path.read_bytes()
        with patch("manifestcad.model.os.replace", side_effect=OSError("test failure")):
            with self.assertRaises(OSError):
                self.add("box")
        self.assertEqual(self.model.document, old)
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(list(self.path.parent.glob("*.tmp")), [])

    def test_create_never_overwrites(self):
        raw = self.path.read_bytes()
        with self.assertRaises(FileExistsError):
            ParametricModel.create(self.path)
        self.assertEqual(self.path.read_bytes(), raw)

    def test_save_as(self):
        model = ParametricModel()
        model.add_operation("box")
        newpath = self.path.with_name("new.json")
        model.save(newpath)
        self.assertEqual(ParametricModel.load(newpath).document, model.document)
        self.assertEqual(model.path, newpath)

    def test_global_parameters_and_metadata(self):
        self.model.set_parameter("width", 25)
        self.model.update_metadata({"name": "New part"})
        self.assertEqual(ParametricModel.load(self.path).parameters, {"width": 25})
        self.model.remove_parameter("width")
        self.assertEqual(self.model.parameters, {})
        with self.assertRaises(DocumentError):
            self.model.update_metadata({"schema_version": 2})

    def test_cursor_invalid(self):
        with self.assertRaises(IndexError):
            self.model.seek(1)
        with self.assertRaises(IndexError):
            self.model.seek(True)
        with self.assertRaises(ValueError):
            self.model.rollback(-1)

    def test_duplicate_json_keys(self):
        self.path.write_text('{"metadata": {}, "metadata": {}}')
        with self.assertRaises(DocumentError):
            ParametricModel.load(self.path)

    def test_sketch_data_roundtrip(self):
        a = self.add("box", dimensions=[10, 10, 10])
        b = self.add("sketch", plane={"feature": a, "entity": "face_top"},
                     geometry=[{"id": "c1", "type": "circle", "centre": [5, 5], "radius": 2}],
                     constraints=[])
        self.add("extrude", profile=b, mode="subtract", extent="through_all")
        self.assertEqual(ParametricModel.load(self.path).document, self.model.document)


if __name__ == "__main__":
    unittest.main()
