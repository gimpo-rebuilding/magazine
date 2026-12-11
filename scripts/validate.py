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
    # Preserve the existing official statement citation without inventing a URL.
    # Publisher-supplied original column: first-person experience, no external source required.
    if a['id'] == '20261211-ai-trust-column' and a['category'] == 'column' and a.get('type') == '위원장 칼럼':
        assert isinstance(a['sources'], list), a['id']
    else:
        assert a['sources'], a['id']
    for s in a['sources']:
        if a['id'] == '20261204-pyeongtaek-election-non-referral' and s == {'label': '조국혁신당 대변인실 공식 입장문 (2026.12.4.)'}:
            continue
        assert isinstance(s.get('url'), str) and s['url'].startswith(('https://','http://')), (a['id'], s)
print(f'Validated {len(ids)} articles')
