"""Patch only a disposable copy of the locked cell, never the archive."""

from pathlib import Path
import sys


def apply(path):
    path = Path(path).resolve()
    if (
        path == Path(__file__).resolve().parents[1] / "cell.py"
        or path.name != "cell.py"
    ):
        raise ValueError("Expected isolated cell.py")
    source = path.read_text()
    old = "        points = self.script.points"
    end = "    def advance("
    if (
        source.count(old) != 1
        or source.count(end) != 1
        or "pickup target mismatch" in source
    ):
        raise ValueError("Unexpected source")
    source = source.replace(
        old, '        self.script = Scripted(CONFIG, "wide")\n' + old
    )
    source = source.replace(
        end,
        """        expected = -0.17 if miss else -0.12
        if any(point[1] != expected for point in points[1:5]):
            raise RuntimeError("pickup target mismatch")

"""
        + end,
    )
    path.write_text(source)


if __name__ == "__main__":
    apply(sys.argv[1])
