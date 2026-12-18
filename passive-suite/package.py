"""Build a separate QOBLIB candidate and offline reproduction kit without publishing."""
import argparse
import csv
import re
from datetime import date
from pathlib import Path
import shutil
from statistics import fmean
import sys
import tempfile
from urllib.parse import urlsplit
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(HERE))
from analyze import DATA, BINARY, load_trial, manifest, mode, read
from benchmark import load, save
from export import model, csv_file
from prepare_submission import archive, identity_from, sha
from validate import validate


def instance(root,n,runs,meta,env,day,reference,header):
    name=f'labs{n:03d}'
    dest=root/name
    (dest/'solutions').mkdir(parents=True)
    energies=[r['energy'] for r in runs]
    best=min(energies)
    times=fmean(r['total'] for r in runs)
    tts=fmean(r['trace'][-1][0] for r in runs)
    nonzero,coeffs=model(n)
    cpu=f"{env['cpu']}, {env['cores']} logical CPUs, {env['ram_bytes']} bytes RAM, {env['os']}; 1 thread per trial, 8 workers across lengths"
    workflow='Uniform initialization; 25000 generations maximum of '+('mixed unrestricted and skew MTS' if n%2 else 'unrestricted MTS')
    if mode(n)=='passive':
        schedule='8 x N-1' if n==100 else '4 x N-1 and 4 x N+1'
        workflow=f'Fresh mixed MTS donors ({schedule}), 3000 generations each; passive boundary monitoring; distinct edits; 1000 unrestricted target generations'
    values=[name,meta['author'],meta['affiliation'],day.isoformat(),reference,best,'N/A','Native spin HUBO',n,n,0,0,
            nonzero,'integer',coeffs,workflow,'Stochastic','Classical',10,10,energies.count(best),0,cpu,
            f'{times:.9f}',f'{tts:.9f}',f'{times:.9f}','N/A','N/A','N/A',
            f"No reference-based stopping. Base seeds {runs[0]['seed']} + 100i. Full energy includes constant; coefficient count excludes it. See README.md."]
    if len(header)!=len(values): raise ValueError('Template changed')
    csv_file(dest/f'{name}_summary.csv',[header,values])
    traces=[]
    for i,r in enumerate(runs):
        (dest/'solutions'/f'{name}_solution_{i}.sol').write_text(r['solution']+'\n')
        trace=[{'Time':t,'Incumbent':e} for t,e in r['trace']]
        trace.append({'Time':r['total'],'Incumbent':r['energy']})
        traces.append(trace)
    save(dest/f'{name}_objective_time_series.json',traces)


def materials(data,results):
    files=('Makefile','mts.cpp','benchmark.py','run.py','requirements.txt','reference.csv','template.csv',
           'endpoint-transfer/run.py','transfer-aware/experiment.py','transfer-aware/target.cpp','transfer-aware/score.py',
           'validate.py','export.py','compare_hardware.py','prepare_submission.py','runtime-data/per-length.csv',
           'passive-suite/sweep.py','passive-suite/analyze.py','passive-suite/package.py',
           'passive-suite/PROTOCOL.md','passive-suite/METHOD.md','passive-suite/README.md')
    for f in files: yield ROOT/f,f
    for f in ('lengths.csv','trials.csv','paired.csv','targets.csv'):
        yield results/f,'passive-suite/results/'+f
    yield data/'manifest.json','artifacts/passive-suite/manifest.json'
    for n in range(2,101):
        for i in range(10):
            for arm in (['direct','final','passive'] if mode(n)=='passive' else ['direct']):
                rel=f'labs{n:03d}/{i}-{arm}.json'
                yield data/rel,'artifacts/passive-suite/'+rel


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--input',type=Path,default=DATA)
    cli.add_argument('--results',type=Path,default=HERE/'results')
    cli.add_argument('--out',required=True,type=Path)
    cli.add_argument('--identity',type=Path,default=ROOT/'identity.json')
    cli.add_argument('--binary',type=Path,default=BINARY)
    cli.add_argument('--checker',type=Path,required=True)
    cli.add_argument('--final',action='store_true',help='Requires human review and a new reference covering this solver')
    args=cli.parse_args()
    if args.out.exists(): cli.error('Choose a fresh output directory')
    meta=identity_from(args.identity,preview=not args.final)
    if args.final and ('ef09efa8937db0e9fb1a5896f802b11e861a01ce' in meta['reference'] or not urlsplit(meta['reference']).hostname):
        cli.error('The original three-entry release does not contain this solver. Supply a new stable reference.')
    reference=meta['reference'] if args.final else 'See method, run protocol and environment in the submission root README.md'
    cfg=manifest(args.input)
    env=cfg['environment']
    with (ROOT/'template.csv').open() as f: header=next(csv.reader(f))
    day=date.today()
    name=f"{day:%Y%m%d}_PassiveMTS_{meta['slug']}"+('' if args.final else '-DRAFT')
    disclosure=('generated — '+meta['ai_tool_model']+'. AI generated solver code, experiment orchestration, analysis, documentation and submission files. No language model generated sequences during optimization.')
    args.out.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
        work=Path(temp)/'kit'
        folder=work/'QOBLIB/02-labs/submissions'/name
        scored=read(args.results/'lengths.csv')
        if len(scored)!=99: raise ValueError('Missing scores')
        for n,rec in enumerate(scored,2):
            runs=[load_trial(args.input,n,i,mode(n)) for i in range(10)]
            es=[r['energy'] for r in runs]
            if (n!=int(rec['n']) or min(es)!=int(rec['passive_best']) or es.count(int(rec['reference']))!=int(rec['passive_hits']) or
                    fmean(r['total'] for r in runs)!=float(rec['passive_mean_s'])):
                raise ValueError('Summary and trial archive disagree')
            instance(folder,n,runs,meta,env,day,reference,header)
        about='# Passive bidirectional multi-donor MTS for LABS\n\n'
        if not args.final: about+='**Local review copy. Check disclosure, methodology and add the new public reference before submission.**\n\n'
        about+=f"{meta['author']} · {meta['affiliation']}\n\n"
        if args.final: about+=f"[Reproduction materials]({reference})\n\n"
        about+=f"{sum(int(x['passive_hits'])>0 for x in scored)}/99 reference matches in at least one trial; {sum(int(x['passive_hits']) for x in scored)}/990 individual reference hits. No proof of optimality.\n\n"
        about+=f"Environment: {env['cpu']}, {env['cores']} logical CPUs, {env['ram_bytes']/(2**30):g} GiB, {env['os']}, {env['compiler']} (-O3, C++17), Python {env['python']}, NumPy {env['packages']['numpy']}.\n\n"
        about+=(HERE/'METHOD.md').read_text()+'\n## AI disclosure\n\n'+disclosure+'\n'
        (folder/'README.md').write_text(about)
        validate(work/'QOBLIB',args.checker,args.binary)
        files=[p for p in folder.rglob('*') if p.is_file()]
        if len(files)!=1189: raise ValueError('Expected 990 solutions, 99 traces, 99 summaries and README')
        archive(work/'QOBLIB.zip',[(p,p.relative_to(work/'QOBLIB').as_posix()) for p in files])
        archive(work/'reproduction.zip',materials(args.input,args.results))
        local_path = re.compile(rb'/(?:Users|home|private/tmp)/')
        with ZipFile(work/'reproduction.zip') as z:
            for member in z.namelist():
                if local_path.search(z.read(member)):
                    raise ValueError(f'Check local paths in {member}')
        shutil.copyfile(args.results/'lengths.csv',work/'comparison.csv')
        rel=folder.relative_to(work/'QOBLIB').as_posix()
        (work/'PR-NOTES.md').write_text(f'''# Proposed additional classical entry: PassiveMTS

Review separately; not part of the already published study. Do not submit any `-DRAFT` directory. Only copy the finalized `{rel}` into a QOBLIB fork. Use the upstream [PR template](https://github.com/ZIB-AOPT/QOBLIB/blob/main/.github/PULL_REQUEST_TEMPLATE/submission_results.md) and complete human attestations yourself.

- Scope: labs002–labs100. Each folder contains its summary, ten indexed solution files and one objective-history file.
- Reference: {reference}
- Workflow: classical only, ten fresh trials per target; no previous outcomes pooled. Passive transfer on 30 even lengths. Related work: [Dimitrov](https://arxiv.org/abs/2206.12070).
- The 600 paired control trials are not additional submitted solutions.
- Validation command from the fork: `uv run --project misc qoblib-check-submission {rel} --strict-problem-match`.
- Do not edit curated solutions or claim a theoretical bound. Verify author order, reference, and the models used for this follow-up.

## AI disclosure

{disclosure}
''')
        (work/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in sorted(work.glob('*.zip'))))
        work.rename(args.out)
    print('Prepared locally:',args.out,name)

if __name__=='__main__': main()
