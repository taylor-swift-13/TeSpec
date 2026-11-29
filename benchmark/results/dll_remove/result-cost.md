# dll_remove 结果与成本

| 项目 | 结果 |
|---|---|
| CN 主程序 | 验证通过，使用已有 CN 5.2 兼容谓词 |
| QCP 主程序 | 19/19 原始 VC，Coq 编译、假设审计和独立内核检查通过 |
| teSpec Auto | inline 9/9、modular 9/9 PASS |
| Fulminate | 18/18 PASS |
| 重建节点控制 | CN/Fulminate 与两种 Auto 均为预期 PASS |
| 测试 ITP | 按本轮范围暂缓 |

原始 VC 的证明保留既有运行库假设：地址解释、函数外延性、命题外延性。候选证明不含 admit 或新增公理。跨工具语义对应经过结构核对与对照测试，尚无独立的形式化等价定理。

[gold 定义](../../programs/dll_remove/gold.json) · [输入、输出与完整阶段回执](evidence/gold-validation.json)

| 工具 | 策略 | 阶段 | 范围 | 累计秒 | 峰值 KiB | CLI token |
|---|---|---|---|---:|---:|---:|
| cn | — | verification | gold_validation | 2.044198649993632 | 47020 | 0 |
| qcp | — | generation | gold_validation | 0.5597079690196551 | 92056 | 0 |
| qcp | — | coq_compile | gold_validation | 14.024822450010106 | 692344 | 0 |
| qcp | — | kernel | gold_validation | 121.1424720910145 | 1736656 | 0 |
| qcp | — | assumption_audit | gold_validation | 2.4565054320264608 | 589500 | 0 |
| qcp | — | proof_source_preparation | proof_origin | 未计量 | — | 未知 |
| tespec | inline | auto_layout | gold_validation | 0.8303118869662285 | 20040 | 0 |
| tespec | inline | native | gold_validation | 1.9671460619429126 | 21224 | 0 |
| tespec | inline | auto | gold_validation | 1.1388195310137235 | 61864 | 0 |
| tespec | modular | auto_layout | gold_validation | 0.7976402370259166 | 20040 | 0 |
| tespec | modular | native | gold_validation | 1.974025282135699 | 21108 | 0 |
| tespec | modular | auto | gold_validation | 1.134688097925391 | 61988 | 0 |
| fulminate | — | pipeline | gold_validation | 6.057730398140848 | 46744 | 0 |
| fulminate | — | test | gold_validation | 0.04953994712559506 | 1920 | 0 |
| tespec | inline | auto_layout | gold_control | 6.052648445009254 | 550500 | 0 |
| tespec | inline | native | gold_control | 0.3423769259825349 | 21448 | 0 |
| tespec | inline | auto | gold_control | 0.906473085982725 | 65596 | 0 |
| tespec | modular | auto_layout | gold_control | 5.987724032020196 | 550164 | 0 |
| tespec | modular | native | gold_control | 0.3434382419800386 | 21480 | 0 |
| tespec | modular | auto | gold_control | 0.9253751750220545 | 65736 | 0 |
| fulminate | — | pipeline | gold_control | 0.3115902320132591 | 46748 | 0 |
| fulminate | — | test | gold_control | 0.002623396983835846 | 1856 | 0 |

本轮无模型 CLI 调用。原组新证明的入口编辑与单节点证明调整来自本会话，缺少独立作者阶段时间、RSS 和 token 遥测，按未知保存。已测执行、编译、审计、内核及控制的成本均保留。
