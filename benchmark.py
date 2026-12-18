"""Reference-blind LABS solvers. No cloud or leaderboard access."""
import ctypes as ct
import hashlib
import json
import os
import platform
import subprocess
import sys
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path
from time import perf_counter as clock

import numpy as np

ROOT = Path(__file__).resolve().parent
PILOT = (10, 13, 20, 27, 40, 53, 66, 67, 83, 100)
BASES = 'ZXY'
POP = 20


def scope(text):
    if text == 'all': return list(range(2, 101))
    if text == 'pilot': return list(PILOT)
    if text == 'rest': return [n for n in range(2, 101) if n not in PILOT]
    ns = sorted(set(map(int, text.split(','))))
    if not ns or min(ns) < 2 or max(ns) > 100:
        raise ValueError('Expected LABS lengths 2..100')
    return ns


def save(path, data):
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix(f'.{os.getpid()}.tmp')
    tmp.write_text(json.dumps(data, indent=1, allow_nan=False) + '\n')
    tmp.replace(path)


def load(path):
    return json.loads(Path(path).read_text())


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


def environment():
    cpu, ram = platform.processor(), None
    if sys.platform == 'darwin':
        cpu = subprocess.check_output(['sysctl','-n','machdep.cpu.brand_string'], text=True).strip()
        ram = int(subprocess.check_output(['sysctl','-n','hw.memsize']))
    elif Path('/proc/cpuinfo').exists():
        cpu = next((s.split(':')[-1].strip() for s in Path('/proc/cpuinfo').read_text().splitlines()
                    if 'model name' in s), cpu)
        ram = os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES')
    return dict(cpu=cpu, ram_bytes=ram, os=platform.platform(), cores=os.cpu_count(),
                python=platform.python_version(), compiler=subprocess.check_output(
                    [os.environ.get('CXX','c++'),'--version'], text=True).splitlines()[0],
                packages={k:version(k) for k in ('numpy','scipy','qiskit','qiskit-aer','qiskit-ibm-runtime')},
                sources={k:hashlib.sha256((ROOT/k).read_bytes()).hexdigest()
                         for k in ('benchmark.py','mts.cpp','run.py','Makefile')})


def energy(spins):
    s = np.asarray(spins, dtype=np.int64)
    c = np.correlate(s, s, 'full')[len(s):]
    return int(c @ c)


@lru_cache(maxsize=1)
def engine():
    so = ROOT/'build/mts.so'
    if not so.exists() or so.stat().st_mtime < (ROOT/'mts.cpp').stat().st_mtime:
        raise RuntimeError('Run make to build the current MTS solver')
    f = ct.CDLL(str(so)).labs_search
    ints = np.ctypeslib.ndpointer(dtype=np.int32, flags='C_CONTIGUOUS')
    doubles = np.ctypeslib.ndpointer(dtype=np.float64, flags='C_CONTIGUOUS')
    f.argtypes = [ct.c_int, ints, ct.c_int, ct.c_uint64, ct.c_int, ints, doubles, ints, ct.c_int]
    f.restype = ct.c_int
    return f


def refine(n, population, seed, generations, mixed=True):
    if not 2 <= n <= 100 or np.shape(population) != (POP,n) or not np.isin(population, [-1,1]).all():
        raise ValueError('Expected twenty complete binary spin sequences')
    p = np.ascontiguousarray(population, dtype=np.int32)
    out = np.empty(n, dtype=np.int32)
    times, es = np.empty(4096), np.empty(4096, dtype=np.int32)
    size = engine()(n,p,generations,seed,int(mixed and n%2),out,times,es,len(es))
    if not 0 < size <= len(es) or energy(out) != es[size-1]:
        raise RuntimeError('MTS incumbent failed independent energy check')
    return ''.join('1' if x==1 else '0' for x in out), [(float(t),int(e)) for t,e in zip(times[:size],es[:size])]


def trial_seed(n, r):
    return 20261217 + n*100000 + r*10


def trial(n, r, generations, method, features=None, overhead=0., qpu=0., job=None):
    """Compare matched refinement budgets. The clock starts before seed decoding."""
    begin = clock()
    seed = trial_seed(n,r)
    rng = np.random.default_rng(seed+1)
    if method == 'mts':
        pop = rng.choice([-1,1], (POP,n))
    else:
        if np.shape(features)!=(n,) or not np.isfinite(features).all():
            raise ValueError('Missing PCE readout')
        values = np.array(features)
        if method == 'shuffled':
            values = np.random.default_rng(seed+2).permutation(values)
        elif method not in ('aer','hardware'):
            raise ValueError(method)
        # Hard rounding plus 19 stochastic draws; duplicates allowed on tiny instances.
        prob = (1+np.clip(np.tanh(2.5*values),-.95,.95))/2
        pop = np.where(rng.random((POP,n))<prob,1,-1)
        pop[0] = np.where(values>=0,1,-1)
    seed_e = [energy(x) for x in pop]
    base = overhead + qpu + clock()-begin
    bits, improvements = refine(n,pop,seed+3,generations)
    cpu = overhead + (clock()-begin)
    trace = [{'Time':base+t,'Incumbent':e} for t,e in improvements]
    total = max(cpu+qpu,trace[-1]['Time'])
    tts = trace[-1]['Time']
    trace.append({'Time':total,'Incumbent':trace[-1]['Incumbent']})
    return dict(n=n,run=r,seed=seed,method=method,generations=generations,solution=bits,
                energy=trace[-1]['Incumbent'],first_seed=seed_e[0],best_seed=min(seed_e),
                total=total,cpu=cpu,qpu=qpu,tts=tts,trace=trace,job=job)


def encoding(n):
    from itertools import combinations
    # Each same-axis Pauli product belongs to one of three readout bases.
    q = 4 if n<=45 else 6
    ops = [(b, subset) for w in (2,3,1,4) for subset in combinations(range(q),w) for b in BASES][:n]
    if len(ops)!=n: raise ValueError('Insufficient correlators')
    return q, ops


def ansatz(q):
    from qiskit.circuit.library import efficient_su2
    return efficient_su2(q, su2_gates=['ry','rz'], entanglement='linear', reps=2)


def train(n,r):
    """Train one six- or four-qubit circuit, never an exponential N-spin state."""
    from qiskit.quantum_info import Statevector
    from scipy.optimize import minimize
    start = clock()
    q, ops = encoding(n)
    circuit = ansatz(q)
    # Precompute the action of the small Pauli strings on basis index j.
    j = np.arange(1<<q)
    target, phase = [], []
    for b, subset in ops:
        mask = sum(1<<i for i in subset)
        parity = np.prod([1-2*((j>>i)&1) for i in subset],axis=0)
        target.append(j if b=='Z' else j^mask)
        phase.append(np.ones_like(j) if b=='X' else parity*(1j**len(subset) if b=='Y' else 1))
    target, phase = np.array(target), np.array(phase)
    def loss(x):
        vec = Statevector.from_instruction(circuit.assign_parameters(x)).data
        ev = (vec[target].conj()*phase*vec).sum(axis=1).real
        soft = np.tanh(2.5*ev)
        c = np.correlate(soft,soft,'full')[n:]
        return float(c@c+n*(1-np.mean(soft**2))**2)
    x0 = np.random.default_rng(trial_seed(n,r)).uniform(-.5,.5,circuit.num_parameters)
    # N=2 has constant discrete energy; do not tune it against a proxy.
    if n==2:
        x, calls = x0,0
    else:
        res = minimize(loss,x0,method='COBYLA',options={'maxiter':3*len(x0)})
        if not np.isfinite(res.fun) or not np.isfinite(res.x).all() or res.status not in (0,1,3):
            raise RuntimeError(str(res.message))
        x,calls = res.x,res.nfev
    return dict(n=n,run=r,seed=trial_seed(n,r),q=q,angles=x.tolist(),evals=int(calls),train=clock()-start)


def readout(q,angles=None):
    circuit = ansatz(q)
    if angles is not None: circuit = circuit.assign_parameters(angles)
    bases = []
    for b in BASES:
        qc = circuit.copy()
        if b=='Y': qc.sdg(range(q))
        if b!='Z': qc.h(range(q))
        qc.measure_all()
        bases.append(qc)
    return bases


def decode(n,counts,shots):
    q, ops = encoding(n)
    if len(counts)!=3: raise ValueError('Expected Z, X, Y histograms')
    for hist in counts:
        if sum(hist.values())!=shots or any(len(k)!=q or set(k)-set('01') or v<=0 for k,v in hist.items()):
            raise ValueError('Invalid readout')
    result=[]
    for b,subset in ops:
        mask=sum(1<<i for i in subset)
        hist=counts[BASES.index(b)]
        result.append(sum(freq*(-1)**((int(k,2)&mask).bit_count()) for k,freq in hist.items())/shots)
    return result


def simulate(plan,shots):
    from qiskit_aer import AerSimulator
    start=clock()
    circuits=readout(plan['q'],plan['angles'])
    sim=AerSimulator(method='statevector',max_parallel_threads=1)
    # Already native ry/rz/cx circuits; no compiler, account or network needed.
    result=sim.run(circuits,shots=shots,seed_simulator=plan['seed']+4).result()
    counts=result.get_counts()
    features=decode(plan['n'],counts,shots)
    return counts,features,clock()-start
