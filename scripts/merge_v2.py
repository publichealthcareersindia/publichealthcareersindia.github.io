"""Merge reviewed additions without deleting owner edits or archives."""
import json
from pathlib import Path
p=Path('dist/data/jobs.json')
jobs=json.loads(p.read_text())
new=json.loads(Path('jobs-v2.json').read_text())
old_ids={j['id'] for j in json.loads(Path('dist/data/archive.json').read_text())}
by={j['id']:j for j in jobs}
for j in new:
 if j['id'] in old_ids: continue
 if j['id'] not in by: by[j['id']]=j
 elif j['id'] in ('wb-howrah-2660-phm','nhsrc-chrh-hpip-202612'):
  by[j['id']]['degree']=list(dict.fromkeys(by[j['id']]['degree']+j['degree']))
  if j['id']=='wb-howrah-2660-phm':by[j['id']]['eligibility']=j['eligibility']
p.write_text(json.dumps(list(by.values()),ensure_ascii=False,indent=2)+'\n')
