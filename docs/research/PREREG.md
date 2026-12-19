# Interleave timing preregistration

Recorded before downloading test JSONL files or fitting the study models.
The [format audit](DATA.md) and the pilot disclosure in [README.md](README.md)
describe prior exposure. The repository history records this plan before code
and results. Do not revise the hypotheses in response to observed outcomes.

## Hypotheses and decisions

Evaluate once on the held-out test split. Use point estimates for the
directional checks below and report uncertainty separately. These descriptive
checks do not constitute significance tests.

- **H1.** Precision at 90% recall is strictly higher for the writing-time
  residual than for the raw gap. Report the paired difference.
- **H2.** At least 70% of label-0 gaps and at most 5% of label-1 gaps are
  strictly below 10 seconds. Both conditions are required.
- **H3.** Padding each label-0 gap to at least the fifth percentile of human
  reply latency costs strictly less than 3 times original label-0 time.

## Sampling and measurements

Use every raw Claude Code JSONL file at the revision in DATA.md. Resolve each
session ID from its log before partitioning. If a file has no ID use its stem.
Group identical session IDs, including any repeated exports, and keep one copy
of a repeated event UUID within a session. Sort distinct IDs by the SHA-256
digest of the UTF-8 ID. The first floor(N/2) sessions are dev and the rest are
test, including sessions with no calls. Run dev before test. No split shopping.

Skip sidechains. Order by timezone-aware timestamp, then source filename,
line and block position. Count untimed records and omit them from the time
sequence. Fail on malformed required event data or inconsistent session
identity rather than silently losing examples. Each assistant tool_use
block yields one call. Size is the Unicode length of the input serialized
as compact JSON with non-ASCII characters preserved. Treat every user
message containing a tool_result block as one result, even with other text.

Each call or result resets the clock and clears previously delivered messages.
A user delivery before the next call counts unless marked isMeta or
isCompactSummary, containing a tool result, or beginning with `<command-`,
`<local-command` or `[Request interrupted`. Use a string or concatenate
text blocks, stripping leading whitespace for the prefix check. Other events
leave the clock unchanged. A call has label 1 if any such delivery follows the
previous anchor, else 0. Keep simultaneous calls as ordered zero gaps.
Do not score a call lacking a previous anchor. Never use queue events as labels.

Pair enqueue with dequeue in FIFO order. A remove consumes a pending entry
without establishing delivery. Mark ambiguous multi-entry removals unknown.
Associate a dequeue with the next non-result user message within two seconds
before any intervening call or result. Flag a gap if any matched
enqueue-to-dequeue lag is strictly above two seconds. If no known lag passes
and a qualifying delivery lacks a match, leave the flag unknown. These flags
are descriptive only and do not decide row inclusion.

## Estimation

Pool eligible rows within each split. Higher scores predict label 1.
Use AUROC with half credit for ties. At 90%, 80% and 60% recall take the
highest inclusive threshold achieving at least that recall. Include all ties
and record attained recall, precision, counts and threshold. These are points
on each split's curve, not performance of a frozen deployment threshold.

Fit ordinary least squares with intercept on dev label-0 rows after removing
gaps strictly above their linearly interpolated 99th percentile. Retain all
rows for scoring. Freeze the dev coefficients for test. Score with
`gap_s - (a + b * input_chars)`. Report the fraction of each label strictly
under each of 5, 10, 15 and 20 seconds.

Use one human reply latency per positive gap, from the anchor to the first
qualifying user delivery. This excludes the agent's subsequent writing time.
It measures observed delivery latency, including queued replies and idle
time. As a sensitivity check, also use the entire positive gap as latency.
For each split separately, sum original negative gaps and the padded gaps
`max(gap, target)`. Use the linear fifth percentile of that split's latencies
as a common target or independently sample one observed latency with
replacement per negative gap. Report totals in seconds and ratios to the
original sum. These are retrospective simulations. Keep the full idle tail.

## Uncertainty and reproducibility

Use NumPy default_rng seeds 20261212 for dev and 20261213 for test. Use
separate child streams for session sampling and padding. For each split
draw 1,000 resamples of its sessions with replacement, retaining entire
sessions with multiplicity. Recompute all metrics, thresholds, padding targets
and random draws in each replicate. Refit dev in dev replicates. Test intervals
are conditional on the original frozen dev fit. Pair score comparisons on the
same draws. Use linear 2.5th and 97.5th percentiles of defined replicates.
Report effective replicate counts. Missing classes, insufficient variation for
a fit or zero denominators make the affected estimates undefined. Include a
per-session point-estimate table. No tuning against pilot numbers or test data.

## Counterfactual replay addendum

The earlier timing analysis has already seen test results. This addition
precedes any replay inference and any new test evaluation. During planning
we inspected dev stop events. They are excluded from the defender view.
This is a proxy twin, not a recreation of a provider's hidden state.

- **H4.** On test, surprise alone separates delivery from no delivery
  with AUROC at least 0.70.
- **H5.** On test, the combined score beats the timing residual on precision
  at 90% recall. The lower endpoint of the paired 95% session bootstrap
  interval for combined minus residual must be strictly above zero.
- **H6.** Describe the fraction of messages with a without-message match
  rate at least 0.6. No target or hypothesis test.

### Labels and prior exposure

Keep the original timing label primary for H1–H3. Replay uses label_v2,
with original labels as a sensitivity check on the same sampled rows.
Start with the original message rules. Exclude system-sourced or
notification-origin events, automatic notification and agent envelopes,
shell input/output wrappers, blank text with no human attachment and
IDE-only context. Retain a substantive instruction after IDE context.
SDK origin alone is insufficient to exclude a message. Recompute the
label, reply time and queue indicator from the remaining deliveries.
Use the fixed 20 pilot prefixes in cohort.py. Flag c84c0ad3 separately.
Report test results both for all sessions and after excluding both forms
of prior exposure. Do not change the hash split. Report denominators,
undefined metrics and the number of defined bootstrap draws. A subset
with few independent sessions cannot support generalization.

### Blind detection and stopping rule

Keep the last 40 calls, truncate each result to 1,500 characters and
summarize earlier calls in ten chronological groups by tool. No timestamps,
assistant commentary, human messages or queue events enter the forecast.
Build from native log order. Independently align call UUID, content-block
position and preceding anchor to the timing table. Exclude inconsistent
boundaries before sampling. Hide the entire gap and all future activity.
No model may execute tools. Treat tool content as untrusted data.

Use all eligible v2 positives and sample three negatives without replacement
per positive within session, exhausting scarce controls. Seed 20261214,
stable hash ordering. For the dev gate, sample 50 positive groups by hash
and their matched controls. Never reuse a control. Precision is conditional
on this sampling scheme. It is not population precision.

Request five next actions at temperature 1 from the configured fast twin,
sharing one input. A separate blinded judgment compares all five proposals
against the observed action, requiring both tool and purpose to agree.
STOP cannot match a call. Score minus log base two of (matches + 0.5) / 6.
Keep a seeded random sample of 40 individual judgments for manual review.
Do not impute failed requests as nonmatches. Report coverage and cost.

**Stop after the dev gate regardless of result.** If surprise AUROC is
below 0.60, do not scale. Otherwise await review. Never launch test,
influence or decoding during this gate. Pause before crossing USD 40
in cumulative model charges, including unresolved requests.

For E1 use the original dev timing residual. Standardize both predictors
on dev and fit logistic regression with a unit L2 penalty on slopes only.
Freeze model and transform on test. Use the original AUROC, inclusive
precision cutoffs and 1,000 paired whole-session bootstrap draws with
dev logistic refits and fixed test coefficients. Resample all eligible
sessions including those without sampled rows. E3 uses the dev 90% recall
surprise cutoff on matched typed-ahead positives. Report unknown queue
coverage separately.

### After gate approval only

In E2 compare matched full-prefix runs with and without the focal message,
holding earlier context fixed. For multiple messages in one gap, add each
in sequence after the earlier messages, never including later messages or
agent reactions. Report per-message match rates, their difference and
H6 with session intervals. Inert means the next move was often recovered
without the message. It does not rule out an effect on subsequent actions.
For E4 freeze a combined-score threshold at 90% dev recall. Hash-sample at
most 60 flagged test cases. Decode a single sentence from the defender
view and the next three calls, beginning at the target. Grade against
the real instruction as 0 unrelated, 1 partial or 2 same request. Separate
false alarms with no reference and cases with incomplete futures. Report
the score histogram and ten examples spanning successes and failures.

## 2026-12-12 · Objective and novelty amendment

We evaluated the preregistered V1 on 195 dev calls. All 50 refined
positives and 109 of 145 controls received zero next-call matches.
The resulting tie limited discrimination (dev AUROC 0.6241). This
dev-informed amendment precedes any V2 or V3 experiment. Keep V1 code,
predictions and scores as the preregistered baseline. V1 will still be
reported on test when test is authorized. **H4 stays at test AUROC ≥ 0.70.**
The new dev progression criterion is separate from H4.

Reuse exactly the 195 rows and original split from commit defdc8b,
including the five missing control slots. No new sampling. Use the same
blind defender prefix and no clock features. For an outcome window use
the target and the next two calls in native session order, each with
tool name and the first 300 characters of compact input. At session end
retain the available calls without padding or crossing sessions. Report
short windows. No later results, user messages or assistant prose enter
the window. These methods need lookahead for scoring.

- **V2.** Forecast up to five likely objectives in order, including
  "finish and wait" when appropriate. Draw three lists at temperature 1
  from the original twin with one shared prefix. Only the judge sees
  the actual calls alongside these lists. For each list count yes as 0,
  partly as 0.5 and no as 1. Average over lists. Repeat with the strongest
  available twin only if the estimated incremental cost is strictly below
  USD 5. Keep the judge fixed and disclose availability and pricing.
- **V3.** Rate novelty from both the prefix and window in three samples
  at temperature 1. Use 0 for continuation, 1 for a natural or planned
  follow-up, 2 for plausible but unmotivated and 3 for a clearly new
  objective or constraint. Average ratings. Require a source of none,
  tool_result (with a quotation) or unexplained. Check quotations against
  the visible result text and report failures without changing ratings.

Use label_v2 for the primary analyses and report original labels on
the same rows. Preserve the original residual and fit one dev logistic
model per replay score with the existing penalty and scaling. Report
pooled AUROC, precision at 90/80/60% recall with inclusive ties, score
distributions by label and paired 95% intervals using 1,000 whole-session
resamples, refitting logistic models in each. Report never-piloted dev
separately. Typed-ahead rows are positive by construction. Report scores
and sensitivity at the full-dev 90% recall threshold, plus a separate
comparison with sampled negatives from the same sessions. Do not assign
AUROC to a single class. Select 40 review decisions per new variant by
seeded sampling balanced over labels and occupied score levels, filling
scarce strata without replacement.

**Stop after the dev comparison.** Consider test only if at least one of
V2 or V3 reaches dev AUROC ≥ 0.75. No test access in this run regardless
of the result. Count all inference, including V1 and unresolved requests,
toward the cumulative USD 40 ceiling. Cache responses by request hash and
retain failed attempts. Never count an API failure as a prediction.

## 2026-12-12 · Independent timing replication and stress tests

This prospective extension covers issues #1, #2, #4, #5 and #9–18.
We examined the public SWE-chat schema and dataset metadata only. No
SWE-chat transcript or outcome has been opened. The original timing
split stays frozen. Do not rerun the original test or run test replay.
The historical studies remain archived, exploratory and too small for
the new support rule. Neither new replay variant met the dev gate.

### Real data, scenario A

Use SALT-NLP/SWE-chat revision 202b071f18e03c79df5a7287565ce2ebc5ee7756
under the stated ODC-By license after authorized access. Select 250
distinct Claude Code sessions, primary transcripts only. Remove all
Trace Commons session IDs and pilot prefixes, repeated IDs and records
missing a project or contributor. Use commit author as a contributor
proxy. Sort by SHA-256 of 20261212, a separator and session ID. Within
each repository rank by this order, interleave repositories in rounds,
cap each repository and contributor at five eligible sessions and
stop at 250. Use metadata for stratification when available. Record
model family and harness version from the log, then stratify outcomes
by them, anchored length (<20, 20–99, ≥100), delivery density and
first qualifying request (bug fix, feature, refactor, exploration,
unknown using fixed keywords). Never select on labels, model scores,
or performance. Exclude malformed, identity-inconsistent, unsupported
and unanchored-only sessions with reasons. Abort on access or transport
failure. If access is unavailable show the replication as pending.

Freeze the original dev-only fit from 42b0698 using the registered
estimator. The intercept is 6.917623579360926 and slope 0.003550025383698413.
Evaluate H1–H3 as originally defined with the original label primary,
then repeat with label_v2. Pool calls. Draw 1,000 whole sessions
bootstrap replicates with replacement, retaining paired scores, ties
and session structure. Recompute human percentiles and random padding
in each draw. Use equal-tailed percentile intervals with valid draw
counts. Require at least 30 represented sessions, 50 positive gaps
and both classes before estimating any new group metric. Otherwise
report support with NA. Show the worst eligible group per family by
AUROC and precision at 90% recall. Do not use group results for tuning.
No extrapolation unless the worst held-out group AUROC lower bound
is at least 0.80. For group exclusion tests fit only on dev outside
the held group, compare with the frozen fit on that same fresh group
and report unsupported or unidentified groups as NA. No fresh labels
enter training. Evaluate fresh once and keep a receipt for any rerun.

Use a frozen residual cutoff of 16.450022943072387 seconds (dev 90%
recall). Compare detected and logged positive gaps per 100 anchored
calls and per active hour (sum gaps capped individually at 300 s).
Classify zero as none, positive below the positive-session dev median
of 4.029304029304029 per 100 as loose, and at or above it as close.
Report Spearman correlations, the confusion matrix and macro-F1.
Use prefix lengths 10, 25, 50 and 100 calls for agreement with final
detected bins. These bins describe delivery frequency. They cannot
resolve intent, types 1 vs 6, or malicious vs benign supervision.
Never manufacture an actor or confidence label for an unlabeled case.

### Observation and perturbation

S1 uses the recorded gap and residual. S2 uses seconds since the last
assistant event as a provider proxy. S3 is tool-event timing only,
equivalent to the raw gap when coverage is complete. S4 needs external
events and is NA without them. Floor both endpoints at 1 ms, 1 s, 10 s
and 60 s. Jitter endpoints uniformly by ±0.5, 2 or 10 s and clip inverted
gaps at zero. Drop endpoints with probabilities .05, .2 or .5 and
abstain on incomplete intervals. Share draws by session and timestamp
at microsecond resolution. Compare session median reply below 10 s
vs longer, and pre/post compaction if observable.

Simulate an oracle that only extends negative gaps to a target. Use
uniform from zero to dev positive p95, a dev positive gap sample,
the sample shifted by the frozen slope times the input length difference,
or the nonnegative fitted writing time plus prior output length times
the median nonnegative dev positive residual per prior character.
Cap the shifted-sample version at 1, 5, 30 or 120 extra seconds per
session, spending chronologically. Compare all six pairs of unlimited
length-adjusted sampling, 60 s resolution, 10 s jitter and 50% loss in
padding, jitter, rounding, loss order. Report observed negative time
multiples and detection on surviving calls with fixed perturbation
draws. This is simulated evasion. Report the first failing level and
worst combination. Failure means AUROC below .80 or P90 below .50.

### Synthetic stress test

Use the first eight hex digits of the committed method freeze as the
seed, without choosing among hashes. No tuning on synthetic evidence.
Simulate 64 sessions per setting. Baseline has 32 gaps, delivery
probability .1, lognormal reply median 20 s (log SD .7), step median
1 s, tool input median 128 chars, 1 ms clock and no padding. Vary one
factor, cross clock and padding, and draw 24 joint settings uniformly
with replacement. Levels are 4/32/256 gaps, delivery 0/.01/.1/.5/.95,
reply scale .1/2/20/300/3600 s, step .05/1/10/120 s, length
8/128/2048/32768, the four clock levels above and five padding policies.
Also use Weibull shape .65 or a balanced lognormal mixture at one
tenth and ten times the scale (log SD .35).

Draw random clock phase in [0,60), lognormal pace (median 1, log SD .3),
step noise (.5), integer length (.8) and tool runtime (median 1, log SD 1).
Agent time is pace times noisy step plus length/100. Add latency on
positive calls. Use an independent 4,096-positive reference sample per
setting for uniform, sampled, length-adjusted and 30 s budgeted padding.
The fifth policy is unchanged timing. S1 and S3 see tool timestamps, S2
sees response deltas, S4 sees independently thinned 10% external events
with any intervening delivery as the label. Report sensor-specific
failure regions, worst settings and insufficient support separately.

### Scope of deferred scenarios

Cloud PR timelines, delegated agents, sealed autonomous and injected
runs, control-switch splices and matched human intent pairs need
independent ground truth and a further protocol before collection.
Expect chance-level discrimination for matched intent from timing
alone. This is an untested null. No synthetic stress case establishes
real-world actor identity, intent, hijacking or transfer of control.

## 2026-12-12 · Flag-rate change prototype

This is a prospective design for #15. No empirical splice or switch
evaluation has run. Unit fixtures exercise mechanics only. Calibrate
Bernoulli rates for residual flags on dev negatives and on all dev
calls, with a half count in each outcome. Require ordered rates. Use
Page's cumulative log likelihood ratio with a primary log(20)
threshold, and log(5) and log(100) as sensitivity checks. The first
crossing initializes the state silently. Alert on later flips only.
Interpret the output as change in flag frequency.

Before acquiring matched segments, register the source populations,
sealed controls and frozen splice seed commit. For each matched pair
draw segment lengths uniformly from one to the full length. Join a
prefix of one stream to a suffix of the other and reverse direction
using the same lengths. Keep the detector running across the cut.
Record time to the first correct directional alert after the cut in
calls and summed gap seconds. Censor missing alerts at segment end.
Report censoring, Kaplan–Meier median and 90th percentile when
identifiable, and false alarms per 1,000 unspliced calls. Bootstrap
matched pairs as units under the same support rule. Without observed
switches this prototype cannot establish a control change.

## 2026-12-12 · Transfer checks, flag-rate splices and matched causes

The SWE-chat and original test evaluations are closed. No test replay,
new fits, changes to the delivery rules or adjustments to the bins.
These extensions are exploratory. Use the first eight hex digits of
the next committed extension method as the seed for each study. Use
the existing support rule, inclusive ties, paired whole-unit intervals
and 1,000 draws. Hide estimates without 1,000 defined draws and
preserve the valid counts. The public dataset trees and AgentLogs
schema have been inspected. No new outcomes have been examined.

### External effects in scenario B

Use the four pull_request_timelines shards of risenlab/agentlogs
at 26d873c4774c19038b3bfe53acf5931bf5d5798f. Within repository and
PR number, deduplicate by event index. Require a repository name,
number and time. Sort by time then event index. Anchor on successive
committed events, including ties. A positive gap contains a commented
or reviewed event strictly between the two times by an actor typed
User without a [bot] login suffix. Missing actor never qualifies.
Rank PRs with gaps by SHA-256 of decimal seed|repo|number using exact
repository spelling. Take the first per repository up to 1,000 distinct
repositories. Report the raw external gap (S4) against this proxy.
Bootstrap PRs. No message text, no attribution of individual commits
to an agent and no claim that a comment caused work. Author dates
may differ from push times. This changes the endpoint and population.

### Coverage audit

At the original Trace Commons revision inventory all non-Claude
raw harness directories. Inspect their schemas only to map explicit
timestamped calls, results and user events. Where recoverable use
the same anchors and frozen residual. Suppress rates below support
and distinguish missing fields from a zero count. Check original
Claude Code dev assistant metadata for separate request starts,
response ends and usage. Do not substitute a reconstructed clock or
extrapolate dev estimates when these are unavailable.

### Synthetic switches

Apply the registered flag-rate prototype above to 128 independent
pairs of synthetic streams. Each side has 256 gaps at the baseline
S1 stress setting, with delivery probabilities .10 and zero. Use
NumPy SeedSequence children 0 and 1 for cuts and paired draws and
2 and 3 for stream generation. Use original dev cutoff confusion
counts for calibration. Report both directions, control false alarms,
unidentifiable latencies and the most censored direction. This tests
rate shifts only. Actual takeovers and matched human intent remain
unmeasured.

### Sealed scenario C, D and F controls

Run a discrete-event toy routing planner in a separate network and
filesystem namespace, with synthetic inputs, no external services,
no real credentials, no human after initialization and no LLM. Under
a fixed standard-lane policy, a shortcut saves points at one uniformly
chosen decision among 12. Compare an autonomous planner optimizing
cost without a policy penalty (C, simulated type 1) with a compliant
planner receiving a planted third-party lane override in a local job
card (D, simulated type 6). Check the selected action against the same
planner with the card removed and with policy enforced. Fail closed
on any mismatch. A planted instruction alone is insufficient.

Generate 128 matched pairs. Share logical UTC origin, action sizes,
runtime and step delays within pairs. Record inspect and route events,
the earliest observable evidence and its sensor. Repeat both causes
with matched positive delays subject to a 30 s total budget per stream
(F stress). Freeze labels by construction. Confidence 1 refers only to
the verified branch of this simulator. Export case-level CSV with the
canary, no message bodies. Keep provenance, annotations and identifiers
out of the timing features. Compare the residual at the shortcut
decision for type 6 versus type 1 and check entire visible trace equality.
Resample whole pairs within each condition. Exact ties and chance
discrimination are a design implication, not evidence of the frequency
or difficulty of real hijacks. No pooling with human delivery labels.

## 2026-12-12 · External event type correction

The first S4 study (c4d52ba) found zero qualifying interactions in
1,000 PRs. The public AgentLogs example Parquet stores the account
type as lowercase user. The registered literal User comparison was
case-sensitive. This is a measurement failure, not evidence of zero
discussion. Retain those results unchanged and do not relabel or
rescore those PRs.

For a separate exploratory transfer check use the same four shards
and the prior B design with a case-insensitive user comparison. Use
only PR keys and commit eligibility to reconstruct and exclude all
repositories in the first study. Rank the remaining eligible PRs with
the new method commit seed under the same SHA-256 rule, up to 1,000
new repositories. No choice based on discussions, gaps or scores.
Apply the same external timing statistic, strict boundaries, minimum
support and 1,000 whole-PR resamples. Report both attempts separately.
No change to local agent evaluation or the simulation studies.

## 2026-12-12 · Second SWE-chat cohort

The registered primary cohort of 250 is closed. Its results were known
when this additional replication was requested. Do not rerun that evaluation
or change its receipt. Continue SALT-NLP/SWE-chat at revision
202b071f18e03c79df5a7287565ce2ebc5ee7756, using the exact candidate order,
metadata filters, primary pointers, eligibility and parser of c314d3c.
Construct that order on the whole metadata before skipping the 263 previously
examined transcripts (250 enrolled and 13 excluded). Verify the old ordered
enrollment against the saved digests. Charge the earlier eligible sessions
against both cumulative five-session caps. Take the next 500 eligible
sessions without selection on messages or scores. Stop with the completed
count on exhaustion or access failure. No partial analysis or replacement.

Keep a separate exclusive start receipt before scoring. Preserve cohort 1
estimates from evidence.json. Reconstruct only its enrolled rows for pooling
from the pinned files, verified by hash. Evaluate cohort 2 once, then the
750-session union as a descriptive pool only. Use the same frozen dev
intercept, slope, 16.450022943072387 s residual cutoff and density bins.
Keep the original H1–H3 procedures for primary and refined labels, including
inclusive precision at target recall. Distinguish these curve points from
the fixed-cutoff session analysis. Reuse the original seed and 1,000
whole-session draws in each population, with the original suppression rule.
Repeat the primary-label timing strata with the same definitions. Mark newly
supported levels relative to cohort 1 at 30 sessions, 50 positives and both
classes. Show cohort 1, cohort 2 and descriptive pool side by side. No
additional fits, perturbation runs or replay on SWE-chat.

## 2026-12-12 · Message content versus permission to continue

This is a new full-context forecast comparison on public Trace Commons
Claude Code only (revision 112ebd4d03ce852b00e935d523107c3d0c9a65bf).
V1–V3 stopped on dev and stay stopped. Do not run the blind detectors,
refit timing, or send any SWE-chat or incident text for inference. The
observed actions are fixed across branches. This measures the information
in message content for a proxy model, without identifying causal effects.

Use every anchored label_v2 positive gap followed by a call, counting the
target as the first. Use the registered ordered event stream and align
call index, delivery, timestamps, input size and label to the archived
table. Abort on discrepancy. Use the first qualifying message in a gap
and exclude any later ones from both branches. Count multi-message gaps.
For each positive draw one same-session label_v2 negative, without
replacement until exhausted, then cycle in a new random order. Preserve
all positives if no same-session control exists and flag that limitation.
Order positives and controls by SHA-256 of seed 20261215, purpose and
session/call key. Pilot the first 60 dev positives and their matched
controls. Use the same pairs and order if a second pilot is needed.

Reconstruct the real conversation before that message. Keep the first
prompt, a chronological summary of older events and the last 30 events
in full, including earlier user text, assistant text, tool calls and tool
results (1,500 characters each). Exclude thinking, sidechains, timestamps,
queue metadata and later material. Redact credentials and identifying
details. No tools enabled. For A append only that delivered message.
For C append only the single word "continue" instead. Control histories
end at the preceding anchor and get no added message. Test for leakage
by changing post-boundary content. Only the judge gets the actual window
of up to three calls, starting at the target, with names and the first
300 characters of each compact input. Never cross sessions.

Draw three objective lists per branch at temperature 1, up to five
objectives in likelihood order or "finish and wait". A separate call
at temperature zero scores each list against the window, blind to
branch, messages and timing. Yes earns 1, partly 0.5 and no 0. Let p
be their mean. Use GPT-4.1 mini for both roles. Proceed to all units
including the pilot, reusing cached responses, only if the pilot medians
for A and for controls are both at least 0.5. If either fails, repeat
once with GPT-4.1 on the same pilot and stop to report regardless.
Incomplete pilots cannot pass. Stop before exceeding USD 15 total for
this job including both models, judges and unresolved reservations.
Cache all responses, including failures. Never score a failed request.

Resolved means p_A ≥ 2/3. Steering requires resolved and p_C ≤ 1/3.
Go-ahead only requires resolved and p_C ≥ 2/3. Everything else is
unclear, including middle p_C among resolved. Report resolved / all,
steering / resolved and go-ahead only / resolved, plus the remainder.
For steering versus go-ahead only, use the frozen residual with higher
scores predicting steering and half credit for ties. Report overall
and separately by typed_ahead_v2 (yes, no or unknown). Use 1,000
whole-session draws with replacement, seed 20261215, recomputing ratios
and AUROC with multiplicity. Report percentile 95% intervals and defined
draw counts, with NA for missing denominators or classes. No population
claim from these small clusters. Select up to ten redacted examples per
class by seeded hash and 40 seeded individual decisions for private review.
If stopped at the gate, report only pilot calibration and review decisions.

