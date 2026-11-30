# cron-doctor

[![CI](https://github.com/baicai256/cron-doctor/actions/workflows/ci.yml/badge.svg)](https://github.com/baicai256/cron-doctor/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

体检 GitHub Actions **定时任务**的常见坑。零配置，一条命令扫出会被静默忽略、延迟数小时、或干脆不跑的 schedule。

## 为什么做这个

GitHub 的 cron 调度器有几个不会报错、只会「悄悄失效」的行为，排查起来非常费时间：

| 现象 | 真实原因 |
|---|---|
| 9 点的任务到 10 点才跑 | 调度器排队，高峰期延迟 10~60 分钟是常态 |
| 跑了半个月好好的，突然再也不跑 | 仓库 60 天无提交，schedule 被自动停用 |
| 设了 `*/1 * * * *`，一次都没触发 | GitHub 最短只支持 5 分钟，过快的写法直接被丢弃 |
| 手动能跑，定时从没跑过 | cron 表达式非法，GitHub 静默忽略 |
| 定时和手动撞在一起，数据写重 | 没有 `concurrency`，两个实例并发执行 |

`cron-doctor` 把这些写成了 10 条静态检查，在提交前就能发现。

## 检查项

| 级别 | 代码 | 含义 |
|---|---|---|
| ✖ error | `INVALID_CRON` | cron 段数或取值非法，GitHub 会静默忽略 |
| ✖ error | `TOO_FREQUENT` | 间隔小于 5 分钟，不会被调度 |
| ✖ error | `INVALID_YAML` | 文件无法解析 |
| ▲ warn | `SINGLE_SCHEDULE` | 只有一个定时点，缺乏备份 |
| ▲ warn | `NO_CONCURRENCY` | 没有并发保护，可能重复执行 |
| ▲ warn | `NO_TIMEOUT` | 没有超时，卡死会持续消耗额度 |
| ▲ warn | `INACTIVITY_RISK` | 定时任务不产生任何仓库活动，有 60 天被停用风险 |
| ▲ warn | `DUPLICATE_CRON` | 重复的 cron 条目 |
| · info | `ON_THE_HOUR` | 落在整点，最拥堵的时刻 |
| · info | `PEAK_HOUR` | 命中 UTC 高峰时段 |
| · info | `NO_MANUAL_TRIGGER` | 缺少 `workflow_dispatch`，出问题无法补跑 |
| · info | `NO_PERMISSIONS` | 未声明最小权限 |

## 安装

```bash
pip install git+https://github.com/baicai256/cron-doctor.git
```

或者免安装，克隆后直接用：

```bash
git clone https://github.com/baicai256/cron-doctor.git
cd cron-doctor
python -m cron_doctor /path/to/repo/.github/workflows
```

## 使用

```bash
# 默认检查当前目录的 .github/workflows
cron-doctor

# 指定目录或文件
cron-doctor path/to/workflows --format text

# JSON 输出，便于接入其他工具
cron-doctor --format json --fail-on warn

# 只看警告和错误，忽略提示类噪音
cron-doctor --min-level warn

# 排除不需要检查的文件（可重复）
cron-doctor --exclude 'release-*.yml' --exclude 'docs/**'
```

### 输出示例

```
.github/workflows/nightly.yml
  ▲ [SINGLE_SCHEDULE] 只有一个定时点
      → GitHub 定时器高峰可延迟 10~60 分钟。建议再加一个时间点互为备份，任务本身做成幂等即可。
  · [ON_THE_HOUR] `0 21 * * *` 落在整点
      → 整点是最拥堵的调度时刻，改成 7、17、23 这类奇数分钟可减少延迟。

检查 1 个文件：0 错误 / 1 警告 / 1 提示
```

### 作为 CI 门禁

最省事的方式是直接引用本仓库的 composite Action：

```yaml
- uses: actions/checkout@v4
- uses: baicai256/cron-doctor@main
  with:
    fail-on: warn
```

也可以自己装：

```yaml
- name: 定时任务体检
  run: |
    pip install git+https://github.com/baicai256/cron-doctor.git
    cron-doctor --fail-on warn
```

| `--fail-on` | 退出码行为 |
|---|---|
| `error`（默认） | 有 error 时返回 1 |
| `warn` | 有 error 或 warn 时返回 1 |
| `never` | 永远返回 0，只报告 |

## 局限

- **静态检查，不执行任务**。它不会告诉你「这个 API 会不会挂」。
- `PEAK_HOUR` 的时段是社区经验值，不是 GitHub 公开的调度数据，仅作参考。
- `INACTIVITY_RISK` 用「文件里有没有 `git push` / `gh secret set`」做启发式判断，可能漏报（比如活动来自其他 workflow）。
- 不解析 `schedule` 之外的高级写法，如 `cron` 里的时区注释。

## 开发

```bash
git clone https://github.com/baicai256/cron-doctor.git
cd cron-doctor
python -m unittest discover -s tests -v
```

项目结构：

```
cron_doctor/
  cron.py     cron 解析与间隔推导
  checks.py   10 条检查规则
  cli.py      命令行入口
tests/        单元测试
```

## 项目报告

设计动机、问题分析、实现与验证记录见 [docs/REPORT.md](docs/REPORT.md)。

## 更新日志

见 [CHANGELOG.md](CHANGELOG.md)。

## 许可证

[MIT](LICENSE)
