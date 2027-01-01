# Writer Packet 同源隔离协议

Writer Packet 由单一规范 JSON 源（符合 `schemas/writer-packet.schema.json`）确定性渲染为 JSON 与 Markdown 两份（`scripts/lib/writer_packet.py`）。

## 必含字段
1. 章节功能、平台、目标字数、计数口径、初稿 `+15%` 缓冲上限；
2. 场景合同：目标、阻力、选择、代价、状态变化、章末钩子；
3. 因果边（`because / enables / prevents / reveals / misleads / pays_off / creates_debt`）；
4. 人物欲望、误判、知识边界（`does_not_know`）与声纹；
5. 时间、地点、资源、道具、伤势、承诺硬状态；
6. 已登记实体白名单；
7. 本章允许新增实体预算；
8. 比喻预算与禁用来源域；
9. 语言完整性硬要求；
10. 来源引用、章节范围与内容 hash；
11. 写入权限列表。

## 严禁混入（构建期硬拒）
- 未选方案（`unselected_plans` / `alternative_plans`）
- 审稿清单与历史告警（`review_checklist` / `audit_findings`）
- 原始 Obsidian 笔记全文（`raw_obsidian_notes` / `[[双链]]` / `%%注释%%`）
- 未来事实（`chapter_range` 超出当前章）
- 示例原句与招牌台词（`example_quotes`）

## 隔离等级诚实声明
- **真隔离**：宿主支持独立子 Agent 时，执笔 Agent 只接收 `writer-packet.md` 与 `modes/write.md`。
- **软隔离**：单上下文宿主中，必须显式声明为“软隔离”，不得宣称已实现物理真隔离。
