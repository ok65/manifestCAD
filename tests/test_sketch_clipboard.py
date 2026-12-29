import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from manifestcad.ui.sketches.clipboard import SketchClipboard


class SketchClipboardTests(unittest.TestCase):
    def test_snapshot_is_independent_and_repeated_pastes_use_the_original(self):
        geometry = [
            {"type": "arc", "start": [0, 0], "mid": [1, 1], "end": [2, 0], "id": "edge"},
            {"type": "circle", "centre": [0, 3], "radius": 1, "pick_axis": [1, 0]},
            {"type": "rectangle", "centre": [4, 4], "width": 2, "height": 3, "construction": True},
        ]
        links = [{"type": "fix", "refs": [[0, "start"]], "point": [0, 0]}]
        clipboard = SketchClipboard()
        clipboard.copy(geometry, links, {0, 1, 2})
        geometry[0]["mid"][1] = 25
        links[0]["point"][0] = 5
        first, fixed = clipboard.paste(3, (10, -5))
        self.assertEqual(first, [
            {"type": "arc", "start": [10, -5], "mid": [11, -4], "end": [12, -5]},
            {**geometry[1], "centre": [10, -2]},
            {**geometry[2], "centre": [14, -1]},
        ])
        self.assertEqual(fixed, [{"type": "fix", "refs": [[3, "start"]], "point": [10, -5]}])
        first[1]["pick_axis"][0] = 0
        fixed[0]["refs"][0][0] = 40
        second, moved = clipboard.paste(6, (0, 3))
        self.assertEqual(second[0]["mid"], [1, 4])
        self.assertEqual(second[1]["pick_axis"], [1, 0])
        self.assertEqual(moved, [{"type": "fix", "refs": [[6, "start"]], "point": [0, 3]}])

    def test_partial_groups_and_model_links_are_not_reconnected(self):
        source = {"kind": "vertex", "point": [1, 0]}
        geometry = [
            {"type": "line", "start": [i, 0], "end": [i+1, 0]} for i in range(4)
        ] + [{"type": "point", "point": [1, 0], "source": source}]
        clipboard = SketchClipboard()
        with self.assertRaises(ValueError):
            clipboard.paste(0, (0, 0))
        clipboard.copy(geometry, [
            {"type": "coincident", "refs": [[0, "end"], [1, "start"]]},
            {"type": "coincident", "refs": [[1, "start"], [source, "point"]]},
            {"type": "coincident", "refs": [[4, "point"], [1, "start"]]},
            {"type": "coincident", "refs": [[1, "end"], [2, "start"]]},
            {"type": "equal", "refs": [[1, "body"], [2, "body"]]},
        ], [2, 1, 1])
        with self.assertRaises(ValueError):
            clipboard.copy(geometry, [], [4])
        with self.assertRaises(ValueError):
            clipboard.copy(geometry, [], [])
        entities, links = clipboard.paste(4, (2, 5))
        self.assertEqual([e["start"] for e in entities], [[3, 5], [4, 5]])
        self.assertEqual(links, [
            {"type": "coincident", "refs": [[4, "end"], [5, "start"]]},
            {"type": "equal", "refs": [[4, "body"], [5, "body"]]},
        ])

    @unittest.skipUnless(importlib.util.find_spec("build123d"), "optional build123d not installed")
    def test_dimensioned_copy_regenerates_with_new_ids(self):
        from manifestcad.parametric_model import ParametricModel
        from manifestcad.ui.window.part_session import PartSession

        with TemporaryDirectory() as folder:
            path = Path(folder) / "copy.json"
            ParametricModel.create(path)
            session = PartSession(path)
            key = session.create_sketch({"type": "datum", "name": "XY"})
            session.add_entity(key, {"type": "line", "start": [0, 0], "end": [4, 3]})
            session.set_constraints(key, [
                {"type": "fix", "refs": [[0, "start"]], "point": [0, 0]},
                {"type": "distance", "refs": [[0, "start"], [0, "end"]], "value": 5},
            ])
            before = session.model.get_operation(key)["parameters"]
            clipboard = SketchClipboard()
            clipboard.copy(before["geometry"], before["constraints"], [0])
            entities, links = clipboard.paste(1, (3, -3))
            session.add_entities(key, entities, links=links)
            session.reload()
            after = session.model.get_operation(key)["parameters"]
            original, duplicate = after["geometry"]
            self.assertNotEqual(original["id"], duplicate["id"])
            self.assertEqual(duplicate["start"], [3, -3])
            self.assertEqual(duplicate["end"], [7, 0])
            self.assertEqual(after["constraints"][2:], [
                {"type": "fix", "refs": [[1, "start"]], "point": [3, -3]},
                {"type": "distance", "refs": [[1, "start"], [1, "end"]], "value": 5},
            ])
