"""Run the pre-specified endpoint experiment. No hardware, targets or previous solutions."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import os
from pathlib import Path
import sys
from time import perf_counter as now

for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS'):
    os.environ[name] = '1'

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import benchmark as bench

METHODS = ('direct', 'single', 'multi', 'bidirectional')
TRIALS = 5
DEFAULT_OUT = bench.ROOT / 'artifacts/endpoint-transfer'


def effective(n, method):
    if not 2 <= n <= 100 or method not in METHODS:
        raise ValueError((n, method))
    if n <= 40 or n % 2:
        return 'direct'
    if n == 100 and method == 'bidirectional':
        return 'multi'
    return method


def schedule(n, method):
    method = effective(n, method)
    if method == 'direct':
        return [], 25000
    if method == 'single':
        return [(n - 1, 15000)], 10000
    donors = [(n + 1 if method == 'bidirectional' and j % 2 else n - 1, 3000)
              for j in range(8)]
    return donors, 1000


def edits(bits, n, interior=False):
    if len(bits) == n - 1:
        positions = range(n) if interior else (0, n - 1)
        return {bits[:i] + sign + bits[i:] for i in positions for sign in '01'}
    if len(bits) == n + 1 and not interior:
        return {bits[1:], bits[:-1]}
    raise ValueError('Expected an adjacent odd length')


def spins(bits):
    return 2 * (np.frombuffer(bits.encode('ascii'), dtype=np.uint8).astype(np.int32) - 48) - 1


def solve(n, r, method):
    method = effective(n, method)
    donors, remaining = schedule(n, method)
    seed = 2026121900 + 10000*n + 100*r
    start = now()
    initial = np.random.default_rng(seed).choice([-1,1], (bench.POP,n))
    selection_rng = np.random.default_rng(seed+2)
    trace, records, candidates = [], [], {}
    best = None
    for j, (size, cap) in enumerate(donors):
        sub_seed = seed+10+2*j
        before = now()
        population = np.random.default_rng(sub_seed).choice([-1,1], (bench.POP,size))
        donor, history = bench.refine(size,population,sub_seed+1,cap,mixed=True)
        finished = now()
        # Sorting removes any dependence on process-specific Python string hashing.
        batch = sorted(edits(donor,n,interior=(method=='single')))
        for bits in batch:
            if bits not in candidates:
                e = bench.energy(spins(bits))
                candidates[bits] = (e,selection_rng.random())
                if best is None or e < best:
                    best = e
                    trace.append((now()-start,e))
        records.append(dict(bits=donor, energy=history[-1][1], cap=cap, seed=sub_seed,
                            seconds=finished-before, best_so_far=best))
    if candidates:
        elite = sorted(candidates,key=candidates.get)[:bench.POP]
        initial[:len(elite)] = [spins(bits) for bits in elite]
    setup = now()-start
    solution, improvements = bench.refine(n,initial,seed+1,remaining,mixed=True)
    total = now()-start
    for elapsed, e in improvements:
        if not trace or e < trace[-1][1]:
            trace.append((setup+elapsed,e))
    if trace[-1][1]!=improvements[-1][1]:
        raise RuntimeError('A donor incumbent was lost')
    return dict(n=n,run=r,seed=seed,method=method,donors=records,distinct=len(candidates),
                before_polish=best,target_cap=remaining,setup=setup,total=total,
                solution=solution,energy=trace[-1][1],trace=trace)


def run_length(task):
    folder, n = task
    bench.engine()
    methods = list(dict.fromkeys(effective(n,m) for m in METHODS))
    for r in range(TRIALS):
        shift = (n//2+r) % len(methods)
        for m in methods[shift:] + methods[:shift]:
            dest = folder/f'labs{n:03d}'/f'{r}-{m}.json'
            if not dest.exists():
                bench.save(dest,solve(n,r,m))
    return n


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out',type=Path,default=DEFAULT_OUT)
    cli.add_argument('--workers',type=int,default=8)
    args=cli.parse_args()
    bench.engine()
    manifest=dict(workers=args.workers,trials=TRIALS,env=bench.environment(),
                  hashes={x.name:sha256(x.read_bytes()).hexdigest() for x in
                          [Path(__file__),HERE/'PROTOCOL.md',bench.ROOT/'build/mts.so']})
    path=args.out/'manifest.json'
    if path.exists():
        if bench.load(path)!=manifest: cli.error('Incompatible run; use a fresh --out')
    else:
        if args.out.exists() and any(args.out.iterdir()): cli.error('Missing manifest')
        bench.save(path,manifest)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for n in pool.map(run_length,[(args.out,n) for n in range(100,1,-1)]):
            print(f'labs{n:03d}: saved',flush=True)


if __name__ == '__main__':
    main()
