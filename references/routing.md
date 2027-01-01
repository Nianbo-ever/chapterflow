# 触发与路由规范（Routing）

## 1. 触发边界（收窄）
**应当触发 ChapterFlow**：
- 明确点名 `ChapterFlow`；
- 明确要求**番茄小说商业连载节奏**、番茄后台字数口径或番茄题材微包；
- 明确要求运行章节门禁（因果图、实体注册表、比喻预算、语言完整性、`check_chapter`）；
- 明确要求结合授权的 **Obsidian 钩子库 / WebNovel Assistant** 做规划或回写。

**优先交由其他专业 Skill（不抢触发）**：
- 普通中文小说从零创作（非番茄需求）→ `chinese-novelist`
- 复杂多线 Canon 治理、跨卷仲裁 → `novel-control-station`
- 只润色且明确不改剧情、结构、章末 → `humanizer-zh`

**不触发**：
- 泛泛提到“小说”“续写”“润色”“玩梗”“模仿某作者文风”；
- 非小说任务（代码、翻译、报告、攻略等）。

## 2. 结构化任务解析 Schema
每次请求必须解析为以下 JSON（由 `scripts/chapterflow.py route "<query>" --json` 确定性生成）。
Router 输出的权限字段名为 `suggested_permissions`，附带 `authorization_status: "NOT_GRANTED_ADVISORY_ONLY"`——**仅作建议，不代表已授权**。
```json
{
  "deliverable": "idea|outline|chapter|review|rewrite|reference",
  "source": "none|chat|project|obsidian|mixed",
  "plot_authority": "ask|recommend|auto",
  "write_authority": "none|draft|project|obsidian",
  "chapter_range": [12, 12],
  "genre_pack": "cyberpunk-scifi",
  "secondary_pack": "mystery-rules",
  "mechanism_packs": [],
  "deslop_level": "L1|L2|L3|null"
}
```

## 3. 否定与复合意图优先级
0. 否定约束先行：`不要回写 Obsidian` / `不要定稿` / `不写入` → 对应 `suggested_permissions` 禁止包含写权限；`先别写正文，给我三个方向` → `conceive`；`只润色不改剧情` → 交接 `humanizer-zh`；
1. 含 `只审/体检/门禁/审计/校对` → `review`
2. 含 `去AI味/deslop/精修/L1/L2/L3` → `deslop`
3. 含 `联系上下文/构思下一章/连推N章` → `conceive`
4. 含 `开新书/定设定/细纲/因果图/实体预算` → `plan`
5. 含 `实测基准/技法参考/机制包` → `craft`
6. 含 `写第X章/出章/续写第X章` → `write`
