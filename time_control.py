"""Sensitivity analysis, not a submitted solver. Calibrate from timings only."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key]='1'
import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import fmean,median
from benchmark import ROOT, engine, load, save, scope, trial


def control(arg):
    path,out,n,cfg=arg
    engine()
    runs=[load(path/f'labs{n:03d}/{i:03d}.json')['results'] for i in range(cfg['trials'])]
    def arm(name): return [next(row for row in rows if row['method']==name) for rows in runs]
    def cost(rows): return fmean(row['total'] for row in rows)
    baseline,pce=arm('mts'),arm('aer')
    # Early exits at the parity bound can make the timing ratio arbitrarily large.
    factor=min(10,max(1,cost(pce)/cost(baseline)))
    budget=round(cfg['generations']*factor)
    longer=[trial(n,i,budget,'mts') for i in range(len(runs))]
    save(out/f'labs{n:03d}.json',longer)
    def stats(rows):
        es=[row['energy'] for row in rows]
        return [min(es),median(es),cost(rows)]
    return [n,budget,*stats(longer),*stats(pce)]

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--input',type=Path,default=ROOT/'artifacts/local')
    cli.add_argument('--out',type=Path,default=ROOT/'artifacts/longer')
    args=cli.parse_args()
    cfg=load(args.input/'manifest.json')['config']
    args.out.mkdir(exist_ok=False,parents=True)
    with ProcessPoolExecutor(max_workers=cfg['workers']) as pool:
        rows=list(pool.map(control,[(args.input,args.out,n,cfg) for n in scope('all')]))
    with (args.out/'comparison.csv').open('x',newline='') as f:
        w=csv.writer(f,lineterminator='\n');w.writerow(['N','generations','mts_best','mts_median','mts_mean_s','aer_best','aer_median','aer_mean_s']);w.writerows(rows)
    for field,index in [('best',2),('median',3)]:
        gaps=[r[index+3]-r[index] for r in rows]
        print(field,'PCE wins/ties/losses:', sum(d<0 for d in gaps),gaps.count(0),sum(d>0 for d in gaps))
    print('Mean seconds/trial, extended MTS vs PCE:', fmean(r[4] for r in rows),fmean(r[7] for r in rows))
