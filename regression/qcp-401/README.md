# QCP 401 额外回归集

[回归首页](../README.md) · [逐题对照](paired.csv) · [复测摘要](paired.json) · [冻结基线](cases.csv) · [来源与配置](manifest.json) · [历史对照](../../docs/evaluation/concrete-instance.md)

这批作业用于检查 Auto 从 Require 生成初态、运行目标程序和检查 Ensure 的行为。它没有对应的 CN 输入，单独计数。主实验见 [CN–QCP 配对集](../../benchmark/cn-qcp/README.md)。

## 2026-12-22 双策略复测

两次运行只切换 `--execution`。都用 `auto_bind` 构造具体的 C 实参和初始堆，从中推断逻辑变量，再检查原始 Require。`entry-exit` 选择入口、运行安全和出口检查。若需要检查中间断言、调用契约和循环不变式本身，需另选 `all-boundaries`。详见[两种策略共用具体入口](../../docs/auto.md#两种策略共用具体入口)。

| 策略 | 确认入口 | 完整具体执行 | PASS | FAIL | UNKNOWN | ERROR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 旧版 inline | 361 | 324 | 310 | 2 | 89 | 0 |
| 本次 inline | 367 | 361 | 337 | 5 | 59 | 0 |
| 本次 modular | 367 | — | 190 | 2 | 209 | 0 |

旧版使用 TeSpec `5f7321d` 与 sac `ab19df9c` 复测，判定和完整轨迹与冻结基线一致。本次执行器来自 sac `22eeca13`。两种策略使用同一个 macOS arm64 构建。仓库分发同版本的 Linux x86-64 构建，两者的摘要分别见 [paired.json](paired.json)。规约清单、源文件和预算保持不变。

[逐题对照](paired.csv)中的 `entry=same` 共 367 条，入口摘要逐条相等。另 34 条为 `neither`，两边都未确认入口。modular 从确认的入口出发，按被调函数契约、中间断言和循环不变式继续推演。它没有实测返回值或终态堆。编号 1047 和 1048 在 modular 下可以依据契约通过，inline 仍缺具体外部结果。两者的 PASS 分开统计。

### 原来未完成的 77 条

在表中筛选 `baseline_complete=0`。新增的 37 条完整执行中有 27 条 PASS、3 条 FAIL、7 条仍有未决条件。按旧版首个阻塞点分类，外部调用符号化的 28 条中有 26 条跑完，被调函数 Require 匹配失败的 7 条中有 5 条跑完。其余新增执行来自树结构回读 3 条、调用布局匹配 2 条、局部数组权限回收 1 条。

本次 inline 的 361 条完整执行中有 322 条直接执行，39 条使用了经过契约检查的外部调用模型（`inline_modeled=1`）。其中 35 条属于新增执行，另 4 条是入口改变的旧用例。模型对应 30 条 PASS、3 条 FAIL 和 6 条 UNKNOWN。它只给出满足契约的一种外部行为，不能证明真实外部实现也如此。

- 旧版 310 条 PASS 和 2 条 FAIL 全部保持原判定。编号 113、114、330、331 由空链表改为非空链表，触发轨迹差异检查。用旧绑定 `x=0` 重放后，四条轨迹摘要均与冻结基线一致。结果见 `paired.json` 的 `baseline_replays`。
- 新增 FAIL 为 196、199、203。三者的安全检查均通过，返回时分别保留 2、3、6 个单元，与 QCP 生成的空堆出口义务冲突。203 的原规约只写了 `1 == 1`，生成的空间目标为 `TT && emp`。三条都依赖外部调用模型。

### 未决原因

| inline 停止位置 | 条数 | 原因 |
| --- | ---: | --- |
| 无法构造候选 | 28 | 14 条高阶 safeExec 输入、6 条映射、2 条其他高阶输入、6 条 C 类型暂不支持 |
| 入口未确认 | 6 | 4 条原始 Require 未通过堆匹配或证明，1 条候选被拒，1 条目标缺少函数体 |
| 已有入口，未到出口 | 6 | 被调函数入口匹配、循环展开上限、符号外部结果各 2 条 |
| 已到出口 | 19 | 原始验证条件仍未解决 |

modular 的 209 条 UNKNOWN 中，34 条没有入口。其余 175 条中，90 条仍有验证条件，49 条无法确定边界处保留的堆，16 条读写或调用权限未决，10 条注解变量未绑定，7 条缺少不变式或覆盖不足，2 条没有可达返回，1 条契约返回类型暂不支持。

## 冻结基线

[基线提交](https://github.com/taylor-swift-13/TeSpec/commit/4ef0765e627208c4e00ff2786030058c27caf6c6)沿用原 500 份作业中通过谓词依赖预检的 401 份。保留原编号，允许编号不连续。按源码路径、函数、规约标识固定目标，不按本次结果重新筛选或补齐。

| 出处 | C 文件 | 规约 | PASS | FAIL | UNKNOWN | 完整执行 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `sac/` 对应外部 `../sac_c_parser/examples` | 63 | 227 | 167 | 0 | 60 | 167 |
| `qcp/` 对应 [runtime/qcip/QCP_examples](../../runtime/qcip/QCP_examples/) | 59 | 174 | 143 | 2 | 29 | 157 |
| 合计 | 122 | 401 | 310 | 2 | 89 | 324 |

两条 FAIL 的原编号为 766 和 926。基线是已有观测，不能推断每份规约在所有输入下成立。

[逐题表](cases.csv)沿用原编号。`source`、`function`、`spec` 指明来源文件、目标函数与规约，空规约名使用默认规约。`status` 是基线判定，`complete=1` 表示执行完整，`trace_sha256` 是对应的轨迹摘要。

## 重放

从仓库根目录运行。完整重放需要外部示例目录，版本与文件摘要见 `manifest.json`。可以用 `--examples DIR` 指向另一份内容一致的示例目录，`--binary FILE` 和 `--runtime DIR` 选择本机执行器与 QCIP 运行库。运行库参数不会切换已冻结的示例来源。

```sh
python3 tools/qcp_regression.py --check
python3 tools/qcp_regression.py --execution inline --jobs 5 --output .spectest/qcp-inline
python3 tools/qcp_regression.py --execution modular --jobs 5 --output .spectest/qcp-modular
python3 tools/qcp_regression.py --pair .spectest/qcp-inline .spectest/qcp-modular > .spectest/qcp-pair.csv
```

要单独复查一个目标，可加 `--id`，重复该参数可选择多个编号。以下示例只使用仓库中的 QCP 示例。

```sh
python3 tools/qcp_regression.py --id 455 --output .spectest/qcp-455
```

运行器在写入前核对清单与所用来源的 C 文件和头文件摘要。每次使用新的输出目录。默认策略是 inline。两种策略都用 `entry-exit` 和 `auto_bind`，调用与循环上限均为 16，单次执行器超时为 6 秒。

- `summary.json` 单列判定变化、轨迹变化与需复查的回归。
- `comparison.json` 逐条记录新旧状态、执行是否完整、原因和轨迹摘要。
- `runs/<编号>/` 保留作业、报告与证据。

inline 轨迹摘要覆盖参数、逻辑和类型绑定、规约及完整实例记录，初末内存按地址排序。已有 PASS 或 FAIL 改判、已有完整轨迹丢失或变化、执行出错、缺少完整执行却报告 PASS 时，命令返回非零。UNKNOWN 取得新判定会显示在变化清单中。本次 inline 有四条轨迹改变，因此生成报告后返回 1。应核对 `regressions` 里的编号和对应证据，再继续做配对。

modular 单独检查入口与推演结果，没有历史 modular 基线。`--pair` 核对执行器、清单、两种策略与原编号，比较实参、逻辑及类型绑定、规约、目标布局、入口分支和初始堆。双方均有入口且摘要不同时返回 1，只有一方得到入口时标记 `inline_only` 或 `modular_only`。重建主实验索引不会改写回归基线。
