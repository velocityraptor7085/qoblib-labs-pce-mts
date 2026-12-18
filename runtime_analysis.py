"""Read archived LABS measurements; compare common energy targets. Never contacts IBM."""
import argparse
import csv
from collections import defaultdict
from datetime import datetime
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import fmean, median
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
BASE = 'https://zib-aopt.github.io/QOBLIB/data/problems/02/'
SNAPSHOT = {  # Public results site, built 2026-11-10 (d50de5a4153261a0f1e0d184b38b11537f3c2fef)
    'instance_submissions': '565975588cd89ca8698b637b41f1457b9261a906152ea34a6beaacf98eea721f',
    'time_series': '08b9aec91b978444c0679a74f5c6e9575c91e095a56050c56aa98572b4815a02',
}
GAPS = (0, 10, 25, 50)


def load(path):
    return json.loads(path.read_bytes())


def public(name, path):
    if path:
        raw = path.read_bytes()
    else:
        with urlopen(BASE + name + '.json', timeout=90) as response:
            raw = response.read()
    if sha256(raw).hexdigest() != SNAPSHOT[name]:
        raise ValueError(f'{name} changed. Supply the pinned source or re-audit before updating the report.')
    return json.loads(raw)['entries']


def write(path, rows):
    with path.open('x', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def measure(n, ref, method, source, runs, total, best, traces, tts=None, qpu=None):
    if not (total > 0 and best > 0 and math.isfinite(total)):
        raise ValueError((method, n, 'invalid total or energy'))
    for tr in traces:
        if not tr or any(t < 0 or e <= 0 or not math.isfinite(t+e) for t, e in tr):
            raise ValueError((method, n, 'invalid trace'))
        if any(t2 < t or e2 > e for (t,e),(t2,e2) in zip(tr,tr[1:])):
            raise ValueError((method, n, 'trace is not monotone'))
    if traces and min(tr[-1][1] for tr in traces) != best:
        raise ValueError((method, n, 'trace minimum does not match summary'))
    row = dict(n=n, method=method, source=source, reference=ref, best=int(best),
               best_ratio=ref/best, reported_runs=runs, time_series=len(traces),
               total_s=total, own_tts_s=tts, qpu_s=qpu)
    for pct in GAPS:
        # No interpolation. Infinity ranks misses last; never replace them with zero or runtime.
        target = ref * (100+pct) // 100
        first = sorted(next((t for t,e in tr if e <= target), math.inf) for tr in traces)
        row[f'limit_{pct}'] = target
        row[f'hits_{pct}'] = sum(map(math.isfinite,first)) if first else None
        row[f'hits_2s_{pct}'] = sum(t <= 2 for t in first) if first else None
        # First recorded time by which at least half the trajectories have succeeded.
        halfway = first[(len(first)-1)//2] if first else math.inf
        row[f't50_{pct}_s'] = halfway if math.isfinite(halfway) else None
    return row


def external(refs, submissions, series):
    for n,ref in refs.items():
        instance = f'labs{n:03d}'
        for sub in submissions[instance]:
            source = sub['_source_dir']
            label = source.split('_')[1]
            if label == 'QAOA':
                label += ' ' + sub['remarks'].split(';')[0]
            curves = series.get(instance+'::'+sub['_source_file'], [])
            yield measure(n, ref, label, source, int(sub['n_runs']), float(sub['runtime_total']),
                          sub['value'], curves, sub['time_to_solution'], sub['runtime_qpu'])


def local(refs):
    archive = ROOT/'artifacts'
    cfg = load(archive/'local/manifest.json')['config']
    for n,ref in refs.items():
        groups = defaultdict(list)
        name = f'labs{n:03d}'
        group, = [p for p in ['ibm-pilot','ibm-rest'] if (archive/p/name).is_dir()]
        for r in range(cfg['trials']):
            key = f'{name}/{r:03d}.json'
            unseeded = load(archive/'classical'/key)['results'][0]
            groups['MTS25'].append(unseeded)
            sim = load(archive/'local'/key)
            hardware = load(archive/group/key)
            if sim['plan'] != hardware['plan']:
                raise ValueError('Training mismatch')
            groups['IBM'].append(hardware['results'][0])
            for v in sim['results']:
                groups[{'mts':'MTS5','aer':'Aer','shuffled':'PermutedAer'}[v['method']]].append(v)
        groups['TimeControl'] = load(archive/'longer'/f'{name}.json')
        for label,records in groups.items():
            if sorted((x['n'],x['run']) for x in records) != [(n,r) for r in range(5)]:
                raise ValueError((label,n,'expected 5 runs'))
            traces = [[(point['Time'],point['Incumbent']) for point in r['trace']] for r in records]
            if any(t[-1][1] != r['energy'] or t[-1][0]!=r['total'] or
                   next(x for x,e in t if e==r['energy'])!=r['tts'] for t,r in zip(traces,records)):
                raise ValueError((label,n,'final energy or timestamp mismatch'))
            yield measure(n,ref,label,'local',len(records),fmean(r['total'] for r in records),
                          min(r['energy'] for r in records),traces,fmean(r['tts'] for r in records),
                          fmean(r['qpu'] for r in records))


def grouped(data):
    by_method = defaultdict(dict)
    for r in data:
        if r['n'] in by_method[r['method']]: raise ValueError('Duplicate instance')
        by_method[r['method']][r['n']] = r
    return by_method


def summarize(methods):
    for method,rows in methods.items():
        for lo,hi in ((2,100),(2,40),(41,66),(67,100)):
            subset = [v for n,v in rows.items() if lo<=n<=hi]
            if not subset: continue
            out = dict(method=method,length_range=f'{lo}-{hi}',lengths=len(subset),
                       matched=sum(r['best']==r['reference'] for r in subset),
                       mean_ratio=fmean(r['best_ratio'] for r in subset),
                       mean_total_s=fmean(r['total_s'] for r in subset),
                       median_total_s=median(r['total_s'] for r in subset),
                       traced=sum(r['time_series']>0 for r in subset))
            for pct in GAPS:
                key = f't50_{pct}_s'
                vals = [r[key] for r in subset if r[key] is not None]
                out[f'reached_{pct}'] = len(vals)
                out[f'within_2s_{pct}'] = sum(t<=2 for t in vals)
                out[f'median_when_reached_{pct}_s'] = median(vals) if vals else None
            yield out


def paired(methods):
    for ours in ('IBM','Aer','MTS5','MTS25'):
        for other in ('MTS5','MTS25','Aer','Quicopt','PDBOspin','PDBO','dSB','MIP','Abs2'):
            if ours == other: continue
            for lo,hi in ((2,100),(67,100)):
                pairs = [(methods[ours][n],methods[other][n]) for n in range(lo,hi+1)]
                out = dict(ours=ours,other=other,length_range=f'{lo}-{hi}',lengths=len(pairs),
                           shorter_total=sum(a['total_s']<b['total_s'] for a,b in pairs),
                           shorter_and_no_worse_best=sum(a['total_s']<b['total_s'] and a['best']<=b['best'] for a,b in pairs))
                for pct in GAPS:
                    k = f't50_{pct}_s'
                    comparable = [(a[k],b[k]) for a,b in pairs if a['time_series'] and b['time_series']]
                    both = [(x,y) for x,y in comparable if x is not None and y is not None]
                    out[f'both_traced_{pct}'] = len(comparable)
                    out[f'ours_only_{pct}'] = sum(x is not None and y is None for x,y in comparable)
                    out[f'other_only_{pct}'] = sum(y is not None and x is None for x,y in comparable)
                    out[f'both_reached_{pct}'] = len(both)
                    out[f'ours_faster_{pct}'] = sum(x<y for x,y in both)
                    out[f'other_faster_{pct}'] = sum(y<x for x,y in both)
                    out[f'ours_median_{pct}_s'] = median(x for x,y in both) if both else None
                    out[f'other_median_{pct}_s'] = median(y for x,y in both) if both else None
                yield out


def stages():
    for phase in ('pilot','rest'):
        folder = ROOT/'artifacts'/f'ibm-{phase}'
        plan = load(folder/'plan.json')
        for i,chunk in enumerate(plan['chunks']):
            data=load(folder/f'samples-{i}.json')
            stamps = data['timestamps']
            active=(datetime.fromisoformat(stamps['finished'].replace('Z','+00:00'))-
                    datetime.fromisoformat(stamps['running'].replace('Z','+00:00'))).total_seconds()
            for spec in chunk:
                item=load(folder/f"labs{spec['n']:03d}"/f"{spec['run']:03d}.json")
                r, = item['results']
                if (r['job']!=data['job'] or item['plan']!=spec or
                    not math.isclose(r['total'],r['cpu']+active/len(chunk),abs_tol=1e-6) or
                    not math.isclose(r['qpu'],data['qpu']/len(chunk),abs_tol=1e-6)):
                    raise ValueError('Time allocation mismatch')
                yield dict(n=r['n'],trial=r['run'],phase=phase,job=r['job'],q=spec['q'],
                           train_s=spec['train'],active_alloc_s=active/len(chunk),
                           decode_refine_s=r['cpu']-spec['train'],qpu_alloc_s=r['qpu'],
                           total_s=r['total'],own_tts_s=r['tts'],initial=r['first_seed'],
                           population_best=r['best_seed'],final=r['energy'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--submissions',type=Path,help='Optional pinned instance_submissions.json')
    p.add_argument('--series',type=Path,help='Optional pinned time_series.json')
    p.add_argument('--out',type=Path,required=True,help='Fresh output directory')
    args=p.parse_args()
    with (ROOT/'reference.csv').open() as f:
        refs={int(r['instance'][-3:]):int(r['energy']) for r in csv.DictReader(f)}
    if set(refs)!=set(range(2,101)): raise ValueError('Reference lengths')
    entries = list(local(refs)) + list(external(refs,public('instance_submissions',args.submissions),
                                                 public('time_series',args.series)))
    by_method=grouped(entries)
    jobs=list(stages())
    if len(jobs)!=495: raise ValueError('Hardware trial count')
    args.out.mkdir(parents=True,exist_ok=False)
    for name,rows in [('per-length',entries),('summary',list(summarize(by_method))),
                      ('paired',list(paired(by_method))),('hardware-stages',jobs)]:
        write(args.out/(name+'.csv'),rows)
        print(name,len(rows))
