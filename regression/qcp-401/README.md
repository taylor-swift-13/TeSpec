# QCP 401 额外回归集

[回归首页](../README.md) · [逐题出处和实测结果](cases.csv) · [来源与配置](manifest.json) · [历史对照](../../docs/evaluation/concrete-instance.md)

这批作业用于检查 Auto 从 Require 生成初态、运行目标程序和检查 Ensure 的行为。它没有对应的 CN 输入，单独计数。主实验见 [CN–QCP 配对集](../../benchmark/cn-qcp/README.md)。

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
python3 tools/qcp_regression.py --output .spectest/qcp-401 --jobs 5
```

要单独复查一个目标，可加 `--id`，重复该参数可选择多个编号。以下示例只使用仓库中的 QCP 示例。

```sh
python3 tools/qcp_regression.py --id 455 --output .spectest/qcp-455
```

运行器在写入前核对清单与所用来源的 C 文件和头文件摘要。每次使用新的输出目录，按原预算运行 inline、entry-exit 和 `auto_bind`，调用与循环上限均为 16。

- `summary.json` 单列判定变化、轨迹变化与需复查的回归。
- `comparison.json` 逐条记录新旧状态、执行是否完整、原因和轨迹摘要。
- `runs/<编号>/` 保留作业、报告与证据。

轨迹摘要覆盖参数、逻辑和类型绑定、规约及完整实例记录，初末内存按地址排序。已有 PASS 或 FAIL 改判、已有完整轨迹丢失或变化、执行出错、缺少完整执行却报告 PASS 时，命令返回非零。UNKNOWN 取得新判定会显示在变化清单中。遇到预期的语义改动，应先核对报告再独立审查基线更新。重建主实验索引不会改写回归基线。
