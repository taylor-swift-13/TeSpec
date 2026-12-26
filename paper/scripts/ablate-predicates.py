"""Repeat the declaration experiment without derived predicate summaries.

Replace only the two abstract transfer interfaces. Keep the constructor
compiler, global symbols, primitive SMT theories, search and budgets fixed.
The harness is loaded by every worker under both spawn and fork.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from spectest import contract_query
from spectest.contract_invariants import Invariants
from spectest.contract_terms import Terms
from tools.contract_regression import main


class NoSpatialSummaries(Invariants):
    def find(self, name):
        return None


class WithoutSpatial(Terms):
    def __init__(self, *args):
        super().__init__(*args)
        self.invariants = NoSpatialSummaries(self)


class WithoutSummaries(WithoutSpatial):
    def dependencies(self, facts):
        # Also disables the exact finite interpretation of recovered folds.
        return []


if __name__ in {"__main__", "__mp_main__"}:
    if "--only-spatial" in sys.argv:
        sys.argv.remove("--only-spatial")
        os.environ["TESPEC_ABLATE_ONLY_SPATIAL"] = "1"
    contract_query.Terms = (
        WithoutSpatial
        if os.environ.get("TESPEC_ABLATE_ONLY_SPATIAL") == "1"
        else WithoutSummaries
    )
if __name__ == "__main__":
    main()
