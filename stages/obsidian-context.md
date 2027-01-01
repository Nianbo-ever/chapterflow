# Obsidian 笔记库全自动读写复用协议（钩子 / 设定 / 人物 / 桥段 / 伏笔）

> 适用：在规划（Plan）、上下文构思（Conceive）、出章闭环（Write-Flow）、审稿核对（Review）与技法参考（Craft）中，**仅需使用 `chapterflow` 这一个 Skill**，即可写前自动识别复用作者 Obsidian 笔记库（含 WebNovel Assistant 伏笔/时间线/Lore 与**钩子/断章/设定/人物/灵感**），写后自动回写沉淀至专属目录 `ChapterFlow自动资产/`（用户手写笔记严格只读），**无需额外切换其他 Skill，关闭 Obsidian 桌面端亦完全可用**。
> **核心纪律**：**单 Skill 自包含、手写笔记只读、自动资产区增量回写、提炼进骨架、执笔纯净隔离、优雅降级不卡死。**

---

## 1. 一体化离线/在线自动接入（不写死 Vault）

创作启动前（Plan / Conceive / Write-Flow Step 1），`chapterflow` 按以下优先级自动轻量化读取 Obsidian 内容：

### 通道 A：`build_context.py` & `sync_obsidian.py` 全自动联动（**关闭 Obsidian 桌面端也完全可用**）
运行 `python <SKILL_DIR>/scripts/build_context.py <作品根目录>` 或 `sync_obsidian.py` 时，脚本会按 5 级链自动定位本地 Vault，**无需打开 Obsidian 桌面软件**：
1. 显式传入的 `--obsidian-vault "<Vault路径>"` 或环境变量 `CHAPTERFLOW_OBSIDIAN_VAULT`；
2. 作品目录或上级目录自带 `.obsidian/`；
3. 若 Obsidian 正在运行，通过全局 `obsidian vault info=path` 命中当前焦点 Vault；
4. **离线直读** Obsidian 配置文件 `obsidian.json`（Windows `%APPDATA%\obsidian\obsidian.json`），关闭 Obsidian 时照常精准定位；
5. **离线缓存兜底** `<SKILL_DIR>/data/obsidian_vault_cache.json`（自动记录最近一次命中的 Vault）。

命中后直接对本地 Markdown 笔记与 WebNovel Assistant `data.json` 进行离线读写闭环（读取「8.1 钩子与开篇/断章」「8.2 设定/人物/桥段」「8.3 伏笔预警与时间线」，出章后自动回写 `ChapterFlow自动资产/`），等下次打开 Obsidian 即可直接看到沉淀好的全部笔记（如某次不需要，加 `--no-obsidian` 关闭）。

### 通道 B：Obsidian CLI 定向深查（需精准搜某篇笔记/双链/Base 时）
1. **语法铁律**（内置自包含，无需另查文档）：
   - `obsidian` CLI 出错也可能返回退出码 `0`，务必核对输出文本；若沙箱阻断本地 socket，按需在沙箱外重试。
   - 指定库名时 `vault="<库名>"` **必须放第 1 个参数位**；`--json` / `format=json` 等输出参数放命令末尾。
   - `file=<笔记名>` 按双链解析（不含路径），`path=<目录/笔记.md>` 按精确路径解析。
2. 常用只读命令：
   ```bash
   # 1) 摸清标签体系（#钩子 / #断章 / #伏笔 / #设定 / #人物 / #灵感 等）
   obsidian tags sort=count counts

   # 2) 动态检索（每次 2–3 组高相关查询，严禁全库扫读）
   obsidian search query="钩子" limit=10
   obsidian search query="断章" limit=10
   obsidian search query="<书名或当前出场角色/核心设定词>" limit=10

   # 3) 仅精读最高相关的 1–3 篇笔记（总精读控制在 3–5 篇以内）
   obsidian read file="<笔记名>"
   obsidian read path="<目录/笔记.md>"

   # 4) 顺着双链查关联设定/伏笔，或查询 .base 视图
   obsidian backlinks file="<笔记名>"
   obsidian base:query file="<Base名.base>" format=json
   ```
   - 遇到 `.canvas`（JSON Canvas 剧情/人物关系图）时，直接只读解析其 JSON `nodes` / `edges` 提取与当前章节窗口相关的节点与连线。

### 通道 C：无感降级（严禁卡死创作）
若 Obsidian 未运行、CLI 未启用且无本地 Vault 路径：
- 若用户**未点名**必须引用某篇 Obsidian 笔记，直接无感回退至 `chapterflow` 内置 `craft/`（如 7 大王牌断章）与 `memory/` 正常创作，仅在交付外简短提示一句（或静默跳过），**绝不捏造 Obsidian 笔记内容**。
- 若用户**明确要求**参考 Obsidian 中的某份钩子/设定/大纲笔记而当前无法连接，先清晰告知无法连通 Obsidian（如未打开桌面端或未启用 CLI），请用户开启或提供笔记路径/原文。

---

## 2. 四大类创作素材动态检索策略

不写死目录名或标签名，先看 `obsidian tags` 或按以下四类关键词动态命中：

| 素材类型 | 推荐检索关键词 / 标签方向 | 提炼重点（带进骨架什么） |
|---|---|---|
| **① 钩子与开篇 / 断章库（重点）** | `钩子`、`断章`、`卡点`、`悬念`、`开篇`、`黄金三章`、`反转`、`爽点`、`hook` | 提炼**结构公式、信息差机制、情绪翻折节奏与卡点形态**；与 `craft/hooks-and-pacing.md` 7 大王牌断章及近 3 章断章记录交叉避重，优先用作者自己的钩子武器库 |
| **② 设定 / 世界观 / 人物卡** | 书名、当前场景角色名、专有名词、`设定`、`世界观`、`人物`、`声纹`、`规则` | 提炼**硬规则边界、专有名词唯一叫法、角色当下私心/口癖/禁语**，作为事实锁 |
| **③ 桥段 / 灵感 / 金句 / 技法** | 题材词、冲突类型、`桥段`、`灵感`、`金句`、`吐槽`、`节奏`、`技法`、`写作` | 提炼**可化用于本场主重戏的拉扯套路、反差笑点或段评引爆点** |
| **④ 大纲 / 伏笔 / Canvas / Bases** | `大纲`、`卷纲`、`细纲`、`伏笔`、`.canvas`、`.base` | 仅提取当前章节窗口的节点、待回收伏笔、关系连线（Canvas 节点/边）或筛选视图条目（Bases） |

---

## 3. 各阶段联动与上下文隔离铁律

1. **Plan / Conceive（规划与构思阶段）**：
   - 自动或按需执行轻量化检索，把命中的 **Obsidian 钩子机制、伏笔/大纲节点、设定约束或桥段灵感** 融入方案对比与单章/连章骨架。
   - 在给作者拍板的方案说明中，可简短标明借用了哪条 Obsidian 钩子或灵感思路（方便作者确认取舍）。
   - 写入 `drafts/<章标识>_brief.md` 时，**必须将 Obsidian 笔记内容转译压缩为 ≤150 字的自然剧情语言**（骨架总字数仍严守 ≤500 字红线），绝不整篇粘贴原始笔记。
2. **Write-Flow Step 2（纯净执笔阶段）**：
   - 写手只读已经消化进 `chapter-brief.md` 的钩子落点、人物声纹与剧情事实，**绝不把原始 Obsidian 笔记全文、标签列表或检索日志带入执笔窗口**。
   - **只学骨头不抄原句**：参考 Obsidian 钩子库/桥段库时，必须按本书当下人物、世界观与前情完全重写为新鲜现场动作与对话，**严禁直接照搬笔记里的示范原句、案例人名或固定意象**。
   - **严禁 Obsidian 语法泄漏进正文**：`[[双链]]`、`![[嵌入]]`、`> [!callout]`、`%%隐藏注释%%`、`==高亮==`、YAML frontmatter 与 `#标签` 一律不得出现在 `drafts/<章标识>.md` 正文中（`lint_prose.py` 已将其列为硬阻断项）。
3. **Review / Craft（审稿与技法查询阶段）**：
   - 核对事实一致性或讨论钩子/技法时，优先把 Obsidian 中作者自有笔记与内置 1.59 亿字基线并列参考。
   - **冲突仲裁**：若 Obsidian 设定笔记与作品正式定稿（`memory/setting.md`、`chapters/`）存在不可调和的硬设定冲突，按全局红线第 2 条暂停向作者确认以哪份为准，严禁擅自拍板覆盖。

---

## 4. 全自动回写复用闭环与安全边界（Write-Flow Step 4 自动执行）

每章通过质检门禁并写入 `drafts/<章标识>_report.md` 后，自动运行一次回写脚本，将本章高价值资产幂等沉淀进 Obsidian 专属目录，供下一章 `build_context.py` 自动识别并复用：

```bash
# 方式一（推荐一键串联）：门禁全部通过后自动沉淀回写，门禁未过自动拦截不污染资产库
python <SKILL_DIR>/scripts/check_chapter.py drafts/<章标识>.md --group <赛道> --sync-obsidian
# 方式二（独立执行回写）
python <SKILL_DIR>/scripts/sync_obsidian.py <作品根目录> drafts/<章标识>.md
```

自动沉淀三类复用笔记（均位于 `<Vault>/ChapterFlow自动资产/`，按 `书名:章号` 幂等更新，重复执行不重复追加）：
1. **`ChapterFlow自动资产/钩子与断章库.md`**（`#钩子` `#断章`）：记录本章末段实录、断章形态与下章承接卡点，供后续跨章/跨书钩子复用与防重样轮换。
2. **`ChapterFlow自动资产/<书名>/连载记忆与伏笔.md`**（`#连载记忆` `#伏笔` `#大纲`）：同步 6 行记忆增量（核心事件、角色状态、伏笔变动、近 3 章意象冷却、下章承接点）。
3. **`ChapterFlow自动资产/<书名>/设定与人物增量.md`**（`#设定` `#人物`）：本章出现新增具名元素或人物筹码变动时自动登记。

**安全保护红线**：
- **只碰专属自动沉淀区**：严禁未经用户明确同意修改、移动或删除 `ChapterFlow自动资产/` 之外的任何用户手写 Obsidian 笔记，也不直接改写运行中插件的 `data.json`。
- **尊重隐藏注释**：读取笔记时自动剥离 `%%...%%` 隐藏注释（含脚本自身的 `%% cf-sync:... %%` 幂等标记），绝不泄漏进正文。

---

## 5. WebNovel Assistant 插件文本逻辑集成（已适配 v4.3.5+）

若目标 Vault 安装并启用了 **WebNovel Assistant**（`web-novel-assistant`）插件，`chapterflow` 会自动只读吸收其**文本内容逻辑**部分（忽略热力图、OBS 推流、界面皮肤等非文本 UI 功能）：

1. **伏笔预警与时间线节点（`build_context.py` 自动读取）**：只读解析 `.obsidian/plugins/web-novel-assistant/data.json` 中的 `foreshadowing`（支持 `planned / pending / partially_recovered` 状态与 `chapter / chapter-range / timeline-node / timeline-range` 四类回收窗口，输出**已逾期 / 正处回收窗口 / 临近回收**排序预警）与 `timeline` 节点，合并进上下文采集包 `8.3` 小节。
2. **Lore 设定目录加权**：自动读取 `loreFolderName` / `seriesLoreFolderName`（默认 `设定` / `系列`），在本地检索时优先提升对应角色与世界观设定笔记的匹配权重。
3. **中文标点混用与引号/括号配对校验（`lint_prose.py`）**：移植其纯文本规则，自动检测汉字间误用的半角标点（`, . ? ! : ; ( )`，跳过 URL/邮箱/代码/小数/时间）与未闭合的中文引号/括号（`“”`、`‘’`、`（）`、`【】`、`《》`），以 `REVIEW_REQUIRED` 提示修正。
