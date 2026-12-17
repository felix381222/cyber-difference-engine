import pathlib, json, hashlib,sys,subprocess,threading,collections
from server.director_engine import CyberDirectorService
from server.control_registry import ACTIONS
from server.api import ThreadingHTTPServer, make_handler
out=pathlib.Path(sys.argv[1])
spec=json.loads(pathlib.Path('tools/intent_corpus/training_corpus_spec.json').read_text(encoding='utf8'))
seeds=spec['seeds']
s=CyberDirectorService(offline=True)
stats={'commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'seeds':len(seeds),'families':len(set(i['family_id'] for i in seeds)), 'splits':collections.Counter(i['split'] for i in seeds),'actions':collections.Counter(e['action'] for i in seeds for e in i['target']['events']),'statuses':collections.Counter(),'fingerprints':0,'mismatches':[],'probes':[]}
stats['missing']=sorted(set(ACTIONS)-stats['actions'].keys())
opts={k:spec['profile'][k] for k in ('fps','seed','theme_id','locks')}
for i in seeds:
 r=s.compose(i['canonical_text'],**opts)
 t=i['target']
 stats['statuses'][r['status']]+=1
 ref=i['compiler_reference']
 h=hashlib.sha256(json.dumps(r['scene'],sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest() if r['scene'] is not None else None
 if h and ref and h==ref['scene_sha256']:stats['fingerprints']+=1
 if r['status']!=t['expected_status'] or (t['reason'] and t['reason'] not in {d['code'] for d in r['diagnostics']}) or h!=(ref and ref['scene_sha256']):stats['mismatches'].append(i['seed_id'])
for line in pathlib.Path('docs/intent-training-plan.md').read_text(encoding='utf8').splitlines():
 if line.startswith('| ') and line.endswith(' |') and '。' in line.split('|')[2] and len(stats['probes'])<6:
  msg=line.split('|')[2].strip()
  r=s.compose(msg,**opts)
  stats['probes'].append([msg,r['status'],[d['code'] for d in r['diagnostics']]])
for msg in ['圆点向右移动1秒，同时向左移动1秒。','让圆点用1秒往右挪，同时也花1秒往左挪。']:
 r=s.compose(msg,**opts)
 stats['probes'].append([msg,r['status'],[d['code'] for d in r['diagnostics']]])
print(stats,flush=True)
(out/'seeds-and-probes.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding='utf8')
with ThreadingHTTPServer(('127.0.0.1',0),make_handler(s)) as http:
 threading.Thread(target=http.serve_forever,daemon=True).start()
 try:
  res=subprocess.run([sys.executable,'-B','-S','tests/accept_compose.py','--offline','--base',f'http://127.0.0.1:{http.server_port}','--report',str(out/'api.json')],timeout=90)
 finally:http.shutdown()
sys.exit(res.returncode)
