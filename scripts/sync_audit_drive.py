"""Publish a single Google Docs audit snapshot using the verified deployed Git SHA."""
import argparse, datetime, hashlib, json, os, subprocess
from pathlib import Path
def git(*args):
    return subprocess.check_output(["git",*args],text=True,encoding="utf-8")
def manifest(rows):
    return {a["id"]:hashlib.sha256(json.dumps(a,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest() for a in rows}
def changes(old,new):
    return {"new":sorted(new.keys()-old.keys()),"modified":sorted(k for k in new.keys()&old.keys() if new[k]!=old[k]),"deleted":sorted(old.keys()-new.keys())}
def snapshot(sha,rows,old):
    hashes=manifest(rows)
    meta={"sha":sha,"synced_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),"previous_sha":old.get("sha"),"changes":changes(old.get("hashes",{}),hashes),"hashes":hashes}
    lines=["AUDIT_STATE "+json.dumps(meta,ensure_ascii=False,separators=(",",":")),"김포매거진 독립 감사용 참조본",f"배포 SHA: {sha}",f"동기화: {meta['synced_at']}",f"기사 수: {len(rows)}","변경분: "+json.dumps(meta["changes"],ensure_ascii=False),"※ 시각자료는 텍스트 메타데이터 감사 대상이며 이미지 자체의 품질 검증은 별도입니다."]
    for a in rows:
        lines.extend(["","="*40,a["id"]+" | "+a["title"],"기사 전문 및 전체 메타데이터",json.dumps(a,ensure_ascii=False,indent=2)])
    return "\n".join(lines)+"\n"
def main():
    p=argparse.ArgumentParser(); p.add_argument("--dry-run",action="store_true"); args=p.parse_args()
    git("fetch","origin","main")
    state=json.loads(git("show","origin/main:status/deploy-state.json"))
    sha=state["commit_sha"]
    rows=json.loads(git("show",sha+":content/articles.json"))["articles"]
    if args.dry_run:
        out=snapshot(sha,rows,{})
        Path("audit-snapshot.txt").write_text(out,encoding="utf-8")
        print(f"Dry run: {sha} / {len(rows)} articles / {len(out)} characters")
        return
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    creds=service_account.Credentials.from_service_account_info(json.loads(os.environ["AUDIT_GOOGLE_CREDENTIALS"]),scopes=["https://www.googleapis.com/auth/documents"])
    doc_id=os.environ["AUDIT_DOC_ID"]
    api=build("docs","v1",credentials=creds,cache_discovery=False)
    doc=api.documents().get(documentId=doc_id).execute()
    old_text="".join(e.get("textRun",{}).get("content","") for p in doc["body"]["content"] for e in p.get("paragraph",{}).get("elements",[]))
    first=old_text.splitlines()[0] if old_text.strip() else ""
    if first and not first.startswith("AUDIT_STATE "): raise RuntimeError("Unrecognized previous document: refusing overwrite")
    old=json.loads(first[len("AUDIT_STATE "):]) if first else {}
    if old.get("sha")==sha: print("Already synchronized"); return
    if old.get("sha") and subprocess.run(["git","merge-base","--is-ancestor",old["sha"],sha]).returncode!=0: raise RuntimeError("Non-forward deployment: refusing overwrite")
    content=snapshot(sha,rows,old)
    if len(content.encode("utf-16-le"))//2>900000: raise RuntimeError("Snapshot exceeds document size safety margin")
    git("fetch","origin","main")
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
