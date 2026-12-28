"""Validated article video model and safe static HTML rendering."""
import html, re
from urllib.parse import urlsplit, parse_qs, quote
ID=re.compile(r"[A-Za-z0-9_-]{11}")
def facebook(url):
    try:
        u=urlsplit(url); p=[x for x in u.path.split('/') if x]
        if u.scheme!='https' or u.netloc not in ('www.facebook.com','facebook.com','m.facebook.com'): return False
        return bool((len(p)>1 and p[0]=='reel' and p[1].isdigit()) or (p==['watch'] and parse_qs(u.query).get('v',[''])[0].isdigit()) or any(x=='videos' and i+1<len(p) and p[i+1].isdigit() for i,x in enumerate(p)) or (len(p)==3 and p[0]=='share' and p[1] in ('r','v') and re.fullmatch(r'[A-Za-z0-9]+',p[2])))
    except (ValueError, TypeError, AttributeError): return False
def validate_videos(a,root=None):
    vs=a.get('videos',[])
    if not isinstance(vs,list): raise ValueError('videos must be an array')
    for v in vs:
        if not isinstance(v,dict) or set(v)-{'provider','youtubeId','url','ratio','after','offset','title'}: raise ValueError('invalid video fields')
        i=v.get('after'); body=a.get('body',[])
        if type(i) is not int or not 0<=i<len(body): raise ValueError('invalid video paragraph')
        if 'offset' in v and (type(v['offset']) is not int or not 0<=v['offset']<=len(body[i])): raise ValueError('invalid video cursor')
        if v.get('ratio','16:9') not in ('16:9','9:16'): raise ValueError('invalid video aspect ratio')
        provider=v.get('provider','youtube')
        if provider=='youtube' and isinstance(v.get('youtubeId'),str) and ID.fullmatch(v['youtubeId']): continue
        if provider=='facebook' and facebook(v.get('url')): continue
        raise ValueError('invalid video provider or URL')
def segments(p,vs):
    pos=0
    for v in sorted(vs,key=lambda v:v.get('offset',len(p))):
        at=v.get('offset',len(p))
        if not 0<=at<=len(p): continue
        if at>pos: yield p[pos:at]
        yield v
        pos=at
    if pos<len(p): yield p[pos:]
def video_html(v,base):
    e=lambda s:html.escape(str(s),quote=True)
    provider=v.get('provider','youtube'); ratio=v.get('ratio','9:16' if 'provider' not in v else '16:9')
    if provider=='youtube' and ID.fullmatch(v.get('youtubeId','')):
        id=v['youtubeId']; src='https://www.youtube-nocookie.com/embed/'+id; original='https://www.youtube.com/'+('shorts/'+id if ratio=='9:16' else 'watch?v='+id)
    elif provider=='facebook' and facebook(v.get('url')):
        original=v['url'];src='https://www.facebook.com/plugins/video.php?show_text=false&href='+quote(original,safe='')
    else: return ''
    style='display:block;width:100%;border:0;margin:auto;aspect-ratio:'+('9 / 16;max-width:360px' if ratio=='9:16' else '16 / 9')
    return f'<figure style="margin:18px auto;text-align:center"><iframe src="{e(src)}" title="영상" loading="lazy" allow="encrypted-media; picture-in-picture; fullscreen" allowfullscreen referrerpolicy="strict-origin-when-cross-origin" style="{style}"></iframe><a href="{e(original)}" target="_blank" rel="noopener noreferrer">원본 영상 보기</a></figure>'
