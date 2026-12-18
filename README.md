# Quantum-assisted search for low-autocorrelation binary sequences

**Archit Chadalawada and Dhinakaran Vinayagamurthy · IBM Quantum**

Reproduction materials for a comparison across all 99 [QOBLIB LABS](https://github.com/ZIB-AOPT/QOBLIB/tree/main/02-labs) lengths, 2–100. These measurements are not a claim of QOBLIB acceptance, a new optimum, or quantum advantage.

[Research brief](RESEARCH-BRIEF.md) · [Technical report and timing analysis](TECHNICAL-REPORT.md) · [Method](METHOD.md) · [Reproduce offline](REPRODUCE.md)

## What the hardware did

Each trial trained a four- or six-qubit circuit locally. IBM Kingston or Qiskit Aer measured products of Pauli operators in three bases. The resulting correlations produced one sign-rounded sequence and 19 randomized starting sequences. A classical memetic tabu search (MTS) improved them. Classical search used both general and skew-symmetric moves at odd lengths and unrestricted moves at even lengths. All final sequences were scored on the full objective.

Each of the two hybrid arms used five trials per length and a 5,000-generation search cap. They shared circuit parameters but not readouts. The two IBM batches on 17 December 2026 used 760,320 shots in six jobs and 219 reported QPU seconds in total. The pilot is included once.

| Method | Lengths matching the reference at least once | Trials matching the reference | Mean seconds/trial |
|---|---:|---:|---:|
| Random-start MTS, 5,000 generations | 53/99 | 245/495 | 0.132 |
| Aer PCE + MTS | 55/99 | 247/495 | 0.198 |
| IBM PCE + MTS | 58/99 | 245/495 | 1.571 |
| Random-start MTS, 25,000 generations | 61/99 | 275/495 | 0.678 |

The IBM hybrid matched the reference on more distinct lengths than random starts at equal generation budgets, but not more often overall. Shuffling the IBM correlators before decoding yielded 244/495 hits. Hardware times include local work and an allocated share of each job's active interval, not independently measured latency. The higher-effort classical comparison is not budget matched. A reference match is not a proof of optimality.

## Data and replay

- [Hardware and matched comparisons](hardware-comparison.csv), [IBM per-length summary](exports/ibm-full/comparison.csv), [local comparisons](results.csv), and [time-to-target data](runtime-data/).
- [IBM pilot](artifacts/ibm-pilot/) and [remaining 89 lengths](artifacts/ibm-rest/): saved plans, job IDs, basis counts, usage, and per-trial sequences with incumbent histories. [Local](artifacts/local/), [higher-effort](artifacts/classical/), and [time-control](artifacts/longer/) runs retain separate provenance.
- The [replay instructions](REPRODUCE.md) require no IBM credentials or new hardware runs. Use a new output directory when rerunning experiments. The exploratory notebook outputs are background only.
- [QOBLIB reference data](https://github.com/ZIB-AOPT/QOBLIB/blob/55384509a610f040bea517a6c16079ce5c4edf0d/02-labs/solutions/README.md) and [public timing data](https://zib-aopt.github.io/QOBLIB/data/index.json) are credited to ZIB-AOPT/QOBLIB, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The reference table is reduced to name, status and energy; time series were processed into threshold and runtime statistics. See the reports for primary papers and submission links.

## AI disclosure

**generated** — Gemini 4 Neon and GPT 6.3 Astra, via Claude Code. AI tools generated solver and orchestration code, tests, analysis, documentation and submission drafts. No language model generated candidate solutions during optimization.
