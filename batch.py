"""Offline by default. Only the explicitly confirmed 'submit' command can create IBM jobs."""
import argparse
from datetime import datetime
from pathlib import Path
from time import perf_counter
import numpy as np
from benchmark import (BASES, ROOT, decode, digest, encoding, environment, load, readout,
                       save, scope, trial, trial_seed)


def compile_templates(backend, widths):
    from qiskit.transpiler.preset_passmanagers import generate_preset_pass_manager
    circuits, audits = {}, {}
    for width in sorted(widths):
        pm = generate_preset_pass_manager(backend=backend,optimization_level=3,
                layout_method='sabre',routing_method='sabre',seed_transpiler=53)
        circuits[width], audits[str(width)] = [], []
        for b, circ in zip(BASES,readout(width)):
            isa = pm.run(circ)
            if list(isa.parameters)!=list(circ.parameters):
                raise ValueError('Unexpected change in parameter order')
            gates = [i for i in isa.data if len(i.qubits)==2 and i.operation.name!='barrier']
            if len(gates)>32: raise ValueError('PCE two-qubit budget exceeded; review routing')
            circuits[width].append(isa)
            audits[str(width)].append(dict(basis=b,gates=len(gates),
                depth=isa.depth(lambda i:len(i.qubits)==2 and i.operation.name!='barrier'),
                layout=isa.layout.final_index_layout(),
                duration_s=isa.assign_parameters([.27]*isa.num_parameters).estimate_duration(backend.target)))
    return circuits,audits


def prepare(local, ns, backend):
    cfg=load(local/'manifest.json')['config']
    if cfg['environment']['sources']!=environment()['sources']:
        raise ValueError('The training code changed after the local run')
    if cfg['trials']<5: raise ValueError('Need at least five independent runs')
    chunks=[]
    widths={encoding(n)[0] for n in ns}
    for q in sorted(widths):
        records=[]
        for n in ns:
            if encoding(n)[0]!=q: continue
            for r in range(cfg['trials']):
                plan=load(local/f'labs{n:03d}'/f'{r:03d}.json')['plan']
                if (plan['n'],plan['run'],plan['q'],plan['seed'])!=(n,r,q,trial_seed(n,r)):
                    raise ValueError('Mismatched training record')
                records.append(plan)
        # Each job has three PUBs. Each PUB broadcasts one basis over the same ordered trials.
        limit=min(125, 9000000//(3*cfg['shots']))
        for i in range(0,len(records),limit): chunks.append(records[i:i+limit])
    circuits,audits=compile_templates(backend,widths)
    total=len(ns)*cfg['trials']*len(BASES)*cfg['shots']
    delay=backend.default_rep_delay or .00025
    seconds=2*len(chunks)+total*max(.00035,delay+max(row['duration_s'] for a in audits.values() for row in a))
    plan=dict(backend=backend.name,lengths=ns,shots=cfg['shots'],trials=cfg['trials'],
              generations=cfg['generations'],config=cfg,executions=total,estimated_seconds=round(seconds,2),
              audits=audits,chunks=chunks,settings='SamplerV2; standard gates; no DD, twirling or mitigation')
    return plan,circuits


def pubs(circuits,chunk):
    values=np.asarray([p['angles'] for p in chunk])
    if not np.isfinite(values).all(): raise ValueError('Non-finite parameters')
    return [(c,values) for c in circuits[chunk[0]['q']]]


def submit(dest,backend,plan,circuits):
    from qiskit_ibm_runtime import Batch, SamplerV2
    # Exclusive lock survives interruption, even before a job ID is returned.
    dest.mkdir(parents=True,exist_ok=False)
    save(dest/'plan.json',plan)
    with Batch(backend=backend) as batch:
        sampler=SamplerV2(mode=batch)
        sampler.options.dynamical_decoupling.enable=False
        sampler.options.twirling.enable_gates=False
        sampler.options.twirling.enable_measure=False
        for i,chunk in enumerate(plan['chunks']):
            job=sampler.run(pubs(circuits,chunk),shots=plan['shots'])
            jid=job.job_id()
            print(f'Job {i}: {jid}',flush=True)
            save(dest/f'job-{i}.json',dict(id=jid,index=i))
    print('Batch submitted. Use collect, never resubmit to recover results.')


def unpack(result,chunk,shots):
    if len(result)!=3: raise ValueError('Expected three basis PUBs')
    out=[]
    for i,p in enumerate(chunk):
        counts=[dict(pub.data.meas.get_counts(i)) for pub in result]
        decode(p['n'],counts,shots)
        out.append(counts)
    return out


def collect(dest):
    from qiskit_ibm_runtime import QiskitRuntimeService
    plan=load(dest/'plan.json')
    env=environment()
    if env['sources']!=plan['config']['environment']['sources']:
        raise ValueError('Solver sources differ from the plan')
    service=QiskitRuntimeService()
    for i,chunk in enumerate(plan['chunks']):
        jid=load(dest/f'job-{i}.json')['id']
        raw=dest/f'samples-{i}.json'
        if not raw.exists():
            job=service.job(jid)
            if job.backend().name!=plan['backend']: raise ValueError('Unexpected job backend')
            counts=unpack(job.result(),chunk,plan['shots'])
            m=job.metrics() or {}
            usage=job.usage(partial=False)
            if not usage or float(usage)<=0: raise RuntimeError('Usage not available. Retry collect later.')
            # Only active job span, excluding the queue. Record estimates rather than inventing per-PUB times.
            stamps=m.get('timestamps') or {}
            def when(key): return datetime.fromisoformat(stamps[key].replace('Z','+00:00'))
            active=(when('finished')-when('running')).total_seconds()
            if active<=0: raise RuntimeError('No execution interval available; inspect job metrics')
            save(raw,dict(job=jid,qpu=float(usage),active=active,timestamps=stamps,counts=counts,environment=env))
        data=load(raw)
        if data['job']!=jid or len(data['counts'])!=len(chunk): raise ValueError('Inconsistent job cache')
        for p,hist in zip(chunk,data['counts']):
            n,r=p['n'],p['run']
            path=dest/f'labs{n:03d}'/f'{r:03d}.json'
            if path.exists(): continue
            t=perf_counter()
            features=decode(n,hist,plan['shots'])
            overhead=p['train']+perf_counter()-t
            row=trial(n,r,plan['generations'],'hardware',features,overhead,data['qpu']/len(chunk),jid)
            delta=(data['active']-data['qpu'])/len(chunk)
            row['total']+=delta
            row['tts']+=delta
            for pos in row['trace']: pos['Time']+=delta
            save(path,dict(plan=p,results=[row]))
        print(f'Collected {jid}: {len(chunk)} trials')


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action', choices=['plan','review','submit','collect'], nargs='?',default='plan')
    cli.add_argument('--scope', default='pilot')
    cli.add_argument('--local',type=Path,default=ROOT/'artifacts/local')
    cli.add_argument('--out',type=Path,help='New directory for a batch or path to saved job IDs')
    cli.add_argument('--backend',help='Explicit backend name for review and submit')
    cli.add_argument('--approve',help='Full digest from live review; only after human approval')
    args=cli.parse_args()
    if args.out is None:
        if args.scope not in ('pilot','rest','all'): cli.error('Custom scope requires --out')
        args.out=ROOT/'artifacts'/f'ibm-{args.scope}'
    if args.action=='collect': return collect(args.out)
    if args.action=='submit' and args.out.exists(): cli.error('Output exists. Recover existing jobs with collect.')
    if args.action=='plan':
        from qiskit_ibm_runtime.fake_provider import FakeKingston
        backend=FakeKingston()
    else:
        if not args.backend: cli.error('Provide the specific IBM backend to review')
        if args.action=='submit' and not args.approve: cli.error('Refusing submission without explicit approval digest')
        from qiskit_ibm_runtime import QiskitRuntimeService
        backend=QiskitRuntimeService().backend(args.backend,use_fractional_gates=False)
    plan,circuits=prepare(args.local,scope(args.scope),backend)
    print({k:v for k,v in plan.items() if k not in ('config','chunks')})
    print('One Batch, trials per job:',[len(c) for c in plan['chunks']])
    if args.action=='plan':
        preview={k:v for k,v in plan.items() if k not in ('chunks','config')}
        preview['trials_per_job']=[len(chunk) for chunk in plan['chunks']]
        preview['offline_only']=True
        preview['plan_sha256']=digest(plan)
        filename=ROOT/'artifacts/previews'/f"{preview['plan_sha256'][:12]}.json"
        save(filename,preview)
        print('Offline preview only. No live service, jobs, or approval token.', filename)
        return
    key=digest(plan)
    if args.action=='review':
        print('Live review only; no jobs. Approval digest:', key)
        return
    if args.approve!=key: cli.error('Plan differs from approved live review. No jobs submitted.')
    if input(f"Type SUBMIT {backend.name} {plan['executions']} to spend QPU time: ") != f"SUBMIT {backend.name} {plan['executions']}":
        cli.error('Not confirmed. No jobs submitted.')
    submit(args.out,backend,plan,circuits)

if __name__=='__main__': main()
