"""Check the actual second target independently of the terminal score."""

import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest

from correction.patch import apply
from cell import Cell, Judge


class Retry(unittest.TestCase):
    def test_treatment(self):
        with tempfile.TemporaryDirectory() as scratch:
            source = Path(__file__).resolve().parents[1]
            path = Path(scratch) / "cell.py"
            shutil.copy(source / "cell.py", path)
            shutil.copytree(source / "upstream", path.parent / "upstream")
            apply(path)
            spec = importlib.util.spec_from_file_location("corrected_cell", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            for factory, y, expected in [(Cell, -0.17, []), (module.Cell, -0.12, [0])]:
                c = factory()
                j = Judge(c.m)
                c.advance(j, True, True)
                self.assertEqual(c.script.points[2][1], -0.17)
                self.assertEqual(j.verified(c.tick), [])
                c.advance(j, True, False)
                self.assertEqual(c.tick, 8000)
                self.assertEqual([p[1] for p in c.script.points[1:5]], [y] * 4)
                self.assertEqual(j.verified(c.tick), expected)

    def test_archive_guard(self):
        with self.assertRaises(ValueError):
            apply(Path(__file__).resolve().parents[1] / "cell.py")
