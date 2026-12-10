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
