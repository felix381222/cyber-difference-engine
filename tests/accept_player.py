#!/usr/bin/env python3
"""Exercise the real local Studio via Chromium. Requires playwright & Pillow."""
import argparse
import base64
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit
from zipfile import ZipFile

from PIL import Image, ImageChops
from playwright.sync_api import expect, sync_playwright
from accept_compose import FULL, GOLD, check, local_base, main_cases, validate_case


def control(page, name):
    return page.get_by_test_id('scene-'+name)


def seek(page, frame):
    control(page,'seek').fill(str(frame))
    canvas=control(page,'canvas')
    expect(canvas).to_have_attribute('data-frame',str(frame))
    url=canvas.evaluate('c=>c.toDataURL("image/png")')
    return base64.b64decode(url.split(',')[1])


def load(page, obj):
    control(page,'import').set_input_files({
        'name':'test.scene.json','mimeType':'application/json',
        'buffer':json.dumps(obj,ensure_ascii=False).encode()})
    expect(control(page,'import')).to_be_enabled()


def download(page, button):
    with page.expect_download(timeout=90000) as out:
        control(page,button).click()
    return out.value.path().read_bytes()


def pixels(raw):
    with Image.open(BytesIO(raw)) as img:
        check(img.format=='PNG' and img.size==(1280,720), 'bad frame dimensions/format')
        return img.convert('RGB')


def digest(img):
    return hashlib.sha256(img.tobytes()).hexdigest()


def sequence(page, report):
    # Independent geometry oracle; no imports from the Studio evaluator.
    raw=download(page,'export')
    frames={}
    with ZipFile(BytesIO(raw)) as zipf:
        check(json.loads(zipf.read('scene.json'))==GOLD,'archive lost scene data')
        meta=json.loads(zipf.read('manifest.json'))
        check([meta[k] for k in ('frames','first','last','duration_s','fps')]==[120,0,119,4,30],
              'archive frame clock')
        check([f for f in zipf.namelist() if f.endswith('.png')]==[f'frames/{i:06d}.png' for i in range(120)],
              'dropped, duplicated or unordered frames')
        bg=(21,24,25)
        brightness=[]
        for i in range(120):
            im=pixels(zipf.read(f'frames/{i:06d}.png'))
            x=round(160+960*i/59 if i<60 else 1120 if i<90 else 1120-960*(i-90)/29)
            check(im.getpixel((x,390))==(57,139,255),f'wrong dot position at {i}')
            blank=Image.new('RGB',im.size,bg)
            diff=ImageChops.difference(im,blank)
            bounds=diff.crop((0,300,1280,720)).getbbox()
            check(bounds and abs(bounds[0]-(x-36))<=1 and abs(bounds[2]-(x+36))<=1,
                  f'wrong path/size or extraneous layer at {i}')
            peak=diff.crop((500,100,780,260)).getextrema()[0][1]
            brightness.append(peak)
            check(abs(peak-round((248-bg[0])*(1-(1-min(i/11,1))**2)))<=3,f'title opacity at {i}: {peak}')
            diff.paste((0,0,0),(500,100,780,260))
            diff.paste((0,0,0),(x-38,352,x+38,428))
            check(diff.getbbox() is None,f'unexpected layer at {i}')
            frames[i]=digest(im)
    check(len(set(frames[i] for i in range(59,91)))==1,'hold drift')
    check(frames[0]!=frames[119],'title not persistent')
    for i in (90,0,119,11,60,89,59,31,100,119,0):
        check(digest(pixels(seek(page,i)))==frames[i],f'export vs random seek differs at {i}')
    report.update({'frames':len(frames),'title_red_delta':brightness[:12],
                   'rgb_sha256':{i:frames[i] for i in (0,11,59,60,89,90,119)}})


def edit(page,report):
    page.get_by_text('局部重编',exact=False).first.click()
    lock=page.get_by_role('checkbox',name='锁定对象')
    lock.check()
    for button in ('compose','import','apply'):
        expect(control(page,button)).to_be_disabled()
    lock.uncheck()
    page.locator('select[name=shape]').select_option('rect')
    page.locator('input[name=to]').fill('850')
    control(page,'apply').click()
    expect(control(page,'status')).to_contain_text('edited')
    modified=json.loads(download(page,'download'))
    check(modified['nodes'][0]['type']=='rect' and modified['nodes'][1]==GOLD['nodes'][1],
          'replacement changed unrelated content')
    check(modified['clips'][0]['to']==modified['clips'][2]['from']==850,'return track disconnected')
    check(modified['clips'][1]==GOLD['clips'][1], 'unrelated title track changed')
    report['locked_edit_continuity']=True


def isolated(page, report):
    load(page,GOLD)
    expect(control(page,'status')).to_contain_text('imported')
    check(json.loads(download(page,'download'))==GOLD, 'JSON round trip')
    seek(page,115)
    control(page,'play').click()
    expect(control(page,'canvas')).to_have_attribute('data-frame','119')
    sequence(page,report)
    # An import error must be visible and cannot replace the last good scene.
    for name, update in [('schema',lambda s:s.update(schema='cde.scene/9')),
                         ('overlap',lambda s:s['clips'][2].update(start=30)),
                         ('instruction',lambda s:s['clips'][0].update(property='unknown'))]:
        bad=deepcopy(GOLD)
        update(bad)
        load(page,bad)
        expect(page.get_by_role('alert')).to_contain_text('未导入')
        check(json.loads(download(page,'download'))==GOLD,'invalid import replaced scene: '+name)
        load(page,GOLD)
        expect(page.get_by_role('alert')).to_have_count(0)
    edit(page,report)
    load(page,dict(GOLD,preview_only=True))
    expect(control(page,'status')).to_contain_text('preview_only')
    for button in ('export','download','storyboard'):
        expect(control(page,button)).to_be_disabled()
    report['rejected_imports']=['schema','overlap','instruction']
    report['preview_exports_disabled']=True


def compose(page, text):
    control(page,'input').fill(text)
    with page.expect_response(lambda r:urlsplit(r.url).path=='/api/compose') as result:
        control(page,'compose').click()
    data=result.value.json()
    expect(control(page,'compose')).to_be_enabled()
    expect(control(page,'status')).to_contain_text(data['status'])
    return data


def examples(page,report):
    report['examples']={}
    for name,frames in [('卡片',75),('条形图',90),('流程',90),('计数',60),('贴图',60)]:
        page.get_by_role('button',name=name,exact=True).click()
        result=compose(page,control(page,'input').input_value())
        check(result['status']=='ok',name+' did not compile')
        scene=json.loads(download(page,'download'))
        check(scene==result['scene'] and scene['canvas']['frames']==frames,name+' export/clock')
        nodes=scene['nodes']
        clips=scene['clips']
        strings=[n['text'] for n in nodes if n['type']=='text']
        if name=='卡片':
            check(strings==['新消息'] and any(c['property']=='y' and c['from']>c['to'] for c in clips),'card')
        elif name=='条形图':
            bars=sorted((c['start'],c['to']) for c in clips if c['property']=='height')
            check(strings==['20','60','90'] and [a for a,b in bars]==[0,30,60] and
                  len({b/v for (a,b),v in zip(bars,(20,60,90))})==1,'bar chart labels or proportions')
        elif name=='流程':
            check([s for s in strings if s!='→']==['输入','解析','输出'] and strings.count('→')==2,'flow')
        elif name=='计数':
            check(nodes[0]['suffix']=='%' and nodes[0]['value']==0 and clips[0]['to']==80,'counter units')
        else:
            check(nodes[0]['asset_id']=='prefab_brass_gear_cluster' and
                  any(c['property']=='rotation' and c['to']==360 for c in clips),'sprite binding or rotation')
        check(digest(pixels(seek(page,0)))!=digest(pixels(seek(page,frames-1))),name+' static output')
        report['examples'][name]=frames
    bad=deepcopy(scene)
    bad['assets'][0]['sha256']='0'*64
    load(page,bad)
    expect(page.get_by_role('alert')).to_contain_text('未导入')
    check(json.loads(download(page,'download'))==scene,'mismatched hash replaced scene')
    report['changed_asset_rejected']=True
    page.get_by_role('checkbox',name='本地贴图').uncheck()
    missing=compose(page,'精灵向左移动1秒。')
    check(missing['status']=='preview_only' and missing['scene']['preview_only'],'missing sprite not flagged')
    for button in ('download','storyboard','export'):
        expect(control(page,button)).to_be_disabled()
    report['missing_sprite_export_disabled']=True


def connected(page, report):
    result=compose(page,FULL)
    validate_case(next(main_cases()),result)
    compiled=json.loads(download(page,'download'))
    check(compiled==result['scene'],'downloaded JSON differs from server')
    check(download(page,'storyboard').decode('utf-8-sig')==result['storyboard'],'downloaded storyboard differs')
    keyframes={f:digest(pixels(seek(page,f))) for f in (0,59,60,89,90,119)}
    check(len({keyframes[f] for f in (59,60,89,90)})==1 and len(set(keyframes.values()))==3,
          'compiled playback not matching movement and hold')
    report['compiled_json_md']=True
    report['compiled_rgb_sha256']=keyframes
    examples(page,report)
    denied=compose(page,'圆点原路折返1秒。')
    check(denied['status'] in ('needs_input','blocked') and denied['scene'] is None,'bad return accepted')
    expect(control(page,'canvas')).to_have_count(0)
    expect(control(page,'export')).to_have_count(0)
    report['invalid_return']=denied['status']
    return compiled,keyframes


def run(browser, base, online):
    report={'utc':datetime.now(timezone.utc).isoformat(),'chromium':browser.version,'tests':{}}
    compiled=None
    for name, offline in [('connected',False),('isolated',True)]:
        if not online and not offline:
            report['tests'][name]={'status':'not_run'}
            continue
        rec={'api_requests':[],'page_errors':[],'blocked_external':[]}
        report['tests'][name]=rec
        ctx=browser.new_context(accept_downloads=True, service_workers='block')
        def handler(route):
            u=urlsplit(route.request.url)
            if u.scheme in ('http','https') and ('%s://%s'%(u.scheme,u.netloc))!=base:
                rec['blocked_external'].append(u.hostname)
                return route.abort()
            if u.path.startswith('/api/'):
                rec['api_requests'].append(u.path)
                if offline:
                    return route.abort()
            route.continue_()
        ctx.route('**/*',handler)
        page=ctx.new_page()
        page.set_default_timeout(10000)
        page.on('pageerror',lambda error:rec['page_errors'].append(str(error)[:200]))
        try:
            page.goto(base+'/#scene')
            expect(control(page,'canvas')).to_be_visible()
            if offline:
                if compiled:
                    load(page,compiled)
                    expect(control(page,'status')).to_contain_text('imported')
                    for f,ref in keyframes.items():
                        check(digest(pixels(seek(page,f)))==ref,f'compiled JSON playback mismatch: {f}')
                    rec['replayed_compiled_json']=True
                isolated(page,rec)
                check(not rec['api_requests'],'replay contacted API')
            else:
                compiled,keyframes=connected(page,rec)
            check(not rec['page_errors'],'browser errors')
            rec['status']='pass'
        except Exception as exc:
            rec.update(status='fail',detail=str(exc)[:750])
        finally:
            ctx.close()
    return report


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--base',default='http://127.0.0.1:5173')
    ap.add_argument('--chromium',help='use a specific local Chromium executable')
    ap.add_argument('--isolated-only',action='store_true',help='run without an API server')
    ap.add_argument('--report',type=Path)
    args=ap.parse_args()
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=args.chromium,headless=True,
                                 args=['--disable-dev-shm-usage','--disable-gpu'])
        try:
            report=run(browser,local_base(args.base),not args.isolated_only)
        finally:
            browser.close()
    output=json.dumps(report,indent=2,ensure_ascii=False)
    print(output)
    if args.report:
        args.report.write_text(output+'\n',encoding='utf-8')
    sys.exit(int(any(test['status']=='fail' for test in report['tests'].values())))
