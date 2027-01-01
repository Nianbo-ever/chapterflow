# 模式：技法与数据参考（Craft）

> 预算：≤ 3,000 中文字符。只读取目标参考文件与机制切片，不动作品文件。

## 按需入口
- 机制包（抽象机制/适用边界/反模式，已脱敏）：`packs/mechanisms/`
- 通用技法：`packs/craft/`
- 数据基准与复算口径：[DATA.md](../DATA.md) 及 `scripts/query_benchmarks.py --stats`
- 机制切片查询：`python <SKILL_DIR>/scripts/query_benchmarks.py --assets --tag <标签> --limit 5 --json`

所有统计指纹仅作节奏参考，**不得凌驾于逻辑、命名治理与语言完整性之上**。
