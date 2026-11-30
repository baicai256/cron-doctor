"""针对 workflow 文件的静态检查。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

from . import cron as cronlib

ERROR = "error"
WARN = "warn"
INFO = "info"

# UTC 时段参考：GitHub 调度器在这些区间排队最严重（启发式，非官方数据）
PEAK_HOURS = {0, 1, 2, 13, 14, 15, 16, 17, 18}


@dataclass(frozen=True)
class Issue:
    level: str
    code: str
    file: str
    message: str
    hint: str

    def to_dict(self) -> dict:
        return asdict(self)


def _get(doc: dict, key: str):
    """YAML 1.1 会把裸 `on` 解析成布尔 True，这里统一处理。"""
    if key in doc:
        return doc[key]
    if key == "on" and True in doc:
        return doc[True]
    return None


def _schedules(on_block) -> list[str]:
    """取出所有 cron 表达式。"""
    if not isinstance(on_block, dict):
        return []
    raw = on_block.get("schedule")
    if raw is None:
        return []
    if isinstance(raw, dict):
        raw = [raw]
    result = []
    for item in raw or []:
        if isinstance(item, dict) and isinstance(item.get("cron"), str):
            result.append(item["cron"])
    return result


def check_file(path: Path) -> list[Issue]:
    """检查单个 workflow 文件，返回问题列表。"""
    name = str(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [Issue(ERROR, "READ_FAILED", name, f"无法读取文件: {exc}", "")]

    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        first = str(exc).splitlines()[0] if str(exc) else "YAML 解析失败"
        return [Issue(ERROR, "INVALID_YAML", name, f"YAML 语法错误: {first}", "")]

    if not isinstance(doc, dict):
        return [Issue(ERROR, "INVALID_WORKFLOW", name, "顶层不是映射（mapping）", "")]

    on_block = _get(doc, "on")
    crons = _schedules(on_block)
    if not crons:
        return []

    issues: list[Issue] = []
    issues.extend(_check_crons(name, crons))
    issues.extend(_check_jobs(name, doc, text))
    issues.extend(_check_triggers(name, on_block))
    issues.extend(_check_permissions(name, doc))
    issues.extend(_check_activity(name, text))
    return issues


def _check_crons(name: str, crons: list[str]) -> list[Issue]:
    issues: list[Issue] = []
    parsed = []

    for expr in crons:
        try:
            parsed.append(cronlib.parse(expr))
        except cronlib.CronError as exc:
            issues.append(
                Issue(
                    ERROR,
                    "INVALID_CRON",
                    name,
                    f"cron `{expr}` 非法：{exc}",
                    "GitHub 会静默忽略非法 schedule，等同于没有定时。",
                )
            )

    if parsed and len(crons) == 1:
        issues.append(
            Issue(
                WARN,
                "SINGLE_SCHEDULE",
                name,
                "只有一个定时点",
                "GitHub 定时器高峰可延迟 10~60 分钟。建议再加一个时间点互为备份，"
                "任务本身做成幂等即可。",
            )
        )

    for item in parsed:
        interval = cronlib.min_interval_minutes(item)
        if interval is not None and interval < 5:
            issues.append(
                Issue(
                    ERROR,
                    "TOO_FREQUENT",
                    name,
                    f"`{item.raw}` 间隔约 {interval} 分钟",
                    "GitHub 最短支持 5 分钟，更快的写法会被拒绝或严重降频。",
                )
            )

        if item.minute == "0":
            issues.append(
                Issue(
                    INFO,
                    "ON_THE_HOUR",
                    name,
                    f"`{item.raw}` 落在整点",
                    "整点是最拥堵的调度时刻，改成 7、17、23 这类奇数分钟可减少延迟。",
                )
            )

        hours = _expand_hours(item.hour)
        if hours and PEAK_HOURS.intersection(hours):
            issues.append(
                Issue(
                    INFO,
                    "PEAK_HOUR",
                    name,
                    f"`{item.raw}` 命中 UTC 高峰时段 {sorted(PEAK_HOURS.intersection(hours))}",
                    "高峰期排队更久，可考虑挪到 UTC 20:00~23:00（北京时间凌晨）。",
                )
            )

    if len(parsed) > 1:
        seen: set[str] = set()
        for item in parsed:
            if item.raw in seen:
                issues.append(
                    Issue(WARN, "DUPLICATE_CRON", name, f"重复的 cron `{item.raw}`", "删掉重复项。")
                )
            seen.add(item.raw)

    return issues


def _expand_hours(hour: str) -> set[int]:
    """把 hour 段展开成具体小时集合，无法确定时返回空集。"""
    result: set[int] = set()
    for part in hour.split(","):
        body = part.split("/")[0]
        if body == "*":
            continue
        if "-" in body:
            start, end = (int(x) for x in body.split("-"))
            result.update(range(start, end + 1))
        elif body.isdigit():
            result.add(int(body))
    return result


def _check_jobs(name: str, doc: dict, text: str) -> list[Issue]:
    issues: list[Issue] = []
    jobs = doc.get("jobs")
    if not isinstance(jobs, dict):
        return issues

    workflow_concurrency = doc.get("concurrency")

    for job_id, job in jobs.items():
        if not isinstance(job, dict):
            continue
        if not (job.get("concurrency") or workflow_concurrency):
            issues.append(
                Issue(
                    WARN,
                    "NO_CONCURRENCY",
                    name,
                    f"job `{job_id}` 没有 concurrency",
                    "手动触发与定时触发可能并发，产生重复执行。加 concurrency group 可串行化。",
                )
            )
        if "timeout-minutes" not in job:
            issues.append(
                Issue(
                    WARN,
                    "NO_TIMEOUT",
                    name,
                    f"job `{job_id}` 没有 timeout-minutes",
                    "任务卡死时会一直占用额度（私有仓库按分钟计费），建议设 5~10 分钟。",
                )
            )
    return issues


def _check_triggers(name: str, on_block) -> list[Issue]:
    keys = set(on_block.keys()) if isinstance(on_block, dict) else set()
    if "workflow_dispatch" not in keys:
        return [
            Issue(
                INFO,
                "NO_MANUAL_TRIGGER",
                name,
                "没有 workflow_dispatch",
                "缺少手动触发入口，出问题时无法立刻补跑验证。",
            )
        ]
    return []


def _check_permissions(name: str, doc: dict) -> list[Issue]:
    if doc.get("permissions") is not None:
        return []
    jobs = doc.get("jobs") or {}
    if any(isinstance(j, dict) and j.get("permissions") is not None for j in jobs.values()):
        return []
    return [
        Issue(
            INFO,
            "NO_PERMISSIONS",
            name,
            "没有声明 permissions",
            "默认令牌权限可能超出需要。显式声明最小权限（如 contents: read）更安全。",
        )
    ]


def _check_activity(name: str, text: str) -> list[Issue]:
    """60 天无仓库活动会导致定时任务被自动停用。"""
    if "git push" in text or "gh secret set" in text:
        return []
    return [
        Issue(
            WARN,
            "INACTIVITY_RISK",
            name,
            "定时任务没有产生任何仓库活动",
            "仓库连续 60 天无提交/PR 时，GitHub 会自动停用 schedule。"
            "可加一个每月提交一次心跳文件的步骤保活。",
        )
    ]
