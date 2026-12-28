"""Dedicated magazine layout for the sixth transport feature.

Article data provides paragraph, heading, table and figure order.
No research notes or fixed paragraph indices are injected into the feature.
"""
import html
import re
from article_video import segments, video_html

ID = '20261227-gimpo-transport-series-06'
STYLE = """<style id="gm-series06-style">
.s6{--ink:#16334b;--teal:#087e83;--line:#d6e0e4;color:var(--ink);min-width:0}
.s6 .s6-deck{font-size:clamp(19px,3vw,25px);font-weight:650;color:#43647b;line-height:1.55;margin:0 0 18px;word-break:keep-all}
.s6 .s6-hero,.s6 .feature-figure{margin:20px 0 30px}
.s6 figure img{display:block;width:100%;height:auto;border-radius:8px}
.s6 figure figcaption{font-size:13px;line-height:1.6;text-align:left;color:#536678;margin-top:8px;overflow-wrap:anywhere}
.s6 .s6-zoom{font-size:13px;display:inline-block;margin-top:5px}
.s6 .s6-intent{border-top:1px solid #b9c8ce;border-bottom:1px solid #b9c8ce;padding:14px 0;margin:22px 0}
.s6 .s6-intent h2{font-size:17px;margin:0 0 10px;color:var(--teal)}
.s6 .s6-intent p{font-size:14px;line-height:1.8;margin:0 0 10px;color:#41576b}
.s6 .s6-intent p:last-child{margin-bottom:0;font-weight:700}
.s6 .s6-toc{margin:26px 0;background:#fff;border:1px solid var(--line);border-radius:12px;padding:18px 20px}
.s6 .s6-toc strong{font-size:16px;color:var(--teal)}
.s6 .s6-toc ol{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 28px;padding-left:22px;margin:12px 0 0}
.s6 .s6-toc li{font-size:14px;line-height:1.5;margin:2px 0}
.s6 a{overflow-wrap:anywhere}
.s6 section{scroll-margin-top:20px}
.s6 .feature-heading{font-size:clamp(23px,4.5vw,30px);line-height:1.4;border-top:2px solid #9fc4c6;padding-top:22px;margin:48px 0 18px;word-break:keep-all}
.s6 h3{font-size:clamp(18px,4vw,21px);line-height:1.5;margin:27px 0 10px;color:#08747a}
.s6 p{font-size:17px;line-height:1.8;margin:0 0 15px;white-space:normal;word-break:keep-all;overflow-wrap:anywhere}
.s6 .s6-note{font-size:13px;line-height:1.7;color:#52687b;background:#f0f3f4;padding:10px 13px;border-radius:5px;margin:8px 0 20px}
.s6 .s6-paths{background:#edf3f3;border-radius:10px;padding:16px 18px 16px 38px;margin:16px 0 20px}
.s6 .s6-paths li{padding:3px 0;font-size:16px;line-height:1.75;word-break:keep-all}
.s6 .s6-table{margin:26px 0 12px}
.s6 .s6-table table{width:100%;border-collapse:collapse;table-layout:fixed;background:#fff;font-size:14px;line-height:1.55}
.s6 .s6-table caption{text-align:left;color:#08747a;font-weight:750;font-size:16px;line-height:1.5;margin-bottom:10px}
.s6 .s6-table th,.s6 .s6-table td{padding:10px 11px;border-bottom:1px solid var(--line);vertical-align:top;text-align:left;word-break:keep-all;overflow-wrap:anywhere}
.s6 .s6-table th{background:#e2eeee;color:#16465a;font-weight:700}
.s6 .s6-table tbody tr:nth-child(even){background:#f6f8f8}
.s6 .s6-table td:first-child{font-weight:700}
.s6 .s6-table .s6-label{display:none}
.s6 .s6-table.cols-7 table{table-layout:auto}
.s6 .s6-end{background:#eaf1f3;border-radius:10px;padding:20px;margin:30px 0}
.s6 .s6-series a{display:inline-block}
.s6 .s6-series li{margin:8px 0;line-height:1.45}
.s6 .s6-sources{margin:25px 0;border:1px solid var(--line);padding:14px 18px;border-radius:8px;background:#fff}
.s6 .s6-sources summary{cursor:pointer;color:#185d76;font-weight:700;font-size:16px}
.s6 .s6-sources li{font-size:13px;line-height:1.6;margin:7px 0;overflow-wrap:anywhere}
.s6 .s6-byline{font-size:13px;color:#546a79}
@media(max-width:600px){
.s6 .s6-toc ol{grid-template-columns:1fr;gap:5px}
.s6 p{font-size:16px;line-height:1.8;word-break:normal}
.s6 .s6-intent,.s6 .s6-toc{padding:14px}
.s6 .feature-heading{margin-top:36px}
.s6 .s6-table th,.s6 .s6-table td{padding:8px}
.s6 .s6-table.cards caption{display:block;width:100%;max-width:100%}
.s6 .s6-table.cards table,.s6 .s6-table.cards tbody,.s6 .s6-table.cards tr,.s6 .s6-table.cards td{display:block;width:100%;table-layout:auto}
.s6 .s6-table.cards thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
.s6 .s6-table.cards tr{border:1px solid var(--line);border-radius:8px;margin:0 0 10px;overflow:hidden;background:#fff}
.s6 .s6-table.cards td{border:0;border-top:1px solid #edf1f2;display:grid;grid-template-columns:minmax(78px,31%) minmax(0,1fr);gap:10px;font-size:14px;padding:9px 11px;word-break:normal}
.s6 .s6-table.cards td:first-child{border:0;background:#e2eeee;font-weight:750;color:#16465a}
.s6 .s6-table.cards .s6-label{display:block;color:#466977;font-size:12px;font-weight:700}
.s6 .s6-table.cards .s6-cell{min-width:0;overflow-wrap:anywhere}
}
</style>"""
SERIES = [
('20261206-gimpo-transport-series-01','도시의 성장, 교통망의 역사'),
('20261207-gimpo-transport-series-02','골드라인, 무엇이 잘못되었는가'),
('20261212-gimpo-transport-series-03','목련꽃은 피었지만'),
('20261216-gimpo-transport-series-04','서울 5호선, 김포까지의 험난한 여정'),
('20261220-gimpo-transport-series-05','김부선에서 GTX-D까지'),
(ID,'김포의 새로운 광역도로망'),
('', '김포의 미래 교통지도'),
('', '약속에서 개통까지'),
]
def render(a, base, e, linkify):
    b=a['body']; headings={int(k):v for k,v in a['headings'].items()}
    tables={}
    for t in a.get('tables',[]):tables.setdefault(t['after'],[]).append(t)
    figures={}
    for f in a.get('figures',[]):figures.setdefault(f['after'],[]).append(f)
    def para(s,cls=''):
        return f'<p{(" class="+chr(34)+cls+chr(34)) if cls else ""}>{linkify(e(s))}</p>'
    def media_para(i,cls=''):
        return ''.join(video_html(part,base) if isinstance(part,dict) else para(part,cls) for part in segments(b[i],[v for v in a.get('videos',[]) if v.get('after')==i]))
    def figure(src,alt,caption,hero=False):
        u=base+src if src.startswith('assets/') else src
        return f'<figure class="{"s6-hero" if hero else "feature-figure"}"><a href="{e(u)}" target="_blank" rel="noopener" aria-label="이미지 크게 보기"><img src="{e(u)}" alt="{e(alt)}" width="1600" height="900" {"" if hero else "loading=lazy"}></a><figcaption>{e(caption)} <a class="s6-zoom" href="{e(u)}" target="_blank" rel="noopener">크게 보기 ↗</a></figcaption></figure>'
    def table(t):
        cols=len(t['head'])
        cards=cols>3 or any(len(str(c))>30 for row in t['rows'] for c in row)
        out=f'<div class="s6-table cols-{cols}{" cards" if cards else ""}"><table role="table"><caption>{e(t.get("caption",""))}</caption><thead><tr role="row">'+''.join(f'<th scope="col" role="columnheader">{e(c)}</th>' for c in t['head'])+'</tr></thead><tbody>'
        for r in t['rows']:
            out+='<tr role="row">'+''.join(f'<td role="cell"><span class="s6-label" aria-hidden="true">{e(t["head"][j])}</span><span class="s6-cell">{e(c)}</span></td>' for j,c in enumerate(r))+'</tr>'
        return out+'</tbody></table></div>'
    out='<div class="s6">'
    if b and 0 not in headings:out+=media_para(0,'s6-deck')
    if a.get('image'):out+=figure(a['image'],a['imageAlt'],a['imageCaption'],True)
    mainheads=[(i,h) for i,h in headings.items() if re.match(r'^\d+\.',h)]
    intent_start=next((i for i,h in headings.items() if h=='기획의도'),None)
    if intent_start is not None:
        intent_end=next((i for i in sorted(headings) if i>intent_start),len(b))
        out+='<aside class="s6-intent"><h2>기획의도</h2>'+''.join(media_para(i) for i in range(intent_start,intent_end))+'</aside>'
    else:intent_end=1 if b and 0 not in headings else 0
    out+='<nav class="s6-toc" aria-label="이 기사의 목차"><strong>이 기사의 목차</strong><ol>'+''.join(f'<li><a href="#s6-{i}">{e(h.split(". ",1)[-1])}</a></li>' for i,h in mainheads)+'</ol></nav>'
    opened=False
    for i,p in enumerate(b):
        if i<intent_end:continue
        if i in headings:
            if opened:out+='</section>'
            out+=f'<section id="s6-{i}" aria-labelledby="s6-h-{i}"><h2 class="feature-heading" id="s6-h-{i}">{e(headings[i])}</h2>'
            opened=True
        if p:out+=media_para(i)
        for t in tables.get(i,[]):out+=table(t)
        for f in figures.get(i,[]):out+=figure(f['image'],f['alt'],f['caption'])
    if opened:out+='</section>'
    out+='<div class="s6-end s6-series"><h3>특별기획 전체 연재 목차</h3><ol>'
    for sid,label in SERIES:
        if sid==a['id']:out+=f'<li><strong>{e(label)} (현재 편)</strong></li>'
        elif sid:out+=f'<li><a href="{e(base+"articles/"+sid+".html")}">{e(label)}</a></li>'
        else:out+=f'<li>{e(label)} (발행 예정)</li>'
    out+='</ol></div>'+para('김포매거진 편집부','s6-byline')
    srcs=[s for s in a.get('sources',[]) if (s.get('url') or '').startswith(('https://','http://'))]
    out+='<details class="s6-sources"><summary>참고 자료</summary><ul>'+''.join(f'<li><a href="{e(s["url"])}" target="_blank" rel="noopener noreferrer">{e(s["label"])}</a></li>' for s in srcs)+'</ul></details></div>'
    return out
