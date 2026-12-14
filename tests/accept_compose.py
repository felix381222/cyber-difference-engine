#!/usr/bin/env python3
"""Black-box checks for the local CDE server. Uses stdlib only, no training."""
import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

HERE = Path(__file__).resolve().parent
CASES = HERE / "fixtures" / "compose30.json"
LOCKED = "eee81705c35a65c19feed99294df2861031f23d95f7df4c82ce25af88e332019"
GOLD = json.loads((HERE / "fixtures" / "arrival.scene.v1.json").read_text(encoding="utf-8"))
FULL = "固定机位。蓝色圆点在 2 秒内由左向右移动，同时标题「到站」淡入。停 1 秒，再原路折返 1 秒。不要闪烁。"
SHORT = "蓝圆点｜左→右 2s｜同时 标题「到站」淡入｜停 1s｜折返 1s｜固定镜头｜禁闪"


def check(cond, why):
    if not cond:
        raise AssertionError(why)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def local_base(base):
    url = urlsplit(base)
    check(url.scheme == 'http' and url.hostname in ('localhost', '127.0.0.1', '::1')
          and not url.username and not url.password and not url.query and not url.fragment
          and url.path in ('', '/'), 'use a local http://127.0.0.1:PORT address')
    return base.rstrip('/')


class API:
    def __init__(self, base):
        self.base = local_base(base)
        self.http = build_opener(ProxyHandler({}), NoRedirect())

    def request(self, path, body=None, allowed=(200,)):
        data = (body if isinstance(body, bytes) else
                None if body is None else json.dumps(body, ensure_ascii=False).encode())
        req = Request(self.base+'/api/'+path, data=data, headers={'Content-Type':'application/json'})
        try:
            with self.http.open(req, timeout=30) as r:
                code, raw = r.status, r.read()
        except HTTPError as exc:
            code, raw = exc.code, exc.read()
        check(code in allowed, f'{path}: HTTP {code} {raw.decode("utf-8","replace")[:200]}')
        return json.loads(raw)


def inspect_scene(scene):
    check(scene['schema'] == 'cde.scene/1' and scene['profile'] == 'core2d/1', 'wrong scene version')
    total=scene['canvas']['frames']
    check(type(total) is int and total > 0 and scene['canvas']['fps']==30, 'invalid frame clock')
    for key in ['nodes','clips','cues']:
        ids = [o['id'] for o in scene[key]]
        check(len(set(ids))==len(ids) and all(ids), 'duplicate or empty id: '+key)
    nodes={n['id']:n for n in scene['nodes']}
    ends={}
    for clip in sorted(scene['clips'], key=lambda v: v['start']):
        a,b=clip['start'],clip['end']
        k=clip['node'],clip['property']
        check(k[0] in nodes and type(a) is type(b) is int and 0<=a<b<=total, f'invalid interval: {clip}')
        check(all(math.isfinite(clip[n]) for n in ['from','to']), 'invalid numeric clip')
        check(clip['ease'] in ('linear','outQuad'), 'unknown easing')
        if k in ends:
            last_frame, last_value = ends[k]
            check(a>=last_frame and clip['from']==last_value, f'overlap/discontinuity on {k}')
        ends[k]=(b,clip['to'])
    clips = {o['id']:o for o in scene['clips']}
    for cue in scene['cues']:
        a,b=cue['range']
        check(0<=a<b<=total and set(cue['clip_ids'])<=clips.keys(), 'invalid cue')
    return nodes


def main_cases():
    for name,text,frames,sign in [
        ('arrival', FULL,120,'+'), ('shorthand',SHORT,120,'+'),
        ('mirror',FULL.replace('由左向右','由右向左'),120,'-'),
        ('long_hold',FULL.replace('停 1 秒','停 2 秒'),150,'+'),
        ('no_return',FULL.replace('，再原路折返 1 秒',''),90,'+')]:
        tr=[['circle','x',0,60,sign],['text','opacity',0,12,'in']]
        if frames!=90:
            tr.append(['circle','x',frames-30,frames,'-' if sign=='+' else '+'])
        yield dict(id=name,text=text,frames=frames,expect='ok',node_types=['circle','text'],
                   caption='到站',tracks=tr,blue=True,no_flash=True,main=True,returns='x' if frames!=90 else None)


def validate_case(case, result):
    status=result['status']
    check(isinstance(result['diagnostics'],list), 'diagnostics must be an array')
    if case['expect']=='refuse':
        check(result['diagnostics'], 'missing rejection reason')
        if status=='preview_only' and case.get('allow_preview'):
            check(result['scene'] is not None, 'missing preview')
            inspect_scene(result['scene'])
            return
        check(status in ('needs_input','blocked') and result.get('scene') is None,
              f"should not export: {case['reason']}, got {status}")
        return
    check(status=='ok', f"unexpected {status}: {str(result['diagnostics'])[:180]}")
    check(isinstance(result['storyboard'],str) and result['storyboard'].strip(), 'empty storyboard')
    scene=result['scene']
    nodes=inspect_scene(scene)
    check(scene['canvas']['frames']==case['frames'], f"frames={scene['canvas']['frames']}, expected {case['frames']}")
    types=sorted(n['type'] for n in nodes.values())
    check(types==sorted(case['node_types']), f"objects={types}, expected {case['node_types']}")
    if 'caption' in case:
        check([n['text'] for n in nodes.values() if n['type']=='text']==[case['caption']], 'quoted content changed')
    if case.get('no_flash'):
        check(scene['camera']['mode']=='fixed', 'camera changed')
        check(all(c['property']!='opacity' or nodes[c['node']]['type']=='text' for c in scene['clips']),
              'unexpected opacity animation')
    if case.get('forbid_alarm'):
        check(not any(q.get('module_hint')=='MOD_ALARM_SHUTTER' for q in scene['cues']), 'negated alarm cue')
    if case.get('blue'):
        rgb=next(n['fill'] for n in nodes.values() if n['type']=='circle')
        r,g,b=bytes.fromhex(rgb.removeprefix('#'))
        check(b>r and b>g,'explicit blue lost')
    if 'asset_ids' in case:
        aid=case['asset_ids'][0]
        check(any(n.get('asset_id')==aid for n in nodes.values()), 'sprite identity')
        asset=next(a for a in scene['assets'] if a['id']==aid)
        path=HERE.parent/'web'/'public'/'prefabs'/(aid+'.png')
        check(asset['url']=='/prefabs/'+aid+'.png' and asset['sha256']==hashlib.sha256(path.read_bytes()).hexdigest(),
              'asset provenance')
    tracks=scene['clips']
    check(not any(c['property'] in case.get('forbidden',[]) for c in tracks), 'forbidden channel')
    for kind,prop,start,end,direction in case['tracks']:
        matching=[c for c in tracks if nodes[c['node']]['type']==kind and c['property']==prop
                  and c['start']==start and c['end']==end]
        check(len(matching)==1, f"missing {kind}.{prop}[{start},{end}): {[(c['property'], c['start'], c['end']) for c in tracks]}")
        clip=matching[0]
        a,b=clip['from'],clip['to']
        ok={'+':b>a,'-':b<a,'in':(a,b)==(0,1),'out':(a,b)==(1,0)}.get(direction, b-a==direction)
        check(ok,f'{kind}.{prop} {a}→{b} expected {direction}')
    check(len(tracks)==len(case['tracks']), f"extra channels: {[c['property'] for c in tracks]}")
    if case.get('returns'):
        path=sorted((c for c in tracks if c['property']==case['returns']),key=lambda c:c['start'])
        check(len(path)==2 and path[0]['node']==path[1]['node'] and path[0]['from']==path[1]['to'], 'not same actor/path')
    if case.get('main'):
        x=next(v for v in tracks if v['property']=='x' and v['start']==0)
        check((x['from'],x['to'])==((1120,160) if case['id']=='mirror' else (160,1120)), 'wrong start/end x')
        check(nodes[x['node']]['x']==x['from'],'first x inconsistent')
        check('到站' in result['storyboard'], 'title missing from storyboard')


def run(api):
    frozen=CASES.read_bytes().replace(b'\r\n',b'\n')
    check(hashlib.sha256(frozen).hexdigest()==LOCKED,'frozen fixture hash mismatch')
    cases=json.loads(frozen)
    check(Counter(c['id'][0] for c in cases)==Counter({g:5 for g in 'ABCDEF'}), 'bad coverage')
    rows=[]
    for c in [*main_cases(),*cases]:
        payload={'text':c['text'],'fps':30,'seed':17,
                 **{k:c[k] for k in ['asset_ids','theme_id','locks'] if k in c}}
        row={'id':c['id'], 'expected':c['expect']}
        try:
            result=api.request('compose',payload)
            row['actual']=result.get('status')
            scene=result.get('scene')
            if result.get('diagnostics'):
                row['diagnostic_codes']=[d['code'] for d in result['diagnostics']]
            if scene:
                row['frames']=scene['canvas']['frames']
                row['scene_sha256']=hashlib.sha256(json.dumps(scene,sort_keys=True,ensure_ascii=False,
                                         allow_nan=False,separators=(',',':')).encode()).hexdigest()
            validate_case(c,result)
            second=api.request('compose',payload)
            check((second.get('status'),second.get('scene'))==(row['actual'],scene),'repeat not deterministic')
            row['pass']=True
        except Exception as exc:
            row.update({'pass':False,'detail':str(exc) or type(exc).__name__})
        rows.append(row)
        print(row['id'],row.get('actual'),row.get('detail','PASS'))
    return rows


def smoke(api, offline=False):
    def catalog():
        controls=api.request('controls')
        check(controls['schema']=='cde.controls/1' and controls['profile']=='core2d/1','controls profile')
        check({'motion.move','appearance.in','motion.return'} <= {a['id'] for a in controls['actions']},
              'missing scene controls')
        cat=api.request('catalog')
        check(len(cat['modules'])==42 and len(cat['primitives'])==60 and len(cat['themes'])==3,'v0.8 catalog')
        check(api.request('health')['status']=='ok' and api.request('samples')['samples'],'health or samples')
        check(len(api.request('prefabs')['assets'])>=6,'missing prefabs')

    def direct():
        raw='雨滴。\n警报未响。\n警报响了。'
        if offline:
            blocked=api.request('direct',{'text':raw},allowed=(422,))
            check(blocked['status']=='blocked' and blocked['error'], 'offline direct must explain the missing model')
            return
        res=api.request('direct',{'text':raw})
        beats=res['timeline']
        check(res['beat_count']==len(beats)==3,'legacy timeline')
        check(res['total_duration_s']>0 and res['theme'] and 'telemetry' in res,'legacy metadata')
        words=[[i['term'] for i in b['lexicon_hits']] for b in beats]
        check('雨滴' in words[0] and '雨' not in words[0],'overlapping keywords')
        check('警报' not in words[1] and '警报' in words[2],'legacy negation')
        check(all(b['module']['id'] and b['duration_s']>0 for b in beats),'empty beat')

    def invalid():
        api.request('compose',b'{invalid',allowed=(400,))
        for body in [{'text':FULL,'fps':0},{'text':FULL,'seed':True},{'text':'标题「未封闭'}, {'text':'A'*4097}]:
            r=api.request('compose',body)
            check(r['status'] in ('blocked','needs_input') and r['scene'] is None,'bad input allowed')

    def validate():
        good=api.request('validate',{'scene':GOLD})
        check(good.get('status') in ('ok','valid') or good.get('valid') is True or good.get('ok') is True,'reference rejected')
        for name, mutate in [
                ('duplicate',lambda s:s['nodes'][1].update(id='dot1')),
                ('unsupported',lambda s:s['clips'][0].update(unknown=True)),
                ('version',lambda s:s.update(schema='cde.scene/77')),
                ('overlap',lambda s:s['clips'][2].update(start=45)),
                ('node',lambda s:s['clips'][2].update(node='unbound')),
                ('range',lambda s:s['clips'][2].update(end=121)),
                ('property',lambda s:s['clips'][2].update(property='notSupported'))]:
            modified=deepcopy(GOLD)
            mutate(modified)
            result=api.request('validate',{'scene':modified},allowed=(200,400,422))
            check(result.get('status') in ('blocked','invalid','error','needs_input') or
                  result.get('valid') is False or result.get('ok') is False or result.get('error'),
                  'validator did not reject '+name)

    def variants():
        # Supplementary cross-case checks: keep these separate from the frozen 30.
        cases=json.loads(CASES.read_text(encoding='utf-8'))
        themes=[api.request('compose',{'text':c['text'],'theme_id':c['theme_id']})['scene']
                for c in cases if c['id'] in ('B1','B2','B3')]
        check(len({s['canvas']['background'] for s in themes})==3,'theme not applied')
        check(all((s['nodes'],s['clips'])==(themes[0]['nodes'],themes[0]['clips']) for s in themes),
              'theme changed identity/timing/explicit color')
        for fps in (12,24,25,60):
            scene=api.request('compose',{'text':FULL,'fps':fps})['scene']
            check(scene['canvas']['fps']==fps and scene['canvas']['frames']==4*fps,'wrong fps conversion')
            path=sorted((c['start'],c['end']) for c in scene['clips'] if c['property']=='x')
            check(path==[(0,2*fps),(3*fps,4*fps)],f'wrong movement frame clock at {fps} fps')
        sprite=api.request('compose',{'text':'精灵向右移动1秒。',
                                      'asset_ids':['prefab_brass_gear_cluster']})['scene']
        sprite['assets'][0]['sha256']='0'*64
        check(api.request('validate',{'scene':sprite})['status']=='blocked','asset hash not validated')
        denied=api.request('validate',{'scene':GOLD,'locks':{'forbid':['x']}})
        check(denied['status']=='blocked','explicit property lock ignored')

    def diagnostics():
        # A refusal for the wrong reason is still an integration failure.
        rows={r['id']:r for r in json.loads(CASES.read_text(encoding='utf-8'))}
        for cid, reason in [('E2','AMBIGUOUS'),('E3','TRACK_CONFLICT'),('E4','PATH_REQUIRED'),
                            ('E5','CAMERA_LOCK'),('F3','POSE_REQUIRED'),('F4','LOCK_CONFLICT')]:
            case=rows[cid]
            body={k:case[k] for k in ('text','asset_ids','locks') if k in case}
            res=api.request('compose',body)
            check(reason in {d['code'] for d in res['diagnostics']}, f'{cid} missing diagnosis: {reason}')
        for cid in ('F1','F2','F5'):
            case=rows[cid]
            res=api.request('compose',{'text':case['text'],'asset_ids':case['asset_ids']})
            if res['status']=='preview_only':
                check(res['scene'].get('preview_only') is True and
                      any(d['code']=='MISSING_ASSET' for d in res['diagnostics']), f'{cid} unmarked placeholder')

    failures={}
    for f in [catalog,direct,invalid,validate,variants,diagnostics]:
        try:
            f()
            print(f.__name__,'PASS')
        except Exception as exc:
            failures[f.__name__]=str(exc) or type(exc).__name__
            print(f.__name__,failures[f.__name__])
    return failures


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--base',default='http://127.0.0.1:8765')
    ap.add_argument('--offline',action='store_true',help='expect legacy direct to require the ONNX model')
    ap.add_argument('--report',type=Path)
    a=ap.parse_args()
    api=API(a.base)
    health=api.request('health')
    rows=run(api)
    failed_smoke=smoke(api,a.offline)
    overall={'utc':datetime.now(timezone.utc).isoformat(),'health':health,'fixture_sha256_lf':LOCKED,
             'mode':'rules-only' if a.offline else 'with-legacy-onnx',
             'smoke_failures':failed_smoke,'cases':rows}
    for key,group in [('primary',rows[:5]),('benchmark',rows[5:])]:
        stats={'count':len(group),'passed':sum(r['pass'] for r in group),
               'correct_execution':sum(r['pass'] and r['expected']=='ok' for r in group),
               'correct_refusal_or_preview':sum(r['pass'] and r['expected']=='refuse' for r in group),
               'preview_count':sum(r.get('actual')=='preview_only' for r in group),
               'statuses':dict(Counter(r.get('actual','no_response') for r in group))}
        overall[key]=stats
        print(key,stats)
    if a.report:
        a.report.write_text(json.dumps(overall,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    sys.exit(int(bool(failed_smoke or any(not r['pass'] for r in rows))))
