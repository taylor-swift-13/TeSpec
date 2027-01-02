"""ABBA replay of complete open inputs selected from the prior C-main panel.

Scan all previous submissions. Keep a proof-only input iff every unresolved
arm has every outstanding query covered by the selected recognizer. Preserve
all neighbours in each affected positive proof group. For both treatments use
one compilation per group, without checkpoints or retries, so a faster first
checkpoint cannot change the generated proof script for later roots.

--plan and --verify reconstruct the original inputs and render both scripts
without running Rocq. --audit checks public evidence without a local archive.
The interval, assignment and premise treatments use different published baselines.
Only --run invokes the compiler. Replays are proof outcomes, not call verdicts.
"""
import argparse
from contextlib import contextmanager
from functools import partial
import json
import math
from time import monotonic
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from spectest import auto_assignment as assignment, auto_interval_views as views
from tools.benchmark import automation, declaration_footprint, next_study, word_replay as replay
from tools.benchmark.effect_study import check, digest, read, sha, unique

SCHEMA = "tespec-interval-replay/v1"
ENTRY = "Ltac interval_views :="
DISABLED = ENTRY + " fail."
OFFER = "timeout 2 interval_views"


def triggered(case, raw, record):
    def match(names, bodies):
        _, hits = views.intervals(bodies)
        return [n for n in names if n in hits]

    return replay.triggered(case, raw, record, match)


class Interval:
    schema, entry, offer, disabled = SCHEMA, ENTRY, OFFER, DISABLED
    recognizer, trigger = views, staticmethod(triggered)
    reference = staticmethod(next_study.published)
    marker = "<INTERVAL_ENTRY>"

    @staticmethod
    def offered(bodies, suffix):
        rules, names = views.intervals(bodies)
        check(rules and rules in suffix, "missing interval rules")
        return rules[rules.index(ENTRY):].rstrip(), names

    @staticmethod
    def switch(tactic):
        recognize = views.intervals

        def dispatch(bodies):
            program, names = recognize(bodies)
            active = program[program.index(ENTRY):].rstrip()
            check(tactic in (active, DISABLED), "unexpected switch")
            return program.replace(active, tactic), names

        return patch.object(views, "intervals", dispatch)


class Assignment:
    block = "ASSIGNMENT"
    required = ("Ltac forward_chain ",)
    accepts = staticmethod(assignment.applicable)
    schema = "tespec-assignment-replay/v1"
    entry = "Ltac assign_resources :="
    offer = "timeout 2 (unshelve assign_resources)"
    disabled = entry + " fail."
    recognizer = assignment
    marker = "<ASSIGNMENT_ENTRY>"
    # The published ablation predates parameterized frame and guard tactics.
    # --verify still compares the complete newly generated plan byte for byte.
    published_recognizer = "0fe4ee03aea8a782084cc422500f5e83e948f7f942e676942b31ea7ff1704be2"

    @staticmethod
    def reference():
        return next_study.published(sha(next_study.UNIFIED))

    @classmethod
    def trigger(cls, case, raw, record):
        from spectest.auto_imported_facts import imported_tactics

        def match(names, bodies):
            return [n for n in names if cls.accepts(bodies[n])]

        hits = replay.triggered(case, raw, record, match)
        if not hits:
            return []
        rules = imported_tactics(case["vc"], raw, record["vc"])
        return hits if all(name in rules for name in cls.required) else []

    @classmethod
    def offered(cls, bodies, suffix):
        text = getattr(assignment, cls.block)
        active = text[text.index(cls.entry):].rstrip()
        check(active in suffix, "missing assignment rules")
        return active, [n for n, b in bodies.items() if cls.accepts(b)]

    @classmethod
    def switch(cls, tactic):
        text = getattr(assignment, cls.block)
        active = text[text.index(cls.entry):].rstrip()
        check(tactic in (active, cls.disabled), "unexpected switch")
        return patch.object(assignment, cls.block, text.replace(active, tactic))


class Premises(Assignment):
    block = "PREMISES"
    required = ("Ltac choose_aligned ", "Ltac rewrite_visible ")
    schema = "tespec-premise-replay/v1"
    entry = "Ltac assign_premises :="
    offer = "timeout 1 (unshelve assign_premises)"
    disabled = entry + " fail."
    marker = "<PREMISE_ENTRY>"

    @staticmethod
    def accepts(body):
        return assignment.applicable(body) and assignment.advancing(body)

    @staticmethod
    def reference():
        return next_study.published(sha(next_study.BOUNDARIES))


class WarmPremises(Premises):
    schema = "tespec-warm-premise-replay/v1"


def proof_only(panel, prior, index):
    """Use the published stage definition; enforce the ledger on each arm."""
    drivers = [dict(row, **row["repeat"], scheduled_limit=False,
                    paired_after_schedule=row["repeat"]["paired"]) for row in panel["inputs"]]
    stages = {}
    automation.submission_stages(drivers, prior["pending"], prior["callbacks"], details=stages)
    pending = unique(prior["pending"], lambda r: (*next_study.pair.key(r), r["arm"]))
    arms = defaultdict(Counter)
    for k, row in index.items():
        arms[k[:4]][row["kind"]] += 1
    result = {}
    for driver in drivers:
        key = next_study.pair.key(driver)
        if key not in stages or stages[key][0] != "proof_only":
            continue
        for arm in automation.ARMS:
            a = (*key, arm)
            if driver[arm] != "PASS":
                check(arms[a] and arms[a] == pending[a]["queries"], "incomplete pending arm")
        result[key] = {k for k in index if k[:3] == key and driver[k[3]] != "PASS"}
    return result


def choose(calls, index, matches):
    """Require complete root coverage, including multi-root queries."""
    hits = unique(matches, lambda r: tuple(r["key"]))
    for k, row in hits.items():
        names = index[k]["roots"].split()
        check(row["roots"] and row["roots"] == [n for n in names if n in row["roots"]],
              "foreign proof root")
    covered = {k for k, row in hits.items() if row["roots"] == index[k]["roots"].split()}
    return {key: keys for key, keys in calls.items() if keys and keys <= covered}


def shape(program, tactic, rule=Interval):
    check(program.count(rule.entry) == program.count(tactic) == 1 and rule.offer in program,
          "entry not offered exactly once")
    return replay.checksum(program.replace(tactic, rule.marker))


def roots(group):
    return list(dict.fromkeys(n for row in group["rows"] for n in row["roots"]))


@contextmanager
def isolated():
    """Send one unprojected module to Rocq per treatment and group."""
    with (patch.object(replay.ad, "checkpoint_width", return_value=None),
          patch.object(replay.ad.goal_module, "worth_sharing", return_value=False)):
        yield


def preflight(group, case, records, rule=Interval):
    """Render once through the production builder, stopping before compilation."""
    names = roots(group)
    expected = {}
    entry = []

    def capture(manifest, receipt, raw, suffix, deadline, **options):
        check(not entry and not options.get("goal_module"), "unexpected checkpoint or projection")
        tactic, offered = rule.offered(replay.root_bodies(raw, names), suffix)
        entry.append(tactic)
        # The production builder encodes the ordered roots and per-root
        # timeout inside a batch. A single VC uses the group deadline.
        rows = re.findall(r"(?m)^Definition checked_(\d+) := .*?unfold (\w+); (.*)$", suffix)
        if len(records) > 1:
            check([(int(i), name) for i, name, _ in rows] == list(enumerate(names)), "batch order")
            scripts = [script for _, _, script in rows]
        else:
            lemmas = re.findall(r"(?m)^Lemma checked_(\d+) : (\w+)\.\nProof\. unfold \2\. (.*)$", suffix)
            check([(int(i), name) for i, name, _ in lemmas] == list(enumerate(names)), "lemma order")
            scripts = [script for _, _, script in lemmas]
        share = replay.ad._root_seconds(names, replay.LIMIT // 1000 - 1 if len(records) > 1 else None)
        for name, script in zip(names, scripts, strict=True):
            check((rule.offer in script) == (name in offered), "wrong tactic dispatch")
            if share is not None:
                # The builder can introduce verified layout facts before the search.
                search = re.sub(r"^(?:pose proof TeSpecLayout_\w+\.\w+; )+", "", script)
                check(search.startswith(f"timeout {share} ("), "changed root deadline")
        control = suffix.replace(tactic, rule.disabled)
        common = shape(suffix, tactic, rule)
        check(shape(control, rule.disabled, rule) == common, "changed support code")
        expected.update(order=names, root_seconds=share, common=common,
                        before=replay.checksum(control), after=replay.checksum(suffix),
                        support={k: replay.sha256(b).hexdigest()
                                 for k, b in replay.compiler._ground_support(suffix).items()})
        raise replay.ad.Unsupported("render only")

    with isolated(), patch.object(replay.ad, "_compile_original", capture):
        replay.ad.prove_original_batch(case, records, replay.LIMIT)
    check(len(entry) == 1 and expected, "could not render the entire group")
    group["scripts"] = expected
    return entry[0]


def select(folder, rule=Interval):
    panel, prior, _ = rule.reference()
    index = declaration_footprint.cohort(prior)
    plan, work = replay.select(folder, panel=panel, trigger=rule.trigger)
    matches = [dict(key=[*group["key"], row["index"]], roots=row["triggers"])
               for group in plan["groups"] for row in group["rows"] if row["triggers"]]
    calls = proof_only(panel, prior, index)
    keep = choose(calls, index, matches)
    groups, jobs, entries = [], [], set()
    for group, job in zip(plan["groups"], work, strict=True):
        if tuple(group["key"][:3]) in keep:
            entries.add(preflight(group, *job, rule=rule))
            groups.append(group)
            jobs.append(job)
    check(len(entries) == 1, "empty selection or inconsistent tactic entry")
    plan.update(groups=groups, matches=matches, proof_only=len(calls), checkpoint=False,
                enabled=entries.pop(), recognizer=sha(Path(rule.recognizer.__file__)), reference=digest(prior))
    audit_plan(plan, panel, prior, index, rule)
    return plan, jobs


def audit_plan(plan, panel, prior, index, rule):
    allowed = {sha(Path(rule.recognizer.__file__))}
    if rule is Assignment:
        allowed.add(rule.published_recognizer)
    check(plan["reference"] == digest(prior) and plan["recognizer"] in allowed
          and plan["checkpoint"] is False and plan["enabled"].startswith(rule.entry)
          and plan["enabled"] != rule.disabled and plan["limit_ms"] == replay.LIMIT, "protocol")
    inventory = sorted((k, r["kind"], r["roots"].split(), r["original_goal_sha256"],
                        r["before_identity"]) for k, r in index.items())
    check(plan["inventory"] == digest(inventory) and plan["counts"]["submitted"] == len(index),
          "prior inventory")
    calls = proof_only(panel, prior, index)
    keep = choose(calls, index, plan["matches"])
    check(keep and plan["proof_only"] == len(calls), "candidate population")
    groups = unique(plan["groups"], lambda g: (*g["key"], *g["group"]))
    selected = set()
    for group in groups.values():
        rows = group["rows"]
        ids = [r["index"] for r in rows]
        scripts = group["scripts"]
        names = roots(group)
        share = replay.ad._root_seconds(names, replay.LIMIT // 1000 - 1 if len(rows) > 1 else None)
        check(ids == sorted(set(ids)) and scripts["order"] == names
              and scripts["root_seconds"] == share, "changed order or deadline")
        for row in rows:
            k = (*group["key"], row["index"])
            check(row["open"] == (k in index) and row["triggers"] == (row["roots"] if row["open"] else []),
                  "inconsistent target or neighbour")
            if row["open"]:
                selected.add(k)
    check(selected == set.union(*keep.values()), "incomplete call selection")
    return keep


def attempt(case, records, tactic, rule=Interval):
    if rule is WarmPremises:
        # Each fresh worker performs the same disabled control first.
        # Only dependencies survive, never a goal or its proof.
        cache = replay.coq_objects
        with isolated(), cache.entry_dependency_cache():
            with rule.switch(rule.disabled):
                start = monotonic()
                replay.ad.prove_original_batch(case, records, replay.LIMIT)
                priming = monotonic() - start
            with rule.switch(tactic), patch.object(cache, "restore", wraps=cache.restore) as restore:
                row = replay.run_group(case, records, tactic, partial(shape, rule=rule), warm=True)
            check(restore.called, "no dependency lookup")
            return dict(row, prime_s=priming)
    with rule.switch(tactic), isolated():
        return replay.run_group(case, records, tactic, partial(shape, rule=rule))


def treatments(plan, rule=Interval):
    return {"before": rule.disabled, "after": plan["enabled"]}


def summary(data, rule=Interval):
    panel, prior, _ = rule.reference()
    index = declaration_footprint.cohort(prior)
    plan = data["plan"]
    keep = audit_plan(plan, panel, prior, index, rule)
    expected = {t: replay.checksum(v) for t, v in treatments(plan, rule).items()}
    result = replay.summary(data, dict(previous_open=list(index.values())), panel=panel,
                            schema=rule.schema, expected_tactics=expected)
    result["inputs"] = len(keep)
    for i, (t, total) in enumerate(zip(replay.ORDER, result["runs"], strict=True)):
        proved, lost = set(), set()
        for group, trials in zip(plan["groups"], data["trials"], strict=True):
            scripts, trial = group["scripts"], trials[i]
            check(trial["program"] == scripts[t] and trial["common"] == scripts["common"]
                  and trial["support"] == scripts["support"], "different script or support")
            if rule is WarmPremises:
                check(math.isfinite(trial["prime_s"]) and trial["prime_s"] > 0, "warm-up time")
            else:
                check("prime_s" not in trial, "warm-up in cold treatment")
            for row, answer in zip(group["rows"], trial["answers"], strict=True):
                if "open" not in answer:
                    proved.add((*group["key"], row["index"]))
                elif not row["open"]:
                    lost.add(tuple(group["key"][:3]))
        complete = {k for k, keys in keep.items() if keys <= proved}
        total.update(all_targets=len(complete), all_with_neighbours=len(complete - lost))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence", type=Path)
    p.add_argument("--source", type=Path, help="previous credit study final directory")
    rules = {"interval": Interval, "assignment": Assignment, "premises": Premises, "warm-premises": WarmPremises}
    p.add_argument("--rule", choices=rules, default="interval")
    modes = p.add_mutually_exclusive_group(required=True)
    for flag in ("plan", "run", "verify", "audit"):
        modes.add_argument("--" + flag, action="store_true")
    args = p.parse_args()
    rule = rules[args.rule]
    if not args.audit:
        if not args.source:
            p.error("supply --source")
        plan, jobs = select(args.source.resolve(), rule)
        if args.plan:
            print(json.dumps(plan, indent=2))
            return
    if args.run:
        check(not args.evidence.exists(), "use a fresh file")
        data = replay.replay(plan, jobs, schema=rule.schema, tactics=treatments(plan, rule),
                             worker=partial(attempt, rule=rule), summarize=partial(summary, rule=rule))
        with args.evidence.open("x") as f:
            json.dump(data, f, separators=(",", ":"))
            f.write("\n")
    else:
        data = read(args.evidence)
        if args.verify:
            check(data["plan"] == plan, "changed input, selection or proof context")
    check(data["summary"] == summary(data, rule), "summary")
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
