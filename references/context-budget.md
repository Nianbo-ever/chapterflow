# 上下文预算与计量（Context Budget）

每个模式有明确中文字符预算上限（见 `config/defaults.json`），运行期由 `build_context.py` 与 `writer_packet.py` 计量并在 `telemetry.rendered_chars` 中汇报：

| 模式 / 阶段 | 上限（中文字符） | 超限策略 |
|---|---|---|
| `craft` | ≤ 3,000 | 仅加载目标机制卡片，不加载全量数据表 |
| `plan` | ≤ 8,000 | 仅加载 `modes/plan.md` + 目标题材 `planning.md` + Book Contract 摘要 |
| `conceive` | ≤ 14,000 | 仅加载 `context_builder` 采集窗口（近 5 章摘要 + 上章锚点 + 到期伏笔） |
| `write` 规划段 | ≤ 14,000 | 规划结束后剥离诊断与未选方案 |
| `write` 执笔段 | ≤ 6,500 | 仅携带 `writer-packet`（MD）+ `modes/write.md` + 目标题材 `writing.md`（超限直接硬拒） |
| `review` | ≤ 10,000 | 每次审稿轨道只接收正文 + 该轨道所需单一权威数据（不混杂规划草稿） |
| `deslop` L1 | 原稿 + ≤ 3,000 规则 | 最小规则集，避免多套冲突禁令 |

## 计量字段
`build_context.py` 必须报告：`scanned_files`、`bytes_read`、`elapsed_ms`、`redacted_future_lines`、`rendered_chars`、`budget_exceeded`。
