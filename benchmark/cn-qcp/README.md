# CN–QCP 配对主实验

[基准首页](../README.md) · [程序组](groups.csv) · [函数配对](pairs.csv) · [逐输入实测](cases.csv) · [Auto 重放对比](../results/auto.md) · [历史成本](../results/group-result-cost-index.md)

## 2026-12-27 独立重跑

[本版逐输入回执](auto-20261227.csv) 按 `qcp_input_id` 和 `strategy` 索引。下方的 cases.csv 和分组回执保留旧版记录。新结果使用同一份计划的 1,528 份不同 QCP 输入，每种策略运行一次，打开两类边界检查。45 组中 28 组全部符合预期，17 组至少有一次 UNKNOWN。

| 执行策略 | PASS | FAIL | CRASH | UNKNOWN | 符合计划 |
| --- | ---: | ---: | ---: | ---: | ---: |
| inline | 769 | 385 | 32 | 342 | 1,186 |
| modular | 902 | 403 | 38 | 185 | 1,343 |

全部 2,529 次确定判定均符合 QCP 计划，故障还要匹配规定的诊断。527 次未决包括结构体按值传参缺少候选 300、外部调用 98、入口未确认 58、规约绑定 41、返回值未确定 14、执行未完成 8、调用权限 6、剩余 VC 2。仅对这 527 次用改动前的版本重新运行，每次仍为 UNKNOWN 且原因相同。其余行的 `previous_*` 留空。前端没有生成可执行源码时，`executed_source_sha256` 留空，保留原始源码、输入、作业和报告摘要。

与 Fulminate 比较时按 `qcp_input_id` 连接 cases.csv，保留 `scope=source_reviewed` 的 1,505 行，含 1,493 个不同的 QCP 输入。Fulminate 使用已归档记录。inline 确定的 1,181 行中有 1,172 行一致，modular 确定的 1,320 行中有 1,311 行一致。两种策略在同样的 9 行出现差异。对照工具的一致率和 QCP 计划符合率分开计算。

本版使用 macOS Arm64 Release 执行器 `6f565c3c`，二进制 SHA-256 为 `edd143bb9cdc92dd9e776e788eed618ae68f77bcf127b4a23f60634ce0089f55`。对照为 TeSpec `74e5385aa7` 配执行器 `b4fe8f2d`，二进制 SHA-256 为 `6dc52dc5527d581845a5fbe06b78a93300584e0e12b02b89c0c26a9123e70a50`。运行库源码摘要均为 `7ae56a9803a61a3674a5c160759598e4737ba58338897befaaedf868b756c6f2`。以下命令独立生成 CSV，不更新已发布的旧版归档。收集旧版本对照时再加 `--previous` 和 `--old-binary` 指向旧报告目录及执行器。

```sh
python3 tools/benchmark/paired_auto.py .spectest/paired --workers 10 --snapshot .spectest/paired.csv
```

## 归档与配对方法

以 CN 原始声明为参照，按组内计划查找对应的 QCP 变体和目标函数。两个语言版本的函数名、变体 ID 以及声明位置都可能不同。下列三张表由 [45 个程序组](../programs/index.json)、[逐项规约审查](../results/cn-qcp-contract-review.json)与[分组回执](../results/README.md)生成，路径从仓库根目录算起。

| 问题 | 查哪张表 | 关键列 |
| --- | --- | --- |
| 主程序验证比较哪两个版本 | [groups.csv](groups.csv)，45 行 | `primary_cn_variant`、`primary_qcp_variant`、`cn_verdict`、`qcp_verdict`、`results` |
| 两边的函数、规约和源码在哪里 | [pairs.csv](pairs.csv)，289 行 | `pair_id`、`cn_function`、`qcp_function`、`cn_declaration`、`*_source`、`*_origin`、`actual_*` |
| 同一个输入在两边如何运行 | [cases.csv](cases.csv)，1,561 行 | `pair_id`、`case_id`、`value_json`、`plan_pointer`、`qcp_fixture`、`expected_*`、`actual_*`、`*_evidence` |

## 读一行结果

[逐题目录](../README.md)按组列出 CN 原始示例。[来源目录](../../arxiv/fulminate-cn/src/examples/)中有 76 个文件。函数配对里 212 对来自原 CN 示例与 QCP 翻译，77 对来自[配对变体](../../arxiv/benchmark-support/selection/paired-mutations/cases/)。`*_origin` 指向出处，`*_source` 指向本次计划使用的版本，二者的 SHA-256 分别保存。含改写的版本在题目页标明。

例如 [read](../programs/read/README.md) 的主程序验证只适用于表中标出的主变体。每个函数配对下按计划顺序列出输入与三列实测。`actual_*` 在函数表中按状态计数，在输入表中逐条给出原判定。`*_evidence` 的 `#` 后是从零计数的 JSON Pointer。`fulminate_relinked=1` 标记经[对齐记录](../results/array_load/evidence/contract-alignment.json)授权复用的实测，36 行复用了 6 次调用。

TeSpec 两列都读取[固定批次](../results/auto.json)索引的逐次回执，显示最终的 `effective_status`。其中 `native_status` 保存原生结果，`boundary_check` 保存有函数体的调用复核摘要，`completed` 记录执行器是否执行结束。计分以判定和故障码为准。历史重测、ITP 及主程序验证各自单列。Fulminate 保留原始运行状态，包括 `RUNTIME_FAILURE`。故障码为空表示回执未单列该字段。预期、运行时判定和是否检查了目标合同各有含义，比较前请核对[合同检查范围](../results/fulminate-coverage.json)。

## 选择比较范围

常规同规约对照在两张明细表里筛选 `scope=source_reviewed`。源级审查覆盖声明对应关系，尚未形式证明两套逻辑与依赖库等价。下表按当前审查范围列出所有配对，不能用已执行或通过的数量代替入选数量。

| scope | 函数配对 | 配对输入 | 适用范围 |
| --- | ---: | ---: | --- |
| `source_reviewed` | 259 | 1,505 | 已按基准 ABI 审查源级规约 |
| `bounded_32bit_layout` | 2 | 2 | 仅在给定 32 位目标机的可实现堆上比较 |
| `client_assertions_only` | 21 | 21 | 可对照客户端断言和执行，缺独立的 CN 函数边界合同 |
| `no_explicit_cn_contract` | 6 | 30 | 缺显式 CN 合同，单列 |
| `unmatched_block_output` | 1 | 3 | 未初始化资源的输出语义未对齐，排除出同规约比较 |

### 统计单位

- **全称验证**按组的主变体比较 CN 和 QCP。一个主变体可以包含多个函数。`primary_variants=1` 表示两个变体均为本组主版本，不代表已完成验证。
- **有限测试**按 `(pair_id, case_id)` 对照 Fulminate 与 TeSpec。同一行的 `plan_pointer` 指向对应组 `evaluation-plan.json` 中的输入。CN 使用 `cn_body`，QCP 使用 `binds`。66 条输入还指定了 `qcp_input_fixture`，使用前检查其与原始源码的绑定。
- **共享执行**按 `qcp_input_id` 去重。多个 CN 变体共用 QCP 输入时保留各自的配对关系。全表 1,561 行对应 1,528 个不同 QCP 输入，分别运行 inline 与 modular 时共有 3,056 个执行配置。两种策略的结果和成本分列。
- **预期和实测**分开保存。逐输入预期已应用组内的故障预期修订，38 行要求 TeSpec 给出特定故障码，不能用任意报错替代。原始与后续证明结果、工具版本及成本从各组的 `result-cost.json` 和证据回执读取。使用实测结果前核对源码、输入、依赖、执行策略与版本。

## 导出一组共同输入

在仓库根目录查看 `read` 的配对，然后导出一个有符号整数边界值。

```sh
python3 tools/benchmark/catalog.py --group read
python3 tools/benchmark/export_pair.py read-d1fba7810a3cf22d value_0 --output .spectest/read-pair
```

输出目录必须是新目录。`pair.json` 记录计划原文、输入、预期、CN 头文件目录和导出摘要。`fulminate.cn.c` 根据计划中的调用代码生成入口，`job.json` 使用同一行的固定绑定和选定的 QCP 源码。默认使用 inline，导出时加 `--strategy modular` 可以单独检查调用合同。导出的文件供本机使用，作业内含绝对路径。

```sh
python3 -m spectest check .spectest/read-pair/job.json --output-dir .spectest/read-pair/tespec
cn instrument --run --output-dir=.spectest/read-pair/cn .spectest/read-pair/fulminate.cn.c
```

示例要求已安装对应平台的执行器、运行库与 [CN 工具链](../../docs/experiment-toolchain.md)。其他组可能还需 `pair.json` 记录的头文件目录、编译器包装脚本或专用适配。导出文件不复用旧测量，正式评测遵守[协议](../protocol.json)。单个输入的运行无法代替全称验证。

## 重放 Auto 全集

使用 Python 3.10 以上的项目环境及已经编译好逻辑库的运行目录。执行器旁需保留构建脚本生成的 `.build.json`。本机执行器须与仓库中的 Linux 包对应同一 sac 和 SMT 提交。脚本用独立进程跑全部策略，工作目录保留完整原始报告。只有检查全部身份、绑定、执行器、预算、源码和运行库摘要后才会发布精简回执。

```sh
python3 tools/benchmark/paired_auto.py .spectest/paired-run --workers 4
python3 tools/benchmark/catalog.py --write
python3 tools/benchmark/catalog.py
```

另选本机构建和运行库时传入 `--binary`、`--runtime`。可用 `--previous` 和 `--old-binary` 指定同序的改前全量工作目录和带构建回执的旧执行器。仅重新校验和汇总已有完整报告时加 `--collect`。历史列只记录已核实的异常，空白不代表已找回该次历史原始报告。各题的 `auto.json` 保存本轮判定、原因、用时和原始报告摘要，不收录含本机路径的完整日志。支持相同策略文件在不同目录重复归档，发现同名异内容则拒绝选择。

2026 年 12 月 22 日的对照使用 macOS arm64、Python 3.12.16、Z3 4.13.3 和 Coq 8.20.1。改前 sac 为 `000f7991`，改后为 `ab19df9c`。两个版本都检查全部边界，循环及调用深度上限均为 64。每次原生执行限时 30 秒，SMT 查询预算 2 秒，Rocq 预算 20 秒。改后使用 10 个工作进程，从开始到生成首次汇总用时 9 分 18 秒。摘要中的 `seconds` 累加所有任务耗时，包含边界复核，不能用作并行批次的实际用时。仓库中的 Linux x86-64 二进制与本机执行器分别记录哈希。

## 更新与校验

修改 `programs/<group>/` 下的变体清单、规约或输入计划后，复核对应的规约审查条目，再重建索引。生成器维护三张 CSV、主目录、各组 README 和索引。校验失败时先核对计划与回执，不要用预期填补实测。

```sh
python3 tools/benchmark/catalog.py --write
python3 tools/benchmark/catalog.py
python3 -m unittest tests.test_benchmark_catalog
```

`pair_id` 由组名、两端变体 ID 和 QCP 目标函数生成，排序变化不会改变它。`input_sha256` 绑定输入值、CN 调用代码、QCP 绑定和选定源码。重建时检查变体文件、两端规约摘要、输入特化文件、故障预期覆盖和共享作业的一致性。该检查不产生新的语义审查结论。
