"""Deterministic pre-deployment checks. Network failures are warnings only."""
import argparse, datetime, json, re, sys, urllib.request, urllib.parse
from pathlib import Path
from article_video import validate_videos
from concurrent.futures import ThreadPoolExecutor
from xml.etree import ElementTree

REQUIRED = ("id","title","category","date","type","priority","summary","body","sources")
def check(root, baseline=None):
    rows=json.loads((root/"content/articles.json").read_text(encoding="utf-8"))["articles"]
    cats={x[0] for x in json.loads((root/"config/site.json").read_text())["categories"]}
    errors=[]; warnings=[]; seen=set(); urls=set()
    for a in rows:
        i=a.get("id","?")
        if not all(k in a for k in REQUIRED): errors.append(f"{i}: missing required field")
        if not isinstance(i,str) or not re.fullmatch(r"[a-z0-9-]+",i) or i in seen: errors.append(f"{i}: invalid or duplicate ID")
        seen.add(i)
        if a.get("category") not in cats: errors.append(f"{i}: invalid category")
        for k in ("title","summary","type"):
            if not isinstance(a.get(k),str) or not a[k].strip(): errors.append(f"{i}: invalid {k}")
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",str(a.get("date",""))): raise ValueError()
            datetime.date.fromisoformat(a["date"])
        except (ValueError,TypeError,KeyError): errors.append(f"{i}: invalid date")
        if type(a.get("priority")) is not int or not 1<=a["priority"]<=200: errors.append(f"{i}: invalid priority")
        body=a.get("body")
        if not isinstance(body,list) or not body or any(not isinstance(p,str) or not p.strip() for p in body): errors.append(f"{i}: invalid body")
        try: validate_videos(a,root)
        except (ValueError,TypeError) as exc: errors.append(f"{i}: {exc}")
        sources=a.get("sources")
        original_column = i == "20261211-ai-trust-column" and a.get("category") == "column" and a.get("type") == "위원장 칼럼"
        if not isinstance(sources,list) or (not sources and not original_column): errors.append(f"{i}: missing sources"); sources=[]
        for s in sources:
            if not isinstance(s,dict) or not s.get("label"): errors.append(f"{i}: invalid source"); continue
            url=s.get("url","")
            if not isinstance(url,str) or urllib.parse.urlparse(url).scheme not in ("http","https") or not urllib.parse.urlparse(url).netloc:
                if i=="20261204-pyeongtaek-election-non-referral" and s=={"label":"조국혁신당 대변인실 공식 입장문 (2026.12.4.)"}: warnings.append(f"{i}: legacy offline source")
                else: errors.append(f"{i}: invalid source URL")
            else: urls.add(url)
        images=[a.get("image")]+[f.get("image") for f in a.get("figures",[]) if isinstance(f,dict)]
        if not images[0]:
            if baseline is not None and i not in baseline: errors.append(f"{i}: new article missing image")
            else: warnings.append(f"{i}: existing article missing image")
        if isinstance(a.get("summary"),str) and len(a["summary"])>500: errors.append(f"{i}: summary exceeds 500 characters")
        for image in filter(None,images):
            if not isinstance(image,str): errors.append(f"{i}: invalid image path"); continue
            if image.startswith(("http://","https://")): warnings.append(f"{i}: external image cannot be validated locally"); continue
            p=(root/image.lstrip("/")).resolve()
            if not p.is_relative_to(root.resolve()) or not p.is_file() or p.stat().st_size==0: errors.append(f"{i}: missing/empty image {image}"); continue
            head=p.open("rb").read(16)
            ext=p.suffix.lower()
            if (ext==".png" and not head.startswith(b"\x89PNG\r\n\x1a\n")) or (ext in (".jpg",".jpeg") and not head.startswith(b"\xff\xd8\xff")) or (ext==".webp" and not (head.startswith(b"RIFF") and head[8:12]==b"WEBP")):
                errors.append(f"{i}: image format mismatch {image}")
            if ext==".svg":
                try: ElementTree.parse(p)
                except ElementTree.ParseError: errors.append(f"{i}: invalid SVG {image}")
    return errors,warnings,urls

def probe(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url,method="HEAD",headers={"User-Agent":"GimpoMagazineAudit/1.0"}),timeout=8) as r:
            return None if r.status<400 else f"URL warning {r.status}: {url}"
    except Exception as e: return f"URL warning ({type(e).__name__}): {url}"

def main():
    p=argparse.ArgumentParser(); p.add_argument("--root",type=Path,default=Path(".")); p.add_argument("--baseline",type=Path); p.add_argument("--probe-urls",action="store_true"); p.add_argument("--report",type=Path)
    args=p.parse_args()
    baseline=None if not args.baseline else {a["id"] for a in json.loads(args.baseline.read_text())["articles"]}
    errors,warnings,urls=check(args.root,baseline)
    if args.probe_urls:
        with ThreadPoolExecutor(max_workers=12) as pool: warnings.extend(x for x in pool.map(probe,sorted(urls)) if x)
    result={"errors":errors,"warnings":warnings,"url_count":len(urls)}
    if args.report: args.report.write_text(json.dumps(result,ensure_ascii=False,indent=2))
    for x in warnings: print("WARNING:",x)
    for x in errors: print("ERROR:",x)
    print(f"Gate: {len(errors)} errors, {len(warnings)} warnings")
    return bool(errors)
if __name__=="__main__": sys.exit(main())
