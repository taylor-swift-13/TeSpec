# 45 组 CN 配对输入的 Fulminate 重跑

[逐输入对照](comparison.csv) · [独立复验](verification.json) · [阶段日志](logs.json) · [工具链](toolchain.json) · [校验和](SHA256SUMS)

一次测试取 [cases.csv](../cases.csv) 中一个 `(pair_id, case_id)`，使用计划里的 `cn_body` 调用 [pairs.csv](../pairs.csv) 指向的函数。45 组共 289 个函数配对、1,561 条输入，包含 1,204 个字节不同的原始测试程序。同一调用对应多个配对时逐行执行，统计保留每一条配对输入。由 `scope=source_reviewed` 选出的主比较集有 44 组、259 个函数配对、1,505 条输入，关联 1,493 个不同的 `qcp_input_id`。

## 结果

两次执行共用 CN `b4a2f009234d9c80380dbf95a9b2325e36a4705d` 和 Cerberus `c8c085d4714ae17095b2e1202fa33c5545d98df1`。每行的预期由原计划指定。表中的“漏报”指预期 FAIL 却得到 PASS，“误报”指预期 PASS 却得到 FAIL。构建未完成或运行时异常各自单列，均不计入计划命中。

| 输入范围 | 执行方式 | 输入 | PASS | FAIL | UNKNOWN | 运行异常 | 命中计划 | 漏报 | 误报 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 全量 | 原文 | 1,561 | 275 | 107 | 1,172 | 7 | 373 | 6 | 3 |
| 全量 | 兼容 | 1,561 | 1,138 | 414 | 0 | 9 | 1,541 | 11 | 0 |
| 主比较集 | 原文 | 1,505 | 266 | 106 | 1,133 | 0 | 363 | 6 | 3 |
| 主比较集 | 兼容 | 1,505 | 1,093 | 412 | 0 | 0 | 1,498 | 7 | 0 |

`cn_origin_kind` 取自 [pairs.csv](../pairs.csv)。`original_cn` 指来自上游 CN 示例的配对，`constructed_paired` 指构造的成对变体。程序组可以包含两种来源。每种来源都分别执行原文与兼容版本。

| 来源 | 范围 | 输入 | 原文命中 | 兼容命中 | 兼容 PASS | 兼容 FAIL | 兼容运行异常 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `original_cn` | 全量 | 996 | 260 | 980 | 959 | 28 | 9 |
| `constructed_paired` | 全量 | 565 | 113 | 561 | 179 | 386 | 0 |
| `original_cn` | 主比较集 | 940 | 250 | 937 | 914 | 26 | 0 |
| `constructed_paired` | 主比较集 | 565 | 113 | 561 | 179 | 386 | 0 |

主比较集以外的 56 条保留在对照表内。`client_assertions_only` 的 21 条考察客户端断言，`no_explicit_cn_contract` 的 30 条缺少显式函数合同，`unmatched_block_output` 的 3 条输出资源语义未对齐，`bounded_32bit_layout` 的 2 条仅适合限定的 32 位布局。详见[范围审查](../README.md#选择比较范围)。

### 如何解释差异

- 原文有 1,165 条停在 CN 前端，另 7 条缺少外部符号，停在链接阶段。原文 3 次误报均发生在 `add_read` 的无符号回绕输入。兼容后这 3 条通过。
- 主比较集的兼容版漏报 7 次。`abs`、`read` 的最小有符号整数取负各 1 次，`add` 的有符号加法越界 2 次，`incr` 读取未初始化单元 3 次。全量另有 3 次未对齐输出资源的 `incr` 和 1 次 `leaky_main` 客户端泄漏。这里的“漏报”只对照计划中指定的行为。
- 兼容版的 414 次 FAIL 包含 395 次后置检查、17 次 C 访问检查和 2 次前置检查。其中 4 次报告位置位于被调用函数，主比较集占 2 次。记录的 PASS 表示测试程序正常退出。目标函数首尾出现插桩标记时，仍可能没有显式模式参数。兼容版有 61 条 `check_modes={}`，其中 30 条属于无显式函数合同。
- 与历史记录相比，兼容版有 49 项状态变化。`read` 有 38 项从运行异常变为明确失败，其中 31 项为后置检查、7 项为 C 访问检查。`zero` 有 2 项从 PASS 变为后置检查失败，测试单元初始值未定义。`bad_free` 的 7 项及 `double_free` 的 2 项曾记录为 FAIL，本次均退出 6，日志只有 `Internal error: no error_msg_info available.`。按[锁定版本的运行库](https://github.com/rems-project/cn/blob/b4a2f009234d9c80380dbf95a9b2325e36a4705d/runtime/libcn/src/cn-executable/utils.c#L181-L187)，缺少诊断上下文时执行 `exit(SIGABRT)`，故归入运行异常。

## 输入与处理

`original` 从原 CN 源文件提取测试前缀，按计划替换测试入口。统一生成的 `main` 只要求驱动程序返回 0。原文使用清单规定的头文件目录，直接调用 `cn instrument --allow-split-magic-comments`，编译生成的 C 时启用 `-g -fno-builtin`，链接固定的 `libcn_exec.a`。各阶段独立记录退出码和日志。

`compat` 另行展开本地引号头文件，合并相邻重复的合同子句，按依赖排列相邻谓词声明，标记直接递归，并迁移旧 CN 类型注释。对于该语料中的 32 位算术和窄化转换，按操作数的位宽与符号恢复模运算。64 位临时量用于从 32 位值提升后的范围检查。常量桥接要求同名整数宏和直接返回该宏的函数。逐条对照剥离注释后的 C 词元，发现差异即停止。链接器从原有的分配器支持库按未解析符号提取定义。1,174 条修改了注释，199 条展开了本地头文件，两类可重叠。词元核验只约束 C 代码，迁移后的规约解释范围限于这里的输入和旧语法。

## 离线核验

在仓库根目录执行，使用 Python 3.10 以上的标准库。全过程读取仓库内的索引、原始程序、计划、回执和日志，无需安装 CN、执行器或求解器。

```sh
python3 -I -S tools/benchmark/audit_replay.py
python3 -I -S tools/benchmark/audit_replay.py --json
```

核验程序对照来源、配对、原始输入摘要和计划，重新生成两版测试程序并复算哈希，按日志和退出码重建判定，检查 58 次独立复验及其选择条件。归档中保存生成代码和二进制的摘要，重新检查插桩位置或计算二进制摘要需要重跑。编译器、路径和平台差异可能影响二进制摘要，涉及未定义行为的运行也可能变化。

## 从源码重跑

使用与 FormalEval 相同的[构建脚本](../../formaleval/runtime/build.sh)和[版本清单](../../formaleval/runtime/toolchain.json)。准备 OCaml 4.14.1、opam、GMP、pkg-config、Git、Make、Clang、ar 和带 pip 的 Python 3。选择仓库外尚不存在、路径不含空格的工作目录。构建需要访问上游软件源。本次归档使用 macOS Arm64 与 Apple Clang 21.0.0。

```sh
lab="$PWD/../cn-rebuild"
JOBS=4 bash benchmark/formaleval/runtime/build.sh "$lab"
source "$lab/activate"
batch="$lab/replay"
runner=tools/benchmark/fulminate_replay.py
python3 "$runner" --receipt "$lab/receipt.json" --output "$batch/original" --jobs 4
python3 "$runner" --receipt "$lab/receipt.json" --output "$batch/compat" --jobs 4 --compat
python3 "$runner" --compare "$batch" --output "$batch/comparison.csv"
python3 tools/benchmark/audit_replay.py --repeat "$batch/repeat" --receipt "$lab/receipt.json"
```

`--compare` 核对阶段命令、日志、生成的 C、可执行文件以及两版输入身份，随后写入对照表。`--repeat` 对归档中原文与计划相反的 9 个明确判定和兼容版相对历史变化的 49 项，分别用上游 `cn instrument --run` 在新目录独立复验。归档的 58 项生成代码和实测判定均一致。复验输出保存在 `repeat.json`。

## 数据字典

| 文件或字段 | 含义 |
| --- | --- |
| `comparison.csv` 中的 `index`、`group`、`pair_id`、`case_id` | 从 0 开始的行号、程序组、函数配对、计划用例标识。连接键用 `(pair_id, case_id)`。 |
| `cn_function`、`scope`、`cn_variant`、`plan_pointer` | 被测函数、对照范围、CN 变体及组内计划的 JSON Pointer。 |
| `input_sha256`、`plan_sha256`、`body_sha256` | 目录定义的共享输入摘要、完整计划摘要、`cn_body` UTF-8 字节摘要。 |
| `cn_source`、`cn_sha256`、`cn_origin`、`cn_origin_sha256` | 执行所选 CN 源码和出处在仓库中的相对路径及各自摘要。 |
| `expected_fulminate`、`historical_fulminate` | 计划预期、此前归档的实测状态。 |
| `cn_commit`、`cerberus_commit`、`receipt_sha256` | 上游源码版本及本地构建的原始回执摘要。公开工具链元数据省略本机安装路径。 |
| `runtime_sha256`、`clang_sha256`、`z3_sha256`、`instrumenter_sha256` | 运行库、编译器、求解器与 CN 可执行文件摘要。 |
| 两版的 `status`、`stage`、`reason`、`returncode` | 判定、停止阶段、分类原因、该阶段退出码。`FAIL` 要求运行库的 `Failed at` 标记及对应检查模式退出码。 |
| 两版的 `instrumented`、`direct_call`、`check_modes` | 生成代码包含目标函数首尾插桩标记、主函数中存在直接调用或目标即入口、目标体内各显式检查模式的静态出现次数。 |
| 两版的 `failed_function`、`failed_line`、`diagnostic` | 运行库报告的函数和生成代码行号、精简诊断。无相应位置时留空。 |
| 两版的 `harness_sha256`、`unit_sha256`、`binary_sha256` | 完整测试程序、生成代码、可执行文件摘要。未生成的产物留空。 |
| 两版的 `{instrument,compile,link,execute}_log_sha256` | 各阶段合并的标准输出和错误输出摘要。未执行阶段留空，执行后无输出也有空串摘要。 |
| `compat_annotations_changed`、`compat_expanded_harness_sha256`、`compat_c_tokens_sha256`、`compat_support_sha256` | 注释是否改变、展开头文件后的测试程序、C 词元序列、外部支持库摘要。 |
| `verification.json` | 每条复验含版本、行号、配对、函数、预期、历史、当前和复验结果、退出码、日志摘要及末尾 200 字符、驱动和代码摘要及一致性标记。 |
| `logs.json` | 以 SHA-256 为键的完整日志正文，包含复验，共 401 个不同文本。 |
| `toolchain.json`、`SHA256SUMS` | 平台、上游版本、构建依赖、工具和运行库文件指纹、外部支持源码及输入表摘要。校验和文件覆盖四个数据文件。 |

两版的列采用 `original_` 和 `compat_` 前缀。摘要均为 SHA-256。
