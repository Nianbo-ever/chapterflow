# 章节状态机与 Run Manifest（State Machine）

## 1. 生命周期状态

主线状态：
```text
idea -> outlined -> brief_ready -> drafting -> draft_ready
     -> in_review -> revision_needed -> approved -> promoted -> published
```
旁支状态：`rejected`、`superseded`、`archived`。

关键规则：
- `draft_ready` 绝不能跳过 `in_review` 与 `approved` 直接进入 `promoted`；
- `revision_needed` 允许退回 `brief_ready`、`drafting`、`draft_ready` 或重新 `in_review`；
- `published` 仅允许人工外发后手工记录（自动化绝不触发 `external:publish`）；
- `archived` 为终态，不可再迁出。

合法性校验与持久化由 `scripts/chapterflow.py state <current> <target>` 执行（非法迁移返回 `exit=2`）。审批与迁移可持久化至 `<PROJECT_DIR>/drafts/.state/chXX_state.json`，记录 `state`、`approvals[]`、`packet_hash` 与 `draft_hash`；`promote` 与 `sync` 默认校验 `approved` 状态及 `draft_hash` 未变更。

## 1.5 批准锁防自签机制（v0.2.7）
- `CHAPTERFLOW_REQUIRE_KEY_FILE` **默认开启**（`"1"`，仅显式 `"0"` 可在隔离测试中退出）：签发或核验 `approved`/`promoted`/`published` 状态必须通过位于 `<PROJECT_DIR>` 与 `<SKILL_DIR>` 之外的 `CHAPTERFLOW_APPROVAL_KEY_FILE`（密钥长度 **`>= 24` 字符**、去重字符 `>= 6`、禁弱口令，POSIX 下禁组/他人可读），拒绝内联 `approval_key` 与环境变量裸密钥。
- 因此执笔/审稿 Agent 无法凭仓库或项目目录内自造密钥“自签批准”，必须由外部宿主隔离注入密钥文件并绑定 `review_evidence` 文件 SHA-256。

## 2. Run Manifest 规范
每次 CLI 运行自动持久化脱敏 Run Manifest JSON（符合 `schemas/run-manifest.schema.json`）至本机系统缓存目录（如 `%LOCALAPPDATA%/ChapterFlow/cache/manifests/`，不写回 `<SKILL_DIR>`；`--dry-run` 不落盘），记录：
- `run_id`、`mode`、`chapter_range`、`permissions`
- `state_before` / `state_after`
- `context_files`（仅存哈希引用 `ref:...`、字符数、内容摘要哈希，**不记录真实路径、书名、正文或私人笔记**）
- `steps`（步骤名、状态、耗时 ms）
- `outputs`、`warnings`、`errors`、`started_at`、`finished_at`、`status`

失败时必须记录实际失败步骤与恢复路径，严禁假装成功。
