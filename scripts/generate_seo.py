from pathlib import Path
from article_video import segments, video_html, validate_videos
import json, html, re
from series06_layout import ID as SERIES06_ID, STYLE as SERIES06_STYLE, render as render_series06
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
from xml.etree import ElementTree as ET
root=Path(__file__).resolve().parents[1]
url='https://gimpo-rebuilding.github.io/magazine/'
data=json.loads((root/'content/articles.json').read_text(encoding='utf-8'))
cats=dict(json.loads((root/'config/site.json').read_text(encoding='utf-8'))['categories'])
e=lambda x:html.escape(str(x or ''),quote=True)
loc=lambda a:url+'articles/'+a['id']+'.html'
index=root/'index.html'
template=index.read_text(encoding='utf-8')
# Keep absolute PWA manifest, icon and install script links in generated pages.
# The installation script registers the network-only service worker.
def main_replace(s, body):
    return re.sub(r'(<main\b[^>]*>).*?(</main>)',lambda m:m[1]+body+m[2],s,count=1,flags=re.S)
def linkify(s):
    return re.sub(r'(https?://[^\s)&<]+|(?<![\w@.-])(?:[a-z0-9-]+\.)+(?:kr|com|net|org|io)(?:/[^\s)&<]*)?)',lambda m:'<a href="'+(m[0] if m[0].startswith('http') else 'https://'+m[0])+'" target="_blank" rel="noopener noreferrer">'+m[0]+'</a>',s,flags=re.I)
def lead(a):
    return next((re.sub(r'\*\*|__', '', str(p)).strip() for p in a.get('body', []) if str(p).strip()), a.get('summary',''))
def meta(a):
    return f'<meta name="description" content="{e(lead(a))}"><link rel="canonical" href="{loc(a)}"><meta property="og:title" content="{e(a["title"])}"><meta property="og:description" content="{e(lead(a))}"><meta property="og:url" content="{loc(a)}"><meta property="og:type" content="article">'+(f'<meta property="og:image" content="{e(a["image"] if a["image"].startswith(("https://","http://")) else url+a["image"])}">' if a.get('image') else '')+f'<link rel="alternate" type="application/rss+xml" title="김포 매거진 RSS" href="{url}rss.xml">'
articles=root/'articles'
articles.mkdir(exist_ok=True)
chart_path=root/'content/series02-charts.json'
chart_data=json.loads(chart_path.read_text(encoding='utf-8')) if chart_path.is_file() else {}
series=[a for a in data['articles'] if a['id'] in ('20261206-gimpo-transport-series-01','20261207-gimpo-transport-series-02','20261212-gimpo-transport-series-03','20261216-gimpo-transport-series-04','20261220-gimpo-transport-series-05',SERIES06_ID)]
series_titles=['도시의 성장, 교통망의 역사','골드라인, 무엇이 잘못되었는가','목련꽃은 피었지만','서울 5호선, 김포까지의 험난한 여정','김부선에서 GTX-D까지','김포의 새로운 광역도로망','김포의 미래 교통지도','약속에서 개통까지']
intent_style='font-size:0.875em;line-height:1.65;color:#526071;margin:20px 0 24px;padding:0 0 20px;border-bottom:1px solid #a9b8ca;'
def series_index(a):
    parts={int(x['id'][-2:]):x for x in series}
    out='<h2 class="feature-heading">특별기획 전체 연재 목차</h2>'
    for n,t in enumerate(series_titles,1):
        label=e(f'제{n}편. {t}')
        if n in parts and parts[n]['id']==a['id']: label=f'<strong>{label} (현재 편)</strong>'
        elif n in parts: label=f'<a href="{loc(parts[n])}">{label}</a>'
        else: label+=' (발행 예정)'
        out+=f'<p>{label}</p>'
    return out
series03_path=root/'content/series03-charts.json'
series03_data=json.loads(series03_path.read_text(encoding='utf-8')) if series03_path.is_file() else {}
for a in data['articles']:
    assert re.fullmatch('[a-z0-9-]+',a['id'])
    validate_videos(a,root)
    im=''
    if a.get('image'):
        im=f'<figure><img src="{e(a["image"] if a["image"].startswith(("https://","http://")) else url+a["image"])}" alt="{e(a.get("imageAlt"))}" style="width:100%;height:auto">'+(f'<figcaption>{e(a["imageCaption"])}</figcaption>' if a.get('imageCaption') else '')+'</figure>'
    body=f'<article class="article"><a href="{url}?section={e(a["category"])}">{e(cats.get(a["category"]))}</a><h1>{e(a["title"])}</h1><div class="date">{e(a["date"])} · {e(a.get("type"))}</div>'
    body+="<div class=\"article-share\" style=\"display:flex;justify-content:flex-end;gap:8px;flex-wrap:wrap;margin:12px 0 18px\"><button type=\"button\" id=\"gm-copy-link\" aria-label=\"기사 링크 복사\" style=\"display:inline-flex;align-items:center;gap:6px;padding:8px 12px;border:1px solid #1764b0;border-radius:6px;background:transparent;color:#1764b0;font:inherit;cursor:pointer\"><svg aria-hidden=\"true\" width=\"18\" height=\"18\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\"><rect x=\"8\" y=\"8\" width=\"12\" height=\"12\" rx=\"2\"/><path d=\"M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2\"/></svg><span>링크 복사</span></button><button type=\"button\" id=\"gm-share-link\" aria-label=\"기사 공유하기\" style=\"display:inline-flex;align-items:center;gap:6px;padding:8px 12px;border:1px solid #1764b0;border-radius:6px;background:transparent;color:#1764b0;font:inherit;cursor:pointer\"><svg aria-hidden=\"true\" width=\"18\" height=\"18\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\"><circle cx=\"18\" cy=\"5\" r=\"3\"/><circle cx=\"6\" cy=\"12\" r=\"3\"/><circle cx=\"18\" cy=\"19\" r=\"3\"/><path d=\"m9 10 6-4m-6 8 6 4\"/></svg><span>공유하기</span></button><span id=\"gm-share-status\" role=\"status\" aria-live=\"polite\" style=\"font-size:.85rem\"></span></div>"
    if a['id']==SERIES06_ID:
        body+=render_series06(a,url,e,linkify)+f'<p><a href="{url}">김포 매거진 홈</a></p></article>'
    if a['id']!=SERIES06_ID and a.get('imagePlacement') not in ('after-body','thumbnail-only'):
        body+=im
    charts={}
    if a['id']!=SERIES06_ID:
        is_series=a in series
        charts=chart_data if a['id']=='20261207-gimpo-transport-series-02' else {}
        if a['id']=='20261212-gimpo-transport-series-03': charts=series03_data
        if a['id']=='20261216-gimpo-transport-series-04': charts=json.loads((root/'content/series04-charts.json').read_text(encoding='utf-8'))
        if a['id']=='20261220-gimpo-transport-series-05': charts=json.loads((root/'content/series05-charts.json').read_text(encoding='utf-8'))
        in_intent=False
        for i,p in enumerate(a['body']):
            heading=a.get('headings',{}).get(str(i))
            if is_series and heading=='특별기획 전체 연재 목차': break
            if is_series and heading=='기획의도':
                body+=f'<section class="series-intent" aria-label="기획의도" style="{intent_style}"><h2 class="feature-heading" style="font-size:1.05rem;margin:0 0 12px;">기획의도</h2>'
                in_intent=True
            elif heading: body+=f'<h2 class="feature-heading">{e(heading)}</h2>'
            for part in segments(p,[v for v in a.get('videos',[]) if v.get('after')==i]):
                if isinstance(part,dict):
                    body+=video_html(part,url)
                    continue
                paragraph=linkify(e(part))
                if in_intent and part.startswith('**') and part.endswith('**'): paragraph=f'<strong>{e(part[2:-2])}</strong>'
                if in_intent: body+=f'<p style="font-size:inherit;line-height:inherit;margin:0 0 10px;">{paragraph}</p>'
                else: body+=f'<p>{paragraph}</p>'
            if in_intent and i==(0 if a['id'] in ('20261212-gimpo-transport-series-03','20261216-gimpo-transport-series-04') else 8):
                body+='</section>'
                in_intent=False
            for block in charts.get('blocks',{}).get(str(i),[]): body+=block
            for t in a.get('tables',[]):
                if t.get('after')==i:
                    head=''.join(f'<th style="border:1px solid #cbd5e1;padding:8px;background:#f1f5f9;text-align:left">{e(c)}</th>' for c in t.get('head',[]))
                    rows=''.join('<tr>'+''.join(f'<td style="border:1px solid #cbd5e1;padding:8px">{e(c)}</td>' for c in r)+'</tr>' for r in t.get('rows',[]))
                    body+=f'<div style="overflow-x:auto;margin:16px 0"><table style="border-collapse:collapse;width:100%;font-size:.95rem"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
            for f in a.get('figures',[]):
                if f.get('after')==i and f.get('image','').startswith(('assets/','https://')):
                    image_url=url+f['image'] if f['image'].startswith('assets/') else f['image']
                    original=f.get('sourceUrl','')
                    fallback=f'<a class="photo-fallback" href="{e(original)}">원본 사진 보기</a>' if original.startswith('https://') else ''
                    body+=f'<figure class="feature-figure"><img src="{e(image_url)}" alt="{e(f.get("alt"))}" loading="lazy" onerror="this.hidden=true"><figcaption>{e(f.get("caption"))} {fallback}</figcaption></figure>'
        if in_intent: body+='</section>'
        if is_series: body+=series_index(a)
        if a.get('imagePlacement')=='after-body': body+=im
        body+='<div class="sources"><h2>원문 및 자료</h2>'+''.join(f'<p><a href="{e(s["url"])}">{e(s["label"])}</a></p>' for s in a.get('sources',[]) if (s.get('url') or '').startswith(('https://','http://')))+'</div>'+f'<p><a href="{url}">김포 매거진 홈</a></p></article>'
    page=re.sub(r'<title>.*?</title>.*?(?=<link rel="stylesheet")',lambda _:f'<title>{e(a["title"])} | 김포 매거진</title>'+meta(a),template,count=1,flags=re.S)
    # Keep the shared seasonal reader masthead; omit homepage-only runtime scripts.
    page=re.sub(r'<script defer src="([^"]+)"></script>',lambda m:m[0] if m[1].split("?")[0]=="/magazine/assets/js/seasonal-masthead.js" else "",page)
    page=page.replace('</head>','<script async src="/magazine/assets/js/analytics.js?v=2"></script></head>') if '/magazine/assets/js/analytics.js' not in page else page
    page=page.replace('href="assets/css/','href="../assets/css/').replace('href="./"','href="../"').replace('src="assets/ci/','src="../assets/ci/').replace('href="greeting.html"','href="../greeting.html"')
    page=page.replace('<nav id="nav" aria-label="섹션"></nav>','<nav id="nav" aria-label="섹션">'+''.join(f'<a href="{url}?section={k}">{e(v)}</a>' for k,v in cats.items())+f'<a href="{url}citizen.html">김포 시민안내</a><a href="{url}voice.html">김포시민의 목소리</a><a href="{url}greeting.html">위원장 인사말</a><a href="{url}?search=">검색</a></nav>')
    page=page.replace('<div class="edition" id="edition"></div>',f'<div class="edition">{e(a["date"])}</div>')
    page=page.replace('</body>',"<script id=\"gm-article-share-script\">(function(){const c=document.getElementById('gm-copy-link'),s=document.getElementById('gm-share-link'),status=document.getElementById('gm-share-status');if(!c||!s)return;const url=document.querySelector('link[rel=\"canonical\"]').href,title=document.querySelector('article h1').textContent;async function copy(){try{await navigator.clipboard.writeText(url);status.textContent='복사 완료';}catch(e){window.prompt('기사 주소',url)}}c.addEventListener('click',copy);s.addEventListener('click',async function(){if(navigator.share){try{await navigator.share({title,url})}catch(e){if(e.name!=='AbortError')await copy()}}else await copy()})})();</script>"+'</body>')
    if a['id']==SERIES06_ID: page=page.replace('</head>',SERIES06_STYLE+'</head>')
    if charts:
        page=page.replace('</head>',charts['style']+'</head>').replace('</body>',charts['script']+'</body>')
    (articles/(a['id']+'.html')).write_text(main_replace(page,body),encoding='utf-8')
listing='<h1>김포 매거진</h1><p><a href="citizen.html">김포 시민안내</a> · <a href="voice.html">김포시민의 목소리</a></p><p>김포 지역뉴스와 생활정책, 혁신당 소식, 위원장 칼럼</p><ul>'+''.join(f'<li><a href="{loc(a)}">{e(a["title"])}</a> <span>{e(a["date"])}</span></li>' for a in data['articles'])+'</ul>'
index.write_text(main_replace(template,listing),encoding='utf-8')
sm=ET.Element('urlset',xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
for u in [url,url+'greeting.html',url+'citizen.html',url+'voice.html']:
    ET.SubElement(ET.SubElement(sm,'url'),'loc').text=u
for a in data['articles']:
    n=ET.SubElement(sm,'url')
    ET.SubElement(n,'loc').text=loc(a)
    ET.SubElement(n,'lastmod').text=a.get('updated') or a['date']
ET.ElementTree(sm).write(root/'sitemap.xml',encoding='utf-8',xml_declaration=True)
rss=ET.Element('rss',version='2.0')
channel=ET.SubElement(rss,'channel')
for k,v in [('title','김포 매거진'),('link',url),('description','김포 지역뉴스, 생활정책, 혁신당 소식 및 위원장 칼럼'),('language','ko')]:
    ET.SubElement(channel,k).text=v
for a in data['articles']:
    item=ET.SubElement(channel,'item')
    for k,v in [('title',a['title']),('link',loc(a)),('guid',loc(a)),('description',a.get('summary','')),('pubDate',format_datetime(datetime.fromisoformat(a['date']+'T00:00:00+09:00')))]:
        ET.SubElement(item,k).text=v
ET.ElementTree(rss).write(root/'rss.xml',encoding='utf-8',xml_declaration=True)
# Regenerate article previews from the current main branch.
print(f'Generated {len(data["articles"])} search pages, sitemap and RSS')
