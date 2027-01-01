# 局部蕴含的交叉对照

[上一轮未判定记录](../../../../paper/evidence/joins-reverse.csv)中同时满足 `kind=which_implies` 和 `result=UNKNOWN` 的记录共两条，均为 modular。对每条所在的整个 C 输入，按 A、B、C、D、D、C、B、A 顺序重放。每轮使用一个工作进程，inline 和 modular 都运行。两版 TeSpec 和两版执行器独立切换，输入、运行库和预算不变。

**在 231 上，证明原来的局部蕴含只需要新版 TeSpec，整个输入通过需要同时更新两侧。** 372 在四组均未通过。下表列出两次重复的共同结果，编号为 modular 分支原始 VC 的下标。16 次输入检查的 inline 结果均为 PASS，两路进程退出码均为 0。

| 组合 | TeSpec | 执行器 | 231 未闭合 VC | 231 联合结果 | 372 未闭合 VC | 372 联合结果 |
| --- | --- | --- | --- | --- | --- | --- |
| A | 旧 | 旧 | 0、1、2 | UNKNOWN | 0、3、7、8、9、10、11 | UNKNOWN |
| B | 旧 | 新 | 1、2 | UNKNOWN | 0、3、7、8、9、10、11 | UNKNOWN |
| C | 新 | 旧 | 0 | UNKNOWN | 0、3、7、8、9、10、11 | UNKNOWN |
| D | 新 | 新 | 无 | PASS | 0、3、7、8、9、10、11 | UNKNOWN |

- 231 的第 0 条是蕴含前提的适用性，第 1 条是局部蕴含本身，第 2 条是返回条件。B 只解决第 0 条。C 保留原始 VC 身份，由 Rocq 核验第 1、2 条。D 三条均得到核验。C 和 D 在第 1 条使用相同的证明脚本，分别核验了两份不同的目标。
- 372 的第 8 条是目标局部蕴含。四组的批量证明都留下了这个根，另有五条蕴含和一条返回条件未闭合。尚无反例。
- 两个输入的源码、C main、捕获的入口和执行结果与[上一轮对照表](../../../../regression/qcp-398/joins.csv)相同。本地 VC 的路径和目标文本也未变。切换执行器改变了 Rocq 目标本身，231 的列表参数从全称变量变成捕获的单元素列表，372 的关系参数从全称变量变成了绑定后的关系。因此只在同一执行器内部比较同一命题的证明结果。跨执行器比较的是同一 C 输入下的检查结果。

## 复核

[证据](evidence.json)的 `runs` 保留八轮结果和墙钟时间。每个输入的 `inline`、`modular` 引用 `branches` 中的对应记录。重复记录按内容合并。`target` 为对应根的 Auto 判定，`open` 按 VC 编号列出未闭合目标。记录中的 `goal` 是整份目标文件摘要，`root_sha256` 仅覆盖该根的 Rocq 定义（从 Definition 到句末的点），`local_vc_sha256` 覆盖本地的 kind、path、goal、proof_roots 四个字段。没有调用外部模型。执行期间还有其他工作负载，耗时仅供核查运行记录。

在仓库根目录执行下列命令可复核选样、固定输入、两路状态、内核证书与查询身份。所有对象摘要使用项目的 `digest`。

```sh
python3 - <<'PY'
import csv, json
from pathlib import Path
from tools.benchmark.effect_study import digest, sha
d=json.loads(Path('benchmark/comparison/covers/implications/evidence.json').read_bytes())
ledger=Path('paper/evidence/joins-reverse.csv')
assert sha(ledger)==d['selection_sha256']
picked={r['task']:r for r in csv.DictReader(ledger.open())
        if r['kind']=='which_implies' and r['result']=='UNKNOWN'}
old={r['task']:r for r in csv.DictReader(open('regression/qcp-398/joins.csv'))}
assert picked.keys()==d['inputs'].keys() and len(picked)==2
for t,c in d['inputs'].items():
    assert all(c[k]==old[t][k] for k in ('source_sha256','main_sha256','entry_sha256'))
    assert c['outcome_sha256']==old[t]['after_outcome_sha256']
    assert all(v==picked[t][k] for k,v in c['target'].items())
assert [s['trial'] for s in d['runs']]=='A1 B1 C1 D1 D2 C2 B2 A2'.split()
repeats,goals,local={},{},{}
for s in d['runs']:
    group=s['trial'][0]
    assert repeats.setdefault(group,s['inputs'])==s['inputs']
    assert s['inputs'].keys()==picked.keys()
    for t,x in s['inputs'].items():
        i,m=[d['branches'][x[k]] for k in ('inline','modular')]
        for arm,b in [('inline',i),('modular',m)]:
            assert x[arm]==arm+'-'+digest(b)[:12] and b['returncode']==0
            assert len(b['proofs'])==b['kernel_checked']==b['attempted']-len(b['open'])
        q=m['target']
        assert q['same_identity']==(q['identity']==picked[t]['before_identity'])
        assert q['roots']==picked[t]['roots']
        assert local.setdefault(t,q['local_vc_sha256'])==q['local_vc_sha256']
        key=(t,group in 'BD')
        assert goals.setdefault(key,q['identity'])==q['identity']
        if q['status']=='VALID':
            assert q['certificate']=='KERNEL_CHECKED' and len(q['proof'])==64
        print(s['trial'],t,i['status'],m['status'],x['paired'],q['status'],sorted(map(int,m['open'])))
PY
```

## 重新运行

从 TeSpec `700fe38ca0` 提取两份 `spectest`、`tools` 和 `runtime`，第二份用 `git cat-file blob` 按 `sources.new_blobs` 替换文件。每轮启动前记录两个 Python 目录内所有 `.py` 文件的相对路径到 SHA-256 的映射摘要。执行器分别来自 sac `8f82c0ba` 和 `e3dfd810`。原机为 macOS arm64，Python 3.12.16 和 Coq 8.20.1，实测二进制哈希见 `executors`。Linux 版本可从 `executors` 中的 `linux_blob` 提取，并赋予执行权限。

按[驱动生成步骤](../../../../docs/main-study.md#复跑)准备 QCP 清单，只保留 `id` 在 `inputs` 中的两项，保持原顺序。分别在对应的 TeSpec 目录运行下列命令，路径均为绝对路径，每轮使用新目录。SMT 和 Rocq 每次预算分别为 2 秒和 20 秒，两项均未使用额外逻辑提示，也未触发输入回退。

```sh
PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}" python3 tools/benchmark/main_study.py "$OUT" \
  --qcp "$SELECTED" --binary "$EXE" --runtime "$RUNTIME" \
  --without-hints --callback-fallback --workers 1
```

原始重放结果用 `tools.benchmark.vc_transitions.records` 核验。明确传入 `wanted` 为两题两路的四个 `(suite,task,input,arm)` 键，包含已核验的 VC。`records_sha256` 是每路按编号排序的 `[编号, 记录]` 列表摘要，`instance_sha256` 是联合报告中完整执行实例的摘要。
