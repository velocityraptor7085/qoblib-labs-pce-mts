"""Paired, reference-blind comparison of endpoint objectives. CPU only."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import ctypes as ct
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import sys
from time import perf_counter as now

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT/'endpoint-transfer'))
import run as endpoint
from run import bench, np

OUT = ROOT/'artifacts/transfer-aware'
ARMS = ('final','passive','guided')
LENGTHS = range(42,101,2)
TRIALS = 5


@lru_cache(maxsize=1)
def engine():
    path = ROOT/'build/target.so'
    if not path.exists() or any(x.stat().st_mtime > path.stat().st_mtime for x in (HERE/'target.cpp', ROOT/'mts.cpp')):
        raise RuntimeError('Compile the transfer solver first')
    fn = ct.CDLL(str(path)).donor_search
    ints = np.ctypeslib.ndpointer(dtype=np.int32,flags='C_CONTIGUOUS')
    doubles = np.ctypeslib.ndpointer(dtype=np.float64,flags='C_CONTIGUOUS')
    fn.argtypes = [ct.c_int,ints,ct.c_int,ct.c_uint64,ct.c_int,ct.c_int,ints,doubles,ints,ct.c_int]
    fn.restype = ct.c_int
    return fn


def donor_walk(n, initial, cap, seed, arm):
    m = initial.shape[1]
    if initial.shape!=(bench.POP,m) or abs(m-n)!=1 or n not in LENGTHS or arm not in ARMS:
        raise ValueError('Invalid donor request')
    if arm=='final':
        winner,_ = bench.refine(m,initial,seed,cap,mixed=True)
        return winner,winner,[]
    inputs=np.ascontiguousarray(initial,dtype=np.int32)
    out=np.empty(2*m,dtype=np.int32)
    times=np.empty(4096,dtype=np.float64)
    scores=np.empty(len(times),dtype=np.int32)
    count=engine()(m,inputs,cap,seed,int(n>m),int(arm=='guided'),out,times,scores,len(times))
    if not 0<count<=len(times): raise RuntimeError('Transfer solver failed')
    bits=''.join('1' if s==1 else '0' for s in out)
    return bits[:m],bits[m:],list(zip(times[:count].tolist(),scores[:count].tolist()))


def solve(n,r,arm):
    if n not in LENGTHS or arm not in ARMS: raise ValueError('Outside protocol')
    schedule,polish=endpoint.schedule(n,'bidirectional')
    seed=910000000+10000*n+100*r
    start=now()
    initial=np.random.default_rng(seed).choice([-1,1],(bench.POP,n))
    tie_rng=np.random.default_rng(seed+2)
    candidates, trace, records = {}, [], []
    def record(t,e):
        if not trace or e<trace[-1][1]: trace.append((t,e))
    for j,(m,cap) in enumerate(schedule):
        sub=seed+10+2*j
        pop=np.random.default_rng(sub).choice([-1,1],(bench.POP,m))
        call=now()
        winner,key,log=donor_walk(n,pop,cap,sub+1,arm)
        elapsed=now()-call
        for t,e in log: record(call-start+t,e)
        options=sorted(endpoint.edits(winner,n))
        for bits in options:
            if bits not in candidates:
                cost=bench.energy(endpoint.spins(bits))
                candidates[bits]=(cost,tie_rng.random())
                record(now()-start,cost)
        edit=min(candidates[s][0] for s in options)
        if log and edit!=log[-1][1]: raise RuntimeError('Target objective mismatch')
        records.append(dict(seed=sub,donor=winner,key_winner=key,edit=edit,
                            donor_energy=bench.energy(endpoint.spins(winner)),search_s=elapsed))
    elite=sorted(candidates,key=candidates.get)[:bench.POP]
    initial[:len(elite)]=[endpoint.spins(s) for s in elite]
    before=trace[-1][1]
    setup=now()-start
    solution,improvements=bench.refine(n,initial,seed+1,polish,mixed=False)
    total=now()-start
    for t,e in improvements: record(setup+t,e)
    if trace[-1][1]!=improvements[-1][1]: raise RuntimeError('Lost target incumbent')
    return dict(n=n,run=r,arm=arm,seed=seed,donors=records,distinct=len(candidates),before=before,
                setup=setup,total=total,trace=trace,solution=solution,energy=trace[-1][1])


def run_length(args):
    dest,n=args
    bench.engine();engine()
    for r in range(TRIALS):
        k=(n//2+r)%len(ARMS)
        rows={}
        for arm in ARMS[k:]+ARMS[:k]:
            path=dest/f'labs{n:03d}'/f'{r}-{arm}.json'
            if not path.exists(): bench.save(path,solve(n,r,arm))
            rows[arm]=bench.load(path)
        for orig,control in zip(rows['final']['donors'],rows['passive']['donors'],strict=True):
            if orig['donor']!=control['key_winner'] or control['edit']>orig['edit']:
                raise RuntimeError(f'Passive control diverged at {n},{r}')
    return n


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=OUT)
    args=parser.parse_args()
    bench.engine();engine()
    inputs=(Path(__file__),HERE/'target.cpp',HERE/'PROTOCOL.md',ROOT/'endpoint-transfer/run.py',
            ROOT/'build/mts.so',ROOT/'build/target.so')
    manifest=dict(workers=8,trials=TRIALS,environment=bench.environment(),
                  files={str(f.relative_to(ROOT)):sha256(f.read_bytes()).hexdigest() for f in inputs})
    dest=args.out/'manifest.json'
    if dest.exists():
        if bench.load(dest)!=manifest: parser.error('Incompatible inputs, use fresh --out')
    else:
        if args.out.exists() and any(args.out.iterdir()): parser.error('Missing run manifest')
        bench.save(dest,manifest)
    with ProcessPoolExecutor(max_workers=8) as pool:
        for n in pool.map(run_length,[(args.out,n) for n in reversed(LENGTHS)]):
            print(f'labs{n:03d} complete',flush=True)

if __name__=='__main__': main()
