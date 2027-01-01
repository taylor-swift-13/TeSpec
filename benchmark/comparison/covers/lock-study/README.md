# 双路检查中的求解器锁

在同一进程中，inline 与 modular 共用 Z3 默认上下文。A 持锁完成整个自动检查。B 在批量核验正向 Rocq 证明期间释放这把锁，依赖编译和等待另一分支的共享结果也在此期间进行。批次结束或抛出异常后先重新获取锁，再执行后续检查。反证仍受锁保护。两组都关闭额外逻辑提示，SMT 和 Rocq 超时分别固定为 2 秒和 20 秒。

| 轮次 | 墙钟秒 | 用户 CPU 秒 | 系统 CPU 秒 | 联合通过 | 内核核验的 VC |
| --- | ---: | ---: | ---: | ---: | ---: |
| A1 | 55.19 | 47.64 | 8.16 | 8 | 65 |
| B1 | 37.25 | 46.59 | 7.15 | 8 | 65 |
| B2 | 39.31 | 47.73 | 8.32 | 8 | 65 |
| A2 | 51.90 | 45.24 | 7.26 | 8 | 65 |

每轮新建进程，单个工作进程依次运行五个作业，每个作业的两个分支并发。墙钟中位数从 53.545 秒降至 38.280 秒，减少 28.5%。含子进程的 CPU 中位数从 54.150 秒升至 54.895 秒，增加 1.4%。样本限定在双路都有证明工作的通过作业，每组只测两次，不能据此估计全部输入的加速比。

## 从发布记录复核

从[上一轮 FormalEval 记录](../../../formaleval/joins.csv)选取所有输入首轮都通过、作业用时在 9 至 22 秒之间（含端点）的题。每路扣除入口匹配后须超过 3 秒且至少尝试一条 VC。这 60 个作业的尝试数均等于各路内核核验数。取两路计数中较大者，至少 5 条的 7 题中取前 2 题，其余 53 题中取前 3 题。两组均按题名 UTF-8 字节的 SHA-256 升序排列，保留选中题的全部输入。

[压缩证据](evidence.json)中 `clock_screen_seconds` 依次记录 inline、modular 的分支用时减去入口匹配用时。每轮分别核验原始 VC 文件、证明脚本和证据文件的 SHA-256，要求所有 VC 均为 `VALID` 和 `KERNEL_CHECKED`，两路入口相同、执行完整、两路通过。逐一比对四轮的 `calls` 后只保留一份。`instance_sha256` 覆盖整个执行实例，包括实际返回值和终态。`evidence_sha256` 覆盖按分支和 VC 编号排序的记录列表，每条按顺序包含分支、编号、状态、证书类型、目标文件摘要、证明根列表、假设摘要、输入摘要及证明脚本摘要。对象摘要取下例中的 `digest`。原始报告另存，摘要可用于核对重放结果。

在完整 Git 仓库根目录运行以下片段，核对选样、入口、VC 数量、四轮比对摘要和耗时。设置 `STUDY` 后可接着复跑。

```sh
export STUDY=benchmark/comparison/covers/lock-study
python3 - <<'PY'
import csv, hashlib, json, os, statistics
from pathlib import Path
sha = lambda b: hashlib.sha256(b).hexdigest()
digest = lambda x: sha(json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode())
d = json.loads((Path(os.environ['STUDY'])/'evidence.json').read_bytes())
jobs = {}
for r in csv.DictReader(open('benchmark/formaleval/joins.csv')):
    jobs.setdefault(r['task'], []).append(r)
counts = {}
for task, rows in jobs.items():
    t = sum(float(r['after_job_seconds'] or 0) for r in rows)
    if 9 <= t <= 22 and all(r['after_paired']=='PASS' for r in rows):
        counts[task] = [sum(int(r['after_'+a+'_kernel_vcs']) for r in rows) for a in ('inline','modular')]
assert counts.keys() == d['clock_screen_seconds'].keys()
pool = sorted((k for k in counts if min(counts[k]) and min(d['clock_screen_seconds'][k])>3),
              key=lambda k: sha(k.encode()))
picked = [k for k in pool if max(counts[k])>=5][:2] + [k for k in pool if max(counts[k])<5][:3]
rows = {(k,r['input']):r for k in picked for r in jobs[k]}
for c in d['calls']:
    r = rows.pop((c['task'],c['id']))
    assert all(c[f]==r[f] for f in ('source_sha256','main_sha256','entry_sha256'))
    assert all(c[a+'_vcs']==int(r['after_'+a+'_kernel_vcs']) for a in ('inline','modular'))
assert not rows and len(d['calls'])==8 and sum(c['inline_vcs']+c['modular_vcs'] for c in d['calls'])==65
assert [s['run'] for s in d['samples']]==['A1','B1','B2','A2']
assert all(s['calls_sha256']==digest(d['calls']) for s in d['samples'])
for arm in 'AB':
    runs = [s for s in d['samples'] if s['run'].startswith(arm)]
    print(arm, statistics.median(s['real'] for s in runs), statistics.median(s['user']+s['sys'] for s in runs))
PY
```

## 用两个 Git 文件重建实验组

A 来自 TeSpec `700fe38ca0`。逐文件比对 `spectest`、`tools` 和 `runtime` 的 4,089 个普通文件，排除 `__pycache__`，A 与该提交相同。B 仅替换两个锁相关文件，使用证据中固定的 Git 对象。下面的步骤从 A 提取两份临时副本，核对每份目录的内容摘要，并按原清单顺序选取 C 输入。

先按[驱动生成步骤](../../../../docs/main-study.md#复跑)准备 FormalEval 的 `FE` 清单。`EXE` 和 `RUNTIME` 分别指向同平台执行器和 QCIP 运行库，三个变量均为绝对路径。测量平台为 Apple M5 Pro、macOS arm64、Python 3.12.16 和 Coq 8.20.1。实际运行的 macOS 执行器来自 sac `8f82c0ba`，对应的 Linux 二进制在 A 提交中。环境摘要见 `environment`。更换平台时需在同一环境下重测两组。

```sh
set -eu
export FE EXE RUNTIME
export TESPEC_TEST_EXECUTOR="$EXE" SAC_SYMEXEC="$EXE" PYTHONFAULTHANDLER=1
export DEST="$(mktemp -d)"
python3 - <<'PY'
import hashlib, json, os, subprocess
from pathlib import Path
d = json.loads((Path(os.environ['STUDY'])/'evidence.json').read_bytes())
s, root = d['sources'], Path(os.environ['DEST'])
sha = lambda b: hashlib.sha256(b).hexdigest()
for arm in 'AB':
    target = root/arm
    target.mkdir()
    archive = subprocess.check_output(['git','archive',s['commit'],*s['roots']])
    subprocess.run(['tar','-xf','-','-C',str(target)],input=archive,check=True)
    if arm=='B':
        for path, blob in s['B_blobs'].items():
            data = subprocess.check_output(['git','cat-file','blob',blob])
            (target/path).write_bytes(data)
    files = {str(p.relative_to(target)):sha(p.read_bytes()) for p in target.rglob('*') if p.is_file()}
    assert len(files)==s['files']
    assert sha(json.dumps(files,sort_keys=True,separators=(',',':')).encode())==s[arm+'_sha256']
wanted = {(r['task'],r['id']):r['main_sha256'] for r in d['calls']}
sample = [r for r in json.loads(Path(os.environ['FE']).read_bytes()) if (r['task'],r['id']) in wanted]
assert len(sample)==8 and {(r['task'],r['id']):sha(Path(r['main']).read_bytes()) for r in sample}==wanted
(root/'sample.json').write_text(json.dumps(sample))
PY
for trial in A1 B1 B2 A2; do
  (cd "$DEST/${trial%?}"
   export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
   /usr/bin/time -p python3 tools/benchmark/main_study.py "$DEST/$trial" \
      --fe "$DEST/sample.json" --binary "$EXE" --runtime "$RUNTIME" \
      --without-hints --callback-fallback --workers 1) >"$DEST/$trial.log" 2>&1
done
```
