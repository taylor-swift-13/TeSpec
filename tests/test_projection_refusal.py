"""Only a located, abort-only quotation failure can cross execution arms."""

import subprocess
import unittest
from pathlib import Path

from spectest.paired_entry import Projection, Refusal


class ProjectionRefusal(unittest.TestCase):
    def refusal(self, context, *, closing="Abort.", reason='Unable to unify "T" with "Z".'):
        projection = Projection((("a",), ("b",)))
        path = Path("Query.v")
        cmd = projection.command(1, "b").replace("Abort.", closing)
        start = cmd.index("tsp_root")
        source = projection.command(0, "a") + cmd
        error = (
            f'File "{path}", line 2, characters {start}-{start + 8}:\n'
            f'Error: In environment\n{context}\n{reason}\n\n'
        )
        failure = subprocess.CalledProcessError(
            1, [], b"ROOT_0\nEND_0\nROOT_1\n", error.encode()
        )
        return projection.refusal(failure, path, source.encode(), 0)

    def test_in_scope_binders_preserve_the_full_diagnostic(self):
        context = "tespecH : 0 <= 8\ntespecH0 : f (3 :: nil) = 3\ntespecE := ?tespecE : Z"
        self.assertEqual(
            self.refusal(context),
            Refusal(1, "In environment " + context.replace("\n", " ")
                    + ' Unable to unify "T" with "Z".'),
        )

    def test_only_generated_contexts_can_qualify(self):
        for context in (
            "", "x : Z", "tespecE := ?tespecE : T", "tespecH : Z\nWarning: unknown",
            "tespecH : Z\nError: Timeout!", "tespecH : Z\n", "tespecH : " + "x" * 300,
        ):
            with self.subTest(context=context):
                self.assertIsNone(self.refusal(context))
        for closing in ("Qed.", "Admitted."):
            self.assertIsNone(self.refusal("tespecH : Z", closing=closing))
        self.assertIsNone(self.refusal("tespecH : Z", reason="Timeout!"))
        self.assertIsNone(self.refusal("tespecH : Z", reason='Unable to unify "T" with "U".'))
