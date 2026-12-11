"""Bounded optimistic Git transaction on a dedicated disposable checkout."""
import subprocess, time
from pathlib import Path

class GitFailure(RuntimeError): pass
class GitTransaction:
    def __init__(self, root, branch='main', attempts=4, sleep=time.sleep, before_push=None):
        self.root=Path(root).resolve(); self.branch=branch; self.attempts=attempts
        self.sleep=sleep; self.before_push=before_push
        if not 1<=attempts<=5: raise ValueError('attempt limit')
        if self.git('rev-parse','--show-toplevel').stdout.strip()!=str(self.root): raise GitFailure('not checkout root')
        self.git('check-ref-format','--branch',branch)
    def git(self,*args,check=True):
        p=subprocess.run(['git',*args],cwd=self.root,text=True,capture_output=True,timeout=90)
        if check and p.returncode: raise GitFailure(f'git {args[0]} failed ({p.returncode})')
        return p
    def latest(self):
        self.git('fetch','--no-tags','origin',f'refs/heads/{self.branch}:refs/remotes/origin/{self.branch}')
        return self.git('rev-parse',f'refs/remotes/origin/{self.branch}').stdout.strip()
    def checkout(self,sha):
        # This is a disposable checkout, not a user worktree.
        self.git('reset','--hard',sha); self.git('clean','-fd')
    def transact(self,mutate,message):
        for attempt in range(1,self.attempts+1):
            base=self.latest(); self.checkout(base)
            try:
                paths=mutate(self.root,base)
                if paths: self.git('add','--',*paths)
                diff=self.git('diff','--cached','--quiet',check=False).returncode
                if diff not in (0,1): raise GitFailure('git diff failed')
                if diff==0:
                    if self.latest()==base:
                        print(f'git attempt={attempt} no-op base={base}',flush=True); return base
                    print(f'git attempt={attempt} no-op raced; revalidate',flush=True); self.sleep(attempt); continue
                self.git('commit','-m',message); candidate=self.git('rev-parse','HEAD').stdout.strip()
            except Exception:
                self.checkout(base); raise
            if self.before_push: self.before_push(attempt,base,candidate)
            # Explicit refspec, no force; reapply to latest on actual upstream movement.
            p=self.git('push','origin',f'HEAD:refs/heads/{self.branch}',check=False)
            if p.returncode==0:
                print(f'git attempt={attempt} push accepted sha={candidate}',flush=True); return candidate
            upstream=self.latest()
            if upstream==candidate or self.git('merge-base','--is-ancestor',candidate,upstream,check=False).returncode==0:
                print(f'git attempt={attempt} accepted despite response error sha={candidate}',flush=True); return candidate
            if upstream==base:
                self.checkout(base); raise GitFailure('push rejected without upstream movement; no blind retry')
            print(f'git attempt={attempt} non-fast-forward base={base} upstream={upstream}; revalidate',flush=True)
            self.checkout(upstream)
            if attempt<self.attempts: self.sleep(attempt)
        raise GitFailure('bounded push retry exhausted')
