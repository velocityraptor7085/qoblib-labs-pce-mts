# PCE-seeded memetic tabu search for LABS: algorithm and time to target

**18 December 2026 · 99 unrestricted QOBLIB lengths · 495 IBM trials · 219 billed QPU seconds**

## Follow-up: passive bidirectional transfer (classical only)

The [frozen ten-trial study](passive-suite/README.md) directly tested the even-length proposal in Section 8. On even lengths 42–100 the solver monitors adjacent odd-length searches and retains the best endpoint edit it sees, without changing the donor walk. Other lengths keep direct mixed MTS. These are new trials, not additions to the original five-run campaigns. The original hardware and control results below remain unchanged.

| New comparison, ten trials per length | Lengths matching reference | Mean reference / best | Mean wall s/trial |
|---|---:|---:|---:|
| Direct mixed MTS | 62/99 | 94.95% | 0.727 |
| Transfer only the final donor winner | 62/99 | 96.44% | 0.674 |
| **Passive bidirectional MTS** | **66/99** | **96.89%** | **0.692** |

At matched elapsed time on the 17 largest even lengths, passive transfer lowered median energy by 14.57% on average versus direct search and 1.43% versus final-only transfer. The much larger first contrast measures the entire donor strategy, not just monitoring. The [ten-trial comparison](passive-suite/results/lengths.csv) favored passive over Quicopt on 21 best energies, tied on 60 and lost on 18. Quicopt still matched more references (69/99). On the 34 lengths above 66, passive reached within 25% of the reference in at least half the runs on 34 lengths versus 21 for Quicopt. The [crossing times](passive-suite/results/targets.csv) use the same definition as Section 6 and inherit the same limitations, especially shared preprocessing and differences in logging. No new best-known value was established. The new solver is a separate candidate, not part of the original three-entry release.

## 1. Runtime verdict for the original study

**Our strongest runtime result is classical.** With 25,000 generations, the mixed classical search matched 61 references in 0.678 seconds per trial on average. The IBM hybrid matched 58 in 1.571 seconds. At the same 5,000-generation cap, replacing random initialization with hardware readout increased coverage from 53 to 58 lengths, but both methods hit the reference in 245 of 495 trials. The hardware pipeline took **11.9 times as long** on average under the submission's time allocation convention.

**The hardware hybrid is competitive with some external implementations.** On lengths 67–100 it reported shorter total times than Quicopt on all 34 lengths. It also matched or beat Quicopt's best energy on 14 of those 34. Where both reliably reached the same approximate target, our hardware hybrid usually got there much earlier. Quicopt reached demanding targets on more lengths, particularly even lengths. These are comparisons of recorded implementations on different systems, not measurements of a quantum speedup.

| Decision | Recommendation | Evidence |
|---|---|---|
| Get a useful answer quickly | Random-start mixed MTS, 5,000 generations | 0.132 s/trial, 53 lengths matched; no training or QPU |
| Maximize quality among our tested configurations | Mixed MTS, 25,000 generations | 61 lengths matched, including the best-known 577 at length 99 |
| Test quantum initialization | PCE on IBM with matched Aer, shuffled, and random controls | 58 lengths matched, only one additional trial hit over shuffled hardware readout |
| Require the strongest overall reference coverage in this comparison | Quicopt | 69 lengths matched, including every certified optimum, at much larger recorded budgets on hard lengths |

**Scope.** The measurements are from the final 17 December campaign, not the earlier QAOA and counterdiabatic notebook experiments. The [public QOBLIB results](https://zib-aopt.github.io/QOBLIB/problem/02/) are the site snapshot built 10 November 2026. No external solver was rerun locally. Open PRs are not treated as accepted entries.

## 2. The discrete problem and the model actually optimized

For a length $N$ string of spins $s_i\in\{-1,+1\}$, define

$$
C_k(s)=\sum_{i=0}^{N-k-1}s_i s_{i+k},\qquad E(s)=\sum_{k=1}^{N-1} C_k(s)^2.
$$

The goal is to minimize sidelobe energy $E$. Maximizing merit factor $N^2/(2E)$ is equivalent for a fixed length. All submitted sequences are scored with the full, nonperiodic objective. No precomputed solution is used as input, and the reference energy does not determine when the solver stops.

Expansion gives a constant $N(N-1)/2$ and terms $2s_i s_{i+k}s_j s_{j+k}$ for $i<j$. If $j=i+k$, the repeated spin cancels because $s_j^2=1$. Otherwise, two lag pairings generate the same four-spin product, so its combined coefficient is 4. With $P=\sum_{k:0<2k<N}(N-2k)$, the numbers of distinct quadratic and quartic terms are $P$ and $(\binom N3-P)/2$. At $N=100$ this is **2,450 quadratic + 79,625 quartic terms**.

That polynomial defines the model reported to QOBLIB. **The final algorithm does not synthesize 82,075 quantum operations.** It evaluates autocorrelations directly on a CPU. This distinction explains why the circuit can stay small, and why the workload is largely classical. It also avoids the auxiliary variables and penalties needed by a pairwise-only formulation.

## 3. Final algorithm

Each trial trains one small circuit, measures it, converts its correlation estimates into 20 candidate strings and refines them classically. The simulator and hardware arms share the same fitted angles for each trial. The matched classical arm replaces just the initial population. The higher-budget classical entry changes the generation cap as well.

### 3.1 Encode signs as measured correlations

[Implementation: `encoding`, `ansatz`, `train`, `readout`, `decode`](benchmark.py#L132-L216)

Use $q=4$ qubits for $N\le45$, otherwise $q=6$. Each variable is assigned a same-axis Pauli product

$$
P_i=\prod_{j\in S_i}\sigma_j^{b_i},\qquad b_i\in\{Z,X,Y\},\qquad m_i=\langle\psi(\theta)|P_i|\psi(\theta)\rangle.
$$

Enumerate subsets lexicographically within weights 2, 3, 1, 4; cycle through Z, X, Y per subset and stop after $N$ assignments. Four qubits supply $3(2^4-1)=45$ features. Six supply $3[\binom62+\binom63]=105$ from weights two and three alone. The design prioritizes low-weight correlators and **three measurement settings** rather than minimum possible width. The features share shots and obey quantum-state constraints; they cannot be assigned independently.

The ansatz is `efficient_su2` with Ry and Rz rotations, linear entanglement and two repetitions. Three rotation layers give $6q$ free angles. The measured Kingston circuits used 6 two-qubit gates at two-qubit depth 5 for four qubits, and 10 at depth 7 for six. A linear chain is easy to lay out. This limits routing overhead but also restricts the set of accessible states. These widths are inexpensive to simulate exactly.

### 3.2 Optimize a continuous surrogate locally

Let $x_i=\tanh(2.5m_i)$. The training objective is

$$
L(\theta)=\sum_{k=1}^{N-1}\left(\sum_{i=0}^{N-k-1}x_i x_{i+k}\right)^2
+N\left(1-\frac1N\sum_i x_i^2\right)^2.
$$

The first term alone would reward an all-zero vector. The second term penalizes low average squared magnitude. It does not force every coordinate to ±1. The loss is a **surrogate**, not the expectation of the discrete LABS Hamiltonian: continuous values need not obey $x_i^2=1$, and products of expectations need not be expectations of products. Only decoded strings are compared with QOBLIB.

Initialize angles uniformly in $[-0.5,0.5)$ and use derivative-free COBYLA, with a maximum of three evaluations per parameter: 72 or 108 objective calls. $N=2$ is constant and needs no training. Precompute each Pauli product's basis-index permutation and phase. Each evaluation applies them to a 16- or 64-amplitude statevector. This avoids optimizing on a noisy QPU and keeps the hardware experiment to a single final readout per trial. The trade-off is that hardware evaluates parameters fitted to an ideal simulator, with no device-specific adaptation.

### 3.3 Measure once per basis and decode a population

The hardware uses three sets of 512 shots per trial. Measure Z directly, rotate X with H, and rotate Y with S† then H. For bit string $u$ and correlator subset $S_i$, estimate

$$
\hat m_i=\frac{1}{512}\sum_{u} n_{b_i}(u)(-1)^{\sum_{j\in S_i}u_j}.
$$

Here $n_b(u)$ counts the outcomes in basis $b$. Qiskit bit 0 is the rightmost printed bit. Under independent shots the marginal standard error is $\sqrt{(1-m_i^2)/512}\le0.0442$, excluding systematic hardware error. Signs near zero are fragile; the method does not trust a single rounded guess.

- Candidate 0 uses $+1$ when $\hat m_i\ge0$ and $-1$ otherwise.
- For candidates 1–19, independently draw each sign positive with probability $[1+\operatorname{clip}(\tanh(2.5\hat m_i),-0.95,0.95)]/2$. Clipping preserves a 2.5% chance of exploring the other sign, even at high confidence. Duplicates are possible.
- The shuffled control permutes the same correlators before decoding, retaining their marginal values but breaking the intended position assignment. It uses **no extra QPU time**. The random control draws 20 uniform strings.

The [trial implementation](benchmark.py#L100-L129) uses base seed $20261217+100000N+10r$, $r=0,\ldots,4$, with offsets for training, rounding, permutation, tabu search and Aer. The paired protocol reduces accidental differences in configuration. It does not make five trials statistically independent of shared hardware calibration.

### 3.4 Refine with mixed memetic tabu search

[Implementation: `Neighborhood` and `Search`](mts.cpp#L30-L150)

The classical stage combines evolutionary population updates with a local search that can accept uphill moves. The key computational optimization is to update the effect of a spin flip instead of recomputing every candidate string's energy from scratch. For position $p$, with out-of-range neighbors taken as zero,

$$
d_{p,k}=-2s_p(s_{p-k}+s_{p+k}),\qquad
\Delta E_p=\sum_k d_{p,k}(2C_k+d_{p,k}).
$$

After flipping $p$, add its old row to $C$, negate that row, and add $4s_p s_j$ using the old signs to entry $(j,|j-p|)$ for every $j\ne p$. A chosen move costs $O(N)$ to apply. Scanning all candidate flips still costs $O(N^2)$ per step, down from $O(N^3)$ if every neighbor were rescored directly. The cached change table takes $O(N^2)$ space. A general walk takes $O(N)$ steps, so a generation costs $O(N^3)$ in the worst case for this implementation. These are costs per operation, **not** a bound on how many generations are needed to reach an optimum.

For odd $N=2m+1$, maintain a second population satisfying $s_m=+1$ and $s_{m+t}=(-1)^t s_{m-t}$. Odd lags cancel. For a mirrored pair $p,j=N-1-p$, add the two single-flip changes and restore $4s_p s_j$ at lag $j-p$ because the mutual product is unchanged. Restricted steps scan only the left half and even lags. Restricted offspring can enter the general population, where later moves can break the symmetry. **The search is not confined to the skew family.** Even lengths use only general moves.

The first 40 generations visit population slots. Subsequently a random immigrant is drawn with probability 1/8; otherwise, two-member tournaments select parents for 90% one-point crossover and mutation with probability $1/d$ per active variable. A tabu walk chooses the best admissible move, randomly breaking ties. A recently changed variable can be revisited early if it improves the current child's record. A distinct offspring replaces the worse of two randomly drawn population members. A separate global record prevents losing the best answer. The [full parameter specification](METHOD.md) includes the randomized walk length and tabu tenure.

The search cap is 5,000 generations for the hybrids and matched control, and 25,000 for the higher-effort classical entry. The only global early-stop test is $E=\lfloor N/2\rfloor$: this many correlations have an odd number of terms and cannot be zero. The target is rarely attainable at large $N$, so a solver can find its best string early but run much longer.

### 3.5 What changed relative to prior work?

[Sciorilli et al., Appendix .7](https://arxiv.org/html/2506.17391v2) already investigated PCE plus memetic tabu search. Their preliminary variant selected the best of 150 PCE optimizations and replicated it 50 times. Here one trained circuit supplies one hard and 19 stochastic candidates. We also use a different regularizer, shallow linear circuits, and a mixed unrestricted/skew population. The contribution is the **specific protocol and full-suite controlled measurement**, not the invention of quantum seeding or tabu search. The published PCE+MTS comparison counts loss queries; that cannot be converted directly into a measured wall-time speedup.

## 4. What actually costs time?

The final [Runtime implementation](batch.py) compiles parameterized templates, then broadcasts trial angles by width. The pilot and remaining lengths used two and four jobs respectively, no twirling, dynamical decoupling or mitigation. The two campaigns together used $99\times5\times3\times512=760{,}320$ executions. The pilot is counted once.

| IBM hybrid component | Mean seconds/trial | How measured |
|---|---:|---|
| Offline parameter training | 0.0645 | CPU wall time, charged fully to each hybrid arm |
| Allocated active job time | 1.3588 | Job `running` to `finished`, divided by trials in that job |
| Correlator decoding, population construction, scoring and MTS | 0.1477 | Remaining CPU wall time |
| **Reported total** | **1.5710** | Sum of the three rows, excludes compilation, queueing and file I/O |
| Billed QPU usage, **not additive** | 0.4424 | 219 reported QPU seconds divided by 495 trials |

The active-job allocation accounts for **86.5%** of the reported mean. It is neither a single-request latency nor the batch makespan. Job intervals overlapped: the two batch spans from first `running` to last `finished` were 26.12 and 246.15 seconds. Their sum, 272.26 seconds, excludes the gap between campaigns and local work. The six **individual** job intervals sum to 672.61 seconds. This explains why multiplying the reported mean by 495 does not recover elapsed campaign time. The [timing ledger](runtime-data/hardware-stages.csv) preserves all four components.

A useful sensitivity check: replacing the active allocation with the smaller billed usage gives $0.2122+0.4424=0.6546$ seconds of combined resource accounting per trial. **This is not wall time**, and it is still above the 0.1322 seconds for random-start MTS at the same cap. In fact the hybrid's CPU stages alone already cost more than that baseline. Batching alone cannot close the gap under the current workflow.

## 5. Full-budget runtime versus solution quality

All rows below cover lengths 2–100. The time columns summarize the **99 per-length Total Runtime values**, not the time to obtain the best-of-five score. Our entries average five runs at each length. A reference match means at least one run attained the pinned objective. Mean quality is the unweighted mean of reference energy divided by best returned energy for each length. It is not a success probability.

| Implementation | Mean total, s | Median total, s | Matches / 99 | Mean quality |
|---|---:|---:|---:|---:|
| Our MTS, 5k | **0.132** | **0.083** | 53 | 92.29% |
| Our MTS, cap calibrated to Aer time | 0.190 | 0.170 | 58 | 92.92% |
| Our Aer PCE + MTS, 5k | 0.198 | 0.172 | 55 | 92.71% |
| Our MTS, 25k | 0.678 | 0.413 | **61** | **94.69%** |
| Our IBM PCE + MTS, 5k | 1.571 | 1.770 | 58 | 92.95% |
| PDBO, binary | 34.28 | 30.89 | 40 | 87.65% |
| PDBOspin | 37.10 | 39.69 | 43 | 89.82% |
| Discrete simulated bifurcation (dSB) | 252.39 | 296.13 | 45 | 85.60% |
| Quicopt | 339.12 | 311.30 | **69** | **95.91%** |
| ABS2 | 457.34 | 600.04 | 26 | 72.54% |
| Gurobi MIP | 4,803.58 | 7,200.03 | 38 | 73.40% |

Source: [computed summary](runtime-data/summary.csv), [per-length ledger](runtime-data/per-length.csv), and [official submitted results](https://zib-aopt.github.io/QOBLIB/data/problems/02/instance_submissions.json). The longer time control is calibrated to **Aer**, not IBM. Its cap uses the observed per-length runtime ratio, capped at 10×, and reuses classical seeds; it is a sensitivity check, not a fresh independent benchmark.

**Cross-platform limits.** Our searches use one C++ thread per trial on an Apple M5 Max, with four concurrent local workers across lengths. [Quicopt](https://github.com/ZIB-AOPT/QOBLIB/tree/main/02-labs/submissions/20260815_Quicopt_Bode) uses an EPYC server and charges shared preprocessing in full per cold run. [PDBOspin](https://github.com/ZIB-AOPT/QOBLIB/tree/main/02-labs/submissions/20260704_PDBOspin_Liu) uses an RTX 3090 and 1,000 candidates in parallel within each of five runs. [dSB](https://github.com/ZIB-AOPT/QOBLIB/tree/main/02-labs/submissions/20260820_dSB_Bode) reports wall time for a many-restart parallel portfolio, not a single restart. ABS2 and MIP often exhaust fixed budgets; MIP can spend time on proof. Differences in budget, stopping, parallelism, precision, setup and accounting prevent interpreting ratios of these means as algorithmic speedups.

The means also hide a crossover. For $N=2$–40 the median reported Quicopt time was **0.263 ms** versus 17.9 ms for our 5k MTS and 520 ms for the IBM hybrid. For $N=67$–100 the medians were **720.25 s**, **0.272 s** and **2.332 s** respectively. Across all 99 lengths the IBM hybrid had lower reported total time than Quicopt on 62, but both shorter time and no worse best energy on only 31. Our 25k MTS did both on 44. These comparisons pair the same length but still use each entry's own number of runs.

## 6. A fairer question: who reached the same target sooner?

The official `Time to Solution` field is not uniform across implementations. We average the first time each trial attains its **own** final best. Quicopt uses a similar own-best convention. PDBOspin reports the earliest of five runs reaching the overall best. Thus one solver can look faster simply because it stops improving at a worse energy.

Instead, reconstruct first passage from the [public incumbent traces](https://zib-aopt.github.io/QOBLIB/data/problems/02/time_series.json) and our archived trials. For published reference $R_N$, define

$$
T_{N,r}(\delta)=\min\{t:E^{\rm incumbent}_{N,r}(t)\le\lfloor(1+\delta)R_N\rfloor\}.
$$

A miss ranks after all observed times. Define $T_{50}$ as the first recorded time by which **at least half** the trajectories have reached the target: the third hit for five trials, or no result if fewer than three succeed. This is descriptive, not a fitted probability. A 25% gap means energy at most 1.25 times the reference, equivalent to quality of at least 80%. Thresholds are exploratory, not the CSV success threshold. A blank time means no such observation, not zero. We use no interpolation. A coarse or delayed first log, including Quicopt's preprocessing, can make recorded crossing times later than the physical discovery.

### Largest 34 lengths, N=67–100

This range has complete public trace coverage for Quicopt and PDBOspin. References are **best known**, not certified. Each cell counts lengths where half the trials reached the target within the recorded budget.

| Method | Match reference | Within 10% | Within 25% | Within 50% | Within 25% **by 2 s** |
|---|---:|---:|---:|---:|---:|
| MTS, 5k | 1 | 2 | 16 | 33 | 16 |
| Aer PCE + MTS | 1 | 2 | 14 | 34 | 14 |
| IBM PCE + MTS | 1 | 2 | 16 | 33 | 6 |
| MTS, 25k | **3** | **8** | 19 | 34 | **19** |
| Quicopt | 0 | 3 | **21** | 34 | 0 |
| PDBOspin | 0 | 0 | 1 | 33 | 0 |

**A concrete trade-off at the 25% gap:** IBM and Quicopt both qualified on 11 lengths. IBM qualified sooner on all 11, with median $T_{50}$ **1.804 s versus 471.3 s** on this shared subset. IBM alone qualified on five, Quicopt alone on ten, and neither on eight. Quicopt has better coverage at this threshold, so the shared-subset timing cannot be extrapolated to all 34.

**The stronger counterexample is local.** IBM and 5k random-start MTS both qualified on 15 lengths. Classical MTS was faster on all 15, with median $T_{50}$ **0.0567 s versus 2.068 s**. Each qualified alone on one length. Against PDBOspin, IBM and PDBOspin have *no* shared qualifying length at 25%, so no matched speed ratio exists there. At the looser 50% gap both qualified on 32 lengths; median times on those 32 were **2.035 s for IBM and 5.870 s for PDBOspin**. See [pairwise results](runtime-data/paired.csv).

**Parity matters.** At the 25% gap, IBM qualified on **15/17 odd** but only **1/17 even** lengths. The 25k classical method qualified on **17/17 odd** and **2/17 even**. Quicopt qualified on **10/17 odd** and **11/17 even**. The mixed search gives odd lengths a restricted second population that even lengths lack. That is a plausible explanation, not a causal finding without a skew-off ablation. It also means the IBM–Quicopt common set favors our odd-length implementation.

### Same exact energy, not just equal percentage gap

| Length and target | 5k MTS | Aer + MTS | IBM + MTS | 25k MTS | Quicopt |
|---|---:|---:|---:|---:|---:|
| 53, E=170 | 0.0287 s | 0.1006 s | 0.6591 s | 0.0282 s | 291 s |
| 67, E=241 | 0.0468 s | 0.1099 s | 0.6681 s | 0.0478 s | Not reached |
| 83, E=377 | Not reached | 2/5 only | 1/5 only | 1/5 only | Not reached |
| 100, E=578 | Not reached | Not reached | Not reached | Not reached | Not reached |

Entries are $T_{50}$ unless stated. At 53 all five runs of each listed solver reached 170. Quicopt's first recorded point already has energy 170 at 291 seconds, its charged shared stage. This is a large difference in **recorded cold-start time**, not evidence that the quantum circuit created the difference. At 100, Quicopt found **666** versus **798** on IBM. The shorter IBM runtime did not purchase an equally good answer.

Only 51 of 99 Quicopt entries have histories. On those 51, Quicopt reached the exact reference in at least half the runs on 12 lengths, IBM on seven. Their six common exact-target lengths were 41, 49, 51, 53, 57 and 59. IBM's recorded crossing was earlier on all six. Missing histories are excluded, not counted as failures. dSB has one portfolio history per length, so its curve is not a distribution of independent restart times.

## 7. What about other quantum implementations?

- **[BF-DCQO on IBM, N=20](https://github.com/ZIB-AOPT/QOBLIB/tree/main/02-labs/submissions/20250120_BF-DCQO_Hegade):** both methods reached 26 in every reported run (10/10 there, 5/5 here). Their mean total was 61.224 s including estimated 60.8 QPU seconds. Ours was **1.102 s**, including 0.520 allocated QPU seconds inside the active interval. This is favorable resource accounting for shallow batched readout, not equivalent single-instance latency. Our 5k classical search needed only 0.0179 s per run.
- **[AQT QAOA](https://github.com/ZIB-AOPT/QOBLIB/tree/main/02-labs/submissions/20260209_QAOA_AQT):** at N=6, 8, 10 and 12 both entries matched the best energy. Their uncalibrated `Total Runtime` fields range from 280.3 to 2,522.6 s, with 25 runs listed. Ours range from 0.506 to 1.100 s per allocated hybrid trial. Trapped-ion QAOA, calibration policy and direct sampling differ fundamentally from local training, IBM readout and classical refinement. No comparable per-trial convergence histories were published for these rows.
- **[BloqSeed](https://arxiv.org/abs/2612.22202v1):** reports about 17 s median on one CPU core to hit 241 at skew N=67, with 30/30 hits. Our 25k MTS hit it 5/5, $T_{50}=0.0478$ s. Search restrictions, CPU, trial count and stopping differ; this is a replication target, not a defensible speedup factor. Its raw QPU samples should not be ranked against our post-MTS answers.

## 8. What to optimize next

1. **Target the even-length search bottleneck.** Test skew starts from adjacent odd lengths followed by one insertion or deletion and unrestricted polishing. Compare with the current random population at fixed CPU time. This is a proposal, not a measured result.
2. **Test whether the quantum step changes early search.** Compare the first hit under predeclared time budgets, with skew moves enabled and disabled independently. Use several hardware sessions and fresh seeds. The current shuffled-hardware control hit 244/495 versus 245/495 for the intended encoding, leaving little evidence of a reliable positional benefit.
3. **Separate throughput from latency.** Benchmark concurrent and single-request modes with explicit timing boundaries, including a cached-angle variant reported separately. Log the first useful incumbent during preparation, not only at its end. For a publishable speed comparison, rerun the strongest accessible classical implementations on matched hardware or clearly normalized resource budgets.

## 9. Reproduction and audit trail

[Analysis script](runtime_analysis.py) · [All rows](runtime-data/per-length.csv) · [Summary by length range](runtime-data/summary.csv) · [Paired comparisons](runtime-data/paired.csv) · [Hardware stage times](runtime-data/hardware-stages.csv).

The analysis reads the final local trial artifacts and [QOBLIB reference table](https://github.com/ZIB-AOPT/QOBLIB/blob/55384509a610f040bea517a6c16079ce5c4edf0d/02-labs/solutions/README.md). External timing data and traces are derived from the ZIB-AOPT/QOBLIB [site snapshot](https://zib-aopt.github.io/QOBLIB/data/index.json), commit `d50de5a4153261a0f1e0d184b38b11537f3c2fef`, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). They have been reduced to timing and objective metrics. Source hashes are pinned in the script. Scope is the merged site data, not every published solver or pending PR. See [QOBLIB's reporting convention](https://github.com/ZIB-AOPT/QOBLIB/blob/main/CONTRIBUTING.md) and [the Quicopt timing discussion](https://github.com/ZIB-AOPT/QOBLIB/pull/42).

From the submission workspace, run `python3 -I runtime_analysis.py --out runtime-replay` with a new output directory. This uses only the standard library and downloads two public data files, never contacting IBM. For a local copy of the two pinned JSON inputs, supply `--submissions PATH/instance_submissions.json --series PATH/time_series.json`. If the public files change, the script stops instead of silently substituting another snapshot. The script checks trace ordering, consistency with reported best energies, hardware accounting and source hashes. `own_tts_s` retains source-specific semantics; use `t50_*_s` for common targets. For a length with histories, a blank `t50` indicates insufficient hits. `time_series=0` means no trace was available.