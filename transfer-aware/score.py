"""Post-hoc time-matched and full-budget scoring. No optimization or cloud calls."""
import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median, fmean
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ARMS = ('final','passive','guided')


def require(ok, label):
    if not ok: raise ValueError(label)


def energy(s):
    require(not set(s)-{'0','1'},'Nonbinary sequence')
    n,b=len(s),int(s,2)
    return sum((n-k-2*((b^(b>>k))&((1<<(n-k))-1)).bit_count())**2 for k in range(1,n))


def verify(row,n,r,arm,checker,witness):
    seed=910000000+10000*n+100*r
    require((row['n'],row['run'],row['arm'],row['seed'])==(n,r,arm,seed),'Mismatched row')
    require(len(row['donors'])==8,'Expected eight donors')
    seen=set()
    for j,d in enumerate(row['donors']):
        deletion=n!=100 and j%2==1
        m=n+1 if deletion else n-1
        bits=d['donor']
        require(len(bits)==len(d['key_winner'])==m and d['seed']==seed+10+2*j,'Donor identity')
        require(d['donor_energy']==energy(bits),'Donor energy')
        if arm!='passive': require(d['key_winner']==bits,'Inconsistent selection key')
        edits={bits[1:],bits[:-1]} if deletion else {'1'+bits,'0'+bits,bits+'1',bits+'0'}
        seen.update(edits)
        require(d['edit']==min(map(energy,edits)),'Incorrect endpoint energy')
    require(row['distinct']==len(seen) and min(map(energy,seen))==row['before'],'Candidate pool')
    require(0<=row['setup']<=row['total']<math.inf,'Runtime')
    low,t=math.inf,-1
    for when,cost in row['trace']:
        require(t<=when<=row['total'] and 0<cost<low,'Nonmonotone trace')
        t,low=when,cost
    require(any(e==row['before'] and t<=row['setup'] for t,e in row['trace']),'Missing pre-polish incumbent')
    s=row['solution']
    require(len(s)==n and low==energy(s)==row['energy']<=row['before'],'Final witness')
    witness.write_text(s+'\n')
    proc=subprocess.run([str(checker),str(n),str(witness),str(low)],text=True,capture_output=True)
    require(proc.returncode in (0,20) and 'Energy cross-check OK' in proc.stdout,proc.stdout+proc.stderr)


def current(row,deadline):
    return next((e for t,e in reversed(row['trace']) if t<=deadline),None)


def compare(n,method,base,records):
    pairs=[]
    for trial in records:
        a,b=trial[method],trial[base]
        end=min(a['total'],b['total'])
        pairs.append((current(a,end),current(b,end)))
    complete=[(x,y) for x,y in pairs if x is not None and y is not None]
    missing=len(pairs)-len(complete)
    x,y=(None,None) if missing else (median(p[0] for p in pairs),median(p[1] for p in pairs))
    return dict(n=n,method=method,control=base,missing=missing,matched_median=x,control_median=y,
                pct_lower=None if missing else 100*(y-x)/y,wins=sum(a<b for a,b in complete),
                ties=sum(a==b for a,b in complete),losses=sum(a>b for a,b in complete))


def length_row(n,arm,ref,rows):
    es=[r['energy'] for r in rows]
    require(n>66 or min(es)>=ref,'Below a certified optimum: check data')
    return dict(n=n,method=arm,reference=ref,best=min(es),median=median(es),quality=ref/min(es),
                matches=es.count(ref),within25=sum(e*4<=ref*5 for e in es),
                mean_s=fmean(r['total'] for r in rows),mean_setup_s=fmean(r['setup'] for r in rows),
                mean_own_best_s=fmean(r['trace'][-1][0] for r in rows),
                polish_improved=sum(r['energy']<r['before'] for r in rows))


def write(path,rows):
    with path.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator='\n')
        w.writeheader();w.writerows(rows)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--input',type=Path,default=ROOT/'artifacts/transfer-aware')
    cli.add_argument('--out',type=Path,default=HERE/'analysis')
    cli.add_argument('--binary',type=Path,default=ROOT/'.check/02-labs/check/target/release/check_labs')
    args=cli.parse_args()
    cfg=json.loads((args.input/'manifest.json').read_text())
    for name,h in cfg['files'].items():
        if not name.endswith('.so'):
            require(sha256((ROOT/name).read_bytes()).hexdigest()==h,'Source changed: '+name)
    with (ROOT/'reference.csv').open() as f:
        refs={int(x['instance'][4:]):int(x['energy']) for x in csv.DictReader(f)}
    trials,lengths,pairs,donors=[],[],[],[]
    with TemporaryDirectory() as tmp:
        for n in range(42,101,2):
            g=[]
            for r in range(5):
                trial={}
                for arm in ARMS:
                    row=json.loads((args.input/f'labs{n:03d}'/f'{r}-{arm}.json').read_text())
                    verify(row,n,r,arm,args.binary,Path(tmp)/'result.sol')
                    trial[arm]=row
                    trials.append({k:v for k,v in row.items() if k not in ('donors','trace')} |
                                  dict(own_best_s=row['trace'][-1][0],reference=refs[n]))
                for j in range(8):
                    a,b,c=[trial[arm]['donors'][j] for arm in ARMS]
                    require(a['donor']==b['key_winner'] and b['edit']<=a['edit'],'Passive trajectory mismatch')
                    donors.append(dict(n=n,run=r,index=j,size=len(a['donor']),final=a['edit'],passive=b['edit'],
                                       guided=c['edit'],cost_in_odd_energy=b['donor_energy']-a['donor_energy']))
                g.append(trial)
            for arm in ARMS:
                lengths.append(length_row(n,arm,refs[n],[x[arm] for x in g]))
            for a,b in [('guided','passive'),('guided','final'),('passive','final')]:
                pairs.append(compare(n,a,b,g))
    args.out.mkdir(parents=True,exist_ok=False)
    for name,rows in [('trials',trials),('lengths',lengths),('pairs',pairs),('donors',donors)]:
        write(args.out/(name+'.csv'),rows)
    print('Rust and XOR verified:',len(trials),'passive best-donor matches:',len(donors))
    for lo,hi in [(68,100),(42,66),(42,100)]:
        print('Even N',lo,hi)
        for arm in ARMS:
            g=[r for r in lengths if lo<=r['n']<=hi and r['method']==arm]
            print(arm,'mean time, mean quality, matches (lengths, trials), within25 trials, polish helped:',
                  round(fmean(x['mean_s'] for x in g),4),round(fmean(x['quality'] for x in g),5),
                  sum(x['matches']>0 for x in g),sum(x['matches'] for x in g),sum(x['within25'] for x in g),
                  sum(x['polish_improved'] for x in g))
        for a,b in [('guided','passive'),('guided','final'),('passive','final')]:
            g=[x for x in pairs if lo<=x['n']<=hi and x['method']==a and x['control']==b]
            ds=[x['pct_lower'] for x in g if x['pct_lower'] is not None]
            print(a,b,'mean % lower',round(fmean(ds),3) if ds else None,'matched lengths W/T/L',
                  sum(x>0 for x in ds),ds.count(0),sum(x<0 for x in ds),'trials W/T/L, missing',
                  *[sum(x[k] for x in g) for k in ('wins','ties','losses','missing')])

if __name__=='__main__': main()
