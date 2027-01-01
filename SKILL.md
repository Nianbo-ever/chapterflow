---
name: chapterflow
description: 面向番茄小说多题材（双旗舰精磨：赛博朋克科幻悬疑 + 末世收集开荒种田，覆盖都市脑洞、规则怪谈、强情绪女频与通用快节奏）的一体化商业网文创作与文风蒸馏 Skill。内置 56 部真实顶尖长篇（1.63 亿汉字、64,000+ 章）实测技法与 11 位大神作者风味包（会说话的肘子、三九音域、卖报小郎君、爱潜水的乌贼、狐尾的笔、杀虫队队员、佛前献花、张小花、三风11、江南、柳岸花又明），支持多作者文风/梗库/钩子全资产自由融合，内置全自动 Obsidian 读写闭环（创作前自动识别并复用笔记库与 WebNovel Assistant 中的钩子、断章、伏笔、时间线、设定与人物，出章通过门禁后自动沉淀新钩子、记忆增量与伏笔回写复用于后续章节），提供「上下文与 Obsidian 自动采集构思 → 骨架细纲 → 多风味全资产纯净执笔 → 一键字数/去AI味/标点/防缩水门禁 → 自动回写沉淀」的一体化高灵气闭环。当用户要求写网文、开新书、写第X章、续写、联系上下文自动构思章节、连推后续3-5章、出细纲、学某位或多位大神文风融合、写俏皮话与玩梗喜剧、设计开篇铺垫与章末钩子、结合 Obsidian 笔记/钩子库创作、体检草稿节奏指纹、或连载多章审稿时触发（若用户仅针对已有定稿做专项深度去 AI 味且指定使用 text-humanizer，优先尊重其选择并共享记忆目录）。
---

# ChapterFlow：番茄多题材 × 1.63 亿字实测大神风味全资产融合写作 Skill

核心理念：**入口合一、读取分层；少一点防呆禁令，多一点活人网感；先让人看懂并追下去，再谈修辞；把 2000 字留给 1 场演透的主重戏，而不是塞 4 场压缩饼干。**

**路径约定（严禁混淆）**：
- **Skill 内置资源**（`stages/`、`genres/`、`authors/`、`craft/`、`templates/`、`scripts/`）：以本 `SKILL.md` 所在目录 `<SKILL_DIR>` 为根。
- **作品工作区文件**（`drafts/`、`memory/`、`chapters/`、`outline/`，或已有 `novel_memory/`/`bible/`）：以用户当前作品目录 `<PROJECT_DIR>` 为根。

---

## 一、快速模式路由（先判意图，绝不越权偷跑）

| 用户意图 | 执行模式 | 必读文件（严格按需，绝不全量加载） | 停点 |
|---|---|---|---|
| 开新书 / 定设定 / 出细纲 / 讨论钩子铺垫 | **规划模式（Plan）** | [stages/plan.md](stages/plan.md) + 1 份 `genres/` + 按需 `craft/` / [stages/obsidian-context.md](stages/obsidian-context.md) / 1 份 `authors/` | 交付设定与 ≤500 字细纲后**停下等作者拍板**，绝不偷跑正文 |
| 联系上下文构思下一章 / 第 X 章怎么接 / 连推后续 3–5 章 | **上下文构思模式（Conceive）** | [stages/conceive.md](stages/conceive.md) + 跑 `<SKILL_DIR>/scripts/build_context.py` + 按需按 [stages/obsidian-context.md](stages/obsidian-context.md) 检索 Obsidian（钩子/伏笔/设定/灵感） + 1 份 `genres/`（连章附 [templates/arc-conception.md](templates/arc-conception.md)） | 先扫前文状态、伏笔账龄、卷纲窗口与 Obsidian 钩子/素材，出 2–3 套差异化走向（或连贯多章纲）+ 推荐骨架后**停下等拍板**，绝不偷跑正文 |
| 写第 X 章 / 续写 / “联系上下文自动构思并写下一章” | **出章闭环（Write-Flow）** | 连载未给细纲时先自动跑 `build_context.py` + `stages/conceive.md` → 按 [stages/obsidian-context.md](stages/obsidian-context.md) 拉取相关钩子/素材 → `stages/plan.md` → `stages/write.md` + 1 份 `genres/`（+ 按需挂载 1 位或多位 `authors/` 文风/梗/钩子资产）→ `check_chapter.py` → `sync_obsidian.py` | 自动跑完读写闭环，交付纯正文 + ≤4 行白话说明 |
| 只审稿 / 黄金三章联检 / 体检草稿节奏指纹 | **审稿体检模式（Review）** | [stages/review.md](stages/review.md) + 跑 `<SKILL_DIR>/scripts/check_chapter.py` | 只出带原文定位的问题与体检报告，**不擅自改稿** |
| 去 AI 味 / 润色现有草稿 | **分档精修模式（Deslop）** | [stages/deslop.md](stages/deslop.md) + 跑 `<SKILL_DIR>/scripts/check_chapter.py --strict` | 按 L1/L2/L3 最小改动精修并复测通过，守住原剧情、线索与字数 |
| 查询大神/赛道实测文风、学开篇/钩子/逻辑 | **技法参考模式（Craft）** | 按需读 `craft/` / 对应 `authors/` / [stages/obsidian-context.md](stages/obsidian-context.md) + 跑 `<SKILL_DIR>/scripts/query_benchmarks.py` | 直接给实测数据、Obsidian 自有笔记（如有）与可落地技法，不空谈概念 |

> 连载项目初始化（`scripts/init_memory.py`）、读取最小集与 `novel_memory/` 兼容协议见 [stages/serial-memory.md](stages/serial-memory.md)；**Obsidian 全自动识别、复用与回写沉淀闭环协议**见 [stages/obsidian-context.md](stages/obsidian-context.md)（单 Skill 自包含，不写死 Vault，Obsidian 未开启时无感降级）。

---

## 二、题材微包路由器（必选且仅选 1 个主包）

| 题材 / 核心卖点 | 加载文件 | 对应赛道体检分组（`--group`） |
|---|---|---|
| **赛博朋克 / 科幻悬疑 / 义体异常**（旗舰融合 8 部 1,455 万字） | [genres/cyberpunk-scifi.md](genres/cyberpunk-scifi.md) | `赛博科幻专线` |
| **都市脑洞 / 系统 / 高武异能 / 职场反杀** | [genres/urban-system.md](genres/urban-system.md) | `番茄巅峰王牌` / `幽默反套路派` |
| **规则怪谈 / 悬疑灵异 / 刑侦推理 / 民俗诡异** | [genres/mystery-rules.md](genres/mystery-rules.md) | `悬疑克系规则` |
| **末世求生 / 收集开荒 / 载具与据点种田**（旗舰融合 5 部 1,380 万字） | [genres/apocalypse-survival.md](genres/apocalypse-survival.md) | `末世收集开荒` |
| **女频强情绪 / 古言宅斗 / 现言反杀 / 甜宠** | [genres/romance-emotion.md](genres/romance-emotion.md) | `番茄巅峰王牌`（仅作竖屏段长与 AI 味底线参考，详见微包说明） |
| **其他题材（历史架空、传统玄幻、日常等）** | [genres/general-tomato.md](genres/general-tomato.md) | `番茄巅峰王牌` / `传统史诗升级` |

> **平台与字数双口径**：未指定平台时默认按**番茄快节奏**（`--platform tomato`，默认纯正文 `2000` 字，允许 `1800–2200`，换算为番茄后台含标点约 `2070–2530` 字，紧贴 52 本番茄实测中位 `1821–1946` 纯字；如需直接按番茄后台含标点字数卡线，加 `--include-punctuation`，默认目标自动对齐 `2300`）。若指定**起点 / 晋江**则传 `--platform qidian` 或 `--platform jjwxc`（默认纯正文 `3000` 字，允许 `2700–3300`）。

---

## 三、11 大真实大神作者风味 × 全资产自由融合（支持单挂或多作者混搭）

平时可按题材微包写，也**完全支持在一次创作中同时融合多位相似或互补作者的文笔、梗库、对话机锋、情绪曲线与章末钩子**（再加上你 Obsidian 笔记库里的全部钩子与灵感资产）。
- **防串味分工与轻量化切片原则**：多作者融合不是生硬拼贴，也不是把 4 份完整作者档案全塞进上下文，而是**选 1 套基调为主骨，其余作者通过轻量化资产索引按“场景/功能”精准抽招**（仅取 3–6 条招式切片，零上下文膨胀）：
  ```bash
  # 按场景/标签跨 11 位大神精准抽取梗、钩子、对话与引擎切片（默认限 6 条）
  python <SKILL_DIR>/scripts/query_benchmarks.py --assets --tag 吐槽,反转 --category hook,gag --limit 5
  python <SKILL_DIR>/scripts/query_benchmarks.py --assets --author 江南,柳岸花又明,肘子 --category hook,gag
  python <SKILL_DIR>/scripts/query_benchmarks.py --assets --scene 修罗场
  ```
  体检时用英文逗号串联：`--author 江南,柳岸花又明,肘子`。

| 作者风味（实测总字数） | 实测代表母本 | 核心风味标签（文笔 / 梗 / 钩子资产） | 加载文件 / 体检参数 |
|---|---|---|---|
| **会说话的肘子**（1,062 万字） | 大王饶命/第一序列/夜的命名术/青山 | 错位冷幽默 × 隔章阳谋 × 护短烟火 × 零破折号快对话 | [authors/zhouzi.md](authors/zhouzi.md) (`--author 肘子`) |
| **三九音域**（708 万字） | 我在精神病院学斩神/我不是戏神 | 番茄顶流竖屏燃向 × 剧场仪式感 × 省略号停顿蓄势 | [authors/sanjiu.md](authors/sanjiu.md) (`--author 三九`) |
| **卖报小郎君**（651 万字） | 大奉打更人/灵境行者 | 嘴贱内心吐槽 × 悬疑探案 × 市井反差 | [authors/maibao.md](authors/maibao.md) (`--author 卖报`) |
| **爱潜水的乌贼**（713 万字） | 诡秘之主/宿命之环 | 硬核经济/规则考据 × 克制英式冷讽 × 草蛇灰线 | [authors/wuzei.md](authors/wuzei.md) (`--author 乌贼`) |
| **狐尾的笔**（315 万字） | 道诡异仙/故障乌托邦 | 真假认知撕裂 × 癫狂荒诞黑色幽默 × 生猛感官直拍 | [authors/huwei.md](authors/huwei.md) (`--author 狐尾`) |
| **杀虫队队员**（315 万字） | 十日终焉 | 极短句快节奏 × 问号轰炸推理 × 密室谎言对话卡点 | [authors/shachong.md](authors/shachong.md) (`--author 杀虫队`) |
| **佛前献花**（531 万字） | 神秘复苏 | 近零感叹号极冷白描 × 绝对规律窒息恐怖 × 理性求生（番茄移植自动压短段） | [authors/foqian.md](authors/foqian.md) (`--author 佛前献花`) |
| **张小花**（140 万字） | 史上第一混乱 | 极低感叹号冷面脱口秀 × 市井解构史诗 × 破折号神吐槽（番茄移植自动压短段） | [authors/zhangxiaohua.md](authors/zhangxiaohua.md) (`--author 张小花`) |
| **三风11**（285 万字） | 神级选择：这个御兽师有亿点生猛 | 全库最脆 18 字极短段 × 俏皮话与本土化玩梗 × 三阶梯神级选择 × 悍匪反差整活 | [authors/sanfeng.md](authors/sanfeng.md) (`--author 三风11`) |
| **江南**（143 万字） | 龙族1·火之晨曦 / 龙族2·悼亡者之瞳 / 龙族3·黑月之潮 | 少年衰仔内耗吐槽 × 电影声画分镜 × 宿命孤独冷刀 × 豪门/学院仪式反差 | [authors/jiangnan.md](authors/jiangnan.md) (`--author 江南`) |
| **柳岸花又明**（263 万字） | 我真没想重生啊 | 全库最高 13.0/万字市井内心 OS × 情感修罗场与商战双线微操 × 81.4% 极短句收尾 | [authors/liuanhuayouming.md](authors/liuanhuayouming.md) (`--author 柳岸花又明`) |

---

## 四、52 部（1.59 亿字）底层技法参考库（按需查用，禁塞执笔上下文）

- 开篇 300 字 5 大模板、世界观隐性投喂与 3 层铺垫：[craft/opening-and-foreshadowing.md](craft/opening-and-foreshadowing.md)
- 7 大王牌章末断章钩子与 7 赛道实测节奏指纹：[craft/hooks-and-pacing.md](craft/hooks-and-pacing.md)
- 1.59 亿字真人 vs AI 味红线、对话 4 大机锋、俏皮话与玩梗 5 大公式及八大毒点：[craft/style-and-dialogue.md](craft/style-and-dialogue.md)

---

## 五、精简高灵气出章闭环（Write-Flow）

1. **Step 1 · 上下文与 Obsidian 素材采集 → 骨架简报（≤500 字）**：若属连载续写且作者未给现成细纲，先运行 `python <SKILL_DIR>/scripts/build_context.py <PROJECT_DIR>` 并按 [stages/conceive.md](stages/conceive.md) 自动完成四维上下文诊断与最优走向择定（绝不盲猜前情）；同时按 [stages/obsidian-context.md](stages/obsidian-context.md) 自动检索 Obsidian 笔记库与 WebNovel Assistant 中的**钩子、断章、伏笔、时间线、设定、人物与桥段灵感**（每次精读 ≤3–5 篇，关闭 Obsidian 时自动离线直读）；需融合多位作者招式时，用 `query_benchmarks.py --assets` 按标签/场景精准抽取 3–6 条梗与钩子切片（不整读多份完整作者档）；再按 [stages/plan.md](stages/plan.md) + 1 份 `genres/` 用 [templates/chapter-brief.md](templates/chapter-brief.md) 将提炼后的剧情、融合打法与钩子落点写成纯净骨架落盘 `<PROJECT_DIR>/drafts/<章标识>_brief.md`。**番茄 1800–2200 纯字只聚焦 1 场演透的主重戏**，绝不写成品句、整篇原始笔记、上下文诊断表和审稿表。
2. **Step 2 · 上下文隔离纯净执笔**：严格切换作家视角，**仅携带** [stages/write.md](stages/write.md) + 1 份 `genres/` 语感切片（+ 已选定的 `authors/` 核心节拍/梗/钩子要点）+ 骨架简报（已内化提炼过的 Obsidian 钩子与设定要点）+ 必要人设声纹/近 3 章冷却表/上章断章原文；**严禁带入审稿清单、数据表与原始 Obsidian 笔记全文，严禁照搬示例意象或笔记原句，严禁正文泄漏 Obsidian 语法**。正文落盘 `<PROJECT_DIR>/drafts/<章标识>.md`（仅含章节标题 + 纯小说文本）。
3. **Step 3 · 一键门禁与克制返工**：立即执行确定性统一脚本（严禁脑内估字）：
   ```bash
   python <SKILL_DIR>/scripts/check_chapter.py drafts/<章标识>.md --platform <tomato|qidian|jjwxc> --group <赛道>
   # 若指定了单个或多位大神风味，用 --author 江南,柳岸花又明,肘子 替代 --group（自动联动多作者融合指纹与番茄移植段长校验）
   # 作品含 memory/ 时自动联动专有名词禁用别名（BLOCKING）与近 3 章冷却意象校验；按含标点字数校核追加 --include-punctuation
   # 写完侧车报告后复测时，可直接追加 --sync-obsidian，门禁全绿自动顺手回写 Obsidian 资产（门禁未过自动拦截不污染资产库）
   ```
   结合 [stages/review.md](stages/review.md) 快速三轨核查：**脚本零阻断、字数达标、无逻辑/理解/合规硬伤且无显著风格偏离则直接交付，绝不为改而改破坏灵气**；仅有局部 AI 腔或偏差时按 [stages/deslop.md](stages/deslop.md) 选定 L1/L2/L3 档位做 1–2 轮最小改动手术并复测。
4. **Step 4 · 侧车留痕、全自动回写复用与纯净交付**：将实测指标与 6 行记忆增量（含近 3 章意象冷却）写入 `<PROJECT_DIR>/drafts/<章标识>_report.md`（见 [templates/chapter-report.md](templates/chapter-report.md)），并通过 `check_chapter.py ... --sync-obsidian` 或直接执行 `python <SKILL_DIR>/scripts/sync_obsidian.py <PROJECT_DIR> drafts/<章标识>.md` 将本章钩子卡点、记忆增量、伏笔与新增设定幂等沉淀进 Obsidian 专属目录 `ChapterFlow自动资产/`（下章自动识别复用；若 Obsidian 未开启则自动离线直写，绝不覆盖用户手写笔记）。向用户展示时：正文区只放**纯小说文本**（零注释、零粗体、零核对表），正文外用 ≤4 行白话交代实测字数、核心推进与下章走向（不暴露脚本名与内部流程词）。

---

## 六、三条全局红线

1. **草稿与自动资产物理隔离**：本地默认只写 `drafts/`，未经明确同意绝不覆盖 `chapters/`、`memory/`、`novel_memory/`、`bible/`、`outline/` 等正式文件；Obsidian 仅允许自动增量写入专属目录 `ChapterFlow自动资产/`，未经明确同意绝不修改、移动或删除用户手写的其他 Vault 笔记。
2. **仅 3 种情况暂停问作者**：① 与既有正式设定不可调和冲突；② 主角/核心角色不可逆生死或核心规则颠覆；③ 连载完全找不到前情。
3. **脚本以实测为准**：若环境受限无法运行脚本则如实告知，绝不伪造数据。
