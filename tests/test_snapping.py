"""Screen-space snapping without a viewport or a geometry kernel."""
import unittest

from manifestcad.model_3d.sketches.snapping import SnapIndex


def screen(point):
    x, y = point
    return round(320 + x * 10), round(240 - y * 10)


def line(start, end):
    return {"type": "line", "start": list(start), "end": list(end)}


class SnappingTests(unittest.TestCase):
    def test_radius_is_in_pixels_and_zero_disables_even_exact_hits(self):
        geometry = [line((0, 0), (10, 0))]
        cursor = (0, 0.5)
        index = SnapIndex(geometry, screen)
        self.assertIsNone(index.find(screen(cursor), cursor, 4))
        self.assertEqual(index.find(screen(cursor), cursor, 5).ref, (0, "start"))
        self.assertIsNone(index.find(screen((0, 0)), (0, 0), 0))

        def zoom(p):
            return 20 * p[0], -20 * p[1]

        self.assertIsNone(SnapIndex(geometry, zoom).find(zoom(cursor), cursor, 5))

    def test_endpoint_and_midpoint_win_over_closer_edge(self):
        index = SnapIndex([line((0, 0), (10, 0))], screen)
        for cursor, target, kind, part in (
            ((0.5, 0.1), (0, 0), "coincident", "start"),
            ((5.5, 0.1), (5, 0), "midpoint", "body"),
            ((9.5, 0.1), (10, 0), "coincident", "end"),
        ):
            with self.subTest(cursor=cursor):
                hit = index.find(screen(cursor), cursor, 8)
                self.assertEqual((hit.kind, hit.ref, hit.point), (kind, (0, part), target))

    def test_nearest_vertex_keeps_unrounded_model_coordinates(self):
        start = (0.183, 0.102)
        geometry = [line((0, 0), (-10, -5)), line(start, (12, 2))]
        hit = SnapIndex(geometry, screen).find((322, 239), (0.2, 0.1), 8)
        self.assertEqual(hit.ref, (1, "start"))
        self.assertEqual(hit.point, start)

    def test_diagonal_projection_stops_at_the_segment_ends(self):
        index = SnapIndex([line((0, 0), (8, 8))], screen)
        cursor = (3.2, 2.8)
        hit = index.find(screen(cursor), cursor, 6)
        self.assertEqual((hit.kind, hit.ref), ("on_line", (0, "body")))
        self.assertAlmostEqual(hit.point[0], 3)
        self.assertAlmostEqual(hit.point[1], 3)
        self.assertIsNone(index.find(screen((11, 11)), (11, 11), 6))

    def test_square_edges_refer_to_the_correct_side(self):
        square = {"type": "rectangle", "centre": [2, 1], "width": 10, "height": 10}
        index = SnapIndex([square], screen)
        for cursor, target, part, kind in (
            ((2.1, 6.3), (2, 6), "top", "midpoint"),
            ((4, 5.6), (4, 6), "top", "on_line"),
            ((3, -4.3), (3, -4), "bottom", "on_line"),
            ((-3.2, 2), (-3, 2), "left", "on_line"),
            ((7.4, 3), (7, 3), "right", "on_line"),
            ((7.2, 6.1), (7, 6), "tr", "coincident"),
        ):
            with self.subTest(cursor=cursor):
                hit = index.find(screen(cursor), cursor, 6)
                self.assertEqual((hit.kind, hit.ref, hit.point), (kind, (0, part), target))

    def test_circle_centre_and_rim_are_distinct_targets(self):
        index = SnapIndex([{"type": "circle", "centre": [2, -1], "radius": 5}], screen)
        centre = index.find(screen((2.3, -1)), (2.3, -1), 6)
        self.assertEqual((centre.kind, centre.ref, centre.point), ("coincident", (0, "centre"), (2, -1)))
        rim = index.find(screen((5.3, 3.4)), (5.3, 3.4), 6)
        self.assertEqual((rim.kind, rim.ref), ("on_circle", (0, "body")))
        self.assertAlmostEqual(rim.point[0], 5)
        self.assertAlmostEqual(rim.point[1], 3)

    def test_model_vertex_wins_ties_with_sketch_endpoint_and_projected_edge(self):
        vertex = {"type": "point", "point": [1, 2], "source": {"kind": "vertex"}}
        edge = {**line((1, 2), (7, 2)), "source": {"kind": "line"}}
        for geometry in ([line((1, 2), (1, 7)), vertex, edge], [edge, vertex, line((1, 2), (1, 7))]):
            index = SnapIndex(geometry, screen)
            vertex_hit = index.find(screen((1.2, 2)), (1.2, 2), 6)
            self.assertEqual((vertex_hit.kind, vertex_hit.ref), ("coincident", (1, "point")))
            midpoint = index.find(screen((4.3, 2)), (4.3, 2), 6)
            self.assertEqual((midpoint.kind, midpoint.ref), ("midpoint", (geometry.index(edge), "body")))

    def test_excluded_entity_cannot_snap_to_its_own_nodes_or_edges(self):
        index = SnapIndex([line((0, 0), (8, 0)), line((1, 4), (1, 0.4))], screen)
        for cursor in ((0, 0), (4, 0), (6, 0)):
            with self.subTest(cursor=cursor):
                self.assertIsNone(index.find(screen(cursor), cursor, 6, exclude=0))
        cursor = (1, 0)
        self.assertEqual(index.find(screen(cursor), cursor, 6, exclude=0).ref, (1, "end"))

    def test_current_anchor_is_excluded(self):
        vertex = {"type": "point", "point": [2, 3], "source": {"kind": "vertex"}}
        index = SnapIndex([vertex], screen)
        self.assertIsNone(index.find(screen((2, 3)), (2, 3), 8, anchor=(2, 3)))
