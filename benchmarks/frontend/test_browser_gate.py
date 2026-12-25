import unittest
from browser_gate import stats,compare,gate


class RegressionTests(unittest.TestCase):
    def test_resolution(self):
        a=stats([[0,0,1]]*3,1)
        self.assertEqual(compare(a,a,1),'RESOLUTION')
        self.assertEqual(a['zeros'],6)

    def test_no_allowed_loss(self):
        a=stats([[1]]*3,.1)
        self.assertEqual(compare(a,stats([[1.01]]*3,.1),.1),'RECHECK')
        self.assertEqual(compare(a,stats([[1.1]]*3,.1),.1),'REVIEW')
        self.assertEqual(compare(a,stats([[1],[1.1],[.9]],.1),.1),'RECHECK')
        self.assertEqual(compare(a,stats([[1],[1],[1],[1]],.1),.1),'INCOMPARABLE')
        self.assertEqual(compare(a,a,.1),'NO_SIGNAL')

    def test_fail_closed(self):
        a=dict(issues=[],checks={'naxus':1},browser='safari')
        with self.assertRaises(ValueError):gate(a,dict(a,browser='firefox'))
        with self.assertRaises(ValueError):gate(a,dict(a,issues=['missing']))
        with self.assertRaises(ValueError):gate(a,dict(a,checks={'naxus':0}))

class ProbeTests(unittest.TestCase):
    def test_matching_and_modes(self):
        from browser_probe_gate import screen
        x=dict(samples='3',matched='3',normalDOM='',tracePresentation='10')
        self.assertEqual(screen(x,dict(x,matched='2'),True),'MISSING')
        self.assertEqual(screen(x,x,False),'MISSING')
        self.assertEqual(screen(x,dict(x,tracePresentation='11'),True),'RECHECK')
        self.assertEqual(screen(x,x,True),'INSUFFICIENT')

class CampaignTests(unittest.TestCase):
    def test_hardware_and_sample_constraints(self):
        s=stats([[10],[11],[12]],1)
        base=dict(browser='firefox',mode='core',driver='js',kind='dom',
                  machine={'cpu':'M4','version':'162.0'},tick=1,issues=[],checks={'x':1},
                  environment=dict(ua='ff',viewport=[1,1],locale='ja',devicePixelRatio=1,moveBefore='function'),
                  metrics={'x':s})
        self.assertEqual(gate(base,base),{'x':'NO_SIGNAL'})
        for change in [dict(machine={}),dict(tick=.1),dict(driver='other'),dict(metrics={}),
                       dict(environment=dict(base['environment'],ua='different'))]:
            with self.assertRaises(ValueError):gate(base,dict(base,**change))
        large=dict(base,mode='large')
        self.assertEqual(gate(large,large),{'x':'INSUFFICIENT'})
        self.assertEqual(gate(large,dict(large,metrics={'x':stats([[11],[12],[13]],1)})),{'x':'RECHECK'})


class ReversalTests(unittest.TestCase):
    def test_matched_pairs_and_invalid_sessions(self):
        import contextlib
        import io
        import json
        from pathlib import Path
        import tempfile
        from reverse_compare import summarize

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root/'rows.jsonl'
            rows = [dict(phase='environment', native=False, tick=1)] + [dict(phase='check')]*12
            for run in range(3):
                for focus in (-1, 5000):
                    for arm in ('product','base'):
                        rows.append(dict(phase='sample', forced=False, t=arm,
                                         focus=focus, run=run, i=0, op=6, n=10000,
                                         blur=0, ms=2 if arm=='product' else 10))
            rows.append(dict(phase='done'))

            def read_result():
                path.write_text(''.join(json.dumps(row)+'\n' for row in rows))
                with contextlib.redirect_stdout(io.StringIO()):
                    return summarize(root)

            self.assertEqual(read_result()['default/5000']['product']['p50'], 2)
            rows[-2]['blur'] = 1
            with self.assertRaises(AssertionError):
                read_result()
            rows[-2]['blur'] = 0
            rows.pop(-2)
            with self.assertRaises(AssertionError):
                read_result()
