"""Visible declarations are reordered, never invented or discharged."""
import unittest

from spectest.lemma_index import applied_symbols, ranked


class LemmaIndexTests(unittest.TestCase):
    def test_applied_symbols_excludes_types_and_strings(self):
        terms = '''R{seq(I),map{K,V}}(g (x), M.step'{A}(x)) && x == size{A}(y)
                   && name("other(z)") && "fake(w)" && c{A}'''
        self.assertEqual(applied_symbols(terms), {"R", "g", "step'", "size", "name"})

    def test_production_takes_priority_over_mention(self):
        distractors = [(f"Lib.use{i}", ": forall x, Goal x -> Aux x") for i in range(40)]
        wanted = ("Qualified.hint", ": forall (T : Type) (x : T), Witness x -> (@Lib.Goal T x)")
        hints = distractors + [wanted]
        got = ranked(hints, "Goal{A}(a)", "Witness(a)")
        self.assertEqual(got, [wanted] + distractors)
        self.assertEqual(hints[-1], wanted)

    def test_path_selects_an_available_premise(self):
        left = ("M.one", ": forall x, SourceA x -> Next x")
        right = ("M.two", ": forall x, SourceB x -> Next x")
        self.assertEqual(ranked([left, right], "Next(a)", "SourceB(a)"), [right, left])
        self.assertEqual(ranked([right, left], "Next(a)", "SourceA(a)"), [left, right])

    def test_nested_operations_distinguish_identical_relation_heads(self):
        step = ("M.edge", ": forall x y, R x (before y) -> R y (after x)")
        other = ("M.alt", ": forall x y, R x (before y) -> R y (other x)")
        self.assertEqual(ranked([other, step], "R{K}(v,after(w))", "R(w,before(v))"), [step, other])

    def test_rare_argument_breaks_tie(self):
        general = ("M.a", ": forall x, R (common x)")
        specific = ("M.b", ": forall x, R (specific x)")
        aux = ("M.c", ": forall x, common x -> Unrelated x")
        hints = [general, specific, aux]
        self.assertEqual(ranked(hints, "R(common(y),specific(y))", "")[0], specific)

    def test_equality_and_nested_arrows_do_not_fake_a_head(self):
        equation = ("M.eq", ": forall x, R x = true")
        higher = ("M.higher", ": forall x, (P x -> R x) -> Q x")
        actual = ("M.rule", ": forall (f : T -> T), forall x, (P x -> Q x) -> R (f x)")
        self.assertEqual(ranked([equation, higher, actual], "R(v)", "P(v)")[0], actual)

    def test_only_the_original_qualified_candidates_survive(self):
        items = [("LibX.t", ": Old x |-- New x"), ("LibY.t", ": Old x |-- New x")]
        opaque = [("Bad.shape", ": forall x, (P x ->"), ("Large.shape", "L" * 8193)]
        original = opaque + items + items
        self.assertEqual(ranked(original, "New(x)", "Old(x)"), items + items + opaque)
        self.assertEqual(ranked(original, "42", ""), original)

    def test_large_index_alternates_direct_and_auxiliary_candidates(self):
        auxiliaries = [(f"Lib.aux{i}", ": forall x, K x -> Need x") for i in range(32)]
        direct = [(f"Lib.direct{i}", ": forall x, Next (K x)") for i in range(32)]
        candidates = auxiliaries + direct + auxiliaries[:2]
        result = ranked(candidates, "Next{A}(K(x))", "")
        self.assertEqual(result[:4], [direct[0], auxiliaries[0], direct[1], auxiliaries[1]])
        self.assertCountEqual(result, candidates)

    def test_unsupported_syntax_keeps_candidates(self):
        items = [("M.a", ": P x <-> T x"), ("M.b", ": forall x, T x")]
        self.assertEqual(ranked(items, "T(y)", "P(y)"), items[::-1])
