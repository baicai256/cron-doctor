"""命令行入口。"""

from __future__ import annotations

import argparse
import fnmatch
import json
import sys
from pathlib import Path

from . import __version__
from .checks import ERROR, INFO, WARN, Issue, check_file

SYMBOL = {ERROR: "✖", WARN: "▲", INFO: "·"}
LEVEL_ORDER = {ERROR: 0, WARN: 1, INFO: 2}


def filter_issues(issues: list[Issue], min_level: str) -> list[Issue]:
    """只保留不低于指定级别的问题。"""
    threshold = LEVEL_ORDER[min_level]
    return [i for i in issues if LEVEL_ORDER[i.level] <= threshold]


def _collect(
    targets: list[Path], excludes: list[str] | None = None
) -> tuple[list[Issue], list[Path]]:
    patterns = excludes or []
    files: list[Path] = []
    for target in targets:
        if target.is_dir():
            files.extend(sorted(target.glob("*.yml")))
            files.extend(sorted(target.glob("*.yaml")))
        elif target.is_file():
            files.append(target)

    if patterns:
        files = [
            f for f in files
            if not any(fnmatch.fnmatch(str(f), p) or fnmatch.fnmatch(f.name, p) for p in patterns)
        ]

    issues: list[Issue] = []
    for path in files:
        issues.extend(check_file(path))
    return issues, files


def _render_text(issues: list[Issue], file_count: int) -> str:
    lines: list[str] = []
    by_file: dict[str, list[Issue]] = {}
    for issue in issues:
        by_file.setdefault(issue.file, []).append(issue)

    for path, items in by_file.items():
        items.sort(key=lambda i: (LEVEL_ORDER[i.level], i.code))
        lines.append(f"\n{path}")
        for issue in items:
            lines.append(f"  {SYMBOL[issue.level]} [{issue.code}] {issue.message}")
            if issue.hint:
                lines.append(f"      → {issue.hint}")

    counts = {level: sum(1 for i in issues if i.level == level) for level in (ERROR, WARN, INFO)}
    lines.append("")
    lines.append(
        f"检查 {file_count} 个文件：{counts[ERROR]} 错误 / {counts[WARN]} 警告 / {counts[INFO]} 提示"
    )
    if not issues:
        lines.append("没有发现问题。")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cron-doctor",
        description="体检 GitHub Actions 定时任务的常见坑",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        default=[Path(".github/workflows")],
        help="workflow 文件或目录，默认 .github/workflows",
    )
    parser.add_argument("--format", choices=["text", "json"], default="text", help="输出格式")
    parser.add_argument(
        "--min-level",
        choices=["info", "warn", "error"],
        default="info",
        help="只显示不低于该级别的问题，默认 info",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="GLOB",
        help="排除匹配的文件名（可重复），如 --exclude 'release-*.yml'",
    )
    parser.add_argument(
        "--fail-on",
        choices=["error", "warn", "never"],
        default="error",
        help="出现哪个级别的问题时返回非零退出码，默认 error",
    )
    parser.add_argument("--version", action="version", version=f"cron-doctor {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    issues, files = _collect(args.paths, args.exclude)
    issues = filter_issues(issues, args.min_level)

    if args.format == "json":
        payload = {
            "version": __version__,
            "files": [str(f) for f in files],
            "issues": [i.to_dict() for i in issues],
            "summary": {
                level: sum(1 for i in issues if i.level == level)
                for level in (ERROR, WARN, INFO)
            },
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(_render_text(issues, len(files)))

    if args.fail_on == "never":
        return 0
    threshold = ERROR if args.fail_on == "error" else WARN
    return 1 if any(i.level == threshold for i in issues) else 0


if __name__ == "__main__":
    sys.exit(main())
