# Protocol for the three LABS results packages

These are heuristic results for the **unrestricted** QOBLIB LABS task at each length 2 through 100. A submission is a set of measurements, not an optimality certificate. All three methods minimize the same integer energy. They differ in how they start the search and how long they search. No previously published solution or target energy enters the search.

## Objective and files

For a sequence of N spins, let C(k) be the sum of the products of pairs of spins k places apart, without wraparound. The objective E is the sum of C(k)² for k = 1,…,N−1. Binary 1 in a submitted file denotes spin +1 and 0 denotes −1. The full string is in sequence order, not Qiskit display order.

For the CSV model counts, expand the squares and cancel repeated factors using s² = 1. The constant N(N−1)/2 is excluded from the coefficient count but included when scoring. There are P = sum of (N−2k) over positive k with 2k < N quadratic terms with coefficient 2, and (binomial(N,3)−P)/2 quartic terms with coefficient 4. The factor 1/2 accounts for the two lag pairings of each four-site product. N=2 has constant energy 1, no nonconstant terms and no need for training. The N binary decisions are the original spins, not the number of qubits, readout circuits, or optimizer angles.

Each folder `labsNNN` contains the canonical summary CSV, a JSON list of five incumbent histories, and `solutions/labsNNN_solution_i.sol` for trials i = 0,…,4. The final incumbent and corresponding sequence are for the complete method, including local search. A final timestamp repeats the last incumbent at termination. `Time to Solution` is the mean time to first record each run's final best, **not** time to a known optimum. Success means matching the method's own best over the five trials (epsilon 0); hitting the separately scored QOBLIB reference is a different metric. The reference status is optimal through N=66, best known thereafter.

## Search and randomness

The base seed is 20261217 + 100000 × N + 10 × i. NumPy's default generator uses base + 0 for angle initialization and base + 1 for population generation. The C++17 search uses `std::mt19937_64` with base + 3. The simulator uses base + 4. IBM shots cannot be replayed from a seed; the measured counts are archived. Across methods, the trial indices are paired deliberately. The five starts within each method have distinct seeds. Repeated results are not additional runs. Multiple trials may share an IBM job and thus calibration conditions.

The classical-only method draws 20 independent random spin strings per trial. The two hybrid methods generate their 20 starts from correlations as specified next. All variants then use the same search implementation. The classical submission allows 25,000 generations and the hybrids 5,000. The 5,000-generation classical control is in the supporting data, not a fourth entry. These budgets are not equal wall times.

### Hybrid initialization only

1. For N ≤ 45, use four qubits; otherwise six. Assign the first N products of Pauli operators by enumerating subsets of qubits in lexicographic order within weights 2, 3, 1, 4, cycling through Z, X, Y for each subset. Keep the same variable order during training and decoding. Use a linear Qiskit `efficient_su2` circuit, Ry and Rz rotations, two entangling repetitions, and 6q angles for q qubits.
2. Initialize angles uniformly in [−0.5, 0.5). On a noiseless local statevector, minimize a continuous surrogate with SciPy COBYLA, default options except `maxiter = 3 × number of angles`. Replace each spin by x = tanh(2.5 × expected Pauli product) and evaluate the correlation energy on x plus N × (1 − mean(x²))². N=2 uses the initialized angles. The objective reported to QOBLIB is **never** this loss.
3. Read each independently trained circuit in three bases, 512 shots per basis. Z is direct, X applies H, and Y applies S† followed by H before measurement. A correlator is the mean of +1 for even subset parity and −1 for odd. Aer uses a CPU statevector with finite-shot sampling. IBM uses the same frozen angles and actual hardware measurements; no simulator measurements enter the hardware population. See the hardware entry for job provenance.
4. The first seed uses the signs of the correlators (zero maps to +1). For each of the other 19, draw each spin independently with probability of +1 equal to (1 + clip(x, −0.95, 0.95))/2, using measured correlations in x. Repeats are allowed. The shuffled control permutes the correlator assignment with base + 2 before decoding. It reuses measurements, not extra hardware executions.

### Memetic tabu search (all entries)

Maintain a population of 20, scoring all starts. For odd N, initialize a second population by normalizing the center spin to +1 through global sign inversion and reflecting the left half across the center with alternating signs. Alternate general and restricted generations; in the restricted population operate on the left half and flip mirrored pairs together. Insert eligible restricted offspring into the unrestricted population as well. This is a search heuristic, **not** a claim that a skew-symmetric optimum always exists. Even lengths use only unrestricted moves.

The first 40 generations visit population slots in order. Subsequently, generate a random immigrant with probability 1/8. Otherwise select two parents by independent two-member tournaments, use one-point crossover with probability 0.9 when possible, and mutate with probability 1/d per variable, where d is the active dimension. Improve each child with tabu search. Scan all moves and minimize resulting energy, breaking ties uniformly. Forbid a move at step t until step t + min(d, max(2, floor(d/10)) + U{0,…,4}), unless it improves the child's incumbent. Allow max(12, floor(d/2)) + U{0,…,max(12,d)−1} steps; stop a walk if no move is eligible. Track the best string separately. A distinct offspring replaces the worse of two random members. Stop the search early only at floor(N/2), the bound from the parity of each lag sum. Recompute complete integer energies for every improved incumbent.

## Timing and interpretation

Report average wall seconds per trial excluding imports, compilation, queueing, file I/O and reference comparison. Include the full measured training stage in each hybrid trial, even though angles are shared between hardware and simulator comparisons. CPU fields are wall times in CPU stages, not cumulative core-seconds. The hardware entry accounts separately for reported QPU usage and allocated job-active wall time. Active job intervals may overlap. Do not sum them to estimate elapsed campaign time. Time series use that allocation before the first CPU search incumbent. They are not per-shot timestamps.

The complete campaigns ran on 17 December 2026. The experimental unit is one trial with one population and one search, not an individual quantum shot. A small four- or six-qubit circuit can also be simulated economically. The purpose is to compare starting populations and solution quality, not to demonstrate a quantum speedup.

## Sources

- [QOBLIB definition](https://doi.org/10.1038/s43588-026-00991-1) and [reference energies at the benchmark revision](https://github.com/ZIB-AOPT/QOBLIB/blob/55384509a610f040bea517a6c16079ce5c4edf0d/02-labs/solutions/README.md). The supporting `reference.csv` extracts instance, energy and status from ZIB-AOPT/QOBLIB, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- [Packebusch and Mertens, Low autocorrelation binary sequences](https://arxiv.org/abs/1512.02475), for the problem and symmetry restrictions.
- [Sciorilli et al., A competitive NISQ and qubit-efficient solver for the LABS problem](https://arxiv.org/abs/2506.17391), for PCE on LABS. The circuit, loss, rounding and search protocol here are implementation choices, not a replication of the paper's performance claims.
- [Shaydulin et al.](https://doi.org/10.1126/sciadv.adm6761), for LABS quantum benchmarking and the classical memetic tabu comparison.
