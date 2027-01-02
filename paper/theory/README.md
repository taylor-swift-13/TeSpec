# Mechanized semantic core

## Transporting a guarantee

[ContinuationLinks.v](ContinuationLinks.v) characterizes when a guarantee
survives a change of start and residual computation for every postcondition.
For each permitted source start one target start must suffice for every
target outcome. The proof of necessity uses a single row of the source
relation as the postcondition. A witnessed prefix from the selected start
permits an arbitrary suffix. Applying a Hoare triple at the last cut also
requires a run of that suffix. The file proves composition and the rule for
exporting a closed fact alongside a universally quantified heap obligation.
Two examples separate the choice of start from the choice of outcome and
safety from existence of a return.

## Declaration checks

[ResourceComposition.v](ResourceComposition.v) proves fourteen results
about exact resource inventories and finite sequences of calls.
Equal lengths and agreement of multiplicities on the left support suffice
for a permutation. Removing a fixed demand determines the remainder up to
permutation. Each call fixes one witness before checking all surviving
summaries with the same frame. A continuation may choose a new witness.
The search terminates by structural recursion and is complete for exhaustive
candidate lists and exact entry coverage. Concrete safety requires permission
and successor coverage. Nonempty symbolic alternatives alone do not imply
that a concrete execution exists or that a called function returns.

[ExecutionInstance.v](ExecutionInstance.v) proves thirteen results about
replaying visible transitions. Restricting every exit to the same observation
turns conformance into totality. Each hidden input retains its own local
witnesses. Membership suffices when the input fixes the logical parameters.
Even a larger entry relation may establish this property if every
candidate in it agrees on the parameters.
The finite decision theorem assumes coverage of legal inputs and at least
one witness for each successful extension. The bounds theorems give separate
conditions for certification and rejection without exhaustive enumeration.
The resource lemmas characterize ordered readback, disjoint ownership and
frame preservation over typed keys. Byte-range separation and the validity
of the address translation are premises of applying this model to C.


[ExpectationSources.v](ExpectationSources.v) contributes 39 results on
aligning an independent relation with a visible input. The source image
includes all interpretations of a call. Disjointness transfers to a
nonempty intended relation covered by that image. A conflict with a
single peer cannot identify which specification to repair.
`shared_conflict` uses uniqueness at one binding and existence of a common
outcome. The dependency and finite-table theorems assume a correct graph
and a complete interpretation at the chosen input. The reflection lemmas
transport answer cardinality and realizability through a shared bijection
and instantiate it with integer reflection. The last five results show
that fixing query coordinates lets us replace ground conjuncts by their
proved truth values without dropping spatial conjuncts or local witnesses.
A missing element refutes a required sequence factor.

[GroundIntervals.v](GroundIntervals.v) proves eight results about bounded
universal quantification. Both open and closed upper bounds reduce to
finite conjunctions, including the empty interval. The evaluation tactic
applies the reduction to the original definitions at a fixed input.
Finite lists cover membership guards even with duplicate elements. For
separate bounds, each proposed interval must cover their conjunction.

[GroundRelations.v](GroundRelations.v) adds six closed results. A value of
rank zero is an integer. Each successor rank forms a list of values of the
previous rank. The traversal theorem characterizes leaf tests, including
empty branches. Separate equivalences cover strict intervals, natural
indices, every split of a list and membership of pairs. Equality permits
substitution into an observation at the same argument. The tactics also
compose earlier proofs to instantiate existentials and construct explicit
permutations. Kernel checking validates each successful application.
The conversion of a spatial application to a qualified library predicate
uses reflexivity in the library context. Its abstract layout parameters
are distinct from the closed pure facts in the audit.

[OutputWitnesses.v](OutputWitnesses.v) adds 41 closed results for
constructing and excluding witnesses. Finite support can come from
membership, successive list cuts, an arithmetic guard or a product of
finite domains. The cover must contain every solution before a filtered
enumeration can establish cardinality. A different answer to an indexed
relation refutes an observation only after proving functionality. The
induction proof is specific to the imported relation and is checked with
each use. A depth limit bounds search and carries no semantic meaning.

[ReturnImage.v](ReturnImage.v) adds eleven closed results. The first
legal exit fixes the reference observation. Weakening each branch and
retaining their union gives an upper bound on returns. Constancy on that
bound implies uniqueness. A second full exit refutes uniqueness only
when the observations differ. Absence from a candidate list proves
exclusion only with coverage. The kernel checks each generated proposition.
The link from printed QCP clauses to that proposition and the residual
SMT judgments remain outside the kernel.

[DomainImage.v](DomainImage.v) adds sixteen closed results. Let the entry
and return projections cover the concrete relation. Universal inclusion
in an external answer relation and functionality then lift to complete
exits. Conversely, replay of one forbidden exit suffices to refute
inclusion. The adapter lemma states the extra realization condition
needed to turn a collision into such an exit. The anchor lemma requires
a legal intended output at *every* entry and invariance of the model
under the observation. A finite set of examples cannot supply that premise.

The independent model lemmas separate a contradicted law from a wrong
answer. Only a law entailed by the task can witness a task error. The
remaining lemmas cover fold invariants, interval selection, residues and
unique factorization at a separator outside the field alphabet. Generated
proofs compare functions defined by structural recursion, induction on
fuel or direct conversion. Each saved claim quantifies over the projected
inputs. Reading natural language and extracting the projection from QCP
remain outside the kernel.

[LoopImages.v](LoopImages.v) proves eight results about symbolic loop heads.
Collect exits at every depth. If no further back edge is reachable, their
union gives the full image. A symbolic overapproximation suffices to check
all reachable states when the next layer is empty. The proof assumes
coverage of the entry and each successor and treats safety obligations
separately. It does not verify the C transition implementation.

The `observation_cover` theorem in [OutcomeCardinality.v](OutcomeCardinality.v)
justifies treating repeated expressions in a finite set of output guards as
independent observations. Any real input supplies one such valuation.
The translation must use the same key for the same expression throughout
the disjunction. A failed abstract check gives no counterexample.

[BehavioralTests.v](BehavioralTests.v) gives 42 results about required
and permitted events. The laws cover guarded calls, universal permissions,
per-entry existence, pairs, and finite diagnosis with incomplete bounds.
`strict_projection` shows why a shared observation per binding can fail
to identify a common concrete output. The file proves the semantic rules.
Parsing, translation of external expressions and SMT remain trusted.

[DomainReview.v](DomainReview.v) checks ten separate results using the
QCIP partition relation, including the shortest length at which a cap on
the optimum can exclude a valid input. Its spatial premise abstracts an
owned array. The library check is separate from the declaration audit.


[EntrySynthesis.v](EntrySynthesis.v) studies ground relations with shared
coordinates and disjoint byte graphs. Its 54 results include a finite
derivation criterion, completeness under fair enumeration, postcondition
images, representability by fold inversion and incompatible demands on
one physical store. [ExitSynthesis.v](ExitSynthesis.v) covers all entries
by constructing outcomes under sufficient guards.

[Realizability.v](Realizability.v) intersects the admissible outcomes of
all legal bindings of a visible input. Its 56 results include equivalence
to a conforming execution relation with a normal result on each active
input, transfer by observable keys, and a finite decision procedure.
Given an exhaustive candidate set and an exact validator, each rejected
candidate yields a binding that excludes it. An empty intersection then
has a finite certificate with at most one binding per candidate.
The global decision requires representatives of all active inputs.
A three-binding example shows why pairwise intersection can miss a
conflict. The file also proves the byte graph test, shared rewiring
of successor links, comparator laws sufficient for partitioning and
sorting, and representability of bounded Bézout witnesses.

[AbstractImages.v](AbstractImages.v) proves 38 results about selecting
outputs through a relation on a visible representation. The theorem
`visible_image` permits private witnesses to vary across interpretations.
`image_on_storage` eliminates an unrestricted hidden predicate even if a
physical result admits several abstract readings. The remaining rules
cover productive recursion, guarded folds, rank and storage bounds,
one-hole contexts, support lower bounds, sequence effects and a prefix
of equivalence-class representatives with a minimum in a total preorder.

[SymbolicIntervals.v](SymbolicIntervals.v) proves 55 results on
attained integer bounds, independent slots, flattening coordinates,
order, subranges and buffer layouts. `AffineSlots.check` reduces an
unbounded family of affine intervals to a single search for a negative
size or an empty slot. `check_total`, `check_correct` and
`rejected_position` establish admission and both answers.
[SliceReview.v](SliceReview.v) uses the QCIP definitions directly to
characterize all optimal outputs on two inputs. Its eight closed
results are audited separately.

The [declaration audit](../scripts/check-decision-core.sh) checks 889
closed results across twenty-seven modules. Supplying a declaration batch
also checks 117 source examples, bringing the total to 1,006. See the [build instructions](../README.md#build-and-checks)
for the separate library and review checks.

## Execution and observation

The thirteen modules compile with Coq 8.20.1 using only the standard library.
Current evidence covers 122 principal statements with closed global contexts:
the unchanged 12-module/102-statement replay plus the new 20-statement module.

`InstanceChecking.v` contains the generic execution argument.
It proves:

- strengthening a typed partial binding shrinks its initial-state domain;
- universal correctness transfers to stronger bindings, while nonemptiness
  remains a separate obligation;
- a finite symbolic tree whose obligations are proved covers safe, terminating
  executions from every represented state;
- every reachable state is safe and every terminal state satisfies the postcondition;
- accepted certificates exclude reachable safety/postcondition counterexamples;
- a violating model yields an execution counterexample when every represented
  model is reachable from the initial instance;
- a refutable VC over an overapproximation can coexist with valid executions,
  so VC refutation alone cannot be promoted to a confirmed execution failure;
- checked boundaries retain their input assertion and establish the annotation;
- unfinished nodes cannot have a certificate;
- joint formula/term rewriting preserves observed values;
- existential projection alone can preserve a closed assertion while changing
  its externally observed return value.

The tree has explicit obligations for all-successor coverage, progress,
normalization equivalence and terminal correctness. They are premises that a
concrete executor must justify. The Coq file does not encode C's operational
semantics, sac's AST substitutions, stack allocation or its SMT translation.
Those implementation correspondence obligations remain open research work.
No claim of whole-executor verification follows from the generic theorem.

`CallFrames.v` isolates scalar-cell call semantics in 13 principal theorems.
Call entry copies evaluated argument values into fresh parameter cells and saves
the caller environment. Pointer values retain their referents, including aliases.
Assignments to parameter cells are distinct from writes through their pointers.
Return restores the caller environment, preserves shared writes and the returned
value, and retires callee storage. Nested calls restore the outer invocation's
parameters; returning a local address does not revive its retired storage.
Locations are logical identities, not concrete C addresses. This reference
fragment assumes evaluated, converted arguments and stack-only fresh allocation;
C evaluation order, aggregate layout/copying and dynamic allocation require
additional correspondence proofs.

`LeastRootRewrite.v` proves that the unbounded characterization of a least
integer square root is equivalent to a finite arithmetic formula. It supports
the direct-assertion versus rewritten-monitor comparison in
`benchmark/comparison/proof-oriented/least-root`. Thus a failed translation of
the original assertion is distinguished from impossibility of testing an
equivalent property.

`LayoutBridge.v` gives a computational address interpretation for resolved
aggregate members: a field address is its base plus its byte offset, and a
nested path accumulates offsets. Its 18 theorems establish interval bounds,
containment, alignment, nonzero addresses from positive bases, and byte-domain
disjointness, including arbitrary-depth paths inside disjoint enclosing fields.
Object and field layouts are explicit parameters. The inherited-alignment
theorem requires the field alignment to divide the enclosing object alignment;
unions do not satisfy pairwise field disjointness merely by being well formed.
For positive widths, byte-domain disjointness is equivalent to the interval
ordering disjunction emitted by the contradiction checker. Two positive-width
cells with the same base necessarily overlap, regardless of their contents.
No QCP address axioms are used. Connecting these records to sac layout metadata
and generated VCs, and constructing QCP typed-cell heap witnesses, remain
implementation correspondence obligations. Separate controller certificates
establish selected list, tree and queue instances on both target widths;
they do not establish whole-frontend refinement.

`PreconditionOracle.v` connects the emitted initial VC
`exists eta, ~ (forall h, R eta h -> False)` to satisfiability. A heap witness
implies this VC constructively. The converse states excluded middle as an
explicit theorem premise, with no added global axiom. Refuting the initial VC
is constructively equivalent to emptiness of the whole initial domain. A
counterexample shows why refuting just one disjunct is insufficient. These four
principal statements are closed; the assertion interpretation remains a
parameter. Source, logs and hashes for all five modules are archived in
`benchmark/comparison/proof-audit/precondition-polarity-theory`.

`AffineOffsets.v` adds eight closed statements for common-base cancellation
in integer comparisons and byte-interval disjointness. Typed offsets retain
index times element size. Overlapping offsets still refute disjointness, and
framing the rewritten constraint with another proposition preserves the whole
query. The implementation retains opaque fields and different bases; these
lemmas justify the integer rewrite and do not establish a C implementation
refinement. The six-module replay and new execution evidence are archived in
`benchmark/comparison/proof-audit/offset-normalization`.

Run the replay script from the repository root:

`HeapObservation.v` proves nine statements for auxiliary observations with an
exact local-storage frame. The generic cell type can distinguish initialized,
uninitialized and typed resources. A mask partitions the heap into framed
stack cells and the remaining visible component. Its disjoint decomposition
and uniqueness establish that a lifted assertion checks exactly that visible
component; stack cells and user cells remain owned. An unmentioned visible
cell prevents an empty-heap observation from passing. Two further statements
cover existential observations with witness-dependent frames and establish
the sufficiency of a checked chosen witness. The mask's connection
to C metadata remains a separate refinement obligation. Evidence, including
the first failed proof attempt, is in
`benchmark/comparison/proof-audit/boundary-local-frame`. The extended replay is
in `benchmark/comparison/proof-audit/boundary-local-alias`.

```sh
python3 paper/scripts/check-theory.py --output /tmp/tespec-theory-replay
```

It compiles in a fresh output directory, independently checks the resulting
library with `coqchk`, and records commands, hashes and logs. `Print Assumptions`
for the principal theorems must report a closed global context. The development
contains no admitted proofs or added axioms.


`ClosedListEquality.v` proves five statements for finite integer-list equality:
true/false reflection, instantiated append/reverse comparisons, unequal lengths,
and preservation of an owned-heap observation. This is a denotation-level
contract. The executor's closure checks, integer decoding, constructor identity
and budget behavior still require implementation refinement. The complete
8-module/66-statement replay is archived in
`benchmark/comparison/proof-audit/list-expression-normalization`.

`WitnessInhabitance.v` adds seven closed statements for typed existential
witnesses: unused binders require an inhabited witness type; an empty type
refutes the assertion; self-equality preserves the quantifier for every type;
and integer/list witnesses admit elimination via zero/nil. The nonemptiness
theorem accounts separately for witness existence and heap existence. The
9-module/73-statement replay is archived in
`benchmark/comparison/proof-audit/nominal-existentials`.

`DefinitionNormalization.v` adds seven closed statements for budgeted, licensed
rewrites of joint state/value observations. Stepwise equivalence implies
preservation of observations, initial nonemptiness, obligation validity and
countermodels. Zero budget and blocked reduction retain their input; independent
normalization runs compose. Rewrite licensing is an explicit hypothesis, so
these results do not certify the parser or the executor implementation. The
10-module/80-statement replay is archived in
`benchmark/comparison/proof-audit/definition-normalization-theory`.

The shared-base difference update adds two closed integer statements to
AffineOffsets.v (ten in that module). Exact typed pointer differences use
Z.quot and a nonzero element size. The ten-module/82-statement replay is
archived in proof-audit/shared-base-and-sublist/theory. This extends the
arithmetic denotation lemmas, not the C implementation-refinement claim.

`ObservationTrace.v` adds six closed statements for erasure, lifting, exact observation inventory, membership, satisfaction after discharge, and equality of projected execution sets. The current eleven-module replay combines these with the ten-statement `AffineOffsets.v`; its report is in `paper/evidence/theory-review-20261012/`. The older 86-statement archive predates the two shared-base difference lemmas.

## Conditional strategy correspondence (2026-10-19)

`ModeCorrespondence.v` adds 14 closed principal statements. A sound loose
summary can admit a failing test sample even when the actual body passes.
The positive theorems use a boundary-state relation, equal observation views,
safety/check/terminality agreement, two-way successor matching, and two-way
initial-domain coverage. They derive finite trace correspondence, reachable
failure equivalence, semantic boundary termination, and nonvacuous total
acceptance equivalence. Total acceptance requires progress and all-successor
coverage, so a stuck or unfinished execution cannot pass vacuously.

These are conditional reference-model results. They do not prove that the
current modular sampler satisfies the interface, that a single sample covers
a loose contract, or that finite-resource UNKNOWN reports agree. Lifting
boundary termination to C requires finite segments without hidden divergence.
The full 12-module, 102-statement replay is archived at
`../evidence/strategy-correspondence-20261019/theory/report.json`, with compressed
compiler/assumption and independent kernel logs.


`VerifiedSpecificationTesting.v` proves agreement under fully verified modular
specifications, independently of the stronger trace correspondence above.
It covers arbitrary legal contract samples, invariant initialization/preservation/
exit, framed assertion sampling, preservation of selected checks, and both
completed modes returning PASS. Distinct legal outputs are explicitly allowed.
The final four principal statements bridge verified annotations to each whole
original VC and then to the completed original-inventory report. Faithful source
inclusion, exact original targets, full inventory coverage and sound completed
decisions are explicit interfaces; no concrete C implementation refinement is claimed.

The 2026-10-20 receipt is
`../evidence/verified-specification-testing-20261020/report.json`.
All 20 principal statements are closed and independent `coqchk` succeeds.
All available development logs, including three failed initial proof attempts,
are retained. The 12 unchanged modules are reused by source hash; this revision
does not pretend to have rerun those modules. The replay script now includes
all 13 modules when a fresh full replay is requested.

## Specializing a sequence entailment

[WordSpecialization.v](WordSpecialization.v) separates the quantifiers on
the two sides of a loop obligation. The source lists range over every
partition of a permutation, including empty pieces and duplicate values.
On each guarded branch, fixed signed lengths determine the target cuts.
The final piece consumes the remainder. A negative length and a prefix
larger than the available word both fail. `specialization_exact` proves
the finite check equivalent to the original universal-existential statement
when the guard and residual test are decidable. `witness_exact` returns a
guarded source with no acceptable target on failure. The tactic can also
suggest values outside that fragment. Only successful proofs of the
original QCP roots count as discharges.

## Choosing resources with deferred type checks

[PatternRollback.v](PatternRollback.v) compares two searches on ordered
rows of candidates. The reference enumerates witnesses on separate copies.
The other search records the lengths of two lists before each choice.
Bindings have unique keys and fresh insertions. The matcher observes
lookups and the ordered list of pending tests. Candidates can leave
additions behind even when a match or the final type check fails.
`failed_frame` and `rollback_first` prove that the caller recovers its
store on failure and selects the same first witness on success.
`rollback_legal` proves that selected candidates use distinct resources.
These results concern observations of the abstract matcher. Layout,
ownership of allocated C objects and the concrete hash table remain trusted.

## What can supply an opaque resource?

[OpaqueResource.v](OpaqueResource.v) interprets a whole resource and every
residual resource as false on every heap. This differs from the predicate
holding on the empty heap. `empty_transfers` checks five split, merge and
borrow laws for any payload predicate. `transfers_do_not_admit` rules out
deriving an entry for every model of these laws whenever the entry demands
the whole resource on some subheap. A particular interpretation may still
admit that input. Refuting entry in every interpretation needs a separate
argument, such as a required split with an impossible payload.

## Entry values after an assertion

[EntrySpecialization.v](EntrySpecialization.v) uses typed variable identifiers.
`EntryVC.snapshot_entailment` moves closed assignments outside the
antecedent support into the consequent. It retains the remaining input
constraints. `encoded_remainder` allows dropping them when the antecedent
entails them. The rewriting laws cover disjunctions and separation and
mask local quantifier binders. `forgotten_input` shows what goes wrong
when a fixed parameter is quantified without its binding. The generator
is responsible for correct support, binder identity and entry evidence.

The same file treats a finite disjunction of universally quantified
goals. `uniform_exact` lifts a decision from observations preserving a
failure of each alternative whenever one exists. `shared_counterstate`
characterizes when the choice can move below quantification for every
subfamily. A single state must falsify all alternatives that can fail.
`distinct_counterstates` shows why covering a Boolean domain by testing
both values separately can give a false positive for the outer choice.
All claims use a fixed interpretation and a Boolean decision for each
alternative at each state. Unknowns do not supply Boolean decisions.

## Cutting a resource at a symbolic index

[IntervalTransport.v](IntervalTransport.v) models a word by a map from
integer positions to typed slots and an encoding of its elements as
optional integers. An uninitialized slot still carries permission.
In module `IntervalVC`, `signed_cut` admits precisely the in-bounds cuts,
including both endpoints. `across_checked` reduces a pointwise property
to guarded integer indices. `across_join` accounts for the index shift on
the right. `update_prefix` combines a length-preserving local rule and
a suffix implication with the call semantics. Given an owned word,
an arbitrary frame, a true guard and exact demand and production, the
probe succeeds. Resuming preserves the frame, slot ownership and all
observations outside the demand. The reassembled word satisfies the
postcondition at every position. The caller supplies the encoding,
the summary and the local rule. Each concrete use of a library lemma
still needs a proof in the original QCP context.

## Folding typed segments

[SegmentFolding.v](SegmentFolding.v) fixes a base address and a positive byte stride.
Each element owns a nonempty list of typed cells at relative offsets within
that stride. The caller supplies the predicate laws for the empty interval,
a singleton and concatenation on legal heaps. `segment_regroup` allows any
grouping of adjacent raw elements and abstract blocks with the same word.
`segment_fold_exact` proves that checking the bounds and heap legality and
removing the translated cells decides precisely these framed assertions.
`segment_frame_apart` and `segment_frame_unique` give a disjoint remainder
unique up to permutation. Padding may belong to the frame.

For the converse, assume that at each admitted index two rows equal up to
permutation encode the same value. `segment_first_row` filters the owned
cells by the next row's start address. Cancelling that row and repeating
determines the word, including its length since every row is nonempty.
`segment_word_unique` allows different groupings of the same legal subheap
at a fixed starting index. `segment_framed_word_unique` also allows a common
frame in any order. Once a candidate satisfies the spatial assertion,
`segment_owned_pure_exact` and `segment_pure_exact` reduce existence of a
word satisfying an additional pure predicate to that predicate on the
candidate, respectively on the exact subheap and with a fixed frame.
Finding the candidate and deciding the pure predicate remain separate tasks.

## Recovering shared witnesses from resources

[ResourceAssignment.v](ResourceAssignment.v) starts with disjoint resource
slots for one alternative. A key records a predicate and its known arguments.
`assign_slots_sound` accounts for each occurrence once, either in a demand
or in the frame. `conflicting_slot_values` shows why two demands that
succeed separately can fail when they share a witness. When each key
determines its payload, `assign_slots_complete` recovers all requested
values and the frame up to permutation. Under this condition,
`assign_slots_exact` reduces existence to the remaining check if it depends
only on those values and the unordered frame. The bounded tactic checks
its proposals against the original entailment in Rocq. Its search can
leave a valid entailment open.

## Recovering an index from typed slots

[IndexedObservations.v](IndexedObservations.v) fixes a type tag, payload,
base address and positive stride. Given decidable equality on tags and
payloads, `index_at` matches both and keeps the integer quotient only when
the address reconstructs exactly. `trial_indices` preserves repeated matches.
Each trial removes one occurrence and tests the index guard and the remaining
goal together. `indexed_ordered_exact` permits any goal on that index and
the ordered remainder. `indexed_observations_exact` gives the multiset
equivalence when permuting the remainder preserves the goal. The equivalences
cover exhaustive trials. The bounded Ltac search proposes indices, and Rocq
checks each successful proof against the original entailment.

## Spending time saved on checked obligations

[ProofCredits.v](ProofCredits.v) considers one arm of a job. A bill records
the allowance and elapsed ticks of an admission or a positive proof batch.
The latter includes all of its local retries. A bill can forfeit unused time.
`credit_conservation` accounts for spent time, forfeited time and the
remaining signed balance. Rounding charges up only decreases this balance.
`credit_admission` characterizes when all groups of a call can reserve at
least one time quantum. `credit_within_authorization` bounds elapsed time
by the sum of the original allowances when each attempt meets its limit.
An overrun incurs a debit. After settlement, `credit_after_settlement`
bounds the same elapsed ticks even with overruns if the closing balance
plus forfeited time is nonnegative. This test uses the rounded charges
on the account. The runner supplies clocks and bill identities.
`credit_full_batches` gives the threshold for splitting a group while
keeping a full time allowance for every resulting batch.

For fixed prices, `credit_maximum_count` proves that a prefix of the
sorted list pays for as many calls as any affordable subsequence. The
dynamic scheduler can give a call more than the minimum and return
unspent time. The theorem concerns affordability at fixed prices only.

## Reusing declarations after an interruption

In [DependencySlice.v](DependencySlice.v), `project_absorption` shows
that a request for fewer slots recovers the same live inputs and ordered
declarations from the first slice as from the original program. At a
write that also reads its destination the old value can become live
again. The proof accounts for these reads before proceeding backwards.
`project_packet` allows overlapping requests in any order. The converse
in `project_packets_exact` quantifies over declaration programs. One
write to a missing slot distinguishes the two projections.

The executable checker keeps the declarations of the first request.
It checks every remaining goal in that environment and can reuse an
audited object when the compiler and dependencies agree. The proof
assumes resolved reads. The emitted source and Rocq name resolution
are checked separately.
