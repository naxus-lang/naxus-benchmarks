"""Negative tests for the standalone calibration reducer, without Chrome."""
import copy
import unittest

from precision import summarize


def example():
    rows=[]
    for i in range(90):
        t=i*100
        busy=i>=60
        name=('click','input','input')[i%3]
        end=t+(32 if busy else 1)
        rows.append(dict(kind=('click','key','insert')[i%3],busy=busy,target=name,
                         raw=[dict(name=name,trusted=True,stamp=t,now=t)],
                         value=str(i+1),dom=end,handlerEnd=end,raf=end+1))
    event=dict(name='click',startTime=6000,processingStart=6000,processingEnd=6033,
               duration=32,interactionId=125)
    return dict(meta=dict(deltas=[0.1],visible='visible',fields=[],isolated=False),samples=rows,
                errors=[],events=[event],frames=[0,16,32],first=[])


class TestPrecision(unittest.TestCase):
    def test_missing_entries_and_rounded_end(self):
        result=summarize(example())['groups']
        self.assertEqual(result['key-short']['total'],20)
        self.assertEqual(result['key-short']['matched'],0)
        self.assertEqual(result['click-control']['matched'],1)
        self.assertEqual(result['click-control']['roundedBeforeEnd'],1)
        self.assertEqual(result['click-control']['presented'],0)

    def test_ambiguous_and_different_event_type(self):
        data=example()
        event=copy.copy(data['events'][0])
        event.update(startTime=100,processingStart=100,processingEnd=101)
        data['events'].append(event)
        self.assertEqual(summarize(data)['groups']['key-short']['matched'],0)
        event['name']='input'
        data['events'].append(event.copy())
        result=summarize(data)['groups']['key-short']
        self.assertEqual(result['ambiguous'],1)
        self.assertEqual(result['matched'],0)

    def test_untrusted_event(self):
        data=example()
        data['samples'][0]['raw'][0]['trusted']=False
        with self.assertRaises(AssertionError):
            summarize(data)

    def test_wrong_dom(self):
        data=example()
        data['samples'][1]['value']='0'
        with self.assertRaises(AssertionError):
            summarize(data)

    def test_no_control(self):
        data=example()
        data['events']=[]
        with self.assertRaises(AssertionError):
            summarize(data)
