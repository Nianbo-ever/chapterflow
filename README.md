# ChapterFlow v0.3（极简高上限版）

**定位**：面向番茄小说等中文商业连载的轻量 AI 创作 Skill。  
**设计哲学**：**少而硬的底线 + 大而活的创作空间**。砍掉 80% 的微操配额、重型 Schema 与高误报正则拦截器，只保留真正拉开作品差距的 4 件事：**安全读前情 → 一页场景卡 → 隔离放开写 → 独立新鲜眼审稿**。

---

## 3 分钟跑通

### 1. 准备一页场景卡
复制 [templates/scene-card.md](templates/scene-card.md)，用 10–15 行定死本章的 4 件事：
- 本章目标与阻力
- 关键信息差（谁知道什么）
- 本章会用到的物理与资源硬约束
- 结尾状态变化

### 2. 安全采集前情（可选，用于连载续写）
```bash
python scripts/collect_context.py <PROJECT_DIR> --chapter 5 --max-chars 3000 --json
```
自动只读前情、过滤第 5 章及之后的未来章节，防路径穿越且不碰 Obsidian。

### 3. 隔离执笔 → 独立审稿 → 客观字数体检
1. **执笔**：按 [modes/write.md](modes/write.md)，只喂「前情摘要 + 单页场景卡 + 可选 1 份 `packs/` 题材卡」，不塞审稿清单与错题本，放开写活人物与现场。
2. **审稿**：按 [modes/review.md](modes/review.md)，换未参与写作的独立 Agent（或新上下文），对照正文 + 场景卡 + [craft/mistake-log.md](craft/mistake-log.md) 做五问硬伤体检。
3. **精修与字数体检**：按 [modes/polish.md](modes/polish.md) 补病句、去 AI 味；用客观工具看字数与段落分布：
   ```bash
   python scripts/count_words.py <PROJECT_DIR>/drafts/ch05.md
   ```

---

## 目录结构（极简 ~23 个核心文件）

- [SKILL.md](SKILL.md)：极薄路由入口（≤1200 字）
- `modes/`：`conceive.md`、`write.md`、`review.md`、`polish.md`
- `templates/`：`book-card.md`、`scene-card.md`、`memory-delta.md`
- `craft/`：`logic-principles.md`、`prose-taste.md`、`mistake-log.md`
- `packs/`：6 份单文件题材风味卡（都市异能、末世生存、规则怪谈、赛博科幻、历史权谋、番茄通用）
- `scripts/`：`count_words.py`、`collect_context.py`
- `tests/`：`test_v03_scripts.py`

---

## 安全底线与当前限制

- **3 条底线**：① 新稿只写 `drafts/`，不覆盖正式稿与 Canon；② 记忆只提草案，不自动落库；③ 默认不碰 Obsidian，永不自动发布。
- **诚实限制**：本仓库当前未签入开源 `LICENSE`，**保留所有权利，不可分发/不可商用**（详见 [NOTICE.md](NOTICE.md)）。真实写作质量提升需由作者亲自盲读对比验证，不以脚本通过率冒充文学质量。
- **旧版归档**：`v0.2.8` 及之前全部历史资产已完整归档于 Skill 目录之外的本地备份区，随时可回滚，未删除任何原文件。
