# 轻量化连载记忆与目录协议（Serial Memory）

> 目标：用最简单的 3 个 Markdown 文件撑起几十章长篇连载，不引入重型数据库，同时彻底解决“写到后面失忆、专有名词漂移、意象自我复读或上下文爆炸”的问题。

## 1. 推荐项目目录结构（优先兼容已有项目与 `novel_memory/`）

如果作者已有自己的小说目录（如 `bible/`、`chapters/`、`outline/`、`state/`，或 `text-humanizer` 使用的 `novel_memory/01..05` 体系），**优先尊重并直接读取作者原有结构，严禁另起炉灶制造两套打架的记忆文件**。

如果是从零开新书且作者需要本地建档，一键执行脚手架脚本即可安全初始化标准四目录（已存在的文件绝不覆盖）：
```bash
python <SKILL_DIR>/scripts/init_memory.py <作品根目录> --title "<书名>" --genre <题材微包>
```

初始化后的极简结构（对应模板见 `templates/memory-*.md`）：
```text
<作品目录>/
├── memory/                  # 只需维护 3 个轻文件，保证长篇不失忆、不漂移、不复读
│   ├── setting.md           # 世界观硬规则、平台/题材定位、专有名词唯一锁定表、角色阶层声纹与禁语卡
│   ├── ledger.md            # 人物实时状态（伤势/装备/资产/立场）+ 伏笔台账 + 近3章意象冷却表
│   └── summaries.md         # 上章断章原文锚点 + 逐章 2–3 句极简事件摘要
├── outline/                 # 卷纲或分阶段大纲（选填）
├── chapters/                # 作者确认后的正式定稿（未经明确同意绝不覆盖）
└── drafts/                  # 所有新建草稿、骨架简报与侧车报告默认落盘处
```

## 2. 写新章 / 自动构思时的“最小读取集”（优先用脚本一键采集，严禁整本全读）

动笔写第 N 章或联系上下文构思后续章节前，优先运行一键上下文采集脚本（自动兼容 `memory/`、`novel_memory/`、`bible/`、分章文件以及单文件全本合集 `正文.md`/`全本.txt` 冷启动扫描，自动屏蔽未来章节防剧透，计算未回收伏笔账龄、近 3 章断章形态并截取上章末段锚点）：
```bash
python <SKILL_DIR>/scripts/build_context.py <作品根目录>
# 指定构思目标章或连续多章：
python <SKILL_DIR>/scripts/build_context.py <作品根目录> --chapter 12 --count 3
# 默认已自动探测 Obsidian Vault（离线/在线皆可，并自动与本地 memory/ 去重）；如需指定其他 Vault 或追加关键词：
python <SKILL_DIR>/scripts/build_context.py <作品根目录> --obsidian-vault "<Obsidian库路径>" --obsidian-query "钩子,断章,<关键词>"
```

脚本按轻量化原则仅提取以下最小读取集，控制上下文轻盈干净：
1. `memory/setting.md`（或已有项目的核心设定、专有名词锁定表与出场人物声纹卡）；
2. `memory/ledger.md`（角色实时状态、带账龄预警的未回收伏笔，以及**近 3 章意象冷却表**）；
3. `memory/summaries.md` 中**最近 3–5 章摘要** + **第 N-1 章末尾 220–380 字断章原文锚点**（优先直接取正文文件，若上章未转正还会附带 `drafts/*_report.md` 的 6 行增量；无 `summaries.md` 时自动回退为近 3 章首尾快照）；
4. 如已有 `outline/` 卷纲，仅按章号窗口截取第 N 章及邻近节点段落，不整读几十万字全卷纲。

## 3. 写完一章后的“6 行记忆增量”与草稿转正

1. **只提建议，不擅改正式记忆**：每章写完后，将精炼的 6 行记忆增量写入 `drafts/<章标识>_report.md`（使用 [templates/chapter-report.md](../templates/chapter-report.md)）：
   - 本章核心事件（2 句）
   - 角色状态/装备/资产/认知变化
   - 新增具名元素与专有名词唯一叫法
   - 伏笔新增、推进或回收
   - 本章高频意象/情绪短语（写入近 3 章冷却表）
   - 下章第 1 句承接点（姿态/光线/危机）
2. **草稿转正（Promote，一键脚本同步）**：只有当作者明确说“这章定稿/入库/更新设定”时，才执行转正脚本将 `drafts/<章标识>.md` 安全复制入 `chapters/`，并自动截取末段原文锚点与读取 `drafts/<章标识>_report.md` 的 6 行增量同步更新 `memory/summaries.md` 与 `memory/ledger.md` 的近 3 章冷却表（默认绝不覆盖已有定稿）：
   ```bash
   # 先预演确认变更
   python <SKILL_DIR>/scripts/promote_chapter.py <作品根目录> drafts/<章标识>.md --dry-run
   # 正式入库同步（若作者手动修改了定稿，传 --learn-from drafts/<原草稿>.md 或直接转正 chapters/<章标识>.md，会自动提炼个人文风偏好写入 memory/setting.md 第 5 节）
   python <SKILL_DIR>/scripts/promote_chapter.py <作品根目录> drafts/<章标识>.md
   ```
