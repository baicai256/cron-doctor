"""极简 cron 表达式解析。

只实现 GitHub Actions 支持的 5 段 POSIX cron 的一个子集：
分 时 日 月 周，每段支持 `*`、数字、区间 `a-b`、步长 `*/n` 与 `a-b/n`、逗号列表。

解析结果用于两项判断：
1. 表达式是否合法（GitHub 不接受会直接静默忽略该条 schedule）。
2. 最小触发间隔，用来发现「每 1 分钟」这类会被 GitHub 拒绝的高频写法。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

FIELD_RANGES = [
    ("minute", 0, 59),
    ("hour", 0, 23),
    ("day", 1, 31),
    ("month", 1, 12),
    ("weekday", 0, 6),
]

_TOKEN_RE = re.compile(r"^\*$|^\d+$|^\d+-\d+$|^\*/\d+$|^\d+-\d+/\d+$")


class CronError(ValueError):
    """cron 表达式不合法。"""


@dataclass(frozen=True)
class Cron:
    raw: str
    fields: tuple[str, ...]

    @property
    def minute(self) -> str:
        return self.fields[0]

    @property
    def hour(self) -> str:
        return self.fields[1]


def parse(expr: str) -> Cron:
    """解析并校验 5 段 cron，非法时抛 CronError。"""
    if not isinstance(expr, str):
        raise CronError("cron 必须是字符串")

    fields = expr.split()
    if len(fields) != 5:
        raise CronError(f"需要 5 段（分 时 日 月 周），实际 {len(fields)} 段")

    for value, (name, low, high) in zip(fields, FIELD_RANGES):
        for part in value.split(","):
            if not _TOKEN_RE.match(part):
                raise CronError(f"{name} 段存在无法识别的写法: {part!r}")
            for number in _expand_bounds(part):
                if not low <= number <= high:
                    raise CronError(
                        f"{name} 段取值 {number} 超出范围 {low}-{high}"
                    )
    return Cron(raw=expr, fields=tuple(fields))


def _expand_bounds(part: str) -> list[int]:
    """取出一个片段里出现的所有数字（用于范围校验）。"""
    if part == "*":
        return []
    body = part.split("/")[0]
    if body == "*":
        return []
    if "-" in body:
        start, end = body.split("-", 1)
        return [int(start), int(end)]
    return [int(body)]


def min_interval_minutes(cron: Cron) -> int | None:
    """估算最小触发间隔（分钟）。

    只对能被可靠推导的写法返回结果：
    - `*/n` 且小时为 `*` → n 分钟
    - 分钟段为固定值、小时段为 `*` → 60 分钟
    - 否则返回 None（不做猜测）
    """
    minute, hour = cron.minute, cron.hour

    if minute.startswith("*/"):
        return int(minute.split("/")[1])
    if minute.isdigit() and hour == "*":
        return 60
    return None
