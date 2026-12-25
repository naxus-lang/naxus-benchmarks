"""Keep workload shape and sampling boundaries explicit."""
import unittest

from lists import plan, ORDER, SIZES
from collections import Counter
from lists_report import reduce_rows


class TestLists(unittest.TestCase):
    def test_balanced_pairs(self):
        for mode,expected in [('normal',10290),('trace',2352)]:
            total=0
            for n in SIZES:
                for t in ORDER:
                    for run in range(3):
                        config=plan(n,t,run,mode)
                        rows=config['ops'][config['warm']:]
                        counts=Counter(map(tuple,rows))
                        self.assertEqual(len(counts),14)
                        self.assertEqual(len(set(counts.values())),1)
                        for (op,path),(other,second) in zip(rows[::2],rows[1::2]):
                            self.assertEqual(op,other)
                            self.assertNotEqual(path,second)
                        total+=len(rows)
            self.assertEqual(total,expected)

    def test_missing_presentation_not_zero(self):
        sample=dict(n=10000,op=6,path='prepared',session=0,target='naxus')
        result=reduce_rows([dict(sample,status='frame'),dict(sample,status='ok',presentation=12)],'trace')
        value=next(r for r in result if r['metric']=='presentation')
        self.assertEqual((value['samples'],value['valid'],value['p50']),(2,1,12))
        self.assertIsNone(value['run2'])
        self.assertIsNone(next(r for r in result if r['metric']=='afterDOM')['p50'])
