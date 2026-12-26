"""Dedicated magazine layout for the sixth transport feature.

All editorial text, source links and table cell values come from the approved
article record. The layout groups sentences without changing their wording.
"""
import html
import re

ID = '20261227-gimpo-transport-series-06'
STYLE = """<style id="gm-series06-style">
.s6{--ink:#16334b;--teal:#087e83;--line:#d6e0e4;color:var(--ink);min-width:0}
.s6 .s6-deck{font-size:clamp(19px,3vw,25px);font-weight:650;color:#43647b;line-height:1.55;margin:0 0 18px;word-break:keep-all}
.s6 .s6-hero,.s6 .feature-figure{margin:20px 0 30px}
.s6 figure img{display:block;width:100%;height:auto;border-radius:8px}
.s6 figure figcaption{font-size:13px;line-height:1.6;text-align:left;color:#536678;margin-top:8px;overflow-wrap:anywhere}
.s6 .s6-zoom{font-size:13px;display:inline-block;margin-top:5px}
.s6 .s6-intent{background:#edf3f3;border-left:4px solid var(--teal);padding:18px 20px;border-radius:0 8px 8px 0;margin:22px 0}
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
.s6 p{font-size:17px;line-height:1.85;margin:0 0 15px;white-space:normal;word-break:keep-all;overflow-wrap:anywhere}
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
CAPTIONS = {
 33:'국도 48호선 구간별 과거 통행량 (2018년)',
 57:'인천~김포 고속도로의 과거 차종별 통행량',
 60:'김포한강로와 인천~김포 고속도로의 역할',
 68:'김포~파주 고속도로의 예상 이동거리·시간',
 72:'김포~파주 고속도로 개통·준공 목표의 변화',
 102:'태리IC·영사정IC·풍곡IC의 사업 단계',
 120:'일산대교 통행료 비교 (승용차 월 22일 왕복 가정)',
 163:'김포에서 발생한 출근 목적 통행의 도착권역 (2021년)',
 165:'김포 출발 수단별 통행분담률 (2021년, %)',
 168:'김포의 거주·근무지 기준 고용 (2026년 상반기)',
 185:'개발지구별 계획 규모와 입주·조성 일정',
 188:'풍무역세권 승인 현장별 입주 일정',
 191:'주요 교통사업의 상태와 일정',
 194:'입주 예정과 주요 교통시설 목표의 동시기 대조',
}
SUBHEADS={70,90,97,113,126}
NOTE={22,35,36,48,69,73,164,166,169,186,187,189,190,192,194,195}

def render(a, base, e, linkify):
    b=a['body']; headings={int(k):v for k,v in a['headings'].items()}
    tables={t['after']:t for t in a['tables']}
    figures={f['after']:f for f in a['figures']}
    def para(s,cls=''):
        return f'<p{(" class="+chr(34)+cls+chr(34)) if cls else ""}>{linkify(e(s))}</p>'
    def figure(src,alt,caption,hero=False):
        u=base+src if src.startswith('assets/') else src
        return f'<figure class="{"s6-hero" if hero else "feature-figure"}"><a href="{e(u)}" target="_blank" rel="noopener" aria-label="이미지 크게 보기"><img src="{e(u)}" alt="{e(alt)}" width="1600" height="900" {"" if hero else "loading=lazy"}></a><figcaption>{e(caption)}<br><a class="s6-zoom" href="{e(u)}" target="_blank" rel="noopener">크게 보기 ↗</a></figcaption></figure>'
    def table(i):
        t=tables[i]; label=CAPTIONS[i]
        # Compare travel modes side by side and give each IC its own row.
        # Transposition changes presentation only, not any cell value.
        if i in (102,165):
            matrix=list(zip(t['head'],*t['rows']))
            t={'head':list(matrix[0]),'rows':[list(r) for r in matrix[1:]]}
        cols=len(t['head'])
        # Compact two-column tables remain tables. Wide/verbose tables become
        # labelled row cards on narrow screens, preserving all cell content.
        cards=(cols>3 and i!=165) or i in {72,120,168,185,191,194}
        out=f'<div class="s6-table cols-{cols}{" cards" if cards else ""}"><table role="table"><caption>{e(label)}</caption><thead><tr role="row">'+''.join(f'<th scope="col" role="columnheader">{e(c)}</th>' for c in t['head'])+'</tr></thead><tbody>'
        for r in t['rows']:
            out+='<tr role="row">'+''.join(f'<td role="cell"><span class="s6-label" aria-hidden="true">{e(t["head"][j])}</span><span class="s6-cell">{e(c)}</span></td>' for j,c in enumerate(r))+'</tr>'
        return out+'</tbody></table></div>'
    out='<div class="s6">'+para(b[0],'s6-deck')+figure(a['image'],a['imageAlt'],a['imageCaption'],True)
    out+='<aside class="s6-intent"><h2>기획의도</h2>'
    out+=para(' '.join(b[1:4]))+para(' '.join(b[4:7]))+para(' '.join(b[7:9]))+para(b[9])+'</aside>'
    mainheads=[(i,h) for i,h in headings.items() if re.match(r'^\d+\.',h)]
    out+='<nav class="s6-toc" aria-label="이 기사의 목차"><strong>이 기사의 목차</strong><ol>'+''.join(f'<li><a href="#s6-{i}">{e(h.split(". ",1)[-1])}</a></li>' for i,h in mainheads)+'</ol></nav>'
    buf=[]; opened=False
    def flush():
        nonlocal buf,out
        if buf: out+=para(' '.join(buf));buf=[]
    for i in range(10,215):
        p=b[i]
        if i in headings:
            flush()
            if opened:out+='</section>'
            out+=f'<section id="s6-{i}" aria-labelledby="s6-h-{i}"><h2 class="feature-heading" id="s6-h-{i}">{e(headings[i])}</h2>'
            opened=True
        if i in SUBHEADS:
            flush();out+=f'<h3>{e(p)}</h3>'
        elif (i in tables or i==193) and p.startswith('비교표'):
            flush()
        elif p.startswith('※') or i in NOTE:
            flush();out+=para(p,'s6-note')
        elif i==134:
            flush();parts=re.split(r'(?=첫째,|둘째,|셋째,|넷째,|다섯째,)',p)
            out+='<ul class="s6-paths">'+''.join(f'<li>{e(v.strip())}</li>' for v in parts if v.strip())+'</ul>'
        else:
            if buf and (len(' '.join(buf))+len(p)>290 or len(buf)>=3):flush()
            buf.append(p)
        if i in tables:
            flush();out+=table(i)
        if i in figures:
            flush();f=figures[i];out+=figure(f['image'],f['alt'],f['caption'])
    flush()
    if opened:out+='</section>'
    out+='<div class="s6-end s6-series"><h3>특별기획 전체 연재 목차</h3><ol>'
    for p in b[215:223]:
        if ' — https://' in p:
            label,u=p.split(' — ',1);out+=f'<li><a href="{e(u)}">{e(label.split(". ",1)[-1])}</a></li>'
        else:
            label=p.split('. ',1)[-1];out+=f'<li>{"<strong>"+e(label)+"</strong>" if "현재 편" in label else e(label+" (발행 예정)")}</li>'
    out+='</ol></div>'+para(b[223]+' · '+b[224],'s6-byline')
    srcs=[s for s in a.get('sources',[]) if (s.get('url') or '').startswith(('https://','http://'))]
    out+=f'<details class="s6-sources"><summary>원문 및 자료 출처 ({len(srcs)}건) 펼쳐보기</summary>'+para(b[225],'s6-note')+'<ul>'+''.join(f'<li><a href="{e(s["url"])}" target="_blank" rel="noopener noreferrer">{e(s["label"])}</a></li>' for s in srcs)+'</ul></details></div>'
    return out
