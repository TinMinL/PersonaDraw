"""Produce isolated test inputs for the inline vs external experiment, never install them."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import build_dist
import persona_files as pf


def inline():
    files = pf.runtime()
    body = files["SKILL.md"].decode()
    sections = []
    for label, role in (("龙", "dragon"), ("猫", "cat")):
        path = f"references/personas/{role}.md"
        link = f"[{label}]({path}) · "
        if body.count(link) != 1:
            raise ValueError(f"Unexpected role link: {link}")
        body = body.replace(link, "")
        sections.append("## 仅" + label + "角色适用\n\n" + files.pop(path).decode().partition("\n")[2].strip())
    body = body.replace("只取当前一张卡", "只使用当前一张卡，龙猫用本页末对应段落，鲸和大小姐按链接取卡")
    body = body.rstrip() + "\n\n" + "\n\n".join(sections) + "\n"
    if len(body) + 100 > 2300:
        raise ValueError("Inline variant exceeds the startup budget")
    files["SKILL.md"] = body.encode()
    pf.validate_links(files)
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for the experiment")
    args = parser.parse_args()
    files = inline()
    _, manifests = build_dist.manifests()
    prefix = "skills/persona-draw/"
    entries = {**manifests, **{prefix + k: v for k, v in files.items()}}
    plugin = build_dist.archive(entries, prefix, files)
    args.output.mkdir(parents=True, exist_ok=False)
    for member, data in files.items():
        path = args.output / pf.NAME / member
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)
    (args.output / "inline-experiment.zip").write_bytes(plugin)
    print("Inline entry code points:", len(files["SKILL.md"].decode()))


if __name__ == "__main__":
    main()
