"""Companion gate for unified publishing: fail closed on unresolved manual publication."""
import json
from pathlib import Path

def pending(root):
    result=[]
    for path in sorted((Path(root)/'status/manual-publish').glob('*.json')):
        state=json.loads(path.read_text())
        if state['status']!='DONE': result.append(path.stem)
    return result
if __name__=='__main__':
    blocked=pending(Path.cwd())
    if blocked: raise SystemExit('Manual publication fence: '+', '.join(blocked))
