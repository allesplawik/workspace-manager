"""Bounded task handoffs scoped to a managed worktree or named task."""

from __future__ import annotations

import fcntl
import hashlib
import json
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from .core import Error, Repo, Service, Workspace, atomic, no_symlinks, run, safe_name

MAX_CHARS = 1000
MAX_RECORD_BYTES = 65_536
FIELDS = ("Stan", "Weryfikacja", "Dalej", "Blokada")
INSTRUCTIONS = (
    "\n## Task checkpoints\n\n"
    "Read one checkpoint with wm checkpoint show --current only when asked to take over. "
    "When the next action or blocker changes, or on unfinished handoff, save a checkpoint "
    "without waiting to be asked. Use Stan, Weryfikacja (actual checks or none), Dalej "
    "and optional Blokada on separate lines, up to 1000 characters. "
    "Use wm checkpoint revision --current, then wm checkpoint update --current "
    "--file PATH --revision REVISION. On conflict read and merge before retrying. "
    "At workspace root, use --repo NAME for the relevant repo or --scope NAME "
    "for a shared task; ask if ambiguous. Use --scope NAME on detached HEAD. "
    "Keep temporary files outside worktrees and omit secrets. "
    "Report denied writes with the checkpoint directory; never report an unsaved entry as saved.\n"
)


@dataclass(frozen=True)
class Scope:
    kind: str
    name: str
    branch: str = ""
    source: str = ""
    generation: str | None = None

    @property
    def label(self) -> str:
        return f"{self.name} [{self.branch}]" if self.branch else self.name

    @property
    def key(self) -> str:
        identity = [self.kind, self.name, self.branch]
        if self.source:
            identity.append(self.source)
        if self.generation is not None:
            identity.append(self.generation)
        value = json.dumps(identity)
        return hashlib.sha256(value.encode()).hexdigest()


def locate(
    service: Service,
    cwd: Path,
    current: bool,
    name: str | None,
    workspace_id: str | None,
    repo_name: str | None = None,
) -> tuple[Workspace, Scope]:
    if sum((current, name is not None, repo_name is not None)) != 1 or (
        current and workspace_id is not None
    ):
        raise Error("Choose --current, --repo NAME or --scope NAME")
    cwd = no_symlinks(cwd)
    if workspace_id is not None:
        workspace = service.get(workspace_id)
    else:
        matches = [
            item
            for item in service.list()
            if cwd.is_relative_to(Path(item.path)) and item.phase not in {"missing", "unknown"}
        ]
        if not matches:
            raise Error("Current directory is outside a managed workspace")
        workspace = max(matches, key=lambda item: len(Path(item.path).parts))
    if name is not None:
        return workspace, Scope("shared", safe_name(name))
    ready = [repo for repo in workspace.repos if repo.phase == "ready"]
    root = Path(workspace.path)
    if repo_name is not None:
        for repo in ready:
            if repo.name == repo_name:
                return workspace, repo_scope(root, repo, root / repo.name)
        raise Error(f"Managed worktree not found: {repo_name}")
    if cwd == root and len(ready) == 1:
        repo = ready[0]
        return workspace, repo_scope(root, repo, root / repo.name)
    for repo in ready:
        if cwd.is_relative_to(root / repo.name):
            return workspace, repo_scope(root, repo, cwd)
    raise Error("Choose a managed worktree with --repo NAME or a shared task with --scope NAME")


def repo_scope(workspace_root: Path, repo: Repo, cwd: Path) -> Scope:
    root = no_symlinks(workspace_root / repo.name)
    if Path(run(["git", "rev-parse", "--show-toplevel"], cwd)).resolve() != root:
        raise Error("Current directory belongs to a different Git worktree")
    common_dir = ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"]
    source = no_symlinks(Path(repo.source))
    if Path(run(common_dir, cwd)).resolve() != Path(run(common_dir, source)).resolve():
        raise Error("Worktree does not belong to the registered repository")
    ref = run(["git", "rev-parse", "--symbolic-full-name", "HEAD"], cwd)
    if not ref.startswith("refs/heads/"):
        raise Error("Detached HEAD; select a task with --scope NAME")
    return Scope("repo", repo.name, ref.removeprefix("refs/heads/"), repo.source, repo.generation)


def render(proposal: str) -> str:
    lines = proposal.strip().splitlines()
    if (
        len(lines) not in (3, 4)
        or any(
            not line.startswith(f"{field}: ") or not line[len(field) + 2 :].strip()
            for field, line in zip(FIELDS, lines)
        )
        or "\0" in proposal
    ):
        raise Error("Use one line each for Stan, Weryfikacja, Dalej and optional Blokada")
    content = "\n".join(line.rstrip() for line in lines) + "\n"
    if len(content) > MAX_CHARS:
        raise Error(f"Checkpoint exceeds {MAX_CHARS} characters; nothing was saved")
    return content


class Checkpoints:
    def __init__(self, workspace: Workspace):
        self.workspace_id = workspace.id
        self.directory = no_symlinks(Path(workspace.path) / ".wm/checkpoints")

    @staticmethod
    def _record(path: Path) -> tuple[Scope, dict[str, str]]:
        try:
            path = no_symlinks(path)
            if not stat.S_ISREG(path.stat().st_mode):
                raise ValueError("expected a regular file")
            with path.open("rb") as stream:
                data = stream.read(MAX_RECORD_BYTES + 1)
            if len(data) > MAX_RECORD_BYTES:
                raise ValueError("record exceeds the size limit")
            stored = json.loads(data)
            if not isinstance(stored, dict):
                raise TypeError("expected an object")
            fields = ("kind", "name", "branch", "content", "revision")
            if any(not isinstance(stored.get(field), str) for field in fields):
                raise ValueError("missing or invalid fields")
            source = stored.get("source", "")
            if not isinstance(source, str):
                raise TypeError("invalid repository source")
            generation = stored.get("generation")
            if generation is not None and (
                not isinstance(generation, str)
                or not re.fullmatch(r"[0-9a-f]{32}", generation)
                or not source
            ):
                raise ValueError("invalid repository generation")
            scope = Scope(stored["kind"], stored["name"], stored["branch"], source, generation)
            safe_name(scope.name)
            if (
                scope.kind not in {"repo", "shared"}
                or (scope.kind == "shared" and (scope.branch or source))
                or (scope.kind == "repo" and not scope.branch)
                or (source and not Path(source).is_absolute())
                or scope.key != path.stem
                or not re.fullmatch(r"[0-9a-f]{64}", stored["revision"])
            ):
                raise ValueError("invalid scope or revision")
            return scope, {"content": render(stored["content"]), "revision": stored["revision"]}
        except (Error, RecursionError, TypeError, ValueError) as exc:
            raise Error(f"Invalid checkpoint {path}: {exc}") from exc

    def read(self, scope: Scope) -> dict[str, str] | None:
        try:
            _, snapshot = self._record(self.directory / f"{scope.key}.json")
        except FileNotFoundError:
            return None
        return snapshot

    def _scope_token(self, scope: Scope) -> str:
        return hashlib.sha256(f"{self.workspace_id}:{scope.key}".encode()).hexdigest()

    def format_revision(self, scope: Scope, revision: str) -> str:
        return f"{self._scope_token(scope)}:{revision}"

    def revision_token(self, scope: Scope) -> str:
        snapshot = self.read(scope)
        return self.format_revision(scope, snapshot["revision"] if snapshot else "missing")

    def update_with_token(self, scope: Scope, proposal: str, token: str) -> str:
        key, separator, revision = token.partition(":")
        if not separator or key != self._scope_token(scope):
            raise Error("Checkpoint scope changed or revision is invalid; refresh the revision")
        return self.format_revision(scope, self.update(scope, proposal, revision))

    def update(self, scope: Scope, proposal: str, expected: str) -> str:
        content = render(proposal)
        self.directory.mkdir(exist_ok=True)
        with no_symlinks(self.directory / f"{scope.key}.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            current = self.read(scope)
            if expected != (current["revision"] if current else "missing"):
                raise Error("Checkpoint changed; read and merge before retrying")
            revision = hashlib.sha256(f"{expected}\n{content}".encode()).hexdigest()
            atomic(
                no_symlinks(self.directory / f"{scope.key}.json"),
                {
                    "kind": scope.kind,
                    "name": scope.name,
                    "branch": scope.branch,
                    "source": scope.source,
                    "generation": scope.generation,
                    "content": content,
                    "revision": revision,
                },
            )
        return revision

    def entries(self) -> tuple[list[tuple[str, str]], list[str]]:
        entries = []
        errors = []
        for path in sorted(no_symlinks(self.directory).glob("*.json")):
            try:
                scope, snapshot = self._record(path)
            except (Error, OSError) as exc:
                errors.append(str(exc))
                continue
            label = scope.label
            if scope.source:
                label = f"{label} · {scope.source}"
            if scope.generation:
                label = f"{label} · {scope.generation[:8]}"
            elif scope.kind == "repo":
                label = f"{label} · legacy scope"
            entries.append((label, snapshot["content"]))
        return sorted(entries), errors
