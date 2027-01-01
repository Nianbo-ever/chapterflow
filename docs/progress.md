# ChapterFlow v0.2.7 改造进度追踪

- **主目录**：`<SKILL_DIR>`（基于 v0.2.6 `96fc09a` 本地改造，未 commit / 未 push / 未发布）
- **改前完整备份**：`<BACKUP_DIR>/chapterflow-v026-20270101-163045`（344 文件）
- **四大冻结规则校验**：`docs/audits/v025-frozen-rule-hashes.json` → **4/4 MATCH**
- **自动化 `eval` 实测**：**10/10 硬套件 PASS（`EVAL_EXIT=0`）**；`holdout_v025_ood_advisory` 诚实报告 `ADVISORY_THRESHOLD_EXCEEDED (exit=1)`（阈值 `0.50/0.25` 未放宽）

## 逐项验收状态

| 类别 | 验收项 | 状态 | 实测证据 |
|---|---|---|---|
| P0-1 | LICENSE / 不可分发声明 | **PASS** | `NOTICE.md` 明示保留所有权利/不可分发；`docs/license-options.md` 对比三选 |
| P0-2 | 语料权利降级 | **PASS** | `DATA.md` 降级为 `NON_COMMERCIAL_LOCAL_RESEARCH_ONLY`（不可商用），60 条目复算一致 |
| P0-3 | README 同步 | **PASS** | 同步 `v0.2.7`、安装路径、三表流程、诚实 demo 输出说明 |
| P0-4 | permissions 防漂移 | **PASS** | 三处统一（`draft:write` 默认关闭）；`test_51` PASS |
| P1-5 | 安全强化 | **PASS** | `sync` 精确令牌、`REQUIRE_KEY_FILE` 默认开（≥24 字符）、`explicit_denied` 硬拦；`test_46/47/52/53` PASS |
| P1-6 | 三表脚本硬校验 | **PASS** | `check_logic_tables.py`：模板 `exit=1`、缺六项 `exit=1`、三篇 v0.2.7 Pilot 均 `exit=0`；`test_54` PASS |
| P1-7 | 题库重做均衡 | **PASS** | `60` 题三选项、`A=22(36.7%) / B=23(38.3%) / C=15(25.0%)`、`8` 题材、蒙选期望 `33.3%`；`test_55` PASS |
| P2-8 | 三 Pilot 深审 + 召回自测 | **部分 PASS** | P3 `PASS (0/0/1)`、P2 `PASS (0/0/4)`、P1 `REVISE (0/2/4)`；三篇巧合 `0`/自曝 `0`/致命 `0`；P1 尚余 `2` 处严重/物理账错；10 雷盲审召回 **`10/10 = 100%`** |
| P2-9 | 对照样本主动破局 | **PASS** | `contrast-samples.md` 含 `20/80`（`25%`）`[主动破局]` 样本 |
| P2-10 | AI 标注与原创自检 | **PASS** | `modes/write.md`、`modes/review.md`、`templates/independent-review-checklist.md` 均已写入并可检索 |
| P3-11 | 3×10 真连载生成 | **PASS** | `docs/evals/serial-3x10/` 共 `30` 章真原创（`25,796` 纯字）+ 6 账本 + 6 疲劳审计 |
| P3-12 | 反馈闭环与改稿 diff | **PASS（线上数据留空）** | `EXP-01` 已记录；5 条真实 diff（`M-11`–`M-15`）已入 `mistake-log.md`；真实平台数据表留空 |
| P3-13 | 双版本 A/B 盲测包 | **包就绪 / 人工未填（UNVERIFIED）** | `docs/evals/pilot-blind-pack-v027/`（映射封存外部），严禁 AI 代填 |
| P3-14 | 10 人×7 天真实用户验证 | **方案就绪 / 未执行（UNVERIFIED）** | `docs/plans/user-validation-90d.md` 留空，未伪造用户数据 |
| P4-15 | Legacy 桩台账与文档对齐 | **PASS** | `docs/legacy-deprecation.md` 列明保留理由与 `v0.3.0 / 2027-03-01` 删除计划；文档同步一致 |
| P4-16 | OOD 门禁处置 | **PASS（降级 advisory）** | 阈值未放宽；`logic`/`entity` 原始 `FPR=0.75` 如实标为 `advisory` |

## 交付审计文件
- 深度测评报告：`docs/audits/2027-01-v027-deep-evaluation-report.md`
- 下一版修复指令：`docs/audits/2027-01-v028-fix-directive.md`
