"""Install PersonaDraw in one project. Never edit host preferences."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import tempfile
import uuid

from persona_files import NAME, V024, check_path, hashes, read_tree, runtime


@contextmanager
def project_lock(state):
    """The OS releases the lock after a crash. Keep its inode stable between runs."""
    state.mkdir(exist_ok=True)
    path = state / "install.lock"
    check_path(path)
    if path.exists() and not path.is_file():
        raise ValueError(f"Invalid lock file: {path}")
    with path.open("a+b") as stream:
        if os.name == "nt":
            import msvcrt
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX)
            yield


def layout(host, project):
    project = project.expanduser()
    if ".." in project.parts:
        raise ValueError("Use a project path without '..'")
    project = project.absolute()
    check_path(project, stop_at=project)
    project = project.resolve(strict=True)
    if not project.is_dir():
        raise ValueError(f"Expected an existing project: {project}")
    if host == "dsh":
        project = next((p for p in (project, *project.parents) if (p / ".git").exists()), project)
    if project == Path.home().resolve() or project == Path(project.anchor):
        raise ValueError("Choose a project, not a home or filesystem root")
    target = project / (".claude" if host == "claude" else ".agents") / "skills" / NAME
    state = project / ".persona-draw" / target.parents[1].name.lstrip(".")
    return project, target, state


def check_candidates(project, target):
    check_path(target, stop_at=project)
    primary = target.parents[1].name
    for directory in (primary, ".dsh", ".agent", ".gemini"):
        base = project / directory / "skills"
        for candidate in (base / NAME, base / f"{NAME}.md"):
            check_path(candidate, stop_at=project)
            if candidate != target and candidate.exists():
                raise ValueError(f"Existing project candidate: {candidate}")


def verify(folder, expected):
    actual = hashes(read_tree(folder))
    if actual != expected:
        raise ValueError(f"Verification failed: {folder}")


def switch(staged, target, expected, previous, backup):
    if previous is not None:
        verify(target, previous)
        if backup.exists():
            raise ValueError(f"Backup already exists: {backup}")
        target.rename(backup)
    moved = False
    try:
        if os.path.lexists(target):
            raise ValueError(f"Destination changed: {target}")
        staged.rename(target)
        moved = True
        verify(target, expected)
    except BaseException:
        if moved:
            # Keep failed trees for inspection, outside discovery directories.
            destination = staged if staged.name == "backup-0.4.24" else backup.parent / f"failed-{uuid.uuid4().hex}"
            target.rename(destination)
        if previous is not None and not os.path.lexists(target):
            backup.rename(target)
        raise


def install(host, project, *, upgrade=False, rollback=False, dry_run=False):
    project, target, state = layout(host, project)
    check_candidates(project, target)
    check_path(state, stop_at=project)
    files = runtime()
    expected = hashes(files)
    if dry_run:
        return decide(target, state, files, expected, upgrade, rollback, True)
    state.parent.mkdir(exist_ok=True)
    with project_lock(state):
        check_candidates(project, target)
        return decide(target, state, files, expected, upgrade, rollback, False)


def decide(target, state, files, expected, upgrade, rollback, dry_run):
    backup = state / "backup-0.4.24"
    check_path(backup)
    old = hashes(read_tree(target)) if target.exists() else None
    if old and old not in (expected, V024):
        changed = sorted(k for k in old.keys() | expected.keys() if old.get(k) != expected.get(k))
        raise ValueError(f"Customized or incomplete skill at {target}. Differing paths: {changed}")
    if old == V024 and os.path.lexists(backup):
        raise ValueError(f"Target is already 0.4.24. Inspect and move the extra backup "
                         f"{backup} outside the project before upgrading.")
    if rollback:
        if old == V024:
            return f"Already restored: {target}"
        verify(backup, V024)
        if dry_run:
            return f"Would restore {backup} to {target}"
        target.parent.mkdir(parents=True, exist_ok=True)
        switch(backup, target, V024, old, state / f"replaced-{uuid.uuid4().hex}")
        return f"Restored 0.4.24: {target}"
    if old == expected:
        return f"Already installed: {target}"
    if backup.exists():
        raise ValueError(f"Inspect existing backup {backup}. For interrupted upgrade use --rollback.")
    if old == V024 and not upgrade:
        raise ValueError(f"Verified 0.4.24: {target}. Review preferences before using --upgrade.")
    if upgrade and old is None:
        raise ValueError(f"No 0.4.24 installation at {target}. Omit --upgrade for a new install.")
    if dry_run:
        return f"Would install at {target}" + (f" after backup to {backup}" if old else "")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=state) as tmp:
        staged = Path(tmp) / NAME
        for name, data in files.items():
            path = staged / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        verify(staged, expected)
        switch(staged, target, expected, old, backup)
    return f"Installed: {target}" + (f" (backup: {backup})" if old else "")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=("dsh", "agy", "codex", "gemini", "claude"))
    parser.add_argument("project", type=Path, help="existing project directory")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--upgrade", action="store_true", help="replace only pristine 0.4.24")
    mode.add_argument("--rollback", action="store_true", help="restore verified 0.4.24 backup")
    parser.add_argument("--dry-run", action="store_true", help="inspect without writing")
    try:
        print(install(**vars(parser.parse_args())))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
