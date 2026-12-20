import importlib.util
from pathlib import Path
import unittest
spec = importlib.util.spec_from_file_location('departments', Path(__file__).parents[1] / 'departments.py')
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)

class DepartmentsTest(unittest.TestCase):
    def test_assignment_and_move(self):
        d = [{'id': 'tech', 'name': ' Tech ', 'staff': ['a', 'b']}, {'id': 'ops', 'name': 'Ops', 'staff': []}]
        self.assertEqual(mod.validate_departments(d, ['a', 'b'])[0]['name'], 'Tech')
        d[0]['staff'].remove('a'); d[1]['staff'].append('a')
        self.assertEqual(mod.validate_departments(d, ['a', 'b'])[1]['staff'], ['a'])
        self.assertEqual(mod.validate_departments([], ['a', 'b']), [])
    def test_reject_duplicate_membership(self):
        for d in [[{'id': 'a', 'name': 'A', 'staff': ['x', 'x']}], [{'id': 'a', 'name': 'A', 'staff': ['x']}, {'id': 'b', 'name': 'B', 'staff': ['x']}]]:
            with self.assertRaises(ValueError): mod.validate_departments(d, ['x'])
    def test_reject_foreign_staff_and_invalid_input(self):
        for d in [None, {}, [{'id': 'a', 'name': '', 'staff': []}], [{'id': 'a', 'name': 'A', 'staff': ['foreign']}], [{'id': 'a', 'name': 'A', 'staff': [{}]}]]:
            with self.assertRaises(ValueError): mod.validate_departments(d, ['x'])

if __name__ == '__main__': unittest.main()
