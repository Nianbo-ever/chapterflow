# Changelog

## [0.2.0-rc1] - 2027-01-01
### Added
- 四层架构：`config/`、`references/`（10 份规范）、`modes/`（6 份模式）、`packs/`（脱敏题材/机制/技法包）、`schemas/`（10 份 JSON Schema）、`scripts/lib/` 模块库与统一 CLI `scripts/chapterflow.py`。
- **安全底座**：严格读错误处理、同目录临时文件+fsync+备份原子写入、多文件预检事务与回滚、符号链接拒绝、`--out` 路径边界校验、Obsidian 读写默认关闭且分权、SHA-256 防伪 Markdown 同步块、系统外置本地缓存、零副作用 `--dry-run`、标准化退出码（`0/1/2/3/4/5/10`）。
- **四类核心质量修复基础设施**：因果图与 15 项逻辑门禁、实体注册表与命名风格治理（漂移/示例污染/候选置信度/同音近形碰撞/新增预算）、显性比喻预算与混合来源域检查、语言完整性检查（标点配对/混用/缺失/重复与残句/缺主宾/指代/说话人候选）。
- **治理与文档**：`DATA.md` 实时复算口径（60 条目 / 179,512,438 汉字 / 71,389 章）、`NOTICE.md`、`SECURITY.md`、`CONTRIBUTING.md`、许可证对比说明、升级与回滚指南、二次蒸馏试点方案（真实语料因缺权利依据已跳过）、Issue/PR 模板、合成示例项目与盲评包。
- **评测套件**：安全单测、120 条路由评测、上下文/Packet 隔离评测、36 黄金任务规范、3×10 长程连载模拟、四类缺陷专项回归与性能测试。

### Changed
- 收窄 `SKILL.md` 触发描述与入口篇幅（优先分流至 `chinese-novelist` / `novel-control-station` / `humanizer-zh`）。
- “近 3 章意象冷却”降级为“高辨识度意象重复风险提示”，不再强迫生造新意象。
- 字数策略调整为初稿允许 `+15%` 缓冲，且字数门禁排在逻辑与语言完整性之后。
- 题材包拆分为 `planning.md / writing.md / review.md`；作者包机制化并脱敏。

### Fixed
- 修复 `safe_read` 静默返回空串、`ch-3` 负号吞噬、`target_chapter<=0` 放行、多处未来事实泄漏、`upsert_section` 可伪造覆盖、`sync_obsidian` 跳过返回 0、`build_context --out` 路径逃逸与临时测试路径泄漏进 Skill 缓存目录等 12 项缺陷。

### Deprecated
- 旧 `stages/`、`genres/`、`authors/`、`craft/` 路径保留为兼容入口一版。
- `data/obsidian_vault_cache.json` 不再读写（旧泄漏缓存文件保留待作者手工清理）。
