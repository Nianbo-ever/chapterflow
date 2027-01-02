---
name: chapterflow
description: 专用于番茄小说商业连载节奏、明确点名 ChapterFlow、番茄题材风味卡或“极简场景卡→隔离执笔→新鲜眼审稿”流程的中文网文 Skill。普通小说从零创作优先 chinese-novelist；复杂多线 Canon 优先 novel-control-station；只润色不改剧情一律交接 humanizer-zh。不因泛泛提到小说、续写或润色触发。
---

# ChapterFlow v0.3.1

**少而硬的底线，大而活的创作空间。** 确定性安全用代码锁死，逻辑与文风判断交给独立新鲜眼。

## 4 模式（按需只读对应手册）
- **构思**：开书建 [book-card.md](templates/book-card.md)，单章给 2–3 套走向等作者拍板 → [modes/conceive.md](modes/conceive.md)
- **执笔**：只喂「前情摘要 + 单页场景卡 + 可选 1 份题材卡」，**绝不塞审稿清单与错题本** → [modes/write.md](modes/write.md)
- **审稿**：必须换未参与执笔的独立上下文，用五问 + 两道轻判据抓真硬伤 → [modes/review.md](modes/review.md)
- **精修**：**仅修 ChapterFlow 自产草稿的病句漏字与去水**；用户“只润色不改剧情”一律交接 `humanizer-zh` → [modes/polish.md](modes/polish.md)

## 3 条不可破的安全底线
1. 新稿只写 `<PROJECT_DIR>/drafts/`，绝不覆盖正式稿与已确认 Canon。
2. 记忆更新只提草案（[templates/memory-delta.md](templates/memory-delta.md)），作者确认后才入档。
3. 默认不读不写 Obsidian，永不自动发布或上传。

## 资产与脚本
- 模板：`templates/book-card.md` · `scene-card.md` · `memory-delta.md`
- 心法：`craft/logic-principles.md` · `prose-taste.md` · `mistake-log.md`（仅审稿可读）
- 题材卡：`packs/`（按需只读 1 份）
- 脚本：`scripts/count_words.py`（客观字数）· `scripts/collect_context.py`（安全只读前情，拦截未来泄漏）
