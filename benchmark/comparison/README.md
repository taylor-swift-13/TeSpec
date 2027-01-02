# TeSpec 与 Fulminate 的配对实验

[最新自动化对照](../../docs/realizations.md#与-fulminate-对照) · [全部 C 调用](../../paper/evidence/realizations-resumed-c-main.csv) · [CN–QCP 全部配对](realizations/legacy.csv) · [上一轮](../../docs/premises.md) · [配对流程与安全复查](effects/README.md)

[执行引导实例化复跑](../formaleval/guided/README.md)和以下链接保留早期实验。

[192 组任务](tasks.csv) · [原 45 组逐行对照](legacy.csv) · [新增 147 题逐行对照](transfer.csv) · [分层计数](summary.json) · [TeSpec 重跑](auto.csv)

[新版 modular 和规约检查](../formaleval/finite/README.md)另列同一批 FormalEval 输入的前后结果。下表与原始归档配套，使用两组实验共有的同一版执行器。

任务、函数、输入是三个单位。保留 45 组 CN 示例，新增 147 组 FormalEval 任务。前者有 44 组通过配对审查，组内按 CN 函数名去重后有 93 个目标。后者有 110 个带 CN 端的目标，37 个只提供 QCP。在两套实验中共能比较 **203 个目标**。构造变体、重复翻译、同一函数的多个输入均不增加这个数。另有 [398 条 QCP 声明](../../regression/qcp-398/expectations/README.md)用来检查规约本身，单独统计。字典和网格任务与新增题库有题意重合。

## 原有 45 组

[来源](../cn-qcp/pairs.csv)和[输入计划](../cn-qcp/cases.csv)按 `pair_id, case_id` 关联[同一版本 Fulminate 的逐行实测](../cn-qcp/replay/README.md)。每条 CN 输入实际运行两次，一次按原注释，一次迁移注释。QCP 对相同 `qcp_input_id` 和策略共享同一次实测。二者的输入摘要描述不同表示，不能互换。

| 范围 | 输入 | CN 原文有判定 | CN 注释迁移后有判定 | inline | modular |
| --- | ---: | ---: | ---: | ---: | ---: |
| 通过审查的上游输入 | 940 | 256 | 940 | 616 | 754 |
| 通过审查的构造变体 | 565 | 116 | 565 | 565 | 565 |
| 合计 | 1,505 | 372 | 1,505 | 1,181 | 1,319 |

这些是各工具给出明确结果的数量。主集含 259 个函数配对和 1,493 个不同 QCP 输入。排除的 56 行仍保留在对照表，30 行缺少显式 CN 规约，21 行只测试调用方断言，3 行初始化要求不同，2 行依赖布局限制。主集以外的 9 次兼容版运行异常均保留原状态。

对照表把 CN 正常退出视作接受，显式检查失败视作拒绝。TeSpec 的 `CRASH` 表示执行器诊断的安全错误，核实错误类型后计入拒绝。编译失败、运行异常和未决不算拒绝。对照表以两端都有结果为条件。原文对照的 inline / modular 分别有 330 / 372 个共同判定，各有 9 个分歧。注释迁移后分别有 1,181 / 1,319 个，共有的 7 个分歧来自 3 次读取未初始化内存和 4 次有符号溢出。3 次无符号加法的迁移把数学和改为模 `2^32` 的和。两个版本的分歧集合不同。

两端都运行了所有计划内的输入。`auto.csv` 共 3,056 个执行，使用 sac `57953ea5` 本地 macOS arm64 Release，记录的 `job_sha256` 和 `report_sha256` 受路径与计时影响。相对[上次同源测量](../cn-qcp/auto-20261227.csv)，只有 `list_all` 的一次 modular 检查从通过变为剩余 VC 未解。各表保留本次运行结果。

## 新增任务

[FormalEval 的来源与复跑](../formaleval/README.md)给出 367 条输入和 273 个双端检查。主计数要求原版通过且人为加入的矛盾在目标后件处被检出。仅检出矛盾不能证明原规约有错。`cn` 是上游直接执行，`diagnostic` 是另行显式传入 ghost 并修订生成代码的实测，二者不混用。`same` 指相同的目标和辅助函数体词元，不保证头文件、机器语义或断言等价。

`summary.json` 的 `*_detect` 等三元组分别是达到条件的输入数、至少一个输入达到条件的任务数、全部采样输入达到条件的任务数。`tasks.csv` 中的 `*_decided` 只对配对输入统计原版的接受或拒绝。`transfer.csv` 最后几列另记仅用声明的入口和指定返回值查询。所有空格表示对应检查不适用。

## 核对和复跑

从 TeSpec 根目录执行。离线审计使用 Python 标准库，重建两张对照表和汇总，另外检查两套 CN 归档。

```sh
python3 -I -S tools/benchmark/comparison.py
```

[39 项对照的断言摘要](controls.csv)按 `Require` 和 `Ensure` 的完整导出项计算，共 20 个不同组合。加 `--frontends "$BATCH"` 可从 398 条声明的实际导出目录重新核对。汇总表另列出 240 个可编辑观测上单次修改与自组合的命中数，两者采用同一批输入。

重跑原 45 组的 QCP 端使用空目录。可显式指定 `--binary` 和 `--runtime`。CN 端按[复跑说明](../cn-qcp/replay/README.md)执行，新增任务按[独立协议](../formaleval/README.md)执行。

```sh
D=$(mktemp -d)
python3 tools/benchmark/paired_auto.py "$D/primary" --workers 5 --snapshot "$D/auto.csv"
```

用 `--reports "$D/primary"` 可核对同一次运行中全部 3,056 份报告的摘要、策略、预算、执行器和运行库，后两项还需要与 FormalEval 的归档一致。重新测量的报告带有新的时间和路径，不能用于核对旧摘要。更新归档时先核实工具链、输入和配对身份，再运行 `python3 tools/benchmark/comparison.py --write`。新测试若出现资源超时，完整记录首次测量，避免按预期结果挑选重试。
