"""Checkpoint selection, limits and revisions through the CLI."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from workspace_manager.checkpoint import MAX_CHARS, Checkpoints, Scope
from workspace_manager.cli import app
from workspace_manager.core import Config, Error, Service, run

NOTE = "Stan: Zmieniono walidację.\nWeryfikacja: Testy jednostkowe przeszły.\nDalej: pytest tests/integration\n"


def test_current_checkpoint_cli_selects_actual_worktree_and_branch(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    source = root / "source"
    source.mkdir()
    run(["git", "init"], source)
    run(
        [
            "git",
            "-c",
            "user.name=WM",
            "-c",
            "user.email=wm@example.invalid",
            "commit",
            "--allow-empty",
            "-m",
            "initial",
        ],
        source,
    )
    service = Service(Config(root / "work", root, root / "state"))
    workspace = service.create("task")
    service.add(workspace.id, source, "api", "task/api")
    tree = Path(workspace.path) / "api"
    nested = tree / "nested"
    nested.mkdir()
    monkeypatch.chdir(nested)
    runner = CliRunner()
    proposal = root / "proposal"
    proposal.write_text(NOTE, encoding="utf-8")
    with patch("workspace_manager.cli.Service", return_value=service):
        assert runner.invoke(app, ["checkpoint", "show", "--current"]).stdout == ""
        revision = runner.invoke(app, ["checkpoint", "revision", "--current"]).stdout.strip()
        assert revision.endswith(":missing")
        update = runner.invoke(
            app,
            ["checkpoint", "update", "--current", "--file", str(proposal), "--revision", revision],
        )
        assert update.exit_code == 0, update.exception
        assert runner.invoke(app, ["checkpoint", "show", "--current"]).stdout == NOTE
        saved = runner.invoke(app, ["checkpoint", "show", "--current", "--json"])
        assert json.loads(saved.stdout)["revision"] == update.stdout.strip()
        status = runner.invoke(app, ["checkpoint", "revision", "--current"])
        assert status.stdout == update.stdout
        monkeypatch.chdir(Path(workspace.path))
        assert runner.invoke(app, ["checkpoint", "show", "--current"]).stdout == NOTE
        assert runner.invoke(app, ["checkpoint", "show", "--repo", "api"]).stdout == NOTE
        monkeypatch.chdir(nested)
        run(["git", "switch", "-c", "different"], tree)
        assert runner.invoke(app, ["checkpoint", "show", "--current"]).stdout == ""
        wrong_scope = runner.invoke(
            app,
            ["checkpoint", "update", "--current", "--file", str(proposal), "--revision", revision],
        )
        assert isinstance(wrong_scope.exception, Error)
        assert "scope changed" in str(wrong_scope.exception)
        assert runner.invoke(app, ["checkpoint", "show", "--current"]).stdout == ""
        run(["git", "switch", "--detach"], tree)
        detached = runner.invoke(app, ["checkpoint", "show", "--current"])
        assert isinstance(detached.exception, Error)
        assert "Detached HEAD" in str(detached.exception)
        shared_revision = runner.invoke(
            app, ["checkpoint", "revision", "--scope", "release"]
        ).stdout.strip()
        shared = runner.invoke(
            app,
            [
                "checkpoint",
                "update",
                "--scope",
                "release",
                "--file",
                str(proposal),
                "--revision",
                shared_revision,
            ],
        )
        assert shared.exit_code == 0, shared.exception
        assert runner.invoke(app, ["checkpoint", "show", "--scope", "release"]).stdout == NOTE


def test_checkpoint_size_and_concurrent_writes(tmp_path):
    root = tmp_path.resolve()
    service = Service(Config(root / "work", root, root / "state"))
    store = Checkpoints(service.create("task"))
    task = Scope("repo", "api", "task/auth")
    other = Scope("shared", "release")
    bounded = NOTE.rstrip("\n") + "ą" * (MAX_CHARS - len(NOTE)) + "\n"

    def write(scope):
        try:
            return store.update(scope, bounded, "missing")
        except Error:
            return None

    with ThreadPoolExecutor() as pool:
        results = list(pool.map(write, [task, task, other]))
    assert sum(result is not None for result in results[:2]) == 1
    assert results[2] is not None
    saved = store.read(task)
    assert saved is not None
    assert len(saved["content"]) == MAX_CHARS
    with pytest.raises(Error, match="1000"):
        store.update(task, bounded.rstrip("\n") + "x\n", saved["revision"])
    assert store.read(task) == saved
    revision = store.update(task, NOTE, saved["revision"])
    with pytest.raises(Error, match="changed"):
        store.update(task, NOTE, saved["revision"])
    assert store.read(task) == {"content": NOTE, "revision": revision}


@pytest.mark.parametrize("reuse_source_path", [False, True])
def test_reused_alias_does_not_read_checkpoint_from_unrelated_source(tmp_path, reuse_source_path):
    from workspace_manager.checkpoint import locate

    root = tmp_path.resolve()
    sources = [root / "old", root / "new"]
    for source in sources:
        source.mkdir()
        run(["git", "init"], source)
        run(
            [
                "git",
                "-c",
                "user.name=WM",
                "-c",
                "user.email=wm@example.invalid",
                "commit",
                "--allow-empty",
                "-m",
                "initial",
            ],
            source,
        )
    service = Service(Config(root / "work", root, root / "state"))
    workspace = service.create("task")
    tree = Path(workspace.path) / "api"
    service.add(workspace.id, sources[0], "api", "task/api")
    store = Checkpoints(workspace)
    _, original = locate(service, tree, True, None, None)
    store.update(original, NOTE, "missing")
    with patch("workspace_manager.terminal.Tmux.list", return_value=[]):
        service.remove(workspace.id, "api", confirmed=True)
    replacement_source = sources[1]
    if reuse_source_path:
        sources[0].rename(root / "retired")
        replacement_source = sources[1].rename(sources[0])
    service.add(workspace.id, replacement_source, "api", "task/api")
    _, replacement = locate(service, tree, True, None, None)
    assert store.read(replacement) is None
    assert store.read(original)["content"] == NOTE


def test_bad_checkpoint_does_not_hide_healthy_entries(tmp_path):
    root = tmp_path.resolve()
    service = Service(Config(root / "work", root, root / "state"))
    store = Checkpoints(service.create("task"))
    bad = Scope("shared", "broken")
    healthy = Scope("shared", "healthy")
    store.update(healthy, NOTE, "missing")
    (store.directory / f"{bad.key}.json").write_text("{}")
    with pytest.raises(Error, match="Invalid checkpoint.*invalid fields"):
        store.read(bad)
    entries, errors = store.entries()
    assert entries == [("healthy", NOTE)]
    assert len(errors) == 1
    assert "invalid fields" in errors[0]


def test_checkpoint_revision_is_specific_to_workspace(tmp_path):
    root = tmp_path.resolve()
    service = Service(Config(root / "work", root, root / "state"))
    first = Checkpoints(service.create("first"))
    second = Checkpoints(service.create("second"))
    scope = Scope("shared", "release")
    with pytest.raises(Error, match="scope changed"):
        second.update_with_token(scope, NOTE, first.revision_token(scope))
    assert second.read(scope) is None
    first_revision = first.update_with_token(scope, NOTE, first.revision_token(scope))
    second.update_with_token(scope, NOTE, second.revision_token(scope))
    with pytest.raises(Error, match="scope changed"):
        second.update_with_token(scope, NOTE, first_revision)
