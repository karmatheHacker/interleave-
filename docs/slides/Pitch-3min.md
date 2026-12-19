# A Pause Is Not a Person

**Runoscope + Interleave** · Rohith A, Anand B and Krishang Zinzuwadia

Apart Research · Agent Attribution · Three-minute pitch

## 01 · 0:00–0:19 · A pause is not a person

An AI agent takes a shortcut through a lane it was supposed to avoid. Just before that decision, it pauses for nine seconds. Did someone tell it to break the rule? You’re the investigator. Where would you look?

## 02 · 0:19–0:49 · Which agent was told to take the shortcut?

Look at call six. Each bar shows a pause. Both agents waited exactly 8.995 seconds. Which one took instructions?

It was A. We planted a priority instruction in its job card. B simply chose the cheapest route. When we removed the instruction, only A changed course.

We deliberately matched all 24 pauses in this simulation. The clock gives identical evidence.

## 03 · 0:49–1:23 · From a recording to a review flag

What can timing tell us?

Runoscope records the process. Its signed receipt lets us check whether that recording has changed. It can’t identify who directed the agent. We check the Claude Code log against the recorded time window and, when available, its fingerprint.

Interleave then subtracts the time we’d expect the agent to spend writing a command of that length. A long remaining delay triggers review. That 8.995-second pause falls below our cutoff.

## 04 · 1:23–2:04 · The gain held up in 500 new sessions

We froze that correction and tested it on 250 real coding sessions from SWE-chat. Then we repeated the evaluation on 500 more.

On each curve we chose the point that caught 90 percent of logged message arrivals. How often were those flags right?

In the new sessions, raw pauses gave 58.2 percent precision. Adjusting for writing time raised that to 66.9 percent. That’s an 8.7 percentage point gain.

Some messages were automated. The sender is still an open question.

> **Optional HTML cue** · Click **View chart** on slide four. Click **Present** to return. Say “Across all 750 sessions, the descriptive A-U-R-O-C was zero point nine eight seven. That’s how well the score ranked message gaps above other gaps.”

## 05 · 2:04–2:39 · Did the message change the plan?

Did the words themselves matter? On a separate dataset, Trace Commons, we asked a model to forecast the next steps twice. Once with the real message, then with just “continue.”

Of 276 cases, 26 looked like steering and 25 like a simple go-ahead. That left 225 unclear. Even among the 51 clearer cases, timing couldn’t reliably tell the two apart.

These are model judgments. They can’t establish what caused the original action.

## 06 · 2:39–3:00 · Flag the pause. Check the source.

Keep the tool timestamps and input lengths. Use them to decide where to look first. Then check the message origin, the tool results and the approval record before you name a person.

Flag the pause. Check the source.
