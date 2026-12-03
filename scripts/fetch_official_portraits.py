from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urljoin
from html.parser import HTMLParser
from PIL import Image
from io import BytesIO
import json, concurrent.futures
root = Path(__file__).resolve().parents[1]
data = json.loads((root/'content/citizen-guide.json').read_text(encoding='utf-8'))
class Images(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images=[]
    def handle_starttag(self, tag, attrs):
        if tag=='img': self.images.append(dict(attrs))
def get(url, referer):
    req=Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':referer})
    with urlopen(req,timeout=25) as r: return r.read(12_000_000)
def save(p):
    try:
        target=root/p['photo']
        if target.exists():
            with Image.open(target) as im: im.verify()
            return p['name']+': existing'
        url=p.get('photoUrl')
        if not url:
            parser=Images()
            parser.feed(get(p['photoPage'],p['photoPage']).decode('utf-8',errors='replace'))
            candidates=[x for x in parser.images if p['name'] in x.get('alt','') and ('사진' in x.get('alt','') or '프로필' in x.get('alt','')) and x.get('src')]
            if len(candidates)!=1: raise ValueError('No unique labeled official portrait')
            url=urljoin(p['photoPage'],candidates[0]['src'])
        raw=get(url,p['photoSource'])
        im=Image.open(BytesIO(raw));im.load()
        if im.width<60 or im.height<80: raise ValueError('Image too small')
        im.thumbnail((600,800))
        target.parent.mkdir(parents=True,exist_ok=True)
        im.convert('RGB').save(target,'JPEG',quality=92)
        return p['name']+': saved'
    except Exception as exc:
        return p['name']+': FAILED '+str(exc)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    results=list(pool.map(save,data['people']))
print('\n'.join(results))
if not any((root/p['photo']).exists() for p in data['people']): raise SystemExit('No portrait downloaded')
