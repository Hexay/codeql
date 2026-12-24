import textwrap

import pytest

from semmle.python.modules import PythonSourceModule
from semmle.python.passes.flow import FlowPass


class FlowNodeWriter:
    """Records the first line of every AST node that is in the flow graph."""

    def __init__(self):
        self.lines = set()

    def write_tuple(self, relation, _format, *fields):
        if relation == "py_flow_bb_node":
            self.lines.add(getattr(fields[1], "lineno", None))


def marker_is_reachable(mocker, monkeypatch, source):
    monkeypatch.setenv("CODEQL_PYTHON_DISABLE_YEAST_PARSER", "1")
    source = textwrap.dedent(source)
    logger = mocker.Mock()
    module = PythonSourceModule(
        "m", "m.py", logger, mocker.Mock(), source.encode("utf-8")
    )
    writer = FlowNodeWriter()
    FlowPass(True, logger=logger).extract(module.ast, writer)
    marker = 1 + next(
        i for i, line in enumerate(source.splitlines()) if "marker" in line
    )
    return marker in writer.lines


@pytest.mark.parametrize(
    "source, reachable",
    [
        ("x = False\nif x:\n    marker\n", False),
        ("if False:\n    marker\n", False),
        ("if y:\n    if not y:\n        marker\n", False),
        # The value may be mutated through an attribute or subscript...
        ("x = False\nx.a\nif x:\n    marker\n", True),
        ("x = False\nx[0]\nif x:\n    marker\n", True),
        # ...but only the outermost attribute or subscript is considered.
        ("x = False\nx.a.b\nif x:\n    marker\n", False),
        ("x = False\ny[x.a]\nif x:\n    marker\n", False),
        # Modules are always true, even if an attribute is accessed.
        ("import x\nx.a\nif not x:\n    marker\n", False),
        # A nested scope does not affect the variables of an outer scope...
        (
            """\
            def f():
                x = False
                def g():
                    x = True
                    x.a
                if x:
                    marker
            """,
            False,
        ),
        # ...unless it declares them `nonlocal` or `global`.
        (
            """\
            def f():
                x = False
                def g():
                    nonlocal x
                    x = True
                if x:
                    marker
            """,
            True,
        ),
        (
            """\
            x = False
            def g():
                global x
                x = True
            if x:
                marker
            """,
            True,
        ),
    ],
)
def test_pruning(mocker, monkeypatch, source, reachable):
    assert marker_is_reachable(mocker, monkeypatch, source) == reachable
