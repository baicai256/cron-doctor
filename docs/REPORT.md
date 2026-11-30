# cron-doctor 项目报告

| 项目 | 内容 |
|---|---|
| 名称 | cron-doctor |
| 版本 | 0.2.0 |
| 类型 | 命令行工具 / CI 检查器 |
| 语言 | Python 3.9+（运行时仅依赖 PyYAML） |
| 仓库 | https://github.com/baicai256/cron-doctor |
| 许可证 | MIT |
| 状态 | 可用，持续维护 |

---

## 摘要

GitHub Actions 的 `schedule` 触发存在多种**不会报错、只会静默失效**的行为：非法表达式被丢弃、间隔小于 5 分钟不被调度、高峰期延迟数十分钟、仓库 60 天无活动后自动停用。

`cron-doctor` 把这些行为固化为 12 条静态检查，在提交代码前以一条命令给出结论，并可作为 CI 门禁阻断问题合入。本报告记录项目的动机、设计、实现与验证过程。

---

## 1. 背景

### 1.1 触发场景

自动化任务的典型诉求是「每天固定时间执行一次」，例如数据同步、报告生成、签到类脚本。GitHub Actions 因其免费、零服务器而成为常见选择，配置形式如下：

```yaml
on:
  schedule:
    - cron: "0 21 * * *"
```

配置本身只有一行，但实际运行中出现了大量难以排查的现象。

### 1.2 真实观测

项目开发期间，在一个新建仓库中设置了 `0 1 * * *`（UTC 01:00）的定时任务，实际触发时间为 **01:51:50 UTC**，延迟 51 分钟。同一仓库中 5 分钟粒度的探针任务，在 18 分钟内连续错过 4 个周期。

这类现象不产生任何告警，日志里也看不到「被延迟」的记录，只能靠反复观察时间戳发现。

---

## 2. 问题分析

梳理后，`schedule` 的失效模式可归为五类：

| 编号 | 现象 | 机制 | 是否报错 |
|---|---|---|---|
| P1 | 任务从不触发 | cron 段数或取值非法，GitHub 静默忽略该条配置 | 否 |
| P2 | 任务从不触发 | 间隔小于 5 分钟，超出调度下限 | 否 |
| P3 | 延迟 10~60 分钟 | 调度器排队，高峰期尤甚 | 否 |
| P4 | 运行一段时间后彻底停止 | 仓库连续 60 天无活动，定时任务被自动停用 | 否 |
| P5 | 数据重复写入 | 定时与手动触发并发执行，缺少互斥 | 否 |

此外还有若干工程隐患：缺少超时导致卡死持续消耗私有仓库额度；未声明 `permissions` 导致令牌权限过宽；缺少 `workflow_dispatch` 导致出问题无法立即补跑。

**共同点是全部静默**。这决定了工具形态：必须是可在本地或 CI 中提前运行的静态检查，而不是运行期监控。

---

## 3. 目标与非目标

### 3.1 目标

- 一条命令扫描仓库内全部 workflow，定位与定时任务相关的问题
- 问题分级，区分「必须修」与「建议优化」，避免噪音淹没关键项
- 零配置可用，默认扫描 `.github/workflows`
- 可作为 CI 门禁，以退出码控制是否阻断
- 提供机器可读输出（JSON），便于二次集成

### 3.2 非目标

- 不执行 workflow，不做运行期监控或告警
- 不替代 GitHub 官方文档，不覆盖 `schedule` 之外的事件类型
- 不自动修改文件（`--fix` 未纳入本版本）

---

## 4. 设计

### 4.1 总体结构

```
workflow 文件
   │
   ├─ YAML 解析 ──→ 取 on.schedule[*].cron
   │                    │
   │                    ├─ cron 解析与范围校验 ──→ 频率 / 时段判断
   │                    │
   │                    └─ jobs / permissions / 触发方式 ──→ 工程卫生检查
   │
   └─ 原始文本 ──→ 仓库活动启发式判断
                        │
                        ▼
                   Issue 列表 → 文本 / JSON 输出 → 退出码
```

设计上刻意保持「解析与规则分离」：`cron.py` 只负责表达式，`checks.py` 只负责规则，`cli.py` 只负责输入输出。新增规则不需要改动解析层。

### 4.2 检查项与分级

| 级别 | 代码 | 对应问题 |
|---|---|---|
| error | `INVALID_YAML` | P1 前置：文件无法解析 |
| error | `INVALID_CRON` | P1 |
| error | `TOO_FREQUENT` | P2 |
| warn | `SINGLE_SCHEDULE` | P3：缺少备份时间点 |
| warn | `NO_CONCURRENCY` | P5 |
| warn | `NO_TIMEOUT` | 额度风险 |
| warn | `INACTIVITY_RISK` | P4 |
| warn | `DUPLICATE_CRON` | 配置冗余 |
| info | `ON_THE_HOUR` | P3 加重因素 |
| info | `PEAK_HOUR` | P3 加重因素 |
| info | `NO_MANUAL_TRIGGER` | 无法补跑 |
| info | `NO_PERMISSIONS` | 权限过宽 |

分级原则：**会导致任务不执行的归 error，会导致结果不可靠的归 warn，属于优化的归 info**。

### 4.3 关键技术点

**cron 解析。** GitHub 只支持 5 段 POSIX cron，且不支持 `L`、`W`、`?` 等扩展。解析器只实现 `*`、数字、区间、步长、列表五种片段，并对每段做取值范围校验（分 0-59、时 0-23、日 1-31、月 1-12、周 0-6）。

**间隔推导。** 判断频率是否低于 5 分钟，只需处理 `*/n` 形式；固定分钟加 `*` 小时可推导为 60 分钟；其余形式不猜测，返回未知。宁可不报，也不误报。

**YAML 陷阱。** YAML 1.1 会把裸写的 `on` 解析为布尔 `True`，导致 `doc["on"]` 取不到值。实现中对 `on` 键做了双重查找。

**活动启发式。** P4 无法从配置静态判定，退而判断「该 workflow 是否会产生仓库活动」（是否包含 `git push` 或 `gh secret set`）。这是近似判断，已在文档中明确标注。

---

## 5. 实现

### 5.1 模块划分

| 文件 | 职责 | 行数（约） |
|---|---|---|
| `cron_doctor/cron.py` | cron 解析、范围校验、间隔推导 | 100 |
| `cron_doctor/checks.py` | 12 条规则、Issue 数据结构 | 250 |
| `cron_doctor/cli.py` | 参数、文件收集、输出、退出码 | 120 |
| `tests/` | 21 个单元测试 | 200 |

### 5.2 命令行接口

```bash
cron-doctor [paths...] [--format text|json] [--min-level info|warn|error]
                      [--exclude GLOB] [--fail-on error|warn|never]
```

### 5.3 分发方式

- PyPI 式安装：`pip install git+https://github.com/baicai256/cron-doctor.git`
- 源码直用：`python -m cron_doctor`
- CI 引用：composite Action，`uses: baicai256/cron-doctor@main`

---

## 6. 验证

### 6.1 单元测试

共 21 个测试，覆盖三类：

| 类别 | 内容 |
|---|---|
| 解析正确性 | 合法表达式、段数错误、越界、非法字符、区间越界 |
| 规则触发 | 12 条规则各自的命中场景，以及一个"健康 workflow"零告警用例 |
| CLI 行为 | 级别过滤、文件收集、排除规则 |

零告警用例用于防止规则过度敏感：一个同时具备双定时点、并发保护、超时、最小权限、心跳提交的 workflow 必须不产生任何提示。

### 6.2 持续集成

CI 在 Python 3.11 / 3.12 / 3.13 三个版本上运行测试，并包含两个额外的自检：

1. 用工具检查自己的 workflow（dogfooding）
2. 以 `uses: ./` 方式调用自己的 composite Action

四个 job 全部通过。

### 6.3 真实仓库实测

对含双定时点、并发保护、凭证回写的工作流运行，输出为：

```
检查 1 个文件：0 错误 / 0 警告 / 2 提示
```

对仅配置单个整点定时的工作流运行，命中：

```
▲ [SINGLE_SCHEDULE] 只有一个定时点
· [ON_THE_HOUR] `0 21 * * *` 落在整点
```

结论：规则在真实配置上既未漏报关键项，也未对已处理好的工程实践误报。

---

## 7. 局限与风险

| 局限 | 说明 | 缓解 |
|---|---|---|
| 静态检查 | 无法验证接口可用性、脚本逻辑正确性 | 定位为配置层体检，不越界 |
| `PEAK_HOUR` 为经验值 | GitHub 未公开调度负载数据 | 降级为 info，标注"启发式" |
| `INACTIVITY_RISK` 可能漏报 | 活动也可能来自其他 workflow 或 PR | 文档明示，规则保守 |
| cron 支持子集 | 不实现 `L`、`W`、`?` | 这些写法 GitHub 本就不支持 |
| 不解析时区注释 | `cron` 无时区字段 | 文档说明按 UTC 理解 |

---

## 8. 后续规划

| 优先级 | 事项 | 说明 |
|---|---|---|
| 高 | SARIF 输出 | 在 GitHub Security 面板直接标注问题位置 |
| 中 | `--fix` | 自动将整点 cron 调整为错峰分钟 |
| 中 | PyPI 发布 | 降低安装门槛 |
| 低 | 规则可配置 | 支持项目级忽略清单 |

---

## 9. 结论

`schedule` 的静默失效是这个工具存在的唯一理由。12 条规则全部来自实际遇到的问题，而非推测的边界情况；每条规则都配有"为什么需要它"的解释，而不是简单报错。

工具本身保持小体积：约 470 行实现代码、21 个测试、零第三方运行时依赖（除 YAML 解析）。这使其足以长期维护，而不至于变成又一个需要投入精力维护的基础设施。

---

## 附录：检查项完整清单

| 代码 | 级别 | 触发条件 | 建议 |
|---|---|---|---|
| `INVALID_YAML` | error | 文件无法被 YAML 解析 | 修复语法 |
| `INVALID_WORKFLOW` | error | 顶层不是映射 | 检查文件结构 |
| `INVALID_CRON` | error | 段数或取值非法 | 修正表达式 |
| `TOO_FREQUENT` | error | 间隔 < 5 分钟 | 放宽到 5 分钟以上 |
| `SINGLE_SCHEDULE` | warn | 仅一个定时点 | 增加备份时间点，任务做幂等 |
| `NO_CONCURRENCY` | warn | job 与 workflow 均无 concurrency | 增加 concurrency group |
| `NO_TIMEOUT` | warn | job 无 timeout-minutes | 设 5~10 分钟 |
| `INACTIVITY_RISK` | warn | 无 `git push` / `gh secret set` | 增加月度心跳提交 |
| `DUPLICATE_CRON` | warn | 存在完全重复的 cron | 删除重复项 |
| `ON_THE_HOUR` | info | 分钟段为 `0` | 改为 7 / 17 / 23 等 |
| `PEAK_HOUR` | info | 命中 UTC 0-2 或 13-18 点 | 挪到 UTC 20-23 点 |
| `NO_MANUAL_TRIGGER` | info | 无 `workflow_dispatch` | 增加手动触发入口 |
| `NO_PERMISSIONS` | info | 未声明 `permissions` | 声明最小权限 |
