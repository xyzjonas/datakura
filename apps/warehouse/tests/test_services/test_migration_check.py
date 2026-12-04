import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.warehouse.core.services import migration_check as mc


@pytest.mark.parametrize(
    ("name", "expected"),
    [("0124_foo", 124), ("0001_initial", 1), ("initial", None), ("x_0001", None)],
)
def test_migration_number(name, expected):
    assert mc.migration_number(name) == expected


@pytest.mark.parametrize(
    ("names", "leaves", "expected"),
    [
        (["0123_a", "0124_a"], ["0124_a"], 0),
        # two heads sharing a number
        (["0123_a", "0124_a", "0124_b"], ["0124_a", "0124_b"], 1),
        # linear chain with duplicate number: flagged on purpose
        (["0124_a", "0124_b"], ["0124_b"], 1),
        # old duplicate already followed by a merge migration: harmless
        (["0124_a", "0124_b", "0125_merge"], ["0125_merge"], 0),
        ([], [], 0),
    ],
)
def test_find_duplicate_prefixes(names, leaves, expected):
    result = mc.find_duplicate_prefixes(names, leaves)
    assert len(result) == expected
    if expected:
        assert "0124" in result[0]


@pytest.mark.parametrize(
    ("local", "main", "offenders"),
    [
        (["0123_a", "0124_new"], ["0123_a"], []),
        (["0123_a", "0124_new"], ["0123_a", "0124_other"], ["0124_new"]),
        (["0123_a", "0123_new"], ["0123_a", "0124_other"], ["0123_new"]),
        # branch is just behind main, adds nothing
        (["0123_a"], ["0123_a", "0124_other"], []),
        (["0123_a", "0124_new"], [], []),
        (["0123_a", "custom"], ["0123_a"], []),
    ],
)
def test_find_stale_base(local, main, offenders):
    result = mc.find_stale_base(local, main)
    assert len(result) == len(offenders)
    for name in offenders:
        assert any(name in line for line in result)


class _FakeGraph:
    def __init__(self, leaves):
        self._leaves = leaves

    def leaf_nodes(self, label):
        return [(label, n) for n in self._leaves]


def _fake_loader(names, leaves):
    class Loader:
        def __init__(self, *args, **kwargs):
            self.graph = _FakeGraph(leaves)
            self.disk_migrations = {("warehouse", n): object() for n in names}

    return Loader


@pytest.mark.parametrize(
    ("names", "leaves", "expected"),
    [
        (["0001_a", "0002_a"], ["0002_a"], 0),
        (["0001_a", "0002_a", "0002_b"], ["0002_a", "0002_b"], 2),
    ],
)
def test_check_migrations_leaf_conflicts(monkeypatch, names, leaves, expected):
    monkeypatch.setattr(mc, "MigrationLoader", _fake_loader(names, leaves))
    problems = mc.check_migrations(main_names=lambda _: None, check_drift=False)
    assert len(problems) == expected
    if expected:
        assert "multiple leaf nodes" in problems[0]
        assert "0002_a" in problems[0] and "0002_b" in problems[0]


def test_check_migrations_stale_base(monkeypatch):
    monkeypatch.setattr(
        mc, "MigrationLoader", _fake_loader(["0001_a", "0002_new"], ["0002_new"])
    )
    problems = mc.check_migrations(
        main_names=lambda _: ["0001_a", "0002_other"], check_drift=False
    )
    assert len(problems) == 1
    assert "0002_new" in problems[0]


def test_git_main_names_unavailable_without_ref(monkeypatch):
    monkeypatch.setattr(mc, "MAIN_REF", "origin/does-not-exist")
    app_dir = mc._local_apps()[0][1]
    assert mc._git_main_names(app_dir) is None


def test_real_tree_is_consistent():
    assert mc.check_migrations(main_names=lambda _: None) == []


def test_command_ok(capsys):
    call_command("check_migrations")
    assert "Migrations OK" in capsys.readouterr().out


def test_command_fails_with_hint(monkeypatch):
    monkeypatch.setattr(
        "apps.warehouse.management.commands.check_migrations.check_migrations",
        lambda: ["warehouse: Duplicate migration number 0124: 0124_a, 0124_b"],
    )
    with pytest.raises(CommandError) as exc:
        call_command("check_migrations")
    message = str(exc.value)
    assert "0124_a" in message
    assert "renumber" in message
    assert "origin/main" in message
