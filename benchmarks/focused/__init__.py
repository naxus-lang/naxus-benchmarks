"""Compiler-specific inputs for the focused measurements."""
from pathlib import Path

from ..adapter import COMPILER as ROOT, script

FIXTURES = Path(__file__).resolve().parent
RELEASE = ROOT / "target/release/naxus"
split_build = script(ROOT, "split_build")
generate = script(ROOT, "di_tree").generate
