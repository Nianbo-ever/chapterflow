# ChapterFlow v0.3.1

**定位**：面向番茄小说等中文商业连载的轻量 AI 创作 Skill。  
**设计哲学**：**少而硬的底线 + 大而活的创作空间**。确定性安全用代码锁死，逻辑与文风判断交给独立新鲜眼。

---

## 3 分钟跑通

1. **开书 / 读前情**：新书先填 [templates/book-card.md](templates/book-card.md)；连载续写用只读脚本安全采集前情（自动拦截阿拉伯数字/中文数字/空格变体/无章号未来真相泄漏）：
   ```bash
   python scripts/collect_context.py <PROJECT_DIR> --chapter 5 --max-chars 3000 --json
   ```
2. **一页场景卡 → 隔离执笔**：填 10–15 行 [templates/scene-card.md](templates/scene-card.md)，按 [modes/write.md](modes/write.md) 只喂「前情摘要 + 单页场景卡 + 可选 1 份 `packs/` 题材卡」（**严禁加载审稿清单与错题本**）。
3. **独立新鲜眼审稿**：换未参与执笔的独立上下文，按 [modes/review.md](modes/review.md) 做五问硬伤核查 + 两道轻量追读判据（情绪翻转/信息释放，只问不计数）。
4. **自产草稿微修与客观体检**：ChapterFlow 自产草稿过审后可按 [modes/polish.md](modes/polish.md) 修残句去水（**纯润色不改剧情一律交接 `humanizer-zh`**）；客观查看字数与段落分布：
   ```bash
   python scripts/count_words.py <PROJECT_DIR>/drafts/ch05.md
   ```

---

## 实测结构指标（v0.3.1）
- **可加载 Skill 文件数**：**24 个**（含 `.gitignore`，零外部依赖）
- **入口 [SKILL.md](SKILL.md)**：**26 行 / 1,129 字符**
- **自带安全与功能测试**：`python tests/test_v03_scripts.py`（**6/6 通过，连续三次 `exit=0`**）

目录概览：`modes/`（4 模式）· `templates/`（3 模板）· `craft/`（3 心法与错题本）· `packs/`（6 份单文件题材卡）· `scripts/`（`count_words.py`、`collect_context.py`）· `tests/`（`test_v03_scripts.py`）。

---

## 安全底线与限制
- 三条不可破安全底线见 [SKILL.md](SKILL.md)（草稿隔离 / 记忆只提草案 / 默认不碰 Obsidian 且永不自动发布）。
- 本仓库当前未签入开源 `LICENSE`，**保留所有权利，不可分发/不可商用**（见 [NOTICE.md](NOTICE.md)）。真实写作质量提升须由作者亲自盲读对比裁定。
