"""Package existing LABS results for human review. No solver runs, IBM access or publishing."""
import argparse
import csv
import hashlib
import math
import shutil
import statistics
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

from benchmark import ROOT, load, scope
from compare_hardware import records, require
from export import export
from validate import validate

UPSTREAM = '55384509a610f040bea517a6c16079ce5c4edf0d'
SOURCES = {
    'hardware': (['ibm-pilot', 'ibm-rest'], 5000, 'IBM Kingston readout + MTS'),
    'aer': (['local'], 5000, 'Aer readout + MTS'),
    'mts': (['classical'], 25000, 'Classical mixed MTS'),
}
CODE = ('benchmark.py', 'mts.cpp', 'Makefile', 'classical.py', 'batch.py', 'run.py',
        'export.py', 'compare_hardware.py', 'time_control.py', 'test_benchmark.py',
        'validate.py', 'prepare_submission.py', 'requirements.txt', 'template.csv',
        'reference.csv', 'METHOD.md', 'RESEARCH-BRIEF.md', 'REPRODUCE.md',
        'results.csv', 'hardware-comparison.csv', 'pilot-comparison.csv',
        'exploratory-output.txt', 'exports/ibm-full/comparison.csv')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def identity_from(path, *, preview=False):
    if not path:
        require(not preview, 'A named preview requires an identity file')
        return None
    meta = load(path)
    for k in ('author','affiliation','reference','slug','ai_tool_model'):
        value = meta[k].strip()
        if (not value or '\n' in value or '\r' in value or value[:1] in '=+-@'
                or any(t in value.lower() for t in ('draft','pending','placeholder','<','>'))):
            raise ValueError(f'Complete and check {k} before finalization')
    url = urlsplit(meta['reference'])
    require(url.scheme == 'https' and url.hostname and not url.username and not url.query,
            'Use a public HTTPS reference without credentials or query parameters')
    require(len(meta['author'].split(',')) == len(meta['affiliation'].split(',')),
            'Match the author and affiliation counts')
    if not preview:
        require(meta.get('human_reviewed') is True, 'Human sign-off is required for a final export')
    else:
        require(meta.get('human_reviewed') is False, 'Preview requires human_reviewed: false')
    return meta


def checks():
    for source in ('local', 'classical'):
        config = load(ROOT/'artifacts'/source/'manifest.json')['config']
        expected = 5000 if source=='local' else 25000
        require(config['trials']==5 and config['generations']==expected, 'Unexpected local budget')
        for name, expected_sha in config['environment']['sources'].items():
            require(name in CODE and sha(ROOT/name)==expected_sha, f'Source mismatch: {name}')
    # Checks the association of each trial with the actual fitted parameters and job histograms.
    require(sum(1 for _ in records())==495, 'Incomplete hardware campaign')
    lines = ['| Phase | IBM job ID | Qubits | Trials | Shots | QPU s | Active wall s |',
             '|---|---|---:|---:|---:|---:|---:|']
    for phase in ('pilot','rest'):
        d = ROOT/'artifacts'/f'ibm-{phase}'
        plan = load(d/'plan.json')
        require(plan['shots']==512 and plan['trials']==5, 'Unexpected hardware budget')
        for i,chunk in enumerate(plan['chunks']):
            s = load(d/f'samples-{i}.json')
            for p in chunk:
                trial = load(d/f"labs{p['n']:03d}"/f"{p['run']:03d}.json")['results'][0]
                require(math.isclose(trial['total']-trial['cpu'],s['active']/len(chunk),abs_tol=1e-6),
                        f"Wall time mismatch: {s['job']}")
            lines.append(f"| {phase} | `{s['job']}` | {chunk[0]['q']} | {len(chunk)} | "
                         f"{len(chunk)*3*plan['shots']:,} | {s['qpu']:g} | {s['active']:.3f} |")
    return '\n'.join(lines)


def package_method(work, method, meta, jobs):
    folders, budget, title = SOURCES[method]
    with tempfile.TemporaryDirectory() as scratch:
        tmp = Path(scratch)/'export'
        preview = bool(meta and meta.get('human_reviewed') is False)
        export([ROOT/'artifacts'/f for f in folders], scope('all'), [method], tmp, meta, preview=preview)
        folder, = (tmp/'02-labs/submissions').iterdir()
        rel = Path('02-labs/submissions')/folder.name
        dest = work/'QOBLIB'/rel
        shutil.copytree(folder, dest)
        with (tmp/'comparison.csv').open() as f:
            rows = list(csv.DictReader(f))
        shutil.copyfile(tmp/'comparison.csv', work/f'{method}-results.csv')
    require(len(rows)==99 and all(int(r['runs'])==5 for r in rows), 'Missing results')
    matches = [r for r in rows if int(r['best'])==int(r['reference'])]
    optima = sum(r['status']=='optimal' for r in matches)
    hits = sum(int(r['reference_hits']) for r in rows)
    average = statistics.fmean(float(r['mean_total_s']) for r in rows)
    summary = (f"{len(matches)}/99 lengths matched a reference in at least one trial "
               f"({optima} certified optima and {len(matches)-optima} other best-known values). "
               f"{hits}/495 individual trials matched. Mean total time: {average:.3f} seconds per trial. "
               'No improvement over a published reference or proof of optimality is claimed.')
    require(not any(int(r['best'])<int(r['reference']) for r in rows), 'Review potential new record')
    if meta:
        header = f"{meta['author']} · {meta['affiliation']} · [Reproduction materials]({meta['reference']})"
        if preview:
            header = '**Named review copy. Human sign-off required before submission.**\n\n' + header
    else:
        header = '**REVIEW COPY — attribution, public reference and AI model version are pending. Do not submit.**'
    description = f"# {title} on QOBLIB LABS\n\n{header}\n\n{summary}\n\n"
    description += f"This entry: **{budget:,} generations maximum**, five trials per length. "
    description += {
        'mts': 'Classical only. No PCE, simulator or hardware step. The hybrid-specific section below describes related controls, not this solver.',
        'aer': 'Noise-free finite-shot Qiskit Aer, one CPU thread per simulator. There is no IBM hardware use in this entry.',
        'hardware': 'The hardware supplies measured correlators, not complete solutions. The reported energies include classical MTS. The calibrated circuit settings are described below.'
    }[method]
    cfg = load(ROOT/'artifacts'/('classical' if method=='mts' else 'local')/'manifest.json')['config']
    env = cfg['environment']
    description += (f"\n\n## Environment\n\n{env['cpu']}, {env['cores']} logical CPUs, {env['ram_bytes']/(2**30):g} GiB, "
                    f"{env['os']}. Python {env['python']}. {env['compiler']}, C++17 `-O3`. "
                    f"Local campaigns used {cfg['workers']} workers across lengths; one thread per MTS search. "
                    'Hardware results were decoded and refined serially. Installed versions: ' +
                    ', '.join(f'{k} {v}' for k,v in env['packages'].items()) + '.\n\n')
    if method=='hardware':
        description += ('## IBM hardware accounting\n\n`ibm_kingston`, 156-qubit IBM superconducting backend, two Runtime Batches. '
                        'SamplerV2, SABRE layout and routing, optimization level 3, transpiler seed 53. '
                        'Standard gates, no dynamical decoupling, twirling or error mitigation. '
                        'For every basis, four-qubit templates used 6 two-qubit gates at depth 5; six-qubit templates used 10 at depth 7. '
                        'Physical layouts were [89,78,69,70] and [89,78,69,70,71,58].\n\n' + jobs +
                        '\n\nEach job uses a single width and equal shots per trial. Divide `running` to `finished` seconds by trials in that job for the active wall allocation, and divide finalized QPU usage separately for the QPU column. '
                        'Total runtime = training + allocated active wall + decoding and refinement. Do not add the QPU column again. '
                        'All 760,320 shots together used 219 reported QPU seconds. The pilot is included once.\n\n')
    method_text = (ROOT/'METHOD.md').read_text().replace('# Protocol for the three LABS results packages','## Protocol for this comparison',1)
    disclosure = 'generated — ' + (meta['ai_tool_model'] if meta else 'Claude Code (confirm model version before submission)') + '. AI generated solver code, experiment orchestration, analysis, submission files and documentation. No language model was used to propose individual solutions at runtime.'
    (dest/'README.md').write_text(description + method_text + '\n## AI disclosure\n\n' + disclosure + '\n')
    return rel.as_posix(),summary,disclosure


def write_pr(work,entries,meta):
    roots = '\n'.join(f'- `{r}/`' for r,_,_ in entries)
    ref = meta['reference'] if meta else 'DRAFT: add a stable public reference before opening the PR.'
    fourth = any('_PassiveMTS_' in root for root,_,_ in entries)
    extra_files = ' PassiveMTS has ten witnesses (indices 0–9) instead of five.' if fourth else ''
    extra_notes = (' PassiveMTS is a separate CPU-only follow-up with ten fresh trials per length. '
                   'It monitors edits of adjacent odd-length donors on 30 even lengths. Its 600 '
                   'additional control runs are excluded from this submission.' if fourth else '')
    body = f'''## Change type

- [x] New submission package
- [ ] Update to an existing package
- [ ] Submission fixes (format/validation only)

## Scope

`02-labs`, `labs002` through `labs100` inclusive. {len(entries)} distinct submissions:

{roots}

## Where the details are

- Each root includes a `README.md` with the full protocol, hardware, versions, seeds and disclosures.
- Summaries: `labsNNN/labsNNN_summary.csv`. The three original entries have five witnesses each, `labsNNN/solutions/labsNNN_solution_0.sol` through `_4.sol`.{extra_files}
- Per-trial incumbent traces: `labsNNN/labsNNN_objective_time_series.json`.
- Reproduction materials: {ref}

## AI disclosure (do not remove)

- [ ] none
- [ ] assisted
- [x] generated

{entries[0][2]}

## Validation checklist (do not remove)

- [ ] I followed `CONTRIBUTING.md`.
- [ ] I take responsibility for the correctness of this submission and an automated agent did not open it.
- [ ] I ran `uv run --project misc qoblib-check-submission <submission_root>` for each changed submission root.
- [ ] Submission format checks pass locally.
- [ ] Every solution parses and matches the instance format and size.
- [ ] Feasibility and optimality claims agree with the files. No infeasible claims and no proven bounds are submitted.

## Best-known value handling (do not remove)

- [ ] I understand that best-known records and solution tables update automatically on merge. I did not edit the curated `solutions/` directory.
- [ ] I checked `# Feasible Runs` and `Best Objective Value`, which determine attribution.

## Notes for reviewers

The two PCE arms share trained angles, but use different measurements. Their scores include classical post-processing. The higher-budget classical entry is a separate performance baseline, not a runtime-matched control. The reference materials include the equal-generation classical and shuffled-correlator controls.{extra_notes} No quantum speedup or new best-known value is claimed.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
'''
    (work/'PR-BODY.md').write_text(body)
    commands = '\n'.join(f'uv run --project misc qoblib-check-submission {r} --strict-problem-match' for r,_,_ in entries)
    (work/'VALIDATE.txt').write_text(commands+'\n')


def archive(path, pairs):
    with zipfile.ZipFile(path,'x',compression=zipfile.ZIP_DEFLATED) as z:
        manifest=[]
        for source,name in sorted(pairs,key=lambda item:item[1]):
            require(source.is_file() and not source.is_symlink(), f'Unexpected archive input: {source}')
            z.write(source,name)
            manifest.append(f'{sha(source)}  {name}\n')
        if path.name=='reproduction.zip': z.writestr('SHA256SUMS',''.join(manifest))
    with zipfile.ZipFile(path) as z:
        require(z.testzip() is None and len(set(z.namelist()))==len(z.namelist()), 'Archive integrity failure')


def reproduction_files():
    for name in CODE:
        yield ROOT/name, name
    yield ROOT/'REPRODUCE.md','README.md'
    # Explicit allowlist. No credentials, virtualenv, local identity, binaries or old notebook state.
    for group in ('local','classical','longer','ibm-pilot','ibm-rest'):
        parent=ROOT/'artifacts'/group
        patterns = ['labs[0-9][0-9][0-9]/00[0-4].json']
        if group=='longer': patterns=['labs[0-9][0-9][0-9].json','comparison.csv']
        elif group.startswith('ibm-'): patterns+=['plan.json','job-[0-3].json','samples-[0-3].json']
        else: patterns+=['manifest.json']
        for pattern in patterns:
            for src in parent.glob(pattern): yield src,src.relative_to(ROOT).as_posix()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--identity',type=Path,help='Omit for a review-only draft')
    p.add_argument('--preview',action='store_true',help='Render names on drafts; requires human_reviewed=false')
    p.add_argument('--checker',type=Path,required=True)
    p.add_argument('--binary',type=Path,required=True)
    args=p.parse_args()
    if args.out.exists(): p.error('Use a new --out directory; existing exports are never overwritten')
    meta=identity_from(args.identity,preview=args.preview)
    reviewed=bool(meta and not args.preview)
    jobs=checks()
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        work=Path(tmp)/'kit'
        entries=[package_method(work,m,meta,jobs) for m in SOURCES]
        write_pr(work,entries,meta)
        validate(work/'QOBLIB',args.checker,args.binary)
        files=[x for x in (work/'QOBLIB').rglob('*') if x.is_file()]
        require(len(files)==3*(1+99*7), 'Incomplete or unexpected submission tree')
        archive(work/'QOBLIB.zip',[(f,f.relative_to(work/'QOBLIB').as_posix()) for f in files])
        archive(work/'reproduction.zip',reproduction_files())
        overview=['# LABS submission handoff', '', 'Human review recorded; the PR must be opened manually.' if reviewed else '**DRAFT. Check attribution, public reference and AI model version. Human sign-off required.**',
                  '', 'Suggested PR title: `[02-labs] Add IBM PCE, Aer PCE and classical memetic tabu results for all 99 lengths`', '']
        for path,summary,_ in entries: overview.append(f'- [{path}](QOBLIB/{path}/README.md): {summary}')
        overview+=['',f'Validation against [QOBLIB {UPSTREAM[:8]}](https://github.com/ZIB-AOPT/QOBLIB/tree/{UPSTREAM}): 297 summary folders passed strict validation and 1,485 numbered solutions passed individual Rust objective checks.',
                   f'Checker SHA-256: `{sha(args.checker)}`. Rust executable SHA-256: `{sha(args.binary)}`.',
                   '', 'Use `QOBLIB/` or its ZIP equivalent, not both. Only the three submission directories go into the upstream fork. The reproduction ZIP is a separate local bundle for a stable public reference. Review its contents and licensing before publishing. Do not include the virtual environment, your identity file or tokens.',
                   '', 'Run the commands in `VALIDATE.txt` from the root of your fork after copying the finalized files. Review [the PR body](PR-BODY.md) and complete the human checklist yourself. Do not upload a draft.']
        (work/'README.md').write_text('\n'.join(overview)+'\n')
        (work/'SHA256SUMS').write_text(''.join(f'{sha(f)}  {f.name}\n' for f in sorted(work.glob('*.zip'))))
        work.rename(args.out)
    print('Prepared',args.out,'(reviewed metadata)' if reviewed else '(DRAFT)')

if __name__=='__main__': main()
