#!/usr/bin/env python3
"""Check archived backup integrity only. No live databases or contract contents are processed."""
import argparse
from contextlib import closing
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import tempfile

ARCHIVES={
    "pre-canonical-20261129":("oracle.sqlite",),
    "hetzner-20261128":("hetzner-sentinel.tar.gz","repository.bundle","cron.before","cron.disabled"),
}

def sha256(path):
    h=hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda:stream.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()

def verify(root):
    result={}
    for folder, files in ARCHIVES.items():
        base=root/folder
        try:
            entries={}
            for line in (base/"SHA256SUMS").read_text().splitlines():
                digest,name=line.split(maxsplit=1)
                path=Path(name)
                if not re.fullmatch(r"[0-9a-f]{64}",digest):
                    raise ValueError("invalid digest")
                if path.is_absolute() and path.parent!=base:
                    raise ValueError("unexpected absolute path")
                if not path.is_absolute() and len(path.parts)!=1:
                    raise ValueError("unexpected relative path")
                if path.name in entries: raise ValueError("duplicate manifest entry")
                entries[path.name]=digest
            if set(entries)!=set(files): raise ValueError("unexpected manifest")
        except (OSError,ValueError):
            result[folder]="manifest_error"
            continue
        for name in files:
            key=folder+"/"+name
            path=base/name
            try:
                if not path.is_file() or path.is_symlink():
                    result[key]="missing_or_symlink"
                elif sha256(path)!=entries[name]:
                    result[key]="checksum_mismatch"
                else:
                    result[key]="ok"
            except OSError:
                result[key]="read_error"
    key="pre-canonical-20261129/oracle.sqlite"
    if result.get(key)=="ok":
        try:
            path=root/key
            with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True,timeout=5)) as db:
                result["oracle_backup_sqlite_integrity"]="ok" if db.execute("PRAGMA quick_check").fetchall()==[("ok",)] else "integrity_error"
        except sqlite3.Error:
            result["oracle_backup_sqlite_integrity"]="integrity_error"
    else:
        result["oracle_backup_sqlite_integrity"]="not_checked"
    return result

def transition(previous, current):
    if previous is None: return "baseline"
    if previous==current: return "unchanged"
    return "recovery" if all(v=="ok" for v in current.values()) else "changed_failure"

def store(path,data):
    fd,tmp=tempfile.mkstemp(prefix=".backup-health-",dir=path.parent)
    try:
        with os.fdopen(fd,"w") as f:
            json.dump(data,f,sort_keys=True,indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def main():
    import datetime
    os.umask(0o077)
    p=argparse.ArgumentParser()
    p.add_argument("--archive",type=Path,required=True)
    p.add_argument("--state",type=Path,required=True)
    a=p.parse_args()
    with a.state.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        current=verify(a.archive.resolve())
        previous=json.loads(a.state.read_text())["checks"] if a.state.exists() else None
        change=transition(previous,current)
        healthy=all(v=="ok" for v in current.values())
        if change!="unchanged":
            level="user.info" if healthy else "user.warning"
            subprocess.run(["logger","-t","sentinel-backup-health","-p",level,"backup check "+change+"; healthy="+str(healthy)],check=True)
        store(a.state,{"checked_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),"healthy":healthy,"checks":current})
        print("Backup verification",change,"healthy",healthy,"checks",len(current))
        if not healthy: raise SystemExit(1)

if __name__=="__main__":
    main()
