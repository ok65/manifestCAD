import importlib.util
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from manifestcad.parametric_model import ParametricModel
from manifestcad.ui.window.part_session import PartSession


def line(start, end):
    return {"type": "line", "start": list(start), "end": list(end)}


@unittest.skipUnless(importlib.util.find_spec("build123d"), "optional build123d not installed")
class ConstraintTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "part.json"
        ParametricModel.create(self.path)
        self.session = PartSession(self.path)
        self.sketch = self.session.create_sketch({"type": "datum", "name": "XY"})

    def parameters(self):
        return self.session.model.get_operation(self.sketch)["parameters"]

    def test_sole_construction_line_keeps_identity_and_dimensions(self):
        session = self.session
        session.add_entity(self.sketch, line((0, 0), (5, 0)))
        session.set_constraints(self.sketch, [
            {"type": "distance", "refs": [[0, "start"], [0, "end"]], "value": 5},
        ])
        original = self.parameters()
        session.toggle_construction(self.sketch, {0})
        session.reload()
        profile = session.result.profiles[self.sketch]
        self.assertFalse(profile.faces or profile.open_edges)
        self.assertTrue(self.parameters()["geometry"][0]["construction"])
        self.assertEqual(self.parameters()["geometry"][0]["id"], original["geometry"][0]["id"])
        self.assertEqual(self.parameters()["constraints"], original["constraints"])
        session.toggle_construction(self.sketch, {0})
        session.reload()
        self.assertFalse(self.parameters()["geometry"][0].get("construction", False))
        self.assertEqual(self.parameters()["geometry"][0]["id"], original["geometry"][0]["id"])
        self.assertEqual(self.parameters()["constraints"], original["constraints"])
        self.assertEqual(len(session.result.profiles[self.sketch].open_edges), 1)

    def test_delete_removes_attached_links_and_remaps_surviving_references(self):
        session = self.session
        session.model.add_operation("box", {"dimensions": [10, 8, 3]}, index=0)
        session.reload()
        session.add_entities(self.sketch, [
            line((1, 1), (1, 2)), line((10, 8), (8, 8)),
            line((8, 8), (8, 4)), line((8, 4), (6, 4)),
        ])
        projected = session.sketch_references(self.sketch)
        corner = next(i for i, e in enumerate(projected, 4) if e.get("point") == [10, 8])
        session.set_constraints(self.sketch, [
            {"type": "fix", "refs": [[0, "start"]], "point": [1, 1]},
            {"type": "coincident", "refs": [[1, "end"], [2, "start"]]},
            {"type": "coincident", "refs": [[corner, "point"], [1, "start"]]},
            {"type": "distance", "refs": [[1, "end"], [3, "start"]], "value": 4},
            {"type": "parallel", "refs": [[1, "body"], [3, "body"]]},
        ], projected=projected)
        before = self.parameters()["geometry"]
        session.delete_entities(self.sketch, {0, 2})
        session.reload()
        params = self.parameters()
        self.assertEqual(params["geometry"], [before[1], before[3]])
        self.assertEqual(params["constraints"], [
            {"type": "coincident", "refs": [[projected[corner-4]["source"], "point"], [0, "start"]]},
            {"type": "distance", "refs": [[0, "end"], [1, "start"]], "value": 4},
            {"type": "parallel", "refs": [[0, "body"], [1, "body"]]},
        ])
        session.delete_entities(self.sketch, {0, 1})
        session.reload()
        self.assertEqual(self.parameters()["geometry"], [])
        self.assertEqual(self.parameters()["constraints"], [])
        self.assertIn(self.sketch, session.result.profiles)

    def test_consumed_sketch_rejects_losing_its_only_profile(self):
        session = self.session
        session.add_circle(self.sketch, (0, 0), 3)
        session.create_feature(self.sketch, "add", 2, "forward")
        saved = self.path.read_bytes()
        previous = session.model.document
        result = session.result
        for change in (session.toggle_construction, session.delete_entities):
            with self.subTest(change=change.__name__):
                with self.assertRaises(ValueError):
                    change(self.sketch, {0})
                self.assertEqual(self.path.read_bytes(), saved)
                self.assertEqual(session.model.document, previous)
                self.assertIs(session.result, result)
                self.assertFalse(session._sketch_parameters(self.sketch)["geometry"][0].get("construction"))

    def test_inferred_model_midpoint_and_vertex_follow_resize_after_reload(self):
        from manifestcad.model_3d.sketches.snapping import SnapIndex, placement_links

        session = self.session
        box = session.model.add_operation("box", {"dimensions": [10, 8, 3]}, index=0)
        session.reload()
        projected = session.sketch_references(self.sketch)
        index = SnapIndex(projected, lambda p: p)
        a, b = (5.2, 7.8), (10.1, 0.2)
        first, last = index.find(a, a, .5), index.find(b, b, .5)
        edge = line(first.point, last.point)
        links = placement_links(projected, 0, edge, first.point, last.point, first, last)
        session.add_entities(self.sketch, [edge], links=links)
        session.reload()
        self.assertEqual([c["type"] for c in self.parameters()["constraints"]], ["midpoint", "coincident"])
        session.edit(box, name="Base", enabled=True, parameters_json=json.dumps({"dimensions": [14, 9, 3]}))
        session.reload()
        moved = session.result.profiles[self.sketch].solved_geometry[0]
        self.assertLess(math.dist(moved["start"], (7, 9)), 1e-6)
        self.assertLess(math.dist(moved["end"], (14, 0)), 1e-6)

    def test_automatic_rectangle_edge_links_survive_reopening(self):
        from manifestcad.model_3d.sketches.constraints import bind_constraints
        from manifestcad.model_3d.sketches.solver import solve
        from manifestcad.model_3d.sketches.snapping import SnapIndex, placement_links

        square = {"type": "rectangle", "centre": [0, 0], "width": 10, "height": 10}
        self.session.add_entity(self.sketch, square)
        index = SnapIndex([square], lambda p: p)
        start, end = (0, 5), (5, 3)
        entity = line(start, end)
        links = placement_links([square], 1, entity, start, end,
                                index.find(start, start, .1), index.find(end, end, .1))
        self.session.add_entities(self.sketch, [entity], links=links)
        self.session.reload()
        params = self.parameters()
        refs = bind_constraints(params["geometry"], params["constraints"], [])
        self.assertEqual([c["refs"][1][1] for c in refs], ["top", "right"])
        result = solve(params["geometry"], refs, drag=((0, "centre"), (4, 2)))
        x, y = result[0]["centre"]
        half = result[0]["width"]/2
        self.assertLess(math.dist(result[1]["start"], (x, y+half)), 1e-6)
        self.assertAlmostEqual(result[1]["end"][0], x+half, places=6)

    def test_circle_centre_and_sizing_picks_stay_linked(self):
        from manifestcad.model_3d.sketches.drawing import make_entity
        from manifestcad.model_3d.sketches.snapping import SnapIndex, placement_links

        guide = line((0, 0), (10, 0))
        self.session.add_entity(self.sketch, guide)
        index = SnapIndex([guide], lambda p: p)
        for mode, start, end in (("centred", (5, 0), (10, 0)), ("corner", (0, 0), (5, 0))):
            circle = make_entity("circle", mode, start, end)
            links = placement_links([guide], len(self.parameters()["geometry"]), circle, start, end,
                                    index.find(start, start, .1), index.find(end, end, .1))
            self.session.add_entities(self.sketch, [circle], links=links)
        self.session.reload()
        refs = self.parameters()["constraints"]
        self.assertEqual([item["type"] for item in refs],
                         ["midpoint", "on_circle", "coincident", "midpoint"])
        self.session.set_constraints(self.sketch, refs, drag=((0, "end"), (14, 4)))
        self.session.reload()
        edge, centred, corner = self.parameters()["geometry"]
        a, b = edge["start"], edge["end"]
        mid = [(u+v)/2 for u, v in zip(a, b)]
        self.assertLess(math.dist(centred["centre"], mid), 1e-6)
        self.assertAlmostEqual(centred["radius"], math.dist(mid, b), places=6)
        self.assertLess(math.dist(corner["centre"], [(u+v)/2 for u, v in zip(a, mid)]), 1e-6)

    def test_line_distance_drives_both_ends_and_follows_a_model_edge(self):
        from manifestcad.model_3d.sketches.constraints import choices, measure

        session = self.session
        box = session.model.add_operation("box", {"dimensions": [10, 8, 3]}, index=0)
        session.reload()
        session.add_entity(self.sketch, line((8, 6), (6, 2)))
        projected = session.sketch_references(self.sketch)
        edge = next(i for i, e in enumerate(projected, 1) if e["type"] == "line"
                    and e["start"][0] == e["end"][0] == 10)
        geometry = [*self.parameters()["geometry"], *projected]
        picks = [(edge, "body"), (0, "body")]
        refs = choices(geometry, picks)["line_distance"]
        self.assertEqual(choices(geometry, picks[::-1])["line_distance"], refs)
        self.assertEqual(measure(geometry, refs), 3)
        dimension = {"type": "line_distance", "refs": refs, "value": 2.5}
        session.set_constraints(self.sketch, [dimension], projected=projected)
        session.set_constraints(self.sketch, [dimension], drag=((0, "end"), (13, 1)), projected=projected)
        for part in ("start", "end"):
            self.assertAlmostEqual(self.parameters()["geometry"][0][part][0], 7.5, places=6)
        session.edit(box, name="Base", enabled=True, parameters_json=json.dumps({"dimensions": [14, 8, 3]}))
        session.reload()
        solved = session.result.profiles[self.sketch].solved_geometry[0]
        for part in ("start", "end"):
            self.assertAlmostEqual(solved[part][0], 11.5, places=6)

    def test_model_references_follow_box_resize_without_becoming_profile_edges(self):
        from manifestcad.model_3d.sketches.constraints import bind_constraints, choices
        from manifestcad.model_3d.sketches.solver import mobility

        session = self.session
        box = session.model.add_operation("box", {"dimensions": [10, 8, 3]}, index=0)
        session.reload()
        projected = session.sketch_references(self.sketch)
        self.assertEqual(len(projected), 8)
        session.add_entity(self.sketch, line((9, 7), (4, 2)))
        corner = next(i for i, e in enumerate(projected, 1) if e.get("point") == [10, 8])
        right = next(i for i, e in enumerate(projected, 1) if e["type"] == "line"
                     and e["start"][0] == e["end"][0] == 10)
        geometry = [*self.parameters()["geometry"], *projected]
        pair = choices(geometry, [(corner, "point"), (0, "start")])
        offset = choices(geometry, [(right, "body"), (0, "end")])
        session.set_constraints(self.sketch, [
            {"type": "coincident", "refs": pair["coincident"]},
            {"type": "point_distance", "refs": offset["point_distance"], "value": 2},
        ], projected=projected)
        session.add_circle(self.sketch, (2, 3), 1)
        session.reload()
        self.assertEqual(len(self.parameters()["geometry"]), 2)
        self.assertIsInstance(self.parameters()["constraints"][0]["refs"][0][0], dict)
        session.edit(box, name="Base", enabled=True, parameters_json=json.dumps({"dimensions": [14, 9, 3]}))
        session.reload()
        profile = session.result.profiles[self.sketch]
        self.assertEqual(len(profile.open_edges), 1)
        self.assertEqual(len(profile.faces), 1)
        solved = profile.solved_geometry
        self.assertLess(math.dist(solved[0]["start"], (14, 9)), 1e-6)
        self.assertAlmostEqual(solved[0]["end"][0], 12, places=6)
        projected = session.sketch_references(self.sketch)
        bound = bind_constraints(solved, self.parameters()["constraints"], projected)
        self.assertNotIn((0, "start"), mobility([*solved, *projected], bound))
        saved = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "model geometry"):
            session.edit(box, name="Base", enabled=False, parameters_json=json.dumps({"dimensions": [14, 9, 3]}))
        self.assertEqual(self.path.read_bytes(), saved)

    def test_cut_uses_prior_edges_and_exposes_circular_references_to_later_sketches(self):
        session = self.session
        session.model.add_operation("box", {"dimensions": [10, 8, 3]}, index=0)
        session.reload()
        session.add_circle(self.sketch, (5, 4), 1)
        before = session.sketch_references(self.sketch)
        edge = next(i for i, e in enumerate(before, 1) if e["type"] == "line"
                    and e["start"][1] == e["end"][1] == 0)
        session.set_constraints(self.sketch, [
            {"type": "point_distance", "refs": [[0, "centre"], [edge, "body"]], "value": 3},
        ], projected=before)
        cut = session.create_feature(self.sketch, "subtract", 4, "forward")
        self.assertEqual(session.sketch_references(self.sketch), before)
        later = session.create_sketch({"type": "datum", "name": "XY"})
        session.add_entity(later, line((5.5, 3), (8, 5)))
        projected = session.sketch_references(later)
        rim = next(i for i, e in enumerate(projected, 1) if e["type"] == "circle")
        self.assertEqual(projected[rim-1]["source"]["feature"], cut)
        session.set_constraints(later, [
            {"type": "on_circle", "refs": [[0, "start"], [rim, "body"]]},
        ], projected=projected)
        session.reload()
        start = session.model.get_operation(later)["parameters"]["geometry"][0]["start"]
        self.assertAlmostEqual(math.dist(start, (5, 3)), 1, places=6)
        self.assertAlmostEqual(session.result.solid.volume, 240 - 3 * math.pi)

    def test_snapped_loop_stays_closed_when_dragged_after_reload(self):
        self.session.add_entities(self.sketch, [
            line((0, 0), (10, 0)), line((10, 0), (5, 5)), line((5, 5), (0, 0)),
        ], snap=True)
        self.session.reload()
        constraints = self.parameters()["constraints"]
        self.assertEqual([c["type"] for c in constraints], ["coincident"] * 3)
        self.session.set_constraints(self.sketch, constraints, drag=((0, "end"), (13, 2)))
        self.session.reload()
        geometry = self.parameters()["geometry"]
        self.assertLess(math.dist(geometry[0]["end"], (13, 2)), 1e-5)
        for i, edge in enumerate(geometry):
            self.assertLess(math.dist(edge["start"], geometry[i-1]["end"]), 1e-6)
        self.assertEqual(len(self.session.result.profiles[self.sketch].faces), 1)

    def test_driving_distance_and_conflict_rollback(self):
        self.session.add_entity(self.sketch, line((0, 0), (3, 4)))
        constraints = [
            {"type": "fix", "refs": [[0, "start"]], "point": [0, 0]},
            {"type": "distance", "refs": [[0, "start"], [0, "end"]], "value": 10},
        ]
        self.session.set_constraints(self.sketch, constraints)
        self.session.reload()
        edge, = self.parameters()["geometry"]
        self.assertLess(math.dist(edge["start"], (0, 0)), 1e-6)
        self.assertAlmostEqual(math.dist(edge["start"], edge["end"]), 10, places=6)
        saved = self.path.read_bytes()
        previous = self.session.model.document
        result = self.session.result
        conflict = {"type": "fix", "refs": [[0, "end"]], "point": [3, 4]}
        with self.assertRaises(ValueError):
            self.session.set_constraints(self.sketch, [*constraints, conflict])
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.session.model.document, previous)
        self.assertIs(self.session.result, result)

    def test_concentric_circles_keep_independent_radii_and_report_freedom(self):
        from manifestcad.model_3d.sketches.solver import mobility

        self.session.add_circle(self.sketch, (0, 0), 12)
        self.session.add_circle(self.sketch, (2, 1), 3)
        constraints = [
            {"type": "fix", "refs": [[0, "centre"]], "point": [0, 0]},
            {"type": "coincident", "refs": [[0, "centre"], [1, "centre"]]},
            {"type": "radius", "refs": [[1, "body"]], "value": 5},
        ]
        self.session.set_constraints(self.sketch, constraints)
        self.session.reload()
        geometry = self.parameters()["geometry"]
        self.assertLess(math.dist(geometry[1]["centre"], (0, 0)), 1e-6)
        self.assertAlmostEqual(geometry[1]["radius"], 5)
        free = mobility(geometry, constraints)
        self.assertIn((0, "body"), free)
        self.assertNotIn((0, "centre"), free)
        self.assertNotIn((1, "body"), free)

    def test_midpoint_follows_moving_line(self):
        self.session.add_entities(self.sketch, [
            line((0, 0), (10, 0)), line((4, 1), (4, 6)),
        ])
        constraints = [{"type": "midpoint", "refs": [[1, "start"], [0, "body"]]}]
        self.session.set_constraints(self.sketch, constraints)
        self.session.set_constraints(self.sketch, constraints, drag=((0, "end"), (14, 2)))
        base, stem = self.parameters()["geometry"]
        midpoint = [(a + b) / 2 for a, b in zip(base["start"], base["end"])]
        self.assertLess(math.dist(midpoint, stem["start"]), 1e-6)

    def test_parallel_and_perpendicular_lines(self):
        self.session.add_entities(self.sketch, [
            line((0, 0), (10, 0)), line((0, 5), (8, 7)), line((15, 0), (17, 6)),
        ])
        self.session.set_constraints(self.sketch, [
            {"type": "parallel", "refs": [[0, "body"], [1, "body"]]},
            {"type": "perpendicular", "refs": [[0, "body"], [2, "body"]]},
        ])
        self.session.reload()
        first, second, third = [
            (edge["end"][0] - edge["start"][0], edge["end"][1] - edge["start"][1])
            for edge in self.parameters()["geometry"]
        ]
        self.assertAlmostEqual(first[0] * second[1] - first[1] * second[0], 0, places=5)
        self.assertAlmostEqual(first[0] * third[0] + first[1] * third[1], 0, places=5)
