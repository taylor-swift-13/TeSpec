# 回归测试

[QCP 401 双策略对照](qcp-401/boundary.csv)按原编号列出出处、函数、规约、inline 与 modular 的判定、原因和入口摘要。[modular 变化明细](qcp-401/boundary-review.csv)按原编号列出两版复核结果、原分组、未决原因与 VC 行号。[冻结基线](qcp-401/cases.csv)保留原判定与执行轨迹摘要。[复测说明](qcp-401/README.md)给出源文件版本与命令。401 条中 227 条来自外部 sac 示例，174 条来自仓库自带的 [QCIP 示例](../runtime/qcip/QCP_examples/)。这批输入用于独立回归，不计入 [CN–QCP 主实验](../benchmark/README.md)。

| 测试 | 来源与用途 |
| --- | --- |
| [规约测试](spec-test-qcp-cases.json) | QCP 示例和[原始交换函数](fixtures/qcp_swap_original.c)，由 [run-spec-test-regressions.py](../scripts/run-spec-test-regressions.py) 重放 |
| [执行器端到端测试](executor_e2e/README.md) | 独立编写的功能程序、变异和专项场景，[按类实测](../paper/executor-e2e-results.json) |
| [比较测试](comparison/) | 旧比较实验中仍供脚本、单元测试和证明复查使用的输入 |
| [双向生成](experiments/README.md) | 同一实现和规约的双向生成及隐藏测试 |

从仓库根目录运行以下命令校验 401 条基线。重跑输出保存在新建的本地目录中。

```sh
python3 tools/qcp_regression.py --check
python3 tools/qcp_regression.py --output .spectest/qcp-401 --jobs 4
```
