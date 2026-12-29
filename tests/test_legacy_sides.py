"""Old sketch boxes become constrained outlines when opened for editing."""
import importlib.util
import unittest

from manifestcad.model_3d.sketches.legacy import expand_rectangles


class LegacySidesTests(unittest.TestCase):
    def setUp(self):
        self.box = {"type": "rectangle", "centre": [1, 2], "width": 8, "height": 6, "id": "frame"}

    def test_closed_loop_with_independent_edges(self):
        edges, links = expand_rectangles([self.box], [])
        self.assertEqual([line["type"] for line in edges], ["line"]*4)
        self.assertEqual([line["start"] for line in edges], [[-3, -1], [5, -1], [5, 5], [-3, 5]])
        self.assertEqual([line["end"] for line in edges], [line["start"] for line in edges[1:] + edges[:1]])
        self.assertEqual(edges[0]["id"], "frame")
        self.assertEqual(len({line["id"] for line in edges}), 4)
        self.assertCountEqual([item["type"] for item in links],
                              ["horizontal"]*2 + ["vertical"]*2 + ["coincident"]*4)
        self.assertEqual(self.box["type"], "rectangle")
        self.assertEqual(expand_rectangles(edges, links), (edges, links))

    def test_linked_corner_side_and_stored_model_reference(self):
        line = {"type": "line", "start": [1, 5], "end": [5, 1]}
        selector = {"type": "vertex", "position": [-3, 5]}
        links = [
            {"type": "midpoint", "refs": [[1, "start"], [0, "top"]]},
            {"type": "on_line", "refs": [[1, "end"], [0, "right"]]},
            {"type": "coincident", "refs": [[selector, "point"], [0, "tl"]]},
            {"type": "distance", "refs": [[0, "bl"], [0, "tr"]], "value": 10},
        ]
        geometry, result = expand_rectangles([self.box, line], links)
        self.assertEqual(geometry[1], line)
        self.assertEqual(result[:4], [
            {"type": "midpoint", "refs": [[1, "start"], [3, "body"]]},
            {"type": "on_line", "refs": [[1, "end"], [2, "body"]]},
            {"type": "coincident", "refs": [[selector, "point"], [4, "start"]]},
            {"type": "distance", "refs": [[0, "start"], [3, "start"]], "value": 10},
        ])
        self.assertEqual(links[0]["refs"][1], [0, "top"])

    def test_multiple_boxes_keep_their_own_construction_and_square_relations(self):
        square = {"type": "rectangle", "centre": [12, 0], "width": 4, "height": 4, "construction": True}
        edges, links = expand_rectangles([self.box, square], [
            {"type": "horizontal", "refs": [[0, "bl"], [1, "tl"]]},
        ])
        self.assertEqual(links[0]["refs"], [[0, "start"], [7, "start"]])
        self.assertEqual([i for i, e in enumerate(edges) if e.get("construction")], [1, 5, 6, 7])
        self.assertEqual([c["refs"] for c in links if c["type"] == "equal"], [[[1, "body"], [5, "body"]]])

    @unittest.skipUnless(importlib.util.find_spec("build123d"), "optional build123d not installed")
    def test_fixed_centre_and_linked_edges_solve_and_form_one_face(self):
        from build123d import Plane
        from manifestcad.model_3d.sketches.constraints import check_schema
        from manifestcad.model_3d.sketches.profile_builder import build_profile
        from manifestcad.model_3d.sketches.solver import solve

        guide = {"type": "line", "start": [1, 5], "end": [5, 1], "construction": True}
        geometry, links = expand_rectangles([self.box, guide], [
            {"type": "fix", "refs": [[0, "centre"]], "point": [1, 2]},
            {"type": "midpoint", "refs": [[1, "start"], [0, "top"]]},
            {"type": "on_line", "refs": [[1, "end"], [0, "right"]]},
        ])
        check_schema(geometry, links)
        profile = build_profile({"geometry": geometry, "constraints": links}, Plane.XY)
        self.assertEqual(len(profile.faces), 1)
        self.assertAlmostEqual(profile.faces[0].area, 48)
        self.assertFalse(profile.open_edges)
        moved = solve(geometry, links, drag=((3, "start"), (8, 6)))
        bl, tr = moved[0]["start"], moved[3]["start"]
        self.assertAlmostEqual((bl[0]+tr[0])/2, 1, places=6)
        self.assertAlmostEqual((bl[1]+tr[1])/2, 2, places=6)
        self.assertAlmostEqual(moved[1]["start"][1], tr[1], places=6)
        self.assertAlmostEqual(moved[1]["end"][0], tr[0], places=6)
