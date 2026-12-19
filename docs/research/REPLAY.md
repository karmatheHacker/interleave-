# Was this step likely without a new message?

**Stopped on dev.** Neither new standalone detector passed the progression
criterion. The [comparison](RESULTS.md#objective-and-novelty-comparison-on-dev)
preserves the failed variants, label sensitivity and the few typed-ahead
observations. No replay result is available for the original test or
fresh cohort. The paired influence and decoding designs remain unrun.

## Objective and novelty comparison

The [dated amendment](PREREG.md#2026-12-12--objective-and-novelty-amendment)
keeps the V1 baseline fixed. The comparison reads only the enrolled dev
sessions. The CSV digest locks the rows, ordering, labels, exposure flags
and baseline scores. The original delivery label and the refined label are
evaluated on the exact same calls.

V2 forecasts up to five objectives in each of three independent samples.
A separate model request judges each list against the observed sequence.
V3 directly rates the sequence relative to the defender prefix. It must
identify a source and quote any tool-result evidence. Only exact substrings
of a visible prior result count as verified quotes. Both methods require
up to two subsequent calls before scoring. They are retrospective detectors.
The final calls of a session use the available window and never borrow
actions from another session.

The strongest model available to the project at the time of the run was
GPT-6.3 Astra. The [standard API rates](https://developers.openai.com/api/docs/pricing)
are recorded in `replay.toml`. Preflight uses actual redacted prompts,
o200k_base tokenization, one shared prefix, uncached rates, maximum output
length and a second request for the judge. The stronger run is skipped above
the amendment's cost limit. This cannot establish a model ceiling.

The review sample takes one seeded decision per distinct call. Within
each label, sample one call from each occupied score level before taking
another from the same level, skipping depleted levels. The review set
is intentionally balanced and cannot estimate population agreement
without weighting.

## V1 dev checkpoint

The original V1 run stopped at the dev gate in the [addendum](PREREG.md#counterfactual-replay-addendum).
The target is a delivered instruction under the refined rule. We also
score the same sample with the original labels. The scoring model sees
only the tool stream in file order. It never gets a label, event time,
typed-ahead indicator, target action, gap text or operator message.
The independent judge request sees the observed tool and input plus
the five forecasts. The judge uses the same model snapshot as the twin.
The manual audit is important because their errors could be correlated.

The eligibility check, outside forecasting, requires the native and
timing anchors to agree. It also removes targets with a later tool event
already present in their file prefix. Clock metadata is discarded before
building the context. Strings in tool content may still include indirect
time cues. Obvious ISO date-times, contact addresses and credential
patterns are masked. No tools are enabled in the inference requests.

We use the [GPT-4.1 mini snapshot and prices](https://developers.openai.com/api/docs/models/gpt-4.1-mini)
with [Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create).
Each twin request produces five samples at temperature one. The comparison
request produces five binary decisions at temperature zero. No completion
is treated as a negative on API failure. The ledger charges reported
token usage and retains reservations for uncertain requests. The preflight
estimate tokenizes actual prompts with o200k_base, assumes no cache discount,
allows the output limits and budgets for repeating the forecasts in the
judge input. It is an estimate. A separate byte-based reservation guards
the cap before each request.

This is a proxy model experiment. The original Claude snapshot, full
application state and decoding settings cannot be reconstructed from these
logs. The dev gate is exploratory. The amendment allows the typed-ahead dev
analysis. No test replay, influence analysis or decoding runs before review.

## Deferred full-context design

1. **Define a local counterfactual.** At each eligible call, restore the prefix
   through the preceding tool call or result, keeping the original task and
   all earlier instructions. Hold tool availability, system prompt, model
   snapshot, decoding settings and observable environment fixed. Keep intervening
   non-operator context only if it precedes the first new message. Do not leak
   the observed next action, its result or assistant text produced in response.
2. **Run paired branches.** In one branch deliver the observed intervening
   messages in order. In the other withhold them. Let the model request its
   next tool, wait, ask for input or stop. If the harness needs a user turn,
   record waiting instead of injecting a new "continue" prompt. Compare branches
   over repeated samples with paired seeds where available. Use an isolated
   simulator with recorded tool state and no live side effects.
3. **Score actions.** Lock tool-specific equivalence rules on dev. Compare tool
   name and canonical arguments, retaining materially different targets and
   parameters. Count waits and stops separately. Measure the change in probability
   of the observed action when messages are restored. Use repeated identical
   no-message branches on negative gaps to measure ordinary sampling variation.
4. **Evaluate.** Test the replay score, timing alone and their combination on
   held-out sessions at the same recall targets. Bootstrap whole sessions.
   Report coverage and failure causes. Treat divergence in both branches as
   weak evidence. A rare action in the withheld branch is informative only if
   restoring the message makes it reliably more likely.
5. **Limit the claim.** Log model/version availability, missing system state,
   redactions, compaction, branching and unobserved approvals. Mark exact replay
   unavailable if the original model or state cannot be recovered. Assess any
   substitute model separately. Check data permissions and sensitive content
   before transferring traces. A local effect of a delivered message cannot
   establish operator identity or exclude earlier human influence.
