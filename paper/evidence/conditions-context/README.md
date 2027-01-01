# Pure context ablation

The sampling frame contains the 444 unproved submissions in 24 proof-only inputs of the preceding paired study. For each input and execution mode we partition the original submitted VCs by the existing proof-group key. We keep a group with a previously open submission when either condition holds.

* The integer-column anti-unifier proposes at least one proof family.
* At least one root contains an existential binder and quotient notation.

Every previously solved member of a selected group remains in the experiment. This yields 176 submissions in seven groups from six inputs, including 150 previously open submissions. The syntactic selection includes a five-root group in which the generated proof does not contain the tested tactic. A source-site count shows whether the tactic was emitted. It does not measure dynamic use.

For each group, the serial harness runs AB and then BA. Each trial starts a fresh Python process and invokes the existing batch checker with one shared 20-second deadline. Its ordinary compiler and Rocq checks run unchanged. All root checks in the group share that deadline. The enclosing process measures wall time across the batch call, including subprocess cleanup, which can finish slightly after the deadline. The single trial lane shares the host with other work. Operating-system caches persist.

* A retains the entire local proof context by executing `idtac` in the ground-proposition candidate.
* B runs `clear` at that same position, removing unused hypotheses. Both arms retain the original fallback and individual tactic budgets.

The archive supplies the original staged VCs. Neither C execution nor a cross-group declaration cache participates in the timed runs. This changes costs relative to a full paired replay. The paired study remains the source for end-to-end coverage.

Run the following from the matching checkout and compiler environment. REPORTS designates the archival main-study run, COHORT its original contexts-open CSV, and OUT a new output directory.

```sh
python3 -B tools/benchmark/context_ablation.py REPORTS COHORT OUT
python3 -B paper/scripts/check-context-ablation.py OUT --write
```

To verify the distributed evidence, run `python3 -B paper/scripts/check-context-ablation.py` without arguments.

* `cohort.csv` lists the selected groups and their original goal digests.
* `trials.csv` records counts and elapsed time for each run.
* `roots.csv` records each original VC, actual generated proof-program digest, digest with the intervention normalized to B, compiler digest when compilation succeeded, status, and audited assumption identities. Empty proof-program digests identify checks that never started. An open audited root has no proof and confers no evidence.
* `summary.csv` records gains or losses reproduced in both orders, and marks a root unstable when either arm changes outcome between orders.

The 598 modular group changed from two of three to three of three checked VCs in both orders. A second change in 580 appeared only in BA. No root was consistently lost. The 598 inline and FormalEval groups exhausted the isolated time budget in both conditions. The comparison supports a local effect on one recurring obligation. Counting repeated runs as distinct solved obligations would overstate coverage.
