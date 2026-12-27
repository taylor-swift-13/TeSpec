"""Repeat the declaration experiment without derived predicate summaries.

Replace selected abstract transfer interfaces. Keep the constructor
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


class NoRelations(Invariants):
    def interpret(self, red, record):
        pass


class NoInductive(NoRelations):
    def array_stride(self, name):
        return None


class NoSpatialSummaries(NoInductive):
    def find(self, name):
        return None


class WithoutGround(Terms):
    ground_models = False


class WithoutOrder(Terms):
    order_dependencies = False


class WithoutRelations(Terms):
    analysis = NoRelations

    def __init__(self, *args):
        super().__init__(*args)
        self.invariants = self.analysis(self)


class WithoutInductive(WithoutRelations):
    analysis = NoInductive


class WithoutSpatial(WithoutRelations):
    analysis = NoSpatialSummaries


class WithoutSummaries(WithoutSpatial):
    def dependencies(self, facts):
        # Also disables the exact finite interpretation of recovered folds.
        return []


if __name__ in {"__main__", "__mp_main__"}:
    targets = {
        "--only-ground": WithoutGround,
        "--only-order": WithoutOrder,
        "--only-relations": WithoutRelations,
        "--only-spatial": WithoutSpatial,
        "--only-inductive": WithoutInductive,
    }
    for flag in targets:
        if flag in sys.argv:
            sys.argv.remove(flag)
            os.environ["TESPEC_ABLATE"] = flag
    contract_query.Terms = targets.get(
        os.environ.get("TESPEC_ABLATE"), WithoutSummaries
    )
if __name__ == "__main__":
    main()
