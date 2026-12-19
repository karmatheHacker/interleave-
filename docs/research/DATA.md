# Data and log audit

Use `huggingface_hub.snapshot_download` with `repo_type="dataset"` for
`trace-commons/agent-traces`, restricted to `sessions/claude_code/*.jsonl`.
Revision `112ebd4d03ce852b00e935d523107c3d0c9a65bf` listed 28 matching files.
The [dataset card](https://huggingface.co/datasets/trace-commons/agent-traces)
identifies the raw files as authoritative. The web viewer showed 30 rows when
checked. We do not combine the two sources.

## Pre-analysis inspection

We used the first four SHA-256-ranked filename stems for format inspection.
Their in-log session IDs matched the filenames. We require all four to land
in dev after resolving in-log IDs for the full inventory. No test metrics
or test JSONL events were examined for these choices. The public dataset card
includes an automatic preview of some sessions.

On 12 December 2026, a filename-only comparison against the
[indexed public Claude Code directory](https://huggingface.co/datasets/trace-commons/agent-traces/tree/main/sessions/claude_code)
found the same 28 names as the pinned manifest. An indexed listing may
lag live uploads. It supplied no additional cohort. The original split
is too small for the new support rule. Voluntary donations, related
sessions and a single harness limit what the study can establish.
See the original generated counts in RESULTS.md for notification-only
gaps and positive gaps with unknown lag. A delivery is evidence of a
logged message. Its source and effect on a decision remain uncertain.

| Session prefix | What the raw file showed |
| --- | --- |
| 4c09dfa9 | A user message, an assistant response and no tool call. Retain the session in the split. |
| 39082932 | Tool calls and results are blocks inside message.content. The queue contained enqueue, dequeue and remove. Interruptions appeared immediately before some dequeues. |
| da6566ff | User text can be a string. No queue events appeared. Mode records lacked timestamps. |
| 4130c9a7 | User text can also be a list of text blocks. Some user events had isMeta set. |

Titles, last prompts and file-history snapshots can lack timestamps. Queue records
in these examples carried no message ID or text. We infer matches from order and
time, so queued status has measurement error. An enqueue records submission,
not the start of typing.

## Call table

| Column | Meaning |
| --- | --- |
| session_id, split | In-log session identifier and SHA-256 partition. |
| call_index | Within-session call number in chronological order, starting at one. |
| timestamp | Tool call time in UTC. |
| gap_s | Seconds since the preceding tool call or result. |
| label | One for any qualifying message delivery in the gap, zero otherwise. |
| input_chars | Unicode character count of compact JSON for the tool input. |
| typed_ahead | One for any matched queue lag above two seconds, zero for no message or all matches at most two seconds, blank if unresolved. |
| reply_s | Seconds to the first qualifying message from the previous anchor. Only defined for positive gaps. |

Without a previous anchor, gap, label, queued status and reply time are blank.
The session table reports call and usable-gap counts, label and queue counts,
and within-session discrimination. Undefined quantities remain blank in CSV
and null in JSON. Metrics pool calls, with uncertainty clustered by session.

## Full-snapshot audit after scoring

The file `comparia-voting-fields-anon.jsonl` had an in-log ID different
from its stem. The split uses the ID. Timestamp reversals occur in the
source order. The audit in `results.json` records these per session.
All relevant tool, user and queue events in this snapshot had timestamps.

The registered user-message filter also admits messages wrapped in
`<task-notification>` tags. Some other messages begin with shell or IDE
markup. We inspected tags after scoring, counted notification-only positive
gaps and left the registered labels unchanged. The audit counts only
messages that start and end with the task-notification wrapper after
trimming whitespace. This is one identifiable source of label noise.
It is not an estimate of all automated deliveries.

In `sessions.csv`, `unanchored` counts calls without a preceding tool event,
`gaps` counts scored calls, and `unknown_queue` counts unresolved positive
gaps. Columns starting with `gap_` and `residual_` give AUROC, precision,
attained recall, inclusive threshold (seconds), true positives and false
positives. Suffixes give target recall in percent. Rates are fractions.
`delta_precision_90` is residual precision minus raw precision.
In `results.json`, each split has `point` and matching `ci95` entries.
Each interval includes the number of defined replicates. A bootstrap with
no observed examples of a rare event can have zero width even though
the event is possible in a new session.

## Replay fields

The original timing label remains primary. `label_v2` filters automated
origins and wrappers at message level. A gap with a notification and a
separate qualifying instruction stays positive. Shell wrappers alone do
not count as instructions. IDE context followed by a substantive instruction
is retained. `reply_v2_s` and `typed_ahead_v2` are recomputed after filtering.
The session table counts these positives in `label1_v2`.
`piloted` marks the prior pilot and `partially_read` marks the separate
partial exposure. Never-piloted comparisons require both flags to be zero.

The dev replay CSV joins to `rows.csv` on `session_id` and `call_index`.
`masked_text_fallback` marks a call whose credential or contact masking
left a string that could no longer be parsed as JSON. The original judge
request consumed the redacted evidence as plain text. The review exporter
retains this exact text and reports the count.
`matches` counts the five sampled moves judged equivalent. `surprise`
is measured in bits using the preregistered smoothing. `residual` is
measured in seconds using the frozen timing fit. No sampling weights
are applied. The local manual review file gives the actual call,
forecast, sample index, raw judgment, final decision after the STOP
rule and a field for the human rating.

## Paired dev comparison

`variants_dev.csv` retains the original V1 keys, exposure flags, labels,
refined queue indicator and time residual. `window_calls` counts the
available observed actions beginning at the target. The columns `v1`,
`v2` and `v3` are smoothed next-call surprise in bits, mean objective
mismatch and mean novelty, respectively. A numeric suffix gives one of
the three evaluations for V2 or V3. V2 scores yes, partly and no as 0,
0.5 and 1. V3 rates 0 through 3. `source_i` and `verified_i` refer to
the corresponding V3 sample. Verification is blank when no tool result
is cited. The `combined_*` columns are dev-fitted probabilities for
`label_v2`. Only the ignored review and cache files contain text evidence.

In `variants_dev.json`, select `analysis`, the cohort, label rule and
variant. The `surprise_*` metric names denote that variant's standalone
score, including the novelty rating for V3. Every distribution includes
class sizes, quartiles and ties. Discrete scores have exact frequency
tables. Continuous scores have sorted values. The typed-ahead analysis
keeps the full-dev score cutoff fixed when resampling for sensitivity.

## Offline review cases

`inspect_log.py` emits JSONL, one object per call. The following fields
form an allowlist. The export never includes messages, commands, paths,
tool results or session IDs. File times and hashed IDs can still be
identifying and should stay private.

| Field | Definition |
|---|---|
| canary | Benchmark exclusion notice and GUID. |
| id | SHA-256 of a JSON array containing source, session identifier, one-based call index and UTC time. Without a session identifier the parser uses the filename stem. |
| timestamp, earliest_visible_at | UTC tool call time. Input size becomes observable when the call is visible. |
| source, sensor, scenario | Claude Code or synthetic demo, S1 full tool log, scenario A interactive session format. |
| actor_type, confidence | Both null. A delivery proxy cannot provide validated actor labels or calibrated confidence. |
| call_index, gap_s, input_chars | Chronological index, elapsed seconds since the prior anchor and compact JSON length. |
| residual_s, cutoff_s | Seconds above the fitted writing time and the development cutoff. |
| verdict | Review at or above cutoff, below_threshold otherwise. At an unanchored call both time measurements are null and the verdict is insufficient_history. |
| next_evidence | Suggested independent checks selected by verdict. |

## Independent evidence

`evidence.json` stores only aggregate estimates and provenance.
`registration` and `freeze` are the Git revisions of the protocol and
scoring code. `exposure` counts dev, original test and pilot sessions
from the manifest and records exposed test prefixes. No test events
are required to produce those counts. Until authorized enrollment,
`fresh` and `robustness` are null.

Each evidence table has `sessions`, `positives`, `gaps` and `status`.
`point` maps metric names to estimates. `ci95` maps the same keys to
`low`, `high` and the number of finite bootstrap estimates, `valid`.
Null values denote unsupported or undefined estimates. For publication
all synthetic discrimination intervals must have 1,000 valid draws.
The publication filter preserves valid counts and hides any cell with
a single-class resample. It is stricter than the registered sample rule.

| Metric family | Definition |
|---|---|
| gap, residual | Observed interval and length-corrected interval. Suffixes auroc and precision_90/80/60 use inclusive ties. |
| delta_precision_90 | Residual precision minus raw precision on the same sampled calls. |
| labelY_under_T | Fraction of class Y strictly below T seconds. |
| original_s | Total observed class-zero time. |
| reply, full_gap | Target latencies to the first delivery or to the next call. Suffix q05_s is the fifth percentile, floor_s and sample_s are padded totals, and ratio is relative to original_s. |
| cost | Padded time divided by original time on retained negative intervals, before clock rounding. |
| rho, rho_hour | Spearman correlation of session rates per 100 anchored calls or active hour. hour_support excludes zero-duration sessions. Active time caps each gap at 300 seconds. |
| macro_f1, cm_X_Y | Mean F1 across all three supervision bins and session share in logged bin X and predicted bin Y. confusion_counts gives integer counts in bins order. |
| stability | For each registered prefix, agreement with the final predicted bin and mean_detections in that prefix. |
| drop_* | Frozen score metric minus its counterpart when omitting that group from dev. S2 has no fitted parameters. |

### Simulation and observation

`stress.synthetic` identifies generated data and `seed` fixes its random
streams. Each entry in `cells` identifies the design `section` (single
factor, crossed clock and padding, or joint random draw), `scenario`,
`sensor` and primary `score`. The inputs are the latency distribution
(`law`), its `latency` scale in seconds, median `step` duration in
seconds, median input `chars`, delivery probability `rate`, session
`length` in calls, clock `resolution` in seconds and `padding` policy.
`failure` names the missed AUROC or P90 threshold, both, neither, or NA.
`worst` maps each sensor and metric to its lowest supported scenario.
The independent simulation uses no logged messages or timestamps.

### Gated replication

The [SWE-chat card](https://huggingface.co/datasets/SALT-NLP/SWE-chat)
lists ODC-By and requires authorized access. Enrollment needs the
sessions metadata and primary JSONL transcripts. The pinned metadata
uses two primary directories, `transcripts` and `transcripts1`. Resolve
the published pointer and require its filename to match the session
ID. Ignore missing pointers and exclude untimed sessions. Concurrent
downloads are consumed strictly in the preassigned order. A missing
file behind a nonempty pointer or a transport error stops enrollment.
The registered
project and contributor caps preclude supported estimates for individual
projects and contributors. We still export their support under hashed
keys. The contributor identifier denotes a commit author, which may
differ from the operator. Model and harness version are modal observed
families. The task proxy uses keywords in the first qualifying request,
with unknown as a separate group. Only the category leaves memory.

`primary` and `refined` carry the timing checks and hypothesis decisions.
`strata` groups by length, delivery density, model, harness, version,
scenario, task, project and contributor. `worst` and `worst_by_family`
identify the lowest supported estimates. `logo` records group exclusion
fits, excluded dev counts, paired drops and reasons for unavailable
comparisons. `intensity`, `intensity_strata` and `worst_intensity` cover
the supervision bins. `provenance` records source revision, metadata and
enrollment counts, project and contributor counts, exclusions, file
hashes and parser diagnostics. `candidate_pool` is the metadata-eligible
count, `checked` counts parsed or attempted transcripts, `unvisited`
is the remainder after caps and missing pointers. Maxima report final
project and author multiplicities. Positive-gap queue counts distinguish
unknown from known typed-ahead. The receipt stores the simulation freeze,
the fresh code commit and an ordered cohort hash. It contains no event
data. The same conservative publication rule applies to fresh estimates.
Suppress any metric with fewer than 1,000 defined draws, retain its valid
count and exclude it from rankings. The main ranks are checked against
the unweighted implementation within the original scoring pass.

`robustness.cells` gives the perturbation family, level, scenario and sensor.
`unavailable` explains missing measurements. `sensors`, `limits` and
`delegation` describe the observation assumptions. `extrema` records the
best, worst, tied minima, failing cases and first failing ordered level.
Endpoint loss means abstaining when either timestamp disappears. It does
not reconstruct new gaps across missing events. S2 and S3 are proxies.
S4 needs external event links, which the local transcripts do not supply.
