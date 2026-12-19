"""Rebuild and verify the two portable packages locally, without publishing."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import re
import stat
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from persona_files import MANIFESTS, NAME, PLUGIN, ROOT, check_path, hashes, runtime, validate_links


def manifests():
    data = {}
    for file in MANIFESTS:
        path = PLUGIN / file
        check_path(path)
        data[file] = path.read_bytes()
    normal, codex = (json.loads(data[p]) for p in MANIFESTS)
    interface = normal["extensions"]["com.openai"]["interface"]
    version = normal["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[a-zA-Z0-9.-]+)?", version):
        raise ValueError("Unsafe or invalid version")
    if not (normal["name"] == codex["name"] == NAME and codex["skills"] == "./skills"
            and version == codex["version"]
            and normal["description"] == codex["description"] == codex["interface"]["longDescription"]
            and all(interface[k] == codex["interface"][k] for k in
                    ("displayName", "shortDescription", "defaultPrompt"))):
        raise ValueError("Plugin manifests disagree")
    if "暗抽" in json.dumps([normal, codex], ensure_ascii=False):
        raise ValueError("Obsolete startup prompt")
    market = json.loads((ROOT / ".agents/plugins/marketplace.json").read_bytes())
    entries = [p for p in market["plugins"] if p["name"] == NAME]
    if len(entries) != 1 or entries[0]["source"] != {"source": "local", "path": "./plugins/" + NAME}:
        raise ValueError("Marketplace path mismatch")
    return version, data


def archive(entries, prefix, source):
    stream = BytesIO()
    with ZipFile(stream, "w") as out:
        for name, data in sorted(entries.items()):
            info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            out.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    result = stream.getvalue()
    with ZipFile(BytesIO(result)) as check:
        names = check.namelist()
        if len({n.casefold() for n in names}) != len(names) or check.testzip() is not None:
            raise ValueError("Duplicate name or corrupt member")
        for n in names:
            if n.startswith("/") or "\\" in n or ":" in n or any(p in ("", ".", "..") for p in n.split("/")):
                raise ValueError(f"Invalid archive path: {n}")
        unpacked = {n: check.read(n) for n in names}
        skill = {n[len(prefix):]: b for n, b in unpacked.items() if n.startswith(prefix)}
        if hashes(unpacked) != hashes(entries) or hashes(skill) != hashes(source):
            raise ValueError("Archive inventory differs from source")
        validate_links(skill)
    return result


def packages():
    files = runtime()
    version, metadata = manifests()
    for kind, prefix, extras in (("", f"skills/{NAME}/", metadata), ("-skill", f"{NAME}/", {})):
        entries = {**extras, **{prefix + k: v for k, v in files.items()}}
        yield f"{NAME}{kind}-{version}.zip", archive(entries, prefix, files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    parser.add_argument("--check", action="store_true", help="build twice in memory only")
    args = parser.parse_args()
    result = dict(packages())
    if result != dict(packages()):
        raise ValueError("Non-reproducible archives")
    if not args.check:
        output = args.output.expanduser().absolute()
        if ".." in output.parts:
            raise ValueError("Use an output path without '..'")
        check_path(output, stop_at=output)
        output.mkdir(parents=True, exist_ok=True)
        output = output.resolve(strict=True)
        for name, data in result.items():
            path = output / name
            check_path(path, stop_at=output)
            if not path.exists():
                with path.open("xb") as out:
                    out.write(data)
            elif path.read_bytes() != data:
                raise FileExistsError(f"Use a fresh output directory: {path}")
    for name, digest in hashes(result).items():
        print(digest, name)


if __name__ == "__main__":
    main()
