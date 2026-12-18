"""Higher-effort, classical-only submission candidate (not a matched cost control)."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
import hashlib
from pathlib import Path

from benchmark import ROOT, engine, environment, load, save, scope, trial


def solve(item):
    folder, n, cfg = item
    engine()
    for i in range(cfg['trials']):
        path = folder / f'labs{n:03d}' / f'{i:03d}.json'
        if not path.exists():
            row = trial(n, i, cfg['generations'], 'mts')
            save(path, {'results': [row]})
    return n


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--workers', type=int, default=4)
    cli.add_argument('--trials', type=int, default=5)
    cli.add_argument('--generations', type=int, default=25000)
    cli.add_argument('--out', type=Path, default=ROOT / 'artifacts/classical')
    args = cli.parse_args()
    if not 1 <= args.trials <= 1000 or min(args.workers,args.generations)<1:
        cli.error('Use 1..1000 trials and positive budgets')
    env = environment()
    env['sources']['classical.py'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    cfg = dict(workers=args.workers, trials=args.trials, generations=args.generations, environment=env)
    path = args.out / 'manifest.json'
    if path.exists():
        if load(path)['config'] != cfg: cli.error('Protocol changed; supply a fresh --out')
    else:
        if args.out.exists() and any(args.out.iterdir()): cli.error('Missing manifest')
        save(path, dict(config=cfg, created=datetime.now(timezone.utc).isoformat()))
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for n in pool.map(solve, [(args.out, n, cfg) for n in scope('all')]):
            print(f'labs{n:03d}: saved', flush=True)
