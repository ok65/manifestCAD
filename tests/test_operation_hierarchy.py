import copy
import unittest

from manifestcad.parametric_model import ParametricModel
from manifestcad.ui.operations.hierarchy import operation_rows


class OperationHierarchyTests(unittest.TestCase):
    def setUp(self):
        self.model = ParametricModel()

    def rows(self):
        rows = operation_rows(self.model.operations, self.model.cursor)
        return [(op["name"], depth, inactive) for op, depth, inactive in rows]

    def test_group_by_id_without_reordering_unrelated_history(self):
        self.assertEqual(self.rows(), [])
        sketch = self.model.add_operation("sketch", name="Profile")
        self.model.add_operation("box", name="Base")
        self.model.add_operation("extrude", {"profile": sketch}, name="Cut")
        self.model.add_operation("sketch", name="Free")
        self.model.edit_operation(sketch, name="Hole")
        operations = self.model.operations
        original = copy.deepcopy(operations)
        operation_rows(operations, self.model.cursor)
        self.assertEqual(operations, original)
        self.assertEqual(self.rows(), [
            ("Base", 0, False), ("Cut", 0, False), ("Hole", 1, False), ("Free", 0, False),
        ])

    def test_inactive_consumer_retains_sketch_until_removed(self):
        sketch = self.model.add_operation("sketch", name="Profile")
        cut = self.model.add_operation("extrude", {"profile": sketch}, name="Cut", enabled=False)
        self.assertEqual(self.rows(), [("Cut", 0, True), ("Profile", 1, False)])
        self.model.edit_operation(cut, enabled=True)
        self.model.rollback()
        self.assertEqual(self.rows(), [("Cut", 0, True), ("Profile", 1, False)])
        self.model.rollback()
        self.assertEqual(self.rows(), [("Cut", 0, True), ("Profile", 1, True)])
        self.model.remove_operation(cut)
        self.assertEqual(self.rows(), [("Profile", 0, True)])

    def test_first_valid_consumer_wins_and_invalid_references_stay_visible(self):
        self.model.add_operation("extrude", {"profile": "s"}, name="Forward")
        self.model.add_operation("sketch", operation_id="s", name="Profile")
        self.model.add_operation("extrude", {"profile": ["s"]}, name="Malformed")
        self.model.add_operation("extrude", {"profile": "s"}, name="First")
        self.model.add_operation("extrude", {"profile": "s"}, name="Later")
        self.assertEqual(self.rows(), [
            ("Forward", 0, False), ("Malformed", 0, False), ("First", 0, False),
            ("Profile", 1, False), ("Later", 0, False),
        ])
