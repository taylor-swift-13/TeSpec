"""Audit 16 archived algorithm pairs independently, then replay declaration queries."""

import argparse
import json
import sys
from copy import deepcopy
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.contract_regression import check
from tools.contract_review import binding, difference

SORT = {819, 820, 821, 976}
IDS = SORT | {456, 480, 573, 575, 580, 586, 589, 591, 594, 612, 613, 614}


def arrays(i, w, pointers, final):
    """Consume each byte exactly once, including both fields of every point."""
    a = w["args"].copy()
    n = a.get("n", a.get("numsSize", 0))
    sizes = {"pts": 2 * n, "coords": 2 * n, "pivot_idx": 1, "returnSize": 1}
    if i == 573:
        sizes.update(coins=a["coinsSize"], dp=a["amount"] + 1)
    elif i == 589:
        sizes["st"] = n * a["K"]
    elif i == 591:
        sizes["out"] = n - a["k"] + 1
    elif i == 612:
        sizes["heap"] = n + 1
    if final and i in SORT:
        a["nums"] = w["return_value"]
    cells = dict(w["final_bytes" if final else "initial_bytes"])
    data = {}
    for k in pointers:
        assert a[k] % 4 == 0
        data[k] = []
        for j in range(sizes.get(k, n)):
            raw = [cells.pop(a[k] + 4 * j + t) for t in range(4)]
            if not final and k == "returnSize" and raw == [None] * 4:
                data[k].append(None)
            else:
                data[k].append(int.from_bytes(bytes(raw), "big", signed=True))
    assert not cells
    return data


def heap(xs):
    return (not xs or max(xs) == xs[0]) and all(
        xs[(j - 1) // 2] >= xs[j] for j in range(1, len(xs))
    )


def verify(i, w, pointers):
    """Finite mathematical checks only for the archived observations."""
    a, v, r = w["args"], w["values"], w["return_value"]
    n = a.get("n", a.get("numsSize"))
    x, y = arrays(i, w, pointers, False), arrays(i, w, pointers, True)
    assert (r is None) == (i in {589, 591, 612, 613})
    if i in {456, 480, 575, 586, 594}:
        assert 1 <= n <= 50000
        if i in {575, 586}:
            before, after = x["arr"], y["arr"]
            assert before == v["l"]
        else:
            k = "coords" if i == 594 else "pts"
            before, after = (list(zip(z[k][::2], z[k][1::2])) for z in (x, y))
            ctor = "pair" if i == 594 else "Build_point"
            assert v["pts_l"] == [{"ctor": ctor, "args": list(p)} for p in before]
            assert all(abs(t) <= 10000 for t in x[k] + y[k])
            if i == 594:
                assert x[k] == v["flat"] and (a["gx"], a["gy"]) == (0, 0)
                # On this ray lexicographic order agrees with PolarCmpResult.
                assert all(u == t >= 0 for u, t in before + after)
        assert sorted(before) == sorted(after)
        if i == 480:
            p = y["pivot_idx"][0]
            assert x["pivot_idx"] == [v["pivot0"]] and 0 <= v["pivot0"] < n
            assert 0 <= p < r <= n and len(set(after[:r])) == r
            assert set(after[:r]) == set(before) and after[p] == min(before)
        else:
            assert a["low"] == 0 <= r <= a["high"] == n - 1
            assert all(t <= after[r] for t in after[:r])
            right = after[r + 1 :]
            assert all(after[r] <= t for t in right)
            assert i == 575 or after[r] not in right
    elif i == 573:
        assert a["coinsSize"] == 0 and x["coins"] == v["coins_l"] == y["coins"] == []
        assert 0 <= a["amount"] <= 100000 and r == 0
        assert [k for k, t in enumerate(y["dp"]) if t != 0] == [0]
    elif i == 580:
        assert 0 <= n <= 100000 and x["nums"] == v["l"] == y["nums"]
        assert x["tails"] == v["tails_l"]
        subseqs = (s for k in range(n + 1) for s in combinations(v["l"], k))
        assert r == max(len(s) for s in subseqs if list(s) == sorted(s))
    elif i == 589:
        width = a["K"]
        assert 1 <= width <= 30 and 1 <= n <= 100000
        assert n < 2**width and n * width <= 1000000
        assert x["arr"] == v["l"] == y["arr"] and x["st"] == v["st0"]
        for j in range(width):
            for h in range(n + 1 - 2**j):
                assert y["st"][h * width + j] == max(x["arr"][h : h + 2**j])
    elif i == 591:
        k = a["k"]
        assert 1 <= k <= n <= 100000 and x["nums"] == v["l"] == y["nums"]
        assert x["q"] == v["q0"] and all(abs(t) <= 10000 for t in v["l"])
        assert y["out"] == [max(v["l"][h : h + k]) for h in range(n - k + 1)]
    elif i in {612, 613, 614}:
        before, after = x["heap"], y["heap"]
        assert before == v["l"] and sorted(before) == sorted(after)
        assert 1 <= len(before) <= 100000
        if i == 612:
            assert heap(before[:n]) and before[n] == a["x"]
        if i == 614:
            assert heap(before) and r == before[0] == after[-1]
        assert heap(after[:-1] if i == 614 else after)
    else:
        assert i in SORT and 1 <= n <= 50000 and x["nums"] == v["l"]
        assert y["nums"] == sorted(v["l"]) and y["returnSize"] == [n]
    return {"initial": x, "final": y, "result": r}


def cells(base, values):
    return [
        {"address": base + 4 * j, "type": "int", "value": t}
        for j, t in enumerate(values)
    ]


def controls():
    for label, ret, base, ys, n in [
        ("same", 4096, 4096, [1, 2], 2),
        ("moved", 8192, 8192, [1, 2], 2),
        ("base", 4096, 8192, [1, 2], 2),
        ("order", 4096, 4096, [2, 1], 2),
        ("size", 4096, 4096, [1, 2], 1),
        ("value", 4096, 4096, [1, 3], 2),
    ]:
        yield {
            "id": label,
            "args": {"nums": 4096, "numsSize": 2, "returnSize": 4104},
            "values": {"l": [2, 1]},
            "memory": cells(4096, [2, 1, 0]),
            "outcome": {"return": ret, "memory": cells(base, ys) + cells(4104, [n])},
        }


def replay(path, job, binds, strict=False):
    for b in binds:
        allowed = b["id"] in {"A", "B", "same", "moved"}
        if strict:
            allowed &= b["outcome"]["return"] == b["args"]["nums"]
        b["expect"] = "admit" if allowed else "reject"
    rows = check(dict(job, binds=binds), path)
    for b, row in zip(binds, rows, strict=True):
        expected = "ADMITTED" if b["expect"] == "admit" else "REJECTED"
        assert row["id"] == b["id"] and row["entry"] == "SAT"
        assert row["relation"] == expected, (path, b["id"], row["reason"])
    return {row["id"]: row["relation"] for row in rows}


def review(i, pair, src, dst):
    job = json.loads((src / "job.json").read_bytes())
    c = json.loads((src / "contracts/unbound/frontend.json").read_bytes())["contract"]
    pointers = [b["name"] for b in c["args"] if b["layout"]["kind"] == "pointer"]
    assert job["query"] == "contract" and job["function"] == c["function"]
    difference(*pair)
    obs = [verify(i, w, pointers) for w in pair]
    delta = 4096 - min(
        p for w in pair for k in ("initial_bytes", "final_bytes") for p, _ in w[k]
    )
    binds = []
    for name, w in zip("AB", deepcopy(pair), strict=True):
        for k in pointers:
            w["args"][k] += delta
        if i in SORT:
            w["return_value"] += delta
        for k in ("initial_bytes", "final_bytes"):
            for cell in w[k]:
                cell[0] += delta
        binds.append(dict(binding(w, c), id=name))
    result = {"args": pair[0]["args"], "observations": obs, "shift": delta}
    if i not in SORT:
        result["original"] = replay(dst / "original", job, binds)
        return result

    binds.extend(controls())
    text = Path(job["source"]).read_text()
    prefix, marker, tail = text.partition("Ensure exists l1, ")
    assert marker and "*/" in tail
    dst.mkdir(parents=True)
    for kind, extra in [("original", ""), ("in_place", "__return == nums@pre && ")]:
        source = dst / (kind + ".c")
        source.write_text(prefix + marker + extra + tail.split("*/")[0] + "*/;\n")
        trial = dict(job, source=str(source))
        result[kind] = replay(dst / kind, trial, binds, bool(extra))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("this audit requires Python assertions")
    out = args.out.resolve()
    out.mkdir(parents=True)
    archive = ROOT / "regression/qcp-398/variations.json"
    pairs = json.loads(archive.read_bytes())["unbound"]
    results = {}
    for i in sorted(IDS):
        key = str(i)
        results[key] = review(i, pairs[key], args.base / key, out / key)
    (out / "review.json").write_text(json.dumps(results, indent=2) + "\n")
    moved = sum(
        results[str(i)]["in_place"][k] == "REJECTED" for i in SORT for k in "AB"
    )
    assert moved == 7
    print(f"{len(results)} pairs checked. In-place sorting excluded {moved}/8 exits.")
