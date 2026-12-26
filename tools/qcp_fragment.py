"""Independently repeat the Auto backend's admission and query replay."""

import json
import sys
from collections import Counter
from pathlib import Path

from spectest.auto_support import _direct, assess, check_linear

__all__ = ["_direct", "audit", "check_linear"]


def audit(case, timeout_ms=2000):
    info = assess(case, timeout_ms)
    return info["fragment"] or info["reason"], Counter(info["replay"])


if __name__ == "__main__":
    for filename in sys.argv[1:]:
        for item in json.loads(Path(filename).read_bytes())["results"]:
            print(
                json.dumps({"report": filename, "id": item.get("id"), **assess(item)})
            )
