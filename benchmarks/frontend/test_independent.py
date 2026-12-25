import unittest
from independent_report import union
from independent import render_source


class TraceTests(unittest.TestCase):
    def test_overlaps(self):
        events=[dict(ts=a,dur=b) for a,b in [(10,100),(5,30),(120,50),(20,20)]]
        self.assertEqual(union(events,15,125),0.1)
        self.assertEqual(union(events,110,120),0)
        self.assertEqual(union([],0,1),0)

    def test_trace(self):
        source=render_source()
        self.assertIn('dur:e.dur',source)
        self.assertIn('await frame();\n    const rect=nodes',source)
