# SPDX-License-Identifier: Apache-2.0
"""Check direct module-level imports, independently of the test runner's import order."""

import ast
import unittest
from graphlib import TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path

from guardian_tales import _compat

PACKAGE = Path(__file__).resolve().parents[2] / "guardian_tales"

# Legacy exports are public, but new production imports should use the shared modules.
SHARED_EXPORTS = {
    "guardian_tales.settlement.village": {
        "INT_MAX",
        "MAX_REVISION",
        "MAX_TIME",
        "GOLD",
        "SOUL_POINTS",
        "integer",
    },
    "guardian_tales.modes.guild.raid_static": {
        "MAX_STATIC",
        "atomic_replace",
        "compress",
        "decode",
        "digest",
        "record_bytes",
        "records",
        "selected_static_seed",
        "source_tables",
    },
    "guardian_tales.modes.guild.punchking_static": {"atomic_write", "atomic_replace"},
}


def canonical(name):
    return _compat._TARGETS.get(name, name)


class DependencyTests(unittest.TestCase):
    def test_direct_imports_use_shared_helpers_and_have_no_cycles(self):
        graph = {}
        for file in PACKAGE.rglob("*.py"):
            parts = file.relative_to(PACKAGE.parent).with_suffix("").parts
            package = ".".join(parts[:-1])
            module = package if file.stem == "__init__" else ".".join(parts)
            imports = graph[module] = set()
            for node in ast.parse(file.read_bytes(), filename=str(file)).body:
                if isinstance(node, ast.Import):
                    imports.update(canonical(alias.name) for alias in node.names)
                elif isinstance(node, ast.ImportFrom):
                    name = "." * node.level + (node.module or "")
                    source = canonical(resolve_name(name, package))
                    if source != module:  # A package can import its own children.
                        imports.add(source)
                    for alias in node.names:
                        self.assertNotIn(
                            alias.name,
                            SHARED_EXPORTS.get(source, ()),
                            f"{module}:{node.lineno} imports {alias.name} through {source}",
                        )
                        # Also resolve "from . import sibling" and package-level imports.
                        imports.add(canonical(f"{source}.{alias.name}"))

        local = {name: deps & graph.keys() for name, deps in graph.items()}
        TopologicalSorter(local).prepare()
