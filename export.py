"""Verify, score and export a local draft or a human-attributed QOBLIB folder."""
import argparse
import csv
import math
import re
import statistics as stats
from datetime import date
from pathlib import Path
from benchmark import ROOT, encoding, load, save, scope, trial_seed

PARADIGM={'mts':'Classical','aer':'Quantum Simulator','shuffled':'Quantum Simulator','hardware':'Quantum Hardware'}
LABEL={'mts':'MixedMTS','aer':'PCEAerMTS','shuffled':'ShuffledPCEMTS','hardware':'PCEIBMMTS'}


def checked(row,n,r,method,cfg):
    if (row['n'],row['run'],row['method'],row['seed'],row['generations'])!=(n,r,method,trial_seed(n,r),cfg['generations']):
        raise ValueError('Method, run or protocol mismatch')
    bits=row['solution']
    if len(bits)!=n or set(bits)-{'0','1'}: raise ValueError('Invalid solution')
    e=sum(sum(1 if a==b else -1 for a,b in zip(bits,bits[k:]))**2 for k in range(1,n))
    if e!=row['energy'] or e>row['best_seed']: raise ValueError('Incorrect objective')
    ts,es=zip(*[(x['Time'],x['Incumbent']) for x in row['trace']])
    if (list(ts)!=sorted(ts) or list(es)!=sorted(es,reverse=True) or es[-1]!=e or
            ts[-1]!=row['total'] or ts[es.index(e)]!=row['tts'] or
            not all(math.isfinite(t) and t>=0 for t in (*ts,row['cpu'],row['qpu']))):
        raise ValueError('Incorrect incumbent or timing trace')
    if (method=='hardware') != bool(row['job']) or (method=='hardware') != (row['qpu']>0):
        raise ValueError('Hardware provenance mismatch')
    return row


def model(n):
    # Each triple (lag,i,j) yields one cross term; quartic terms appear twice.
    pairs=sum(n-2*k for k in range(1,(n+1)//2))
    quads=(math.comb(n,3)-pairs)//2
    return pairs+quads, ('{2, 4}' if quads else '{2}' if pairs else 'N/A')


def csv_file(path,rows):
    with path.open('x',newline='') as f: csv.writer(f,lineterminator='\n').writerows(rows)


def export(inputs,ns,methods,out,identity=None,*,preview=False):
    hw=methods==['hardware']
    if ('hardware' in methods and not hw) or (not hw and len(inputs)!=1):
        raise ValueError('Use separate exports for hardware and local data')
    configs=[load(p/('plan.json' if hw else 'manifest.json'))['config'] for p in inputs]
    cfg=configs[0]
    if any(c!=cfg for c in configs) or cfg['trials']<5: raise ValueError('Inconsistent protocols or fewer than five trials')
    plans=[load(p/'plan.json') for p in inputs] if hw else []
    backend=plans[0]['backend'] if hw else None
    if hw and (not backend.startswith('ibm_') or any(p['backend']!=backend or p['shots']!=cfg['shots'] for p in plans)):
        raise ValueError('Only merge compatible IBM runs')
    env=cfg['environment']
    cpu=f"{env['cpu']}; {env['cores']} logical CPUs; RAM {env['ram_bytes']} bytes; {env['os']}"
    if hw: cpu+=f'; {backend}'
    author,affiliation,reference,ai,slug=('DRAFT','DRAFT','DRAFT','model version pending human confirmation','DRAFT')
    if identity:
        author,affiliation,reference,ai,slug=[identity[k].strip() for k in ('author','affiliation','reference','ai_tool_model','slug')]
        if (not all([author,affiliation,ai]) or not re.fullmatch('[A-Za-z0-9-]+',slug) or
                not reference.startswith('https://') or identity.get('human_reviewed') is not (not preview)):
            raise ValueError('Need matching review status, public reference URL, AI tool/model and folder slug')
        if preview:
            slug += '-DRAFT'
    when=date.today()
    header=next(csv.reader((ROOT/'template.csv').read_text().splitlines()))
    with (ROOT/'reference.csv').open() as f: refs={r['instance']:r for r in csv.DictReader(f)}
    out.mkdir(parents=True,exist_ok=False)
    summary=[['method','length','status','reference','best','median','reference_hits','runs','ratio_best','mean_total_s','mean_tts_s','mean_qpu_s','median_best_initial']]
    for method in methods:
        root=out/'02-labs/submissions'/f'{when:%Y%m%d}_{LABEL[method]}_{slug}'
        algo='20 uniform random starts' if method=='mts' else 'Offline statevector COBYLA; PCE readout; '+('permute correlators; ' if method=='shuffled' else '')+'one sign and 19 stochastic decodes'
        algo+='; memetic tabu search with general flips and additional paired skew moves on odd N; exact LABS scoring'
        hit_count=0
        for n in ns:
            name=f'labs{n:03d}'
            dirs=[p/name for p in inputs if (p/name).is_dir()]
            if len(dirs)!=1: raise ValueError(f'{name}: missing or duplicate source directory')
            runs=[]
            for r in range(cfg['trials']):
                item=load(dirs[0]/f'{r:03d}.json')
                row,=[v for v in item['results'] if v['method']==method]
                runs.append(checked(row,n,r,method,cfg))
            es=[x['energy'] for x in runs]
            best=min(es)
            ref=int(refs[name]['energy'])
            if best<ref and refs[name]['status']=='optimal': raise ValueError(f'{name}: better than certified optimum; investigate')
            hit_count+=best==ref
            def mean(key): return f'{stats.fmean(x[key] for x in runs):.9f}'
            summary.append([method,n,refs[name]['status'],ref,best,stats.median(es),es.count(ref),len(es),
                            round(ref/best,6),mean('total'),mean('tts'),mean('qpu'),stats.median(x['best_seed'] for x in runs)])
            info=f"Full N-spin model excluding offset. Trial seeds {runs[0]['seed']} + 10r; {cfg['generations']} generation cap."
            if method!='mts': info+=f" {encoding(n)[0]} qubits; 3 x {cfg['shots']} shots; full training time per run."
            if hw: info+=f" Job {runs[0]['job']}; time apportioned per trial, see README."
            values=[name,author,affiliation,when.isoformat(),reference,best,'N/A','Native spin HUBO',n,n,0,0,
                    model(n)[0],'integer',model(n)[1],algo,'Stochastic',PARADIGM[method],len(es),len(es),es.count(best),0,
                    cpu,mean('total'),mean('tts'),mean('cpu'),'N/A',mean('qpu') if hw else 'N/A','N/A',info]
            if len(values)!=len(header): raise ValueError('Wrong CSV schema')
            folder=root/name
            (folder/'solutions').mkdir(parents=True)
            csv_file(folder/f'{name}_summary.csv',[header,values])
            for r,row in enumerate(runs):
                (folder/'solutions'/f'{name}_solution_{r}.sol').write_text(row['solution']+'\n')
            save(folder/f'{name}_objective_time_series.json',[row['trace'] for row in runs])
        about=f"# {LABEL[method]} — {PARADIGM[method]}\n\n"
        if not identity: about+='**Local draft. Not for submission until a named person reviews it and supplies attribution, model versions and a public reference.**\n\n'
        about+=f"{author} · {affiliation} · {reference}\n\n{algo}. Population 20, {cfg['generations']} generations maximum. All lengths permit unrestricted solutions. For odd lengths half the generations search a centered skew subspace and can promote offspring into the general population. Stop early only at the parity lower bound floor(N/2). No reference sequences or reference energies are inputs. File i is independent trial i, 0-based. Binary 1 means +1. Success means matching the solver's own best energy (epsilon 0), not proof of optimality.\n\n"
        about+=f"Seeds = 20261217 + 100000 N + 10 i; initialization +0, rounding or random population +1, permutation +2, MTS +3, Aer +4. {cfg['trials']} trials per length; local worker processes: {cfg['workers']}. Runtime is average wall time per run excluding imports, compilation, queueing, disk I/O and scoring against the reference. Trace timestamps start at run start, include initialization, and repeat the final incumbent at termination. CPU times are wall time in CPU stages, including CPU simulation, not core-seconds.\n\n"
        if method!='mts':
            about+=f"PCE uses a linear two-repetition Ry/Rz circuit with four qubits through N=45 and six above. Budget: three times parameter count, except trivial N=2 (no training). Z/X/Y bases, {cfg['shots']} shots each. Training and readout are charged in full, even for the shuffled control. The initial decoded sequence is not the refined solution.\n\n"
        if hw:
            about+=f"IBM {backend}. Offline training, hardware readout, classical MTS. Job active wall time and reported quantum seconds are separate, allocated equally across trials of the same width and shots per job. Total = pre/postprocessing CPU + allocated active wall time. Compilation and queueing excluded.\n\n"
            for p in plans: about+=f"{p['settings']}. Compiled circuits: `{p['audits']}`\n\n"
        about+=f"Environment and source hashes: `{env}`\n\n## AI disclosure\n\ngenerated — {ai}. AI drafted solver and orchestration code, tests, analysis, and submission text. The submitter is responsible for checking the results.\n"
        (root/'README.md').write_text(about)
        print(f'{root}: {hit_count}/{len(ns)} reference matches')
    csv_file(out/'comparison.csv',summary)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',nargs='+',type=Path,default=[ROOT/'artifacts/local'])
    p.add_argument('--scope',default='all')
    p.add_argument('--methods',nargs='+',choices=PARADIGM,default=['mts','aer'])
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--identity',type=Path,help='Omit for DRAFT only')
    args=p.parse_args()
    export(args.input,scope(args.scope),args.methods,args.out,load(args.identity) if args.identity else None)
