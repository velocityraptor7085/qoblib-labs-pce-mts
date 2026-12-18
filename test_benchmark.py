import csv
import itertools
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from qiskit_aer.primitives import SamplerV2 as LocalSampler
from qiskit_ibm_runtime.fake_provider import FakeKingston
from qiskit.quantum_info import Statevector, SparsePauliOp

import batch
from benchmark import (BASES, ROOT, decode, encoding, energy, environment, readout,
                       refine, save, scope, train, trial, trial_seed)
from export import checked, export, model


class Tests(unittest.TestCase):
    def test_model_and_reference(self):
        with (ROOT/'reference.csv').open() as f: refs=list(csv.DictReader(f))
        self.assertEqual([r['instance'] for r in refs],[f'labs{n:03d}' for n in range(2,101)])
        for n in range(2,14):
            brute=min(energy(x) for x in itertools.product([-1,1],repeat=n))
            self.assertEqual(brute,int(refs[n-2]['energy']))
        self.assertEqual(model(13)[0],161)
        self.assertEqual(model(20)[0],615)
        self.assertEqual(model(100)[0],82075)
        self.assertEqual(sorted(scope('pilot')+scope('rest')),scope('all'))

    def test_mts(self):
        for n in [2,3,13,20,27,53,67,100]:
            row=trial(n,2,200,'mts')
            checked(row,n,2,'mts',{'generations':200})
            self.assertEqual(row['solution'],trial(n,2,200,'mts')['solution'])
            row['energy']+=1
            with self.assertRaises(ValueError): checked(row,n,2,'mts',{'generations':200})
        with self.assertRaises(ValueError): refine(3,[[1,-1,1]],1,1)

    def test_bases_and_bit_order(self):
        for n in [2,13,45,46,67,100]:
            q,ops=encoding(n)
            self.assertEqual(len(set(ops)),n)
            x=np.random.default_rng(100).normal(size=6*q)
            circuits=readout(q,x)
            sv=Statevector.from_instruction(circuits[0].remove_final_measurements(inplace=False))
            exact=[]
            for b,sub in ops:
                op=SparsePauliOp.from_sparse_list([(b*len(sub),list(sub),1)],num_qubits=q)
                exact.append(sv.expectation_value(op).real)
            # Use integer frequencies to approximate each ideal probability to 1e-9.
            histograms=[]
            for circ in circuits:
                probs=Statevector.from_instruction(circ.remove_final_measurements(inplace=False)).probabilities_dict()
                hist={key:round(p*10**9) for key,p in probs.items() if round(p*10**9)}
                hist[max(hist,key=hist.get)]+=10**9-sum(hist.values()); histograms.append(hist)
            np.testing.assert_allclose(decode(n,histograms,10**9),exact,atol=1e-7)
        with self.assertRaises(ValueError): decode(13,[{'0000':8}]*3,9)

    def test_offline_batch(self):
        # Broadcast two trials in one local Sampler call. No Runtime service.
        plans=[train(13,i) for i in range(2)]
        local=LocalSampler(seed=123)
        res=local.run(batch.pubs({4:readout(4)},plans),shots=128).result()
        counts=batch.unpack(res,plans,128)
        self.assertEqual(len(counts),2)
        self.assertNotEqual(counts[0],counts[1])
        circuits,audits=batch.compile_templates(FakeKingston(),[4,6])
        self.assertEqual(len(circuits[4]),3)
        self.assertTrue(all(0<r['gates']<=32 for rows in audits.values() for r in rows))
        with patch('sys.argv',['batch.py','submit','--backend','ibm_kingston']),patch('batch.submit') as send:
            with self.assertRaises(SystemExit): batch.main()
            send.assert_not_called()

    def test_recovery_offline(self):
        # Inject local shot results in a temporary directory, never a live service.
        from benchmark import load
        with tempfile.TemporaryDirectory() as tmp, patch('qiskit_ibm_runtime.QiskitRuntimeService') as client:
            root=Path(tmp)
            plans=[train(13,r) for r in range(5)]
            env=environment()
            config=dict(environment=env,trials=5,shots=64,generations=20)
            save(root/'plan.json',dict(config=config,backend='fake_kingston',chunks=[plans],shots=64,generations=20))
            save(root/'job-0.json',dict(id='local-fixture'))
            job=client.return_value.job.return_value
            job.backend.return_value.name='fake_kingston'
            job.result.return_value=LocalSampler(seed=22).run(batch.pubs({4:readout(4)},plans),shots=64).result()
            job.metrics.return_value={'timestamps':{'running':'2026-01-01T00:00:01Z','finished':'2026-01-01T00:00:06Z'}}
            job.usage.return_value=0
            with self.assertRaises(RuntimeError): batch.collect(root)
            self.assertFalse((root/'samples-0.json').exists())
            job.usage.return_value=2.5
            batch.collect(root)
            batch.collect(root)
            self.assertEqual(job.result.call_count,2)  # pending, then final, then cache hit
            for r in range(5):
                row=load(root/'labs013'/f'{r:03d}.json')['results'][0]
                checked(row,13,r,'hardware',config)
                self.assertEqual(row['qpu'],.5)
                self.assertAlmostEqual(row['total']-row['cpu'],1.)
            with self.assertRaises(ValueError): export([root],[13],['hardware'],root/'invalid')

    def test_export_requires_five_and_checks_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/'runs';out=Path(tmp)/'out'
            cfg=dict(generations=20,trials=4,workers=1,environment=environment())
            save(src/'manifest.json',dict(config=cfg))
            with self.assertRaises(ValueError): export([src],[13],['mts'],out)
            cfg['trials']=5
            save(src/'manifest.json',dict(config=cfg))
            for r in range(5):
                save(src/'labs013'/f'{r:03d}.json',dict(results=[trial(13,r,20,'mts')]))
            export([src],[13],['mts'],out)
            with next(out.rglob('*_summary.csv')).open() as f: row=next(csv.DictReader(f))
            self.assertEqual(row['# Runs'],'5'); self.assertEqual(row['Optimality Bound'],'N/A')
            self.assertEqual(len(list(out.rglob('*.sol'))),5)
