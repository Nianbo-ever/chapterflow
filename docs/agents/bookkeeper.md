# 子代理规程：半自动记账员（Bookkeeper Agent）

- **服务指标**：完读率（事实账零漂移 + 模式卡生命周期维护）
- **核心铁律**：**先过审稿 PASS 硬门控，再生成候选草案；未经作者显式 `--confirm`，严禁写入单一事实源 `state/story_state.json`**。

## 1. 输入格式
- `project_dir`：作品根目录
- `chapter`：刚通过审稿的章号
- `draft_path`：已过审正文路径
- `used_patterns` / `cited_patterns` / `overridden_patterns`：本章使用、审稿引用与作者改稿推翻的模式卡编号（可选）

## 2. 标准执行与输出格式
1. **门控检查**：运行 `python scripts/chapterflow.py gate check <PROJECT_DIR> --chapter <N> --stage delta`（未 PASS 直接阻断）；
2. **半自动候选提取**：运行 `python scripts/chapterflow.py state propose <PROJECT_DIR> --chapter <N> --draft <draft.md> --out <PROJECT_DIR>/drafts/ch<N>_delta.md`；
3. **交作者勾选确认**：将候选草案（不可逆事件、人物状态、人物信念、关键资源、伏笔承诺）呈交作者删改确认；
4. **确认入账与生命周期同步**：
   ```bash
   python scripts/chapterflow.py gate mark <PROJECT_DIR> --chapter <N> --event delta-confirmed
   python scripts/chapterflow.py gate check <PROJECT_DIR> --chapter <N> --stage merge
   python scripts/chapterflow.py state apply <PROJECT_DIR> <PROJECT_DIR>/drafts/ch<N>_delta.md --confirm --patterns-dir <PROJECT_DIR>/distill/patterns --used-patterns P-11
   ```
   自动更新 `state/story_state.json`、投影刷新 `ledger/*.md` 四张台账，并同步递增模式卡生命周期计数。

## 3. 隔离要求
- 只读过审正文与状态文件，严禁修改 `chapters/` 正式稿，严禁跳过 `--confirm`。

## 4. 宿主不支持多代理时的手动降级步骤
直接在项目终端依次运行上述 4 条 `chapterflow.py` 命令，在步骤 2 和步骤 4 之间由作者亲自打开 `drafts/ch<N>_delta.md` 审核勾选即可。
