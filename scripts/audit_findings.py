"""Validate audit finding values and actor-specific transitions before any API write.
This is a cooperative application control, not account-level access isolation.
"""
import re
SEVERITIES={"HIGH","MEDIUM","LOW"}
STATUSES={"OPEN","IN_PROGRESS","RESOLVED","CLOSED","REOPENED"}
TRANSITIONS={"Gemini":{(None,"OPEN"),("RESOLVED","CLOSED"),("RESOLVED","REOPENED"),("CLOSED","REOPENED")},"ChatGPT":{("OPEN","IN_PROGRESS"),("REOPENED","IN_PROGRESS"),("IN_PROGRESS","RESOLVED")}}
def validate_transition(actor,previous,new,severity,corrected_sha="",test=False):
    if severity not in SEVERITIES or new not in STATUSES:
        raise ValueError("Invalid severity or status")
    if (previous,new) not in TRANSITIONS.get(actor,set()):
        raise PermissionError("Unauthorized status transition")
    if new in {"RESOLVED","CLOSED"} and not test and not re.fullmatch(r"[0-9a-f]{40}",corrected_sha):
        raise ValueError("Verified deployment SHA required")
    return True
def find_row(rows,finding_id):
    indices=[i for i,r in enumerate(rows,start=2) if r and r[0]==finding_id]
    if len(indices)!=1: raise ValueError("Finding ID missing or duplicated")
    return indices[0]

def apply_transition(api, spreadsheet_id, finding_id, actor, new_status, evidence, corrected_sha="", test=False):
    """Read, validate, atomically write status and log, then verify both.
    api is a Google Sheets v4 spreadsheets resource. All supported writers must
    use this entry point; direct API calls by the same account remain possible.
    Concurrent writers must be serialized externally.
    """
    from datetime import datetime, timezone, timedelta
    from uuid import uuid4
    if not evidence.strip(): raise ValueError("Evidence required")
    if test != finding_id.startswith("TEST-"): raise ValueError("Test scope mismatch")
    values=api.values()
    rows=values.get(spreadsheetId=spreadsheet_id,range="Findings!A2:J").execute().get("values",[])
    row_number=find_row(rows,finding_id)
    row=(rows[row_number-2]+[""]*10)[:10]
    previous=row[7]
    sha=corrected_sha or row[8]
    validate_transition(actor,previous,new_status,row[3],sha,test)
    if new_status=="RESOLVED" and not test and not corrected_sha:
        raise ValueError("New correction SHA required")
    if actor=="Gemini" and corrected_sha and corrected_sha!=row[8]:
        raise ValueError("Auditor cannot change correction SHA")
    if actor=="ChatGPT" and new_status!="RESOLVED" and corrected_sha:
        raise ValueError("Correction SHA only on resolution")
    metadata=api.get(spreadsheetId=spreadsheet_id,fields="sheets(properties(sheetId,title))").execute()
    ids={s["properties"]["title"]:s["properties"]["sheetId"] for s in metadata["sheets"]}
    change_id=str(uuid4())
    stamp=datetime.now(timezone(timedelta(hours=9))).isoformat()
    def cells(items):
        return [{"userEnteredValue":{"stringValue":v}} for v in items]
    def update(col,items):
        return {"updateCells":{"start":{"sheetId":ids["Findings"],"rowIndex":row_number-1,"columnIndex":col},"rows":[{"values":cells(items)}],"fields":"userEnteredValue"}}
    requests=[update(7,[new_status])]
    if actor=="ChatGPT" and new_status=="RESOLVED":
        requests.append(update(8,[sha]))
    if actor=="Gemini":
        requests.append(update(9,[evidence]))
    log=[change_id,finding_id,actor,stamp,previous,new_status,sha,evidence,""]
    requests.append({"appendCells":{"sheetId":ids["Change_Log"],"rows":[{"values":cells(log)}],"fields":"userEnteredValue"}})
    api.batchUpdate(spreadsheetId=spreadsheet_id,body={"requests":requests}).execute()
    reread=values.get(spreadsheetId=spreadsheet_id,range=f"Findings!A{row_number}:J{row_number}").execute().get("values",[])
    logs=values.get(spreadsheetId=spreadsheet_id,range="Change_Log!A2:I").execute().get("values",[])
    if not reread or reread[0][0]!=finding_id or reread[0][7]!=new_status or not any((r+[""]*9)[:9]==log for r in logs):
        raise RuntimeError("Write/readback mismatch; reconcile before retry")
    if new_status=="RESOLVED" and not test and reread[0][8]!=sha:
        raise RuntimeError("Correction SHA mismatch")
    return change_id
