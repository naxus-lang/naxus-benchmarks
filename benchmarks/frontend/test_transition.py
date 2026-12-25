"""Regression checks for notification logs and transition summaries."""
import unittest
from transition_report import check_lifetime,expected_deliveries,summarize,KINDS,DIRECTIONS,ORDER


def checks():
    return {kind+'/'+target:dict(steps=list(range(42)),deliveries=list(expected_deliveries()) if kind=='probe' else [],
        rows=[[0,0,0,direction,theme] for _ in range(10) for direction,theme in
              [('T01','light'),('T02','dark')]])
        for kind in ('probe',*KINDS) for target in ORDER}


class TransitionTest(unittest.TestCase):
    def test_exact_lifetime(self):
        check_lifetime(checks())
        self.assertEqual(expected_deliveries()[:4],['1011','1012','1022','1021'])
        self.assertEqual(expected_deliveries()[-2:],['1211','1212'])

    def test_stale_owner(self):
        data=checks()
        data['probe/naxus']['deliveries'][3]='1011'
        with self.assertRaises(AssertionError):
            check_lifetime(data)

    def test_extra_notification(self):
        data=checks()
        data['probe/react']['deliveries'].append('1192')
        with self.assertRaises(AssertionError):
            check_lifetime(data)

    def test_lost_theme(self):
        data=checks()
        data['dirty/angular']['rows'][0][-1]='dark'
        with self.assertRaises(AssertionError):
            check_lifetime(data)

    def test_missing_trace(self):
        data=[dict(target=t,kind=k,direction=d,session=r,
                status='frame' if i==0 else 'ok',presentation=2,afterDOM=1,
                inputDelay=0.1,processing=0.2,afterProcessing=1.7)
              for t in ORDER for k in KINDS for d in DIRECTIONS for r in range(3) for i in range(34)]
        result=next(summarize(data,'trace'))
        self.assertEqual((result['n'],result['matched'],result['p50']),(102,99,2))
