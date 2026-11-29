#!/usr/bin/env python3
"""Read-only storage report; never deletes or modifies files."""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import stat

def inspect(root):
    sections={}
    sizes=defaultdict(list)
    seen=set()
    errors=0
    for name in ("archive","app","contracts","data","releases","reports","runtime"):
        base=root/name
        count=0;size=0
        if not base.is_dir() or base.is_symlink():
            continue
        def onerror(_):
            nonlocal errors
            errors+=1
        for folder, dirs, files in os.walk(base,followlinks=False,onerror=onerror):
            dirs[:]=[d for d in dirs if not (Path(folder)/d).is_symlink()]
            for filename in files:
                p=Path(folder)/filename
                try:
                    s=p.lstat()
                    if not stat.S_ISREG(s.st_mode): continue
                    identity=(s.st_dev,s.st_ino)
                    if identity in seen: continue
                    seen.add(identity)
                    count+=1;size+=s.st_size
                    # Only immutable release files and archived files. No live DBs or source caches.
                    if name in ("archive","releases") and s.st_size>=1024*1024 and p.suffix not in (".sqlite",".db",".wal",".shm") and not p.name.endswith(("-wal","-shm")):
                        sizes[s.st_size].append((p,s))
                except OSError: errors+=1
        sections[name]={"files":count,"logical_bytes":size}
    groups=0; duplicate_bytes=0
    for size, members in sizes.items():
        if len(members)<2: continue
        hashes=defaultdict(int)
        for p, before in members:
            try:
                h=hashlib.sha256()
                with p.open("rb") as f:
                    for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
                after=p.lstat()
                if (before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_ino,after.st_size,after.st_mtime_ns):
                    errors+=1; continue
                hashes[h.digest()]+=1
            except OSError: errors+=1
        for n in hashes.values():
            if n>1: groups+=1; duplicate_bytes+=(n-1)*size
    return {"sections":sections,"duplicate_archive_groups":groups,"duplicate_logical_bytes":duplicate_bytes,"read_errors":errors,"note":"No deletion; duplicated backups may be intentional."}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);a=p.parse_args()
    print(json.dumps(inspect(a.root),indent=2,sort_keys=True))
