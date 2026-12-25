"""Reject missing graphics links, stale frames and ambiguous input timing."""
import unittest

from single_presentation import pair
from single_report import summary


def fixture():
    def e(name,ts,args=None,ph='I'):
        return dict(name=name,ts=ts,args=args or {},pid=1,tid=2,ph=ph,id='x')
    initial=dict(source_id=7,sequence_number=19)
    final=dict(source_id=7,sequence_number=20)
    data=dict(type='click',timeStamp=11,processingStart=11.2,processingEnd=11.5,frame='a')
    events=[
        e('EventTiming',1000,dict(data=data),'b'),e('EventTiming',7000,{},'e'),
        e('nx-start-0',1300),e('nx-dom-0',1800),
        e('AnimationFrame',1200,dict(id='stable',animation_frame_timing_info=dict(begin_frame_id=initial)),'b'),
        e('Paint',2500,dict(data=dict(frame='a'))),
        e('DrawFrame',3300,dict(frameSeqId=20)),
        e('Display::FrameDisplayed',7000),
        e('AnimationFrame::Presentation',7000,dict(id='stable',begin_frame_id=final)),
        e('PipelineReporter',1500,dict(frame_reporter=dict(
            state='STATE_PRESENTED_ALL',frame_source=7,frame_sequence=20)),'b')
    ]
    return dict(log=dict(status={},events=events),id='I01',warm=0,rows=[[11,11.3,11.8,None,0]])


class TestSingle(unittest.TestCase):
    def test_later_frame(self):
        result,data=pair(fixture())[0]
        self.assertEqual(result,'ok')
        self.assertEqual(data['presentation'],6)
        self.assertEqual(data['afterDOM'],5.2)

    def test_required_evidence(self):
        for i in range(len(fixture()['log']['events'])):
            entry=fixture()
            del entry['log']['events'][i]
            self.assertNotEqual(pair(entry)[0][0],'ok')

    def test_stale_paint(self):
        entry=fixture()
        entry['log']['events'][5]['ts']=1700
        self.assertNotEqual(pair(entry)[0][0],'ok')

    def test_wrong_animation(self):
        entry=fixture()
        entry['log']['events'][8]['args']['id']='other'
        self.assertNotEqual(pair(entry)[0][0],'ok')

    def test_ambiguous_input(self):
        entry=fixture()
        entry['log']['events'].append(entry['log']['events'][0])
        self.assertNotEqual(pair(entry)[0][0],'ok')

    def test_missing_observer(self):
        result=summary([[1,1.1,1.3,None,0],[8,8.5,9,[8,8.4,8.6,16,1],1]])
        self.assertEqual(result['matched'],1)
        self.assertEqual(result['dom']['p50'],0.65)
        self.assertEqual(result['browserProcessing']['p50'],0.2)
