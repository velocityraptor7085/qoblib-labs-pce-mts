"""Frozen CPU confirmation. Only measured candidate runs enter the fourth draft."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT/'transfer-aware'))
import experiment as ta
from experiment import bench, np

OUT = ROOT/'artifacts/passive-suite'
TRIALS = 10
WORKERS = 8
SLOT = 20


def direct(n, slot):
    seed = 910000000 + 10000*n + 100*slot
    start = perf_counter()
    population = np.random.default_rng(seed).choice([-1, 1], (bench.POP,n))
    setup = perf_counter()-start
    solution, history = bench.refine(n, population, seed+1, 25000, mixed=True)
    total = perf_counter()-start
    return dict(n=n, run=slot, arm='direct', seed=seed, total=total, setup=setup,
                solution=solution, energy=history[-1][1], trace=[(setup+t,e) for t,e in history])


def run_length(item):
    out,n = item
    bench.engine()
    ta.engine()
    arms = ['direct','final','passive'] if n in ta.LENGTHS else ['direct']
    for i in range(TRIALS):
        offset = (n//2+i)%len(arms)
        records = {}
        for arm in arms[offset:]+arms[:offset]:
            path = out/f'labs{n:03d}'/f'{i}-{arm}.json'
            if not path.exists():
                row = direct(n,SLOT+i) if arm=='direct' else ta.solve(n,SLOT+i,arm)
                bench.save(path,row)
            records[arm] = bench.load(path)
        if 'passive' in records:
            for f,p in zip(records['final']['donors'], records['passive']['donors'], strict=True):
                if f['donor']!=p['key_winner'] or p['edit']>f['edit']:
                    raise RuntimeError(f'Donor control diverged at {n}, trial {i}')
    return n


def config():
    inputs = [Path(__file__),HERE/'PROTOCOL.md',ROOT/'transfer-aware/experiment.py',
              ROOT/'transfer-aware/target.cpp',ROOT/'endpoint-transfer/run.py',
              ROOT/'build/mts.so',ROOT/'build/target.so']
    return dict(workers=WORKERS,trials=TRIALS,first_slot=SLOT,environment=bench.environment(),
                files={str(f.relative_to(ROOT)):sha256(f.read_bytes()).hexdigest() for f in inputs})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=OUT)
    args = parser.parse_args()
    bench.engine()
    ta.engine()
    cfg = config()
    manifest = args.out/'manifest.json'
    if manifest.exists():
        if bench.load(manifest)['config']!=cfg:
            parser.error('Incompatible archived run. Use a fresh --out.')
    else:
        if args.out.exists() and any(args.out.iterdir()): parser.error('Missing manifest')
        bench.save(manifest,dict(created=datetime.now(timezone.utc).isoformat(),config=cfg))
    with ProcessPoolExecutor(max_workers=WORKERS) as pool:
        for n in pool.map(run_length,[(args.out,n) for n in range(100,1,-1)]):
            print(f'labs{n:03d} complete',flush=True)

if __name__=='__main__': main()
