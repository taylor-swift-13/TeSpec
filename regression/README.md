# 回归测试

[QCP 398 逐题结果](qcp-398/results.csv)按原编号列出出处、函数、规约、inline 与 modular 判定和参考测试。224 条来自外部 sac 示例，174 条来自仓库内的 [QCIP 示例](../runtime/qcip/QCP_examples/)。[复测说明](qcp-398/README.md)提供固定输入、运行命令和未决原因。原 [401 条历史结果](qcp-401/README.md)保留用于对照。这批输入独立于 [CN–QCP 主实验](../benchmark/cn-qcp/README.md)。

| 测试 | 来源与用途 |
| --- | --- |
| [规约测试](spec-test-qcp-cases.json) | QCP 示例和[原始交换函数](fixtures/qcp_swap_original.c)，由 [run-spec-test-regressions.py](../scripts/run-spec-test-regressions.py) 重放 |
| [执行器端到端测试](executor_e2e/README.md) | 独立编写的功能程序、变异和专项场景，[按类实测](../paper/executor-e2e-results.json) |
| [比较测试](comparison/) | 旧比较实验中仍供脚本、单元测试和证明复查使用的输入 |
| [双向生成](experiments/README.md) | 同一实现和规约的双向生成及隐藏测试 |

从仓库根目录运行以下命令校验 398 条在测规约。重跑输出保存在新建的本地目录中。

```sh
python3 tools/qcp_regression.py --fixed --check
python3 tools/qcp_regression.py --fixed --execution inline --output .spectest/inline --jobs 4
python3 tools/qcp_regression.py --fixed --execution modular --output .spectest/modular --jobs 4
python3 tools/qcp_regression.py --pair .spectest/inline .spectest/modular > .spectest/pair.csv
```
