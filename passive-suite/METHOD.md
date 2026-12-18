## Method: passive bidirectional multi-donor memetic tabu search

This is a classical heuristic for unrestricted LABS. It uses no quantum processor, simulator, saved starting solution, or table of objective targets. The solver optimizes all 99 sequence lengths, not the restricted skew-symmetric problem. No optimality certificate is claimed.

### Objective and model accounting

Spin `s[i]` is +1 for a submitted 1 and −1 for a 0. For `k=1,…,N−1`, compute `C(k) = sum_i s[i] s[i+k]` over the N−k overlapping pairs without wraparound, and minimize `E = sum_k C(k)^2`. We evaluate the full target energy directly. CSV counts describe the equivalent native spin polynomial: N binary decisions, P quadratic coefficients of 2, where P is the sum of N−2k over positive k with 2k < N, and `(binomial(N,3)−P)/2` quartic coefficients of 4. The constant `N(N−1)/2` is excluded from the coefficient count but included in E. At N=2 the energy is always 1.

### Fixed policy and budgets

1. At even N≤40 use one unrestricted 25,000-generation memetic tabu search (MTS). At every odd N use the same cap with alternating unrestricted and skew-symmetric generations. Uniform independent ±1 signs initialize 20 strings.
2. At even N≥42 run eight fresh mixed MTS searches, 3,000 generations each, interleaving lengths N−1 and N+1. For N=100 use eight length-99 donors because the solver is capped at length 100. The parent selection, move scoring, tabu aspiration and replacement optimize only the donor's odd energy. A passive observer considers each initial state, new child and accepted local move without changing this trajectory.
3. For N−1 donors the observer considers prepending or appending either sign. For N+1 donors it considers deleting either endpoint. It retains the first donor with the lowest achievable length-N energy in each search. For an m-spin donor use zero-based indices and sum over k=1,…,m−1. The exact best extension costs `E + m − 2 max(|sum C(k)s[k−1]|, |sum C(k)s[m−k]|)`. The best deletion costs `E + m−1 − 2 max(s[0] sum C(k)s[k], s[m−1] sum C(k)s[m−1−k])`. A direct full-string computation cross-checks improving endpoint scores.
4. Enumerate all boundary edits of the eight retained donors, deduplicate strings, and select up to 20 with lowest target energy (seeded random order within ties). Fill remaining slots with uniform random strings. Use 1,000 unrestricted MTS generations on the actual even target. This gives a total cap of 25,000 generations including donor work. Generation costs are not uniform. No external reference is used for stopping. The analytic early-exit bound for each searched length L is `floor(L/2)`, from the parity of its lag sums.

### MTS implementation

For mixed odd lengths use two populations of 20. Project the initial unrestricted population onto the skew family by fixing the center positive via global sign reversal and reflecting the left half with alternating signs; mirrored signs agree at even distance from the center. Restricted steps flip pairs together. Eligible restricted offspring can also enter the unrestricted population. Maintain lag sums and a per-spin change table; applying a flip costs O(L), and scanning all flips costs O(L²). A paired change cancels the double-counted product between flipped sites.

The first 40 generations visit population slots. Subsequent generations use a fresh random immigrant with probability 1/8; otherwise use two binary tournaments, one-point crossover with probability 0.9 if possible, and mutation with probability 1/d per variable, for active dimension d. Improve each child with a tabu walk of at most `max(12,floor(d/2)) + U{0,…,max(12,d)−1}` moves. Select a minimum-energy admissible move, allowing uphill moves and randomizing ties uniformly. Forbid reversing a move taken at t until `t + min(d, max(2,floor(d/10)) + U{0,…,4})` unless the move would improve the walk's incumbent. Stop the walk if no move is admissible. A distinct offspring replaces the worse of two randomly drawn members. Preserve the overall incumbent separately.

### Repetition, success and timing

Each instance uses ten trial indices i=0,…,9. Base seed `910002000 + 10000 N + 100 i`; offsets +0 for initial target population, +1 for target MTS, +2 for ranking ties, +10+2j and +11+2j for donor j's initial population and MTS, respectively (j=0,…,7). NumPy generates populations; the C++ solver uses `std::mt19937_64`. Exact random streams can vary by standard library. Each target trial generates its own donors from scratch. Matched controls and earlier tuning runs are not part of the ten trials.

One trial runs on one CPU thread. The campaign distributes lengths across eight workers. Average total and CPU times are wall seconds per trial, not core-seconds. Include initial populations, all donor work, endpoint evaluation, selection and target search. Exclude compilation, process setup, file I/O and post-run checking. Time to solution is the time to first record each trial's own final energy, averaged across trials. It is not a claim of time to optimality. For the passive search this includes target candidates discovered during a donor walk, before that walk returns. Traces repeat the final incumbent at termination. File `solutions/labsNNN_solution_i.sol` corresponds to trace i. All binary strings of the right length are feasible. `# Successful Runs` counts trials matching the method's own best energy (epsilon 0), not matches to published references. `Optimality Bound` is `N/A` throughout.

### Related work

- [Packebusch & Mertens, Low Autocorrelation Binary Sequences](https://arxiv.org/abs/1512.02475): exact search and skew symmetry.
- [Gallardo, Cotta & Fernández](https://doi.org/10.1016/j.asoc.2009.03.005): memetic tabu search for LABS.
- [Dimitrov, New Classes of Binary Sequences with High Merit Factor](https://arxiv.org/abs/2206.12070), Section III and Algorithm 1: boundary relations and neighboring-length checks. We do not claim to have invented these identities or the idea of monitoring related lengths. Our variant uses passive checks on all visited states of mixed MTS, several separately searched donors, both directions and unrestricted final refinement.
- [QOBLIB LABS reference snapshot](https://github.com/ZIB-AOPT/QOBLIB/blob/55384509a610f040bea517a6c16079ce5c4edf0d/02-labs/solutions/README.md) for scoring only. Reference data from ZIB-AOPT/QOBLIB, CC BY 4.0, reduced to identifier, energy and status.
