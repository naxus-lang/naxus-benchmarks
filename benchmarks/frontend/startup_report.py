"""Export all samples and robust summaries. Times in milliseconds, sizes in bytes."""
import csv
import json
import statistics as stats
import sys
from collections import defaultdict
from pathlib import Path

from startup import gate, APPS, TARGETS


def summary(values):
    q1,med,q3=stats.quantiles(values,n=4,method='inclusive')[:3]
    return [len(values),min(values),q1,med,q3,q3-q1,max(values)]


def report(r):
    manifest=gate(r)
    def rows(name):
        return [json.loads(s) for s in (r/(name+'.jsonl')).read_text().splitlines()]
    groups=defaultdict(list)
    def put(kind,k,condition,metric,value):
        groups[kind,k,condition,metric].append(value)
    lines=['# M26.4.2 ビルドと起動の基準値','',
           '単位は ms とバイトです。時間は予熱3回を除く中央値です。各指標の四分位数・最小・最大は [summary.csv](summary.csv) にあります。',
           'A01 はボタン、A02 は都市検索、A03 はフォーム、A04 は記事検索・一覧とフォームの切替、共有テーマです。',
           'U1 は A02 にフォームのソースを配置、U2 はさらに未使用 import、U3 は都市とフォームを同時表示します。','']
    def table(title,columns):
        lines.extend(['','## '+title,'','|'+columns+'|','|'+'---|'*(columns.count('|')+1)])
    def emit(*args):
        lines.append('|'+'|'.join(f'{v:.2f}' if isinstance(v,float) else str(v) for v in args)+'|')
    table('ビルド（各11回）','対象|初回|変更なし|文言変更|動作変更|変更なし再書込回数')
    build=rows('build')
    compiled=[k for k in manifest if not k.endswith('/vanilla')]
    assert len(build)==len(compiled)*14*4
    assert set(json.loads((r/'edited.json').read_text()))=={b+'/'+k for b in ('B03','B04') for k in compiled}
    targets=[k.split('/')[1] for k in compiled if k.startswith('A01/')]
    for a in APPS:
        for t in targets:
            k=a+'/'+t
            for b in ('B01','B02','B03','B04'):
                seq=[v for v in build if v['key']==k and v['step']==b and v['round']>=0]
                assert sorted(v['round'] for v in seq)==list(range(11))
                for v in seq: put('build',k,b,'ms',v['ms'])
            emit(k,*[stats.median(groups['build',k,b,'ms']) for b in ('B01','B02','B03','B04')],
                 sum(v['rewritten'] for v in build if v['key']==k and v['round']>=0 and v['step']=='B02'))
    lines.extend(['','手書き JS はビルド対象外です。動作変更は文言変更の後で行います。Angular のテンプレート内のイベント式も含みます。'])
    table('配布と初回 HTTP 本文','対象|配布総量|HTML|JS|JSON|取得件数|非圧縮|gzip 9|Brotli 11|追加取得')
    sizes=json.loads((r/'sizes.json').read_text())
    audits=rows('audit')
    assert len(audits)==3*len(manifest)
    for k,files in sizes.items():
        by={v['enc']:v for v in audits if v['key']==k}
        fs={f:v['identity'] for f,v in files.items()}
        emit(k,sum(fs.values()),fs['index.html'],fs.get('main.js',fs.get('main.mjs')),fs.get('data.json',0),
             len(by['br']['resources']),*[by[e]['bodyBytes'] for e in ('identity','gzip','br')],
             len(by['br']['audit'])-len(by['br']['resources']))
    lines.extend(['','CSS は HTML に内包されます。配布先にだけ存在する U1/vanilla の profile.mjs は未取得です。ヘッダーは本文バイトに含めません。'])
    for mode in ('normal','probe','repeat','recheck'):
        for row in rows(mode):
            if row['round']<0: continue
            k=row['key']
            c='warm' if row['warm'] else 'cold'
            if mode=='probe':
                assert row['attempt']<=row['response']
                metrics=['attempt','response']
            else:
                row['afterDownload']=row['dom']-row['last']
                row['paintGap']=row['fcp']-row['dom']
                metrics=['html','last','first','dcl','dom','fcp','afterDownload','paintGap','bodyBytes']
            for m in metrics: put(mode,k,c,m,row[m])
    for c in ['cold','warm']:
        table(('初回' if c=='cold' else '再訪')+'（Brotli、各21回）','対象|HTML|最終受信|初期内容|DCL終了|DOM完成|FCP|受信後→DOM|DOM→FCP|操作投入※|反映※')
        for k in manifest:
            def val(m):
                v=groups['probe' if m in ('attempt','response') else 'normal',k,c,m]
                assert len(v)==21,(k,m,len(v))
                return stats.median(v)
            emit(k,*[val(m) for m in ['html','last','first','dcl','dom','fcp','afterDownload','paintGap','attempt','response']])
    lines.extend(['','初期内容は最初に本文テキストが入った時点です。ライフサイクル内部の終了時刻ではありません。各差は標本内で求めています。',
                  '※ 操作は別走行で DOM 完成直後に投入した合成入力または click です。反映は期待状態を初めて観測した時刻です。実入力の最短可能時刻は特定していません。'])
    table('同じ生成物の繰り返しと主対象の差','条件|対象|指標|Naxus − Angular 中央差|順方向|逆方向|Naxus が短い回数|同値')
    for c in ('cold','warm'):
        for k in ['A01','A02','A03','A04','U1','U2','U3']:
            for m in ('dom','fcp'):
                x=groups['normal',k+'/naxus',c,m]
                y=groups['normal',k+'/angular',c,m]
                diff=[u-v for u,v in zip(x,y)]
                emit(c,k,m,stats.median(diff),stats.median(diff[::2]),stats.median(diff[1::2]),sum(z<0 for z in diff),diff.count(0))
        for t in TARGETS[:2]:
            for m in ('dom','fcp'):
                v=groups['repeat','A02/'+t,c,m]
                assert len(v)==16
                for x,y in zip(v[::2],v[1::2]): put('noise',t,c,m,abs(x-y))
    lines.extend(['','順方向と逆方向は各ラウンドの巡回順と反転順です。繰り返し差の絶対値は summary.csv の noise にあります。'])
    table('別セッションでの再測定（各21回）','条件|対象|DOM 完成|FCP|受信後→DOM|DOM→FCP')
    for c in ('cold','warm'):
        for k in dict.fromkeys(row['key'] for row in rows('recheck')):
            assert len(groups['recheck',k,c,'dom'])==21
            emit(c,k,*[stats.median(groups['recheck',k,c,m]) for m in ('dom','fcp','afterDownload','paintGap')])
    table('別走行の診断','対象|指標|中央値')
    for v in rows('version'):
        if v['round']>=0: put('cli',v['key'],'standalone','version',v['ms'])
    for v in rows('debug'):
        if v['round']>=0:
            for m in ('ready','verified'): put('debug',v['app'],'standalone',m,v[m])
    with (r/'summary.csv').open('w') as fp:
        writer=csv.writer(fp)
        writer.writerow('group key condition metric n min q1 median q3 iqr max'.split())
        for key,values in sorted(groups.items()):
            writer.writerow([*key,*summary(values)])
            if key[0] in ('debug','cli'):
                assert len(values)==11
                emit(key[1],key[-1],stats.median(values))
    lines.extend(['','version は各 CLI の版表示コマンドです。debug は製品 CLI、開発サーバー、専用 Chrome を起動して ready を受け、一覧件数を照合するまでの累積時間です。通常のナビゲーション時間と差し引きません。'])
    (r/'report.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':
    report(Path(sys.argv[1]).resolve())
