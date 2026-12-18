# Do quantum starting guesses help find low-autocorrelation binary sequences?

**Research brief · QOBLIB lengths 2–100 · 18 December 2026**
Experiments: 16–17 December 2026. The first notebook studied candidate methods; the final comparison used a separate five-trial protocol.

A small quantum processor suggested starting points. A conventional computer then searched for better answers. **With the same limit on classical search, IBM-seeded and random-start searches each reached the reference energy in 245 of 495 trials.** The IBM hits covered more lengths (58 versus 53), but took more time. No new record, higher overall hit rate or speedup was demonstrated.

The interesting result is the distinction between **finding a target once**, **finding it reliably** and **how much work it takes**. At length 83 the IBM hybrid found the target once and beat the best random-start result, yet a typical IBM trial was worse. Here is how the experiment came to ask all three questions.

## 1. What makes a sequence good?

Imagine sending a short pattern of positive and negative pulses. To find where it begins in a recording, slide a copy along the recording and count matches minus mismatches. An exact alignment scores highly. A strong response at a *wrong* alignment, even a large negative one, can be misleading. We want a sharp peak at the right alignment and small responses everywhere else.

**Low-autocorrelation binary sequences (LABS)** are strings of `+1` and `−1` designed for that purpose. *Auto* means comparing the pattern with itself. For each nonzero shift (lag) `k`, compare only the overlap; nothing wraps around. Equal signs multiply to `+1`, unequal signs to `−1`. Add these products to get the correlation `Cₖ`. Square each correlation so large responses of either sign cost more, then add the squares. This score is called **energy**; lower is better.

For `+ + + −`, the calculation is small enough to do by hand:

| Shift | Products of overlapping pairs | Correlation | Squared cost |
| ----: | ----------------------------- | ----------: | -----------: |
|     1 | `+1, +1, −1`               |           1 |            1 |
|     2 | `+1, −1`                   |           0 |            0 |
|     3 | `−1`                       |         −1 |            1 |

Energy is **2**, compared with `3² + 2² + 1² = 14` for `+ + + +`. In fact 2 is optimal: an odd number of `±1` terms cannot sum to zero. Shifts 1 and 3 each have to cost at least 1. The same reasoning gives a general lower bound of `floor(N/2)` for length `N`, though longer sequences rarely attain it.

In symbols, for signs $s_1,\ldots,s_N$,

$$
C_k=\sum_{i=1}^{N-k}s_i s_{i+k},\qquad E=\sum_{k=1}^{N-1} C_k^2.
$$

Some papers instead maximize the **merit factor** $N^2/(2E)$. At a fixed length this ranks answers exactly the same way. The hard part is not checking one answer but choosing among $2^N$ possibilities, about $1.27\times10^{30}$ at length 100. Flipping one sign changes several shifts at once: improving one may spoil another.

## 2. What was already known?

- **Exact search** rules out whole groups of strings when none can beat the best so far. It can prove optimality, but the work still grows exponentially. [Packebusch and Mertens](https://arxiv.org/abs/1512.02475) solved unrestricted lengths through 66 and a restricted *skew-symmetric* family through 119. The [pinned QOBLIB reference table](https://github.com/ZIB-AOPT/QOBLIB/blob/55384509a610f040bea517a6c16079ce5c4edf0d/02-labs/solutions/README.md) marks 2–66 **optimal** and 67–100 **best known**. A restricted proof is not a proof for all strings.
- **Memetic tabu search (MTS)** combines evolution across a population with local improvement of individual strings. It can take a temporarily worse move and briefly forbid reversing a recent flip, avoiding some traps. It is fast, but a good answer is not a proof. See [Gallardo, Cotta and Fernández](https://doi.org/10.1016/j.asoc.2009.03.005) and the [classical LABS solver archive](https://github.com/borkob/git_labs).
- **Direct quantum circuits** can represent each sign by a quantum bit, or *qubit*. The quantum approximate optimization algorithm (QAOA) alternates steps encoding the cost with steps that mix candidate strings. A measurement gives a sample, not a list of every answer. Squaring a sum of pair products introduces four-sign interactions, which can require many elementary operations (*gates*). See [Shaydulin et al.](https://doi.org/10.1126/sciadv.adm6761) and [QOKit&#39;s LABS implementation](https://github.com/jpmorganchase/QOKit/blob/main/qokit/qaoa_objective_labs.py).
- **Quantum seeding** asks a smaller question: can a circuit give classical search a head start? [Gomez Cadavid et al.](https://arxiv.org/abs/2511.04553v1) used simulated counterdiabatic circuits to seed MTS. [Sciorilli et al.](https://arxiv.org/html/2506.17391v2) already applied Pauli correlation encoding (PCE) to LABS, including an MTS experiment copying the best of 150 PCE runs 50 times. [BloqSeed](https://arxiv.org/abs/2612.22202v1) compared problem-encoded hardware circuits with random-sign controls on odd lengths. Neither the idea of quantum seeding nor PCE plus MTS originates here.

## 3. How the experiments changed the design

The [exploratory notebook results](exploratory-output.txt) cover several routes. These early measurements explain the design choices; they are **not** extra trials in the final benchmark. The original PCE optimizer emitted numerical warnings, so treat those early PCE values as exploratory. The initial 78.25 DCQO result described below came from the failed check reported during development, before the notebook was rerun.

### First check the score, then the circuit

At length 13 the notebook checked all 8,192 strings. The direct quantum cost agreed with the ordinary calculation on every string: minimum 6, random mean 78. A conversion to pair-only interactions using one helper per pair expanded 6 signs to 21 variables. The same recipe would need 1,431 at length 53, a formula-based estimate, not a hardware run or a universal requirement. Keeping the original cost avoided that overhead.

In simulation, two-layer QAOA reached 6 at least once, but its average sample scored **55.05**. A shorter *digitized counterdiabatic* circuit (DCQO), designed to steer the state toward low costs using 40 selected interactions, averaged **60.12**. Feeding better samples back into a second round as a bias averaged **59.59**. All three found 6; ordinary MTS found 6 in all 20 restarts. A good best sample was clearly not enough to choose a method. The compiled QAOA circuit also required 2,680 two-qubit gates, versus 582 for the default compilation of DCQO.

Two debugging lessons changed the benchmark. First, a fast but stochastic search missed the optimum on some restarts. The original test confused a 100% hit rate with a correct implementation. Random tie-breaking helped exploration, but the final test checks that **every returned string has its claimed energy**, even on a miss. Second, the original DCQO run averaged 78.25 at length 13, essentially the random mean. The revised run scaled the rotation by the combined size of the selected coefficients and removed the final mixing step. It averaged 60.12. Both settings changed, so the experiment does not isolate either effect. These exploratory angles are not part of the final PCE solver.

### Try symmetry and fewer qubits

For odd lengths, fix the middle sign to `+` and mirror the left half, reversing the sign at odd distances from the center and keeping it at even distances. For example, `a b + −b a` has zero correlation at every odd shift. This **skew symmetry** leaves only 33 free signs at length 67. It makes search easier but may exclude the best unrestricted string.

PCE uses correlations between qubits rather than one qubit per sign. At length 13 the median energy of five rounded PCE guesses fell from 58 to 22 with symmetry. At 27 the skew guess was actually worse than ordinary PCE (333 versus 297), yet after MTS the skew median was 37 versus 57 for both ordinary PCE and random starts. **Both the starting guess and the search space changed.** This suggested testing symmetry in every search arm, not crediting the circuit for the difference.

### Shorten the hardware circuits and test the controls

At length 53, two ways of translating the same first-round circuit for IBM Kingston gave 4,450 two-qubit gates with Rustiq and 1,192 with SABRE. The deeper hardware run showed little separation from a circuit with randomized interaction signs. That does not prove it was pure noise.

A follow-up limited how far interactions could span and swept 12–28 terms. With a working budget of 320 two-qubit gates, 24 terms fit at both lengths 53 and 67; 28 did not. This was an engineering choice, not a measured boundary for reliable computation.

- At 53, the 279-gate first round averaged 1,364.8; 283 gates with adaptive feedback averaged 1,364.5. A separate 257-gate fractional-rotation circuit averaged 1,356.8. It also changed error suppression, and its samples were not the ones used for the two-round MTS result. Pooling two rounds gave a median of 248 after MTS; cloning one seed gave 242. Diversity did not always win.
- At skew 67, the 270-gate circuit's mean was below its random-sign control (average repeat-level standardized difference **−6.01** across three repeats). Yet its best raw sample was 569 against a target of 241. After MTS its median was 337, **the same as random-seeded skew MTS**. A shift in sample averages is not a six-sigma improvement in solver performance.

The six-qubit PCE circuit needed only ten two-qubit gates in this audit. After MTS its medians were 242 at 53 and 337 at skew 67, both tied with the fixed random-population controls. Its appeal was cheap readout across many lengths, not a demonstrated win. The notebook's 20 restarts reused seed populations, including the last hardware PCE repeat, and could stop at known targets. Its two hardware studies reported 88 and 64 processor-seconds separately. Neither belongs in the final run's accounting.

## 4. The final experiment: change the start, hold the search fixed

**1. Train a small circuit locally.** [The encoder](benchmark.py) assigns each sign to a product of measurements on a subset of qubits. A *shot* is one repetition. If two qubits agree in 75% of shots, their average product is `0.75 − 0.25 = 0.5`. Different subsets of the same shots give many such numbers. Four qubits have 15 nonempty subsets; three measurement directions (Z, X, Y) give 45 features. The implementation uses four qubits through length 45, then six through 100. These are correlated estimates, not 100 independent bits from a six-bit readout.

Each trial trains fresh circuit angles on an exact local simulation, except at length 2 where every answer costs 1. The optimizer (COBYLA) adjusts angles without needing derivatives, with a budget of three times the parameter count. It turns each correlation `c` into a soft sign `tanh(2.5c)` and minimizes the resulting energy plus a penalty for signs too close to zero. Otherwise all zeros could appear perfect. Only full binary strings count in the benchmark.

**2. Use IBM only for final readout.** Measure 512 times in each direction. Round signs once, then make 19 randomized strings, favoring the indicated signs but leaving room for alternatives. The simulator (Aer) uses the same trained angles and shot budget. A shuffled control reassigns the measured numbers to different positions before decoding, preserving their values but breaking the intended placement. It reuses shots; it is not another hardware experiment. The classical baseline simply draws 20 random strings.

**3. Give every population the same [C++ search](mts.cpp).** Each generation improves a candidate by flips, updating only affected products rather than rescoring every neighbor from scratch. Later generations mix and mutate promising parents and occasionally inject a random newcomer. Even lengths use unrestricted moves. Odd lengths alternate unrestricted and mirrored moves, feeding skew candidates into the unrestricted pool. All answers face the same full objective. The cap is 5,000 generations; only the elementary parity bound from Section 1 can end search early. Reference values enter scoring, not training or stopping.

**4. Stage the hardware work.** The [ten-length pilot](pilot-comparison.csv) tested the pipeline: 8/10 lengths and 31/50 trials matched for IBM versus 7/10 and 32/50 for random starts. The remaining 89 lengths contributed 50/89 and 214/445 for IBM. The combined result counts the pilot **once**: six jobs, 495 trials, 760,320 shots and 219 reported quantum processor seconds (26 pilot + 193 remaining). It is not an independent replication of the pilot.

## 5. What the full comparison shows

A **hit** means equality to the pinned reference. A length counts once if any of its five trials hits. The quality column averages `reference / best of five` equally over lengths; 100% means matching every reference, not a 100% chance of success. All scores below are **after MTS**.

| Starting method, same search cap | Lengths hit / 99 | Trial hits / 495 | Mean quality | Mean seconds/trial |
| -------------------------------- | ---------------: | ---------------: | -----------: | -----------------: |
| Random                           |               53 |              245 |       92.29% |              0.132 |
| Aer PCE                          |               55 |              247 |       92.71% |              0.198 |
| Shuffled Aer PCE                 |               53 |              238 |       92.30% |              0.199 |
| IBM PCE                          |               58 |              245 |       92.95% |              1.571 |
| Shuffled IBM PCE                 |               55 |              244 |       92.73% |             Replay |

IBM time includes local training, decoding and search plus an allocated share of the job's active wall time. It excludes queueing and is neither individually metered latency nor the billed processor time. Matching generations does **not** match cost.

- **Breadth versus reliability.** IBM matched all 53 lengths hit by random starts, plus 46, 48, 50, 71 and 83. But it hit all five times on only 42 lengths versus 45 for random starts. The extra coverage was offset by fewer repeat hits elsewhere. Comparing final energies trial by trial, IBM won/tied/lost **121/277/97** against random and **120/275/100** against shuffled IBM. A lower score need not be a hit.
- **Even versus odd.** IBM hit 25/50 even lengths (99/250 trials) and 33/49 odd lengths (146/245); random starts hit 22/50 (101/250) and 31/49 (144/245). Both had access to the odd-length shortcut; these data do not isolate its effect. IBM matched 54 certified optima and four best-known targets: 67, 71, 77 and 83. Above 66, shuffled IBM also matched four lengths and nine trials, just like IBM.
- **Where the improvement happened.** At 53, the median best starting energy among 20 IBM guesses was 902, worse than random's 774. Both finished at 170 five times out of five. At 83, IBM's best/median was **377/441**, random's **417/417**, and shuffled IBM's **377/441**. The starting statistic is not one quantum shot; the final score is not a quantum-only answer.
- **What if we spend more on classical search?** Raising the classical cap to roughly match *Aer* time gave 58/99 at 0.190 seconds per trial. A separate 25,000-generation run reached 61/99 and 275/495 at 0.678 seconds, including 577 at length 99 versus IBM's 649. Neither was matched to IBM wall time. These longer searches reused random streams and are not additional independent restarts.

## 6. How does this compare with other QOBLIB entries?

QOBLIB is a public collection of benchmark problems, reference answers, and solver submissions. The references can come from the literature, so the best *submitted* answer is not always the best *known* answer. In the [public LABS results](https://zib-aopt.github.io/QOBLIB/problem/02/) at the reviewed revision, accepted hardware entries covered five distinct lengths: four from AQT and one from IBM. [Arvak](https://github.com/ZIB-AOPT/QOBLIB/tree/55384509a610f040bea517a6c16079ce5c4edf0d/02-labs/submissions/20260308_Arvak_Hinderink) used simulated PCE on length 3. [BloqSeed&#39;s open PR](https://github.com/ZIB-AOPT/QOBLIB/pull/125) reports raw hardware samples on 13 odd lengths; comparing those directly to our scores after classical search would be unfair.

Across the 99 lengths, the merged classical Quicopt entry matched 69 references, discrete simulated bifurcation matched 45 and PDBOspin matched 43, counting best submitted energy against the pinned tables. Our 61 classical and 58 hardware-hybrid matches fall between those results. The counts are computed from the [public submission data](https://zib-aopt.github.io/QOBLIB/data/problems/02/instance_submissions.json), not an official ranking.

These are selected **best energies** from the [same QOBLIB revision](https://github.com/ZIB-AOPT/QOBLIB/tree/55384509a610f040bea517a6c16079ce5c4edf0d/02-labs/submissions), not a speed ranking. The entries use different machines, run counts, parallelism and classical work.

| Length       |    Reference | IBM + MTS | Random + MTS | Other submitted result                                                                                                                                                                                                                                                                                                                        |
| ------------ | -----------: | --------: | -----------: | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 6, 8, 10, 12 | 7, 8, 13, 10 |      Same |         Same | [AQT one-layer QAOA](https://github.com/ZIB-AOPT/QOBLIB/tree/55384509a610f040bea517a6c16079ce5c4edf0d/02-labs/submissions/20260209_QAOA_AQT) also matched all four best values on trapped ions.                                                                                                                                                |
| 20           |           26 |        26 |           26 | [Hegade BF-DCQO](https://github.com/ZIB-AOPT/QOBLIB/tree/55384509a610f040bea517a6c16079ce5c4edf0d/02-labs/submissions/20250120_BF-DCQO_Hegade) reached 26 in 10/10 IBM runs; IBM-seeded and random-start MTS each hit 5/5 here.                                                                                                                |
| 53           |          170 |       170 |          170 | [PDBOspin: 178](https://github.com/ZIB-AOPT/QOBLIB/blob/55384509a610f040bea517a6c16079ce5c4edf0d/02-labs/submissions/20260704_PDBOspin_Liu/labs053/labs053_summary.csv)                                                                                                                                                                        |
| 67           |          241 |       241 |          241 | [PDBOspin: 285](https://github.com/ZIB-AOPT/QOBLIB/blob/55384509a610f040bea517a6c16079ce5c4edf0d/02-labs/submissions/20260704_PDBOspin_Liu/labs067/labs067_summary.csv)                                                                                                                                                                        |
| 100          |          578 |       798 |          798 | [PDBOspin: 754](https://github.com/ZIB-AOPT/QOBLIB/blob/55384509a610f040bea517a6c16079ce5c4edf0d/02-labs/submissions/20260704_PDBOspin_Liu/labs100/labs100_summary.csv); [Quicopt: 666](https://github.com/ZIB-AOPT/QOBLIB/blob/55384509a610f040bea517a6c16079ce5c4edf0d/02-labs/submissions/20260815_Quicopt_Bode/labs100/labs100_summary.csv) |

[PDBOspin](https://github.com/ZIB-AOPT/QOBLIB/tree/55384509a610f040bea517a6c16079ce5c4edf0d/02-labs/submissions/20260704_PDBOspin_Liu) optimizes signs directly with 1,000 candidates in parallel on a GPU per run, five runs per length ([solver code](https://github.com/liuwb17/PDBO)). Quicopt used 25 runs at 100 and shared preprocessing. The short-length ties and the reversal at 100 illustrate why a few best values cannot establish superiority. QOBLIB's `# Successful Runs` can count repeats of a method's **own** best, not necessarily reference hits.

## 7. Follow-up: borrowing a good starting point from a different length

Odd lengths have a useful shortcut: search a mirrored pattern with alternating signs. An even-length string has no single center, but an odd-length neighbor does. For an even target such as 52, try building good strings of length 51 or 53, then add or remove a sign at one end. Editing an end preserves the spacing between all the remaining signs.

A good answer at the neighboring length need not give the best answer after editing. **PassiveMTS** keeps the odd search moving as before, while remembering which visited string gives the best even answer. It collects candidates from eight searches and finishes with unrestricted flips at the target length. This policy applies to the 30 even lengths from 42 to 100. At 100 it uses only length 99. See [Dimitrov](https://arxiv.org/abs/2206.12070) for prior work on neighboring-length checks.

In a separate [ten-trial CPU study](passive-suite/README.md), the policy matched 66 references versus 62 for direct search with the same fresh seeds. At equal elapsed time on the 17 largest even lengths, median energy fell 14.57% on average compared with direct search, but only 1.43% compared with editing just the final odd winners. Most of the gain came from the donor strategy. These are classical results, not extra trials of the quantum methods. The [per-length table](passive-suite/results/lengths.csv) separates all three policies.

## 8. What this work contributes, and what remains open

The contribution is a **controlled, all-length test of one particular combination**: small locally trained circuits, three readouts, one rounded plus 19 randomized starts, and the same mixed classical search for true, shuffled and random inputs. It extends the comparison to even as well as odd lengths and separates seed quality, final quality and accounting. It is not a claim of priority, a reproduction of published scaling fits or evidence that six qubits solved a 100-variable problem unaided.

Five trials per length give coarse estimates. Trials share circuit plans across methods, jobs group many lengths, and easy cases generate many ties. The lengths are not 495 interchangeable independent tests. Earlier tuning and multiple comparisons make isolated wins exploratory. Similar shuffled results weaken the case for meaningful position information; they do not prove that all encodings are useless.

**Practical choice:** for finding low energies under the measured budgets, start with classical MTS. To test the seeding hypothesis further, fix the methods and primary metric in advance, repeat on fresh seeds and hardware sessions, compare equal elapsed budgets, and switch the skew search on and off separately. That would distinguish a better starting distribution from a better classical search.

**Evidence trail.** [Saved tutorial outputs](exploratory-output.txt) from executions 4, 5, 7–12, 14 and 18; [protocol and validation record](README.md); [per-length hardware and controls](hardware-comparison.csv); [local and longer runs](results.csv); [combined IBM export](exports/ibm-full/comparison.csv); [paired replay logic](compare_hardware.py); [timing control](time_control.py). The workspace reports checker agreement for all 495 IBM-hybrid strings. That verifies the scores, not a proof of optimality or acceptance by [QOBLIB](https://doi.org/10.1038/s43588-026-00991-1).
