# 更新日志

本项目遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [0.2.0] - 2026-11-30

### 新增

- `--min-level info|warn|error`：只显示不低于指定级别的问题，减少噪音
- `--exclude GLOB`：排除指定文件，可重复传入
- `action.yml`：可以作为 composite Action 直接在 workflow 里引用
- 5 个新测试（总计 21 个）
- 新增 `docs/REPORT.md` 项目报告

## [0.1.0] - 2026-11-30

### 新增

- 首个版本，支持扫描 `.github/workflows` 下的定时任务
- 12 条检查规则：`INVALID_CRON`、`TOO_FREQUENT`、`INVALID_YAML`、`SINGLE_SCHEDULE`、`NO_CONCURRENCY`、`NO_TIMEOUT`、`INACTIVITY_RISK`、`DUPLICATE_CRON`、`ON_THE_HOUR`、`PEAK_HOUR`、`NO_MANUAL_TRIGGER`、`NO_PERMISSIONS`
- `text` 与 `json` 两种输出格式
- `--fail-on error|warn|never` 控制退出码，便于作为 CI 门禁
- 16 个单元测试

### 说明

- `PEAK_HOUR` 的时段来自社区经验，不是 GitHub 官方调度数据
- `INACTIVITY_RISK` 采用启发式判断，存在漏报可能
