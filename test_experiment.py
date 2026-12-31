import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from experiment import ROOT, assess, check, comparable, invoke, summary, verdict
from tool import render, table


class Experiment(unittest.TestCase):
    def setUp(self):
        self.c = json.loads((ROOT/'configs/integral.json').read_text())
        self.c['threads']=[1]
        self.rows = [dict(status='valid',seconds=1.,value=self.c['expected'],error=0.) for _ in range(6)]
        self.d = dict(schema=2,host={},config=self.c,utc='test',input_hash='x',
                      tools={'experiment.py':'core','validate.py':'gate','tool.py':'html'},
                      build=dict(status='ok'),samples={'1':self.rows})

    def test_saved_scalar_error(self):
        self.rows[0]['error'] = 99
        self.assertEqual(summary(self.d, 1)['error'], 0)
        self.assertEqual(table(self.d)[0][2], '0')
        self.rows[0]['value'] += 0.01
        result = summary(self.d, 1)
        self.assertEqual(result['status'], 'rejected')
        self.assertAlmostEqual(result['error'], 0.01)

    def test_comparison_scope(self):
        for name in ('tool.py', 'bench.py', 'experiment.py', 'validate.py'):
            changed = dict(self.d, tools={**self.d['tools'], name:'changed'})
            self.assertEqual(comparable(self.d, changed), name in ('tool.py', 'bench.py'))
        self.assertFalse(comparable(self.d, dict(self.d, tools={})))
        self.assertFalse(comparable(self.d, dict(self.d, config=dict(self.c, algorithm='other'))))

    def test_configs(self):
        for f in (ROOT/'configs').glob('*.json'):
            check(json.loads(f.read_text()))

    def test_restrict_commands(self):
        for changes in [dict(build=['sh','-fopenmp']),dict(run=['{exe}','{n}',';echo']),
                        dict(source='../other.cpp'),dict(build=['g++','-fopenmp','-fplugin=x']),
                        dict(repeats=1),dict(atol=float('nan')),dict(threads=[1,1])]:
            with self.assertRaises(ValueError):
                check(dict(self.c,**changes))

    def test_scalar(self):
        for raw,status in [('midpoint-pi-v1 40000000 1 1 3.14159265359','valid'),
                           ('midpoint-pi-v1 40000000 1 1 3','rejected'),
                           ('midpoint-pi-v1 40000001 1 1 3','incomparable')]:
            self.assertEqual(assess(self.c,raw,None,1)['status'],status)
        with self.assertRaises(ValueError):
            assess(self.c,'midpoint-pi-v1 40000000 1 1 NaN',None,1)

    def test_no_ratios(self):
        for state in ['failed','timeout','rejected','incomparable','malformed']:
            self.rows[-1]['status']=state
            rows=table(self.d)
            self.assertEqual(rows[0][4],'—')
            self.assertNotIn('×',render(self.d,rows))
        for row in self.rows:
            row['status']='rejected'
        self.assertIn('1000.000',table(self.d)[0][3])
        self.assertEqual(table(self.d)[0][4],'—')
        self.rows.pop()
        self.assertEqual(summary(self.d,1)['status'],'incomplete')

    def test_html(self):
        self.d['build']['stderr']='<script>alert(1)</script>'
        page=render(self.d,table(self.d))
        self.assertIn('1.00×',page)
        self.assertIn('results.json',page)
        self.assertNotIn('<script>',page)
        self.assertNotIn('vs baseline',page)
        self.assertNotIn('Max residual',page)
        self.assertIn('vs baseline',render(self.d,table(self.d,self.d),self.d))

    def test_regressions(self):
        a=summary(self.d,1)
        for r in self.rows:
            r['seconds']=1.2
        self.assertEqual(verdict(a,summary(self.d,1),.1),'performance regression')
        self.rows[-1]['seconds']=2.
        self.assertEqual(verdict(a,summary(self.d,1),.1),'noisy')
        self.rows[0]['value']=0.
        self.assertEqual(verdict(a,summary(self.d,1),.1),'numerical regression')

    def test_work_identity(self):
        for change in [dict(host={'cpu':'other'}),dict(input_hash='y'),
                       dict(config=dict(self.c,n=100)),dict(config=dict(self.c,atol=0.))]:
            self.assertFalse(comparable(self.d,dict(self.d,**change)))
        self.assertTrue(comparable(self.d,dict(self.d,head='another revision')))

    def test_real_process(self):
        import sys
        with TemporaryDirectory() as temp:
            for code,status in [('raise SystemExit(7)','failed'),('import time; time.sleep(2)','timeout')]:
                self.assertEqual(invoke([sys.executable,'-c',code],Path(temp),.5)['status'],status)
