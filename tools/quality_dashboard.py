#!/usr/bin/env python3
"""Machine-owned aggregate quality dashboard, isolated from historical QA."""
import argparse
import datetime
import fcntl
import json
import os
from pathlib import Path
from archive_inventory import Sheets
from data_quality import collect

TITLE="Dashboard v2 - Sentinel"
HEADER=["metric","value","unit","interpretation","updated_utc"]
METRICS=[
 ("candidates","records","Discovered inventory, not audited contracts"),
 ("contracts","records","Rows stored in contracts"),
 ("source_present_unvalidated","records","Nonempty text; not verified compilation or audit"),
 ("source_missing","records","No usable stored source text; reason not known historically"),
 ("source_invalid","records","Invalid JSON or incompatible storage shape"),
 ("source_coverage","percent","Nonempty source text / stored contracts"),
 ("runs_completed","runs","Execution status only; not audit coverage"),
 ("runs_failed","runs","Recorded failed cycles"),
 ("runs_other","runs","Other or unfinished cycles"),
 ("reviews_recorded","records","Tracker entries, not independently validated reviews"),
]

def rows(stats,stamp):
    stats=dict(stats)
    stats["source_coverage"]=round(100*stats["source_present_unvalidated"]/stats["contracts"],2) if stats["contracts"] else 0
    return [HEADER]+[[k,str(stats[k]),u,d,stamp] for k,u,d in METRICS]

def publish(client,stats,stamp):
    expected=rows(stats,stamp)
    sheet=next((s["properties"] for s in client.metadata()["sheets"] if s["properties"]["title"]==TITLE),None)
    if sheet is None:
        client.call(":batchUpdate","POST",{"requests":[{"addSheet":{"properties":{"title":TITLE,"gridProperties":{"rowCount":len(expected),"columnCount":5,"frozenRowCount":1}}}}]})
    else:
        grid=sheet["gridProperties"]
        if grid["columnCount"]!=5 or grid["rowCount"]!=len(expected):
            raise ValueError("Unexpected dashboard dimensions")
    path=client.values(TITLE,1,len(expected))
    existing=client.call(path+"?valueRenderOption=UNFORMATTED_VALUE").get("values",[])
    if existing:
        if len(existing)!=len(expected) or existing[0]!=HEADER or any(len(r)!=5 or r[0]!=e[0] or r[2:4]!=e[2:4] for r,e in zip(existing[1:],expected[1:])):
            raise ValueError("Dashboard schema conflict; refusing overwrite")
    client.call(path+"?valueInputOption=RAW","PUT",{"values":expected})
    got=client.call(path+"?valueRenderOption=UNFORMATTED_VALUE").get("values",[])
    if got!=expected:
        raise ValueError("Dashboard read-back mismatch")
    return len(expected)-1

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser()
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--directory",type=Path,required=True)
    p.add_argument("--key",type=Path,required=True)
    p.add_argument("--sheet-id",required=True)
    a=p.parse_args()
    with (a.directory/"publish.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        stats=collect(a.db)
        stamp=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        client=Sheets(json.loads(a.key.read_text()),a.sheet_id)
        print("quality dashboard OK",publish(client,stats,stamp),"metrics")

if __name__=="__main__":
    main()
