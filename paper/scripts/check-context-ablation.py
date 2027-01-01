"""Check AB/BA evidence and write a per-group summary using only the CSVs."""

import csv
import io
import re
import argparse
from collections import defaultdict
from pathlib import Path

KEYS = ("suite", "task", "input", "branch", "mode", "kind")
ORDERS = ("AB", "BA")
HASH = re.compile(r"[0-9a-f]{64}")


def key(row):
    return tuple(row[k] for k in KEYS)


def load(folder, name):
    with (folder / (name + ".csv")).open() as f:
        return list(csv.DictReader(f))


def verify(folder, write=False):
    cohort, trials, roots = (load(folder, k) for k in ("cohort", "trials", "roots"))
    members = {key(row): row for row in cohort}
    assert len(members) == len(cohort)
    attempts = defaultdict(list)
    grouped = defaultdict(lambda: defaultdict(dict))
    cases = defaultdict(list)
    for row in roots:
        group, order, arm = key(row), row["order"], row["arm"]
        case = (group, order, arm)
        assert order in ORDERS and arm in "AB" and row["result"] in ("VALID", "UNKNOWN")
        assert HASH.fullmatch(row["goal_sha256"]) and row["goal_sha256"] == members[group]["goal_sha256"]
        assert row["audit"] in ("open", "checked", "no_object", "not_started")
        assert (row["audit"] == "checked") == (row["result"] == "VALID")
        assert (row["audit"] in ("checked", "open")) == bool(row["compiler_sha256"])
        assert not row["assumptions"] or row["audit"] == "checked"
        if row["assumptions"]:
            assert all(re.fullmatch(r"[A-Za-z_][A-Za-z_0-9'.]*", n)
                       for n in row["assumptions"].split("|"))
        for name in ("program_sha256", "normalized_sha256", "compiler_sha256"):
            assert not row[name] or HASH.fullmatch(row[name])
        assert (row["audit"] == "not_started") == (not row["program_sha256"])
        assert bool(row["program_sha256"]) == bool(row["normalized_sha256"])
        if row["program_sha256"]:
            same = row["program_sha256"] == row["normalized_sha256"]
            assert same == (arm == "B" or int(row["projected_sites"]) == 0)
        cases[case].append(row)
        by_id = grouped[group][row["vc"]]
        assert (order, arm) not in by_id
        by_id[order, arm] = row
    assert set(members) == set(grouped)
    status = {}
    for row in trials:
        group, order, arm = key(row), row["order"], row["arm"]
        case = (group, order, arm)
        observations = cases[case]
        assert case not in status and row["budget_ms"] == "20000"
        status[case] = row
        attempts[group].append((order, arm))
        assert len(observations) == int(row["vcs"]) == int(members[group]["vcs"])
        assert sum(r["before"] == "UNKNOWN" for r in observations) == int(members[group]["original_unknown"])
        assert sum(r["result"] == "VALID" for r in observations) == int(row["valid"])
        assert sum(r["result"] == "UNKNOWN" for r in observations) == int(row["unknown"])
        assert sum(r["audit"] in ("checked", "open") for r in observations) == int(row["audited"])
        assert sum(r["before"] == "UNKNOWN" and r["result"] == "VALID"
                   for r in observations) == int(row["recovered"])
        assert sum(r["before"] == "VALID" and r["result"] == "UNKNOWN"
                   for r in observations) == int(row["lost"])
    assert set(attempts) == set(grouped)
    summary = []
    for group, ids in grouped.items():
        assert attempts[group] == [(o, a) for o in ORDERS for a in o]
        common = gain = lost = unstable = exposed = 0
        for by_id in ids.values():
            assert len(by_id) == 4
            observations = list(by_id.values())
            for field in ("root", "before", "goal_sha256", "normalized_sha256",
                          "compiler_sha256"):
                assert len({r[field] for r in observations if r[field]}) <= 1
            assert len({r["assumptions"] for r in observations if r["result"] == "VALID"}) <= 1
            for arm in "AB":
                assert len({by_id[o, arm]["program_sha256"] for o in ORDERS
                            if by_id[o, arm]["program_sha256"]}) <= 1
            exposed += all(int(r["projected_sites"]) > 0 for r in observations)
            a, b = ({by_id[o, arm]["result"] for o in ORDERS} for arm in "AB")
            unstable += len(a) != 1 or len(b) != 1
            common += a == b == {"VALID"}
            gain += a == {"UNKNOWN"} and b == {"VALID"}
            lost += a == {"VALID"} and b == {"UNKNOWN"}
        result = dict(zip(KEYS, group))
        result.update(vcs=len(ids), source_site_all_four=exposed, always_valid=common,
                      repeated_gain=gain, repeated_loss=lost, unstable=unstable)
        for arm in "AB":
            for o in ORDERS:
                s = status[group, o, arm]
                for metric in ("valid", "audited", "wall_seconds"):
                    result[f"{arm}_{o}_{metric}"] = s[metric]
        summary.append(result)
    with io.StringIO(newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(summary)
        expected = f.getvalue().encode()
    target = folder / "summary.csv"
    if write:
        target.write_bytes(expected)
    elif target.read_bytes() != expected:
        raise ValueError("Published context summary does not match the trials")
    print("groups", len(summary), "trials", len(trials), "root observations", len(roots))
    for arm in "AB":
        rows = [row for row in trials if row["arm"] == arm]
        print(arm, "valid", sum(int(r["valid"]) for r in rows),
              "audited", sum(int(r["audited"]) for r in rows),
              "seconds", round(sum(float(r["wall_seconds"]) for r in rows), 3))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run the evidence checks without -O")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?",
                        default=Path(__file__).resolve().parents[1] / "evidence/conditions-context")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    verify(args.folder, args.write)
