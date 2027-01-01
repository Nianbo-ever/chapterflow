# ChapterFlow v0.2 架构与技术决策日志

| ID | 日期 | 决策 | 原因与替代方案 | 状态 |
|---|---|---|---|---|
| D-001 | 2027-01-01 | 选定 `<SKILL_DIR>` 为主目录 | 按评分规则命中 150 分（47 业务文件、最新修改 2027-01-01、全部脚本/目录/模板齐全）；`<SECONDARY_CANDIDATE>/chapterflow-director` 仅 63 分，记录不改 | 已执行 |
| D-002 | 2027-01-01 | 备份放置于 `<BACKUP_DIR>/chapterflow-20270101-103238` | 与 `skills/` 目录同级但位于可加载目录之外，避免备份里的 `SKILL.md` 被 Agent 误加载 | 已执行 |
| D-003 | 2027-01-01 | 保留 `data/metrics_52_novels.json`（含用户原有未提交修改）与旧 `data/obsidian_vault_cache.json` 不删除 | 遵守“不删除/不覆盖已有本地修改”红线；v0.2 改用本机系统缓存目录 `%LOCALAPPDATA%/ChapterFlow/cache`（Linux/macOS `~/.cache/chapterflow`），不再读写 Skill 目录内缓存 | 已执行 |
| D-004 | 2027-01-01 | 纯 Python 3.10 标准库实现，零强制第三方依赖 | 环境无须联网安装，降低供应链与权限风险；自定义轻量 JSON Schema 校验器覆盖本仓库使用的 Draft 2020-12 关键字，测试用 `unittest` | 已采纳 |
| D-005 | 2027-01-01 | 保留 `stages/`、`genres/`、`authors/`、`craft/`、`scripts/*.py` 兼容入口一版 | 支持平滑迁移，不一次性破坏已有调用方；新主结构落在 `modes/`、`packs/`、`references/`、`schemas/`、`scripts/chapterflow.py` + `scripts/lib/` | 已采纳 |
| D-006 | 2027-01-01 | 统一数据口径为脚本实时复算值（60 条目 / 179,512,438 汉字 / 71,389 章），不再沿用 52/56 部冲突文案 | 文件实际含 60 条条目（含龙族 1/2/3 分卷及 4 本未分组书目）；逐章原始数组缺失，故无法复算跨书“章节合并中位数”，在 `DATA.md` 中如实标记为“不可复算，未填报” | 已采纳 |
| D-007 | 2027-01-01 | 跳过真实语料定向二次蒸馏，产出方案文档与合成样本 | 本地 Skill 目录内无原始语料且来源/权利依据不详；按规则不得访问私人稿件或下载外部文本 | 已采纳 |
| D-008 | 2027-01-01 | 不创建 `LICENSE`，仅生成 `docs/license-options.md` 与 `NOTICE.md` | 许可证未由作者最终拍板，按规则保留选项说明 | 已采纳 |
| D-009 | 2027-01-01 | Obsidian 读取与回写默认全部关闭，拆分独立 scope 与 CLI 显式授权开关 | 旧版默认探测并写回缓存、跳过失败返回 0；v0.2 显式 `--obsidian-vault` 无效时硬失败（exit 2/3），未授权时硬拒绝（exit 4） | 已采纳 |
| D-010 | 2027-01-01 | Markdown 同步块采用 SHA-256 内容校验摘要（`sha256=<prefix>`）防伪造/防误覆盖 | 旧版仅靠固定字符串 `%% cf-sync:start/end %%` 匹配；若块内正文与记录摘要不符或缺少合法签名，视为用户手写编辑，拒绝覆盖并返回非零/冲突状态 | 已采纳 |
| D-011 | 2027-01-01 | 现有 `authors/*.md` 原文件保留但标注 `legacy/deprecated` 并由 `packs/mechanisms/` 替代，脱敏具体台词/人名/桥段 | 既不破坏备份外既有资产与作者参考，又防止机制包与公开版示例污染与版权风险 | 已采纳 |
| D-012 | 2027-01-01 | 每次涉及 `<SKILL_DIR>` 的检查点快照写入 `<BACKUP_DIR>/checkpoints\` | 不污染 Skill 仓库与 git working tree，保留每个里程碑的哈希清单与可回滚记录 | 已采纳 |
