# 更新日志

本项目遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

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
