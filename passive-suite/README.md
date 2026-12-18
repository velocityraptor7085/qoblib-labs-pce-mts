# Passive bidirectional MTS: full-suite confirmation

**18 December 2026 · CPU only · all 99 QOBLIB LABS lengths · ten fresh trials per length**

The frozen policy matched **66 references** (57 certified optima and nine other best-known values) at least once in ten trials, with **577 hits in 990 trials**. It did not improve a published reference. Its strongest result is on large even lengths: at matched elapsed time it reduced median energy relative to direct search on **all 17** lengths from 68 through 100. This is a classical result. No quantum hardware, previous solutions or reference-based stopping were used.

## What changed

For odd lengths and even lengths up to 40, run direct 25,000-generation memetic tabu search (MTS). For every even length from 42 onward, search adjacent odd lengths with eight independent 3,000-generation searches, then polish at the even target for 1,000 generations. Instead of only editing each search's final best odd string, keep the best even endpoint edit encountered throughout each search. This does not change how the donor search chooses its moves. See [algorithm and attribution](METHOD.md) and the [pre-run protocol](PROTOCOL.md). The passive checks build on [Dimitrov's adjacent-length idea](https://arxiv.org/abs/2206.12070); no priority claim is made.

## Matching the search budgets

| Fixed policy | Reference lengths / 99 | Trial hits / 990 | Mean reference / best | Mean wall s/trial | Mean s to own best |
|---|---:|---:|---:|---:|---:|
| Direct MTS | 62 | 551 | 94.95% | 0.727 | 0.279 |
| Transfer only the final odd winner | 62 | 561 | 96.44% | 0.674 | 0.247 |
| **Passive transfer** | **66** | **577** | **96.89%** | **0.692** | **0.229** |

These are fresh, paired measurements. Only 30 lengths differ. The other 69 share the exact same direct observations, so the experiment contains **1,590 distinct searches**: 990 for the entry, plus 300 direct and 300 final-only controls. The controls are not additional submission trials. The arithmetic mean of reference/best weights each length equally; it is not the probability of success. The mean time is per trial, not the time required to obtain a best-of-ten result. Time to own best is the time the eventual lowest objective was first recorded, not the time to reach a common reference.

Across the **30 changed lengths**, direct and final-only each matched 6 references; passive matched 10. It added N=44, 48, 52 and 58 relative to final-only. The mean full trial cost on these lengths was 1.119 s, compared with 1.060 s for final-only and 1.235 s for direct. Only 1/300 passive trials improved further during final polishing. A shorter polish is a future test, not part of this submission.

### Matched elapsed time

For each trial pair, take the two best available target energies at the earlier completion time. Compare medians of the ten paired-cutoff observations at each length. Mean reduction averages `100 × (control median − passive median) / control median` over the lengths. All pairs had an incumbent by the cutoff. Budgets are truncated analytically from recorded traces, not by rerunning with an exact timer.

| Even lengths | Control | Length wins / ties / losses | Trial wins / ties / losses | Mean reduction in median energy |
|---|---|---:|---:|---:|
| 68–100 (primary) | Direct | 17 / 0 / 0 | 167 / 3 / 0 | **14.57%** |
| 68–100 | Final-only | 8 / 9 / 0 | 47 / 122 / 1 | 1.43% |
| 42–66 | Direct | 8 / 3 / 2 | 78 / 31 / 21 | 4.19% |
| 42–66 | Final-only | 7 / 6 / 0 | 54 / 76 / 0 | 4.23% |

The large gain over direct search reflects the entire donor strategy. The smaller gain over final-only isolates the contribution of monitoring intermediate states. Final-only and passive produced the same odd-energy winners in all 2,400 paired donor searches. There were no matched-time median losses to final-only, but one individual loss. This is not a guarantee of dominance.

### Selected best energies

| N | Reference | Direct | Final-only | Passive | Passive hits | Quicopt |
|---:|---:|---:|---:|---:|---:|---:|
| 48 | 140 | 140 | 148 | 140 | 4/10 | 140 |
| 54 | 175 | 183 | 207 | 199 | 0/10 | 175 |
| 58 | 197 | 221 | 213 | 197 | 1/10 | 197 |
| 66 | 257 | 289 | 257 | 257 | 10/10 | 257 |
| 67 | 241 | 241 | 241 | 241 | 10/10 | 273 |
| 70 | 295 | 327 | 295 | 295 | 9/10 | 295 |
| 90 | 453 | 605 | 517 | 517 | 0/10 | 565 |
| 98 | 545 | 697 | 641 | 625 | 0/10 | 601 |
| 99 | 577 | 577 | 577 | 577 | 1/10 | 725 |
| 100 | 578 | 766 | 578 | 578 | 3/10 | 666 |

At N=100, passive trials 0, 4 and 7 hit 578. All three seeds reproduced the exact sequences on rerun. The median of ten was 684. Final-only also found 578; the result does not require passive monitoring. The CPU runs did not prove optimality. Above N=66 the pinned references are best known, not proven unrestricted optima.

## Comparison with existing measurements

The [earlier classical entry](../runtime-data/per-length.csv) used five trials, different seeds and four workers. It matched 61/99 with mean quality 94.69%. Restricting this new policy to its first five trial indices gives **65/99 and 96.57%**, versus the fresh direct control's **61/99 and 94.62%**. The second five added only N=99 to passive coverage. The ten-trial paired controls, not the prior historical results, support the method comparison.

Against [Quicopt](https://github.com/ZIB-AOPT/QOBLIB/tree/55384509a610f040bea517a6c16079ce5c4edf0d/02-labs/submissions/20260815_Quicopt_Bode), passive had lower/equal/higher best energy on **21/60/18** lengths. Quicopt matched more references (69 versus 66), including every certified optimum. Passive's mean quality was higher (96.89% versus 95.91%) because its relative gaps on the 34 largest lengths were smaller on average (93.63% versus 88.11%). Quicopt used 5–100 runs, a different server, parallelism and a different timing policy. These are not comparable compute budgets. The [QOBLIB site data](https://zib-aopt.github.io/QOBLIB/data/problems/02/instance_submissions.json) used here were built on 10 November 2026. The pinned reference table is [here](https://github.com/ZIB-AOPT/QOBLIB/blob/55384509a610f040bea517a6c16079ce5c4edf0d/02-labs/solutions/README.md). Data derived from ZIB-AOPT/QOBLIB under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

**Timing interpretation.** Passive had a shorter reported total time on 75 lengths, and both a shorter time and no worse best energy on 57. This is not a speedup factor. The [time-to-target table](results/targets.csv) reconstructs the first timestamp by which at least half the runs reached a given energy threshold; it uses the fifth arrival for ten runs. No interpolation is used. The 25% threshold is `floor(1.25 × reference)`. On N=67–100, passive reached this threshold in at least half the trials on all 34 lengths, Quicopt on 21. For those 21 shared lengths the median recorded crossing times were 0.036 s and 491.5 s respectively. Quicopt charges preprocessing to each cold run and may already have reached the threshold before its first logged point. Full-suite histories are available for only 51 Quicopt lengths. Do not infer a controlled runtime advantage from this timing difference. The endpoint experiment was chosen after prior LABS studies; the seeds but not the benchmark family are new.

## Files and reproduction

- [Per-length table](results/lengths.csv) · [matched-time contrasts](results/paired.csv) · [trial scores and sequences](results/trials.csv) · [target times](results/targets.csv). In `trials.csv`, **only `entry=True`** rows are submitted. `passive_*` in the per-length table denotes the complete policy, including unchanged direct cases.
- All raw trajectories, donor strings and hashes are under `artifacts/passive-suite/` in the workspace and reproduction ZIP. Trial files are indexed 0–9. The internal `run` field is 20–29 to separate the seed range from the earlier exploratory trials.
- [Sweep](sweep.py) · [analysis](analyze.py) · [entry builder](package.py). Analysis checks direct and XOR energies, traces, donor identities and boundary costs. Packaging separately runs the official strict checker and individual Rust energy checks on all 990 submitted files. The reference is used only for scoring.

Start in the workspace root or a fresh extraction of the reproduction ZIP. No credentials or simulator runs are needed. Use Python compatible with `requirements.txt`, C++17 and a trusted checkout of `ZIB-AOPT/QOBLIB` at `55384509a610f040bea517a6c16079ce5c4edf0d`. Set `QOBLIB` to that checkout. Review the checker sources before compiling. Exact streams can depend on the C++ standard library and measured times will vary.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
make build/mts.so
c++ -std=c++17 -O3 -fPIC -shared transfer-aware/target.cpp -o build/target.so
c++ -std=c++17 -O3 -DTEST_TARGET transfer-aware/target.cpp -o build/test-target
build/test-target
rustc --edition 2021 -O "$QOBLIB/02-labs/check/src/bin/check_labs.rs" -o build/check_labs
# Check archived data without repeating the searches:
python3 -I passive-suite/analyze.py --binary build/check_labs --out replay-analysis
# Optional independent rerun of the CPU campaign:
.venv/bin/python -I passive-suite/sweep.py --out artifacts/new-sweep
python3 -I passive-suite/analyze.py --input artifacts/new-sweep --binary build/check_labs --out replay-new
```

To generate a **local review copy** of the fourth entry, use `.venv/bin/python -I passive-suite/package.py --checker "$QOBLIB/misc/ci/check_submission.py" --binary build/check_labs --out submission-kit-passive-review --identity identity.json`. The private metadata file is intentionally not included. It requires `author`, `affiliation`, `slug`, `reference`, `ai_tool_model` and `human_reviewed: false`. The review CSV points to the self-contained method README. Before a final export, supply a stable public reference to this new implementation, confirm the AI disclosure, and obtain named human review. Do not reuse the original three-method release as if it contained the fourth solver. QOBLIB requires the author to open the PR.
