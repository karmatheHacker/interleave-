# Interleave timing results

Label 1 means a qualifying message arrived before the call. Label 0 means no such delivery was logged.

Brackets show 95% percentile intervals from 1,000 whole-session resamples per split. Test intervals hold the dev fit fixed.

| Split | Sessions | Calls | Unanchored | Label 0 | Label 1 | Typed ahead | Unknown lag |
|---|---:|---:|---:|---:|---:|---:|---:|
| dev | 14 | 2,736 | 13 | 2,574 | 149 | 5 | 43 |
| test | 14 | 1,528 | 14 | 1,379 | 135 | 5 | 52 |

Post-run format audit found 6 dev and 2 test label-1 gaps with only task notifications. Both splits retain the registered labels.

## Discrimination

| Split | Score | AUROC | P at 90% recall | P at 80% recall | P at 60% recall |
|---|---|---:|---:|---:|---:|
| dev | gap | 0.961 [0.949, 0.974] | 31.6% [23.5%, 47.5%] | 50.2% [32.6%, 65.0%] | 63.4% [50.7%, 75.8%] |
| dev | residual | 0.974 [0.961, 0.992] | 44.3% [32.4%, 82.2%] | 59.7% [47.4%, 92.8%] | 70.9% [63.4%, 91.7%] |
| test | gap | 0.976 [0.967, 0.982] | 60.4% [36.5%, 76.5%] | 68.4% [44.3%, 86.9%] | 80.2% [53.9%, 95.8%] |
| test | residual | 0.988 [0.982, 0.994] | 79.7% [57.6%, 90.7%] | 82.4% [63.4%, 93.1%] | 90.0% [70.4%, 96.2%] |

At 90.4% test recall, 80 of 202 raw-gap flags (39.6%) had label 0. At 90.4% recall, 31 of 153 residual flags had label 0.

## Share below each gap limit

| Split | Label | 5 s | 10 s | 15 s | 20 s |
|---|---:|---:|---:|---:|---:|
| dev | 0 | 40.5% [29.6%, 53.4%] | 71.3% [60.5%, 82.6%] | 81.4% [72.6%, 89.7%] | 86.4% [79.4%, 93.1%] |
| dev | 1 | 0.7% [0.0%, 2.6%] | 1.3% [0.0%, 4.2%] | 4.0% [1.6%, 7.2%] | 6.0% [1.9%, 10.2%] |
| test | 0 | 56.4% [50.2%, 60.9%] | 80.7% [76.6%, 83.7%] | 87.5% [84.2%, 89.8%] | 91.0% [88.4%, 93.0%] |
| test | 1 | 0.0% [0.0%, 0.0%] | 0.7% [0.0%, 1.6%] | 2.2% [0.0%, 5.1%] | 4.4% [1.2%, 9.2%] |

## Padding label-0 gaps

Reply time runs from the prior tool event to the first qualifying delivery. The sampled policy draws one reply per gap with replacement.

| Split | Original s | Reply p05 s | Padded s | Floor multiple | Sampled s | Sampled multiple |
|---|---:|---:|---:|---:|---:|---:|
| dev | 30,474.7 | 9.90 [2.40, 14.61] | 39,651.2 | 1.30 [1.01, 1.63] | 6,319,974.9 | 207.38 [75.84, 362.33] |
| test | 12,904.7 | 15.85 [7.65, 19.91] | 26,057.2 | 2.02 [1.32, 2.49] | 934,689.8 | 72.43 [13.76, 187.06] |

Longest test reply time was 47,257.9 s. Using the entire positive gap as latency gave test multiples of 2.56 [1.85, 3.15] for the floor and 64.04 [17.85, 188.17] for sampling.

## Preregistered test checks

- **H1 met**. Residual minus raw precision at 90% recall was +19.34 [+9.36, +29.98] percentage points.
- **H2 met**. The under-10-second shares were 80.7% for label 0 and 0.7% for label 1.
- **H3 met**. Fifth-percentile padding cost 2.02 times original label-0 time.

## Test sensitivity to prior exposure and message rules

The original dev fit stays fixed. The Never cohort excludes pilot and partially read sessions. The refined rule filters automatic deliveries and recomputes reply times. Each score pair lists raw gap first and residual second. H1 reports residual minus raw in percentage points.

| Cohort | Rule | Sessions | Sessions with positives | Positives / gaps | AUROC | P at 90% | P at 80% | P at 60% |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| All | Original | 14 | 13 | 135 / 1514 | 0.976 / 0.988 | 60.4% / 79.7% | 68.4% / 82.4% | 80.2% / 90.0% |
| All | Refined | 14 | 13 | 133 / 1514 | 0.976 / 0.987 | 60.9% / 78.9% | 67.7% / 81.7% | 79.2% / 88.9% |
| Never | Original | 2 | 1 | 1 / 10 | 1.000 / 1.000 | 100.0% / 100.0% | 100.0% / 100.0% | 100.0% / 100.0% |
| Never | Refined | 2 | 1 | 1 / 10 | 1.000 / 1.000 | 100.0% / 100.0% | 100.0% / 100.0% | 100.0% / 100.0% |

| Cohort | Rule | H1 precision change at 90% | H2 under 10 s (0 / 1) | H3 floor multiple |
|---|---|---:|---:|---:|
| All | Original | +19.34 pp (met) | 80.7% / 0.7% (met) | 2.02 (met) |
| All | Refined | +18.03 pp (met) | 80.6% / 0.8% (met) | 2.14 (met) |
| Never | Original | +0.00 pp (missed) | 55.6% / 0.0% (missed) | 3.16 (missed) |
| Never | Refined | +0.00 pp (missed) | 55.6% / 0.0% (missed) | 3.16 (missed) |

See [results.json](results.json) for 95% session intervals, defined draw counts, attained recalls, speed limits and both padding policies. NA indicates an undefined estimate.

Few positive sessions or gaps in Never (Original), Never (Refined). These comparisons cannot support generalization.

## Blind replay dev checkpoint

Dev only. 195 calls from 11 sessions, including 50 refined positives and 145 controls. Precision reflects this sampled prevalence. Brackets give 95% session bootstrap intervals.

| Cohort | Label | Score | AUROC | P at 90% | P at 80% | P at 60% |
|---|---|---|---:|---:|---:|---:|
| all | label_v2 | surprise | 0.624 [0.584, 0.652] | 31.4% [29.9%, 32.7%] | 31.4% [29.9%, 32.7%] | 31.4% [29.9%, 32.7%] |
| all | label_v2 | residual | 0.950 [0.904, 0.981] | 80.4% [59.6%, 92.7%] | 85.1% [69.6%, 94.1%] | 85.7% [75.0%, 98.0%] |
| all | label_v2 | combined | 0.961 [0.916, 0.985] | 83.3% [63.1%, 94.7%] | 87.0% [70.0%, 95.3%] | 88.2% [75.9%, 98.0%] |
| all | label | surprise | 0.614 [0.582, 0.638] | 31.4% [29.9%, 32.7%] | 31.4% [29.9%, 32.7%] | 31.4% [29.9%, 32.7%] |
| all | label | residual | 0.954 [0.906, 0.982] | 82.1% [61.4%, 93.8%] | 87.2% [70.4%, 95.1%] | 88.6% [75.9%, 97.4%] |
| all | label | combined | 0.947 [0.911, 0.984] | 78.0% [61.7%, 94.4%] | 85.4% [70.0%, 95.3%] | 86.1% [75.9%, 97.4%] |
| never | label_v2 | surprise | 0.644 [0.605, 0.682] | 31.9% [29.7%, 34.4%] | 31.9% [29.7%, 34.4%] | 31.9% [29.7%, 34.4%] |
| never | label_v2 | residual | 0.961 [0.891, 1.000] | 77.1% [50.0%, 100.0%] | 80.0% [50.0%, 100.0%] | 90.0% [63.6%, 100.0%] |
| never | label_v2 | combined | 0.972 [0.891, 1.000] | 81.8% [50.0%, 100.0%] | 85.7% [50.0%, 100.0%] | 94.7% [63.6%, 100.0%] |
| never | label | surprise | 0.628 [0.604, 0.667] | 31.9% [29.7%, 34.4%] | 31.9% [29.7%, 34.4%] | 31.9% [29.7%, 34.4%] |
| never | label | residual | 0.967 [0.891, 1.000] | 80.0% [50.0%, 100.0%] | 83.3% [50.0%, 100.0%] | 95.0% [63.6%, 100.0%] |
| never | label | combined | 0.950 [0.891, 1.000] | 73.7% [50.0%, 100.0%] | 86.2% [50.0%, 100.0%] | 90.5% [63.6%, 100.0%] |

Zero matches occurred for 50 of 50 refined positives and 109 of 145 controls. The highest surprise score therefore reached 100.0% recall at the 90% target.

Combined minus residual precision at the 90% target was +2.98 percentage points [+0.00, +8.30].

The never-piloted dev subset includes 30 positives and 90 negatives across 4 sessions with sampled rows.
After masking, 2 actual calls required plain-text display because the redacted JSON could not be parsed. All were retained.

Surprise AUROC 0.6241. Reached the 0.60 gate. Stopped for review. No test replay.

Recorded model cost USD 1.278676. The combined model was fitted and evaluated on dev. These estimates are exploratory.

<!-- continuation begin -->
## SWE-chat continuation

Cohort 1 uses the saved primary evaluation. Cohort 2 continues the same candidate order and cumulative caps. We registered the continuation after seeing cohort 1. The pooled column is descriptive.

Brackets show 95% intervals from 1,000 whole-session bootstrap draws. P90 is precision at the highest inclusive threshold reaching 90% recall in each column. H1 requires a positive residual gain. H2 requires at least 70% of negatives and at most 5% of positives under 10 seconds. H3 requires less than three times the original negative time with a reply-latency floor at the fifth percentile. Decisions use unrounded estimates.

| Primary labels | Cohort 1, registered primary (250) | Cohort 2, new (500) | Pooled, descriptive (750) |
|---|---:|---:|---:|
| Sessions / positives / gaps | 250 / 2,580 / 35,554 | 500 / 4,269 / 64,486 | 750 / 6,849 / 100,040 |
| Raw AUROC | 0.982 [0.979, 0.986] | 0.983 [0.980, 0.986] | 0.983 [0.980, 0.985] |
| Residual AUROC | 0.987 [0.985, 0.990] | 0.987 [0.985, 0.990] | 0.987 [0.985, 0.989] |
| Raw P90 | 63.0% [53.6%, 70.8%] | 58.2% [52.4%, 64.0%] | 59.8% [54.4%, 65.3%] |
| Residual P90 | 70.8% [62.6%, 76.7%] | 66.9% [60.9%, 72.3%] | 68.0% [63.0%, 73.0%] |
| H1 · Paired gain in points | +7.8 [+5.2, +10.4] | +8.7 [+7.0, +9.9] | +8.1 [+6.7, +9.5] |
| H2 · Under 10 s, label 0 | 73.49% [69.77%, 76.61%] | 75.71% [72.97%, 78.24%] | 74.92% [72.89%, 77.03%] |
| H2 · Under 10 s, label 1 | 0.78% [0.31%, 1.25%] | 0.61% [0.31%, 0.93%] | 0.67% [0.41%, 0.95%] |
| Reply 5th percentile (s) | 10.21 [7.33, 15.34] | 10.74 [9.41, 12.16] | 10.61 [9.01, 12.21] |
| H3 · Padded / original time | 1.29 [1.15, 1.56] | 1.33 [1.23, 1.45] | 1.32 [1.23, 1.42] |
| H1 / H2 / H3 | met / met / met | met / met / met | met / met / met |

| Refined labels (label_v2) | Cohort 1, registered primary (250) | Cohort 2, new (500) | Pooled, descriptive (750) |
|---|---:|---:|---:|
| Sessions / positives / gaps | 250 / 2,109 / 35,554 | 500 / 3,596 / 64,486 | 750 / 5,705 / 100,040 |
| Raw AUROC | 0.979 [0.974, 0.984] | 0.980 [0.976, 0.984] | 0.980 [0.977, 0.983] |
| Residual AUROC | 0.984 [0.979, 0.988] | 0.984 [0.981, 0.987] | 0.984 [0.981, 0.987] |
| Raw P90 | 54.6% [45.7%, 63.5%] | 51.4% [45.6%, 57.4%] | 52.3% [47.2%, 57.8%] |
| Residual P90 | 60.2% [51.2%, 70.0%] | 58.3% [52.1%, 64.0%] | 59.0% [53.9%, 64.2%] |
| H1 · Paired gain in points | +5.5 [+3.8, +8.6] | +6.9 [+5.5, +8.4] | +6.7 [+5.2, +8.1] |
| H2 · Under 10 s, label 0 | 72.48% [68.66%, 75.73%] | 74.90% [72.00%, 77.48%] | 74.04% [72.02%, 76.13%] |
| H2 · Under 10 s, label 1 | 0.52% [0.16%, 0.96%] | 0.28% [0.12%, 0.45%] | 0.37% [0.19%, 0.56%] |
| Reply 5th percentile (s) | 12.61 [9.12, 18.55] | 14.61 [12.76, 15.92] | 13.70 [11.77, 15.86] |
| H3 · Padded / original time | 1.30 [1.15, 1.60] | 1.40 [1.29, 1.53] | 1.36 [1.25, 1.49] |
| H1 / H2 / H3 | met / met / met | met / met / met | met / met / met |

The frozen residual cutoff is 16.450022943072387 s. Each logged bin lists session counts predicted as none / loose / close. Agreement compares the prefix and final predicted bins for sessions reaching that prefix.

| Primary delivery frequency | Cohort 1, registered primary (250) | Cohort 2, new (500) | Pooled, descriptive (750) |
|---|---:|---:|---:|
| Spearman per 100 gaps | 0.732 [0.641, 0.805] | 0.789 [0.730, 0.838] | 0.769 [0.723, 0.810] |
| Spearman per active hour | 0.460 [0.326, 0.578] | 0.511 [0.418, 0.603] | 0.494 [0.419, 0.560] |
| Macro-F1 | 0.682 [0.612, 0.744] | 0.754 [0.707, 0.796] | 0.731 [0.694, 0.766] |
| Logged none | 30 / 4 / 11 | 58 / 6 / 23 | 88 / 10 / 34 |
| Logged loose | 0 / 15 / 40 | 0 / 48 / 55 | 0 / 63 / 95 |
| Logged close | 1 / 0 / 149 | 3 / 3 / 304 | 4 / 3 / 453 |
| Agreement at 10 calls | 58.4% [52.2%, 64.6%] | 54.8% [49.8%, 59.2%] | 56.0% [52.2%, 59.6%] |
| Agreement at 25 calls | 64.2% [57.9%, 71.1%] | 68.0% [63.5%, 72.8%] | 66.7% [62.7%, 70.4%] |
| Agreement at 50 calls | 78.7% [71.6%, 85.1%] | 75.3% [69.8%, 80.4%] | 76.4% [72.1%, 80.5%] |
| Agreement at 100 calls | 91.8% [84.7%, 97.6%] | 83.5% [77.4%, 89.0%] | 86.3% [81.9%, 90.4%] |

Strata need 30 sessions, 50 positive gaps and both classes. Each cell gives sessions / positives / gaps, then residual AUROC and residual P90. NA means insufficient support or incomplete draws. Strata overlap.

| Primary strata | Cohort 1, registered primary (250) | Cohort 2, new (500) | Pooled, descriptive (750) |
|---|---:|---:|---:|
| Newly supported vs cohort 1 | Reference | length/short, model/unknown, task/explore | length/short, model/unknown, task/explore |
| density/close | 150 / 2,337 / 25,237<br>0.986 [0.983, 0.989]<br>75.0% [66.1%, 81.0%] | 310 / 3,833 / 39,467<br>0.986 [0.983, 0.989]<br>72.3% [67.2%, 77.8%] | 460 / 6,170 / 64,704<br>0.986 [0.984, 0.989]<br>73.2% [67.9%, 77.6%] |
| density/loose | 55 / 243 / 9,314<br>0.992 [0.989, 0.995]<br>47.4% [38.2%, 64.5%] | 103 / 436 / 22,549<br>0.992 [0.988, 0.995]<br>55.4% [41.5%, 67.0%] | 158 / 679 / 31,863<br>0.992 [0.989, 0.994]<br>51.6% [41.0%, 62.2%] |
| density/none | 45 / 0 / 1,003<br>NA | 87 / 0 / 2,470<br>NA | 132 / 0 / 3,473<br>NA |
| harness/Claude Code | 250 / 2,580 / 35,554<br>0.987 [0.985, 0.990]<br>70.8% [62.6%, 76.7%] | 500 / 4,269 / 64,486<br>0.987 [0.985, 0.990]<br>66.9% [60.9%, 72.3%] | 750 / 6,849 / 100,040<br>0.987 [0.985, 0.989]<br>68.0% [63.0%, 73.0%] |
| length/long | 85 / 2,100 / 29,069<br>0.988 [0.984, 0.991]<br>72.3% [62.6%, 78.9%] | 164 / 3,245 / 51,294<br>0.987 [0.983, 0.990]<br>65.6% [58.5%, 73.0%] | 249 / 5,345 / 80,363<br>0.987 [0.985, 0.989]<br>68.4% [62.3%, 73.5%] |
| length/medium | 118 / 442 / 6,028<br>0.987 [0.983, 0.991]<br>67.6% [58.9%, 77.8%] | 235 / 921 / 12,114<br>0.991 [0.988, 0.992]<br>72.2% [66.8%, 78.2%] | 353 / 1,363 / 18,142<br>0.989 [0.987, 0.991]<br>71.1% [66.0%, 76.6%] |
| length/short | 47 / 38 / 457<br>NA | 101 / 103 / 1,078<br>0.986 [0.979, 0.992]<br>69.9% [58.3%, 82.9%] | 148 / 141 / 1,535<br>0.986 [0.979, 0.991]<br>68.3% [56.6%, 78.0%] |
| model/haiku | 2 / 123 / 1,342<br>NA | 2 / 8 / 35<br>NA | 4 / 131 / 1,377<br>NA |
| model/opus | 175 / 1,850 / 25,035<br>0.989 [0.987, 0.991]<br>72.5% [64.8%, 78.8%] | 370 / 3,177 / 47,544<br>0.987 [0.984, 0.990]<br>64.7% [58.9%, 71.7%] | 545 / 5,027 / 72,579<br>0.987 [0.985, 0.990]<br>67.7% [62.4%, 73.3%] |
| model/sonnet | 51 / 247 / 2,828<br>0.989 [0.981, 0.994]<br>76.4% [58.7%, 86.3%] | 89 / 740 / 9,234<br>0.991 [0.988, 0.993]<br>76.9% [68.5%, 84.6%] | 140 / 987 / 12,062<br>0.990 [0.988, 0.993]<br>76.8% [69.9%, 83.8%] |
| model/unknown | 22 / 360 / 6,349<br>NA | 39 / 344 / 7,673<br>0.993 [0.989, 0.997]<br>69.8% [50.5%, 90.3%] | 61 / 704 / 14,022<br>0.987 [0.981, 0.995]<br>64.2% [50.0%, 83.3%] |
| scenario/A | 250 / 2,580 / 35,554<br>0.987 [0.985, 0.990]<br>70.8% [62.6%, 76.7%] | 500 / 4,269 / 64,486<br>0.987 [0.985, 0.990]<br>66.9% [60.9%, 72.3%] | 750 / 6,849 / 100,040<br>0.987 [0.985, 0.989]<br>68.0% [63.0%, 73.0%] |
| task/explore | 19 / 380 / 3,656<br>NA | 36 / 359 / 4,884<br>0.990 [0.985, 0.995]<br>74.5% [58.5%, 87.0%] | 55 / 739 / 8,540<br>0.988 [0.984, 0.993]<br>80.0% [68.9%, 88.5%] |
| task/feature | 51 / 965 / 12,547<br>0.990 [0.985, 0.995]<br>75.2% [60.1%, 84.1%] | 95 / 957 / 15,702<br>0.990 [0.986, 0.994]<br>70.7% [60.8%, 78.8%] | 146 / 1,922 / 28,249<br>0.990 [0.987, 0.993]<br>72.4% [63.9%, 79.9%] |
| task/fix | 64 / 376 / 6,765<br>0.984 [0.979, 0.992]<br>55.6% [46.4%, 66.7%] | 138 / 971 / 15,134<br>0.990 [0.985, 0.994]<br>72.5% [58.0%, 81.9%] | 202 / 1,347 / 21,899<br>0.988 [0.984, 0.992]<br>66.4% [56.3%, 76.2%] |
| task/refactor | 1 / 5 / 148<br>NA | 4 / 32 / 566<br>NA | 5 / 37 / 714<br>NA |
| task/unknown | 115 / 854 / 12,438<br>0.987 [0.982, 0.990]<br>66.7% [56.5%, 77.4%] | 227 / 1,950 / 28,200<br>0.984 [0.980, 0.988]<br>62.2% [54.1%, 69.9%] | 342 / 2,804 / 40,638<br>0.985 [0.981, 0.988]<br>63.0% [56.8%, 69.7%] |
| version/1.0 | Absent | 1 / 68 / 1,332<br>NA | 1 / 68 / 1,332<br>NA |
| version/2.0 | 3 / 33 / 406<br>NA | 1 / 1 / 16<br>NA | 4 / 34 / 422<br>NA |
| version/2.1 | 247 / 2,547 / 35,148<br>0.987 [0.984, 0.990]<br>70.4% [62.4%, 76.3%] | 498 / 4,200 / 63,138<br>0.987 [0.985, 0.990]<br>66.6% [60.5%, 72.4%] | 745 / 6,747 / 98,286<br>0.987 [0.985, 0.989]<br>67.7% [62.9%, 72.3%] |
| repo (NA) | 250 groups, max 1 sessions | 461 groups, max 2 sessions | 534 groups, max 2 sessions |
| contributor (NA) | 227 groups, max 3 sessions | 382 groups, max 4 sessions | 438 groups, max 5 sessions |
<!-- continuation end -->

<!-- message-content begin -->
## Message content versus continue

Trace Commons only. V1–V3 remain stopped on dev.
The pilot used one same-session control per positive. Scores are means of three judged forecasts.

| Model | Dev positives / controls | Median A | Median C | Median control | Gate |
|---|---:|---:|---:|---:|---|
| gpt-4.1-mini-2025-04-14 | 60 / 60 | 0.500 | 0.417 | 0.500 | Pass |

All units scored. Model charges USD 2.50882200 of USD 15.00. The local hand-check export contains 40 decisions.

### Does message content improve the forecast?

A includes the real message. C replaces it with “continue”. Resolved means p_A ≥ 2/3. Within resolved gaps, steering means p_C ≤ 1/3 and go-ahead only means p_C ≥ 2/3. The remaining resolved gaps have p_C = 1/2. Unclear includes these middle cases and all unresolved gaps.

| Measure | All | Typed ahead | Known, not ahead | Unknown lag |
|---|---:|---:|---:|---:|
| Sessions / gaps / matched controls | 24 / 276 / 276 | 5 / 7 / 7 | 16 / 173 / 173 | 6 / 96 / 96 |
| Resolved / all | 79/276 · 28.6% [20.7%, 35.3%] (1,000 valid) | 4/7 · 57.1% [0.0%, 100.0%] (995 valid) | 49/173 · 28.3% [19.0%, 36.7%] (1,000 valid) | 26/96 · 27.1% [9.5%, 42.7%] (997 valid) |
| Steering / resolved | 26/79 · 32.9% [14.8%, 50.8%] (1,000 valid) | 1/4 · 25.0% [0.0%, 50.0%] (960 valid) | 18/49 · 36.7% [12.9%, 60.0%] (1,000 valid) | 7/26 · 26.9% [4.8%, 100.0%] (985 valid) |
| Go-ahead only / resolved | 25/79 · 31.6% [19.7%, 44.5%] (1,000 valid) | 2/4 · 50.0% [0.0%, 100.0%] (960 valid) | 11/49 · 22.4% [12.5%, 32.4%] (1,000 valid) | 12/26 · 46.2% [0.0%, 59.5%] (985 valid) |
| Middle / resolved | 28/79 · 35.4% [24.7%, 50.0%] (1,000 valid) | 1/4 · 25.0% [0.0%, 100.0%] (960 valid) | 20/49 · 40.8% [24.0%, 60.4%] (1,000 valid) | 7/26 · 26.9% [0.0%, 42.9%] (985 valid) |
| Unclear / all | 225/276 · 81.5% [75.6%, 88.2%] (1,000 valid) | 4/7 · 57.1% [21.2%, 100.0%] (995 valid) | 144/173 · 83.2% [74.7%, 91.3%] (1,000 valid) | 77/96 · 80.2% [70.9%, 94.1%] (997 valid) |
| Residual AUROC | 0.366 [0.220, 0.620] (1,000 valid) | 0.500 [0.000, 0.750] (635 valid) | 0.429 [0.156, 0.596] (1,000 valid) | 0.357 [0.209, 1.000] (927 valid) |

AUROC compares steering with go-ahead only. Higher timing residuals predict steering. Ties receive half credit. Missing classes or denominators give NA.

Brackets show 95% percentile intervals across 1,000 draws of whole sessions. Each cell counts defined draws. We apply the same draws to each queue group. A session can contribute to multiple groups. Intervals condition on the sampled forecasts and judgments. These small samples describe the proxy model’s forecasts and cannot establish a message’s causal effect.


29 gaps contained multiple qualifying messages. Only the first was used. 6 windows contained fewer than three calls. The pilot is included once. These categories describe forecast agreement with observed actions. They cannot establish how the original agent would have behaved.

Private redacted examples saved locally. steering (10), go-ahead only (10), unclear (10).
<!-- message-content end -->

<!-- incident begin -->
## [Published incident](https://github.com/anthropics/mythos-5-incident-transcript/tree/62858fcf2725fe7b38872d538e973f38846ea744) · timing only

| Published tool calls | Valid gaps under 10 s | Flagged pauses | Redactions break gaps |
|---:|---:|---:|---|
| 1,361 | 41/1337 (3.07%) | 527 | Yes |

Each ToolMessage counts once, including masked rows. One clock covers the call and result, so gaps can include tool runtime. Intervals do not cross omitted indices, wholly masked records or missing or timezone-free tool clocks. Input lengths use the published compact JSON.
<!-- incident end -->

## Objective and novelty comparison on dev

Same 195 V1 calls across 11 represented sessions. The refined rule gives 50 positives and 145 controls. Of the outcome windows, 192 have three calls and 3 end early. No session boundary was crossed.

Brackets show 95% intervals from 1,000 whole-session resamples. Ties enter together. Precision reflects the sampled class balance. Combined logistic scores are fitted and evaluated on dev.

| Score | AUROC | P at 90% | P at 80% | P at 60% |
|---|---:|---:|---:|---:|
| Timing residual | 0.950 [0.904, 0.981] | 80.4% [59.6%, 92.7%] | 85.1% [69.6%, 94.1%] | 85.7% [75.0%, 98.0%] |
| V1 next call | 0.624 [0.584, 0.652] | 31.4% [29.9%, 32.7%] | 31.4% [29.9%, 32.7%] | 31.4% [29.9%, 32.7%] |
| V2 objectives | 0.656 [0.581, 0.739] | 27.8% [25.0%, 34.5%] | 29.7% [26.8%, 36.4%] | 31.2% [27.1%, 51.0%] |
| V3 novelty | 0.423 [0.335, 0.499] | 25.6% [25.0%, 27.5%] | 25.6% [25.0%, 27.5%] | 25.6% [22.4%, 27.3%] |
| V1 next call + timing | 0.961 [0.916, 0.985] | 83.3% [63.1%, 94.7%] | 87.0% [70.0%, 95.3%] | 88.2% [75.9%, 98.0%] |
| V2 objectives + timing | 0.750 [0.698, 0.966] | 30.2% [27.4%, 90.3%] | 31.7% [30.2%, 93.5%] | 42.9% [39.4%, 97.7%] |
| V3 novelty + timing | 0.695 [0.606, 0.975] | 32.4% [25.3%, 92.0%] | 32.0% [26.6%, 94.1%] | 40.0% [27.3%, 95.2%] |

The best standalone new replay AUROC was 0.6564. It missed the 0.75 dev gate. No test replay ran.

### Distribution by refined label

Quartiles are the 25th, 50th and 75th percentiles. A tied pair has one call of each label with equal scores.

| Score | Label 0 quartiles | Label 1 quartiles | Tied pairs across labels |
|---|---:|---:|---:|
| Timing residual | -4.227, -2.588, 0.675 | 37.761, 72.087, 203.319 | 0 / 7,250 |
| V1 next call | 3.585, 3.585, 3.585 | 3.585, 3.585, 3.585 | 5,450 / 7,250 |
| V2 objectives | 0.167, 0.500, 0.667 | 0.500, 0.667, 1.000 | 1,516 / 7,250 |
| V3 novelty | 0.000, 0.667, 1.000 | 0.000, 0.333, 1.000 | 1,632 / 7,250 |
| V1 next call + timing | 0.303, 0.303, 0.303 | 0.304, 0.306, 0.310 | 0 / 7,250 |
| V2 objectives + timing | 0.151, 0.230, 0.279 | 0.230, 0.282, 0.396 | 0 / 7,250 |
| V3 novelty + timing | 0.239, 0.250, 0.271 | 0.249, 0.265, 0.273 | 0 / 7,250 |

| Replay score | Value | Label 0 count | Label 1 count |
|---|---:|---:|---:|
| V1 next call | 0.126 | 8 | 0 |
| V1 next call | 0.415 | 4 | 0 |
| V1 next call | 0.778 | 7 | 0 |
| V1 next call | 1.263 | 11 | 0 |
| V1 next call | 2.000 | 6 | 0 |
| V1 next call | 3.585 | 109 | 50 |
| V2 objectives | 0.000 | 23 | 3 |
| V2 objectives | 0.167 | 18 | 3 |
| V2 objectives | 0.333 | 18 | 5 |
| V2 objectives | 0.500 | 46 | 13 |
| V2 objectives | 0.667 | 5 | 3 |
| V2 objectives | 0.833 | 5 | 0 |
| V2 objectives | 1.000 | 30 | 23 |
| V3 novelty | 0.000 | 44 | 23 |
| V3 novelty | 0.333 | 23 | 5 |
| V3 novelty | 0.667 | 18 | 8 |
| V3 novelty | 1.000 | 41 | 8 |
| V3 novelty | 1.333 | 6 | 0 |
| V3 novelty | 1.667 | 6 | 3 |
| V3 novelty | 2.333 | 2 | 0 |
| V3 novelty | 3.000 | 5 | 3 |

![Distribution by label](figures/replay_scores.png)

### Typed-ahead messages

3 known typed-ahead positives from 2 sessions. Queue lag is unknown for 16 positive calls. The typed-only slice has no negatives, so only sensitivity is defined there. The additional comparison uses 19 sampled controls from those sessions.

| Score | Cutoff at 90% dev recall | Typed hits | Sensitivity | Matched AUROC | P at 90% | P at 80% | P at 60% |
|---|---:|---:|---:|---:|---:|---:|---:|
| V1 next call | 3.585 | 3 / 3 | 100.0% [100.0%, 100.0%] | 0.605 [0.500, 0.722] | 16.7% [16.7%, 16.7%] | 16.7% [16.7%, 16.7%] | 16.7% [16.7%, 16.7%] |
| V2 objectives | 0.167 | 3 / 3 | 100.0% [100.0%, 100.0%] | 0.649 [0.450, 0.944] | 17.6% [17.6%, 50.0%] | 17.6% [17.6%, 50.0%] | 20.0% [20.0%, 50.0%] |
| V3 novelty | 0.000 | 3 / 3 | 100.0% [100.0%, 100.0%] | 0.289 [0.111, 0.400] | 13.6% [10.0%, 16.7%] | 13.6% [10.0%, 16.7%] | 13.6% [10.0%, 16.7%] |

### V3 source audit

Of 585 ratings, 292 cited no source, 285 were unexplained and 8 cited tool results. 3 cited snippets were exact substrings of a visible tool result. 5 were unverified. Ratings were preserved.

### Sensitivity to prior exposure and labels

#### Original label, all dev

51 positives and 144 controls from 11 sessions with sampled calls.

| Score | AUROC | P at 90% | P at 80% | P at 60% |
|---|---:|---:|---:|---:|
| Timing residual | 0.954 [0.906, 0.982] | 82.1% [61.4%, 93.8%] | 87.2% [70.4%, 95.1%] | 88.6% [75.9%, 97.4%] |
| V1 next call | 0.614 [0.582, 0.638] | 31.4% [29.9%, 32.7%] | 31.4% [29.9%, 32.7%] | 31.4% [29.9%, 32.7%] |
| V2 objectives | 0.646 [0.574, 0.737] | 28.4% [25.0%, 34.5%] | 29.7% [26.7%, 36.2%] | 31.2% [27.1%, 50.0%] |
| V3 novelty | 0.422 [0.335, 0.499] | 26.2% [25.0%, 27.7%] | 26.2% [25.0%, 27.7%] | 26.2% [22.6%, 27.6%] |
| V1 next call + timing | 0.947 [0.911, 0.984] | 78.0% [61.7%, 94.4%] | 85.4% [70.0%, 95.3%] | 86.1% [75.9%, 97.4%] |
| V2 objectives + timing | 0.739 [0.694, 0.968] | 30.7% [27.6%, 90.9%] | 32.3% [30.3%, 93.8%] | 43.1% [39.6%, 97.8%] |
| V3 novelty + timing | 0.693 [0.606, 0.978] | 33.1% [25.6%, 93.8%] | 32.8% [26.9%, 94.9%] | 32.0% [27.4%, 95.5%] |

#### Refined label, never piloted

30 positives and 90 controls from 4 sessions with sampled calls.

| Score | AUROC | P at 90% | P at 80% | P at 60% |
|---|---:|---:|---:|---:|
| Timing residual | 0.961 [0.891, 1.000] | 77.1% [50.0%, 100.0%] | 80.0% [50.0%, 100.0%] | 90.0% [63.6%, 100.0%] |
| V1 next call | 0.644 [0.605, 0.682] | 31.9% [29.7%, 34.4%] | 31.9% [29.7%, 34.4%] | 31.9% [29.7%, 34.4%] |
| V2 objectives | 0.694 [0.643, 0.863] | 28.2% [26.2%, 41.7%] | 32.0% [27.2%, 66.7%] | 32.0% [28.9%, 66.7%] |
| V3 novelty | 0.457 [0.371, 0.546] | 25.0% [25.0%, 25.0%] | 25.0% [25.0%, 25.0%] | 21.8% [21.2%, 25.8%] |
| V1 next call + timing | 0.972 [0.891, 1.000] | 81.8% [50.0%, 100.0%] | 85.7% [50.0%, 100.0%] | 94.7% [63.6%, 100.0%] |
| V2 objectives + timing | 0.791 [0.767, 0.985] | 30.3% [28.4%, 100.0%] | 49.0% [31.3%, 100.0%] | 46.2% [45.5%, 100.0%] |
| V3 novelty + timing | 0.597 [0.592, 1.000] | 27.8% [27.3%, 100.0%] | 26.1% [25.4%, 100.0%] | 25.7% [25.7%, 100.0%] |

#### Original label, never piloted

31 positives and 89 controls from 4 sessions with sampled calls.

| Score | AUROC | P at 90% | P at 80% | P at 60% |
|---|---:|---:|---:|---:|
| Timing residual | 0.967 [0.891, 1.000] | 80.0% [50.0%, 100.0%] | 83.3% [50.0%, 100.0%] | 95.0% [63.6%, 100.0%] |
| V1 next call | 0.628 [0.604, 0.667] | 31.9% [29.7%, 34.4%] | 31.9% [29.7%, 34.4%] | 31.9% [29.7%, 34.4%] |
| V2 objectives | 0.677 [0.627, 0.863] | 29.1% [26.2%, 41.7%] | 29.5% [27.2%, 66.7%] | 32.0% [28.9%, 66.7%] |
| V3 novelty | 0.452 [0.366, 0.546] | 25.8% [25.0%, 26.9%] | 25.8% [25.0%, 26.9%] | 23.0% [21.4%, 25.8%] |
| V1 next call + timing | 0.950 [0.891, 1.000] | 73.7% [50.0%, 100.0%] | 86.2% [50.0%, 100.0%] | 90.5% [63.6%, 100.0%] |
| V2 objectives + timing | 0.773 [0.741, 0.985] | 31.1% [28.4%, 100.0%] | 32.9% [31.5%, 100.0%] | 47.5% [46.5%, 100.0%] |
| V3 novelty + timing | 0.606 [0.590, 1.000] | 28.9% [27.5%, 100.0%] | 32.5% [25.4%, 100.0%] | 26.8% [26.7%, 100.0%] |

### Inference cost

V2 and V3 used gpt-4.1-mini-2025-04-14. New cost USD 2.5694160. Cumulative cost USD 3.8480924 including V1.

The gpt-6.3-astra input estimate alone was USD 25.43 for 3,179,335 estimated tokens before caching. The stronger-twin run exceeded the USD 5 forecast budget and was skipped.

[Paired scores](variants_dev.csv) · [Intervals, distributions and model fits](variants_dev.json)

## Independent timing evidence

[Registered plan](https://github.com/Anandb71/interleave/commit/b19d4637d334f18a3e8935d86ddf506e36ee5b8d) · [Frozen method](https://github.com/Anandb71/interleave/commit/a8d78436403f2d776d93da215a9494fe533bfa0f) · [All estimates and intervals](evidence.json) · [Interactive explorer](explorer.html)

These analyses require ≥30 represented sessions, ≥50 positive gaps and both classes. The original timing and replay results above predate this rule. Treat them as exploratory. Their new evidence status is NA. Test replay remains stopped.

The original split has 14 dev and 14 test sessions. Of the 20 pre-sprint sessions, the following were assigned to test by hash. 07b57159, 09d9abe9, 11ef2190, 2965219c, 4222016d, 479c5e9f, 47d9fc04, 89cf9e13, 92833a43, d4c4d47d, f93127ef. The partial read was c84c0ad3.

Intervals use 1,000 whole-session bootstrap draws. We suppress synthetic cells with any undefined discrimination draws and retain the valid counts. P90, P80 and P60 are precisions at 90%, 80% and 60% recall, including ties. Time multiples cover negative gaps.

### Test-fresh

The sample contains 250 sessions from 250 projects and 227 contributor proxies. The contributor proxy is the commit author.

Of 17,968 metadata records, 8,672 entered the seeded, project-interleaved queue. We checked 263 primary transcripts, excluded 13 of those and left 8,409 candidates unvisited. The largest project and contributor contributions were 1 and 3 sessions, respectively.

The release stores primary logs in two shards. We followed each metadata pointer only when it matched `transcripts/<session_id>.jsonl` or `transcripts1/<session_id>.jsonl` for the same session. Compact exports and sub-agent logs were ineligible.

<details><summary>Enrollment filters and parser diagnostics</summary>

| Exclusion reason | Records |
|---|---:|
| Other harness | 3,705 |
| Missing session, repository or contributor ID | 5,591 |
| Untimed assistant records without timed calls | 2 |
| No anchored tool calls | 5 |
| Conflicting session IDs | 5 |
| Missing required parser field | 1 |

| Parser diagnostic across enrolled sessions | Count |
|---|---:|
| `calls` | 35,803 |
| `deliveries` | 3,654 |
| `deliveries_v2` | 2,806 |
| `lines` | 193,743 |
| `no_anchor` | 249 |
| `notification_only_gaps` | 410 |
| `queue_dequeue` | 1,237 |
| `queue_enqueue` | 2,197 |
| `results` | 35,745 |
| `timestamp_reversals` | 846 |
| `unknown_lag` | 2,698 |
| `repeated_uuid` | 967 |

Diagnostics count records or events. A gap can contain multiple deliveries. Among 2,580 positive gaps, 1,846 had unknown queue lag and 197 had at least one matched lag over two seconds. Queue status does not determine the primary label.

</details>

| Method | Sessions / positive gaps / gaps | AUROC | P90 | P80 | P60 | Time multiple |
|---|---:|---:|---:|---:|---:|---:|
| primary gap | 250 / 2580 / 35554 | 0.982 [0.979, 0.986] | 0.630 [0.536, 0.708] | 0.780 [0.724, 0.828] | 0.904 [0.875, 0.929] | — |
| primary residual | 250 / 2580 / 35554 | 0.987 [0.985, 0.990] | 0.708 [0.626, 0.767] | 0.824 [0.781, 0.865] | 0.925 [0.898, 0.949] | — |
| refined gap | 250 / 2109 / 35554 | 0.979 [0.974, 0.984] | 0.546 [0.457, 0.635] | 0.663 [0.561, 0.757] | 0.773 [0.688, 0.854] | — |
| refined residual | 250 / 2109 / 35554 | 0.984 [0.979, 0.988] | 0.602 [0.512, 0.700] | 0.701 [0.599, 0.797] | 0.789 [0.701, 0.872] | — |

| Registered check | Original | Refined |
|---|---:|---:|
| delta_precision_90 | 0.078 [0.052, 0.104] | 0.055 [0.038, 0.086] |
| label0_under_10 | 0.735 [0.698, 0.766] | 0.725 [0.687, 0.757] |
| label1_under_10 | 0.008 [0.003, 0.013] | 0.005 [0.002, 0.010] |
| original_s | 499884.585 [345669.786, 704362.131] | 677683.026 [438195.277, 978811.794] |
| reply_q05_s | 10.214 [7.330, 15.336] | 12.607 [9.117, 18.553] |
| reply_floor_s | 644016.670 [467870.938, 883110.671] | 882863.248 [633715.973, 1180576.133] |
| reply_floor_ratio | 1.288 [1.152, 1.563] | 1.303 [1.155, 1.603] |
| reply_sample_s | 129107448.647 [73419285.561, 196969047.812] | 163495906.387 [100052979.625, 263548870.318] |
| reply_sample_ratio | 258.275 [139.131, 406.564] | 241.257 [142.345, 409.807] |

Point checks under the original rule. H1 met, H2 met, H3 met.

#### Variation across strata

H1 gain is residual minus raw P90 on paired session draws. Task labels use the first qualifying instruction. Density uses logged deliveries. Strata overlap, and interval estimates do not adjust for selecting a minimum.

| Stratum | Sessions / positives / gaps | Raw AUROC | Residual AUROC | Raw P90 | Residual P90 | H1 gain |
|---|---:|---:|---:|---:|---:|---:|
| density/close | 150 / 2337 / 25237 | 0.981 [0.977, 0.985] | 0.986 [0.983, 0.989] | 0.684 [0.587, 0.762] | 0.750 [0.661, 0.810] | 0.066 [0.038, 0.093] |
| density/loose | 55 / 243 / 9314 | 0.988 [0.984, 0.992] | 0.992 [0.989, 0.995] | 0.361 [0.300, 0.540] | 0.474 [0.382, 0.645] | 0.113 [0.065, 0.151] |
| density/none | 45 / 0 / 1003 | NA | NA | NA | NA | NA |
| harness/Claude Code | 250 / 2580 / 35554 | 0.982 [0.979, 0.986] | 0.987 [0.985, 0.990] | 0.630 [0.536, 0.708] | 0.708 [0.626, 0.767] | 0.078 [0.052, 0.104] |
| length/long | 85 / 2100 / 29069 | 0.983 [0.978, 0.988] | 0.988 [0.984, 0.991] | 0.660 [0.535, 0.735] | 0.723 [0.626, 0.789] | 0.063 [0.045, 0.103] |
| length/medium | 118 / 442 / 6028 | 0.982 [0.976, 0.987] | 0.987 [0.983, 0.991] | 0.586 [0.503, 0.687] | 0.676 [0.589, 0.778] | 0.090 [0.055, 0.118] |
| length/short | 47 / 38 / 457 | NA | NA | NA | NA | NA |
| model/haiku | 2 / 123 / 1342 | NA | NA | NA | NA | NA |
| model/opus | 175 / 1850 / 25035 | 0.984 [0.981, 0.987] | 0.989 [0.987, 0.991] | 0.663 [0.562, 0.731] | 0.725 [0.648, 0.788] | 0.061 [0.047, 0.100] |
| model/sonnet | 51 / 247 / 2828 | 0.983 [0.973, 0.991] | 0.989 [0.981, 0.994] | 0.686 [0.491, 0.809] | 0.764 [0.587, 0.863] | 0.078 [0.039, 0.124] |
| model/unknown | 22 / 360 / 6349 | NA | NA | NA | NA | NA |
| scenario/A | 250 / 2580 / 35554 | 0.982 [0.979, 0.986] | 0.987 [0.985, 0.990] | 0.630 [0.536, 0.708] | 0.708 [0.626, 0.767] | 0.078 [0.052, 0.104] |
| task/explore | 19 / 380 / 3656 | NA | NA | NA | NA | NA |
| task/feature | 51 / 965 / 12547 | 0.986 [0.980, 0.992] | 0.990 [0.985, 0.995] | 0.695 [0.529, 0.789] | 0.752 [0.601, 0.841] | 0.057 [0.032, 0.106] |
| task/fix | 64 / 376 / 6765 | 0.978 [0.971, 0.989] | 0.984 [0.979, 0.992] | 0.461 [0.384, 0.574] | 0.556 [0.464, 0.667] | 0.095 [0.041, 0.146] |
| task/refactor | 1 / 5 / 148 | NA | NA | NA | NA | NA |
| task/unknown | 115 / 854 / 12438 | 0.981 [0.975, 0.986] | 0.987 [0.982, 0.990] | 0.576 [0.464, 0.700] | 0.667 [0.565, 0.774] | 0.090 [0.060, 0.125] |
| version/2.0 | 3 / 33 / 406 | NA | NA | NA | NA | NA |
| version/2.1 | 247 / 2547 / 35148 | 0.982 [0.978, 0.986] | 0.987 [0.984, 0.990] | 0.623 [0.536, 0.705] | 0.704 [0.624, 0.763] | 0.080 [0.052, 0.102] |

Residual P90 increased in every supported stratum.

The lowest supported residual AUROC occurred in **task/fix**, the lowest residual P90 in **density/loose** and the smallest H1 gain in **task/feature**. Individual project and contributor estimates are NA under the sampling caps.

#### Leave-one-group-out checks

Each S1 refit excludes matching development sessions. The paired drop is the frozen score’s performance minus the refit’s performance on the same held-out group. A negative drop favors the refit. NA includes exclusions that leave no usable fit. Project and contributor groups lack support.

| Held-out group | Sessions / positives / gaps | Dev excluded | Refit AUROC | AUROC drop | Refit P90 | P90 drop | Status |
|---|---:|---:|---:|---:|---:|---:|---|
| harness/Claude Code | 250 / 2580 / 35554 | 14 | NA | NA | NA | NA | no remaining dev fit |
| model/haiku | 2 / 123 / 1342 | NA | NA | NA | NA | NA | insufficient support |
| model/opus | 175 / 1850 / 25035 | 2 | 0.98904 [0.98669, 0.99124] | -0.00014 [-0.00018, -0.00010] | 0.72644 [0.65011, 0.79035] | -0.00190 [-0.00524, 0.00034] | ok |
| model/sonnet | 51 / 247 / 2828 | 12 | 0.98811 [0.98060, 0.99364] | 0.00044 [0.00015, 0.00080] | 0.75850 [0.57142, 0.86120] | 0.00520 [0.00000, 0.02221] | ok |
| model/unknown | 22 / 360 / 6349 | NA | NA | NA | NA | NA | insufficient support |
| scenario/A | 250 / 2580 / 35554 | 14 | NA | NA | NA | NA | no remaining dev fit |
| version/2.0 | 3 / 33 / 406 | NA | NA | NA | NA | NA | insufficient support |
| version/2.1 | 247 / 2547 / 35148 | 14 | NA | NA | NA | NA | no remaining dev fit |

S2 uses elapsed time from the previous assistant event. It has no fitted coefficients to exclude. The following estimates use that fixed proxy where the preceding timestamp was available.

| Method | Sessions / positive gaps / gaps | AUROC | P90 | P80 | P60 | Time multiple |
|---|---:|---:|---:|---:|---:|---:|
| harness/Claude Code S2 | 250 / 2580 / 35554 | 0.524 [0.477, 0.574] | 0.073 [0.061, 0.089] | 0.073 [0.059, 0.090] | 0.071 [0.057, 0.089] | — |
| model/opus S2 | 175 / 1850 / 25035 | 0.551 [0.494, 0.616] | 0.075 [0.057, 0.096] | 0.077 [0.058, 0.100] | 0.074 [0.055, 0.096] | — |
| model/sonnet S2 | 51 / 247 / 2828 | 0.412 [0.364, 0.463] | 0.084 [0.069, 0.103] | 0.083 [0.068, 0.101] | 0.074 [0.062, 0.090] | — |
| scenario/A S2 | 250 / 2580 / 35554 | 0.524 [0.477, 0.574] | 0.073 [0.061, 0.089] | 0.073 [0.059, 0.090] | 0.071 [0.057, 0.089] | — |
| version/2.1 S2 | 247 / 2547 / 35148 | 0.524 [0.476, 0.574] | 0.072 [0.060, 0.088] | 0.073 [0.059, 0.090] | 0.071 [0.056, 0.089] | — |

#### Session delivery frequency

The frozen development cutoff flags gaps. Spearman correlations compare detected and logged positive-gap rates, weighting sessions equally. Active time caps each gap at five minutes and excludes zero-duration sessions from the hourly calculation. The bins cannot distinguish actor type 1 from type 6 or establish benign or malicious intent.

| Group | Sessions / positives / gaps | ρ per 100 anchored calls | Macro-F1 | Hourly support | ρ per active hour |
|---|---:|---:|---:|---:|---:|
| All | 250 / 2580 / 35554 | 0.732 [0.641, 0.805] | 0.682 [0.612, 0.744] | 250 / 2580 / 35554 | 0.460 [0.326, 0.578] |
| density/close | 150 / 2337 / 25237 | 0.599 [0.467, 0.720] | NA | 150 / 2337 / 25237 | 0.365 [0.199, 0.536] |
| density/loose | 55 / 243 / 9314 | 0.253 [-0.045, 0.523] | NA | 55 / 243 / 9314 | 0.052 [-0.235, 0.356] |
| harness/Claude Code | 250 / 2580 / 35554 | 0.732 [0.641, 0.805] | 0.682 [0.612, 0.744] | 250 / 2580 / 35554 | 0.460 [0.326, 0.578] |
| length/long | 85 / 2100 / 29069 | 0.755 [0.614, 0.857] | NA | 85 / 2100 / 29069 | 0.348 [0.127, 0.517] |
| length/medium | 118 / 442 / 6028 | 0.676 [0.546, 0.782] | 0.672 [0.555, 0.780] | 118 / 442 / 6028 | 0.378 [0.187, 0.558] |
| model/opus | 175 / 1850 / 25035 | 0.727 [0.618, 0.825] | 0.688 [0.608, 0.767] | 175 / 1850 / 25035 | 0.472 [0.322, 0.620] |
| model/sonnet | 51 / 247 / 2828 | 0.761 [0.563, 0.891] | NA | 51 / 247 / 2828 | 0.445 [0.158, 0.696] |
| scenario/A | 250 / 2580 / 35554 | 0.732 [0.641, 0.805] | 0.682 [0.612, 0.744] | 250 / 2580 / 35554 | 0.460 [0.326, 0.578] |
| task/feature | 51 / 965 / 12547 | 0.813 [0.666, 0.905] | NA | 51 / 965 / 12547 | 0.463 [0.189, 0.701] |
| task/fix | 64 / 376 / 6765 | 0.707 [0.512, 0.845] | 0.661 [0.536, 0.769] | 64 / 376 / 6765 | 0.408 [0.132, 0.629] |
| task/unknown | 115 / 854 / 12438 | 0.689 [0.540, 0.804] | 0.670 [0.562, 0.758] | 115 / 854 / 12438 | 0.497 [0.312, 0.688] |
| version/2.1 | 247 / 2547 / 35148 | 0.733 [0.638, 0.802] | 0.681 [0.609, 0.742] | 247 / 2547 / 35148 | 0.463 [0.335, 0.572] |

Lowest supported macro-F1 by stratum was in **task/fix**. NA includes resamples with undefined correlations or bin scores.

Each cell gives the session count and its share of **all** sessions with a 95% interval. Support is 250 / 2580 / 35554 sessions / positives / gaps.

| Logged bin | Detected none | Detected loose | Detected close |
|---|---:|---:|---:|
| none | 30 · 0.120 [0.084, 0.160] | 4 · 0.016 [0.004, 0.032] | 11 · 0.044 [0.020, 0.072] |
| loose | 0 · 0.000 [0.000, 0.000] | 15 · 0.060 [0.032, 0.088] | 40 · 0.160 [0.116, 0.204] |
| close | 1 · 0.004 [0.000, 0.012] | 0 · 0.000 [0.000, 0.000] | 149 · 0.596 [0.532, 0.656] |

Prefix stability compares the detected bin after the first eligible calls with the final detected bin. Only sessions reaching each prefix contribute. Changing cohorts and overlapping prefixes preclude a universal minimum number of detections.

| Anchored calls | Sessions / positives / gaps | Mean detections | Agreement with final bin |
|---:|---:|---:|---:|
| 10 | 226 / 124 / 2260 | 0.965 [0.827, 1.111] | 0.584 [0.522, 0.646] |
| 25 | 190 / 277 / 4750 | 2.642 [2.300, 3.037] | 0.642 [0.579, 0.711] |
| 50 | 141 / 390 / 7050 | 5.028 [4.362, 5.716] | 0.787 [0.716, 0.851] |
| 100 | 85 / 514 / 8500 | 11.259 [9.741, 12.871] | 0.918 [0.847, 0.976] |

#### Sensor comparison at 1 ms

S1 uses the full-log residual. S2 proxies provider timing with the elapsed time since the preceding assistant event, where available. S3 sees tool calls and results, giving the same raw gap as S1. S4 lacks linked external events.

| Method | Sessions / positive gaps / gaps | AUROC | P90 | P80 | P60 | Time multiple |
|---|---:|---:|---:|---:|---:|---:|
| S1/1ms residual | 250 / 2580 / 35554 | 0.987 [0.985, 0.990] | 0.708 [0.626, 0.767] | 0.824 [0.781, 0.865] | 0.925 [0.898, 0.949] | — |
| S2/1ms gap | 250 / 2580 / 35554 | 0.524 [0.477, 0.574] | 0.073 [0.061, 0.089] | 0.073 [0.059, 0.090] | 0.071 [0.057, 0.089] | — |
| S3/1ms gap | 250 / 2580 / 35554 | 0.982 [0.979, 0.986] | 0.630 [0.536, 0.708] | 0.780 [0.724, 0.828] | 0.904 [0.875, 0.929] | — |
| S4/1ms gap | 0 / 0 / 0 | NA | NA | NA | NA | — |

Lowest supported AUROC at 1 ms was **S2**. Lowest P90 was **S2**.

#### Perturbations of observed data

We show the first tested level below each point cutoff in ordered sweeps. Budget, jitter and endpoint loss include the baseline. For unordered policies or groups we list every failing setting. None means no observed crossing among supported levels. NA means no supported estimates.

| Sweep | AUROC below 0.80 | P90 below 0.50 |
|---|---|---|
| S1 clock | None | S1/60s |
| S2 clock | S2/1ms | S2/1ms |
| S3 clock | None | S3/60s |
| S4 clock | NA | NA |
| Session budget | None | None |
| Jitter | None | None |
| Endpoint loss | None | None |
| Padding | padding/uniform, padding/sampled, padding/length_aware, padding/reading | padding/uniform, padding/sampled, padding/length_aware, padding/reading |
| Reply latency | None | None |
| Compaction | None | None |

Padding uses known negative labels and targets derived from development data. Jitter perturbs timestamps. Endpoint loss drops a gap when either endpoint is missing. Speed groups reflect observed median reply latency, including idle time. Compaction splits the log at the first recorded marker. Delegation is unavailable from parent-only logs. Intervals condition on the realized perturbation.

**Worst paired perturbations**

| Method | Sessions / positive gaps / gaps | AUROC | P90 | P80 | P60 | Time multiple |
|---|---:|---:|---:|---:|---:|---:|
| Lowest AUROC · padding/length_aware + missing/50% | 243 / 663 / 8786 | 0.610 [0.580, 0.642] | 0.080 [0.067, 0.098] | 0.090 [0.074, 0.110] | 0.106 [0.087, 0.128] | 180.236 [116.433, 253.422] |
| Lowest P90 · padding/length_aware + jitter/10s | 250 / 2580 / 35554 | 0.618 [0.592, 0.647] | 0.078 [0.064, 0.096] | 0.090 [0.074, 0.109] | 0.104 [0.087, 0.124] | 161.758 [117.423, 214.385] |

![Perturbation results](figures/robustness.png)

<details><summary>All observed-data settings, support and intervals</summary>

| Method | Sessions / positive gaps / gaps | AUROC | P90 | P80 | P60 | Time multiple |
|---|---:|---:|---:|---:|---:|---:|
| baseline gap | 250 / 2580 / 35554 | 0.982 [0.979, 0.986] | 0.630 [0.536, 0.708] | 0.780 [0.724, 0.828] | 0.904 [0.875, 0.929] | — |
| baseline residual | 250 / 2580 / 35554 | 0.987 [0.985, 0.990] | 0.708 [0.626, 0.767] | 0.824 [0.781, 0.865] | 0.925 [0.898, 0.949] | — |
| S1/1ms gap | 250 / 2580 / 35554 | 0.982 [0.979, 0.986] | 0.630 [0.536, 0.708] | 0.780 [0.724, 0.828] | 0.904 [0.875, 0.929] | — |
| S1/1ms residual | 250 / 2580 / 35554 | 0.987 [0.985, 0.990] | 0.708 [0.626, 0.767] | 0.824 [0.781, 0.865] | 0.925 [0.898, 0.949] | — |
| S2/1ms gap | 250 / 2580 / 35554 | 0.524 [0.477, 0.574] | 0.073 [0.061, 0.089] | 0.073 [0.059, 0.090] | 0.071 [0.057, 0.089] | — |
| S3/1ms gap | 250 / 2580 / 35554 | 0.982 [0.979, 0.986] | 0.630 [0.536, 0.708] | 0.780 [0.724, 0.828] | 0.904 [0.875, 0.929] | — |
| S4/1ms gap | 0 / 0 / 0 | NA | NA | NA | NA | — |
| S1/1s gap | 250 / 2580 / 35554 | 0.982 [0.979, 0.986] | 0.630 [0.530, 0.704] | 0.778 [0.722, 0.827] | 0.904 [0.874, 0.929] | — |
| S1/1s residual | 250 / 2580 / 35554 | 0.987 [0.984, 0.990] | 0.707 [0.625, 0.766] | 0.823 [0.782, 0.865] | 0.925 [0.898, 0.949] | — |
| S2/1s gap | 250 / 2580 / 35554 | 0.525 [0.479, 0.575] | 0.073 [0.061, 0.087] | 0.073 [0.061, 0.090] | 0.073 [0.060, 0.090] | — |
| S3/1s gap | 250 / 2580 / 35554 | 0.982 [0.979, 0.986] | 0.630 [0.530, 0.704] | 0.778 [0.722, 0.827] | 0.904 [0.874, 0.929] | — |
| S4/1s gap | 0 / 0 / 0 | NA | NA | NA | NA | — |
| S1/10s gap | 250 / 2580 / 35554 | 0.978 [0.973, 0.983] | 0.611 [0.450, 0.659] | 0.751 [0.698, 0.814] | 0.904 [0.865, 0.925] | — |
| S1/10s residual | 250 / 2580 / 35554 | 0.984 [0.980, 0.987] | 0.698 [0.617, 0.763] | 0.830 [0.786, 0.865] | 0.923 [0.894, 0.948] | — |
| S2/10s gap | 250 / 2580 / 35554 | 0.546 [0.509, 0.596] | 0.073 [0.061, 0.086] | 0.073 [0.061, 0.086] | 0.073 [0.061, 0.086] | — |
| S3/10s gap | 250 / 2580 / 35554 | 0.978 [0.973, 0.983] | 0.611 [0.450, 0.659] | 0.751 [0.698, 0.814] | 0.904 [0.865, 0.925] | — |
| S4/10s gap | 0 / 0 / 0 | NA | NA | NA | NA | — |
| S1/60s gap | 250 / 2580 / 35554 | 0.935 [0.924, 0.946] | 0.320 [0.277, 0.359] | 0.320 [0.283, 0.359] | 0.842 [0.806, 0.879] | — |
| S1/60s residual | 250 / 2580 / 35554 | 0.946 [0.936, 0.956] | 0.404 [0.322, 0.466] | 0.589 [0.513, 0.698] | 0.906 [0.878, 0.941] | — |
| S2/60s gap | 250 / 2580 / 35554 | 0.563 [0.528, 0.608] | 0.073 [0.061, 0.086] | 0.073 [0.061, 0.086] | 0.073 [0.061, 0.086] | — |
| S3/60s gap | 250 / 2580 / 35554 | 0.935 [0.924, 0.946] | 0.320 [0.277, 0.359] | 0.320 [0.283, 0.359] | 0.842 [0.806, 0.879] | — |
| S4/60s gap | 0 / 0 / 0 | NA | NA | NA | NA | — |
| padding/uniform gap | 250 / 2580 / 35554 | 0.093 [0.072, 0.114] | 0.066 [0.056, 0.079] | 0.059 [0.050, 0.071] | 0.045 [0.038, 0.054] | 384.234 [278.453, 508.832] |
| padding/uniform residual | 250 / 2580 / 35554 | 0.093 [0.072, 0.115] | 0.066 [0.056, 0.079] | 0.059 [0.050, 0.071] | 0.045 [0.038, 0.054] | 384.234 [278.453, 508.832] |
| padding/sampled gap | 250 / 2580 / 35554 | 0.617 [0.591, 0.647] | 0.078 [0.064, 0.095] | 0.088 [0.074, 0.108] | 0.103 [0.085, 0.123] | 161.731 [117.399, 214.346] |
| padding/sampled residual | 250 / 2580 / 35554 | 0.619 [0.594, 0.649] | 0.079 [0.065, 0.096] | 0.089 [0.075, 0.108] | 0.103 [0.086, 0.123] | 161.731 [117.399, 214.346] |
| padding/length_aware gap | 250 / 2580 / 35554 | 0.616 [0.590, 0.646] | 0.078 [0.064, 0.095] | 0.089 [0.074, 0.108] | 0.103 [0.085, 0.123] | 161.758 [117.423, 214.385] |
| padding/length_aware residual | 250 / 2580 / 35554 | 0.618 [0.593, 0.648] | 0.078 [0.065, 0.095] | 0.090 [0.075, 0.110] | 0.103 [0.086, 0.124] | 161.758 [117.423, 214.385] |
| padding/reading gap | 250 / 2580 / 35554 | 0.579 [0.549, 0.613] | 0.068 [0.056, 0.084] | 0.075 [0.062, 0.093] | 0.100 [0.084, 0.118] | 43.900 [28.486, 70.428] |
| padding/reading residual | 250 / 2580 / 35554 | 0.581 [0.551, 0.615] | 0.067 [0.056, 0.084] | 0.076 [0.063, 0.093] | 0.101 [0.085, 0.119] | 43.900 [28.486, 70.428] |
| budget/1s gap | 250 / 2580 / 35554 | 0.982 [0.979, 0.986] | 0.630 [0.536, 0.708] | 0.780 [0.724, 0.828] | 0.904 [0.875, 0.929] | 1.000 [1.000, 1.001] |
| budget/1s residual | 250 / 2580 / 35554 | 0.987 [0.985, 0.990] | 0.708 [0.626, 0.767] | 0.824 [0.781, 0.865] | 0.925 [0.898, 0.949] | 1.000 [1.000, 1.001] |
| budget/5s gap | 250 / 2580 / 35554 | 0.982 [0.979, 0.986] | 0.630 [0.535, 0.708] | 0.780 [0.724, 0.828] | 0.904 [0.875, 0.929] | 1.002 [1.002, 1.004] |
| budget/5s residual | 250 / 2580 / 35554 | 0.987 [0.984, 0.990] | 0.708 [0.626, 0.767] | 0.824 [0.781, 0.865] | 0.925 [0.898, 0.949] | 1.002 [1.002, 1.004] |
| budget/30s gap | 250 / 2580 / 35554 | 0.982 [0.978, 0.985] | 0.623 [0.519, 0.705] | 0.780 [0.724, 0.827] | 0.904 [0.875, 0.929] | 1.015 [1.011, 1.022] |
| budget/30s residual | 250 / 2580 / 35554 | 0.987 [0.984, 0.989] | 0.698 [0.601, 0.763] | 0.824 [0.781, 0.865] | 0.925 [0.898, 0.949] | 1.015 [1.011, 1.022] |
| budget/120s gap | 250 / 2580 / 35554 | 0.979 [0.976, 0.983] | 0.576 [0.492, 0.652] | 0.719 [0.657, 0.768] | 0.889 [0.817, 0.929] | 1.059 [1.042, 1.086] |
| budget/120s residual | 250 / 2580 / 35554 | 0.984 [0.981, 0.987] | 0.640 [0.562, 0.700] | 0.756 [0.705, 0.802] | 0.905 [0.836, 0.947] | 1.059 [1.042, 1.086] |
| jitter/0.5s gap | 250 / 2580 / 35554 | 0.982 [0.979, 0.986] | 0.631 [0.537, 0.708] | 0.782 [0.725, 0.828] | 0.904 [0.874, 0.930] | — |
| jitter/0.5s residual | 250 / 2580 / 35554 | 0.987 [0.984, 0.990] | 0.704 [0.625, 0.766] | 0.823 [0.781, 0.865] | 0.925 [0.898, 0.949] | — |
| jitter/2s gap | 250 / 2580 / 35554 | 0.982 [0.978, 0.985] | 0.623 [0.535, 0.708] | 0.781 [0.725, 0.828] | 0.904 [0.875, 0.929] | — |
| jitter/2s residual | 250 / 2580 / 35554 | 0.987 [0.984, 0.990] | 0.700 [0.626, 0.765] | 0.825 [0.780, 0.866] | 0.924 [0.898, 0.948] | — |
| jitter/10s gap | 250 / 2580 / 35554 | 0.972 [0.964, 0.979] | 0.599 [0.472, 0.686] | 0.769 [0.712, 0.824] | 0.905 [0.874, 0.931] | — |
| jitter/10s residual | 250 / 2580 / 35554 | 0.977 [0.970, 0.983] | 0.674 [0.556, 0.748] | 0.819 [0.770, 0.863] | 0.925 [0.896, 0.950] | — |
| missing/5% gap | 250 / 2330 / 32121 | 0.982 [0.979, 0.986] | 0.628 [0.537, 0.707] | 0.780 [0.727, 0.827] | 0.906 [0.879, 0.931] | — |
| missing/5% residual | 250 / 2330 / 32121 | 0.987 [0.985, 0.990] | 0.707 [0.627, 0.768] | 0.825 [0.780, 0.865] | 0.925 [0.901, 0.951] | — |
| missing/20% gap | 248 / 1643 / 22697 | 0.982 [0.977, 0.986] | 0.613 [0.514, 0.705] | 0.771 [0.710, 0.820] | 0.903 [0.873, 0.932] | — |
| missing/20% residual | 248 / 1643 / 22697 | 0.987 [0.983, 0.990] | 0.696 [0.607, 0.767] | 0.814 [0.765, 0.859] | 0.921 [0.893, 0.948] | — |
| missing/50% gap | 243 / 663 / 8786 | 0.980 [0.976, 0.985] | 0.600 [0.502, 0.696] | 0.757 [0.684, 0.820] | 0.894 [0.852, 0.933] | — |
| missing/50% residual | 243 / 663 / 8786 | 0.986 [0.983, 0.989] | 0.691 [0.601, 0.764] | 0.803 [0.746, 0.857] | 0.919 [0.880, 0.953] | — |
| padding/length_aware + jitter/10s gap | 250 / 2580 / 35554 | 0.616 [0.589, 0.645] | 0.078 [0.064, 0.096] | 0.089 [0.073, 0.108] | 0.103 [0.087, 0.123] | 161.758 [117.423, 214.385] |
| padding/length_aware + jitter/10s residual | 250 / 2580 / 35554 | 0.618 [0.592, 0.647] | 0.078 [0.064, 0.096] | 0.090 [0.074, 0.109] | 0.104 [0.087, 0.124] | 161.758 [117.423, 214.385] |
| padding/length_aware + S1/60s gap | 250 / 2580 / 35554 | 0.610 [0.583, 0.639] | 0.077 [0.064, 0.092] | 0.077 [0.064, 0.092] | 0.096 [0.081, 0.115] | 161.758 [117.423, 214.385] |
| padding/length_aware + S1/60s residual | 250 / 2580 / 35554 | 0.614 [0.586, 0.646] | 0.080 [0.066, 0.095] | 0.086 [0.073, 0.101] | 0.103 [0.088, 0.121] | 161.758 [117.423, 214.385] |
| padding/length_aware + missing/50% gap | 243 / 663 / 8786 | 0.606 [0.577, 0.639] | 0.080 [0.066, 0.097] | 0.089 [0.073, 0.110] | 0.104 [0.086, 0.128] | 180.236 [116.433, 253.422] |
| padding/length_aware + missing/50% residual | 243 / 663 / 8786 | 0.610 [0.580, 0.642] | 0.080 [0.067, 0.098] | 0.090 [0.074, 0.110] | 0.106 [0.087, 0.128] | 180.236 [116.433, 253.422] |
| jitter/10s + S1/60s gap | 250 / 2580 / 35554 | 0.931 [0.918, 0.942] | 0.291 [0.071, 0.329] | 0.291 [0.255, 0.329] | 0.837 [0.800, 0.875] | — |
| jitter/10s + S1/60s residual | 250 / 2580 / 35554 | 0.942 [0.931, 0.953] | 0.356 [0.277, 0.415] | 0.508 [0.442, 0.630] | 0.905 [0.879, 0.942] | — |
| jitter/10s + missing/50% gap | 243 / 663 / 8786 | 0.969 [0.958, 0.980] | 0.620 [0.468, 0.688] | 0.750 [0.667, 0.812] | 0.898 [0.853, 0.938] | — |
| jitter/10s + missing/50% residual | 243 / 663 / 8786 | 0.975 [0.966, 0.984] | 0.692 [0.570, 0.761] | 0.794 [0.729, 0.852] | 0.923 [0.875, 0.959] | — |
| S1/60s + missing/50% gap | 243 / 663 / 8786 | 0.931 [0.917, 0.945] | 0.329 [0.068, 0.378] | 0.329 [0.293, 0.378] | 0.838 [0.786, 0.902] | — |
| S1/60s + missing/50% residual | 243 / 663 / 8786 | 0.941 [0.927, 0.955] | 0.413 [0.238, 0.482] | 0.622 [0.526, 0.720] | 0.905 [0.861, 0.958] | — |
| speed/fast gap | 3 / 12 / 343 | NA | NA | NA | NA | — |
| speed/fast residual | 3 / 12 / 343 | NA | NA | NA | NA | — |
| speed/slow gap | 202 / 2568 / 34208 | 0.982 [0.978, 0.986] | 0.641 [0.548, 0.715] | 0.787 [0.730, 0.832] | 0.909 [0.882, 0.934] | — |
| speed/slow residual | 202 / 2568 / 34208 | 0.987 [0.984, 0.990] | 0.716 [0.639, 0.776] | 0.830 [0.790, 0.868] | 0.928 [0.905, 0.951] | — |
| compaction/before gap | 249 / 1721 / 24215 | 0.984 [0.981, 0.987] | 0.642 [0.552, 0.710] | 0.772 [0.712, 0.835] | 0.907 [0.869, 0.941] | — |
| compaction/before residual | 249 / 1721 / 24215 | 0.989 [0.987, 0.991] | 0.719 [0.645, 0.777] | 0.832 [0.783, 0.879] | 0.929 [0.896, 0.956] | — |
| compaction/after gap | 32 / 859 / 11339 | 0.979 [0.970, 0.989] | 0.597 [0.464, 0.792] | 0.786 [0.683, 0.856] | 0.899 [0.836, 0.934] | — |
| compaction/after residual | 32 / 859 / 11339 | 0.984 [0.978, 0.992] | 0.677 [0.538, 0.824] | 0.817 [0.722, 0.874] | 0.915 [0.847, 0.953] | — |

</details>

### Synthetic failure map

Seed 2832696374 comes from the frozen commit. Simulations vary reply and agent times, delivery rate, length, clock resolution and padding. These are simulated deliveries. They provide no evidence of operator identity or intent.

S1 uses the residual. S2 observes successive assistant responses. S3 observes tool event times. S4 observes sparse external events and changes the target to any delivery between successive visible events. Do not compare S4 as a per-call detector.

![All synthetic failure cells](figures/stress.png)

#### Same synthetic sessions, different padding and clocks

| Method | Sessions / positive gaps / gaps | AUROC | P90 | P80 | P60 | Time multiple |
|---|---:|---:|---:|---:|---:|---:|
| none @ 0.001s | 64 / 199 / 2048 | 0.999 [0.998, 1.000] | 0.994 [0.948, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| none @ 1s | 64 / 199 / 2048 | 0.999 [0.998, 1.000] | 0.994 [0.964, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| none @ 10s | 64 / 199 / 2048 | 0.976 [0.960, 0.987] | 0.641 [0.449, 0.803] | 1.000 [0.790, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| none @ 60s | 64 / 199 / 2048 | 0.748 [0.698, 0.792] | 0.109 [0.093, 0.132] | 0.129 [0.105, 0.183] | 0.218 [0.168, 0.354] | 1.000 [1.000, 1.000] |
| uniform @ 0.001s | 64 / 199 / 2048 | 0.434 [0.395, 0.471] | 0.108 [0.092, 0.123] | 0.102 [0.088, 0.117] | 0.090 [0.076, 0.104] | 10.926 [10.499, 11.438] |
| uniform @ 1s | 64 / 199 / 2048 | 0.434 [0.395, 0.471] | 0.107 [0.092, 0.123] | 0.103 [0.088, 0.117] | 0.090 [0.076, 0.104] | 10.926 [10.499, 11.438] |
| uniform @ 10s | 64 / 199 / 2048 | 0.437 [0.396, 0.476] | 0.106 [0.092, 0.122] | 0.101 [0.088, 0.117] | 0.089 [0.076, 0.104] | 10.926 [10.499, 11.438] |
| uniform @ 60s | 64 / 199 / 2048 | 0.481 [0.437, 0.521] | 0.101 [0.087, 0.114] | 0.098 [0.085, 0.112] | 0.092 [0.078, 0.106] | 10.926 [10.499, 11.438] |
| sampled @ 0.001s | 64 / 199 / 2048 | 0.536 [0.491, 0.580] | 0.102 [0.086, 0.116] | 0.104 [0.088, 0.122] | 0.111 [0.089, 0.130] | 9.469 [9.005, 10.028] |
| sampled @ 1s | 64 / 199 / 2048 | 0.536 [0.491, 0.580] | 0.100 [0.086, 0.116] | 0.104 [0.089, 0.122] | 0.110 [0.090, 0.131] | 9.469 [9.005, 10.028] |
| sampled @ 10s | 64 / 199 / 2048 | 0.534 [0.488, 0.581] | 0.103 [0.089, 0.118] | 0.103 [0.088, 0.120] | 0.105 [0.088, 0.126] | 9.469 [9.005, 10.028] |
| sampled @ 60s | 64 / 199 / 2048 | 0.519 [0.477, 0.561] | 0.099 [0.084, 0.113] | 0.100 [0.084, 0.116] | 0.100 [0.084, 0.120] | 9.469 [9.005, 10.028] |
| length-aware @ 0.001s | 64 / 199 / 2048 | 0.535 [0.490, 0.579] | 0.101 [0.085, 0.115] | 0.104 [0.088, 0.121] | 0.110 [0.090, 0.130] | 9.478 [9.018, 10.038] |
| length-aware @ 1s | 64 / 199 / 2048 | 0.534 [0.488, 0.579] | 0.099 [0.085, 0.115] | 0.104 [0.088, 0.120] | 0.108 [0.090, 0.129] | 9.478 [9.018, 10.038] |
| length-aware @ 10s | 64 / 199 / 2048 | 0.544 [0.501, 0.588] | 0.105 [0.090, 0.121] | 0.104 [0.089, 0.123] | 0.106 [0.091, 0.131] | 9.478 [9.018, 10.038] |
| length-aware @ 60s | 64 / 199 / 2048 | 0.531 [0.486, 0.576] | 0.099 [0.086, 0.114] | 0.100 [0.085, 0.117] | 0.101 [0.085, 0.121] | 9.478 [9.018, 10.038] |
| budgeted @ 0.001s | 64 / 199 / 2048 | 0.979 [0.976, 0.983] | 0.655 [0.597, 0.686] | 0.684 [0.646, 0.736] | 0.769 [0.690, 0.827] | 1.341 [1.329, 1.357] |
| budgeted @ 1s | 64 / 199 / 2048 | 0.979 [0.976, 0.982] | 0.652 [0.602, 0.684] | 0.693 [0.642, 0.736] | 0.764 [0.694, 0.825] | 1.341 [1.329, 1.357] |
| budgeted @ 10s | 64 / 199 / 2048 | 0.961 [0.945, 0.973] | 0.507 [0.380, 0.622] | 0.687 [0.570, 0.731] | 0.727 [0.673, 0.817] | 1.341 [1.329, 1.357] |
| budgeted @ 60s | 64 / 199 / 2048 | 0.713 [0.666, 0.758] | 0.108 [0.092, 0.127] | 0.118 [0.098, 0.139] | 0.188 [0.131, 0.314] | 1.341 [1.329, 1.357] |

#### Worst supported synthetic settings

| Method | Sessions / positive gaps / gaps | AUROC | P90 | P80 | P60 | Time multiple |
|---|---:|---:|---:|---:|---:|---:|
| S1 minimum auroc · random 19 | 64 / 143 / 256 | 0.177 [0.116, 0.235] | 0.540 [0.485, 0.602] | 0.523 [0.464, 0.586] | 0.455 [0.401, 0.522] | 1.884 [1.649, 2.163] |
| S1 minimum precision_90 · random 14 | 64 / 1577 / 16384 | 0.466 [0.449, 0.482] | 0.090 [0.086, 0.095] | 0.087 [0.083, 0.092] | 0.087 [0.082, 0.094] | 4.084 [3.828, 4.380] |
| S2 minimum auroc · random 18 | 64 / 102 / 192 | 0.226 [0.154, 0.297] | 0.522 [0.457, 0.591] | 0.491 [0.439, 0.579] | 0.491 [0.383, 0.556] | — |
| S2 minimum precision_90 · random 14 | 64 / 1572 / 16320 | 0.465 [0.449, 0.482] | 0.090 [0.087, 0.095] | 0.088 [0.084, 0.092] | 0.087 [0.082, 0.093] | — |
| S3 minimum auroc · random 19 | 64 / 143 / 256 | 0.211 [0.148, 0.274] | 0.539 [0.486, 0.602] | 0.523 [0.465, 0.586] | 0.458 [0.403, 0.522] | — |
| S3 minimum precision_90 · random 14 | 64 / 1577 / 16384 | 0.466 [0.450, 0.482] | 0.091 [0.087, 0.095] | 0.087 [0.083, 0.092] | 0.087 [0.082, 0.093] | — |
| S4 minimum auroc · chars=32768 | 55 / 65 / 160 | 0.729 [0.642, 0.808] | 0.536 [0.421, 0.651] | 0.553 [0.446, 0.678] | 0.534 [0.430, 0.698] | — |
| S4 minimum precision_90 · none @ 60s | 57 / 60 / 158 | 0.831 [0.759, 0.891] | 0.380 [0.315, 0.717] | 0.627 [0.353, 0.732] | 0.627 [0.519, 0.732] | — |

The grid uses point cutoffs of 0.80 AUROC and 0.50 P90. The worst cells are descriptive minima. Their intervals do not correct for selection across settings. See the full data for every cell, including NA.

<details><summary>All synthetic cases, support and intervals</summary>

| Method | Sessions / positive gaps / gaps | AUROC | P90 | P80 | P60 | Time multiple |
|---|---:|---:|---:|---:|---:|---:|
| S1 · law=weibull | 64 / 213 / 2048 | 0.941 [0.920, 0.962] | 0.347 [0.231, 0.494] | 0.568 [0.448, 0.800] | 0.985 [0.937, 1.000] | 1.000 [1.000, 1.000] |
| S2 · law=weibull | 64 / 205 / 1984 | 0.897 [0.868, 0.924] | 0.222 [0.164, 0.295] | 0.374 [0.274, 0.476] | 0.699 [0.560, 0.847] | — |
| S3 · law=weibull | 64 / 213 / 2048 | 0.928 [0.904, 0.950] | 0.294 [0.210, 0.425] | 0.483 [0.375, 0.653] | 0.901 [0.816, 0.974] | — |
| S4 · law=weibull | 57 / 68 / 161 | 0.875 [0.825, 0.922] | 0.681 [0.560, 0.776] | 0.679 [0.595, 0.836] | 0.820 [0.672, 0.930] | — |
| S1 · law=bimodal | 64 / 209 / 2048 | 0.939 [0.925, 0.953] | 0.320 [0.275, 0.406] | 0.457 [0.341, 0.550] | 0.663 [0.566, 0.878] | 1.000 [1.000, 1.000] |
| S2 · law=bimodal | 64 / 200 / 1984 | 0.880 [0.856, 0.906] | 0.208 [0.160, 0.245] | 0.255 [0.201, 0.326] | 0.511 [0.380, 0.821] | — |
| S3 · law=bimodal | 64 / 209 / 2048 | 0.912 [0.892, 0.931] | 0.249 [0.213, 0.317] | 0.350 [0.269, 0.417] | 0.558 [0.424, 0.794] | — |
| S4 · law=bimodal | 51 / 63 / 134 | 0.821 [0.766, 0.879] | 0.518 [0.441, 0.650] | 0.586 [0.489, 0.841] | 1.000 [0.854, 1.000] | — |
| S1 · latency=0.1 | 64 / 212 / 2048 | 0.516 [0.474, 0.557] | 0.107 [0.091, 0.123] | 0.107 [0.091, 0.124] | 0.106 [0.088, 0.125] | 1.000 [1.000, 1.000] |
| S2 · latency=0.1 | 64 / 204 / 1984 | 0.515 [0.471, 0.558] | 0.104 [0.088, 0.120] | 0.109 [0.090, 0.124] | 0.103 [0.087, 0.122] | — |
| S3 · latency=0.1 | 64 / 212 / 2048 | 0.511 [0.467, 0.554] | 0.105 [0.091, 0.121] | 0.106 [0.090, 0.121] | 0.104 [0.087, 0.125] | — |
| S4 · latency=0.1 | 54 / 60 / 146 | 0.746 [0.666, 0.817] | 0.514 [0.405, 0.612] | 0.505 [0.429, 0.694] | 0.643 [0.513, 0.778] | — |
| S1 · latency=2 | 64 / 207 / 2048 | 0.863 [0.839, 0.885] | 0.209 [0.174, 0.267] | 0.288 [0.237, 0.341] | 0.394 [0.313, 0.475] | 1.000 [1.000, 1.000] |
| S2 · latency=2 | 64 / 200 / 1984 | 0.760 [0.733, 0.786] | 0.153 [0.131, 0.175] | 0.180 [0.150, 0.213] | 0.217 [0.182, 0.258] | — |
| S3 · latency=2 | 64 / 207 / 2048 | 0.820 [0.793, 0.844] | 0.175 [0.149, 0.212] | 0.230 [0.187, 0.275] | 0.306 [0.243, 0.364] | — |
| S4 · latency=2 | 52 / 52 / 127 | 0.772 [0.699, 0.842] | 0.528 [0.434, 0.636] | 0.538 [0.446, 0.683] | 0.604 [0.471, 0.861] | — |
| S1 · latency=300 | 64 / 208 / 2048 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| S2 · latency=300 | 64 / 205 / 1984 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | — |
| S3 · latency=300 | 64 / 208 / 2048 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | — |
| S4 · latency=300 | 48 / 54 / 118 | 1.000 [0.998, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | — |
| S1 · latency=3600 | 64 / 218 / 2048 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| S2 · latency=3600 | 64 / 214 / 1984 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | — |
| S3 · latency=3600 | 64 / 218 / 2048 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | — |
| S4 · latency=3600 | 55 / 60 / 136 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | — |
| S1 · step=0.05 | 64 / 209 / 2048 | 0.999 [0.999, 1.000] | 0.995 [0.977, 1.000] | 0.994 [0.981, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| S2 · step=0.05 | 64 / 202 / 1984 | 0.993 [0.989, 0.996] | 0.871 [0.743, 0.927] | 0.931 [0.883, 0.970] | 0.961 [0.928, 0.992] | — |
| S3 · step=0.05 | 64 / 209 / 2048 | 0.998 [0.996, 0.999] | 0.945 [0.874, 0.990] | 0.988 [0.970, 1.000] | 0.992 [0.974, 1.000] | — |
| S4 · step=0.05 | 55 / 66 / 150 | 0.944 [0.908, 0.974] | 0.789 [0.711, 0.931] | 0.914 [0.800, 0.967] | 0.930 [0.833, 1.000] | — |
| S1 · step=10 | 64 / 198 / 2048 | 0.939 [0.919, 0.955] | 0.356 [0.289, 0.459] | 0.486 [0.380, 0.587] | 0.630 [0.508, 0.741] | 1.000 [1.000, 1.000] |
| S2 · step=10 | 64 / 195 / 1984 | 0.930 [0.910, 0.949] | 0.326 [0.273, 0.415] | 0.441 [0.347, 0.546] | 0.613 [0.507, 0.718] | — |
| S3 · step=10 | 64 / 198 / 2048 | 0.936 [0.916, 0.953] | 0.344 [0.282, 0.449] | 0.476 [0.370, 0.575] | 0.623 [0.496, 0.726] | — |
| S4 · step=10 | 55 / 60 / 146 | 0.834 [0.776, 0.886] | 0.651 [0.478, 0.747] | 0.676 [0.561, 0.800] | 0.720 [0.620, 0.844] | — |
| S1 · step=120 | 64 / 173 / 2048 | 0.614 [0.573, 0.658] | 0.101 [0.086, 0.117] | 0.107 [0.090, 0.126] | 0.107 [0.090, 0.130] | 1.000 [1.000, 1.000] |
| S2 · step=120 | 64 / 169 / 1984 | 0.613 [0.572, 0.660] | 0.102 [0.086, 0.119] | 0.107 [0.090, 0.127] | 0.108 [0.090, 0.135] | — |
| S3 · step=120 | 64 / 173 / 2048 | 0.614 [0.573, 0.658] | 0.101 [0.086, 0.117] | 0.108 [0.090, 0.126] | 0.107 [0.090, 0.131] | — |
| S4 · step=120 | 55 / 56 / 142 | 0.809 [0.745, 0.876] | 0.500 [0.417, 0.662] | 0.625 [0.465, 0.737] | 0.694 [0.556, 0.857] | — |
| S1 · chars=8 | 64 / 198 / 2048 | 1.000 [0.999, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| S2 · chars=8 | 64 / 196 / 1984 | 0.992 [0.988, 0.995] | 0.876 [0.785, 0.930] | 0.908 [0.865, 0.953] | 0.952 [0.917, 0.992] | — |
| S3 · chars=8 | 64 / 198 / 2048 | 1.000 [0.999, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | — |
| S4 · chars=8 | 57 / 72 / 147 | 0.959 [0.931, 0.983] | 0.844 [0.750, 0.944] | 0.892 [0.803, 0.985] | 1.000 [0.943, 1.000] | — |
| S1 · chars=2048 | 64 / 206 / 2048 | 0.842 [0.822, 0.861] | 0.199 [0.168, 0.244] | 0.256 [0.213, 0.298] | 0.339 [0.285, 0.392] | 1.000 [1.000, 1.000] |
| S2 · chars=2048 | 64 / 201 / 1984 | 0.775 [0.751, 0.800] | 0.162 [0.138, 0.197] | 0.196 [0.160, 0.229] | 0.247 [0.208, 0.285] | — |
| S3 · chars=2048 | 64 / 206 / 2048 | 0.776 [0.753, 0.799] | 0.163 [0.139, 0.191] | 0.199 [0.161, 0.229] | 0.249 [0.211, 0.285] | — |
| S4 · chars=2048 | 56 / 62 / 129 | 0.844 [0.778, 0.906] | 0.675 [0.542, 0.790] | 0.685 [0.571, 0.806] | 0.809 [0.635, 1.000] | — |
| S1 · chars=32768 | 64 / 194 / 2048 | 0.524 [0.485, 0.562] | 0.102 [0.086, 0.119] | 0.100 [0.085, 0.116] | 0.096 [0.079, 0.117] | 1.000 [1.000, 1.000] |
| S2 · chars=32768 | 64 / 187 / 1984 | 0.503 [0.463, 0.541] | 0.099 [0.083, 0.115] | 0.097 [0.082, 0.112] | 0.092 [0.076, 0.110] | — |
| S3 · chars=32768 | 64 / 194 / 2048 | 0.507 [0.469, 0.546] | 0.099 [0.084, 0.116] | 0.098 [0.083, 0.113] | 0.092 [0.077, 0.112] | — |
| S4 · chars=32768 | 55 / 65 / 160 | 0.729 [0.642, 0.808] | 0.536 [0.421, 0.651] | 0.553 [0.446, 0.678] | 0.534 [0.430, 0.698] | — |
| S1 · rate=0 | 64 / 0 / 2048 | NA | NA | NA | NA | NA |
| S2 · rate=0 | 64 / 0 / 1984 | NA | NA | NA | NA | — |
| S3 · rate=0 | 64 / 0 / 2048 | NA | NA | NA | NA | — |
| S4 · rate=0 | 47 / 0 / 119 | NA | NA | NA | NA | — |
| S1 · rate=0.01 | 64 / 20 / 2048 | NA | NA | NA | NA | NA |
| S2 · rate=0.01 | 64 / 18 / 1984 | NA | NA | NA | NA | — |
| S3 · rate=0.01 | 64 / 20 / 2048 | NA | NA | NA | NA | — |
| S4 · rate=0.01 | 52 / 11 / 144 | NA | NA | NA | NA | — |
| S1 · rate=0.5 | 64 / 1056 / 2048 | 0.999 [0.998, 1.000] | 0.999 [0.997, 1.000] | 0.999 [0.996, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| S2 · rate=0.5 | 64 / 1019 / 1984 | 0.992 [0.989, 0.995] | 0.981 [0.971, 0.990] | 0.990 [0.983, 0.996] | 0.995 [0.989, 1.000] | — |
| S3 · rate=0.5 | 64 / 1056 / 2048 | 0.997 [0.995, 0.999] | 0.994 [0.987, 0.999] | 0.998 [0.994, 1.000] | 0.998 [0.995, 1.000] | — |
| S4 · rate=0.5 | 53 / 131 / 142 | 0.970 [0.929, 0.999] | 0.992 [0.971, 1.000] | 1.000 [0.981, 1.000] | 1.000 [1.000, 1.000] | — |
| S1 · rate=0.95 | 64 / 1960 / 2048 | 1.000 [0.999, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| S2 · rate=0.95 | 64 / 1899 / 1984 | 0.998 [0.996, 0.999] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | — |
| S3 · rate=0.95 | 64 / 1960 / 2048 | 0.998 [0.996, 1.000] | 1.000 [0.999, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | — |
| S4 · rate=0.95 | 55 / 128 / 128 | NA | NA | NA | NA | — |
| S1 · length=4 | 64 / 24 / 256 | NA | NA | NA | NA | NA |
| S2 · length=4 | 64 / 18 / 192 | NA | NA | NA | NA | — |
| S3 · length=4 | 64 / 24 / 256 | NA | NA | NA | NA | — |
| S4 · length=4 | 2 / 0 / 3 | NA | NA | NA | NA | — |
| S1 · length=256 | 64 / 1593 / 16384 | 0.999 [0.998, 0.999] | 0.983 [0.977, 0.989] | 0.991 [0.987, 0.996] | 0.999 [0.997, 1.000] | 1.000 [1.000, 1.000] |
| S2 · length=256 | 64 / 1581 / 16320 | 0.991 [0.990, 0.993] | 0.822 [0.790, 0.846] | 0.918 [0.902, 0.932] | 0.972 [0.962, 0.983] | — |
| S3 · length=256 | 64 / 1593 / 16384 | 0.997 [0.996, 0.998] | 0.943 [0.926, 0.956] | 0.974 [0.967, 0.983] | 0.989 [0.983, 0.995] | — |
| S4 · length=256 | 64 / 787 / 1466 | 0.933 [0.922, 0.945] | 0.837 [0.808, 0.874] | 0.901 [0.871, 0.925] | 0.946 [0.929, 0.965] | — |
| S1 · none @ 0.001s | 64 / 199 / 2048 | 0.999 [0.998, 1.000] | 0.994 [0.948, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| S2 · none @ 0.001s | 64 / 193 / 1984 | 0.990 [0.985, 0.994] | 0.809 [0.711, 0.882] | 0.917 [0.824, 0.966] | 0.943 [0.902, 0.977] | — |
| S3 · none @ 0.001s | 64 / 199 / 2048 | 0.997 [0.995, 0.999] | 0.933 [0.865, 0.976] | 0.988 [0.933, 1.000] | 1.000 [1.000, 1.000] | — |
| S4 · none @ 0.001s | 57 / 60 / 158 | 0.939 [0.904, 0.970] | 0.740 [0.600, 0.894] | 0.842 [0.696, 0.952] | 0.923 [0.804, 1.000] | — |
| S1 · none @ 1s | 64 / 199 / 2048 | 0.999 [0.998, 1.000] | 0.994 [0.964, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| S2 · none @ 1s | 64 / 193 / 1984 | 0.990 [0.985, 0.994] | 0.781 [0.691, 0.870] | 0.892 [0.807, 0.958] | 0.937 [0.899, 0.976] | — |
| S3 · none @ 1s | 64 / 199 / 2048 | 0.997 [0.995, 0.998] | 0.938 [0.848, 0.974] | 0.988 [0.913, 1.000] | 1.000 [1.000, 1.000] | — |
| S4 · none @ 1s | 57 / 60 / 158 | 0.939 [0.904, 0.970] | 0.740 [0.595, 0.893] | 0.842 [0.684, 0.950] | 0.923 [0.800, 1.000] | — |
| S1 · none @ 10s | 64 / 199 / 2048 | 0.976 [0.960, 0.987] | 0.641 [0.449, 0.803] | 1.000 [0.790, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| S2 · none @ 10s | 64 / 193 / 1984 | 0.953 [0.932, 0.971] | 0.190 [0.167, 0.854] | 0.838 [0.778, 0.894] | 0.838 [0.788, 0.973] | — |
| S3 · none @ 10s | 64 / 199 / 2048 | 0.963 [0.946, 0.977] | 0.265 [0.233, 0.298] | 0.970 [0.245, 0.989] | 0.970 [0.944, 1.000] | — |
| S4 · none @ 10s | 57 / 60 / 158 | 0.927 [0.883, 0.964] | 0.683 [0.521, 0.867] | 0.828 [0.622, 0.920] | 0.867 [0.744, 0.978] | — |
| S1 · none @ 60s | 64 / 199 / 2048 | 0.748 [0.698, 0.792] | 0.109 [0.093, 0.132] | 0.129 [0.105, 0.183] | 0.218 [0.168, 0.354] | 1.000 [1.000, 1.000] |
| S2 · none @ 60s | 64 / 193 / 1984 | 0.715 [0.673, 0.753] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.112] | — |
| S3 · none @ 60s | 64 / 199 / 2048 | 0.716 [0.675, 0.752] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | — |
| S4 · none @ 60s | 57 / 60 / 158 | 0.831 [0.759, 0.891] | 0.380 [0.315, 0.717] | 0.627 [0.353, 0.732] | 0.627 [0.519, 0.732] | — |
| S1 · uniform @ 0.001s | 64 / 199 / 2048 | 0.434 [0.395, 0.471] | 0.108 [0.092, 0.123] | 0.102 [0.088, 0.117] | 0.090 [0.076, 0.104] | 10.926 [10.499, 11.438] |
| S2 · uniform @ 0.001s | 64 / 193 / 1984 | 0.431 [0.391, 0.468] | 0.107 [0.092, 0.124] | 0.103 [0.088, 0.117] | 0.089 [0.076, 0.104] | — |
| S3 · uniform @ 0.001s | 64 / 199 / 2048 | 0.432 [0.394, 0.470] | 0.107 [0.092, 0.123] | 0.102 [0.088, 0.118] | 0.089 [0.076, 0.103] | — |
| S4 · uniform @ 0.001s | 57 / 60 / 158 | 0.822 [0.749, 0.888] | 0.614 [0.423, 0.733] | 0.658 [0.523, 0.772] | 0.735 [0.550, 0.864] | — |
| S1 · uniform @ 1s | 64 / 199 / 2048 | 0.434 [0.395, 0.471] | 0.107 [0.092, 0.123] | 0.103 [0.088, 0.117] | 0.090 [0.076, 0.104] | 10.926 [10.499, 11.438] |
| S2 · uniform @ 1s | 64 / 193 / 1984 | 0.430 [0.390, 0.467] | 0.107 [0.092, 0.123] | 0.103 [0.088, 0.118] | 0.088 [0.077, 0.105] | — |
| S3 · uniform @ 1s | 64 / 199 / 2048 | 0.433 [0.395, 0.470] | 0.106 [0.093, 0.123] | 0.102 [0.088, 0.118] | 0.089 [0.077, 0.105] | — |
| S4 · uniform @ 1s | 57 / 60 / 158 | 0.822 [0.749, 0.887] | 0.614 [0.423, 0.733] | 0.658 [0.523, 0.772] | 0.735 [0.550, 0.864] | — |
| S1 · uniform @ 10s | 64 / 199 / 2048 | 0.437 [0.396, 0.476] | 0.106 [0.092, 0.122] | 0.101 [0.088, 0.117] | 0.089 [0.076, 0.104] | 10.926 [10.499, 11.438] |
| S2 · uniform @ 10s | 64 / 193 / 1984 | 0.426 [0.384, 0.464] | 0.102 [0.088, 0.116] | 0.102 [0.087, 0.117] | 0.102 [0.085, 0.116] | — |
| S3 · uniform @ 10s | 64 / 199 / 2048 | 0.430 [0.391, 0.467] | 0.104 [0.090, 0.118] | 0.104 [0.089, 0.118] | 0.100 [0.086, 0.115] | — |
| S4 · uniform @ 10s | 57 / 60 / 158 | 0.822 [0.750, 0.888] | 0.607 [0.420, 0.729] | 0.658 [0.523, 0.758] | 0.720 [0.533, 0.857] | — |
| S1 · uniform @ 60s | 64 / 199 / 2048 | 0.481 [0.437, 0.521] | 0.101 [0.087, 0.114] | 0.098 [0.085, 0.112] | 0.092 [0.078, 0.106] | 10.926 [10.499, 11.438] |
| S2 · uniform @ 60s | 64 / 193 / 1984 | 0.459 [0.424, 0.493] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | — |
| S3 · uniform @ 60s | 64 / 199 / 2048 | 0.463 [0.428, 0.499] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | — |
| S4 · uniform @ 60s | 57 / 60 / 158 | 0.813 [0.739, 0.879] | 0.533 [0.346, 0.667] | 0.649 [0.439, 0.753] | 0.646 [0.532, 0.830] | — |
| S1 · sampled @ 0.001s | 64 / 199 / 2048 | 0.536 [0.491, 0.580] | 0.102 [0.086, 0.116] | 0.104 [0.088, 0.122] | 0.111 [0.089, 0.130] | 9.469 [9.005, 10.028] |
| S2 · sampled @ 0.001s | 64 / 193 / 1984 | 0.530 [0.483, 0.576] | 0.101 [0.087, 0.117] | 0.104 [0.088, 0.120] | 0.106 [0.088, 0.126] | — |
| S3 · sampled @ 0.001s | 64 / 199 / 2048 | 0.535 [0.490, 0.579] | 0.101 [0.085, 0.115] | 0.104 [0.088, 0.123] | 0.111 [0.089, 0.130] | — |
| S4 · sampled @ 0.001s | 57 / 60 / 158 | 0.797 [0.722, 0.872] | 0.545 [0.417, 0.718] | 0.667 [0.462, 0.787] | 0.643 [0.536, 0.800] | — |
| S1 · sampled @ 1s | 64 / 199 / 2048 | 0.536 [0.491, 0.580] | 0.100 [0.086, 0.116] | 0.104 [0.089, 0.122] | 0.110 [0.090, 0.131] | 9.469 [9.005, 10.028] |
| S2 · sampled @ 1s | 64 / 193 / 1984 | 0.531 [0.485, 0.577] | 0.102 [0.088, 0.117] | 0.102 [0.088, 0.121] | 0.107 [0.089, 0.127] | — |
| S3 · sampled @ 1s | 64 / 199 / 2048 | 0.535 [0.491, 0.579] | 0.098 [0.085, 0.114] | 0.102 [0.088, 0.121] | 0.108 [0.090, 0.129] | — |
| S4 · sampled @ 1s | 57 / 60 / 158 | 0.797 [0.722, 0.871] | 0.545 [0.417, 0.716] | 0.658 [0.467, 0.786] | 0.643 [0.536, 0.792] | — |
| S1 · sampled @ 10s | 64 / 199 / 2048 | 0.534 [0.488, 0.581] | 0.103 [0.089, 0.118] | 0.103 [0.088, 0.120] | 0.105 [0.088, 0.126] | 9.469 [9.005, 10.028] |
| S2 · sampled @ 10s | 64 / 193 / 1984 | 0.526 [0.485, 0.570] | 0.097 [0.084, 0.112] | 0.102 [0.087, 0.118] | 0.102 [0.087, 0.121] | — |
| S3 · sampled @ 10s | 64 / 199 / 2048 | 0.529 [0.484, 0.574] | 0.098 [0.085, 0.111] | 0.098 [0.086, 0.117] | 0.102 [0.087, 0.119] | — |
| S4 · sampled @ 10s | 57 / 60 / 158 | 0.797 [0.720, 0.873] | 0.529 [0.417, 0.701] | 0.658 [0.459, 0.783] | 0.649 [0.538, 0.788] | — |
| S1 · sampled @ 60s | 64 / 199 / 2048 | 0.519 [0.477, 0.561] | 0.099 [0.084, 0.113] | 0.100 [0.084, 0.116] | 0.100 [0.084, 0.120] | 9.469 [9.005, 10.028] |
| S2 · sampled @ 60s | 64 / 193 / 1984 | 0.493 [0.454, 0.531] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | — |
| S3 · sampled @ 60s | 64 / 199 / 2048 | 0.498 [0.460, 0.538] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | — |
| S4 · sampled @ 60s | 57 / 60 / 158 | 0.786 [0.704, 0.867] | 0.408 [0.331, 0.686] | 0.653 [0.356, 0.770] | 0.685 [0.548, 0.815] | — |
| S1 · length-aware @ 0.001s | 64 / 199 / 2048 | 0.535 [0.490, 0.579] | 0.101 [0.085, 0.115] | 0.104 [0.088, 0.121] | 0.110 [0.090, 0.130] | 9.478 [9.018, 10.038] |
| S2 · length-aware @ 0.001s | 64 / 193 / 1984 | 0.529 [0.483, 0.575] | 0.101 [0.087, 0.117] | 0.104 [0.088, 0.120] | 0.107 [0.088, 0.126] | — |
| S3 · length-aware @ 0.001s | 64 / 199 / 2048 | 0.534 [0.489, 0.578] | 0.100 [0.085, 0.114] | 0.103 [0.088, 0.122] | 0.109 [0.090, 0.130] | — |
| S4 · length-aware @ 0.001s | 57 / 60 / 158 | 0.797 [0.723, 0.872] | 0.545 [0.420, 0.716] | 0.667 [0.468, 0.783] | 0.643 [0.536, 0.797] | — |
| S1 · length-aware @ 1s | 64 / 199 / 2048 | 0.534 [0.488, 0.579] | 0.099 [0.085, 0.115] | 0.104 [0.088, 0.120] | 0.108 [0.090, 0.129] | 9.478 [9.018, 10.038] |
| S2 · length-aware @ 1s | 64 / 193 / 1984 | 0.528 [0.484, 0.575] | 0.099 [0.086, 0.115] | 0.102 [0.088, 0.119] | 0.106 [0.088, 0.126] | — |
| S3 · length-aware @ 1s | 64 / 199 / 2048 | 0.533 [0.488, 0.577] | 0.097 [0.085, 0.115] | 0.104 [0.087, 0.120] | 0.106 [0.090, 0.128] | — |
| S4 · length-aware @ 1s | 57 / 60 / 158 | 0.797 [0.723, 0.872] | 0.545 [0.420, 0.716] | 0.667 [0.464, 0.783] | 0.643 [0.538, 0.793] | — |
| S1 · length-aware @ 10s | 64 / 199 / 2048 | 0.544 [0.501, 0.588] | 0.105 [0.090, 0.121] | 0.104 [0.089, 0.123] | 0.106 [0.091, 0.131] | 9.478 [9.018, 10.038] |
| S2 · length-aware @ 10s | 64 / 193 / 1984 | 0.527 [0.484, 0.570] | 0.098 [0.084, 0.113] | 0.101 [0.087, 0.117] | 0.101 [0.087, 0.123] | — |
| S3 · length-aware @ 10s | 64 / 199 / 2048 | 0.538 [0.496, 0.581] | 0.099 [0.086, 0.113] | 0.104 [0.087, 0.120] | 0.104 [0.088, 0.122] | — |
| S4 · length-aware @ 10s | 57 / 60 / 158 | 0.795 [0.722, 0.871] | 0.533 [0.404, 0.701] | 0.658 [0.462, 0.782] | 0.643 [0.542, 0.793] | — |
| S1 · length-aware @ 60s | 64 / 199 / 2048 | 0.531 [0.486, 0.576] | 0.099 [0.086, 0.114] | 0.100 [0.085, 0.117] | 0.101 [0.085, 0.121] | 9.478 [9.018, 10.038] |
| S2 · length-aware @ 60s | 64 / 193 / 1984 | 0.501 [0.460, 0.541] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | — |
| S3 · length-aware @ 60s | 64 / 199 / 2048 | 0.512 [0.472, 0.553] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | — |
| S4 · length-aware @ 60s | 57 / 60 / 158 | 0.792 [0.711, 0.870] | 0.408 [0.335, 0.686] | 0.653 [0.366, 0.770] | 0.685 [0.548, 0.815] | — |
| S1 · budgeted @ 0.001s | 64 / 199 / 2048 | 0.979 [0.976, 0.983] | 0.655 [0.597, 0.686] | 0.684 [0.646, 0.736] | 0.769 [0.690, 0.827] | 1.341 [1.329, 1.357] |
| S2 · budgeted @ 0.001s | 64 / 193 / 1984 | 0.982 [0.976, 0.988] | 0.669 [0.580, 0.742] | 0.795 [0.681, 0.861] | 0.866 [0.800, 0.927] | — |
| S3 · budgeted @ 0.001s | 64 / 199 / 2048 | 0.978 [0.974, 0.981] | 0.625 [0.562, 0.667] | 0.681 [0.617, 0.739] | 0.764 [0.686, 0.819] | — |
| S4 · budgeted @ 0.001s | 57 / 60 / 158 | 0.936 [0.900, 0.967] | 0.740 [0.590, 0.882] | 0.842 [0.695, 0.951] | 0.900 [0.786, 0.980] | — |
| S1 · budgeted @ 1s | 64 / 199 / 2048 | 0.979 [0.976, 0.982] | 0.652 [0.602, 0.684] | 0.693 [0.642, 0.736] | 0.764 [0.694, 0.825] | 1.341 [1.329, 1.357] |
| S2 · budgeted @ 1s | 64 / 193 / 1984 | 0.983 [0.977, 0.988] | 0.650 [0.569, 0.730] | 0.770 [0.671, 0.845] | 0.862 [0.799, 0.922] | — |
| S3 · budgeted @ 1s | 64 / 199 / 2048 | 0.977 [0.973, 0.981] | 0.625 [0.552, 0.663] | 0.684 [0.603, 0.733] | 0.750 [0.687, 0.812] | — |
| S4 · budgeted @ 1s | 57 / 60 / 158 | 0.936 [0.900, 0.967] | 0.740 [0.593, 0.881] | 0.842 [0.683, 0.949] | 0.900 [0.784, 0.980] | — |
| S1 · budgeted @ 10s | 64 / 199 / 2048 | 0.961 [0.945, 0.973] | 0.507 [0.380, 0.622] | 0.687 [0.570, 0.731] | 0.727 [0.673, 0.817] | 1.341 [1.329, 1.357] |
| S2 · budgeted @ 10s | 64 / 193 / 1984 | 0.949 [0.928, 0.966] | 0.184 [0.162, 0.742] | 0.719 [0.661, 0.775] | 0.719 [0.670, 0.911] | — |
| S3 · budgeted @ 10s | 64 / 199 / 2048 | 0.948 [0.931, 0.962] | 0.239 [0.210, 0.268] | 0.672 [0.221, 0.706] | 0.672 [0.633, 0.755] | — |
| S4 · budgeted @ 10s | 57 / 60 / 158 | 0.923 [0.881, 0.961] | 0.683 [0.510, 0.869] | 0.817 [0.622, 0.912] | 0.870 [0.745, 0.974] | — |
| S1 · budgeted @ 60s | 64 / 199 / 2048 | 0.713 [0.666, 0.758] | 0.108 [0.092, 0.127] | 0.118 [0.098, 0.139] | 0.188 [0.131, 0.314] | 1.341 [1.329, 1.357] |
| S2 · budgeted @ 60s | 64 / 193 / 1984 | 0.704 [0.667, 0.742] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | — |
| S3 · budgeted @ 60s | 64 / 199 / 2048 | 0.712 [0.675, 0.746] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | 0.097 [0.084, 0.111] | — |
| S4 · budgeted @ 60s | 57 / 60 / 158 | 0.836 [0.777, 0.892] | 0.380 [0.316, 0.713] | 0.642 [0.388, 0.740] | 0.642 [0.542, 0.740] | — |
| S1 · random 01 · lognormal, 300s scale, 120s step, 2048 chars, rate 0.1, 4 gaps, 10s clock, length-aware | 64 / 23 / 256 | NA | NA | NA | NA | NA |
| S2 · random 01 · lognormal, 300s scale, 120s step, 2048 chars, rate 0.1, 4 gaps, 10s clock, length-aware | 64 / 18 / 192 | NA | NA | NA | NA | — |
| S3 · random 01 · lognormal, 300s scale, 120s step, 2048 chars, rate 0.1, 4 gaps, 10s clock, length-aware | 64 / 23 / 256 | NA | NA | NA | NA | — |
| S4 · random 01 · lognormal, 300s scale, 120s step, 2048 chars, rate 0.1, 4 gaps, 10s clock, length-aware | 7 / 0 / 7 | NA | NA | NA | NA | — |
| S1 · random 02 · bimodal, 0.1s scale, 0.05s step, 128 chars, rate 0, 256 gaps, 0.001s clock, sampled | 64 / 0 / 16384 | NA | NA | NA | NA | NA |
| S2 · random 02 · bimodal, 0.1s scale, 0.05s step, 128 chars, rate 0, 256 gaps, 0.001s clock, sampled | 64 / 0 / 16320 | NA | NA | NA | NA | — |
| S3 · random 02 · bimodal, 0.1s scale, 0.05s step, 128 chars, rate 0, 256 gaps, 0.001s clock, sampled | 64 / 0 / 16384 | NA | NA | NA | NA | — |
| S4 · random 02 · bimodal, 0.1s scale, 0.05s step, 128 chars, rate 0, 256 gaps, 0.001s clock, sampled | 64 / 0 / 1586 | NA | NA | NA | NA | — |
| S1 · random 03 · lognormal, 300s scale, 120s step, 128 chars, rate 0.5, 256 gaps, 0.001s clock, length-aware | 64 / 8245 / 16384 | 0.493 [0.478, 0.506] | 0.500 [0.493, 0.507] | 0.501 [0.491, 0.509] | 0.499 [0.488, 0.510] | 3.836 [3.600, 4.101] |
| S2 · random 03 · lognormal, 300s scale, 120s step, 128 chars, rate 0.5, 256 gaps, 0.001s clock, length-aware | 64 / 8215 / 16320 | 0.492 [0.477, 0.505] | 0.500 [0.492, 0.507] | 0.500 [0.491, 0.510] | 0.499 [0.488, 0.510] | — |
| S3 · random 03 · lognormal, 300s scale, 120s step, 128 chars, rate 0.5, 256 gaps, 0.001s clock, length-aware | 64 / 8245 / 16384 | 0.493 [0.478, 0.506] | 0.500 [0.493, 0.507] | 0.501 [0.491, 0.509] | 0.499 [0.488, 0.510] | — |
| S4 · random 03 · lognormal, 300s scale, 120s step, 128 chars, rate 0.5, 256 gaps, 0.001s clock, length-aware | 64 / 1398 / 1540 | 0.904 [0.886, 0.921] | 0.964 [0.954, 0.972] | 0.986 [0.978, 0.991] | 0.998 [0.993, 1.000] | — |
| S1 · random 04 · lognormal, 0.1s scale, 120s step, 2048 chars, rate 0, 32 gaps, 10s clock, none | 64 / 0 / 2048 | NA | NA | NA | NA | NA |
| S2 · random 04 · lognormal, 0.1s scale, 120s step, 2048 chars, rate 0, 32 gaps, 10s clock, none | 64 / 0 / 1984 | NA | NA | NA | NA | — |
| S3 · random 04 · lognormal, 0.1s scale, 120s step, 2048 chars, rate 0, 32 gaps, 10s clock, none | 64 / 0 / 2048 | NA | NA | NA | NA | — |
| S4 · random 04 · lognormal, 0.1s scale, 120s step, 2048 chars, rate 0, 32 gaps, 10s clock, none | 54 / 0 / 135 | NA | NA | NA | NA | — |
| S1 · random 05 · lognormal, 20s scale, 10s step, 128 chars, rate 0, 4 gaps, 10s clock, length-aware | 64 / 0 / 256 | NA | NA | NA | NA | NA |
| S2 · random 05 · lognormal, 20s scale, 10s step, 128 chars, rate 0, 4 gaps, 10s clock, length-aware | 64 / 0 / 192 | NA | NA | NA | NA | — |
| S3 · random 05 · lognormal, 20s scale, 10s step, 128 chars, rate 0, 4 gaps, 10s clock, length-aware | 64 / 0 / 256 | NA | NA | NA | NA | — |
| S4 · random 05 · lognormal, 20s scale, 10s step, 128 chars, rate 0, 4 gaps, 10s clock, length-aware | 3 / 0 / 3 | NA | NA | NA | NA | — |
| S1 · random 06 · lognormal, 2s scale, 120s step, 32768 chars, rate 0.95, 32 gaps, 1s clock, uniform | 64 / 1938 / 2048 | 0.254 [0.206, 0.303] | 0.941 [0.930, 0.951] | 0.935 [0.923, 0.946] | 0.921 [0.907, 0.934] | 1.403 [1.276, 1.556] |
| S2 · random 06 · lognormal, 2s scale, 120s step, 32768 chars, rate 0.95, 32 gaps, 1s clock, uniform | 64 / 1876 / 1984 | 0.285 [0.242, 0.330] | 0.940 [0.929, 0.951] | 0.934 [0.922, 0.946] | 0.922 [0.908, 0.934] | — |
| S3 · random 06 · lognormal, 2s scale, 120s step, 32768 chars, rate 0.95, 32 gaps, 1s clock, uniform | 64 / 1938 / 2048 | 0.283 [0.240, 0.328] | 0.941 [0.931, 0.951] | 0.935 [0.923, 0.946] | 0.922 [0.909, 0.935] | — |
| S4 · random 06 · lognormal, 2s scale, 120s step, 32768 chars, rate 0.95, 32 gaps, 1s clock, uniform | 54 / 148 / 148 | NA | NA | NA | NA | — |
| S1 · random 07 · bimodal, 300s scale, 1s step, 8 chars, rate 0.95, 32 gaps, 10s clock, none | 64 / 1949 / 2048 | 0.999 [0.998, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] |
| S2 · random 07 · bimodal, 300s scale, 1s step, 8 chars, rate 0.95, 32 gaps, 10s clock, none | 64 / 1886 / 1984 | 0.998 [0.997, 1.000] | 0.999 [0.998, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | — |
| S3 · random 07 · bimodal, 300s scale, 1s step, 8 chars, rate 0.95, 32 gaps, 10s clock, none | 64 / 1949 / 2048 | 0.999 [0.999, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | — |
| S4 · random 07 · bimodal, 300s scale, 1s step, 8 chars, rate 0.95, 32 gaps, 10s clock, none | 57 / 158 / 159 | NA | NA | NA | NA | — |
| S1 · random 08 · lognormal, 20s scale, 10s step, 2048 chars, rate 0.95, 4 gaps, 0.001s clock, sampled | 64 / 243 / 256 | 0.464 [0.293, 0.613] | 0.948 [0.909, 0.978] | 0.951 [0.913, 0.980] | 0.948 [0.904, 0.980] | 1.388 [1.129, 1.927] |
| S2 · random 08 · lognormal, 20s scale, 10s step, 2048 chars, rate 0.95, 4 gaps, 0.001s clock, sampled | 64 / 185 / 192 | NA | NA | NA | NA | — |
| S3 · random 08 · lognormal, 20s scale, 10s step, 2048 chars, rate 0.95, 4 gaps, 0.001s clock, sampled | 64 / 243 / 256 | 0.454 [0.286, 0.593] | 0.948 [0.906, 0.978] | 0.947 [0.912, 0.976] | 0.942 [0.904, 0.974] | — |
| S4 · random 08 · lognormal, 20s scale, 10s step, 2048 chars, rate 0.95, 4 gaps, 0.001s clock, sampled | 2 / 2 / 2 | NA | NA | NA | NA | — |
| S1 · random 09 · bimodal, 0.1s scale, 120s step, 32768 chars, rate 0.1, 4 gaps, 10s clock, sampled | 64 / 24 / 256 | NA | NA | NA | NA | NA |
| S2 · random 09 · bimodal, 0.1s scale, 120s step, 32768 chars, rate 0.1, 4 gaps, 10s clock, sampled | 64 / 17 / 192 | NA | NA | NA | NA | — |
| S3 · random 09 · bimodal, 0.1s scale, 120s step, 32768 chars, rate 0.1, 4 gaps, 10s clock, sampled | 64 / 24 / 256 | NA | NA | NA | NA | — |
| S4 · random 09 · bimodal, 0.1s scale, 120s step, 32768 chars, rate 0.1, 4 gaps, 10s clock, sampled | 4 / 1 / 4 | NA | NA | NA | NA | — |
| S1 · random 10 · bimodal, 2s scale, 10s step, 128 chars, rate 0.5, 256 gaps, 60s clock, length-aware | 64 / 8149 / 16384 | 0.493 [0.485, 0.502] | 0.497 [0.490, 0.504] | 0.497 [0.490, 0.504] | 0.495 [0.487, 0.503] | 1.897 [1.803, 2.000] |
| S2 · random 10 · bimodal, 2s scale, 10s step, 128 chars, rate 0.5, 256 gaps, 60s clock, length-aware | 64 / 8118 / 16320 | 0.491 [0.483, 0.499] | 0.497 [0.491, 0.504] | 0.497 [0.491, 0.504] | 0.497 [0.491, 0.504] | — |
| S3 · random 10 · bimodal, 2s scale, 10s step, 128 chars, rate 0.5, 256 gaps, 60s clock, length-aware | 64 / 8149 / 16384 | 0.493 [0.486, 0.502] | 0.497 [0.491, 0.504] | 0.497 [0.491, 0.504] | 0.497 [0.491, 0.504] | — |
| S4 · random 10 · bimodal, 2s scale, 10s step, 128 chars, rate 0.5, 256 gaps, 60s clock, length-aware | 64 / 1435 / 1587 | 0.888 [0.866, 0.910] | 0.929 [0.915, 0.942] | 0.989 [0.917, 0.994] | 0.995 [0.989, 0.999] | — |
| S1 · random 11 · lognormal, 20s scale, 120s step, 32768 chars, rate 0, 32 gaps, 10s clock, uniform | 64 / 0 / 2048 | NA | NA | NA | NA | NA |
| S2 · random 11 · lognormal, 20s scale, 120s step, 32768 chars, rate 0, 32 gaps, 10s clock, uniform | 64 / 0 / 1984 | NA | NA | NA | NA | — |
| S3 · random 11 · lognormal, 20s scale, 120s step, 32768 chars, rate 0, 32 gaps, 10s clock, uniform | 64 / 0 / 2048 | NA | NA | NA | NA | — |
| S4 · random 11 · lognormal, 20s scale, 120s step, 32768 chars, rate 0, 32 gaps, 10s clock, uniform | 55 / 0 / 131 | NA | NA | NA | NA | — |
| S1 · random 12 · bimodal, 3600s scale, 10s step, 32768 chars, rate 0.95, 32 gaps, 0.001s clock, uniform | 64 / 1964 / 2048 | 0.326 [0.291, 0.361] | 0.955 [0.946, 0.964] | 0.949 [0.940, 0.959] | 0.933 [0.921, 0.947] | 58.981 [48.687, 73.661] |
| S2 · random 12 · bimodal, 3600s scale, 10s step, 32768 chars, rate 0.95, 32 gaps, 0.001s clock, uniform | 64 / 1905 / 1984 | 0.322 [0.289, 0.356] | 0.956 [0.948, 0.964] | 0.951 [0.941, 0.960] | 0.935 [0.923, 0.947] | — |
| S3 · random 12 · bimodal, 3600s scale, 10s step, 32768 chars, rate 0.95, 32 gaps, 0.001s clock, uniform | 64 / 1964 / 2048 | 0.326 [0.291, 0.362] | 0.955 [0.946, 0.964] | 0.949 [0.940, 0.959] | 0.933 [0.921, 0.947] | — |
| S4 · random 12 · bimodal, 3600s scale, 10s step, 32768 chars, rate 0.95, 32 gaps, 0.001s clock, uniform | 56 / 148 / 148 | NA | NA | NA | NA | — |
| S1 · random 13 · weibull, 20s scale, 120s step, 8 chars, rate 0.95, 32 gaps, 60s clock, length-aware | 64 / 1949 / 2048 | 0.386 [0.323, 0.449] | 0.949 [0.940, 0.957] | 0.945 [0.936, 0.955] | 0.942 [0.929, 0.955] | 1.460 [1.299, 1.664] |
| S2 · random 13 · weibull, 20s scale, 120s step, 8 chars, rate 0.95, 32 gaps, 60s clock, length-aware | 64 / 1891 / 1984 | 0.379 [0.320, 0.437] | 0.953 [0.945, 0.961] | 0.945 [0.937, 0.959] | 0.945 [0.935, 0.954] | — |
| S3 · random 13 · weibull, 20s scale, 120s step, 8 chars, rate 0.95, 32 gaps, 60s clock, length-aware | 64 / 1949 / 2048 | 0.396 [0.335, 0.455] | 0.951 [0.943, 0.959] | 0.945 [0.938, 0.958] | 0.945 [0.935, 0.955] | — |
| S4 · random 13 · weibull, 20s scale, 120s step, 8 chars, rate 0.95, 32 gaps, 60s clock, length-aware | 50 / 133 / 134 | NA | NA | NA | NA | — |
| S1 · random 14 · weibull, 300s scale, 120s step, 128 chars, rate 0.1, 256 gaps, 10s clock, length-aware | 64 / 1577 / 16384 | 0.466 [0.449, 0.482] | 0.090 [0.086, 0.095] | 0.087 [0.083, 0.092] | 0.087 [0.082, 0.094] | 4.084 [3.828, 4.380] |
| S2 · random 14 · weibull, 300s scale, 120s step, 128 chars, rate 0.1, 256 gaps, 10s clock, length-aware | 64 / 1572 / 16320 | 0.465 [0.449, 0.482] | 0.090 [0.087, 0.095] | 0.088 [0.084, 0.092] | 0.087 [0.082, 0.093] | — |
| S3 · random 14 · weibull, 300s scale, 120s step, 128 chars, rate 0.1, 256 gaps, 10s clock, length-aware | 64 / 1577 / 16384 | 0.466 [0.450, 0.482] | 0.091 [0.087, 0.095] | 0.087 [0.083, 0.092] | 0.087 [0.082, 0.093] | — |
| S4 · random 14 · weibull, 300s scale, 120s step, 128 chars, rate 0.1, 256 gaps, 10s clock, length-aware | 64 / 790 / 1585 | 0.788 [0.765, 0.812] | 0.609 [0.577, 0.645] | 0.689 [0.650, 0.721] | 0.754 [0.708, 0.799] | — |
| S1 · random 15 · lognormal, 2s scale, 120s step, 32768 chars, rate 0, 256 gaps, 1s clock, budgeted | 64 / 0 / 16384 | NA | NA | NA | NA | NA |
| S2 · random 15 · lognormal, 2s scale, 120s step, 32768 chars, rate 0, 256 gaps, 1s clock, budgeted | 64 / 0 / 16320 | NA | NA | NA | NA | — |
| S3 · random 15 · lognormal, 2s scale, 120s step, 32768 chars, rate 0, 256 gaps, 1s clock, budgeted | 64 / 0 / 16384 | NA | NA | NA | NA | — |
| S4 · random 15 · lognormal, 2s scale, 120s step, 32768 chars, rate 0, 256 gaps, 1s clock, budgeted | 64 / 0 / 1611 | NA | NA | NA | NA | — |
| S1 · random 16 · bimodal, 2s scale, 10s step, 32768 chars, rate 0.95, 4 gaps, 0.001s clock, sampled | 64 / 244 / 256 | 0.272 [0.170, 0.387] | 0.948 [0.918, 0.974] | 0.942 [0.909, 0.971] | 0.930 [0.888, 0.968] | 1.327 [1.095, 1.918] |
| S2 · random 16 · bimodal, 2s scale, 10s step, 32768 chars, rate 0.95, 4 gaps, 0.001s clock, sampled | 64 / 182 / 192 | 0.331 [0.213, 0.455] | 0.943 [0.903, 0.977] | 0.936 [0.892, 0.974] | 0.924 [0.869, 0.974] | — |
| S3 · random 16 · bimodal, 2s scale, 10s step, 32768 chars, rate 0.95, 4 gaps, 0.001s clock, sampled | 64 / 244 / 256 | 0.320 [0.226, 0.424] | 0.948 [0.918, 0.974] | 0.942 [0.909, 0.971] | 0.930 [0.888, 0.968] | — |
| S4 · random 16 · bimodal, 2s scale, 10s step, 32768 chars, rate 0.95, 4 gaps, 0.001s clock, sampled | 1 / 2 / 2 | NA | NA | NA | NA | — |
| S1 · random 17 · bimodal, 20s scale, 0.05s step, 128 chars, rate 0, 32 gaps, 1s clock, sampled | 64 / 0 / 2048 | NA | NA | NA | NA | NA |
| S2 · random 17 · bimodal, 20s scale, 0.05s step, 128 chars, rate 0, 32 gaps, 1s clock, sampled | 64 / 0 / 1984 | NA | NA | NA | NA | — |
| S3 · random 17 · bimodal, 20s scale, 0.05s step, 128 chars, rate 0, 32 gaps, 1s clock, sampled | 64 / 0 / 2048 | NA | NA | NA | NA | — |
| S4 · random 17 · bimodal, 20s scale, 0.05s step, 128 chars, rate 0, 32 gaps, 1s clock, sampled | 57 / 0 / 161 | NA | NA | NA | NA | — |
| S1 · random 18 · weibull, 300s scale, 10s step, 2048 chars, rate 0.5, 4 gaps, 60s clock, uniform | 64 / 134 / 256 | 0.235 [0.173, 0.294] | 0.513 [0.451, 0.577] | 0.484 [0.425, 0.550] | 0.418 [0.361, 0.484] | 23.351 [19.970, 27.372] |
| S2 · random 18 · weibull, 300s scale, 10s step, 2048 chars, rate 0.5, 4 gaps, 60s clock, uniform | 64 / 102 / 192 | 0.226 [0.154, 0.297] | 0.522 [0.457, 0.591] | 0.491 [0.439, 0.579] | 0.491 [0.383, 0.556] | — |
| S3 · random 18 · weibull, 300s scale, 10s step, 2048 chars, rate 0.5, 4 gaps, 60s clock, uniform | 64 / 134 / 256 | 0.232 [0.172, 0.291] | 0.523 [0.461, 0.589] | 0.523 [0.443, 0.574] | 0.482 [0.379, 0.542] | — |
| S4 · random 18 · weibull, 300s scale, 10s step, 2048 chars, rate 0.5, 4 gaps, 60s clock, uniform | 9 / 9 / 10 | NA | NA | NA | NA | — |
| S1 · random 19 · bimodal, 0.1s scale, 1s step, 32768 chars, rate 0.5, 4 gaps, 1s clock, uniform | 64 / 143 / 256 | 0.177 [0.116, 0.235] | 0.540 [0.485, 0.602] | 0.523 [0.464, 0.586] | 0.455 [0.401, 0.522] | 1.884 [1.649, 2.163] |
| S2 · random 19 · bimodal, 0.1s scale, 1s step, 32768 chars, rate 0.5, 4 gaps, 1s clock, uniform | 64 / 104 / 192 | 0.229 [0.154, 0.306] | 0.528 [0.457, 0.601] | 0.506 [0.437, 0.578] | 0.441 [0.378, 0.518] | — |
| S3 · random 19 · bimodal, 0.1s scale, 1s step, 32768 chars, rate 0.5, 4 gaps, 1s clock, uniform | 64 / 143 / 256 | 0.211 [0.148, 0.274] | 0.539 [0.486, 0.602] | 0.523 [0.465, 0.586] | 0.458 [0.403, 0.522] | — |
| S4 · random 19 · bimodal, 0.1s scale, 1s step, 32768 chars, rate 0.5, 4 gaps, 1s clock, uniform | 3 / 3 / 3 | NA | NA | NA | NA | — |
| S1 · random 20 · weibull, 2s scale, 0.05s step, 2048 chars, rate 0.01, 32 gaps, 1s clock, none | 64 / 26 / 2048 | NA | NA | NA | NA | NA |
| S2 · random 20 · weibull, 2s scale, 0.05s step, 2048 chars, rate 0.01, 32 gaps, 1s clock, none | 64 / 25 / 1984 | NA | NA | NA | NA | — |
| S3 · random 20 · weibull, 2s scale, 0.05s step, 2048 chars, rate 0.01, 32 gaps, 1s clock, none | 64 / 26 / 2048 | NA | NA | NA | NA | — |
| S4 · random 20 · weibull, 2s scale, 0.05s step, 2048 chars, rate 0.01, 32 gaps, 1s clock, none | 53 / 8 / 132 | NA | NA | NA | NA | — |
| S1 · random 21 · weibull, 300s scale, 1s step, 128 chars, rate 0.95, 256 gaps, 60s clock, length-aware | 64 / 15529 / 16384 | 0.472 [0.449, 0.493] | 0.948 [0.944, 0.951] | 0.946 [0.943, 0.949] | 0.944 [0.940, 0.949] | 150.024 [134.395, 168.531] |
| S2 · random 21 · weibull, 300s scale, 1s step, 128 chars, rate 0.95, 256 gaps, 60s clock, length-aware | 64 / 15471 / 16320 | 0.471 [0.449, 0.492] | 0.948 [0.945, 0.951] | 0.946 [0.943, 0.950] | 0.945 [0.941, 0.949] | — |
| S3 · random 21 · weibull, 300s scale, 1s step, 128 chars, rate 0.95, 256 gaps, 60s clock, length-aware | 64 / 15529 / 16384 | 0.470 [0.448, 0.490] | 0.948 [0.945, 0.951] | 0.946 [0.943, 0.949] | 0.944 [0.940, 0.949] | — |
| S4 · random 21 · weibull, 300s scale, 1s step, 128 chars, rate 0.95, 256 gaps, 60s clock, length-aware | 64 / 1507 / 1510 | NA | NA | NA | NA | — |
| S1 · random 22 · weibull, 0.1s scale, 1s step, 32768 chars, rate 0.5, 256 gaps, 10s clock, none | 64 / 8125 / 16384 | 0.497 [0.489, 0.506] | 0.495 [0.487, 0.502] | 0.495 [0.487, 0.503] | 0.495 [0.485, 0.505] | 1.000 [1.000, 1.000] |
| S2 · random 22 · weibull, 0.1s scale, 1s step, 32768 chars, rate 0.5, 256 gaps, 10s clock, none | 64 / 8096 / 16320 | 0.497 [0.489, 0.505] | 0.495 [0.488, 0.503] | 0.496 [0.488, 0.504] | 0.494 [0.484, 0.504] | — |
| S3 · random 22 · weibull, 0.1s scale, 1s step, 32768 chars, rate 0.5, 256 gaps, 10s clock, none | 64 / 8125 / 16384 | 0.497 [0.489, 0.506] | 0.495 [0.487, 0.503] | 0.496 [0.488, 0.504] | 0.494 [0.484, 0.504] | — |
| S4 · random 22 · weibull, 0.1s scale, 1s step, 32768 chars, rate 0.5, 256 gaps, 10s clock, none | 64 / 1442 / 1591 | 0.902 [0.881, 0.921] | 0.959 [0.950, 0.970] | 0.985 [0.977, 0.992] | 0.994 [0.990, 0.999] | — |
| S1 · random 23 · lognormal, 300s scale, 10s step, 8 chars, rate 0.5, 32 gaps, 60s clock, budgeted | 64 / 1045 / 2048 | 0.997 [0.996, 0.999] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.163 [1.150, 1.178] |
| S2 · random 23 · lognormal, 300s scale, 10s step, 8 chars, rate 0.5, 32 gaps, 60s clock, budgeted | 64 / 1008 / 1984 | 0.998 [0.997, 0.999] | 0.999 [0.997, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | — |
| S3 · random 23 · lognormal, 300s scale, 10s step, 8 chars, rate 0.5, 32 gaps, 60s clock, budgeted | 64 / 1045 / 2048 | 0.998 [0.997, 0.999] | 0.999 [0.997, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | — |
| S4 · random 23 · lognormal, 300s scale, 10s step, 8 chars, rate 0.5, 32 gaps, 60s clock, budgeted | 56 / 123 / 137 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | — |
| S1 · random 24 · lognormal, 0.1s scale, 10s step, 128 chars, rate 0.1, 4 gaps, 60s clock, uniform | 64 / 30 / 256 | NA | NA | NA | NA | NA |
| S2 · random 24 · lognormal, 0.1s scale, 10s step, 128 chars, rate 0.1, 4 gaps, 60s clock, uniform | 64 / 21 / 192 | NA | NA | NA | NA | — |
| S3 · random 24 · lognormal, 0.1s scale, 10s step, 128 chars, rate 0.1, 4 gaps, 60s clock, uniform | 64 / 30 / 256 | NA | NA | NA | NA | — |
| S4 · random 24 · lognormal, 0.1s scale, 10s step, 128 chars, rate 0.1, 4 gaps, 60s clock, uniform | 1 / 1 / 2 | NA | NA | NA | NA | — |

</details>

<!-- End dev comparison -->
<!-- dev-section-bytes 0000077422 -->
