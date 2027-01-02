# 蒸馏管线与成卡门槛（Distill Pipeline）

- **服务商业指标**：**点开率 × 完读率 × 追读率**
- **核心目标**：把书籍样本变成可检索、可验证、能在写作决策点自动取用的模式卡、分布指纹与锚段，而不是一堆读后感。
- **版权铁律**：**只蒸馏作者自有文本与对标书的抽象机制**，严禁向模式卡或锚段库写入任何第三方小说原文、桥段或专名。

## 三类产物分目录存放（位于 `<PROJECT_DIR>/distill/`）
1. **A. 作者文风（`distill/author/`）**：
   - `style-fingerprint.json`：由 `scripts/style_fingerprint.py extract` 生成的分位数分布区间（句长/段长/对话占比）与句法节奏指标；
   - `anchors.json` / `style-card.md`：作者自有满意锚段库，每段按功能打标（`opening` / `game` / `payoff` / `breath` / `cliffhanger`）；
   - 人物语言指纹（对接 `characters.md`）。
2. **B. 对标机制（`distill/patterns/`）**：
   - 单机制模式卡 JSON（字段：`trigger_condition` → `action_sequence` → `emotion_effect` → `frequency` → `evidence_chapters` → `confidence` → `positioning` → `status`），只存抽象结构。
3. **C. 题材平台规律（`distill/platform/`）**：
   - `rhythm-band.json`：由 `scripts/distill_aggregate.py` 聚合出的节奏参数参考带（参考带，非机械配额），配合 `packs/platform-*.md` 使用。

---

## 模式卡成卡硬门槛（由 `scripts/distill_aggregate.py validate-card` 强校验）
1. **跨样本复现**：同一机制须在 **≥3 章** 或 **≥2 本书** 重复出现，单章偶发现象不得成卡；
2. **可执行结构动作**：`action_sequence` 必须含 ≥2 步具体可执行的动作序列，**严禁只有抽象形容词的空卡**（如“节奏紧凑、张力十足、情绪到位”）；
3. **清晰元标注**：必须标注有效 `confidence`（`high` / `medium` / `low`）与合法 `positioning`（`入局` / `推进` / `兑现` / `喘息` / `反转` / `高潮`）；
4. **留出验证淘汰**：经 `scripts/distill_validate.py` 留出验证后，命中率不优于随机基线的模式卡自动降级为 `status: "observe"`，移出检索池。

---

## 端到端命令流
```bash
# 1. 生成章级抽取骨架（再由模型按 EXTRACT_PROTOCOL.md 填完语义字段）
python scripts/distill_extract.py skeleton <chapters_dir_or_file> --book-id book01 --out drafts/raw_extract.jsonl
# 2. 强校验抽取记录字段与枚举
python scripts/distill_extract.py validate drafts/raw_extract.jsonl
# 3. 跨章聚合（>=10 章），生成模式卡草案与节奏参数带
python scripts/distill_aggregate.py aggregate drafts/raw_extract.jsonl --out-dir <PROJECT_DIR>/distill
# 4. 校验单张模式卡是否过成卡门槛
python scripts/distill_aggregate.py validate-card <PROJECT_DIR>/distill/patterns/P-01.json
# 5. BM25 检索模式卡/锚段（按定位/功能过滤）
python scripts/pattern_index.py search <PROJECT_DIR>/distill/patterns --query "兑现 反杀" --positioning 兑现
# 6. 留出验证：计算命中率 vs 随机基线，不达标自动降级为 observe
python scripts/distill_validate.py <PROJECT_DIR>/distill/patterns drafts/holdout.jsonl --demote
```
