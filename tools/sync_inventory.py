#!/usr/bin/env python3
"""Append-only inventory export. Never writes historical or human review tabs."""
import argparse
import csv
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
from archive_inventory import HEADER, Sheets, safe_cell

TITLE = "Oracle incremental desde 2026-11-28"
CHUNK = 500
MAX_ROWS = 2000

def identity(row):
    return (str(row[3]), str(row[0]).lower())

def read_baseline(directory):
    manifest = json.loads((directory / "manifest.json").read_text())
    matches = [e for e in manifest if e["title"].startswith("Oracle ")]
    if len(matches) != 1:
        raise ValueError("Expected one Oracle baseline")
    entry = matches[0]
    path = directory / entry["file"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
        raise ValueError("Baseline checksum mismatch")
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    if rows[0] != HEADER or len(rows) != entry["rows"] or any(len(r) != 5 for r in rows):
        raise ValueError("Invalid baseline shape")
    return {identity(r) for r in rows[1:]}

def inventory(db_path):
    db = sqlite3.connect(Path(db_path).resolve().as_uri()+"?mode=ro", uri=True, timeout=10)
    try:
        rows = db.execute("SELECT address,name,symbol,chainId,discovered_at FROM candidates ORDER BY discovered_at,address").fetchall()
        return [[safe_cell(v) for v in r] for r in rows]
    finally:
        db.close()

def props(client):
    return next((s["properties"] for s in client.metadata()["sheets"] if s["properties"]["title"] == TITLE), None)

def normalize(r):
    if len(r)>5:
        raise ValueError("Unexpected inventory row width")
    return [str(v) if v is not None else "" for v in r]+[""]*(5-len(r))

def read_rows(client, start, end):
    return [normalize(r) for r in client.call(client.values(TITLE,start,end)+"?valueRenderOption=UNFORMATTED_VALUE").get("values",[])]

def sync(client, baseline, rows, max_rows=MAX_ROWS):
    sheet = props(client)
    if sheet is None:
        try:
            client.call(":batchUpdate","POST",{"requests":[{"addSheet":{"properties":{"title":TITLE,"gridProperties":{"rowCount":1000,"columnCount":5,"frozenRowCount":1}}}}]})
        except RuntimeError:
            if props(client) is None:
                raise
        sheet = props(client)
    grid=sheet["gridProperties"]
    if grid["columnCount"] != 5:
        raise ValueError("Unexpected incremental tab width")
    existing=read_rows(client,1,grid["rowCount"])
    if not existing:
        client.call(client.values(TITLE,1,1)+"?valueInputOption=RAW","PUT",{"values":[HEADER]})
        existing=read_rows(client,1,1)
    if existing[0] != HEADER:
        raise ValueError("Incremental header conflict")
    known=set(baseline)
    for row in existing[1:]:
        if not row[0] or not row[3] or identity(row) in known:
            raise ValueError("Incremental tab contains blank or duplicate identity; refusing overwrite")
        known.add(identity(row))
    pending=[]
    for row in rows:
        ident=identity(row)
        if ident not in known:
            pending.append(row)
            known.add(ident)
    batch=pending[:max_rows]
    if not batch:
        return {"added":0,"pending":0,"existing":len(existing)-1}
    last=len(existing)+len(batch)
    if last>grid["rowCount"]:
        capacity=((last+999)//1000)*1000
        client.call(":batchUpdate","POST",{"requests":[{"updateSheetProperties":{"properties":{"sheetId":sheet["sheetId"],"gridProperties":{"rowCount":capacity}},"fields":"gridProperties.rowCount"}}]})
    start=len(existing)+1
    for i in range(0,len(batch),CHUNK):
        block=batch[i:i+CHUNK]
        a,b=start+i,start+i+len(block)-1
        got=read_rows(client,a,b)
        if got and any(any(r) for r in got):
            if got != block:
                raise ValueError("Incremental range is no longer empty")
        else:
            client.call(client.values(TITLE,a,b)+"?valueInputOption=RAW","PUT",{"values":block})
        if read_rows(client,a,b)!=block:
            raise ValueError("Incremental read-back mismatch")
        time.sleep(1.25)
    return {"added":len(batch),"pending":len(pending)-len(batch),"existing":len(existing)-1}

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser()
    p.add_argument("--directory",type=Path,required=True)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--key",type=Path,required=True)
    p.add_argument("--sheet-id",required=True)
    args=p.parse_args()
    with (args.directory/"publish.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        baseline=read_baseline(args.directory)
        client=Sheets(json.loads(args.key.read_text()),args.sheet_id)
        result=sync(client,baseline,inventory(args.db))
        print("incremental sync OK",json.dumps(result),flush=True)

if __name__=="__main__":
    try:
        main()
    except (ValueError,RuntimeError,KeyError,sqlite3.Error,OSError) as e:
        print("Incremental sync failed:",type(e).__name__,str(e) if isinstance(e,(ValueError,RuntimeError)) else "check configuration",file=sys.stderr)
        sys.exit(1)
