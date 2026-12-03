"""
Pre-push migration sanity checks (part of plain `just`).

Catches migration trees that would break after merging with main: multiple leaf
nodes, a duplicated number on a leaf, a new migration numbered at or below the
highest one on origin/main, and model/migration drift.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable, Iterable
from io import StringIO
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management import call_command
from django.db.migrations.loader import MigrationLoader

MAIN_REF = "origin/main"
FIX_HINT = (
    "Fix: renumber the new migration, set its dependency to the latest migration "
    f"on {MAIN_REF} (git fetch && git rebase {MAIN_REF}) and run the check again."
)
_NUMBER = re.compile(r"^(\d+)_")


def migration_number(name: str) -> int | None:
    match = _NUMBER.match(name)
    return int(match.group(1)) if match else None


def find_duplicate_prefixes(names: Iterable[str], leaves: Iterable[str]) -> list[str]:
    """
    Shared numeric prefix is only reported if one of the group is a leaf: old
    duplicates already followed by a (merge) migration are harmless.
    """
    groups: dict[int, list[str]] = {}
    for name in sorted(set(names)):
        number = migration_number(name)
        if number is not None:
            groups.setdefault(number, []).append(name)
    leaf_set = set(leaves)
    return [
        f"Duplicate migration number {number:04d}: {', '.join(group)}"
        for number, group in groups.items()
        if len(group) > 1 and leaf_set.intersection(group)
    ]


def find_stale_base(local: Iterable[str], main: Iterable[str]) -> list[str]:
    """New (not on main) migrations must be numbered above the highest on main."""
    main_names = set(main)
    numbers = [n for n in map(migration_number, main_names) if n is not None]
    if not numbers:
        return []
    highest = max(numbers)
    return [
        f"{name} is numbered {number:04d}, but {MAIN_REF} is already at {highest:04d}"
        for name in sorted(set(local) - main_names)
        if (number := migration_number(name)) is not None and number <= highest
    ]


def _git_main_names(app_dir: Path) -> list[str] | None:
    """Migration names on origin/main, None if it is not available (shallow CI)."""
    base = Path(settings.BASE_DIR)
    rel = (app_dir / "migrations").relative_to(base).as_posix()
    result = subprocess.run(
        ["git", "ls-tree", "--name-only", MAIN_REF, f"{rel}/"],
        cwd=base,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return None
    return [
        Path(line).stem
        for line in result.stdout.splitlines()
        if line.endswith(".py") and not line.endswith("__init__.py")
    ]


def _local_apps() -> list[tuple[str, Path]]:
    base = Path(settings.BASE_DIR) / "apps"
    return [
        (config.label, Path(config.path))
        for config in apps.get_app_configs()
        if Path(config.path).is_relative_to(base)
    ]


def check_migrations(
    main_names: Callable[[Path], list[str] | None] = _git_main_names,
    check_drift: bool = True,
) -> list[str]:
    """Run all checks, return a list of human readable problems (empty = OK)."""
    problems: list[str] = []
    loader = MigrationLoader(None, ignore_no_migrations=True)

    for label, app_dir in _local_apps():
        leaves = [name for _, name in loader.graph.leaf_nodes(label)]
        if len(leaves) > 1:
            problems.append(
                f"{label}: conflicting migrations (multiple leaf nodes): "
                f"{', '.join(sorted(leaves))}"
            )
        names = [name for lbl, name in loader.disk_migrations if lbl == label]
        problems += [f"{label}: {p}" for p in find_duplicate_prefixes(names, leaves)]
        on_main = main_names(app_dir)
        if on_main is not None:
            problems += [f"{label}: {p}" for p in find_stale_base(names, on_main)]

    if check_drift:
        out = StringIO()
        try:
            call_command(
                "makemigrations", check=True, dry_run=True, stdout=out, stderr=out
            )
        except SystemExit:
            problems.append(
                "Models changed without a migration (run `just makemigrations`):\n"
                + out.getvalue().strip()
            )
    return problems


def format_report(problems: list[str]) -> str:
    return "\n".join(f"- {p}" for p in problems) + f"\n\n{FIX_HINT}"
