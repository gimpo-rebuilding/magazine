"""Phase 2 Docs parser and approval primitives; no publication side effects."""
import datetime, json, re
from pathlib import Path
from urllib.parse import urlparse
from jsonschema import Draft202012Validator, FormatChecker
from pull_drive_package import Reject, digest, json_load, protected, canonical, validate_article, asset_check

SCHEMA=Path(__file__).resolve().parents[1]/'schemas/manual-publish-v2-ready.schema.json'
KEYS=dict(ID='id',TITLE='title',CATEGORY='category',DATE='date',TYPE='type',PRIORITY='priority',SUMMARY='summary',TAGS='tags',IMAGE='image',IMAGE_ALT='imageAlt',IMAGE_CAPTION='imageCaption',THUMBNAIL_TYPE='thumbnailType',IMAGE_PLACEMENT='imagePlacement')
IMAGE=r'assets/images/(infographics/)?[A-Za-z0-9._-]+\.(svg|png|jpg|jpeg|webp)'

def require(ok, reason):
    if not ok: raise Reject(reason)

def parse(raw):
    require(isinstance(raw,bytes) and 0<len(raw)<=200*1024,'source size')
    try: lines=raw.decode('utf-8-sig').replace('\r\n','\n').split('\n')
    except UnicodeError as e: raise Reject('source encoding') from e
    if lines and lines[-1]=='': lines.pop()
    a={}; i=0
    while i<len(lines) and lines[i]!='@HEADINGS_START':
        m=re.fullmatch(r'@([A-Z_]+):[ ]*(.*)',lines[i])
        require(m and m[1] in KEYS,'unknown key')
        k=KEYS[m[1]]; v=m[2].strip()
        require(k not in a and v and '\r' not in v,'duplicate or empty key')
        a[k]=v; i+=1
    require(set(KEYS.values())-{'imageAlt','imageCaption'}<=set(a),'missing key')
    def block(name):
        nonlocal i
        require(i<len(lines) and lines[i]=='@'+name+'_START','block order')
        i+=1; out=[]
        while i<len(lines) and lines[i]!='@'+name+'_END':
            out.append(lines[i]); i+=1
        require(i<len(lines),'missing block end'); i+=1
        return out
    heads=block('HEADINGS'); body=block('BODY'); sources=block('SOURCES')
    require(i==len(lines),'trailing content')
    require(re.fullmatch(r'[0-9]{8}-[a-z0-9-]+',a['id']),'id')
    require(a['category'] in {'news','administration','culture','party'} and a['type'] in {'뉴스','입장문'},'category/type')
    require(re.fullmatch(r'[0-9]+',a['priority']) and 1<=int(a['priority'])<=100,'priority')
    a['priority']=int(a['priority'])
    try:
        require(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',a['date']),'date')
        datetime.date.fromisoformat(a['date'])
    except ValueError as e: raise Reject('date') from e
    tags=[t.strip() for t in a['tags'].split(',')]
    require(1<=len(tags)<=10 and len(set(tags))==len(tags) and all(t and not any(c in t for c in '\r\n\t') for t in tags),'tags')
    a['tags']=tags
    require(re.fullmatch(IMAGE,a['image']) and a['imagePlacement']=='thumbnail-only' and a['thumbnailType'] in {'infographic','photo','cardnews','summary-card','portrait-card'},'image rules')
    a['body']=[]
    for n,line in enumerate(body):
        m=re.fullmatch(r'\[([0-9]+)\][ ]+(.+)',line)
        require(m and m[1]==str(n) and m[2].strip(),'body index')
        a['body'].append(m[2].strip())
    require(a['body'],'empty body')
    a['headings']={}
    for line in heads:
        m=re.fullmatch(r'([0-9]+)\s*\|\s*(.+)',line)
        require(m and m[2].strip(),'heading')
        k=str(int(m[1]))
        require(int(k)<len(body) and k not in a['headings'],'heading index')
        a['headings'][k]=m[2].strip()
    a['sources']=[]
    for line in sources:
        p=line.split('||')
        require(len(p)==2 and all(x.strip() for x in p),'source')
        label,url=map(str.strip,p)
        try: u=urlparse(url)
        except ValueError as e: raise Reject('source URL') from e
        require(u.scheme in {'http','https'} and u.netloc,'source URL')
        a['sources'].append({'label':label,'url':url})
    require(a['sources'],'missing sources')
    return a

def serialize(article):
    return (json.dumps(article,ensure_ascii=False,indent=2)+'\n').encode('utf-8')

def approval(r,source_sha,image_sha,image_size):
    fields=['v2-approval',r['package_id'],r['article_id'],r['action'],r['article_doc_id'],source_sha,r['approved_image_file_id'],r['approved_image_filename'],r['target_image_path'],str(image_size),image_sha,r.get('expected_article_sha256','')]
    return digest(('\n'.join(fields)+'\n').encode('utf-8'))

def tx_fingerprint(pid,source_sha,article_sha,image_sha,approval_sha):
    return digest(('\n'.join(['v2-tx',pid,source_sha,article_sha,image_sha,approval_sha])+'\n').encode('ascii'))

def export_checked(files,doc_id,folder):
    def meta():
        m=files.get(fileId=doc_id,fields='id,parents,trashed,mimeType,modifiedTime,version',supportsAllDrives=True).execute()
        require(m.get('id')==doc_id and m.get('parents')==[folder] and not m.get('trashed') and m.get('mimeType')=='application/vnd.google-apps.document' and m.get('modifiedTime') and m.get('version'),'invalid Docs metadata')
        return m
    before=meta()
    raw=files.export(fileId=doc_id,mimeType='text/plain').execute()
    after=meta()
    require(before==after,'EXPORT_RACE_DETECTED')
    return raw

def verify(ready,raw,image,folder_name,image_name,target,external,config,old=None,resume=False):
    r=ready
    require(not list(Draft202012Validator(json_load(SCHEMA.read_bytes()),format_checker=FormatChecker()).iter_errors(r)),'ready schema')
    a=parse(raw)
    require(r['package_id']=='manual-'+r['article_id']==folder_name==target and a['id']==r['article_id'] and image_name==r['approved_image_filename']==Path(a['image']).name and a['image']==r['target_image_path'],'identifier mismatch')
    require(not protected(a,config) and not (old and protected(old,config)),'protected v2')
    require(isinstance(image,bytes) and 0<len(image)<=(2*1024*1024 if image_name.endswith('.svg') else 10*1024*1024),'image size')
    require(not a.get('figures') and a.get('image') and not (old and old.get('figures')), 'unsupported v2 assets')
    if not resume:
        require((r['action']=='create' and old is None) or (r['action']=='update' and old is not None and digest(canonical(old))==r['expected_article_sha256']), 'stale update or create conflict')
    validate_article(a)
    asset_check(a['image'],image)
    sh,ih,ah=digest(raw),digest(image),digest(serialize(a))
    ap=approval(r,sh,ih,len(image))
    require(sh==r['approved_source_text_sha256'] and ih==r['approved_image_sha256'] and len(image)==r['approved_image_size'] and ap==r['approval_sha256']==external,'UNAPPROVED_EDIT')
    return a,{'approval_sha256':ap,'source_text_sha256':sh,'article_json_sha256':ah,'image_sha256':ih,'v2_tx_fingerprint':tx_fingerprint(target,sh,ah,ih,ap)}

def load(drive,folder,target,external,config,rows,resume=False):
    require(re.fullmatch(r'manual-[0-9]{8}-[a-z0-9-]+',target) and re.fullmatch(r'[a-f0-9]{64}',external),'v2 approval pair')
    fm=drive.meta(folder)
    require(fm.get('name')==target and fm.get('mimeType')=='application/vnd.google-apps.folder' and not fm.get('trashed') and drive.location(folder) in ('inbox','done'),'folder mismatch')
    raw_ready=drive.ready(folder)
    require(raw_ready is not None,'missing ready')
    r=json_load(raw_ready)
    require(not list(Draft202012Validator(json_load(SCHEMA.read_bytes()),format_checker=FormatChecker()).iter_errors(r)),'ready schema')
    entries=drive.children(folder)
    require(len(entries)==3 and {x['id'] for x in entries if x.get('name')!='ready.json'}=={r['article_doc_id'],r['approved_image_file_id']},'unsupported package contents')
    image_id=r['approved_image_file_id']
    before=drive.meta(image_id)
    require(before.get('name')==r['approved_image_filename'] and str(before.get('size'))==str(r['approved_image_size']),'UNAPPROVED_EDIT')
    raw=export_checked(drive.files,r['article_doc_id'],folder)
    image=drive.read(folder,image_id,10*1024*1024)
    require(before==drive.meta(image_id) and raw_ready==drive.ready(folder),'UNAPPROVED_EDIT')
    old=next((a for a in rows if a['id']==r['article_id']),None)
    a,proof=verify(r,raw,image,fm['name'],before['name'],target,external,config,old,resume)
    if resume:
        require(old is not None and canonical(old)==canonical(a),'committed article mismatch')
    return r,a,{a['image']:image},proof
