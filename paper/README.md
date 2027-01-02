# TeSpec papers

## Which Call Outcomes Must a Contract Test Cover?

[Anonymous manuscript](popl.pdf) · [source](popl.tex) · [experiment protocol](../docs/trails.md) · [latest run and comparison with Fulminate](../docs/resumption.md)

The manuscript uses the [POPL research paper format](https://popl27.sigplan.org/track/POPL-2027-popl-research-papers).
Run `bash paper/build-popl.sh` from the project root with Coq 8.20.1 and Tectonic.
`--proof-only` checks the theories, the compiled modules and the assumptions of
each named lemma, theorem and example. Run `python3 paper/scripts/audit-effects.py`
for the first comparison and `python3 paper/scripts/audit-observations.py` for
the previous measurements. Run `python3 paper/scripts/audit-observations.py --series instantiation`
for the preceding version and `python3 paper/scripts/audit-observations.py --series footprints`
for fixed-frame replay. Run `python3 paper/scripts/audit-observations.py --series relations`
for branch projection and `python3 paper/scripts/audit-observations.py --series modules`
for shared proof modules. Run `python3 paper/scripts/audit-observations.py --series streams`
for scalar proposals. Use `python3 paper/scripts/audit-observations.py --series observers`
for Adaptive and its guard interventions. Run
`python3 paper/scripts/audit-observations.py --series branches` for zero tests and index specialization. Use
`python3 paper/scripts/audit-observations.py --series closure` for proof scheduling
and `python3 paper/scripts/audit-observations.py --series sharing` for dependency reuse.
Use `--series joint` for the joint analysis, `--series cuts` for the split study and `--series joins` for positional joins.
Run `python3 paper/scripts/audit-observations.py --series covers` for closed projections, `--series segments` for mixed transfers, `--series views` for local transfer, `--series bridges` for invocation witnesses, `--series discharge` for joint partitioning, `--series contexts` for the earlier partition study, `--series conditions` for the preceding release and `--series trails` for Full. It checks the
driver captures, VC transitions, entry and call receipts, negative binding replays,
retry selection, the inventory of native faults, the reconstructed pure candidate
and control scripts, and both CN joins. Run `python3 paper/scripts/check-call-tables.py`
to compare the manuscript's two main tables against the recorded configurations.
Use `bash paper/build-popl.sh --pdf-only` to typeset the manuscript.

### Current experiment

The [driver ledger](evidence/resumption-drivers.json) covers a single timed
pool of 545 jobs. All 765 calls use C drivers, including the four callbacks.
The [first table](evidence/resumption-c-main.csv) and [loop continuation](evidence/resumption-resumed-c-main.csv)
share the same captured inputs. The latter charges all attempts on the
selected inputs. [Availability](evidence/resumption-paired-availability.json)
separates native launches from the entire matched set. The Fulminate records
stay fixed. We rerun the QCP side on both collections.

Run these checks from the project root. They read the published records
and recompute the tables, ledger totals and comparison populations.

```sh
b=tools/benchmark
e=paper/evidence/resumption
python3 "$b/next_study.py" "$e.json" --audit --table "$e-c-main.csv"
python3 "$b/continuation_study.py" "$e-resumed.json" --adaptive --first "$e.json" --audit --table "$e-resumed-c-main.csv"
python3 "$b/packet_replay.py" "$e-packets.json" --audit
python3 paper/scripts/audit-links.py
python3 "$b/semantic_evidence.py" "$e-resumed-c-main.csv" "$e-frontier.csv" "$e-semantics.json" --literal-models
python3 "$b/goal_reuse.py" "$e.json" "$e-goals.json" --audit
python3 "$b/runtime_prefix.py" "$e-libraries.json"
python3 paper/scripts/paired-availability.py --series resumption --check
python3 paper/scripts/check-call-tables.py
```

For an independent run, follow the [input preparation](../docs/bridges.md#复核与重跑)
and use a fresh directory. The callback option consumes C sources and
resolves function symbols in the same pool. The driver audit compares
captures and job results, including exclusions, against the timed reports.

```sh
mkdir -p "$out"
/usr/bin/time -p python3 -B -u tools/benchmark/main_study.py "$out/final" \
  --qcp "$QCP" --fe "$FE" --without-hints --callback-mains --binary "$EXE" \
  --runtime "$RUNTIME" --workers 3 --first-suite fe >"$out/final.log" 2>&1
python3 tools/benchmark/c_main_audit.py "$out/final" --log "$out/final.log" --csv "$out/drivers.csv"
```

The [proof audit](evidence/resumption-recheck.csv) traces newly proved
goals back to the preceding run. The [recheck](evidence/resumption-recheck.json)
distinguishes successful initial submissions, retries under the same group
allowance and retries charged to a separate balance. Check the exported
proof identities with `python3 paper/scripts/audit-links.py`. The following
commands rebuild the proofs and the three cost controls with the original
archives. Run the controls separately from the main timings.

```sh
e=paper/evidence
python3 tools/benchmark/frontier_links.py "$previous/final" "$current/final" \
  "$e/signatures-resumed-c-main.csv" "$e/signatures-frontier.csv" \
  --current-panel "$e/resumption-resumed-c-main.csv" --recheck 90 >"$out/recheck.json"
python3 tools/benchmark/definition_reuse.py "$current/final" "$out/definitions.json"
python3 tools/benchmark/goal_reuse.py "$current/final" "$out/goals.json"
python3 tools/benchmark/runtime_prefix.py "$out/libraries.json" --source "$current/final" --write
```

The [proof scheduling control](evidence/resumption-packets.json) requires
the original preceding archive, including its proof objects and timing
receipts. Use `python3 tools/benchmark/packet_replay.py --source "$previous/final" --run --funded "$out/packets.json"`
to repeat the control. Add `--source "$previous/final"` to its audit to
check the original queries and contexts. The control contributes no
verdicts or time to either call table.

### Earlier measurements

For Full, the [unresolved inputs](evidence/trails-open.csv) list the reason on each arm,
the open goals submitted to Auto and the goals still waiting on arms that never
submitted a request. Empty counts indicate missing ledgers. To reconstruct the
inventory, run `python3 paper/scripts/audit-observations.py --series trails --open-inputs paper/evidence/trails-open.csv`.
The audit compares an existing file byte for byte and creates a missing file.

The primary table uses the first attempt for each configuration. The unresolved list includes
selective deepening. Run `python3 paper/scripts/check-completion.py` to check
the [experimental retry](evidence/trails-completion.json) against the
original selection and reconstruct the [remaining inputs](evidence/trails-remaining.csv).
The [budget replay](evidence/trails-budget.json) selects jobs with unfinished
proofs stopped by time limits. It excludes jobs selected for deepening or
the earlier retry. The [independent repetition](evidence/trails-repeat.json)
checks all 765 C inputs again. Its results never update the primary table.
The breakdown fixes the stopping stage and the matching C and native
launch cohorts before examining the second verdict.
Use the following commands to reconstruct the selections and counts.

```sh
python3 tools/benchmark/budget_replay.py paper/evidence/trails-budget.json --audit
python3 tools/benchmark/paired_repeat.py paper/evidence/trails-repeat.json --audit
python3 tools/benchmark/paired_repeat.py paper/evidence/trails-repeat.json --breakdown
```

The public checks compare the published records. With both original
study directories, regenerate the comparison and check all replayed
goal identities, proof receipts and source files. The callback receipts
and timing logs sit next to each main study by default.

```sh
python3 tools/benchmark/paired_repeat.py "$out/repeat.json" --primary "$primary" --repeat "$repeat"
python3 tools/benchmark/budget_replay.py "$primary" "$budget" --run \
  --binary "$EXE" --runtime "$RUNTIME" --qcp "$QCP" --fe "$FE"
python3 tools/benchmark/budget_replay.py "$primary" "$budget" --verify
```

### Scheduling proof work

The [third run](evidence/credits.json) records differences from the independent
repetition, a signed time account for each arm, and the disposition of each
previously open VC. The [call table](evidence/credit-c-main.csv) gives all three
paired results in order. The [interruption control](evidence/credit-interruption.json)
and [CLI replay](evidence/credit-cli.json) use separate jobs. Neither changes the
call table. The [word experiment](evidence/credit-words.json) takes the
previous run's open goals and preserves their batch neighbors. It uses
two orders with fresh worker processes. The [loader comparison](evidence/credit-definitions.json)
times the definition loader alone. To check the published evidence, run the following commands.

```sh
python3 tools/benchmark/credit_study.py paper/evidence/credits.json --audit --table paper/evidence/credit-c-main.csv
python3 tools/benchmark/credit_interruption.py paper/evidence/credit-interruption.json --audit
python3 tools/benchmark/word_replay.py paper/evidence/credit-words.json --credits paper/evidence/credits.json --audit
python3 tools/benchmark/cli_depth.py --audit paper/evidence/trails-depth.json paper/evidence/credit-cli.json
```

For fresh data, follow the [C driver protocol](../docs/trails.md#复核与重跑)
for Full (`cbd1fce5ac`) and for scheduling and word cuts (`ba94a10cb1`).
Keep the same executables, runtime, worker count and limits. Each input
directory is named `final` with `callbacks` and `final.log` as siblings.
Compare the two runs directly with
`python3 tools/benchmark/paired_repeat.py "$out/fresh.json" --primary "$full" --repeat "$current"`.

The commands below are for the **archived** experiment. The first two
directories must reproduce the published baseline including its timestamps.
Use an empty output directory. Run the two controls serially after the
timed study. Repeating each extraction with `--verify` checks the raw reports.

```sh
python3 tools/benchmark/credit_study.py "$out/credits.json" --primary "$primary" --previous "$repeat" --current "$current"
python3 tools/benchmark/credit_interruption.py "$out/interruption" --primary "$primary" \
  --qcp "$QCP" --fe "$FE" --binary "$EXE" --runtime "$RUNTIME"
python3 tools/benchmark/cli_depth.py "$current" paper/evidence/trails-depth.json "$out/cli"
python3 tools/benchmark/credit_interruption.py "$out/interruption" --primary "$primary" --verify
python3 tools/benchmark/cli_depth.py --verify "$current" paper/evidence/trails-depth.json "$out/cli"
python3 tools/benchmark/word_replay.py "$out/words.json" --source "$repeat" --run --credits "$out/credits.json"
python3 tools/benchmark/word_replay.py "$out/words.json" --source "$repeat" --verify --credits "$out/credits.json"
python3 tools/benchmark/definition_reuse.py "$current" "$out/definitions.json"
```

## Choosing a relation at a call

[CallImages.v](theory/CallImages.v) orders postconditions by reverse
inclusion and continuations by inclusion. `simultaneous_choice` eliminates
both unknowns for constraints closed under this order. For a precondition
with several possible starts, `shared_start_choice` reduces a cut to one
start. Two independent safety assertions require two choices
(`independent_start_choice`). The implementation can propose the union
image without deciding either existential. Only proofs of the resulting
original obligations count. None of these partial correctness statements
implies a return.

[AccessOrigin.v](theory/AccessOrigin.v) separates refuting a local
access rule from reaching its site. `access_origin` keeps the pointer
slots, callee heap and caller frame on one split. `access_transfer`
requires a reachable split with the relevant observation.
`access_cover_exact` characterizes transfer for all predicates on that
observation. For first requests the [prefix checker](../tools/benchmark/check_prefix.py)
translates a restricted C statement and its driver to a term of
[AccessPrefix](../tools/benchmark/AccessPrefix.v). It checks the first
operation on the same split. The translator, ABI and allocation conventions
are trusted.

[FirstEvent.v](../spectest/FirstEvent.v) is also the theory loaded by Auto.
For a finite prefix with pure operands, `PrefixOrder.complete` characterizes
when the first result is independent of evaluation order. The
[translator](../spectest/auto_first_event.py) uses the captured arguments
and split. It takes the expected event from a separate replay. The two proofs must
agree on the input and event for a paired claim. The original safety VC
or the Require and permission proofs retain their own assumptions.
The theory build checks 574 named results with closed assumptions.
The generated QCP proofs have their own dependency audit.

The [invocation comparison](evidence/scopes-activation.json) selects
every arm that previously had pending obligations missing from Auto.
It matches arguments, logical inputs, layout and heap, and compares the
inline result and final heap. A newly instantiated annotation can change
the number and meaning of VCs. We report new submissions and decisions
by invocation.

[ContinuationLinks.v](theory/ContinuationLinks.v) gives an exact condition
for transferring a guarantee to a residual computation. The
[matched goals](evidence/signatures-recheck.csv) cover all original VCs still pending on the Scopes
inputs without a joint verdict. The [replay](evidence/signatures-recheck.json) records fresh
kernel checks separately from the timed runs. The
[integer variations](evidence/signatures-payloads.json) change initializers
in C before capture. They are outside the primary panel.
The [goal scan control](evidence/signatures-goals.json)
repeats the submitted queries in both orders, comparing the output
digests. It excludes proof compilation and solving.

[InterpretationSupport.v](theory/InterpretationSupport.v) proves the least-support
criterion under independent replacement and shows why correlated laws can
destroy uniqueness. The [paired interpretations](evidence/signatures-semantics.json)
include every alternative assignment, stack-layout witness and proof digest.
The original VC verdicts remain open. The
[reverse check](evidence/signatures-control.csv) takes the entire new frontier
as the denominator and regenerates proof groups found on identical old
goals. A separate [driver retry](evidence/signatures-retry.json) starts
from confirmed returns with no detected semantic blocker. For provisional
returns, a [second stratum](evidence/signatures-guarded.json) checks the
guard list against the executor and compares the return value and final
bytes with the independently validated exit. Both strata rerun complete
jobs one at a time with identical limits. The combined result counts
only inputs with both arms validated and kernel proofs for every
outstanding VC. Repeated siblings contribute time but no extra verdicts. The [driver audit](evidence/signatures-drivers.json)
separates the 765 C inputs from the timing harness's four numeric substitutes.

The resource study records the origin of each candidate. A unique proposed
law may be tried on another input in the same job with the same vocabulary.
All proofs are rebuilt in the receiving context. The experiment uses [a projection](theory/studies/ResourceProjection.v.in)
of the elaborated entry and split law. Two further proof inputs,
[the literal interface](theory/studies/LiteralInterface.v.in) and
[the entry model](theory/studies/EntryModel.v.in), supply deletion models
relative to the four other interface clauses. Deleting the entry permits
empty resources. Deleting the split law permits an interpretation mapping
all keys to negative addresses, at which no literal can already be stored.
The model instantiates existential addresses in the assertion. It need not
reproduce the internal addresses from the C execution. These scripts are
independent of the prover's verdict.

Run the following checks from the project root. For a fresh Rocq check of
the interpretation pairs and deletion models append `--source "$final"` to
the semantic audit. To repeat the C driver audit from the same archives
run `python3 tools/benchmark/c_main_audit.py "$final" --log "$final/../final.log" --check paper/evidence/signatures-drivers.json`.
The remaining commands read portable evidence. To recompile the local access proofs, pass `--runtime "$runtime"`
to `access_refutations.py`. Add `--coverage "$coverage" --executor "$EXE"`
to extract both reports and regenerate the QCP preconditions.

```sh
b=tools/benchmark
e=paper/evidence
s=signatures
python3 "$b/semantic_evidence.py" "$e/$s-resumed-c-main.csv" "$e/$s-frontier.csv" "$e/$s-semantics.json" --literal-models
python3 "$b/diagnostic_retry.py" "$e/$s-resumed-c-main.csv" "$e/$s-frontier.csv" "$e/$s-retry.json" --combine "$e/$s-guarded.json"
python3 paper/scripts/audit-links.py
python3 "$b/next_study.py" "$e/$s.json" --audit --table "$e/$s-c-main.csv"
python3 "$b/continuation_study.py" "$e/$s-resumed.json" --adaptive --first "$e/$s.json" --audit --table "$e/$s-resumed-c-main.csv"
python3 "$b/scoped_calls.py" "$e/realizations.json" "$e/scopes.json" "$e/scopes-activation.json"
python3 "$b/goal_reuse.py" "$e/$s.json" "$e/$s-goals.json" --audit
python3 "$b/runtime_prefix.py" "$e/$s-libraries.json"
python3 "$b/denial_evidence.py" --series "$s"
python3 "$b/realization_evidence.py" --series "$s"
python3 "$b/access_refutations.py" --series "$s"
python3 "$b/event_evidence.py" --series "$s"
python3 paper/scripts/paired-availability.py --series "$s" --check
python3 "$b/safety_comparison.py" --series "$s"
python3 paper/scripts/check-call-tables.py
```

To check the first requests without the archived runs, build the QCP
runtime and run `python3 "$b/check_prefix.py" --series "$s" --runtime "$runtime"`.
Compare the certificates and the summary against
[the published results](evidence/signatures-prefix.json). The optional executor
probe and wall times are run specific.

The [event archive](evidence/signatures-first.json) links each stop to two
proofs on the same capture. The portable audit regenerates the drivers
and reconstructs proof statements from earlier receipts and C syntax.
It takes the target layout and batch order from the archive.
Add `--runtime "$runtime"` to `event_evidence.py` to compile the distinct
event proofs. Add `--coverage "$coverage" --executor "$EXE" --check "$e/$s-first.json"`
as well to verify batch provenance from both reports, recompile the
prerequisites and run the original Require probes.

In the replay below, `previous` is the Events archive, `current` the
Signatures archive (`final` above) and `reference` the Scopes archive. The main delta
compares consecutive releases. The separate kernel check starts from
the fixed frontier before relation sharing. The
[concurrent trials](../docs/links.md) keep their own timers, driver
results and protocol digests. Use a fresh output directory `out` for the
controls and set `qcp_manifest` to the original QCP driver manifest.

```sh
python3 "$b/next_study.py" "$e/$s.json" --previous "$previous" --current "$current" --table "$e/$s-c-main.csv" --verify
python3 "$b/frontier_links.py" "$reference" "$current" "$e/scopes-resumed-c-main.csv" "$e/scopes-frontier.csv" --current-panel "$e/$s-resumed-c-main.csv" --recheck 90 > "$out/replay.json"
python3 "$b/runtime_prefix.py" "$out/libraries.json" --source "$current" --write
python3 "$b/definition_reuse.py" "$current" "$out/definitions.json"
python3 "$b/goal_reuse.py" "$current" "$out/goals.json"
python3 "$b/payload_sweep.py" "$e/scopes-resumed-c-main.csv" "$reference" "$qcp_manifest" "$EXE" "$runtime" "$out/variants" "$out/variants.json" --run
```

To repeat both retry groups, set `fe_manifest` to the original FormalEval
manifest. The commands create two fresh run directories. To verify an
existing run, omit `--run` and keep the same paths. Each group is checked
against the full frontier before computing the joint result.

```sh
retry_calls() {
  group=$1
  shift
  python3 "$b/diagnostic_retry.py" "$e/$s-resumed-c-main.csv" "$e/$s-frontier.csv" \
    "$out/$group.json" --source "$current" --out "$out/$group" --run \
    --binary "$EXE" --runtime "$runtime" --qcp "$qcp_manifest" --fe "$fe_manifest" "$@"
}
retry_calls confirmed
retry_calls conditional --guarded
python3 "$b/diagnostic_retry.py" "$e/$s-resumed-c-main.csv" "$e/$s-frontier.csv" \
  "$out/confirmed.json" --combine "$out/conditional.json"
```

## Sharing a disjunct across original goals

[ArmCover.v](theory/ArmCover.v) treats a key as the ordered binders and the
complete antecedent. An arm packages a predicate with its existential
witnesses on one heap. `ArmSharing.inject_rows` justifies injecting a proof at
a different position in each goal. `parametric_cover` shows necessity for a
rule that is uniform over interpretations. `cover_reflect` decides coverage
of a finite table with decidable keys. `essential` identifies when deleting a
pair breaks coverage. `state_dependent` gives a valid goal for which neither
branch works on every state.

Auto uses a multiset distance on spatial atoms to suggest one arm. It
compiles a proof of the entire arm under the original binders and checks each
injection. An unsuccessful suggestion leaves the ordinary search available.
The [ablation](evidence/realizations-branches.json) selects every pending
proof group in the preceding study that contains a shared disjunct. The two
bits control sharing with its batch schedule and projection of guards with
spatial witness search. Both orders start each measurement with the same
audited dependencies. All treatments permit reuse of identical propositions.
Results count a VC only if the kernel checks all its original roots.

[AccessReplay.v](../spectest/AccessReplay.v) and
[AccessSplit.v](../spectest/AccessSplit.v) use QCP's own heap model.
Given a captured entry, Auto constructs the owned argument heap, live
stack and caller frame. The kernel checks both joins and excludes every
way of carving out the requested typed access on that active heap.
An unspecified integer can contain an initialized value. Selecting
`Noninit` supplies one counterexample. For arithmetic the kernel checks
the original entry assertion, the split of its heap from live locals,
representability of each operand and failure of the result range check.
The denial of the original safety root requires a legal assignment to
QCP's address parameter. The concrete layout witness proves that the
layout conditions are consistent. Parsing, specialization and recovering
the operation from the C prefix remain outside these proofs.

The timed runs use revision `929a3353e01658d36fb4cb9f6d39883e93e0ff55`.
The subsequent cleanup clears the recursive parser binding by assigning
`None` in the same `finally` block. Use the timed revision to reproduce
the exact frontend hashes.

The following commands check the [driver delta](evidence/realizations.json),
[depth retries](evidence/realizations-resumed.json), proof controls and
[paired safety receipts](evidence/realizations-realized.json). Set
`runtime` to a compiled QCP installation for the last command. Without
`--runtime` the audit reconstructs the statements and proof hashes offline.

```sh
b=tools/benchmark
e=paper/evidence
s=realizations
python3 "$b/next_study.py" "$e/$s-floor.json" --audit --table "$e/$s-floor-c-main.csv"
python3 "$b/next_study.py" "$e/$s.json" --audit --table "$e/$s-c-main.csv"
python3 "$b/continuation_study.py" "$e/$s-resumed.json" --adaptive --first "$e/$s.json" --audit --table "$e/$s-resumed-c-main.csv"
python3 "$b/branch_ablation.py" --audit "$e/$s-branches.json"
python3 "$b/runtime_prefix.py" "$e/$s-libraries.json"
python3 "$b/denial_evidence.py" --series "$s"
python3 "$b/realization_evidence.py" --series "$s"
python3 paper/scripts/paired-availability.py --series "$s" --check
python3 "$b/safety_comparison.py" --series "$s"
python3 paper/scripts/check-call-tables.py
python3 "$b/realization_evidence.py" --series "$s" --runtime "$runtime"
```

Given the two driver archives `previous` (Premises) and `current`
(Realizations), use the driver checks in the following section with
`s=realizations`. Supply the corresponding CN coverage directory to
`realization_evidence.py --coverage` to check both original reports.
To repeat the timing controls in a fresh output directory `out`, run

```sh
python3 "$b/branch_ablation.py" --source "$previous" --order both --run "$out/branches.json"
python3 "$b/branch_ablation.py" --source "$previous" --verify "$out/branches.json"
python3 "$b/runtime_prefix.py" "$out/libraries.json" --source "$current" --write
python3 "$b/definition_reuse.py" "$current" "$out/definitions.json"
```

## Search under a shared binding

[PremiseSearch.v](theory/PremiseSearch.v) gives a Boolean proof search for
a list of candidate bindings. Each demand names an atom. A list of alternatives
supplies the premises of each ground implication with that conclusion.
`SliceSearch.group_sound` holds at any search depth. On a live cut,
`group_exact` proves completeness for a finite list of unresolved atoms
closed under unobserved dependencies. The surrounding language may have
infinitely many atoms. The bound counts successive dependencies along a path.
`early_stop` gives an instance requiring four levels.

The implementation proposes up to three nested applications of the visible
lemmas in a successor guard. Its index can omit applicable lemmas. Neither
the finite presentation nor closure is assumed by Auto. The kernel checks
the original roots. Exhausting the search leaves the goal open.

The [cold](evidence/premises-search.json) and [warm](evidence/premises-warm.json) replays require the recognizer
to cover every outstanding VC on every unresolved arm of an input. It keeps
all neighbouring queries in the same group, including successful ones.
The two proof programs differ only at the entry to the new tactic. Each warm
trial runs the disabled control first in a fresh worker, then reuses its
compiled dependencies. The evidence records priming time separately. The
[return replay](evidence/boundaries-return-prefix.json) compares concurrent
pairs after priming dependencies, with a fresh request table for each trial.
The offline check validates receipts against the previous panel. Checking
the selection and the generated requests also requires that driver archive.

Run the following checks from the repository root.

```sh
b=tools/benchmark
e=paper/evidence
s=premises
python3 "$b/next_study.py" "$e/$s.json" --audit --table "$e/$s-c-main.csv"
python3 "$b/continuation_study.py" "$e/$s-resumed.json" --adaptive --first "$e/$s.json" --audit --table "$e/$s-resumed-c-main.csv"
python3 "$b/interval_replay.py" "$e/$s-search.json" --rule premises --audit
python3 "$b/interval_replay.py" "$e/$s-warm.json" --rule warm-premises --audit
python3 "$b/return_prefix_replay.py" --verify
python3 "$b/denial_evidence.py" --series "$s"
python3 paper/scripts/paired-availability.py --series "$s" --check
python3 "$b/safety_comparison.py" --series "$s"
python3 paper/scripts/check-call-tables.py
```

Set `previous` to the Boundaries driver directory and `current` to the
new one. To run the experiments again, give fresh output paths,
replace `--verify` by `--run` for both premise replays and use `--write --evidence FILE`
for the return replay. The frontier profile counts each call once, even if both
arms stop on the same dependency. It reports observed obstacles and makes
no prediction about later proof attempts.

```sh
python3 "$b/interval_replay.py" "$e/$s-search.json" --rule premises --source "$previous" --verify
python3 "$b/interval_replay.py" "$e/$s-warm.json" --rule warm-premises --source "$previous" --verify
python3 "$b/return_prefix_replay.py" --drivers "$previous" --verify
python3 "$b/next_study.py" "$e/$s.json" --previous "$previous" --current "$current" --verify --table "$e/$s-c-main.csv"
python3 "$b/continuation_study.py" "$e/$s-resumed.json" --adaptive --first "$e/$s.json" --current "$current" --retries "$current/../retries" --verify --table "$e/$s-resumed-c-main.csv"
python3 "$b/proof_demand.py" "$current" "$e/$s.json" "$e/$s-demand.csv" --shape-table "$e/$s-shapes.csv" --bindings "$e/$s-bindings.csv"
python3 "$b/open_frontier.py" "$current" "$e/$s-resumed-c-main.csv" "$e/$s-frontier.csv" --per-vc --profile
python3 paper/scripts/check-call-tables.py --phases "$s" --drivers "$current"
```

## Call boundaries and safety evidence

[ByteTransfer.v](theory/ByteTransfer.v) gives a decision procedure for finite
byte requests at one state. `sharp_boundary` returns a request that fails
under every grant from a fixed disjoint reserve, or characterizes all
sufficient grants by the least one. `take_union` handles overlapping
requests. Neither lemma gives a typed store or supplies ghost arguments.

[Auto](../spectest/auto_safety.py) checks permission failures on QCP's
`Mem.mem_join`. It proves the recorded deficit conditional on a bound on the
active heap and fresh private slots, or on an owned `Noninit` byte. A second
route constructs a disjoint antecedent and refutes the complete original
safety VC given a valid layout. Both arms retain their original status.
The [independent controls](../tools/benchmark/denial_evidence.py) link
these claims to the first access in the recorded C source or to the
original QCP declarations. `safety_comparison.py` distinguishes raw
pairs from distinct contracts, harnesses and actual captured states.

[The alignment replay](evidence/boundaries-alignment.json) selects the
single joint pass lost between the interfaces and guarded first passes.
The selected batch contains every original root in that request. A
warmup precedes four trials in ABBA order. Only the chance to cancel
after substitution within the same one-second search changes.
The [binding inventory](evidence/boundaries-bindings.csv) includes
unsolved splits even on stopped arms. Compare to the
[previous inventory](evidence/guarded-bindings.csv) by suite, task,
input and arm. The state digest covers initial cells, return count,
return value and final cells. An [intermediate execution](evidence/boundaries-proposals.json)
and its [split inventory](evidence/boundaries-proposals-bindings.csv)
retain the version where a speculative split could prevent the entry
cut. It uses the same executor as the final run. Only the two entry
modules differ. It contributes no final decisions. In the
[open inventory](evidence/boundaries-frontier.csv), each arm's
`vc_attempts` ties the query, proof and refutation diagnostics to
the same VC index as `vc_roots`.

Offline checks use the published panels and the recorded CN observations.

```sh
b=tools/benchmark
e=paper/evidence
s=boundaries
python3 "$b/next_study.py" "$e/$s.json" --audit --table "$e/$s-c-main.csv"
python3 "$b/next_study.py" "$e/$s-proposals.json" --audit --table "$e/$s-proposals-c-main.csv"
python3 "$b/continuation_study.py" "$e/$s-resumed.json" --adaptive --first "$e/$s.json" --audit --table "$e/$s-resumed-c-main.csv"
python3 "$b/alignment_replay.py" --audit "$e/$s-alignment.json"
python3 "$b/denial_evidence.py" --series "$s"
python3 paper/scripts/paired-availability.py --series "$s" --check
python3 "$b/safety_comparison.py" --series "$s"
python3 paper/scripts/check-call-tables.py --scoped-series "$s"
```

To check the archives, set `previous` and `current` to the guarded and
boundaries driver directories, `coverage` to the new CN–QCP run and
`runtime` to the matching QCP installation. These commands also check the
compiler input for each safety declaration. Only the last two commands
invoke Rocq.

```sh
python3 "$b/next_study.py" "$e/$s.json" --previous "$previous" --current "$current" --verify --table "$e/$s-c-main.csv"
python3 "$b/continuation_study.py" "$e/$s-resumed.json" --adaptive --first "$e/$s.json" --current "$current" --retries "$current/../retries" --verify --table "$e/$s-resumed-c-main.csv"
python3 "$b/proof_demand.py" "$previous" "$e/guarded.json" "$e/guarded-demand.csv" --bindings "$e/guarded-bindings.csv"
python3 "$b/proof_demand.py" "$current" "$e/$s.json" "$e/$s-demand.csv" --shape-table "$e/$s-shapes.csv" --bindings "$e/$s-bindings.csv"
python3 "$b/open_frontier.py" "$current" "$e/$s-resumed-c-main.csv" "$e/$s-frontier.csv" --per-vc
python3 "$b/alignment_replay.py" --source "$previous" --verify "$e/$s-alignment.json"
python3 "$b/denial_evidence.py" --series "$s" --coverage "$coverage"
python3 paper/scripts/check-call-tables.py --scoped-series "$s" --drivers "$current"
python3 paper/scripts/check-call-tables.py --phases "$s" --drivers "$current"
python3 "$b/safety_witnesses.py" --series "$s" --coverage "$coverage"
python3 "$b/access_proof.py" "benchmark/comparison/$s" --runtime "$runtime" | cmp - "$e/$s-access.json"
```

## Reading facts before cancellation

[GuardedProjection.v](theory/GuardedProjection.v) fixes a spatial match
problem and varies the interpretation of the pure facts available to a
guard. Every positive demand admits a common witness whenever it admits a
witness in each interpretation iff the family has a least interpretation.
For Horn implications and forbidden conjunctions, the closure of the
projected facts is that least interpretation on every live path.
The proof uses one full binding across all indices. It does not require
an enumeration of the indices or of the models. Auto checks instances of
the implications on the original VC, with a finite search budget.

The [driver study](evidence/guarded.json) uses the interfaces archive as
its predecessor. For elapsed time use its [uninterrupted repeat](evidence/uninterrupted.json).
The two previous archives have identical first-pass outcomes. A continuation
starts from a single archive and retains its initial decisions. `--phases`
sums elapsed times by arm on the 541 direct jobs. Four numeric fallbacks
do not enter that profile. The headline timer includes them.

Two experiments hold the inputs fixed at the previous version.
The [range experiment](evidence/guarded-indexed.json) selects queries by
the proof code generated before search. Both treatments import the same
declarations. The control replaces only calls to the two new tactics by
failure. The [inspection experiment](evidence/guarded-inspections.json)
compares independent and shared compilation of identity proofs and rule
lookups with warm dependencies. Both treatments share the conditional
proof. Neither experiment supplies a verdict to the driver study.

Check the portable evidence from the project root.

```sh
b=tools/benchmark
e=paper/evidence
python3 "$b/next_study.py" "$e/guarded.json" --audit --table "$e/guarded-c-main.csv"
python3 "$b/continuation_study.py" "$e/guarded-resumed.json" --adaptive --first "$e/guarded.json" --audit --table "$e/guarded-resumed-c-main.csv"
python3 "$b/guard_replay.py" --reference interfaces --ranges --audit "$e/guarded-indexed.json"
python3 "$b/inspection_replay.py" --audit "$e/guarded-inspections.json"
python3 "$b/access_agreement.py" benchmark/comparison/guarded --safety "$e/guarded-safety.json"
python3 paper/scripts/paired-availability.py --series guarded --check
python3 paper/scripts/check-call-tables.py --scoped-series guarded
```

For raw replay use the original first-pass directories `previous`
(interfaces), `again` (uninterrupted) and `current` (guarded), together
with the new CN coverage archive `coverage`, the compiled QCP
`runtime` and an empty working directory `work`. The timing and digest checks require the original files.
For new crossover experiments replace `--verify` by `--run` and write to
unused output paths. Use `--cold` in place of `--verify` to rebuild the
inspection reference without sharing.

```sh
python3 "$b/next_study.py" "$e/guarded.json" --previous "$previous" --current "$current" --verify --table "$e/guarded-c-main.csv"
python3 "$b/continuation_study.py" "$e/guarded-resumed.json" --adaptive --first "$e/guarded.json" --current "$current" --retries "$current/../retries" --verify --table "$e/guarded-resumed-c-main.csv"
python3 "$b/proof_demand.py" "$current" "$e/guarded.json" "$e/guarded-demand.csv" --shape-table "$e/guarded-shapes.csv"
python3 "$b/open_frontier.py" "$current" "$e/guarded-resumed-c-main.csv" "$e/guarded-frontier.csv"
python3 "$b/guard_replay.py" --reference interfaces --ranges --source "$previous" --verify "$e/guarded-indexed.json"
python3 "$b/inspection_replay.py" --source "$previous" --verify "$e/guarded-inspections.json"
python3 "$b/safety_witnesses.py" --series guarded --coverage "$coverage"
python3 "$b/access_proof.py" benchmark/comparison/guarded --runtime "$runtime" >"$work/access.json"
cmp "$work/access.json" "$e/guarded-access.json"
python3 paper/scripts/check-call-tables.py --scoped-series guarded --drivers "$current"
python3 paper/scripts/check-call-tables.py --phases uninterrupted --drivers "$again"
python3 paper/scripts/check-call-tables.py --phases guarded --drivers "$current"
```

## What can one observation justify?

[ResourceDomain.v](theory/ResourceDomain.v) proves a depth bound for an
abstract resource constrained only by its recursive split rule.
`shared_split_model` quantifies over a family of demands. Its witness
interprets the resource once for all of them. The [entry replay](evidence/interfaces-laws.json)
uses a one-step exclusion in the concrete QCP logic. It records a proof
parametric in the resource vocabulary and the assumptions needed to apply
it at the original entry. The second proof is conditional. It leaves the
entry verdict open.

[AccessReplay.v](../spectest/AccessReplay.v) imports QCP's VCPrelude. The
standalone build checks the abstract results. The command below separately
builds the access lemmas and their applications against the same compiled
QCP runtime as Auto. It requires fresh local storage at the requested byte.
An uninitialized read also requires an explicit Noninit byte. The access
statements concern the frozen inputs and the first operation, without
changing any contract verdict.

The first timed batch spanned two host suspensions. The independent
[fixed-limit repeat](evidence/uninterrupted.json) holds the compiler, release,
drivers, definitions and budgets fixed. The two continuation studies start
from their respective first passes. All verdicts from both runs are retained.
The [matched timing ledger](evidence/interfaces-launches.json) also records
nonoverlapping phases within each arm. The two arms may run concurrently.
Initial execution excludes retries performed by the entry matcher.

From the project root, check the published evidence offline.

```sh
e=paper/evidence
b=tools/benchmark
python3 "$b/next_study.py" "$e/interfaces.json" --audit --table "$e/interfaces-c-main.csv"
python3 "$b/continuation_study.py" "$e/interfaces-resumed.json" --adaptive --first "$e/interfaces.json" --audit --table "$e/interfaces-resumed-c-main.csv"
python3 "$b/next_study.py" "$e/uninterrupted.json" --audit --table "$e/uninterrupted-c-main.csv"
python3 "$b/continuation_study.py" "$e/uninterrupted-resumed.json" --adaptive --first "$e/uninterrupted.json" --audit --table "$e/uninterrupted-resumed-c-main.csv"
python3 "$b/package_replay.py" "$e/interfaces-packages.json" --audit
python3 "$b/statement_preflight.py" --audit "$e/interfaces-preflight.json"
python3 "$b/resource_law_study.py" --audit "$e/interfaces-laws.json"
python3 "$b/access_agreement.py" benchmark/comparison/interfaces --safety "$e/interfaces-safety.json"
python3 paper/scripts/paired-availability.py --series interfaces --check
python3 paper/scripts/check-call-tables.py --scoped-series interfaces
```

For raw replay, set `previous` and `current` to the refold and interfaces
driver archives, `again` to the independent repeat, `joined` to the earlier
resources archive and `runtime` to
the matching compiled QCP tree. Each driver archive ends in `final`.
The reuse intervention repeats the six groups in the
[original selection](evidence/package-replay.json). It pins the original
modules, dependency manifests, indices and order. The old spatial search
script is unused. The comparison records new hashes for both treatments.
Use `--run` with a fresh destination to execute them. The `--verify`
invocation regenerates the scripts and checks the receipts.

```sh
python3 "$b/next_study.py" "$e/interfaces.json" --previous "$previous" --current "$current" --verify --table "$e/interfaces-c-main.csv"
python3 "$b/continuation_study.py" "$e/interfaces-resumed.json" --adaptive --first "$e/interfaces.json" --current "$current" --retries "$current/../retries" --verify --table "$e/interfaces-resumed-c-main.csv"
python3 "$b/next_study.py" "$e/uninterrupted.json" --previous "$current" --current "$again" --verify --table "$e/uninterrupted-c-main.csv"
python3 "$b/continuation_study.py" "$e/uninterrupted-resumed.json" --adaptive --first "$e/uninterrupted.json" --current "$again" --retries "$again/../retries" --verify --table "$e/uninterrupted-resumed-c-main.csv"
python3 "$b/open_frontier.py" "$again" "$e/uninterrupted-resumed-c-main.csv" "$e/uninterrupted-frontier.csv"
python3 "$b/proof_demand.py" "$current" "$e/interfaces.json" "$e/interfaces-demand.csv" --shape-table "$e/interfaces-shapes.csv"
python3 "$b/open_frontier.py" "$current" "$e/interfaces-resumed-c-main.csv" "$e/interfaces-frontier.csv"
python3 "$b/statement_preflight.py" --previous "$previous" --current "$current" --verify "$e/interfaces-preflight.json"
python3 "$b/package_replay.py" "$e/interfaces-packages.json" --source "$joined" --verify
work=$(mktemp -d)
python3 "$b/resource_law_study.py" "$current" --replay --output "$work/entries.json"
cmp "$work/entries.json" "$e/interfaces-laws.json"
python3 "$b/access_proof.py" benchmark/comparison/interfaces --runtime "$runtime" >"$work/access.json"
cmp "$work/access.json" "$e/interfaces-access.json"
python3 paper/scripts/check-call-tables.py --scoped-series interfaces --drivers "$current"
```

## When can the caller recover a folded resource?

Use revision `2804ac1ebc` to reproduce the refold proof programs and manuscript tables.

[Refolding.v](theory/Refolding.v) fixes the frame and a permutation-invariant
entry assertion. `cut_positive` transfers proofs from the folded description to
the driver. `cut_reflection` characterizes transfer of failing tests by inclusion
of continuation observations on the computed complement. `cut_composition`
gives a sufficient condition for that inclusion one call at a time.
`spurious_read` separates the two directions on two initialized words.

The [fixed run](evidence/refold.json) and [continuation ledger](evidence/refold-resumed-c-main.csv)
share their C captures with the preceding study. The [cut comparison](evidence/refold-cuts.json)
follows interrupted physical runs. The [proof inventory](evidence/refold-demand.csv)
counts calls awaiting proofs alone. The [controlled replay](evidence/refold-guards.json)
takes its population from the preceding inventory and alternates the order
of the two searches at one second per root. The [access comparison](../tools/benchmark/access_agreement.py)
joins CN's reported operation and ownership depth to the recorded QCP access.
Machine addresses have meaning only within each process.

Run these checks on the published evidence from the project root.

```sh
b=tools/benchmark
e=paper/evidence
python3 "$b/next_study.py" "$e/refold.json" --audit --table "$e/refold-c-main.csv"
python3 "$b/continuation_study.py" "$e/refold-resumed.json" --adaptive --first "$e/refold.json" --audit --table "$e/refold-resumed-c-main.csv"
python3 "$b/entry_cut_study.py" "$e/refold-cuts.json" --audit
python3 "$b/statement_preflight.py" --audit "$e/refold-preflight.json"
python3 "$b/guard_replay.py" --reference recovery --audit "$e/refold-guards.json"
python3 "$b/access_agreement.py" benchmark/comparison/refold --safety "$e/refold-safety.json"
python3 paper/scripts/paired-availability.py --series refold --check
python3 paper/scripts/check-call-tables.py --scoped-series refold
```

For a raw audit, point `previous` and `current` to the recovery and refold
driver archives and `coverage` to the corresponding CN suite run.

```sh
python3 "$b/next_study.py" "$e/refold.json" --previous "$previous" --current "$current" --verify --table "$e/refold-c-main.csv"
python3 "$b/continuation_study.py" "$e/refold-resumed.json" --adaptive --first "$e/refold.json" --current "$current" --retries "$current/../retries" --verify --table "$e/refold-resumed-c-main.csv"
python3 "$b/proof_demand.py" "$current" "$e/refold.json" "$e/refold-demand.csv" --shape-table "$e/refold-shapes.csv"
python3 "$b/entry_cut_study.py" "$e/refold-cuts.json" --previous "$previous" --current "$current" --verify
python3 "$b/statement_preflight.py" --previous "$previous" --current "$current" --verify "$e/refold-preflight.json"
python3 "$b/guard_replay.py" --reference recovery --source "$previous" --verify "$e/refold-guards.json"
python3 "$b/safety_witnesses.py" --series refold --coverage "$coverage"
python3 paper/scripts/check-call-tables.py --scoped-series refold --drivers "$current"
```

## What crosses a loop boundary

Use revision `800a5f230c` to regenerate the recovery proof programs or compare
the recovery manuscript tables. The archived guard receipts can also be
audited directly with the current checker.

[AttainedBounds.v](theory/AttainedBounds.v) treats a domain as a predicate on
values. A continuation can add values, observe an exact greatest element
and impose a guard at the same key. `Attained.keyed_exact` characterizes
interchangeable domains by equality of their upper bounds and of the bounds
they attain. With antisymmetry, `retain_best` reduces a domain with a greatest
element to one value. `stream_exact` applies this result to arbitrary sequences
of updates, including those following a symbolic prefix. The Rocq development
also exhibits two domains that agree on all their current winners and
disagree after one more insertion.

Use the [fixed study](evidence/recovery.json) for the default limits and
[the continuation ledger](evidence/recovery-resumed-c-main.csv) for loop
retries. The row key is the suite, task and input. The four callback rows
use their C captures. The [proof inventory](evidence/recovery-demand.csv)
counts only calls waiting exclusively on proof. A VC with several roots
needs a proof of each root. A reported assumption outside the accepted set
leaves the root open.

The [layout comparison](../tools/benchmark/next_study.py) distinguishes the
first reported layout from a layout change. When an earlier run could not
construct a candidate and emitted no VC, the raw audit invokes that run's
executable on the original job and source for a parse-only layout check.
It checks the original binary, inputs, includes and runtime provenance,
requires that neither precondition checking nor execution ran, and compares
the resulting layout to the new bound VC. This extra check is outside
the timed experiment. The earlier report stays unchanged.

Run the portable checks from the project root.

```sh
b=tools/benchmark
e=paper/evidence
python3 "$b/next_study.py" "$e/recovery.json" --audit --table "$e/recovery-c-main.csv"
python3 "$b/continuation_study.py" "$e/recovery-resumed.json" --adaptive --first "$e/recovery.json" --audit --table "$e/recovery-resumed-c-main.csv"
python3 "$b/statement_preflight.py" --audit "$e/recovery-preflight.json"
python3 "$b/guard_replay.py" --audit "$e/recovery-guards.json"
python3 "$b/safety_witnesses.py" --series recovery
python3 paper/scripts/paired-availability.py --series recovery --check
python3 paper/scripts/check-call-tables.py --scoped-series recovery
```

For a raw audit, set `previous` to the fibers main archive, `current` to the
recovery main archive and `coverage` to its CN run. Keep the callbacks,
retries, time logs and source digests alongside the main archives.

```sh
python3 "$b/next_study.py" "$e/recovery.json" --previous "$previous" --current "$current" --verify --table "$e/recovery-c-main.csv"
python3 "$b/continuation_study.py" "$e/recovery-resumed.json" --adaptive --first "$e/recovery.json" --current "$current" --retries "$current/../retries" --verify --table "$e/recovery-resumed-c-main.csv"
python3 "$b/proof_demand.py" "$current" "$e/recovery.json" "$e/recovery-demand.csv" --shape-table "$e/recovery-shapes.csv"
python3 "$b/guard_replay.py" --source "$previous" --verify "$e/recovery-guards.json"
python3 "$b/statement_preflight.py" --previous "$previous" --current "$current" --verify "$e/recovery-preflight.json"
python3 "$b/safety_witnesses.py" --series recovery --coverage "$coverage"
python3 paper/scripts/check-call-tables.py --scoped-series recovery --drivers "$current"
```

The [controlled replay](evidence/recovery-guards.json) uses the previous
proof inventory. To repeat the timed experiment, use a fresh output path
with `python3 tools/benchmark/guard_replay.py --source "$previous" --run "$output"`.
The two orders share the original VC texts and declarations. The control
omits the new closed guard and symbolic proposals. The treatment enables
them under the same per-root timeout. The selection and proof texts can be
regenerated with `--verify` without rerunning proof search.

The [statement audit](evidence/recovery-preflight.json) compares only arms
that invoked the early dependency check. It counts the duration of each
paired job's arm once, even when the arm contains several inputs. These
totals can overlap in time. The diagnostic checks the assumptions of
`fun h : P => h`, which mentions the original proposition in its type.
It leaves the verdict open whenever the assumption policy excludes this
statement.

## Sharing observations across guards

The commands below concern the earlier fibers release. For its manuscript
tables use commit `3417b5b1`. The current tables refer to recovery.

[WitnessFibers.v](theory/WitnessFibers.v) gives a necessary and sufficient
condition for checking two guards separately. The tables must retain each
side's observations, and joining them at the shared key must recover exactly
the legal triples. `SharedViews.check_exact` checks both inclusions for finite
tables. In the proof search, unifying a common spatial tail determines a
candidate binding. Each guard uses that binding under the original quantifiers.
A failed attempt can still leave another alternative open.

The [fixed comparison](evidence/fibers.json) binds the previous and current
executor builds to separate source revisions and front-end module hashes.
The [retry ledger](evidence/fibers-resumed-c-main.csv) preserves both results
for each C call. The [demand inventory](evidence/fibers-demand.csv) selects
whole calls awaiting only proofs. A VC may own several proof roots.

The [controlled replay](evidence/fiber-replay.json) uses the *previous*
inventory of 145 VCs with 163 original roots. It compares only the local
rules. Earlier and current rules run in both orders, with one second of
search per root and separate checks of proof dependencies. A VC counts
only if every root passed in the same trial. Three selected roots have no
import context. They stay in the population and receive no proof credit.

From the project directory, the portable audits read only the published data.

```sh
b=tools/benchmark
e=paper/evidence
python3 "$b/next_study.py" "$e/fibers.json" --audit --table "$e/fibers-c-main.csv"
python3 "$b/fiber_replay.py" --audit "$e/fiber-replay.json"
python3 "$b/continuation_study.py" "$e/fibers-resumed.json" --adaptive --first "$e/fibers.json" --audit --table "$e/fibers-resumed-c-main.csv"
python3 "$b/safety_witnesses.py" --series fibers
python3 paper/scripts/paired-availability.py --series fibers --check
python3 paper/scripts/check-call-tables.py --scoped-series fibers
```

For a raw audit, point `previous` at the indices run, `current` at the fibers
run, and `coverage` at its CN replay. Both main archives have a sibling
`frozen.sha256` that identifies the native executable, build record,
front end, and common experimental controls. The retry archive is adjacent
to the first run. Verify launch times against the full paired reports.

```sh
python3 "$b/next_study.py" "$e/fibers.json" --previous "$previous" --current "$current" --verify --table "$e/fibers-c-main.csv"
python3 "$b/fiber_replay.py" --verify --source "$previous" "$e/fiber-replay.json"
python3 "$b/continuation_study.py" "$e/fibers-resumed.json" --adaptive --first "$e/fibers.json" --current "$current" --retries "$current/../retries" --verify --table "$e/fibers-resumed-c-main.csv"
python3 "$b/proof_demand.py" "$current" "$e/fibers.json" "$e/fibers-demand.csv" --shape-table "$e/fibers-shapes.csv"
python3 "$b/safety_witnesses.py" --series fibers --coverage "$coverage"
python3 paper/scripts/check-call-tables.py --scoped-series fibers --drivers "$current"
```

Five queries that passed in the previous release reopened under shared
deadlines. The [isolation run](evidence/fibers-isolated.json) gives each
such query its own 20 seconds, keeping all its roots together. It records
compiler and proof hashes and the assumptions checked for each success.
The extra time and proofs contribute to neither configuration. To repeat
this diagnostic on the raw archive, run the following command.

```sh
python3 - "$current" <<'PY'
import json, sys
from pathlib import Path
from tools.benchmark.vc_transitions import replay_reopened
print(json.dumps(replay_reopened(Path(sys.argv[1]), Path("paper/evidence/fibers.json")), indent=2))
PY
```

## Recovering indices from observed stores

The [driver ledger](evidence/indices-resumed-c-main.csv) pairs the
fixed limits (Scoped) with one opportunity to increase loop depth
(Deeper). The previous release fixed the cohort and all 765 captures.
Only eligible inputs have retry data. The CLI and the study call the
same planner. The latter reads the measured native charges from the
first run and records each retry job separately. Native time determines
eligibility. Reported retry costs include proof search and exclude
the first run and replay checks.

[IndexedObservations.v](theory/IndexedObservations.v) relates an
existential location to a disjunction over occurrences. The kernel
checks the original entailment after witness selection. The
[projection audit](evidence/projection-demand.json) reconstructs the
compiler requests from the prior release. It counts a source once
per request, including repeated submissions. It makes no timing
estimate. No verdict comes from this replay.

[Declaration origins](evidence/retry-origins.json) inventories every
continuation arm and verifies the recorded source ranges of every
projected module. Fresh kernel comparisons select precisely the
modules whose full declaration stream includes a closed application
outside the old equality and entailment grammar. The compiler must
resolve the retained names and print the selected goals identically
in the complete file and the projection.

```sh
b=tools/benchmark
e=paper/evidence
python3 "$b/next_study.py" "$e/indices.json" --audit --table "$e/indices-c-main.csv"
python3 "$b/continuation_study.py" "$e/indices-resumed.json" --adaptive --first "$e/indices.json" --audit --table "$e/indices-resumed-c-main.csv"
python3 "$b/projection_demand.py" "$e/projection-demand.json" --audit
python3 "$b/retry_origins.py" "$e/retry-origins.json" --audit
python3 "$b/safety_witnesses.py" --series indices
python3 paper/scripts/paired-availability.py --series indices --check
python3 paper/scripts/check-call-tables.py
```

For a raw check, `previous` and `current` point at the respective
`final` directories. Keep the sibling timing, retry and callback
records. Set `coverage` to the latest replay of the CN inputs in QCP.

```sh
python3 "$b/next_study.py" "$e/indices.json" --previous "$previous" --current "$current" --verify --table "$e/indices-c-main.csv"
python3 "$b/continuation_study.py" "$e/indices-resumed.json" --adaptive --first "$e/indices.json" --current "$current" --retries "$current/../retries" --verify --table "$e/indices-resumed-c-main.csv"
python3 "$b/projection_demand.py" "$e/projection-demand.json" --source "$previous/.." --verify
python3 "$b/retry_origins.py" "$e/retry-origins.json" --audit --retries "$current/../retries"
python3 "$b/retry_origins.py" "$out/retry-origins.json" --run --retries "$current/../retries" --build "$out/modules"
python3 "$b/proof_demand.py" "$current" "$e/indices.json" "$e/indices-demand.csv" --shape-table "$e/indices-shapes.csv"
python3 "$b/safety_witnesses.py" --series indices --coverage "$coverage"
python3 paper/scripts/check-call-tables.py --drivers "$current"
```

## Recovering sequences and sharing closed relations

For the original raw folding and reuse experiments use commit
`c47ae6f7fc`. The same revision supplies the fixed-factor CLI used
by the archived `cli_depth.py` experiment above.

The previous release uses the first pass in the [paired driver table](evidence/folds-resumed-c-main.csv).
The [earlier pass](evidence/resources-c-main.csv) fixes all inputs,
the subset blocked at declarations and the original proof workload.
The [CN comparison](../benchmark/comparison/folds/legacy.csv) retains the CN controls.
A continuation first debits the measured native time of both arms against
their limits. It tries the largest affordable factor in 32, 16, 8, 4, 2.
Inputs can share a retry when the largest debit keeps each eligible at
its selected factor. A job replaces both arms together. Tables report
the cost of the retry separately, including proof work. An expired
attempt with incomplete accounting stays open.

[Segment folding](theory/SegmentFolding.v) states the layout and
predicate laws. The [projection replay](evidence/folding-replay.json)
selects earlier proof-only roots whose every comparable alternative
loses explicit cells and gains array views. Rocq projects out pure
postconditions, keeping their terms as inert hints. The original source
heap, quantifiers and spatial demands remain. The program checks the
assumptions of each successful proof individually. These projections
leave the original verdicts unchanged.

The [reuse intervention](evidence/package-replay.json) selects six
arms with at least two candidate proofs from that replay. Both scripts
construct pairs of an original VC and a closed fact. Only the treatment
can import the second projection of an earlier pair. We retain the first
projection as the sole proof attempt. Each pair gets one second. The
enclosing compiler has 60 seconds plus five per root. The four bits
in each pattern correspond to control, reuse, reuse and control. A
separate process runs each arm in each condition.

Run the following checks with the published tables.

```sh
e=paper/evidence
b=tools/benchmark
python3 "$b/next_study.py" "$e/folds.json" --audit --table "$e/folds-c-main.csv"
python3 "$b/continuation_study.py" "$e/folds-resumed.json" --adaptive --first "$e/folds.json" --audit --table "$e/folds-resumed-c-main.csv"
python3 "$b/folding_replay.py" "$e/folding-replay.json" --audit
python3 "$b/package_replay.py" "$e/package-replay.json" --audit
python3 "$b/safety_witnesses.py" --series folds
python3 paper/scripts/paired-availability.py --series folds --check
python3 paper/scripts/check-call-tables.py
```

For raw verification set `joined` and `current` to the earlier and
current fixed runs, each with sibling callback and timing records.
Set `coverage` to the new QCP run of the CN panel. Verification
rebuilds the selections and checks the recorded results. To rerun the
projection proofs, use `--run` with a fresh output path.

```sh
python3 "$b/next_study.py" "$e/folds.json" --previous "$joined" --current "$current" --verify --table "$e/folds-c-main.csv"
python3 "$b/continuation_study.py" "$e/folds-resumed.json" --adaptive --first "$e/folds.json" --current "$current" --retries "$current/../retries" --verify --table "$e/folds-resumed-c-main.csv"
python3 "$b/folding_replay.py" "$e/folding-replay.json" --source "$joined" --verify
python3 "$b/package_replay.py" "$e/package-replay.json" --source "$joined" --verify
python3 "$b/proof_demand.py" "$current" "$e/folds.json" "$e/folds-demand.csv" --shape-table "$e/folds-shapes.csv"
python3 "$b/safety_witnesses.py" --series folds --coverage "$coverage"
python3 paper/scripts/check-call-tables.py --drivers "$current"
```

## Shared witnesses for spatial and pure goals

The previous Scoped configuration used the first pass of the
[C driver study](evidence/resources-resumed-c-main.csv). It records
both arms again after charging loop continuation to the same job.
The [CN comparison](../benchmark/comparison/resources/legacy.csv) reruns
the QCP side and keeps the two CN treatments fixed. The external subset
consists of calls blocked by declarations in Base.

We retain the [first scheduling trial](evidence/eager-resumed-c-main.csv).
The two runs have the same published parent. The first puts assignment
ahead of existing path proofs. The second preserves those proofs' priority.
All statistics use complete runs. We never select a verdict per case
across runs.

The [Rocq development](theory/ResourceAssignment.v) gives conditions
under which the local heap determines the requested payloads and frame
up to permutation. A [separate replay](evidence/assignment-replay.json)
takes the earlier [proof-only inputs](evidence/unified-demand.csv).
A call qualifies if every open root in each unfinished arm has a visible
forward rule and the required postcondition syntax. We keep every
neighboring proof in each affected group. Both treatments compile the
same support code. The control replaces only the final tactic entry with
failure. Replays use fresh processes, one unprojected module per group,
20 seconds per group and both treatment orders. A replay cannot change
an end-to-end verdict.

```sh
e=paper/evidence
b=tools/benchmark
python3 "$b/next_study.py" "$e/eager.json" --audit --table "$e/eager-c-main.csv"
python3 "$b/continuation_study.py" "$e/eager-resumed.json" --first "$e/eager.json" --audit --table "$e/eager-resumed-c-main.csv"
python3 "$b/next_study.py" "$e/resources.json" --audit --table "$e/resources-c-main.csv"
python3 "$b/continuation_study.py" "$e/resources-resumed.json" --first "$e/resources.json" --audit --table "$e/resources-resumed-c-main.csv"
python3 "$b/interval_replay.py" "$e/assignment-replay.json" --rule assignment --audit
python3 "$b/safety_witnesses.py" --series resources
python3 paper/scripts/paired-availability.py --series resources --check
```

The raw checks use three directories. Set `fresh` to the preceding
fixed run, `joined` to this run and `coverage` to the new CN pairing.
Both fixed runs require adjacent callback and timing records.
The following raw assignment replay uses commit `0e7fdb747b`. Rerunning the intervention with `--run` requires a fresh output path. The shape counts
compare the two sides of every parsed alternative. They measure syntactic
occurrences independently of the intervention.

```sh
python3 "$b/next_study.py" "$e/resources.json" --previous "$fresh" --current "$joined" --verify --table "$e/resources-c-main.csv"
python3 "$b/continuation_study.py" "$e/resources-resumed.json" --first "$e/resources.json" --current "$joined" --retries "$joined/../retries" --verify --table "$e/resources-resumed-c-main.csv"
python3 "$b/interval_replay.py" "$e/assignment-replay.json" --rule assignment --source "$fresh" --verify
python3 "$b/proof_demand.py" "$fresh" "$e/unified.json" "$e/unified-demand.csv" --shape-table "$e/unified-shapes.csv"
python3 "$b/proof_demand.py" "$joined" "$e/resources.json" "$e/resources-demand.csv" --shape-table "$e/resources-shapes.csv"
python3 "$b/safety_witnesses.py" --series resources --coverage "$coverage"
```

## Joint checking of original alternatives

The previous tables used the first pass of the
[previous C driver study](evidence/unified-resumed-c-main.csv). The same table
records both arms after the charged loop continuation. The
[CN pairing](../benchmark/comparison/unified/legacy.csv) reruns the QCP side
on every driver and holds the native and ported CN observations fixed.
The [paired comparison](evidence/unified-paired-availability.json) checks
the capture hashes, distinguishes launches from builds and counts a complete
task only when every input has a contract verdict.

```sh
e=paper/evidence
b=tools/benchmark
python3 "$b/next_study.py" "$e/unified.json" --audit --table "$e/unified-c-main.csv"
python3 "$b/continuation_study.py" "$e/unified-resumed.json" --first "$e/unified.json" --audit --table "$e/unified-resumed-c-main.csv"
python3 "$b/entry_dependencies.py" "$e/entry-dependencies.json" --audit
python3 "$b/safety_witnesses.py" --series unified
python3 paper/scripts/paired-availability.py --series unified --check
```

Two diagnostics use only earlier archives. The [entry check](evidence/entry-dependencies.json)
compiles the identity at each unresolved precondition in the scoped run.
The [first-choice check](evidence/unified-choices.json) takes every open VC
on the original CN panel, removes all fallback tactics and rechecks the
original proposition and its assumptions. Each proposed tactic has one
second inside a twenty-second compilation. Neither diagnostic changes a verdict.
The [residual queries](evidence/unified-demand.csv) count a spatial occurrence
when an existential variable occurs in the spatial part of the same disjunct.
The tuple and fold columns count original propositions that pass the respective
syntactic screens. They give no credit for an attempted proof.

For raw verification, `scoped` is the fixed-budget directory described below,
`fresh` the new `final` directory, `old_cn` the original CN coverage archive
and `new_cn` the new one. Both driver studies require sibling `callbacks`
directories and `final.log` files. The retry output lives beside `fresh`.

```sh
python3 "$b/entry_dependencies.py" "$e/entry-dependencies.json" --source "$scoped" --verify
python3 "$b/first_choice.py" "$old_cn" "$e/unified-choices.json"
python3 "$b/next_study.py" "$e/unified.json" --previous "$scoped" --current "$fresh" --verify --table "$e/unified-c-main.csv"
python3 "$b/proof_demand.py" "$fresh" "$e/unified.json" "$e/unified-demand.csv"
python3 "$b/continuation_study.py" "$e/unified-resumed.json" --first "$e/unified.json" --current "$fresh" --retries "$fresh/../retries" --verify --table "$e/unified-resumed-c-main.csv"
python3 "$b/safety_witnesses.py" --series unified --coverage "$new_cn"
```

## Entry scope and interval proofs

The [fixed-budget table](evidence/snapshot-c-main.csv) keeps the result
of Full, the [interval run](evidence/schemes-c-main.csv) and the scoped
run. The last change combines two interventions. We close free entry
parameters at a cut and check cell proposals against the requested
resource and its equations.

The [continuation table](evidence/continuation-c-main.csv) shows the first
pass, both arms of each retry and the final selection. The retry budget
deducts the first native charge. The extra timer covers calls to the
paired runner. There is no second capture or best-of selection.

The interval control uses only the preceding study for selection. Every
remaining root on every unfinished arm of a call must be eligible. Both
treatments keep the neighboring queries, disable checkpoints and use a
single compilation per group with a 20-second limit. They differ at one
tactic entry point. Fresh processes run both orders.

The declaration audit checks an identity proof at each proposition.
The scope audit screens the original roots and attempts to refute
individual pure leaves. The follow-up tracks changes to those statements.
None of these diagnostics grants a call verdict.

```sh
e=paper/evidence
b=tools/benchmark
python3 "$b/declaration_footprint.py" "$e/credit-declarations.json" --audit --table "$e/credit-declarations.csv"
python3 "$b/binder_audit.py" --audit "$e/credit-binders.json"
python3 "$b/binder_followup.py" --audit "$e/binder-followup.json"
python3 "$b/interval_replay.py" "$e/interval-replay.json" --audit
python3 "$b/next_study.py" "$e/schemes.json" --audit --table "$e/schemes-c-main.csv"
python3 "$b/snapshot_study.py" "$e/snapshot.json" --audit --table "$e/snapshot-c-main.csv"
python3 "$b/continuation_study.py" "$e/continuation.json" --first "$e/snapshot.json" --audit --table "$e/continuation-c-main.csv"
python3 paper/scripts/check-call-tables.py
```

For the archived trials let `current` denote the credit run above,
`intervals` the interval run and `scoped` the last fixed-budget run.
Each refers to a separate `final` directory. The last two use the
`frozen.sha256` inventory beside `final.log`. The executor, build
receipt and candidate generator are tracked separately from the fixed
protocol, support library and manifests. These commands require the
archived baselines and an empty output directory. Repeat with `--verify`
in place of `--run`, or add `--verify` where there is no `--run`, to
check the raw reports.

```sh
python3 "$b/declaration_footprint.py" "$out/declarations.json" --source "$current" --run
python3 "$b/binder_audit.py" "$out/binders.json" --source "$current" --run
python3 "$b/binder_followup.py" "$out/followup.json" --before "$current" --after "$scoped" --run
python3 "$b/interval_replay.py" "$out/interval.json" --source "$current" --run
python3 "$b/next_study.py" "$out/schemes.json" --previous "$current" --current "$intervals"
python3 "$b/snapshot_study.py" "$out/snapshot.json" --previous "$intervals" --current "$scoped"
python3 "$b/continuation_study.py" "$out/continuation.json" --first "$out/snapshot.json" --current "$scoped" --retries "$out/retries"
```


The [context experiment](evidence/conditions-context/README.md) holds the
individual tactics fixed and varies the hypotheses in scope. Run
`python3 paper/scripts/check-context-ablation.py` for both orders.
Run `python3 tools/benchmark/family_replay.py` to check the
[specialization counts](evidence/conditions-families.json). Passing the
original staged study directory checks the hashes of the goals, proof batches
and isolated scripts. Adding `--compile` runs Rocq on the isolated scripts
without the alternative tactics.

| Claim | Rocq sources and results |
|---|---|
| Shared payloads and the remaining frame | [ResourceAssignment.v](theory/ResourceAssignment.v), `assign_slots_sound`, `assign_slots_complete` and `assign_slots_exact` |
| Sharing observations across pure conditions | [WitnessFibers.v](theory/WitnessFibers.v), `split_exact`, `determined_left` and `check_exact` |
| Preserving extrema under arbitrary domain extensions at a shared key | [AttainedBounds.v](theory/AttainedBounds.v), `Attained.keyed_exact`, `singleton_exact` and `stream_exact` |
| Recovering an index without assuming distinct payloads | [IndexedObservations.v](theory/IndexedObservations.v), `trial_occurrence`, `indexed_ordered_exact` and `indexed_observations_exact` |
| Simultaneous relation witnesses and choice of start | [CallImages.v](theory/CallImages.v), `simultaneous_choice`, `shared_start_choice`, `independent_start_choice` |
| From local access to reachable observation | [AccessOrigin.v](theory/AccessOrigin.v), `access_origin`, `access_cover_exact`, `access_transfer` |
| Reuse of complete disjuncts on one heap | [ArmCover.v](theory/ArmCover.v), `ArmSharing.parametric_cover`, `cover_reflect`, `essential` |
| Premise search on a finite set of unresolved atoms | [PremiseSearch.v](theory/PremiseSearch.v), `SliceSearch.check_exact`, `group_sound`, `group_exact` |
| A common witness for all interpretations of projected facts | [GuardedProjection.v](theory/GuardedProjection.v), `PureGuards.choice_iff_least`, `live_iff_no_conflict` and `one_indexed_witness` |
| Choice of a disjunct before or after a state | [EntrySpecialization.v](theory/EntrySpecialization.v), `EntryVC.uniform_exact`, `shared_counterstate` and `distinct_counterstates` |
| Scope of immutable inputs at assertion cuts and returns | [EntrySpecialization.v](theory/EntrySpecialization.v), `EntryVC.snapshot_entailment`, `encoded_remainder` and `forgotten_input` |
| Preserving observations and pointwise facts across a prefix update | [IntervalTransport.v](theory/IntervalTransport.v), `IntervalVC.signed_cut`, `across_checked`, `cut_rejoin` and `update_prefix` |
| First witness and disjoint choices under rollback of bindings and type equations | [PatternRollback.v](theory/PatternRollback.v), `failed_frame`, `rollback_first`, `rollback_legal` |
| Transfer rules and the existence of an entry heap | [OpaqueResource.v](theory/OpaqueResource.v), `empty_transfers`, `transfers_do_not_admit` |
| Reusing time across calls in one arm | [ProofCredits.v](theory/ProofCredits.v), `credit_conservation`, `credit_within_authorization`, `credit_maximum_count` |
| Source coverage, unique target decoding and a counterexample for a failed sequence test | [WordSpecialization.v](theory/WordSpecialization.v), `sources_exact`, `decode_exact`, `specialization_exact`, `witness_exact` |
| Reading shared cells at equal length or up to a delimiter | [ObservedWords.v](theory/ObservedWords.v), `common_readback`, `same_count_readback` and `delimited_readback` |
| From legal subheaps to input exclusion and exact recovery | [EntryObservations.v](theory/EntryObservations.v), `spatial_readback`, `exclude_all`, `fixed_word_exact` and `terminated_word_exact` |
| Indeterminacy under two permitted interpretations | [EntryObservations.v](theory/EntryObservations.v), `opposing_interpretations` |
| Borrowing, updating and preserving the frame in one split | [MixedTransfer.v](theory/MixedTransfer.v), `mixed_return` and `mixed_call` |
| Exact matching for a given ground witness | [CallEffects.v](theory/CallEffects.v), `probe_sound`, `probe_complete` and `fixed_frame` |
| Instantiation under quantifiers and separation | `instantiate_exact`, `residual_exact` and `instantiate_reuse` |
| Joint observations for a missing call argument and the coverage condition for completeness | [CallObservations.v](theory/CallObservations.v), `proposed_iff`, `observed_call_checked`, `observed_call_exact` and `unseen_solution` |
| Typed substitution through frames, disjoint scalars and binder shadowing | [ObservationFrames.v](theory/ObservationFrames.v), `observed_entailment_exact`, `observed_scalar_exact` and `observed_unprojected_frame` |
| Local transfer under one binding, branch coverage and the unchanged heap | [LocalImplication.v](theory/LocalImplication.v), `local_observation_exact`, `local_split`, `local_all_branches`, `local_no_match`, `local_plan_sound` and `local_plan_run` |
| One invocation witness across visits, checked frame preservation and the selected postcondition | [BodyWitness.v](theory/BodyWitness.v), `body_unique_scope`, `body_reselection_changes_verdict`, `body_cut_keeps_value`, `body_replay_sound` |
| A finite set of failed visits preserving the viable invocation bindings and the tight bound | [BodyWitness.v](theory/BodyWitness.v), `failures_size`, `failures_exact`, `body_trace_basis`, `body_visits_lower_bound` |
| Partial invariants on disjoint subheaps | [ObservationFrames.v](theory/ObservationFrames.v), `observed_local_exact`, `observed_local_extends` and `observed_local_separates` |
| Capacity of resources admitting repeated splits | [ResourceDomain.v](theory/ResourceDomain.v), `resource_extract`, `resource_budget`, `resource_impossible_key` and `resource_over_budget` |
| Selecting an outcome and transferring a universal check | `checked_choice` and `modular_transfer`, with inclusion and coverage as explicit premises |
| Guarded traces, empty preconditions for pure post checks and preservation of opaque resources | `empty_context`, `reuse_split`, `trace_sound`, `inline_pass`, `inline_counterexample` and `winning_has_run` |
| Instantiating a blocked call from the immediate caller, preserving a hidden resource and unfolding under a continuation | [ContextReuse.v](theory/ContextReuse.v), `scoped_retry_accounting`, `scoped_retry_call`, `failed_retry_feasible`, `hidden_frame_reuse`, `graph_step_sound` and `graph_return_exact` |
| Joint recovery of exported coordinates and one disjoint frame, rollback, read-only observation and call composition | [ObservedPartition.v](theory/ObservedPartition.v), `partition_joint`, `partition_permission_step`, `partition_exact`, `partition_read_only` and `partition_call` |
| Recovery under a progress condition and relative completeness for readable derivations | [ObservedCells.v](theory/ObservedCells.v), `replay_bound`, `recover_sound`, `readable_recovery` and `returned_frame` |
| Separate preconditions and postconditions at every dynamic occurrence | [GuardedChoices.v](theory/GuardedChoices.v), `unique_owner`, `audit_trace`, `provenance_needed` and `no_modular_lift` |
| Observing a private by-value copy up to its storage location | [RecordReadback.v](theory/RecordReadback.v), `project_exact` and `private_copy_invariance` |
| Necessary and sufficient samples for continuation VCs | [ObservationBasis.v](theory/ObservationBasis.v), `indistinguishable`, `finite_basis`, `one_test` and `formula_basis` |
| Coverage of existential assignments under residual guards | [LocalWitnesses.v](theory/LocalWitnesses.v), `pruned_sound`, `local_decision_exact`, `guard_basis_exact` and `projection_basis_exact` |
| Fixed-frame matching, entry replay and checked computations | [FootprintReplay.v](theory/FootprintReplay.v), `shared_complement`, `borrow_exact`, `replay_exact`, `checked_context` and `arrangements_exact` |
| Substituting a projected observation in every continuation | [BranchProjection.v](theory/BranchProjection.v), `substitution_exact`, `exact_cover_decision` and `guarded_projection` |
| Changing the family of precondition matches | [MatchFamilies.v](theory/MatchFamilies.v), `path_transfer`, `strategy_transfer` and `same_paths_different_strategies` |
| Adaptive updates under alternating call and witness choices | [AdaptiveCalls.v](theory/AdaptiveCalls.v), `observation_test_exact`, `rules_exact` and `adaptive_preservation` |
| One test for upward-closed clients of a state relation | [ExactImages.v](theory/ExactImages.v), `image_least`, `exact_post`, `identity_observes`, `exact_continuation` and `exact_return` |
| Fixing a zero test while retaining every allowed value and heap | [BranchProjection.v](theory/BranchProjection.v), `NullObservation.guard_exact`, `continuation_exact`, `proposal_exact` and `undecided_exact` |
| Quantification over arbitrary payloads at a known length | [GuardReflection.v](theory/GuardReflection.v), `spine_exact`, `grid_exact`, `finite_view_sound` and `finite_view_complete` |
| Nested guard coverage and branch selection at permitted returns | [GuardReflection.v](theory/GuardReflection.v), `coverage_iff_uniform`, `negative_witnesses`, `uniform_branch` and `permitted_returns_exact` |
| Frame-preserving spatial composition | [ResourceCuts.v](theory/ResourceCuts.v), `cuts_sound`, `frame_plan`, `compose_cuts`, `no_copy` and `hidden_base` |
| Least sufficient byte grants and obstructions under every split | [ByteTransfer.v](theory/ByteTransfer.v), `sharp_boundary`, `take_union` and `owned_failure` |
| Address shifts, foreign cells, absent bytes and unspecified contents | [FramedAccess.v](theory/FramedAccess.v), `shift_interval`, `foreign_access_denied`, `separating_probe_refutes`, `absent_byte_denies_access` and `unspecified_read_counterexample` |
| Whole-row permutations with a functional key | [JoinedColumns.v](theory/JoinedColumns.v), `joint_permutation_iff`, `nonfunctional_counterexample` and `finite_table_iff` |
| Preservation and minimality for ordered, transparent declarations | [DependencySlice.v](theory/DependencySlice.v), `project_preserves`, `project_admissible`, `project_minimal` and `replay_roots` |
| Substitution and branch exclusion for proofs and reachability | [DependencySlice.v](theory/DependencySlice.v), `all_observers`, `some_observers`, `witness_local` and `projected_calls` |
| Repeated exclusions and residual proof obligations | `shared_contradictions`, `coverage_exact`, `minimum_schedule` and `projected_trace` |

The theories formalize resolved observations with a fixed layout and logical
interpretation. The experiment uses QCP to generate the original goals.

`ExactImages.v` spells out the state-relation semantics of `safeExec P m X`.
Some state satisfying `P` must admit only transitions in `X`. If that state
is uniquely determined as `s₀`, the least admissible postcondition is
`m s₀`. A client preserved by enlarging the postcondition can therefore
test this one image. For a bound computation the client must see the
continuation and its postcondition only through the relation of intermediate
results and states from which every continuation transition satisfies the
postcondition. The identity continuation realizes the least such relation.
`exact_return` applies this rule to one fixed return and exit predicate.
The relation can be empty, so safety alone gives no termination guarantee.

The [crossed experiment](evidence/views-factorial.json) takes every C input
blocked on a modular read in the preceding study. For each executor the
[auditor](../tools/benchmark/view_evidence.py) checks that changing proof
search preserves the native VC list and each available goal and context.
The six new joint successes account for 59 modular roots. The kernel
checks 37, including all 36 that the earlier search left open. QCP solves
21 directly. One has an unsatisfiable counterexample query without a
kernel certificate. The two crossed runs measure verdicts only.

The [earlier projection experiment](evidence/covers-projection.json) records
the input bindings, proposals and perturbations for calls that stopped at
a permission check. [Transfer receipts](evidence/trails-transfers.json)
link the same inputs to the original entrance, exit and client obligations.
Each arm checks its own precondition. Only inline supplies exit columns.
[Negative controls](evidence/trails-controls.json) shorten one exit column.
The checker verifies that every other VC and the final heap remain unchanged
and checks the negation of the original modified guard. The [native replay](evidence/segments-native.json)
checks the two CN runs against the archived inputs, stages and outcomes.
The [first-access controls](../benchmark/comparison/trails/access.json)
distinguish a pointer into the caller's frame from a cell in the callee's footprint.

The [safety certificates](evidence/trails-safety.json) cover failing arithmetic obligations
under valid, disjoint placements of the local words. Each certificate also supplies
a concrete layout. Run `python3 tools/benchmark/safety_witnesses.py --runtime "$RUNTIME"`
with the matching compiled QCP theory to recheck the published goals. With
`--coverage "$COVERAGE"` instead, the checker reconstructs the declarations and
proofs independently from both original execution reports. The main audit
checks the digests and the disjoint categories of safety evidence. These
diagnostics contribute no postcondition verdicts.

Full has [one row per C entry](evidence/trails-c-main.csv), including four
[callback drivers](evidence/trails-callbacks.json). The [fixed comparison](evidence/trails.json)
retains numeric captures for those four inputs. The [binding receipts](evidence/trails-bindings.json)
associate inferred higher-order values with checked entry scripts. They identify the
original proof roots for proposed arguments at a call. [Negative replays](evidence/trails-rejections.json)
separate a refuted substitution from a proof excluding all compatible
bindings. The [model controls](evidence/trails-extern-sensitivity.json)
test the remaining goals under opposite interpretations of missing functions. [Uniform](evidence/trails-depth.json)
and [scheduled](evidence/trails-scheduled.json) retries preserve both first-run verdicts.
See the [experimental protocol](../docs/trails.md) and [remaining obligations](evidence/trails-automation.json).

[Body entries](evidence/trails-body-entries.json) count additional checked
queries separately from the selected entries. Each replay retains the
public postcondition. [Interventions](evidence/trails-body-controls.json)
conjoin a contradiction to each of three clauses in separate runs on
all passing QCP inputs that needed a body witness. Rebuild the receipts
from the full run with the same binary, runtime and original C drivers.

```sh
python3 tools/benchmark/body_entries.py "$run" "$out/trails-body-entries.json"
python3 tools/benchmark/body_controls.py "$run" "$work" "$out/trails-body-entries.json" "$out/trails-body-controls.json" --run
```

Omit `--run` to check existing interventions in the same work directory.
The finite trace theorem concerns decidable observations and a covering
family of legal bindings. The checker can use an individual proved
binding without claiming that this family has been enumerated.

The [binding experiment](evidence/contexts-partition.json) crosses two executors
with two versions of the modules that find and apply imported laws. All earlier
QCP inputs that left an inline call unbound enter both orders. Within each
executor version the comparison checks goal digests on both arms and the inline
observations, including incomplete traces. The [pilot](evidence/contexts-pilot.csv)
precedes the structural filter for proposed witnesses and the change to proof
budget allocation. The comparison keeps the two runs separate.

The [earlier partition experiment](evidence/discharge-partition.json) crosses executor versions
and imported-lemma planners in both orders. The cohort includes every earlier
QCP inline success with a residual modular proof and a local implication.
The [paired analysis](evidence/trails-paired-availability.json) reports verdict
availability on matching code, the baseline external-call subset and the
subset that launches under each comparator. The secondary FormalEval comparison applies the same retry schedule regardless of CN availability. Exploratory paired tests use
one observation per entire task or group. Recheck these two analyses with

```sh
python3 tools/benchmark/partition_study.py audit
python3 paper/scripts/paired-availability.py --series trails --check
```

The historical partition audit reads the two proof modules at commit
`15fe7c92c6dde781278f25296411d354ede409d6`. In a shallow clone, supply
`--contexts-source` with a checkout of that revision.

An earlier [pilot](evidence/bridges-pilot.csv) records a complete run before
changing proof order. Its [batch replay](evidence/bridges-order.json)
keeps the goal and per-tactic budgets fixed. Given the original inline
report for the affected job, run
`python3 tools/benchmark/alternative_replay.py "$report" L8 19 "$out"`
in a fresh output directory. The index identifies the checked sibling
whose receipt retained the original two-root script. Both scripts run
twice. Only the independent full rerun contributes to the main tables.

The [native comparison](evidence/trails-native.json) uses both orders on
the 24 arms of the [previous depth cohort](evidence/conditions-depth.json)
at their original limits. The audit separates changed paths even if the goal
text and dispositions match. The [discovery comparison](evidence/trails-lookup.json)
replays the compiler lookup for the 1,239 proof and quotation requests retained
in the preceding release. It includes cache hits and excludes compilation.
Run the offline checks from the project root.

```sh
python3 tools/benchmark/native_cost.py
python3 paper/scripts/check-lookup.py paper/evidence/trails-lookup.json
python3 tools/benchmark/opaque_model.py
```

To regenerate these experiments, use the archived first run of the preceding
release, the corresponding native executables and the same QCP environment.
The discovery experiment reads the prior Python sources at commit
`7bf9a49436c89014279c35ce339c1db9d7c3c722`. Choose unused output paths.

```sh
python3 tools/benchmark/native_cost.py --source "$prior" --before "$old_exe" --after "$exe" --record "$out/native.json"
python3 tools/benchmark/compiler_lookup.py "$out/lookup.json" --measure "$prior"
python3 paper/scripts/check-lookup.py "$out/lookup.json"
python3 tools/benchmark/opaque_model.py --run "$prior"
```

The [opaque resource replay](evidence/conditions-opaque.json) abstracts
the predicates in the imported interface, substitutes an empty
interpretation and checks each transfer law and each original entry in
Rocq. It diagnoses the limits of the laws. No verdict depends on it.

[Compilation receipts](evidence/trails-requests.json) match proof and quotation
requests to their original owners. The [permission experiment](evidence/sharing-permission-cost.json)
compares native replay at the same binding and verifies that its goal file,
return value and final heap are unchanged. The [counterbalanced experiment](evidence/trails-cost.json)
varies only sharing after entry. The [dependency experiment](evidence/trails-prefix.json)
uses four fresh processes. It varies prefix reuse across distinct dependency
sets and checks the compiler inputs and output digests of all eight goals.
The [lock experiment](../benchmark/comparison/covers/lock-study/README.md)
isolates concurrent compilation on the earlier version. The
[implication experiment](../benchmark/comparison/covers/implications/README.md)
crosses both executor and proof-search versions on all prior open local implications.
Historical proof replays use a [frozen tactic prelude](evidence/joins-proof-prelude.v.inc).
The audit regenerates both proof requests for a retained exclusion using
the prelude associated with each release, including the original guarded
refutations in the earlier observation study.
The [CLI replay](evidence/trails-cli.json)
recaptures each previously limited C call through the public command and
checks the entire pair at the selected bound. The previous [proof replay](evidence/sharing-replay.json)
compiles previous scripts for reopened targets in the new contexts. It checks
root order and layout assumptions and has no effect on the Auto decisions.

The [checkpoint control](evidence/closure-checkpoints.json) replays the
[multi-VC timeouts](evidence/branches-reverse.csv) from the
[preceding experiment](../docs/branches.md) with both schedules. A [separate replay](evidence/closure-replay.json) checks earlier scripts on
unchanged reopened VCs with sixty seconds per batch. It has no effect on
the reported decisions. The [diagnostic of a split axiom](evidence/literal-audit.json) uses the
original failed entries. The audit checks the input, binding, context
and goal again against Full. This diagnostic requires a QCP library
axiom outside Auto's policy and changes no verdict.

Adaptive uses the [same set of drivers](evidence/observers-c-main.csv).
[Primary results](evidence/observers.json), [open obligations](evidence/observers-automation.json),
[projections](evidence/observers-projections.json) and the [controlled replay](evidence/observers-ablation.json)
separate completion of the C path from proof of its obligations. The
[entry receipts](evidence/observers-admissions.json) count successful compilations
and reuse. The [five-call experiment](evidence/observers-entry-cost.json) independently
measures compiler invocations with and without entry sharing. The [depth experiment](evidence/observers-depth.json)
does not replace primary results.

For Scalar, the [C-only table](evidence/streams-c-main.csv) includes the [recovered callback
drivers](evidence/streams-callbacks.json). The [fixed comparison](evidence/streams.json)
and [replication](evidence/streams-repeat.json) keep the same input policy across
versions. The [forward](evidence/streams-vcs.csv) and [reverse](evidence/streams-reverse.csv)
ledgers distinguish changes in goals from changes in decisions.

The [scalar ablation](evidence/streams-scalars.json) toggles one proposal mechanism.
[Integer and Boolean](evidence/streams-projections.json) and [sequence](evidence/streams-words.json)
controls change individual proposals. The [projection study](evidence/streams-slicing.json)
compares two compilation plans. The [independent check](evidence/streams-origins.json)
rebuilds the original declarations and checks all retained reference positions.
The [five-call comparison](evidence/streams-reuse.json) fixes the proof attempts.
The [eleven-call comparison](evidence/streams-sample.json) fixes the workload and
reports the observed difference in proof attempts. See also the
[parser replay](evidence/streams-definitions.json), [loop-bound retry](evidence/streams-depth.json)
and [remaining obligations](evidence/streams-automation.json).

The [zero-test control](evidence/branches-zero.json) holds the post-entry
native invocation fixed while withholding the test answers. The
[finite-index control](evidence/branches-finite.json) instead holds the
earlier original VCs fixed and toggles one proof procedure. These measure
different stages. Their [baseline](../docs/witnesses.md) predates both interventions.

### Previous controls

The [proof sample](evidence/modules-sample.json) checks the same goal and proof
digests under both dependency settings. The [paired measurements](evidence/modules.json)
are computed from the two sets of C driver runs.
The [VC ledger](evidence/modules-vcs.csv) distinguishes unchanged,
changed and absent obligations. The [loader experiment](evidence/modules-definitions.json)
compares resolved definitions, visibility, layout and refusal reasons. The [open checks](evidence/modules-automation.json)
distinguish entry refusals from timeouts after an entry proof.
[Changed proposals](evidence/modules-words.json), [entry replay](evidence/modules-owned.json)
and the [unfolding experiment](evidence/modules-depth.json) have separate ledgers.
The [projection ablation](evidence/relations-projection.json) pairs the same
open goals with and without the shared exclusions. The [smaller batches](evidence/relations-split.json)
retain their original order and raise the aggregate budget. The [load control](evidence/relations-load.json)
compiles each original goal file without a proof suffix. The [declaration study](evidence/modules-sharing.json)
replays previously open multi-group obligations with and without a shared module. The [new executions](evidence/modules-entries.json)
record matching entry proof digests and the checked outcomes of newly completed calls.
The [first sample](evidence/modules-sample-initial.json) records the compiler discrepancy
that led us to repeat the entire dependency comparison.
The [branch counts](evidence/modules-queries.csv)
pair the last native calls by their results and original goals. The
[reverse VC ledger](evidence/modules-reverse.csv) accounts for newly open queries.

## TeSpec ICSE manuscript

[Testing Separation-Logic Contracts for C Before and After Implementation](main.pdf)
uses the IEEE conference format. [The manuscript source](main.tex) combines the
sections under `sections/` and three vector figures. Each figure has one source
for both the paper and the standalone PDF.

## Claims and measurements

The [execution study](../benchmark/formaleval/composition/README.md) reports
paired calls with both execution policies and the two Fulminate configurations
in Table IV. It includes the fresh build identities, input hashes and
[fixed-input regression](../regression/qcp-398/composition/README.md).
Run `python3 -I -S tools/benchmark/composition_study.py` for the offline audit.
The [execution-guided baseline](../benchmark/formaleval/guided/README.md)
defines four disjoint groups of unresolved modular inputs. The 45 groups of CN
examples retain their original measurements.

The [expectation study](../regression/qcp-398/expectations/README.md)
tests models, source examples and interface relationships without C
execution. Run `python3 paper/scripts/audit-expectations.py` to check the
archive. Pass `--base` with a fresh batch of declarations for the source
checks. The 93 controlled observations use eight distinct inputs and one
mathematical model.

The [behavioral tests](../regression/qcp-398/behavior/README.md) compare
required and permitted events on declarations. They include independent
task requirements and a separate controlled study of answer replacement.
Use `bash paper/scripts/check-domain-review.sh /path/to/qcip` to check the
ten additional results about the split-array domain in the original library.


- Table I compares three declaration-only read contracts on four proposed outcomes.
  The controlled experiment uses six initial values and checks all 72 relation
  memberships. Exclusion is a valid decision. Whether a test passes depends on
  the expectation supplied with that example.
- Table II in the [declaration study](../regression/qcp-398/contracts.csv) separates the
  search with no binding from the search with fixed inputs. The rows split
  decisions into the integer core, other complete reductions and partial
  reductions. The columns ending in `_core` give the admission decision before
  the entry and outcome checks. A zero has a corresponding reason. The
  [witness pairs](../regression/qcp-398/variations.json) preserve signed zeros.
  [Recorded observations](../regression/qcp-398/observations.json) are needed only
  for the membership and mutation experiments. Reproduction commands appear in
  the [QCP study](../regression/qcp-398/README.md) and [paired study](../benchmark/cn-qcp/README.md).
- Tables III and IV report the [paired studies](../benchmark/comparison/README.md).
  Table III uses 1,505 source-reviewed inputs from the [CN rerun](../benchmark/cn-qcp/replay/README.md).
  Table IV requires both acceptance of the original and a failure at the altered
  postcondition. The [FormalEval study](../benchmark/formaleval/README.md)
  separates this execution experiment from ground proofs about the declarations.
  [GroundIntervals.v](theory/GroundIntervals.v) proves the reductions for bounded
  goals. [GroundRelations.v](theory/GroundRelations.v) gives the ranked
  traversal and finite covers used by the [structured declaration
  study](../benchmark/formaleval/structured/README.md).
  [OutputWitnesses.v](theory/OutputWitnesses.v) proves the witness and
  exclusion rules for the [paired answer study](../benchmark/formaleval/outputs/README.md).
  [ReturnImage.v](theory/ReturnImage.v) lifts a proof about the return
  to every exit and validates replayed pairs in the
  [uniqueness study](../benchmark/formaleval/uniqueness/README.md).
  [DomainImage.v](theory/DomainImage.v) proves the lifting and replay
  rules for [unbound answers](../benchmark/formaleval/domain/README.md).
  The [independent model experiment](../benchmark/formaleval/intent/README.md)
  compares laws derived from task statements to the original manual laws
  and saves the generated proofs of agreement with seven mathematical relations.
  [ExpectationSources.v](theory/ExpectationSources.v) proves preservation
  of the query at the fixed binding.
- The [398 execution results](../regression/qcp-398/results.csv) use frozen inputs.
  [Rechecking their obligations](../regression/qcp-398/projection.csv) changes
  finite coverage independently of execution verdicts.
- [Joint results](../regression/qcp-398/cardinality/README.md) distinguish
  a missing output from multiple outputs. The build checks the cross-tabulations,
  replays the pinned empty cases and joins the paired mutation controls.
- [OutcomeCardinality.v](theory/OutcomeCardinality.v) proves the two
  violation criteria, bounds of opposite polarity and sufficient rules for
  reusing an exit or a subheap. [QCPDomain.v](theory/QCPDomain.v) proves
  the scoped counterexample translation, fixed-entry rechecking and finite
  coverage. A decision from a supplied projection assumes its exactness
  on legal entries. Admission of the original paths does not imply
  quantifier elimination in the executable checker.
- [EntrySynthesis.v](theory/EntrySynthesis.v) proves soundness and fair
  enumeration for finite derivations, joint bindings, byte partitions,
  postcondition images and fold inversion. It also proves that incompatible
  loads at indistinguishable logical inputs exclude a common normal result.
  The executable search is bounded. The [entry certificates](../regression/qcp-398/cardinality/entries.json)
  record its successful constructions. The replay script reloads the
  declaration, pins the same coordinates, and tests contradictory inputs.
- [Realizability.v](theory/Realizability.v) defines the intersection over all
  bindings with a common visible entry. It proves the visible dependency rule,
  finite conflict bounds, complete finite scanning under coverage hypotheses,
  graph comparison and sufficient constructions. The [replay](../tools/contract_realizability.py)
  rechecks the keys and reconciles pointwise results. The [39 paired controls](../regression/qcp-398/cardinality/controls.csv)
  use three pairwise compatible alternatives with empty joint intersection.
  The formal results assume correct extraction of clauses and applicable
  library lemmas. They do not verify the parser or the SMT solver.
- [AbstractImages.v](theory/AbstractImages.v) factors an outcome through a
  visible decoder, a productive relation and a physical placement. Its 38
  results cover hidden predicates, descent and guarded ranges, transport
  of a representation and exclusion by finite support. The [audit](scripts/audit-cardinality.py)
  compares each new image against its common-outcome receipt and the
  [previous verdicts](../regression/qcp-398/cardinality/abstract-baseline.csv).
- [ExitSynthesis.v](theory/ExitSynthesis.v) proves guard coverage, induction
  over constructor derivations, separation of rewritten resources, ordered
  permutations and bounds for arbitrary-length folds. The executable rule
  recognizers and SMT checks are outside the mechanization. The experiment
  reconstructs [covers](../regression/qcp-398/cardinality/covers.json)
  from the original declarations and tests contradictory postconditions.
- [HullReview.v](theory/HullReview.v) checks the geometric counterexample
  against the imported predicate. [CapacityReview.v](theory/CapacityReview.v)
  proves the packing bounds for the independently reviewed resource equations.
  Run `bash paper/scripts/check-reviews.sh /path/to/qcip /path/to/batch`
  to check layouts and 20 closed results. The links between the declarations
  and these separate mathematical models involve manual review.
- [ContractBounds.v](theory/ContractBounds.v) proves the two directions of
  approximation for entry, membership and two-outcome tests, including
  partial guards, independent exit shapes and projection of observations.
  The execution development
  covers reference execution and observation under its stated premises.

- [PredicateAnalysis.v](theory/PredicateAnalysis.v) models positive clauses,
  their least fixed point, resource transfer, shared-rank inversion,
  functional dependence and selection of an observable coordinate.
  Its hypotheses refer to the interpreted clauses. The source parser and
  SMT encoding lie outside the mechanization.
- [InductiveRelations.v](theory/InductiveRelations.v) checks the greatest
  closed subfamily, typed mutual induction, additive cost equations,
  propagated lower bounds, agreement of two derivations and coverage
  of a pair when either search stops. Its structural rules align calls
  with the fields of a constructor in order.
- [SymbolicConstraints.v](theory/SymbolicConstraints.v) combines shape
  guards, resource equations and dependencies at a common entry. It proves
  projection and exclusion, elimination of finite function applications,
  uniqueness of ordered intervals and the correctness of a finite search
  under coverage and realizability.
- [AffineDecision.v](theory/AffineDecision.v) proves a finite search for
  affine conjunctions over unbounded signed integers. The search reads
  low-order bits and removes cycles in the graph of residual right sides.
- [DecisionCore.v](theory/DecisionCore.v) checks the syntax of guarded
  paths, compiles Boolean combinations into finite disjunctions, and
  proves termination, soundness and completeness. `classify_spec` covers
  unsupported paths, infeasible entries, witnesses and exclusions.
  The executable reference procedure uses the signed search. Auto uses
  SMT for the same arithmetic fragment with a time limit.
- [QCPNames.v](theory/QCPNames.v) relates named satisfaction to indexed
  guards and proves a scalar pair theorem. [QCPTranslation.v](theory/QCPTranslation.v)
  translates scoped finite alternatives into paths. [QCPSpatial.v](theory/QCPSpatial.v)
  proves allocation and erasure of byte witnesses for typed stores, permissions
  and separating conjunction, including exact observations of two heaps.
  [QCPInstantiation.v](theory/QCPInstantiation.v) instantiates the translation.
  Text parsing, the implementation of unfolding, and SMT solving remain
  outside the checked compiler.
- [QCPFloatDomain.v](theory/QCPFloatDomain.v) proves the precise domain
  of numeric identity using QCP's FloatLib. The [review](../regression/qcp-398/review/README.md)
  separates pair classification from results for other inputs.
- [DecisionExamples.v](theory/DecisionExamples.v) executes 19 examples
  including identical guards with distinct observations, unbounded
  coordinates, negative division and empty exit sets.
- [The ablation harness](scripts/ablate-predicates.py) removes both the
  derived spatial summaries and the pure relation analysis by default.
  With `--only-spatial` it removes the spatial analysis alone.
  `--only-inductive` removes the joint summaries and array layouts, while
  `--only-relations` retains the array layouts. Two independent runs disable
  lifting ground assignments (`--only-ground`) and deriving ordering keys
  from intervals and recursive splits (`--only-order`). The
  [comparison](../regression/qcp-398/declaration-comparison.csv) records
  the verdict for each declaration under all six interventions.

## Build and checks

```sh
python3 paper/scripts/audit-measurements.py
bash paper/scripts/check-decision-core.sh
bash paper/build.sh
```

The first command checks the current counts, table cells, shared entries, and
witness differences. The second uses Coq 8.20 to build twenty-seven modules,
run the examples and check 889 closed results. Passing a declaration
batch directory as its argument also checks 78 guard equivalences
and 39 instances of the scalar theorem generated from both source and
exported syntax. Use `bash paper/scripts/check-float-domain.sh /path/to/qcip`
with a compatible QCIP build for the five additional FloatLib results.
Run `bash paper/scripts/check-image-lemmas.sh /path/to/qcip` with
libraries built using the same Coq toolchain. It resolves the lemmas for
abstract transport and sequence images from the archived certificates,
checks source digests and recompiles the providers in a temporary copy.
Of 25 referenced laws, 17 are closed. The other eight import integer
trichotomy through a module parameter. Its type has a separate closed
proof. One deletion lemma also uses classical excluded middle. These
external laws are counted separately from the 1,006 closed project results.
Run `bash paper/scripts/check-slice-review.sh /path/to/qcip` to check
eight additional closed results about the two substring examples.
The scripts run `coqchk` and check the output of `Print Assumptions`. See the [replay instructions](../regression/qcp-398/README.md) for checking generated SMT files.
The full build also checks the older case studies and
theory receipts, builds three figures, and compiles the paper using pdfLaTeX
and BibTeX or Tectonic. The evidence audit reads compacted originals from
Git commit `16982e38ce` and requires that history. The manuscript itself can
be built separately from the paper directory with `tectonic -X compile main.tex`.

The dated studies below record the evolution of the reference model and
the evidence for the case studies. `revision-validation.json`, `citation-audit.md`,
and `formalization-map.md` describe the earlier proof-based testing manuscript.
The [literature study](literature/fulminate-review.md) and
[source index](literature/fulminate-sources.json) document the primary
sources used in that revision.

## CN and Fulminate versions

Both paired studies use CN `b4a2f00923` and Cerberus `c8c085d471`.
The [runtime protocol](../benchmark/formaleval/runtime/README.md) records the
build identities and the separate diagnostic treatments. Older read,
least-root and divisibility case studies retain their historical builds.
See `research-protocol.md` and `evidence/cn-fulminate-version-policy-20261017.json`.

## Evidence and study protocol

- `evidence/case-study-audit.json`: hashes of 99 existing evidence files, six
  read-negation controls, and twelve independent read proof-completion groups.
- `scripts/audit-case-studies.py`: validates that inventory and the reported
  case counts. `--record` is reserved for explicitly reviewed evidence updates.
- `evidence/case-study-notes.md`: exact claim scope and evidence locations.
- `evidence/comparative-case-studies-20261013/`: quantified examples, proof
  receipts, and historical shared-task/allocator investigations.
- `evidence-summary.json` and `scripts/summarize-evidence.py`: the older paired
  archive, proof groups, and original/finite-form controls. These historical
  tables are not presented as a completed benchmark evaluation in the main text.
- `research-protocol.md`: required baselines, per-execution ITP units, model and
  resource accounting. QCP verifies each primary's original contract once;
  it is not treated as a fixed-input testing configuration.

The main manuscript uses `sections/{introduction,motivation,approach,semantics,
case-studies,evaluation,discussion,related-work}.tex`. The normalization algorithm
is included by `approach.tex`, as are the copied-observation and verdict-flow
figures. Older standalone semantics and development material are retained for
provenance and are not included in the current manuscript. The IEEE template
files retain their original licenses.

## Two strategies and their correspondence (2026-10-19)

Both inline and modular strategies are now described in the main manuscript.
In that revision, Theorem 3 gave agreement under a two-way boundary correspondence;
the 2026-10-20 revision moves that stronger result to the supplement.
A sound but weak callee contract alone does not establish the caller's
modular verification. The eight paired runs
under `evidence/strategy-correspondence-20261019/executions/` demonstrate the
difference and an exact-summary control. Modular FAIL is labelled with its
sampled-model scope. No execution certificate is claimed for these runs.

The 2026-10-19 full theory replay covers 12 modules and 102 closed principal
statements, including 14 new correspondence/counterexample statements, with
independent `coqchk` success. The receipt is
`evidence/strategy-correspondence-20261019/theory/report.json`.
The earlier 11-module/88-statement and no-new-experiment statements describe
the 2026-10-17 revision, not this update. This update edits paper files only.

## Verified-specification agreement (2026-10-20)

In the October 20 manuscript, Theorem 3 proved the intended property: when the whole program's
modular specification obligations are verified, arbitrary legal boundary samples
preserve the checked assertions. Inline and modular therefore both return PASS
when execution, coverage and sound VC decisions complete. The theorem does not
require identical states or exact summaries. Incomplete checks remain UNKNOWN.

`theory/VerifiedSpecificationTesting.v` adds 20 principal statements, all closed
under the global context and independently checked by Coq 8.20.1's `coqchk`.
The proof explicitly connects whole original VC sources to verified assertions
and connects complete VC inventories to PASS/PASS agreement. The sampler,
VC generator and report certificates remain implementation interfaces.

`evidence/verified-specification-testing-20261020/report.json` records the new
proof, all available attempt logs and reuse of the hash-matching 12-module/
102-statement receipt. Combined evidence covers 13 modules and 122 statements.
The build checks both receipts. The older strong trace theorem is in
`supplement/mode-correspondence.tex`.
