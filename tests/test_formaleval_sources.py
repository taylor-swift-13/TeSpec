"""Source pair evidence for FormalEval without checker or compiler dependencies."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.benchmark.formaleval_sources import (
    DEFAULT_ROOT,
    MANIFEST,
    build_index,
    read_problem,
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class SourceIndexTests(unittest.TestCase):
    task = "p905_mirror"
    qcp_spec = "/*@ Require x > 0 Ensure __return == x */"
    cn_spec = "/*@ requires x > 0; ensures return == x; @*/"
    head = "int mirror(int x)"
    prefix = b"# statement\r\n## Problem (HumanEval 905)\r\nExample\r\n"
    helper = "int helper(int x){ return x + 1; }\n"
    body = r"""{ char *s = "/* { */ //"; if (*s == '}') { ++x; } return x + +x; }"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.qcp = self.root / "input/humaneval" / (self.task + ".c")
        self.problem = self.root / "raw/humaneval" / (self.task + ".md")
        self.manifest = self.root / MANIFEST
        self.cn = self.manifest.parent / self.task / (self.task + ".c")
        for f in self.qcp, self.cn, self.problem:
            f.parent.mkdir(parents=True)
        self.problem.write_bytes(self.prefix + b"## Reference Implementation\r\n\xff")
        self.qcp.write_text(
            '// comment with non-ASCII text 示例\n  #include "lib.h"\n'
            + self.helper
            + self.head
            + "\n"
            + self.qcp_spec
            + "/* { */\n"
            + self.body
        )
        self.cn.write_text(self.helper + self.head + self.cn_spec + self.body)
        self.case = {"task": self.task, "files": {}}
        self.write_manifest()

    def write_manifest(self, *alternatives):
        self.case["files"] = {
            f.relative_to(self.cn.parent).as_posix(): sha(f.read_bytes())
            for f in [self.cn, *alternatives]
        }
        self.case["alternatives"] = [
            p.relative_to(self.cn.parent).as_posix() for p in alternatives
        ]
        self.save([self.case])

    def save(self, cases):
        self.manifest.write_text(json.dumps({"backend": "cn", "cases": cases}))

    def test_named_definition_and_source_spans(self):
        self.cn.write_text(
            self.helper
            + "int /* not code */ mirror(\nint x)"
            + self.cn_spec
            + self.body.replace("++x;", "// } hidden\n++x; /*@ assert true; @*/")
        )
        self.write_manifest()
        [row] = build_index(self.root)
        self.assertEqual(read_problem(self.problem).encode(), self.prefix)
        self.assertEqual(row["problem"]["sha256"], sha(self.prefix))
        q, cn = row["qcp"], row["cn"]
        self.assertEqual(q["function"], "mirror")
        self.assertEqual(q["line"], 4)
        text = self.qcp.read_text()
        self.assertEqual(text[q["spec_start"] : q["spec_end"]], self.qcp_spec)
        self.assertEqual(text[q["body_start"] : q["body_end"]], self.body)
        self.assertEqual(q["spec_sha256"], sha(self.qcp_spec.encode()))
        self.assertEqual(cn["spec_sha256"], sha(self.cn_spec.encode()))
        self.assertNotEqual(q["sha256"], cn["sha256"])
        for field in ("function", "signature", "body", "helpers"):
            self.assertTrue(cn["same_" + field])

    def test_explicit_variants_never_replace_primary(self):
        alt = self.cn.parent / "nested/variant.c"
        alt.parent.mkdir()
        alt.write_text(
            "long p905_mirror(int x)" + self.cn_spec + self.body.replace("+ +", "++")
        )
        self.write_manifest(alt)
        [row] = build_index(self.root)
        self.assertTrue(row["cn"]["same_body"])
        [version] = row["alternatives"]
        self.assertEqual(version["sha256"], sha(alt.read_bytes()))
        for field in ("function", "signature", "body", "helpers"):
            self.assertFalse(version["same_" + field])

    def test_helpers_and_literal_contents_checked_separately(self):
        self.cn.write_text(self.head + self.cn_spec + self.body)
        self.write_manifest()
        [row] = build_index(self.root)
        self.assertTrue(row["cn"]["same_body"])
        self.assertFalse(row["cn"]["same_helpers"])
        self.cn.write_text(
            self.helper
            + self.head
            + self.cn_spec
            + self.body.replace("/* { */", "/* } */")
        )
        self.write_manifest()
        [row] = build_index(self.root)
        self.assertFalse(row["cn"]["same_body"])
        self.assertTrue(row["cn"]["same_helpers"])

    def test_qcp_only_and_wrong_problem(self):
        self.save([])
        [row] = build_index(self.root)
        self.assertIsNone(row["cn"])
        self.assertEqual(row["alternatives"], [])
        self.problem.write_text(
            "## Problem (HumanEval 901)\n## Reference Implementation\n"
        )
        with self.assertRaisesRegex(ValueError, "problem number"):
            build_index(self.root)
        self.problem.write_bytes(self.prefix)
        with self.assertRaisesRegex(ValueError, "missing reference boundary"):
            build_index(self.root)

    def test_reject_stale_or_ambiguous_manifest(self):
        self.save([self.case, self.case])
        with self.assertRaisesRegex(ValueError, "duplicate CN task"):
            build_index(self.root)
        self.case["alternatives"] = ["other.c"]
        self.save([self.case])
        with self.assertRaisesRegex(ValueError, "variants"):
            build_index(self.root)
        self.write_manifest()
        self.cn.write_text("modified")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            build_index(self.root)

    def test_reject_missing_or_ambiguous_target(self):
        text = self.qcp.read_text()
        for variant in (
            text.replace("mirror", "different"),
            text + "\nint p905_mirror(int x)" + self.qcp_spec + self.body,
        ):
            self.qcp.write_text(variant)
            with self.assertRaisesRegex(ValueError, "expected one target"):
                build_index(self.root)

    def test_manifest_keys_and_paths_are_unambiguous(self):
        self.manifest.write_text('{"backend":"cn","cases":[],"cases":[]}')
        with self.assertRaisesRegex(ValueError, "duplicate manifest field"):
            build_index(self.root)
        self.case["files"]["../notes.md"] = "0" * 64
        self.save([self.case])
        with self.assertRaisesRegex(ValueError, "invalid CN path"):
            build_index(self.root)

    def test_reject_damaged_annotation_or_body(self):
        text = self.qcp.read_text()
        for bad in (
            text.replace(self.qcp_spec, ""),
            text[:-1],
            text + "/* unterminated",
        ):
            self.qcp.write_text(bad)
            with self.assertRaises(ValueError):
                build_index(self.root)

    @unittest.skipUnless(
        (DEFAULT_ROOT / MANIFEST).is_file(), "external FormalEval not installed"
    )
    def test_snapshot(self):
        rows = build_index()
        self.assertEqual(len(rows), 147)
        self.assertEqual(sum(r["qcp"]["function"] != r["task"] for r in rows), 45)
        pairs = [r["cn"] for r in rows if r["cn"]]
        self.assertEqual(len(pairs), 110)
        self.assertTrue(all(p["same_function"] and p["same_signature"] for p in pairs))
        self.assertEqual(sum(p["same_body"] for p in pairs), 82)
        self.assertEqual(sum(len(r["alternatives"]) for r in rows), 1)
