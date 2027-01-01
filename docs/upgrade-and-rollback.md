# 升级与回滚指南（Upgrade & Rollback）

## 从 v0.1 升级到 v0.2
1. 先确认完整备份存在：`<BACKUP_DIR>/chapterflow-20270101-103238`（47 业务文件 / SHA-256 0 失配）。
2. 新入口位于 `SKILL.md` 与 `scripts/chapterflow.py`；旧脚本（`check_chapter.py`、`count_words.py`、`lint_prose.py`、`build_context.py`、`promote_chapter.py`、`sync_obsidian.py`、`init_memory.py`、`query_benchmarks.py`）均保留兼容参数。
3. **行为变更提醒**：
   - Obsidian 读写现默认关闭，需显式传 `--obsidian-vault` 与 `--allow-obsidian-read` / `--allow-obsidian-write`；
   - `promote_chapter.py` 现默认拒权，需显式传 `--allow-promote`；
   - `build_context.py --out` 拒绝写出 `<PROJECT_DIR>` 之外；
   - 可安全手工删除遗留的 `data/obsidian_vault_cache.json`（v0.2 已改用系统缓存目录）。

## 一键回滚至 v0.1
```powershell
# 1. 先保留当前 v0.2 工作副本以防丢改动
Rename-Item '<SKILL_DIR>' '<BACKUP_DIR>/chapterflow-v02-rolledback'
# 2. 从验证备份恢复 v0.1
Copy-Item '<BACKUP_DIR>/chapterflow-20270101-103238' '<SKILL_DIR>' -Recurse
```
> 注意：回滚前请确认目标目录不包含你想保留的新增作品文件（正常情况下作品文件均位于外部 `<PROJECT_DIR>`，不在 Skill 目录内）。
