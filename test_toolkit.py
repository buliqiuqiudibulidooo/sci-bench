from array import array
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from experiment import trial, orders, summary
from tool import table
from validate import validate


class Checks(unittest.TestCase):
    def setUp(self):
        # Exact discrete eigenmode on a small grid, independent of iteration.
        n = 16
        a = math.pi/n
        scale = a*a/(4*math.sin(a/2)**2)
        self.u = array('d', (scale*math.sin(i*a)*math.sin(j*a)
                             if 0 < i < n and 0 < j < n else 0.
                             for j in range(n+1) for i in range(n+1)))
        self.raw = 'rb-sor-v1 16 96 1 0.1'

    def check(self, raw=None):
        return validate(self.raw if raw is None else raw, self.u.tobytes(), 16, 1)['status']

    def test_discrete_solution(self):
        self.assertEqual(self.check(), 'valid')

    def test_residual_only(self):
        self.u[18] += 1e-6
        self.assertEqual(self.check(), 'rejected')

    def test_boundary(self):
        self.u[0] = 0.1
        with self.assertRaises(ValueError):
            self.check()

    def test_field(self):
        self.u[18] = math.nan
        with self.assertRaises(ValueError):
            self.check()
        self.u.pop()
        with self.assertRaises(ValueError):
            self.check()

    def test_output(self):
        for raw in ['', 'bad', self.raw+' extra', self.raw[:-3]+'nan', self.raw[:-3]+'-1']:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.check(raw)

    def test_comparability(self):
        for raw in ['other 16 96 1 .1','rb-sor-v1 32 96 1 .1',
                    'rb-sor-v1 16 95 1 .1','rb-sor-v1 16 96 2 .1']:
            self.assertEqual(self.check(raw), 'incomparable')

    def test_execution_failure(self):
        c = dict(n=16, run=['{exe}','{n}','full'], validator='poisson', timeout=1)
        with TemporaryDirectory() as folder:
            for state in ('failed','timeout','ok'):
                with patch('experiment.invoke', return_value=dict(status=state,stdout='')):
                    r = trial(c,'solver',Path(folder)/state,1)
                    self.assertEqual(r['status'], 'malformed' if state=='ok' else state)

    def test_grid_gate(self):
        fields = [dict(status='valid',error=e) for e in (4.,1.,.25)]
        self.assertEqual(orders(fields),[2.,2.])
        fields[1]['error']=2.
        sample=dict(status='valid',seconds=.1,error=0.,sweeps=96,residual=0.)
        d=dict(config=dict(n=16,repeats=3),build=dict(status='ok'),
               samples={'1':[sample]*4},grids={'1':fields})
        self.assertEqual(summary(d,1)['status'],'grid-failed')
        fields[1]['status']='rejected'
        self.assertEqual(orders(fields),[])

    def test_ratios(self):
        c=dict(validator='poisson',threads=[1,4],repeats=3,noise=.1,n=16,atol=.01,residual=1e-7)
        def records(times):
            return [dict(status='valid',seconds=x,error=0.,residual=0.,sweeps=96) for x in times]
        d=dict(config=c,build=dict(status='ok'),
               samples={'1':records([2.]*4),'4':records([1.,.8,1.,1.1])})
        self.assertEqual(table(d)[1][-1],'2.00× / 50.0% descriptive')
        d['samples']['4']=records([1.]*4)
        self.assertIn('clear gain',table(d)[1][-1])
        d['samples']['4']=records([3.]*4)
        self.assertIn('clear slowdown',table(d)[1][-1])
        d['samples']['4'][0]['residual']=5e-8
        self.assertEqual(table(d)[1][3],'5e-08')
        d['samples']['4'][1]['seconds']=4.
        self.assertIn('observed slowdown (noisy)',table(d)[1][-1])
        d['samples']['1'][0]['status']='rejected'
        self.assertEqual(table(d)[1][-1],'—')
