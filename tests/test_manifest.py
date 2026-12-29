"""Tests for what the integration and its iCal package depend on."""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import sys
from importlib.metadata import packages_distributions, requires
from pathlib import Path

INTEGRATION = Path(__file__).parent.parent / "custom_components" / "ical_feed"


def _distribution_name(requirement: str) -> str:
    """Return the normalized package name of a requirement string."""
    name = re.match(r"[A-Za-z0-9._-]+", requirement)
    assert name, requirement
    return re.sub(r"[-_.]+", "-", name.group()).lower()


def _imported_modules() -> dict[str, set[str]]:
    """Return the top-level modules the integration imports, per file."""
    imports: dict[str, set[str]] = {}
    for path in sorted(INTEGRATION.rglob("*.py")):
        tree = ast.parse(path.read_text())
        # Imports under TYPE_CHECKING never run, so they need no package.
        skipped = {
            id(node)
            for guard in ast.walk(tree)
            if isinstance(guard, ast.If) and "TYPE_CHECKING" in ast.unparse(guard.test)
            for node in ast.walk(guard)
        }
        for node in ast.walk(tree):
            if id(node) in skipped:
                continue
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            else:
                continue
            for name in names:
                imports.setdefault(name.split(".")[0], set()).add(
                    str(path.relative_to(INTEGRATION))
                )
    return imports


def test_ical_writer_stands_alone(tmp_path: Path) -> None:
    """The iCal package works without Home Assistant and the integration."""
    shutil.copytree(INTEGRATION / "ical_writer", tmp_path / "ical_writer")

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, ical_writer; print('homeassistant' in sys.modules)",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.stdout.strip() == "False", result.stderr


def test_imports_are_declared() -> None:
    """Every imported package comes with Home Assistant or the manifest.

    A package that only happens to be installed, because another package
    needs it, stops the integration from loading once that changes.
    """
    manifest = json.loads((INTEGRATION / "manifest.json").read_text())
    declared = {
        _distribution_name(requirement)
        for requirement in [
            *manifest["requirements"],
            *(requires("homeassistant") or []),
        ]
    }
    distributions = packages_distributions()

    undeclared = {
        f"{module} ({', '.join(sorted(files))})"
        for module, files in _imported_modules().items()
        if module not in sys.stdlib_module_names
        and module != "homeassistant"
        and not {
            _distribution_name(distribution)
            for distribution in distributions.get(module, [])
        }
        & declared
    }

    assert not undeclared, (
        f"Add to requirements in manifest.json: {', '.join(sorted(undeclared))}"
    )
