# 有限循环展开和闭合谓词的 398 条回归

[原始来源和绑定](../references.json) · [上版每题结果](../results.csv) · [两种执行策略的逐项对照](runs.csv) · [计数](summary.json) · [声明判定](declarations.csv) · [执行器与运行库](../../../benchmark/formaleval/finite/engine.json)

## 固定输入执行

每格依次为 PASS / FAIL / UNKNOWN。各行均含 398 份绑定，未发生 ERROR。

| 统计口径 | inline | modular |
| --- | ---: | ---: |
| 旧版首轮 | 388 / 6 / 4 | 328 / 5 / 65 |
| 新版首轮 | 387 / 6 / 5 | 326 / 5 / 67 |
| 旧版按原复核清单 | 388 / 6 / 4 | 330 / 5 / 63 |
| 新版按原复核清单 | 388 / 6 / 4 | 330 / 5 / 63 |
| 新版仅按首轮预算复核全部差异 | 388 / 6 / 4 | 330 / 5 / 63 |
| 新版合并两组复核，原清单优先 | 388 / 6 / 4 | 332 / 5 / 61 |

原清单取上版 `*_retry` 及 `*_timeout_seconds`，两种模式各 7 条。其中 3 条将原生时限由 6 秒提高到 30 秒。按这份预先确定的清单比较，modular 总数持平。两个新增通过项 316、317 均在未标注循环中穷尽了后继状态。46、126 未能复现旧版的通过结论。

第二组复核选取首轮判定、入口摘要或完整执行轨迹与上版最终记录不同的所有作业，inline 1 条，modular 9 条。全部在原始预算下串行重跑一次，包括新出现的通过项。46、126 在此组通过。原清单中的长时限作业在 6 秒内仍可能超时。部分最外层原因是 `concrete_entry_unavailable`，而 `bound_attempts` 记录入口证明后重新执行时的 `qcp_timeout`。

`runs.csv` 中无前缀列是首轮，`archive_*` 是原清单，`retry_*` 是全部差异。合并行依次采用原清单、全部差异、首轮中的第一份可用记录，与判定方向无关。按这个口径，两种策略各 394 个已确认入口以及全部 394 条完整 inline 轨迹的摘要与旧版一致。四个未确认入口都缺回调契约。

modular 最后 61 个未决项中，30 个有待证 VC，8 个缺读权限，7 个有未绑定注解，6 个缺调用权限，5 个缺少边界剩余堆的证明，4 个缺回调契约，1 个不支持契约返回类型。

## 声明检查

[3,184 项结果](declarations.csv)按无输入和固定绑定分别列出总性、唯一性、共同出口及恰有一个出口。无输入的共同出口查询得到 373 个通过、16 个反例和 9 个未决。对每个入口是否至少存在一个出口，两处独立求解在 592 的两个输入范围上出现通过与未决的差异。将全部不一致项的两种查询一起串行重做，按相同预算重新检查证明和反例。最后所有判定与[上版](../cardinality/README.md)相同。

独立重放 370 的一份可满足性查询时，默认算术引擎超时。复核工具对同一份 SMT 输入先用默认引擎，只在未决时切换算术引擎，共用 30 秒。任何明确分歧都会停止复核。原始判定预算不变。

## 复跑

从仓库根目录运行，`EXE` 及 `RT` 为配套执行器和已编译 QCIP。首轮 modular 使用 5 个并行进程，inline 使用 4 个。modular 运行曾中断，保留了已写完并核对的 273 份报告，补跑其余 125 条。5 份半成品不计入结果。两个模式及其他工作负载在部分时间重叠，因此只给出逐题时间，不据此推断整体加速比。

```sh
D=$(mktemp -d)
python3 tools/qcp_regression.py --fixed --execution modular --binary "$EXE" --runtime "$RT" --jobs 5 --output "$D/modular"
python3 tools/qcp_regression.py --fixed --execution inline --binary "$EXE" --runtime "$RT" --jobs 4 --output "$D/inline"
python3 tools/benchmark/finite_regression.py --recheck "$D" --binary "$EXE" --runtime "$RT"
python3 -I -S tools/benchmark/finite_regression.py
```

前三条产生原始报告。使用 `--batch "$D"` 会校验与本次测量的执行器和运行库身份，并更新归档。最后一条只读取归档，核对声明结论和各组计数。声明检查的独立复跑命令见[联合实验](../cardinality/README.md)。
