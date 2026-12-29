"""Minimal synthetic translation units for the opt-in generated C pass."""

import unittest

from tools.benchmark.fulminate_codegen import repair

START = "#define __CN_INSTRUMENT\n"


def generated(body, formal="void", extra=""):
    return (
        START
        + f"""
int client({formal})
{{
  /* EXECUTABLE CN PRECONDITION */
  int __cn_ret;
  cn_bump_frame_id frame = cn_bump_get_frame_id();
  cn_integer* limit_cn = (cn_integer*) load_arg_from_ghost_frame(0);
  {extra}
  /* C OWNERSHIP */
  {body}
  /* EXECUTABLE CN POSTCONDITION */
  return __cn_ret;
}}
"""
    )


class CodeGenerationTests(unittest.TestCase):
    def test_tag_renaming_preserves_positions_and_literals(self):
        text = (
            START
            + """enum CN_GHOST_ENUM { VALID, PAIR_ NUMBER_, EMPTY };
enum CN_GHOST_ENUM ghost_spec = PAIR_ NUMBER_;
push_ghost_frame(PAIR_ NUMBER_, 1);
char *msg = "PAIR_ NUMBER_";
"""
        )
        out, edits = repair(text)
        self.assertEqual(
            out, text.replace("PAIR_ NUMBER_", "CN_GHOST_REPAIRED_TAG_1", 3)
        )
        self.assertEqual([e["kind"] for e in edits], ["ghost_tag"] * 3)
        self.assertEqual(repair(out), (out, []))

    def test_ambiguous_tag_is_not_renamed(self):
        base = START + "enum CN_GHOST_ENUM { A B };\n"
        for suffix in ("int CN_GHOST_REPAIRED_TAG_0;", "x = A B;"):
            self.assertEqual(repair(base + suffix), (base + suffix, []))
        unmarked = "enum CN_GHOST_ENUM { A B };\n"
        self.assertEqual(repair(unmarked), (unmarked, []))

    def test_only_explicit_ghost_slot(self):
        call = "add_arg_to_ghost_frame(3, limit);"
        text = generated("x->limit = 1; /* limit */\n  " + call)
        out, [change] = repair(text)
        self.assertEqual(out, text.replace(", limit);", ", limit_cn);"))
        self.assertEqual(change["kind"], "ghost_actual")
        self.assertEqual(text[change["start"] : change["end"]], "limit")
        for other in (
            generated(call, "int limit"),
            generated("int limit; " + call),
            generated(call, extra="cn_integer* limit_cn;"),
            generated("f(limit); " + call),
        ):
            self.assertEqual(repair(other), (other, []))

    def test_named_let_forwarded_to_a_projection(self):
        text = generated(
            "add_arg_to_ghost_frame(2, (cn_integer*) cn_map_get_cn_integer(xs, key));",
            extra="cn_map* xs_cn; xs_cn = derive(limit_cn);",
        )
        self.assertEqual(repair(text)[0], text.replace("(xs, key)", "(xs_cn, key)"))

    def test_loop_registration_and_nested_invariant(self):
        reg = (
            "c_add_to_ghost_state((&p), sizeof(unsigned int), get_cn_stack_depth()), 4"
        )
        get = "owned_unsigned_int(p_addr_cn, LOOP, owned)"
        text = START + f"for (unsigned int p = {reg}; ({get}, p < 5); p++) {{ {get}; }}"
        out, edits = repair(text)
        self.assertEqual(
            out,
            text.replace(reg, "(" + reg + ")").replace(
                "p_addr_cn", "convert_to_cn_pointer((&p))"
            ),
        )
        self.assertEqual(len(edits), 3)
        for other in (
            text.replace("(&p)", "(&q)"),
            text.replace("LOOP", "POST"),
            text + " cn_pointer* p_addr_cn;",
        ):
            self.assertEqual(repair(other), (other, []))


if __name__ == "__main__":
    unittest.main()
