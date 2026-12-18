"""Prepare immutable PCE parameters, local samples and matched classical baselines."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS','RAYON_NUM_THREADS'):
    os.environ[key]='1'
import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from benchmark import ROOT, engine, environment, load, save, scope, simulate, train, trial


def execute(args):
    dest,n,config = args
    engine()
    for r in range(config['trials']):
        path = dest / f'labs{n:03d}' / f'{r:03d}.json'
        if path.exists(): continue
        budget=config['generations']
        base = trial(n,r,budget,'mts')
        plan = train(n,r)
        counts,features,seconds = simulate(plan,config['shots'])
        results = [base]+[trial(n,r,budget,method,features,plan['train']+seconds)
                          for method in ('aer','shuffled')]
        save(path,dict(plan=plan,counts=counts,readout=seconds,results=results))
    return n


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--scope',default='pilot',help='pilot, rest, all, or comma-separated lengths')
    cli.add_argument('--trials',type=int,default=5)
    cli.add_argument('--generations',type=int,default=5000)
    cli.add_argument('--shots',type=int,default=512,help='shots per basis per trial')
    cli.add_argument('--workers',type=int,default=1)
    cli.add_argument('--out',type=Path,default=ROOT/'artifacts/local')
    args=cli.parse_args()
    if not 1<=args.trials<=1000 or min(args.shots,args.workers,args.generations)<1:
        cli.error('require 1..1000 trials and positive budgets')
    ns=scope(args.scope)
    config=dict(trials=args.trials,shots=args.shots,generations=args.generations,workers=args.workers,
                environment=environment())
    manifest=args.out/'manifest.json'
    if manifest.exists():
        if load(manifest)['config']!=config:
            cli.error('Protocol, sources or environment changed; supply a new --out directory')
    else:
        if args.out.exists() and any(args.out.iterdir()): cli.error('Missing manifest in non-empty directory')
        save(manifest,dict(created=datetime.now(timezone.utc).isoformat(),config=config))
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for n in pool.map(execute,[(args.out,n,config) for n in ns]):
            print(f'labs{n:03d}: {args.trials} trials saved',flush=True)

if __name__=='__main__': main()
