"""Shared inventory for project installs and both portable archives (Python 3.10+)."""
from pathlib import Path
import hashlib
import stat
import posixpath
import re
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
NAME = "persona-draw"
PLUGIN = ROOT / "plugins" / NAME
SOURCE = PLUGIN / "skills" / NAME
ROLES = ("dragon", "cat", "whale", "claude")
RUNTIME = (
    "SKILL.md",
    *(f"references/personas/{role}.md" for role in ROLES),
    "references/controls.md", "references/portrait.md", "references/temperaments.md",
)
MANIFESTS = ("plugin.json", ".codex-plugin/plugin.json")
V024 = {"SKILL.md": "266b11e6736e68fb9f7199b2a779d148ef48d804c8faa4491df603585e884509"}


def check_path(path):
    """Check ancestors too, before resolving anything (including broken Windows junctions)."""
    for p in (*reversed(path.parents), path):
        try:
            info = p.lstat()
        except FileNotFoundError:
            break
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"Linked path: {p}")
        if p != path and not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"Not a directory: {p}")


def read_tree(folder):
    check_path(folder)
    if not folder.is_dir():
        raise ValueError(f"Missing directory: {folder}")
    files = {}

    def visit(current):
        children = list(current.iterdir())
        if not children:
            raise ValueError(f"Empty or unexpected directory: {current}")
        for child in children:
            check_path(child)
            if child.is_dir():
                visit(child)
            elif child.is_file():
                files[child.relative_to(folder).as_posix()] = child.read_bytes()
            else:
                raise ValueError(f"Non-regular file: {child}")

    visit(folder)
    return files


def hashes(files):
    return {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}


def runtime():
    files = read_tree(SOURCE)
    difference = set(files).symmetric_difference(RUNTIME)
    if difference:
        raise ValueError(f"Runtime inventory mismatch: {sorted(difference)}")
    for name, data in files.items():
        if not data.decode("utf-8").strip() or b"\r" in data:
            raise ValueError(f"Expected nonempty LF text: {name}")
    validate_links(files)
    return files


def validate_links(files):
    """Runtime Markdown uses simple inline links only. Reject ambiguous forms."""
    for name, blob in files.items():
        if not name.endswith(".md"):
            continue
        for line in blob.decode("utf-8").splitlines():
            links = list(re.finditer(r"!?\[[^\[\]]*\]\(([^()\s]+)\)", line))
            other = re.sub(r"!?\[[^\[\]]*\]\([^()\s]+\)", "", line)
            if "[" in other or "]" in other or re.search(r"<(?:a|img)\b", other, re.I):
                raise ValueError(f"Unsupported link form: {name}: {line}")
            for match in links:
                raw = match.group(1)
                url = urlsplit(raw)
                if url.scheme == "https" and url.hostname:
                    continue
                path = unquote(url.path, errors="strict")
                if (url.scheme or url.netloc or path.startswith("/") or
                        any(c in path for c in "\\:%<>\x00") or ".." in path.split("/")):
                    raise ValueError(f"Unsafe link in {name}: {raw}")
                target = posixpath.normpath(posixpath.join(posixpath.dirname(name), path)) if path else name
                if target not in files:
                    raise ValueError(f"Broken link in {name}: {raw}")
