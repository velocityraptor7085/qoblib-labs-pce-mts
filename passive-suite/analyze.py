"""Check trial provenance, targets and traces before comparing the frozen policies."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean, median
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT/'transfer-aware'))
from score import compare, energy, require, verify, write

DATA = ROOT/'artifacts/passive-suite'
BINARY = ROOT/'.check/02-labs/check/target/release/check_labs'


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def mode(n):
    return 'passive' if n >= 42 and n % 2 == 0 else 'direct'


def manifest(data):
    cfg = json.loads((data/'manifest.json').read_text())['config']
    require((cfg['trials'],cfg['first_slot'])==(10,20),'Wrong trial schedule')
    for name,h in {**cfg['environment']['sources'],**cfg['files']}.items():
        if not name.endswith('.so'):
            require(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==h, f'Changed source: {name}')
    return cfg


def load_trial(data,n,i,arm):
    row = json.loads((data/f'labs{n:03d}'/f'{i}-{arm}.json').read_text())
    expected = (n,20+i,arm,910002000+10000*n+100*i)
    require((row['n'],row['run'],row['arm'],row['seed'])==expected,'Wrong trial')
    bits = row['solution']
    require(len(bits)==n and row['energy']==energy(bits),'XOR score mismatch')
    direct = sum(sum(1 if a==b else -1 for a,b in zip(bits,bits[k:]))**2 for k in range(1,n))
    require(direct==row['energy'],'Direct score mismatch')
    t, e = -1, math.inf
    require(0<row['total']<math.inf,'Bad runtime')
    for when,cost in row['trace']:
        require(t<=when<=row['total'] and 0<cost<e,'Bad trace')
        t,e = when,cost
    require(e==direct,'Final incumbent mismatch')
    return row


def metrics(rows,ref):
    es=[row['energy'] for row in rows]
    hits=sorted(next((t for t,e in row['trace'] if e<=ref),math.inf) for row in rows)
    return dict(best=min(es),median=median(es),hits=es.count(ref),ratio=ref/min(es),
                first5_best=min(es[:5]),first5_ratio=ref/min(es[:5]),
                within25=sum(4*e<=5*ref for e in es),mean_s=fmean(x['total'] for x in rows),
                mean_tts_s=fmean(x['trace'][-1][0] for x in rows),
                t50_s=hits[4] if math.isfinite(hits[4]) else None)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--input',type=Path,default=DATA)
    cli.add_argument('--binary',type=Path,default=BINARY)
    cli.add_argument('--out',type=Path,default=HERE/'results')
    args=cli.parse_args()
    manifest(args.input)
    refs={int(x['instance'][4:]):x for x in read(ROOT/'reference.csv')}
    public=read(ROOT/'runtime-data/per-length.csv')
    quic={int(x['n']):x for x in public if x['method']=='Quicopt'}
    old={int(x['n']):x for x in public if x['method']=='MTS25'}
    summary,paired,trials,targets=[],[],[],[]
    with tempfile.TemporaryDirectory() as tmp:
        for n in range(2,101):
            ref=int(refs[n]['energy'])
            require(int(quic[n]['reference'])==int(old[n]['reference'])==ref,'Reference mismatch')
            switched=mode(n)=='passive'
            group=[]
            for i in range(10):
                arms={}
                for arm in (('direct','final','passive') if switched else ('direct',)):
                    row=load_trial(args.input,n,i,arm)
                    if switched and arm!='direct':
                        verify(row,n,i+20,arm,args.binary,Path(tmp)/'candidate.sol')
                    require(refs[n]['status']!='optimal' or row['energy']>=ref,'Below proven optimum')
                    arms[arm]=row
                    trials.append(dict(n=n,trial=i,seed=row['seed'],arm=arm,entry=arm==mode(n),
                                       energy=row['energy'],reference=ref,total_s=row['total'],
                                       own_tts_s=row['trace'][-1][0],before_polish=row.get('before'),
                                       solution=row['solution']))
                if switched:
                    for f,p in zip(arms['final']['donors'],arms['passive']['donors'],strict=True):
                        require(f['donor']==p['key_winner'] and p['edit']<=f['edit'],'Passive mismatch')
                group.append(arms)
            result=dict(n=n,mode=mode(n),reference=ref,status=refs[n]['status'])
            for policy in ('passive','direct','final'):
                arm=policy if switched else 'direct'
                vals=metrics([g[arm] for g in group],ref)
                result.update({f'{policy}_{k}':v for k,v in vals.items()})
            for label,records in [('quicopt',quic),('previous_5',old)]:
                for k in ('best','total_s','reported_runs'):
                    result[label+'_'+k]=records[n][k]
            summary.append(result)
            # Descriptive comparison on the same thresholds used in the earlier technical report.
            for pct in (0,10,25,50):
                limit=ref*(100+pct)//100
                first=sorted(next((t for t,e in g[mode(n)]['trace'] if e<=limit),math.inf) for g in group)
                targets.append(dict(n=n,gap_pct=pct,limit=limit,passive_runs=10,
                    passive_hits=sum(map(math.isfinite,first)),passive_t50_s=first[4] if math.isfinite(first[4]) else None,
                    quicopt_traces=quic[n]['time_series'],quicopt_hits=quic[n][f'hits_{pct}'],
                    quicopt_t50_s=quic[n][f't50_{pct}_s']))
            if switched:
                paired.extend(compare(n,'passive',base,group) for base in ('direct','final'))
    require(len(trials)==1590 and sum(r['entry'] for r in trials)==990,'Trial count')
    args.out.mkdir(parents=True,exist_ok=False)
    for name,rows in [('lengths',summary),('trials',trials),('paired',paired),('targets',targets)]:
        write(args.out/(name+'.csv'),rows)
    print('Verified 1590 unique CPU trials. 990 candidate and 600 controls.')
    for a in ('passive','direct','final'):
        print(a,'matches, hits, quality, mean seconds, own-best seconds, first five matches and quality:',
              sum(r[a+'_best']==r['reference'] for r in summary),sum(r[a+'_hits'] for r in summary),
              *[round(fmean(r[a+'_'+k] for r in summary),6) for k in ('ratio','mean_s','mean_tts_s')],
              sum(r[a+'_first5_best']==r['reference'] for r in summary),
              round(fmean(r[a+'_first5_ratio'] for r in summary),6))
    for lo,hi in [(68,100),(42,66),(42,100)]:
        for base in ('direct','final'):
            g=[r for r in paired if lo<=r['n']<=hi and r['control']==base]
            ds=[r['pct_lower'] for r in g if not r['missing']]
            print(lo,hi,base,'mean % lower',round(fmean(ds),4) if ds else None,
                  'lengths W/T/L',sum(d>0 for d in ds),ds.count(0),sum(d<0 for d in ds),
                  'trials W/T/L, missing',*[sum(x[k] for x in g) for k in ('wins','ties','losses','missing')])

if __name__=='__main__': main()
