"""Replay the definition loader with only the syntax cache switched on and off.

Consume every emitted per-arm original goal from the C driver study, in
manifest order. The clock covers definitions_for including its integrity
checks. Hashing the resulting environments and reading the reports are
outside the measured interval. No proof or decision is reused.
"""

import argparse
import json
import sys
from collections import Counter
from dataclasses import asdict, is_dataclass
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import monotonic, process_time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from spectest import auto_definitions as definitions
from spectest.heap_encoding import Unsupported
from tools.benchmark.effect_study import check, read, sha
from tools.benchmark.vc_transitions import cases


def encode(obj):
    if is_dataclass(obj):
        return asdict(obj)
    if isinstance(obj, frozenset):
        return sorted(obj)
    if isinstance(obj, bytes):
        return {"bytes_sha256": sha256(obj).hexdigest()}
    raise TypeError(type(obj))


def signature(value):
    return sha256(
        json.dumps(value, sort_keys=True, default=encode).encode()
    ).hexdigest()


def measure(workload, enabled):
    original = definitions._module_syntax
    capacity = original.cache_parameters()["maxsize"] if enabled else 0
    parser = lru_cache(maxsize=capacity)(original.__wrapped__)
    wall = cpu = 0.0
    results = []
    with patch.object(definitions, "_module_syntax", parser):
        for key, vc in workload:
            start, before = monotonic(), process_time()
            try:
                output = definitions.definitions_for({"vc": vc})
                status = "resolved"
            except Unsupported as error:
                output = str(error)
                status = "refused"
            cpu += process_time() - before
            wall += monotonic() - start
            results.append(
                (key, vc["immutable_sha256"]["goal"], status, signature(output))
            )
    info = parser.cache_info()
    return {
        "capacity": capacity,
        "parses": info.misses,
        "hits": info.hits,
        "wall_seconds": round(wall, 6),
        "cpu_seconds": round(cpu, 6),
        "contexts_sha256": signature(results),
        "loads": dict(Counter(r[2] for r in results)),
    }


def summarize(samples):
    check(len(samples) == 4, "repetitions")
    off, on, on2, off2 = samples
    check(off["capacity"] == off2["capacity"] == 0, "disabled")
    check(on["capacity"] == on2["capacity"] > 0, "enabled")
    check(off["hits"] == off2["hits"] == 0, "cold cache")
    for item in samples:
        check(item["loads"] == off["loads"], "changed loader outcomes")
        check(item["contexts_sha256"] == off["contexts_sha256"], "changed definitions")
        check(item["parses"] + item["hits"] == off["parses"], "different workload")
    check(on["hits"] == on2["hits"], "unstable cache")
    return {
        label: {
            key: median([x[key], y[key]])
            for key in ("parses", "hits", "wall_seconds", "cpu_seconds")
        }
        for label, x, y in (("disabled", off, off2), ("enabled", on, on2))
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    inputs = []
    for key, _, case in cases(args.study):
        vc = case.get("vc", {})
        if vc.get("files", {}).get("goal") and vc.get("immutable_sha256", {}).get(
            "goal"
        ):
            inputs.append((key, vc))
    check(inputs, "no goals")
    samples = [measure(inputs, enabled) for enabled in (False, True, True, False)]
    result = {
        "schema": "tespec-definition-reuse/v1",
        "binary_sha256": read(args.study / "run.json")["binary_sha256"],
        "loader_sha256": sha(Path(definitions.__file__)),
        "requests": len(inputs),
        "samples": samples,
        "summary": summarize(samples),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as f:
        json.dump(result, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
