"""Combine the four measured LABS campaigns for local review. No network or PR operations."""
import argparse
import csv
from datetime import date
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from prepare_submission import (SOURCES, UPSTREAM, archive, checks, identity_from,
                                package_method, require, sha, validate, write_pr)

sys.path.insert(0, str(ROOT / 'passive-suite'))
from package import instance
from analyze import DATA, load_trial, manifest, mode, read


def passive_entry(work, meta, disclosure, draft):
    day = date.today()
    name = f"{day:%Y%m%d}_PassiveMTS_{meta['slug']}" + ('-DRAFT' if draft else '')
    rel = Path('02-labs/submissions') / name
    dest = work / 'QOBLIB' / rel
    env = manifest(DATA)['environment']
    with (ROOT/'template.csv').open() as stream:
        header = next(csv.reader(stream))
    scores = ROOT/'passive-suite/results/lengths.csv'
    rows = read(scores)
    require(len(rows) == 99, 'Incomplete PassiveMTS summary')
    for n, result in enumerate(rows, 2):
        # For unchanged lengths only direct records exist. No best-of-arm selection.
        trials = [load_trial(DATA, n, i, mode(n)) for i in range(10)]
        values = [x['energy'] for x in trials]
        require(n == int(result['n']) and int(result['passive_best']) == min(values)
                and int(result['passive_hits']) == values.count(int(result['reference'])),
                f'Inconsistent PassiveMTS scores at {n}')
        instance(dest, n, trials, meta, env, day, meta['reference'], header)
    shutil.copyfile(scores, work/'passive-results.csv')
    summary = (f"{sum(int(r['passive_hits'])>0 for r in rows)}/99 lengths matched the reference at least once; "
               f"{sum(int(r['passive_hits']) for r in rows)}/990 individual hits. No optimality proof.")
    text = '# Passive bidirectional MTS for LABS\n\n'
    if draft:
        text += '**Named review copy. Human sign-off required before submission.**\n\n'
    text += (f"{meta['author']} · {meta['affiliation']} · [Reproduction materials]({meta['reference']})\n\n"
             f"{summary}\n\nEnvironment: {env['cpu']}, {env['cores']} logical CPUs, "
             f"{env['ram_bytes']/2**30:g} GiB, {env['os']}, {env['compiler']} (-O3, C++17), "
             f"Python {env['python']}, NumPy {env['packages']['numpy']}.\n\n")
    text += (ROOT/'passive-suite/METHOD.md').read_text()
    (dest/'README.md').write_text(text + '\n## AI disclosure\n\n' + disclosure + '\n')
    return rel.as_posix(), summary, disclosure


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out', required=True, type=Path)
    cli.add_argument('--identity', required=True, type=Path)
    cli.add_argument('--checker', required=True, type=Path)
    cli.add_argument('--binary', required=True, type=Path)
    cli.add_argument('--final', action='store_true', help='Require explicit human sign-off in the identity file')
    args = cli.parse_args()
    if args.out.exists():
        cli.error('Use a new --out path. Existing exports are never replaced.')
    meta = identity_from(args.identity, preview=not args.final)
    require('ef09efa8937db0e9fb1a5896f802b11e861a01ce' not in meta['reference'],
            'The original release lacks PassiveMTS. Use a stable reference for all four methods.')
    jobs = checks()
    args.out.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        work = Path(tmp)/'kit'
        entries = [package_method(work, m, meta, jobs) for m in SOURCES]
        entries.append(passive_entry(work, meta, entries[0][2], not args.final))
        write_pr(work, entries, meta)
        tree = work/'QOBLIB'
        files = sorted(f for f in tree.rglob('*') if f.is_file())
        require(len(files) == 3271, 'Unexpected file count')
        for rel, _, disclosure in entries:
            folder = tree/rel
            require(disclosure in (folder/'README.md').read_text(), 'Missing AI disclosure')
            for n in range(2,101):
                inst = f'labs{n:03d}'
                row, = read(folder/inst/f'{inst}_summary.csv')
                require(row['Reference'] == meta['reference'] and row['Submitter'] == meta['author']
                        and row['Affiliation'] == meta['affiliation'] and row['Optimality Bound'] == 'N/A'
                        and int(row['# Runs']) == (10 if '_PassiveMTS_' in rel else 5), rel)
        validate(tree, args.checker, args.binary)
        archive(work/'QOBLIB.zip', [(f,f.relative_to(tree).as_posix()) for f in files])
        status = ('Final local files; complete the PR checklist yourself.' if args.final else
                  'REVIEW COPY. Do not upload draft folders. After human review, regenerate with --final.')
        overview = ['# QOBLIB LABS · four entries', '', status, '',
                    'Suggested title: `[02-labs] Add IBM and Aer PCE hybrids, MixedMTS and PassiveMTS for all 99 lengths`', '',
                    f"[Public code and measurements]({meta['reference']})", '']
        for rel, summary, _ in entries:
            overview.append(f'- [{rel}](QOBLIB/{rel}/README.md): {summary}')
        overview += ['', '396 instance summaries and 2,475 numbered solution energies checked locally.',
                     f'Protocol baseline: ZIB-AOPT/QOBLIB at `{UPSTREAM}`.',
                     f'Validator SHA-256: `{sha(args.checker)}`; checker binary SHA-256: `{sha(args.binary)}`.', '',
                     'Copy only the four submission directories from QOBLIB/ or the equivalent ZIP to a fork. '
                     'Run VALIDATE.txt commands there. A named person must open the PR. Review PR-BODY.md before use.']
        (work/'README.md').write_text('\n'.join(overview)+'\n')
        (work/'SHA256SUMS').write_text(f"{sha(work/'QOBLIB.zip')}  QOBLIB.zip\n")
        work.rename(args.out)
    print(args.out, status)


if __name__ == '__main__':
    main()
