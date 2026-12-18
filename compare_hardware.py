"""Offline replay of the pilot and remainder. No IBM connection or job submission."""
import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import fmean, median

from benchmark import ROOT, decode, digest, engine, load, scope, trial
from export import checked


def require(condition, message):
    if not condition:
        raise ValueError(message)


def records():
    local = ROOT / 'artifacts/local'
    config = load(local / 'manifest.json')['config']
    seen = set()
    jobs = set()
    for phase in ('pilot', 'rest'):
        folder = ROOT / 'artifacts' / f'ibm-{phase}'
        plan = load(folder / 'plan.json')
        require(plan['config'] == config and plan['shots'] == config['shots'], 'Different protocols')
        require(plan['backend'] == 'ibm_kingston' and plan['lengths'] == scope(phase), 'Wrong scope')
        print(phase, 'plan', digest(plan))
        total = 0
        seconds = 0.0
        for i, chunk in enumerate(plan['chunks']):
            samples = load(folder / f'samples-{i}.json')
            job = load(folder / f'job-{i}.json')['id']
            require(samples['job'] == job and job not in jobs, 'Job mismatch or duplicate')
            jobs.add(job)
            seconds += samples['qpu']
            print(job, len(chunk), 'trials;', samples['qpu'], 'QPU seconds')
            for spec, hist in zip(chunk, samples['counts'], strict=True):
                n, r = spec['n'], spec['run']
                require(n in plan['lengths'] and (n, r) not in seen, 'Unexpected or duplicate trial')
                seen.add((n, r))
                key = f'labs{n:03d}/{r:03d}.json'
                hw, sim = load(folder / key), load(local / key)
                require(hw['plan'] == spec == sim['plan'], 'Mismatched trained circuit')
                row, = hw['results']
                require(row['job'] == job and abs(row['qpu']*len(chunk)-samples['qpu']) < 1e-6,
                        'Inconsistent job attribution')
                features = decode(n, hist, config['shots'])
                total += sum(sum(b.values()) for b in hist)
                arms = {s['method']: checked(s, n, r, s['method'], config) for s in sim['results']}
                arms['hardware'] = checked(row, n, r, 'hardware', config)
                yield n, r, features, arms
        require(total == plan['executions'], 'Unexpected number of shots')
        print(phase, total, 'shots;', seconds, 'QPU seconds')
    require(seen == {(n,r) for n in scope('all') for r in range(config['trials'])}, 'Incomplete coverage')


def replay(item):
    n, r, features, arms = item
    engine()
    saved = arms['hardware']
    repeat = trial(n, r, saved['generations'], 'hardware', features)
    for k in ('first_seed', 'best_seed', 'solution', 'energy'):
        require(saved[k] == repeat[k], f'Cannot reproduce {k} for N={n}, trial={r}')
    # Keep shot counts, seed stream and CPU search budget fixed. Permute correlator assignments only.
    arms['hardware_shuffled'] = trial(n, r, saved['generations'], 'shuffled', features)
    return n, arms


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT/'hardware-comparison.csv')
    args = parser.parse_args()
    if args.out.exists(): parser.error('Choose a new --out path')
    with (ROOT/'reference.csv').open() as f:
        refs = {int(r['instance'][4:]):r for r in csv.DictReader(f)}
    grouped = {n:[] for n in scope('all')}
    with ProcessPoolExecutor(max_workers=4) as pool:
        for n, arms in pool.map(replay, records()):
            grouped[n].append(arms)
    methods = ('hardware', 'mts', 'aer', 'hardware_shuffled', 'shuffled')
    rows = []
    for n, trials in grouped.items():
        ref = int(refs[n]['energy'])
        row = dict(N=n, phase='pilot' if n in scope('pilot') else 'rest', reference=ref, status=refs[n]['status'])
        for m in methods:
            outcomes = [t[m]['energy'] for t in trials]
            row[m+'_best'] = min(outcomes)
            row[m+'_median'] = median(outcomes)
            row[m+'_hits'] = outcomes.count(ref)
            row[m+'_median_best_seed'] = median(t[m]['best_seed'] for t in trials)
            if m in ('hardware', 'aer', 'mts'):
                row[m+'_mean_seconds'] = round(fmean(t[m]['total'] for t in trials), 6)
        rows.append(row)
    with args.out.open('x', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    for m in methods:
        print(m, 'lengths matched:', sum(r[m+'_hits']>0 for r in rows),
              'trials matched:', sum(r[m+'_hits'] for r in rows))
        if m != 'hardware':
            gaps = [t['hardware']['energy']-t[m]['energy'] for group in grouped.values() for t in group]
            print('  hardware wins/ties/losses:', sum(x<0 for x in gaps), gaps.count(0), sum(x>0 for x in gaps))


if __name__ == '__main__':
    main()
