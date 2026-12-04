"""AST analysis unit tests."""

from app.analysis.ast_parser import analyze_project, parse_source


SOURCE = '''
"""Module docstring."""
import os
from pathlib import Path


class Foo:
    """A class."""

    def bar(self, x: int) -> int:
        """A method."""
        return x + 1

    async def baz(self):
        pass


def top(a, b=2):
    return a + b
'''


def test_parse_symbols():
    fs = parse_source("mod.py", SOURCE)
    kinds = {s.name: s.kind for s in fs.symbols}
    assert kinds["Foo"] == "class"
    assert kinds["bar"] == "method"
    assert kinds["baz"] == "async_function"
    assert kinds["top"] == "function"
    assert any(i.module == "pathlib" for i in fs.imports)


def test_line_numbers_are_real():
    fs = parse_source("mod.py", SOURCE)
    bar = next(s for s in fs.symbols if s.name == "bar")
    assert bar.start_line < bar.end_line


def test_never_executes_source():
    # A module that would crash if executed; parse must still succeed.
    fs = parse_source("evil.py", "raise RuntimeError('boom')\n")
    assert fs.path == "evil.py"


def test_analyze_project_counts(tmp_path):
    (tmp_path / "a.py").write_text("def f(): pass\n")
    (tmp_path / "test_a.py").write_text("def test_f(): pass\n")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "junk.py").write_text("x=1\n")
    result = analyze_project(tmp_path)
    assert result.summary()["python_files"] == 2
    assert result.summary()["test_files"] == 1
