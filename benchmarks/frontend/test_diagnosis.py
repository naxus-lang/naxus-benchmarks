import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import diagnosis_report as report


class DiagnosisTests(unittest.TestCase):
    def test_late_range_and_delta(self):
        with tempfile.TemporaryDirectory() as root:
            r=Path(root)
            # An early high water mark is outside the late range.
            samples=[]
            for n,kib in [(0,100),(100,200),(1000,111),(1500,110),(2000,112),(3000,109)]:
                heap=dict(usedSize=kib*1024,embedderHeapUsedSize=90)
                samples.append(dict(n=n,heap=heap,before=heap,elapsed=n,
                                    dom=dict(nodes=10+(n==2000),documents=1,jsEventListeners=2)))
            row=dict(t='naxus',run=0,paced=True,samples=samples)
            report.save(r/'0-naxus.json',row)
            with patch.object(report,'ORDER',['naxus']):
                report.memory(r,'paced')
            with (r/'summary.csv').open() as f:
                x=next(csv.DictReader(f))
            self.assertEqual(float(x['lastHalfRange']),3)
            self.assertEqual(float(x['lastHalfDelta']),-1)
            self.assertEqual(float(x['deltaFinal']),9)
            self.assertEqual(int(x['maxNodeDelta']),1)

    def test_wrong_driver(self):
        with tempfile.TemporaryDirectory() as root:
            r=Path(root)
            (r/'source.js').write_text('different')
            report.save(r/'origin.json',dict(source='old'))
            with self.assertRaises(AssertionError):
                report.main(r)
