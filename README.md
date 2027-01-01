# ChapterFlow

面向番茄小说多题材（双旗舰精磨：赛博朋克科幻悬疑 + 末世收集开荒种田，覆盖都市脑洞、规则怪谈、强情绪女频与通用快节奏）的一体化商业网文创作与文风蒸馏 Agent Skill。

## 核心能力

- **六种按需路由模式**：规划（`Plan`）、上下文构思（`Conceive`）、出章闭环（`Write-Flow`）、审稿体检（`Review`）、分档精修（`Deslop`）、技法参考（`Craft`）。
- **题材微包与平台双口径**：内置 6 套题材微包，默认番茄快节奏（`1800–2200` 纯正文），支持切换起点/晋江及含标点口径。
- **11 位大神作者风味融合**：内置会说话的肘子、三九音域、卖报小郎君、爱潜水的乌贼、狐尾的笔、杀虫队队员、佛前献花、张小花、三风11、江南、柳岸花又明风味包与轻量化资产索引，支持单挂或多作者按场景切片混搭。
- **实测基准数据与自动化门禁脚本**：内置 56 部样本的统计技法库（`data/metrics_52_novels.json`、`data/author_assets.json`）及字数、去 AI 味、标点、冷却意象、禁用别名校验脚本。
- **Obsidian 自动读写闭环**：创作前自动识别并复用 Vault 与 WebNovel Assistant 中的钩子、伏笔、设定与人物笔记，过门禁后幂等增量回写至 `ChapterFlow自动资产/`（未开启 Obsidian 时无感降级）。

## 目录结构

```text
chapterflow/
├── SKILL.md                 # Skill 入口定义与快速路由
├── authors/                 # 11 位作者风味档案
├── craft/                   # 开篇铺垫、钩子节奏、文风对话参考库
├── data/                    # 实测统计与作者资产索引（运行期缓存已 gitignore）
├── genres/                  # 6 个题材微包
├── scripts/                 # 上下文采集、基准查询、字数/文本门禁、记忆初始化与 Obsidian 回写脚本
├── stages/                  # 构思、规划、执笔、审稿、精修、连载记忆与 Obsidian 协议
└── templates/               # 卷构思、章简报、审稿报告与记忆台账模板
```

## 安装与使用

将本仓库克隆或复制到 Agent 的 skills 目录，例如：

```bash
git clone https://github.com/Nianbo-ever/chapterflow.git ~/.agents/skills/chapterflow
```

在支持 `SKILL.md` 的 Agent 中按需触发即可（例如：“开新书 / 出第 X 章细纲 / 联系上下文构思并写下一章 / 体检草稿节奏 / 按多位作者风味融合创作”）。

### 常用脚本

```bash
# 上下文诊断与 Obsidian 素材采集
python scripts/build_context.py <PROJECT_DIR>

# 跨作者按标签/场景抽取梗与钩子切片
python scripts/query_benchmarks.py --assets --tag 吐槽,反转 --category hook,gag --limit 5

# 章节统一门禁（支持 --author 多作者逗号串联、--include-punctuation、--sync-obsidian）
python scripts/check_chapter.py <PROJECT_DIR>/drafts/<章标识>.md --platform tomato --group 赛博科幻专线

# 幂等回写章节资产至 Obsidian 专属目录 ChapterFlow自动资产/
python scripts/sync_obsidian.py <PROJECT_DIR> drafts/<章标识>.md
```

> 详细规则、路径约定与安全红线见 [SKILL.md](SKILL.md)。

## 运行期说明

- `data/obsidian_vault_cache.json` 为本机自动生成的 Vault 路径缓存，已在 `.gitignore` 中排除。
- 作品文件（`drafts/`、`memory/`、`chapters/`、`outline/` 等）均位于用户作品目录 `<PROJECT_DIR>`，不会混入本 Skill 仓库。
