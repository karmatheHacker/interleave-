# Explaining Interleave

**Start with a tool call.** A result arrives, the agent waits, and the next
tool call appears. An investigator has the tool log but no chat history.
Which intervals should they check against an independent delivery record?

### What is a positive example?

The gap starts at the preceding call or tool result. A qualifying user
message delivered in that gap gives it label 1. Label 0 means we saw no
such delivery. A single instruction can guide many later actions. A person
can supervise silently. An automated notification can resemble a person.
We keep the original definition and separately apply a stricter filter
called `label_v2`. Queued messages can arrive quickly after a long wait.
Missing queue links remain unknown.

### What does the reviewer score?

The first score is elapsed seconds. A long input can itself take time to
write. To allow for that, we fit a line from input length to elapsed time
on development negatives after trimming the slowest tail. The residual
is the gap minus this expected time. This adjustment can help when writing
dominates the pause. It can also remove signal. H1 checks whether it helps
precision at the same recall target. The reviewer can score a call only
once its timestamp and input length are visible.

### How do I read the tables?

- **AUROC** is the chance that a random positive ranks above a random
  negative, giving half credit to ties.
- **Precision at 90% recall** asks how many flags are correct at the
  strictest cutoff that catches at least 90% of positives. Every call
  tied at the cutoff gets in. This evaluation uses labels to locate a
  point on a curve. The offline reviewer instead uses a fixed cutoff
  chosen before seeing a new log.
- **Intervals** come from repeatedly resampling whole sessions. Calls
  from the same session share context and pace. Treating them as
  independent would hide that dependence. Different sessions may still
  share a contributor. NA means the evidence cannot support a number.
- **Time multiple** divides total delayed negative time by its original
  total. The floor raises only gaps shorter than a low percentile of
  delivery latency. The sampled version draws a separate target for
  every negative gap. Neither shortens a gap. These are simulations.

### How do we avoid fooling ourselves?

We split by session and registered the timing hypotheses before seeing
original test results. A prior pilot overlapped that split. The README
records exactly which test sessions were exposed. The first replay
checkpoint was exploratory. Forecasting tool calls produced many tied
scores and the later variants missed the stricter gate. We stopped there.

The separate SWE-chat registration freezes the original development fit.
For a **leave-one-group-out** check, remove development sessions that
share a group with the evaluation sample, refit, and compare on those
same evaluation sessions. A missing group ID, an empty training set or
too little support can make this comparison impossible. We show those
limits explicitly.

### What would break the result?

Open [the explorer](explorer.html) locally. Switch to the synthetic
stress test. Keep S1 and no padding
selected. Change only the clock from milliseconds to minutes. Then restore
the clock and try sampled padding. The same synthetic calls can become
hard to distinguish when timestamps are coarse or a controller chooses
to wait. A good ranking can still leave many false alarms when deliveries
are rare. S4 asks whether any delivery occurred between sparse visible
effects, so its target differs from the other sensors.

These are generated cases with a seed derived from the frozen code.
They show conditions where the method can fail. Only independent
real-world evaluation can tell us how often those conditions occur.

### What should a responder conclude?

Check the delivery log, queue, tool runtime, authorization and target.
No recorded delivery fits both autonomous behavior and an agent following
an injected instruction. Frequent delivery can reflect close direction
or automation. Timing alone cannot identify the person, infer intent or
prove that instructions changed the action.
