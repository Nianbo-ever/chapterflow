# `data/` 目录说明

- `metrics_52_novels.json`：历史汇总统计口径（60 条目 / 179,512,438 汉字 / 71,389 章；无原始正文与逐章数组，详见 `../DATA.md`）。
- `mechanism_assets.json`：脱敏抽象机制切片（默认资产源）。
- **已移出包内**：旧版 `author_assets.json` 已归档至作者本地备份目录（`legacy-v01-examples-20270101/author_assets.json`），不再随可加载 Skill 包分发。
- **本地忽略文件**：`obsidian_vault_cache.json`（如本地磁盘尚存旧文件）已被 `.gitignore` 忽略，`v0.2+` 停用且不会出现在 git 快照中。
