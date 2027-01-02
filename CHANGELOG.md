# Changelog

## [0.3.0] - 2027-01-02 — 极简高上限重构版

### 核心理念转向
从 `v0.2.x` 的“重型合规门禁引擎（530+ 文件 / 56 脚本 / 11 Schema / 三表硬校验）”彻底转向**“少而硬的底线 + 大而活的创作空间”**，释放模型叙事、人物与文风上限。

### 主要变更
- **减负归档**：将 `v0.2.8` 全部历史冗余目录（旧桩 `authors/genres/craft/stages`、重型 `schemas/config/references/logic-drills/docs/tests/scripts` 共 531 个文件）完整移出可加载 Skill 包并归档于本地外部目录（零删除，随时可回滚）。可加载 Skill 精简至 **23 个核心文件**，`SKILL.md` 压缩至 `< 1,000` 字。
- **取消写前重型三表与机械配额**：合并为 10–15 行《单页场景卡》（`templates/scene-card.md`）；解除固定四段情绪曲线、每章“揭 1 留 2”、比喻≤2、实体≤2、强行凑字等硬性枷锁，回归创作心法（`craft/logic-principles.md`、`craft/prose-taste.md`）。
- **四模式精简**：收敛为 `conceive / write / review / polish`；`write` 全面转为“导演讲戏”模式且与审稿清单物理隔离；`review` 坚持未参与执笔的新鲜眼五问审稿 + 克制原则（只抓真硬伤，不吹毛求疵）。
- **脚本极简化**：仅保留两个零外部依赖的高频实用脚本——`scripts/count_words.py`（客观字数/段落体检）与 `scripts/collect_context.py`（安全只读前情采集 + 路径防穿越 + 未来章节过滤），配套 `tests/test_v03_scripts.py`。
- **安全底线收敛**：保留 3 条人话硬边界（草稿隔离、记忆提案、外部默认关闭）。

## [0.2.0 – 0.2.8] - 2027-01-01（历史归档）
- 历史完整备份与归档位于本地外部目录 `skills-backups/`（`chapterflow-v028-20270102-0945` 与 `chapterflow-v028-archive-20270102`）。
