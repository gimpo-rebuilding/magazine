import json, pathlib, re
root=pathlib.Path(__file__).resolve().parents[1]
config=json.loads((root/'config/site.json').read_text())
data=json.loads((root/'content/articles.json').read_text())
cats={x[0] for x in config['categories']}
ids=set()
for a in data['articles']:
    assert all(k in a for k in ('id','title','category','date','body','sources')), a
    assert re.fullmatch(r'[a-z0-9-]+',a['id']) and a['id'] not in ids
    ids.add(a['id'])
    assert a['category'] in cats and isinstance(a['body'],list)
    assert a['sources'] and all(s['url'].startswith(('https://','http://')) for s in a['sources'])
print(f'Validated {len(ids)} articles')
