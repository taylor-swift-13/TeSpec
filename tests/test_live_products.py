"""A caller snapshot supplies a type, not an immutable view of mutable data."""

import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.test_scoped_calls import BINARY

SOURCE = """struct Packet { int alpha; int beta; int gamma; };
/*@ Extern Coq Record Datum {
 a : Z;
 b : Z;
 c : Z;
} */
/*@ Extern Coq (nil : {A} -> list A)
               (cons : {A} -> A -> list A -> list A)
               (Zlength : {A} -> list A -> Z)
               (mkD : Z -> Z -> Z -> Datum)
               (AbstractBlock : Z -> Z -> list Datum -> Assertion)
 */
static int inspect(struct Packet *p, int len)
/*@ With (items : list Datum)
    Require Zlength(items) == len && AbstractBlock(p, len, items)
    Ensure __return == len && AbstractBlock(p, len, items)
*/
{
    return len;
}
int relay(struct Packet *src)
/*@ __tespec_bound With (orig : list Datum)
    Require src == 4096 &&
            orig == cons(mkD(7,8,9),cons(mkD(1,2,3),nil)) &&
            data_at(field_addr(4096,Packet,alpha),int,7) *
            data_at(field_addr(4096,Packet,beta),int,8) *
            data_at(field_addr(4096,Packet,gamma),int,9) *
            data_at(4108,int,1) * data_at(4112,int,2) * data_at(4116,int,3)
    Ensure __return == 1 &&
            data_at(field_addr(4096,Packet,alpha),int,5) *
            data_at(field_addr(4096,Packet,beta),int,8) *
            data_at(field_addr(4096,Packet,gamma),int,9) *
            data_at(4108,int,1) * data_at(4112,int,2) * data_at(4116,int,3)
*/
{
    src->alpha = 5;
    return inspect(src, 1);
}
"""
CELLS = "4096:I32:7,4100:I32:8,4104:I32:9,4108:I32:1,4112:I32:2,4116:I32:3"


class LiveProducts(unittest.TestCase):
    def invoke(self, source=SOURCE, memory=CELLS):
        with TemporaryDirectory() as tmp:
            Path(tmp, "sample.c").write_text(source)
            reply = subprocess.run(
                [
                    str(BINARY),
                    "--arch=32",
                    "--input-file=sample.c",
                    "--full-auto",
                    "--Json-output",
                    "--no-strategy-gen",
                    "--coq-output-dir",
                    "vc",
                    "--no-logic-path",
                    "--disable-solver-info",
                    "--no-exec-info",
                    "--function",
                    "relay",
                    "--concrete-bindings",
                    "--execution-strategy",
                    "inline",
                    "--call-vc",
                    "--invariant-vc",
                    "--concrete-instance",
                    "--emit-residual-vc",
                    "--entry-cells",
                    memory,
                    "--spec",
                    "__tespec_bound",
                ],
                cwd=tmp,
                capture_output=True,
                timeout=15,
                check=False,
            )
            self.assertEqual(reply.returncode, 0, reply.stderr)
            case = json.loads(reply.stdout)["spec_test"]
            self.assertEqual(case["overall"], "UNKNOWN")
            (guard,) = [v for v in case["vc_results"] if v.get("binding_guard")]
            self.assertEqual(guard["status"], "UNKNOWN")
            self.assertTrue(guard["proof_roots"])
            return guard["goal"].partition("SEP[")[2]

    def test_only_current_records_and_exact_frame(self):
        demand = self.invoke()
        self.assertIn(
            "AbstractBlock (src, 1, cons{Datum}(mkD(5, 8, 9), nil{Datum}))", demand
        )
        self.assertEqual(demand.count("store("), 3)
        self.assertIn("store(4108, 1,", demand)
        self.assertIn("store(4116, 3,", demand)
        demand = self.invoke(SOURCE.replace("inspect(src, 1)", "inspect(src, 0)"))
        self.assertIn("AbstractBlock (src, 0, nil{Datum})", demand)
        self.assertEqual(demand.count("store("), 6)

    def test_subinterval(self):
        src = SOURCE.replace("Z -> Z -> list Datum", "Z -> Z -> Z -> list Datum")
        demand = self.invoke(
            src.replace("AbstractBlock(p, len, items)", "AbstractBlock(p, 1, 2, items)")
        )
        self.assertIn(
            "AbstractBlock (src, 1, 2, cons{Datum}(mkD(1, 2, 3), nil{Datum}))", demand
        )
        self.assertIn("store(&(4096->alpha), 5,", demand)
        self.assertNotIn("store(4108", demand)

    def test_no_candidate_from_incomplete_or_mistyped_cells(self):
        bad = SOURCE.replace("Packet,beta),int,8", "Packet,beta),unsigned int,8")
        incomplete = SOURCE.replace(
            "data_at(field_addr(4096,Packet,beta),int,8)",
            "undef_data_at(field_addr(4096,Packet,beta),int)",
        )
        for source, memory in [
            (bad, CELLS.replace("4100:I32", "4100:U32")),
            (incomplete, CELLS.replace("4100:I32:8,", "")),
            (SOURCE.replace("inspect(src, 1)", "inspect(src, 3)"), CELLS),
        ]:
            with self.subTest(memory=memory):
                self.assertNotIn("mkD(5, 8, 9)", self.invoke(source, memory))
