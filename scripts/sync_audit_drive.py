"""Publish a single Google Docs audit snapshot using the verified deployed Git SHA."""
import argparse, datetime, hashlib, json, os, subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from audit_gate import probe, check
import tempfile
def git(*args):
    return subprocess.check_output(["git",*args],text=True,encoding="utf-8")
def manifest(rows):
    return {a["id"]:hashlib.sha256(json.dumps(a,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest() for a in rows}
def changes(old,new):
    return {"new":sorted(new.keys()-old.keys()),"modified":sorted(k for k in new.keys()&old.keys() if new[k]!=old[k]),"deleted":sorted(old.keys()-new.keys())}
def snapshot(sha,rows,old,source_warnings=None,structural_warnings=None):
    hashes=manifest(rows)
    meta={"sha":sha,"synced_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),"previous_sha":old.get("sha"),"changes":changes(old.get("hashes",{}),hashes),"hashes":hashes,"source_access_warnings":source_warnings or {}}
    meta["synced_at_kst"]=datetime.datetime.fromisoformat(meta["synced_at"]).astimezone(datetime.timezone(datetime.timedelta(hours=9))).isoformat()
    meta["structural_warnings"]=structural_warnings or []
    meta["source_probe_status"]="not_probed" if source_warnings is None else "probed_changed_articles"
    lines=["김포매거진 독립 감사용 참조본",f"배포 SHA: {sha}",f"동기화 UTC: {meta['synced_at']}",f"동기화 KST: {meta['synced_at_kst']}",f"기사 수: {len(rows)}","변경분: "+json.dumps(meta["changes"],ensure_ascii=False),"※ 시각자료는 텍스트 메타데이터 감사 대상이며 이미지 자체의 품질 검증은 별도입니다."]
    lines.append("출처 접근 경고: "+json.dumps(source_warnings if source_warnings is not None else {"status":"not_probed"},ensure_ascii=False))
    lines.append("구조·이미지 검증 경고: "+json.dumps(meta["structural_warnings"],ensure_ascii=False))
    changed_ids=set(meta["changes"]["new"]+meta["changes"]["modified"])
    ordered=[a for a in rows if a["id"] in changed_ids]+[a for a in rows if a["id"] not in changed_ids]
    lines.append("신규·수정 기사 전문 우선 배치 (각 기사 한 번만 수록)")
    for a in ordered:
        if a["id"] not in changed_ids and (a is ordered[0] or ordered[ordered.index(a)-1]["id"] in changed_ids):
            lines.append("기존 미변경 기사 전문")
        lines.extend(["","="*40,a["id"]+" | "+a["title"],"기사 전문 및 전체 메타데이터",json.dumps(a,ensure_ascii=False,indent=2)])
    lines.extend(["","AUDIT_STATE "+json.dumps(meta,ensure_ascii=False,separators=(",",":"))])
    return "\n".join(lines)+"\n"
def main():
    p=argparse.ArgumentParser(); p.add_argument("--dry-run",action="store_true"); args=p.parse_args()
    git("fetch","origin","+refs/heads/main:refs/remotes/origin/main")
    state=json.loads(git("show","origin/main:status/deploy-state.json"))
    sha=state["commit_sha"]
    rows=json.loads(git("show",sha+":content/articles.json"))["articles"]
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["git","worktree","add","--detach",tmp,sha],check=True,stdout=subprocess.DEVNULL)
        try:
            errors,structural_warnings,_=check(Path(tmp))
            if errors: raise RuntimeError("Deployed data structural errors: "+str(errors))
        finally:
            subprocess.run(["git","worktree","remove","--force",tmp],check=True)
    if args.dry_run:
        out=snapshot(sha,rows,{},structural_warnings=structural_warnings)
        Path("audit-snapshot.txt").write_text(out,encoding="utf-8")
        print(f"Dry run: {sha} / {len(rows)} articles / {len(out)} characters")
        print(out.splitlines()[-1])
        return
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    creds=service_account.Credentials.from_service_account_info(json.loads(os.environ["AUDIT_GOOGLE_CREDENTIALS"]),scopes=["https://www.googleapis.com/auth/documents"])
    doc_id=os.environ["AUDIT_DOC_ID"]
    api=build("docs","v1",credentials=creds,cache_discovery=False)
    doc=api.documents().get(documentId=doc_id).execute()
    old_text="".join(e.get("textRun",{}).get("content","") for p in doc["body"]["content"] for e in p.get("paragraph",{}).get("elements",[]))
    state_lines=[line for line in old_text.splitlines() if line.startswith("AUDIT_STATE ")]
    if old_text.strip() and len(state_lines)!=1: raise RuntimeError("Unrecognized previous document: refusing overwrite")
    old=json.loads(state_lines[0][len("AUDIT_STATE "):]) if state_lines else {}
    if old.get("sha")==sha and not old.get("manual_seed"): print("Already synchronized"); return
    if old.get("sha") and subprocess.run(["git","merge-base","--is-ancestor",old["sha"],sha]).returncode!=0: raise RuntimeError("Non-forward deployment: refusing overwrite")
    delta=changes(old.get("hashes",{}),manifest(rows))
    changed=set(delta["new"]+delta["modified"])
    if old.get("manual_seed"): changed.update(a["id"] for a in rows)
    warning_map={k:v for k,v in old.get("source_access_warnings",{}).items() if k not in changed and k not in delta["deleted"]}
    candidates={a["id"]:[s["url"] for s in a.get("sources",[]) if isinstance(s,dict) and isinstance(s.get("url"),str) and s["url"].startswith(("http://","https://"))] for a in rows if a["id"] in changed}
    urls=sorted({u for v in candidates.values() for u in v})
    with ThreadPoolExecutor(max_workers=12) as pool: outcomes=dict(zip(urls,pool.map(probe,urls)))
    for i,links in candidates.items():
        findings=[outcomes[u] for u in links if outcomes[u]]
        if findings: warning_map[i]=findings
    content=snapshot(sha,rows,old,warning_map,structural_warnings)
    if len(content.encode("utf-16-le"))//2>900000: raise RuntimeError("Snapshot exceeds document size safety margin")
    git("fetch","origin","+refs/heads/main:refs/remotes/origin/main")
    if json.loads(git("show","origin/main:status/deploy-state.json"))["commit_sha"]!=sha: raise RuntimeError("Deployment changed during sync; retry on next run")
    end=doc["body"]["content"][-1]["endIndex"]-1
    req=[]
    if end>1: req.append({"deleteContentRange":{"range":{"startIndex":1,"endIndex":end}}})
    req.append({"insertText":{"location":{"index":1},"text":content.rstrip("\n")}})
    api.documents().batchUpdate(documentId=doc_id,body={"writeControl":{"requiredRevisionId":doc["revisionId"]},"requests":req}).execute()
    check=api.documents().get(documentId=doc_id).execute()
    check_text="".join(e.get("textRun",{}).get("content","") for p in check["body"]["content"] for e in p.get("paragraph",{}).get("elements",[]))
    if check_text.rstrip("\n")!=content.rstrip("\n"): raise RuntimeError("Audit snapshot readback mismatch")
    print(f"Synchronized and verified {sha}, {len(rows)} articles")
if __name__=="__main__": main()
