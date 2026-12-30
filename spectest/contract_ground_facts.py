"""Test necessary *pure conjuncts* of a declaration against problem examples.

Intersect positive, top-level applications across every alternative. Freeze
only external arguments and logical bindings (and a literal integer result).
Search tactics propose a sign. Keep a sign only after compiling the actual
proposition with that sign and checking that its proof has no assumptions.
This does not decide the other conjuncts, the heap, or other logical bindings.
"""

import re
from pathlib import Path

from .contract_branch import checked_branch
from .contract_values import Value, environment
from .predicate_imports import _commands

SUPPORT = Path(__file__).resolve().parents[1] / "runtime/tespec/GroundIntervals.v"


RELATIONS = SUPPORT.with_name("GroundRelations.v")
WITNESSES = SUPPORT.with_name("OutputWitnesses.v")
IMAGE = SUPPORT.with_name("ReturnImage.v")
DOMAIN = SUPPORT.with_name("DomainImage.v")
NEGATIVE = {"NO", "DENY", "REFUTE"}


def terms(raw):
    bodies = {}
    constants = {}
    for cmd in _commands(raw):
        alias = re.fullmatch(r"Module\s+(\w+)\s*:=\s*(\w+)", cmd)
        if alias:
            bodies[alias[1] + ".full"] = alias[2] + ".full"
            continue
        m = re.fullmatch(
            r"(?:Definition|Fixpoint)\s+(\w+)\b(.*?)\s*:=\s*(.*)", cmd, re.DOTALL
        )
        if not m:
            continue
        if re.fullmatch(r"\s*:\s*list\s+Z", m[2]) and re.fullmatch(
            r"\[\s*-?\d+(?:\s*;\s*-?\d+)*\s*\]", m[3]
        ):
            constants[m[1]] = list(map(int, re.findall(r"-?\d+", m[3])))
        bodies[m[1]] = m[3]
    return bodies, constants


def visible_terms(sources):
    """Direct Require Import order. Last import wins for a short name.

    This index only proposes applications and witnesses. The proof file
    imports the same modules and elaborates the original unqualified call.
    """
    # Proof support is imported after the source modules. Do not let a
    # lemma from the support file shadow an identically named application.
    reserved = set(
        re.findall(
            r"^\s*(?:Definition|Fixpoint|Lemma|Theorem)\s+(\w+)",
            SUPPORT.read_text() + RELATIONS.read_text() + WITNESSES.read_text(),
            re.MULTILINE,
        )
    )
    definitions, hints = {}, {}
    for name, data in sources.items():
        if not all(re.fullmatch(r"[A-Za-z_]\w*", n, re.ASCII) for n in name.split(".")):
            raise ValueError("unsupported local module")
        defs, constants = terms(data)
        definitions.update(defs)
        for n in defs:
            hints.pop(n, None)
        hints.update(constants)
    return {n: body for n, body in definitions.items() if n not in reserved}, hints


def literal(x):
    if isinstance(x, list):
        return "[" + "; ".join(map(literal, x)) + "]"
    if type(x) is not int:
        raise ValueError("not a Z or a list")
    return str(x) if x >= 0 else f"({x})"


def atoms(c, point, defs, constants, *, ranked=False):
    b = point.get("bind")
    if not b:
        return
    typed = environment(c, point) if ranked else {}
    env = {
        a["symbol"]: b["args"][a["name"]] for a in c["args"] if "*" not in a["ctype"]
    }
    env.update(
        {
            v["symbol"]: b["values"][v["name"]]
            for v in c["with"]
            if v["name"] in b["values"]
        }
    )
    for side in ("require", "ensure"):
        if side == "ensure":
            if (
                type(point.get("expected")) not in (int, bool)
                or not c["return_type"].startswith("int")
                or "*" in c["return_type"]
            ):
                continue
            env[c["result"]] = int(point["expected"])
            typed[c["result"]] = Value.read(0, env[c["result"]])
        common = (
            set.intersection(*(set(checked_branch(br).facts) for br in c[side]))
            if c[side]
            else set()
        )
        for fact in sorted(common):
            m = re.fullmatch(r"(\w+)\(([\w, ]+)\)", fact)
            if not m or m[1] not in defs:
                continue
            var = [s.strip() for s in m[2].split(",")]
            if not set(var) <= env.keys() or (
                side == "ensure" and c["result"] not in var
            ):
                continue
            vals = [env[x] for x in var]
            try:
                args = [typed[x].rocq() for x in var] if ranked else map(literal, vals)
                prop = " ".join([m[1], *args])
            except ValueError:
                continue
            # A missing element of a syntactic factor is only a hint. The
            # tactic must derive membership from the entire definition.
            hints = []
            body = defs[m[1]]
            if "++" in body:
                for n, token in constants.items():
                    if not re.search(rf"\b{n}\b", body):
                        continue
                    for v in vals:
                        if isinstance(v, list) and v and all(type(i) is int for i in v):
                            for k in sorted(set(token) - set(v)):
                                hints.append((literal(v), literal(k)))
            yield {
                "id": point["id"],
                "side": side,
                "fact": fact,
                "prop": prop,
                "relation": m[1],
                "hints": hints,
                "append": "++" in body,
            }


HEADER = r"""From Coq Require Import List ZArith.
Require Import MODULE.
Import ListNotations.
Local Open Scope Z_scope.
Ltac contains_factor rel :=
  unfold rel; intros H; decompose [and ex] H;
  match goal with
  | E : ?s = _ |- List.In ?n ?s =>
      rewrite E; repeat rewrite in_app_iff; simpl; tauto
  end.
Ltac by_reduction := vm_compute; intuition discriminate.
"""


def tactic(atom, sign):
    options = []
    if sign == "IMAGE" and atom.get("domain"):
        if atom.get("depth") is not None:
            return (
                "first [solve [repeat match goal with |- forall _, _ => intro end; "
                "unfold DomainImage.models; intros _ z B; exact B] | "
                f"solve [DomainImage.graph_proof {atom['depth']}%nat]]"
            )
        return "solve [DomainImage.prove_domain]"
    if sign == "IMAGE":
        return "solve [ReturnImage.check_image]"
    if sign == "CONVERT":
        return "exact Coq.Init.Logic.eq_refl"
    if sign == "PARTITION":
        # Try prefixes in increasing length, skipping fixed factors that
        # match exactly. The entire conjunction must then close in Rocq.
        return r"""solve [hnf;
  repeat first [match goal with |- _ /\ _ => split; [by_reduction|] end | match goal with |- exists _, _ => eexists end];
  match goal with |- context [?s = ?x ++ ?ends] =>
    let rec fill word parts :=
      lazymatch parts with
      | ?v ++ ?rest =>
        tryif is_evar v then
          let rec pick tail pos :=
            first [let prefix := eval vm_compute in (firstn pos word) in
                   unify v prefix; fill tail rest |
                   lazymatch tail with _ :: ?t => pick t (S pos) end] in
          pick word O
        else
          let k := eval vm_compute in (List.length v) in
          let head := eval vm_compute in (firstn k word) in
          let tail := eval vm_compute in (skipn k word) in
          unify v head; fill tail rest
      | _ => unify parts word
      end in
    fill s (x ++ ends)
  end; repeat split; first [by_reduction |
    hnf; intros; simpl in *; repeat match goal with
    | H : _ \/ _ |- _ => destruct H
    | H : _ = _ |- _ => subst
    end; by_reduction]]"""
    if sign == "PIN":
        # An existential guarded by coincident inclusive bounds reduces to
        # a single substitution. Retain the entire residual proposition.
        return r"""solve [hnf; split; first [intros; reflexivity |
          intros [i [L [U Q]]]; exfalso;
          let E := fresh in match type of L with ?a <= i =>
            assert (E : i = a) by (apply Z.le_antisymm; assumption);
            subst i; vm_compute in Q; discriminate end]]"""
    if sign == "BUILD":
        return "solve [prove_observation]"
    if sign == "REFUTE":
        return "solve [deny_observation]"
    if sign == "REL":
        return "solve [relation_closure]"
    if sign == "JOIN":
        return "solve [join_witnesses]"
    if sign == "DENY":
        return "solve [reject_interval]"
    if sign == "COVER":
        return (
            "unfold "
            + atom["relation"]
            + "; first [solve [finite_closure] | intros; finite_box]"
        )
    if sign == "RANGE":
        return "check_interval " + atom["relation"]
    if sign == "NO":
        for xs, x in atom["hints"]:
            options.append(f"""(assert (C : {atom["prop"]} -> List.In {x} {xs})
    by (contains_factor {atom["relation"]});
    intros H; specialize (C H); vm_compute in C; intuition discriminate)""")
    return "first [" + " | ".join([*options, "by_reduction"]) + "]"


def script(task, items, signs=None, *, closure=False, relations=False, spatial=False):
    header = HEADER.replace("MODULE", task)
    if spatial:
        header = (
            "From SimpleC.SL Require Import Mem SeparationLogic.\n"
            "From AUXLib Require Import ListLib.\nImport naive_C_Rules.\n" + header
        )
    chunks = [header]
    if any(a.get("image") for a in items):
        chunks.append("Require ReturnImage.\n")
    if any(a.get("domain") for a in items):
        chunks.append("Require DomainImage.\n")
    if signs is None or {"RANGE", "COVER"}.intersection(signs.values()):
        chunks.append("Require Import GroundIntervals.\n")
    if relations:
        chunks.append("Require Import GroundRelations OutputWitnesses.\n")
    if relations and signs is None:
        chunks.append("Goal True.")
    for i, a in enumerate(items):
        if signs is None:
            # Discovery does not emit evidence. Replay removes Abort and
            # checks the exact statement, imports and dependency closure.
            attempts = [("NO", "~"), ("YES", ""), ("RANGE", "")]
            if closure:
                attempts.append(("COVER", ""))
            if relations:
                if a.get("image"):
                    attempts = [("IMAGE", "")]
                elif "conversion" in a:
                    attempts = [("CONVERT", "")]
                else:
                    if not a["relation"]:
                        attempts = attempts[:2]
                    attempts.insert(0, ("REL", ""))
                    # A failed reduction and a refutation are distinct.
                    attempts.insert(1, ("DENY", "~"))
                    # Signed search proves the full statement in either direction.
                    signed = [("BUILD", ""), ("REFUTE", "~")]
                    if a["side"] == "ensure":
                        attempts = signed + attempts + [("PIN", "")]
                    else:
                        attempts.extend(signed)
                    if a.get("append"):
                        attempts.append(("PARTITION", ""))
                    if a.get("dependencies"):
                        attempts.insert(0, ("JOIN", ""))
                    # Try a structural refutation or direct range cover
                    # before unfolding an expensive recursive body.
                    if a["hints"]:
                        attempts.sort(key=lambda x: x[0] != "NO")
                    elif a.get("universal"):
                        attempts.sort(key=lambda x: x[0] != "RANGE")
            name = f"T{i}" if relations else "T"
            choices = []
            for s, prefix in attempts:
                seconds = 2 if s in ("IMAGE", "REL", "BUILD", "REFUTE") else 1
                if a.get("domain"):
                    seconds = 3
                clear = "clear; " if relations and s != "JOIN" else ""
                choices.append(
                    f'(assert ({name} : {prefix}({a["prop"]})) by ({clear}timeout {seconds} ({tactic(a, s)})); idtac "hit{i} {s}")'
                )
            choice = "  first [" + " | ".join(choices) + " | idtac ]."
            chunks.append(
                choice if relations else "Goal True.\n" + choice + "\nAbort.\n"
            )
        elif i in signs:
            s = signs[i]
            prefix = "~ " if s in NEGATIVE else ""
            deps = ""
            if s == "JOIN":
                deps = "".join(
                    f"pose proof observed_{j} as T{j}. "
                    for j in sorted(signs)
                    if j < i and signs[j] != "CONVERT"
                )
            audit = "" if s == "CONVERT" else f"Print Assumptions observed_{i}.\n"
            chunks.append(
                f"Example observed_{i} : {prefix}({a['prop']}).\nProof. {deps}{tactic(a, s)}. Qed.\n{audit}"
            )
    if relations and signs is None:
        chunks.append("Abort.")
    return "\n".join(chunks)


def residual(contract, point, side, proofs, *, definitions=None):
    """Replace proved ground conjuncts within a single frozen query.

    The caller supplies proofs already checked against the defining library.
    Reconstruct each application and its arguments at the point of use.
    No replacements under binders, inside arithmetic, or in the footprint.
    Return the outcome constraint with the specialized declaration. It must
    remain conjoined with every result check using that declaration.
    """
    entry = side == "require"
    if side not in ("require", "ensure"):
        raise ValueError("query kind")
    if not entry and type(point.get("expected")) not in (int, bool):
        raise ValueError("missing integer observation")
    if not entry and (
        not contract["return_type"].startswith("int") or "*" in contract["return_type"]
    ):
        raise ValueError("not an integer outcome")
    scope = ("require",) if entry else ("require", "ensure")
    names = [d["symbol"] for d in contract["args"] + contract["with"]] + [
        contract["result"]
    ]
    if len(set(names)) != len(names):
        raise ValueError("ambiguous symbols")
    relevant = [p for p in proofs if p["status"] != "OPEN" and p["side"] in scope]
    identities = {p["fact"].split("(")[0]: "" for p in relevant}
    current = {
        (t["side"], t["fact"]): t["prop"]
        for t in atoms(contract, point, identities, {}, ranked=definitions is not None)
    }
    if definitions is not None:
        from .contract_ground_terms import observations

        current.update(
            {
                (t["side"], t["fact"]): t["prop"]
                for t in observations(contract, point, definitions)
                if (t["side"], t["fact"]) not in current
            }
        )
    known = {}
    for p in relevant:
        key = (p["side"], p["fact"])
        if (
            point["id"] != p["id"]
            or p["status"] not in ("YES", "NO")
            or current.get(key) != p["claim"]
            or key in known
            or not p["theorem"]
        ):
            raise ValueError("out-of-scope ground proof")
        known[key] = p["status"] == "YES"

    def rewrite(br, s):
        b = checked_branch(br)
        if set(b.names) & set(names):
            raise ValueError("shadowing")
        if not any((s, f) in known for f in b.facts):
            return br
        lo, hi = b.match.span("pure")
        fresh = ";\n  ".join(
            f if (s, f) not in known else ("0 == 0" if known[s, f] else "0 == 1")
            for f in b.facts
        )
        out = br | {
            "text": b.match.string[:lo] + "\n  " + fresh + " " + b.match.string[hi:]
        }
        if checked_branch(out).atoms != b.atoms:
            raise ValueError("footprint changed")
        return out

    specialized = contract | {s: [rewrite(b, s) for b in contract[s]] for s in scope}
    return specialized, ({} if entry else {"return": int(point["expected"])})


def prove(
    scope,
    items,
    folder,
    label,
    compile_file,
    *,
    closure=True,
    relations=False,
    spatial=False,
):
    """Discover tactics, then elaborate only successful statements from scratch.

    No log is an oracle. A discovery message can only nominate one of the
    fixed tactics. Replay fixes its original argument tuple and proposition.
    """
    probe = folder / ("Probe_" + label + ".v")
    flags = dict(relations=relations, spatial=spatial)
    probe.write_text(script(scope, items, closure=closure, **flags))
    found = {
        int(i): s
        for i, s in re.findall(
            r"^hit(\d+) (YES|NO|RANGE|COVER|REL|CONVERT|JOIN|DENY|BUILD|REFUTE|PARTITION|PIN|IMAGE)$",
            compile_file(probe),
            re.MULTILINE,
        )
    }
    if found:
        if not found.keys() <= set(range(len(items))):
            raise ValueError("unexpected ground goal")
        if any((s == "IMAGE") != bool(items[i].get("image")) for i, s in found.items()):
            raise ValueError("invalid image claim")
        file = folder / ("Observe_" + label + ".v")
        file.write_text(script(scope, items, found, **flags))
        text = compile_file(file)
        if any(
            (s == "CONVERT") != ("conversion" in items[i]) for i, s in found.items()
        ):
            raise ValueError("invalid conversion")
        if text.splitlines().count("Closed under the global context") != sum(
            s != "CONVERT" for s in found.values()
        ):
            raise ValueError("assumptions")
    return {i: ("NO" if s in NEGATIVE else s) for i, s in found.items()}
