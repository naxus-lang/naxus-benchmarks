"""Join trace input, application DOM, paint, renderer frame and display feedback."""
import csv
import sys
from collections import defaultdict, Counter
from pathlib import Path

from single_report import distributions, load_groups, save, ORDER, CASES


def pair(entry):
    # Trace timestamps use monotonic microseconds, not page-relative milliseconds.
    log=entry['log']
    assert not log['status'].get('dataLossOccurred')
    by=defaultdict(list)
    for e in sorted(log['events'],key=lambda x:x['ts']):
        by[e['name']].append(e)
    displayed={e['ts'] for e in by['Display::FrameDisplayed']}
    typ='input' if entry['id'] in ('I04','I05','L08') else 'click'
    begins=[e for e in by['EventTiming'] if e['ph']=='b' and e['args']['data']['type']==typ]
    ends=defaultdict(list)
    for e in by['EventTiming']:
        if e['ph']=='e':
            ends[e['pid'],e['id']].append(e['ts'])
    frames={(e['pid'],e['args']['id']):e for e in by['AnimationFrame'] if e['ph']=='b'}
    presented={(e['pid'],e['args']['frame_reporter']['frame_source'],e['args']['frame_reporter']['frame_sequence'])
               for e in by['PipelineReporter'] if e['ph']=='b' and e['args']['frame_reporter']['state']=='STATE_PRESENTED_ALL'}
    def observe(index,sample):
        ms=by['nx-start-'+str(index)]
        ds=by['nx-dom-'+str(index)]
        if len(ms)!=1 or len(ds)!=1:
            return 'marks',{}
        mark,dom=ms[0],ds[0]
        pid=mark['pid']
        if dom['pid']!=pid or dom['ts']<mark['ts']:
            return 'order',{}
        # Match the actual dispatch containing our trusted capture callback.
        # An earlier warm-up input can finish after tracing starts.
        found=[]
        for e in begins:
            d=e['args']['data']
            now=d['timeStamp']+(mark['ts']-e['ts'])/1000
            if e['pid']==pid and e['tid']==mark['tid'] and d['processingStart']<=now<=d['processingEnd']:
                found.append(e)
        if len(found)!=1:
            return 'dispatch',{}
        event=found[0]
        d=event['args']['data']
        finish=[t for t in ends[pid,event['id']] if t>=event['ts']]
        if not finish:
            return 'end',{}
        end=finish[0]
        data=dict(index=index,beginUs=event['ts'],domMarkUs=dom['ts'],endUs=end,
                  inputDelay=d['processingStart']-d['timeStamp'],
                  processing=d['processingEnd']-d['processingStart'],
                  eventStampDelta=sample[0]-d['timeStamp'])
        if end not in displayed:
            return 'display',data
        matched=[]
        for e in by['AnimationFrame::Presentation']:
            if e['ts']!=end or e['pid']!=pid:
                continue
            fid=e['args']['begin_frame_id']
            seq=fid['sequence_number']
            key=(pid,fid['source_id'],seq)
            frame=frames.get((pid,e['args']['id']))
            if not seq or key not in presented or not frame:
                continue
            # An animation may be drawn on a later compositor tick. Match its
            # stable animation id first, then the actually presented draw sequence.
            initial=frame['args']['animation_frame_timing_info']['begin_frame_id']
            if initial['source_id']!=fid['source_id'] or initial['sequence_number']>seq:
                continue
            draws=[x for x in by['DrawFrame'] if x['pid']==pid and x['args']['frameSeqId']==seq
                   and dom['ts']<x['ts']<=end]
            if len(draws)!=1:
                continue
            draw=draws[0]['ts']
            paints=[x for x in by['Paint'] if x['pid']==pid and x['tid']==mark['tid'] and
                    x['args']['data']['frame']==d['frame'] and max(frame['ts'],dom['ts'])<=x['ts']<=draw]
            if paints:
                matched.append((seq,paints[0]['ts'],draw,initial['sequence_number'],e['args']['id']))
        if len(matched)!=1:
            return 'frame',data
        seq,paint,draw,initialSeq,animation=matched[0]
        data.update(initialSequence=initialSeq,animation=animation,sequence=seq,paintUs=paint,drawUs=draw,
                    presentation=(end-event['ts'])/1000,
                    afterDOM=(end-dom['ts'])/1000,
                    afterProcessing=(end-event['ts'])/1000-(d['processingEnd']-d['timeStamp']))
        assert data['afterProcessing']>=0
        return 'ok',data
    return [observe(i,s) for i,s in enumerate(entry['rows'][entry['warm']:],entry['warm'])]


def main(r):
    groups=defaultdict(list)
    raw=[]
    for run,key,entry in load_groups(r,'trace'):
        pairs=pair(entry)
        for n,(status,data) in enumerate(pairs):
            t=entry['target']
            raw.append(dict(session=run,case=key,target=t,status=status,ordinal=n,**data))
            groups[key,t].append((run,status,data))
            if key in ('I04','I05'):
                groups[key+('-insert' if n%2==0 else '-backspace'),t].append((run,status,data))
    save(r/'matches.json',raw)
    out={}
    with (r/'summary.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['case','target','total','paired','metric','p50','p75','p90','p95','max','session1','session2','session3'])
        for (key,t),samples in sorted(groups.items()):
            valid=[(run,d) for run,status,d in samples if status=='ok']
            result=dict(total=len(samples),status=dict(Counter(s for _,s,_ in samples)))
            for metric in ('presentation','afterDOM','inputDelay','processing','afterProcessing'):
                stats=distributions([d[metric] for _,d in valid])
                runs=[distributions([d[metric] for run,d in valid if run==i])['p50'] for i in range(3)]
                writer.writerow([key,t,len(samples),len(valid),metric,*stats.values(),*runs])
                result[metric]=dict(**stats,sessions=runs)
            out.setdefault(key,{})[t]=result
    save(r/'summary.json',out)
    print(Counter(row['status'] for row in raw))
    for key in CASES:
        print(key,[(t,out[key][t]['status'].get('ok',0),out[key][t]['presentation']['p50']) for t in ORDER])


if __name__=='__main__':
    main(Path(sys.argv[1]))
