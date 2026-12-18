# SPDX-License-Identifier: AGPL-3.0-only
"""Build the offline reading map from locked Skills and Knowledge references."""

from collections import defaultdict
from pathlib import Path
import re
import sys
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    ROOT,
    check_output_path,
    check_tracked_links,
    frontmatter,
    load_index,
    readjson,
    run_cli,
    safe_write_text,
)

TARGET = ROOT / "docs/NAVIGATION.md"


def order(key):
    return tuple(
        (0, int(x)) if x.isdigit() else (1, x)
        for x in re.split(r"(\d+)", key.split("#")[1])
    )


def references():
    paths = {}
    refs = defaultdict(lambda: defaultdict(set))
    for folder in ("issues", "cases", "interpretations"):
        for path in sorted((ROOT / folder).rglob("*.md")):
            check_output_path(path, require_exists=True)
            text = path.read_text(encoding="utf-8")
            if not text.startswith("---\n"):
                continue
            meta = frontmatter(text)
            src = meta["id"]
            paths[src] = quote(path.relative_to(ROOT).as_posix())
            if folder == "issues":
                for field in ("articles", "standards"):
                    for key in meta.get(field, []):
                        refs[key][src].add("쟁점")
    file = ROOT / "relations/relations.jsonl"
    check_output_path(file, require_exists=True)
    for line in file.read_text(encoding="utf-8").splitlines():
        row = readjson(line)
        if row["dst"].startswith(("law/", "apps@")):
            refs[row["dst"]][row["src"]].add(row["type"])
    return paths, refs


def render():
    index, _, commit = load_index(ROOT)
    if commit == "WORKTREE":
        raise ValueError("Pinned Skills required")
    base = f"https://github.com/kapanet-dev/kapa_skills/blob/{commit}/"
    paths, refs = references()
    lines = [
        "# 실무기준 목차와 법령별 자료",
        "",
        f"[Skills 고정 색인]({base}docs/law-index.json) · `{commit}`",
        "",
        "번호는 색인 순서로 정렬했다. 제목을 누르면 해당 Skills 파일이 열린다. "
        "쟁점과 관계 기록은 검토 전 자료도 포함하며 적용 판본을 확정하지 않는다.",
        "",
        "[실무기준](#실무기준) · [법령](#법령)",
        "",
        "## 실무기준",
        "",
    ]

    def entry(key, item):
        label = item["title"] or "제목 없음"
        deleted = " (삭제)" if item.get("deleted") else ""
        lines.append(f"- `{key}` [{label}]({base}{item['skill']}){deleted}")
        for src, types in sorted(refs.pop(key, {}).items()):
            lines.append(f"  - [{src}](../{paths[src]}) · {', '.join(sorted(types))}")

    groups = defaultdict(list)
    for key in sorted(index["standards"], key=order):
        groups[key.split("#")[1].split("-")[0]].append(key)
    for number, keys in groups.items():
        first = index["standards"][keys[0]]
        title = first["title"] if keys[0].endswith("#" + number) else "번호군"
        lines.extend([f"### {number} {title}", ""])
        for key in keys:
            entry(key, index["standards"][key])
        lines.append("")

    lines.extend(["## 법령", ""])
    articles = defaultdict(list)
    for key in index["articles"]:
        articles[key.split("@")[0]].append(key)
    collections = defaultdict(list)
    for code, law in index["laws"].items():
        collections[law["collection"]].append((law["name"], code, law["versions_file"]))
    for group in sorted(collections):
        lines.append(f"- [{group}](#{group}) · {len(collections[group])}개")
    for group, laws in sorted(collections.items()):
        lines.extend(["", f"### {group}", ""])
        for name, code, versions in sorted(laws):
            law_id = "law/" + code
            keys = articles.pop(law_id, [])
            lines.extend([f"#### {name} · [`{law_id}`]({base}{versions})", ""])
            if not keys:
                lines.append("고정 색인에 연결 조문 없음")
            for key in sorted(keys, key=order):
                entry(key, index["articles"][key])
            lines.append("")
    if refs or articles:
        raise ValueError("Unmapped references or laws")
    return "\n".join(lines)


def main():
    check_tracked_links(ROOT)
    check_output_path(TARGET)
    safe_write_text(TARGET, render())
    return 0


if __name__ == "__main__":
    sys.exit(run_cli(main))
