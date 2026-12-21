# TeSpec 基准

主实验以 CN 原规约为参照，将同一程序变体的 CN 与 QCP 版本配对。额外的 401 条 QCP 规约只用于检查工具改动是否引起回归。两套数据各自统计，入口见 [index.json](index.json)。

| 数据集 | 实验单位 | 用途 |
| --- | --- | --- |
| [CN–QCP 主实验](cn-qcp/README.md) | 45 个程序组，289 个函数配对，1,561 个配对输入 | 比较 CN 与 QCP 的主程序验证，以及 Fulminate 与 TeSpec 的逐输入测试 |
| [QCP 401 回归](regression/qcp-401/README.md) | 固定 401 个源码、函数与规约组合 | 自动构造初态，检查判定和执行轨迹的变化 |

## 从哪个表开始

- [程序组](cn-qcp/groups.csv)列出两端主变体、原始计划和各组结果入口。全称验证按主程序统计，每组每个验证器只计一次。
- [函数配对](cn-qcp/pairs.csv)列出两端函数名、源文件、变体 ID 和规约审查范围。默认比较筛选 `scope=source_reviewed`，共 259 对。
- [配对输入](cn-qcp/cases.csv)用 `pair_id` 关联函数，用 `case_id` 区分组内输入。表中 `expected_*` 是预期判定。1,505 行属于默认比较范围，其余 56 行保留限制说明。
- [历史结果与成本](results/group-result-cost-index.md)按程序组归档。对比实际测量时核对源码、输入、工具版本和策略，单列未运行、未决与缺失的结果。

在仓库根目录运行以下命令，可以校验清单或查阅一个程序组。

```sh
python3 tools/benchmark/catalog.py
python3 tools/benchmark/catalog.py --group read
```

## 数据与证据

[programs/](programs/index.json) 保存各组的 `manifest.json`、`evaluation-plan.json` 和变体源码。每份计划明确配对两个变体及其函数，列出相同输入对应的 CN 调用代码和 QCP 绑定。原始 76 个 CN 文件保存在 [arxiv/fulminate-cn](../arxiv/fulminate-cn/README.md)。修改计划后运行 `python3 tools/benchmark/catalog.py --write`，只更新总索引与三张配对表。普通校验不会写入文件。

[评测协议](protocol.json)规定主程序验证、变体测试、故障预期和结果复用条件。[存储规范](../docs/benchmark-storage-policy.md)和[逐组评测说明](../docs/benchmark-and-evaluation-template.md)解释成本和证据如何归档。自动测试与后续交互证明分列，不能跨路线合并为一次自动成功。

## 其他实验与历史归档

| 目录 | 内容 |
| --- | --- |
| [paper-cn-qcp/](paper-cn-qcp/README.md) | 历史论文配对批次，包括扩展 80 项 |
| [comparison/](comparison/) | 探索性比较与证明 |
| [executor_e2e/](executor_e2e/README.md) | 执行器端到端回归 |
| [experiments/](experiments/README.md) | 代码与规约双向生成实验 |
| [arxiv/benchmark-support/](../arxiv/benchmark-support/README.md) | 旧迁移记录、输入和证明源文件 |

这些目录沿用原路径，避免破坏历史证据引用。旧归档存在未通过校验的记录，详见[归档边界](results/README.md#历史归档校验)。当前主实验从 45 份活动计划构建。
