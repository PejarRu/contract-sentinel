#!/usr/bin/env python3
"""Read historical QA labels; publish only aggregate counts to a separate tab."""
import argparse
from collections import Counter
import datetime
import fcntl
import json
import os
from pathlib import Path
from archive_inventory import Sheets, private_write

TITLE = "QA v2 - Resumen historico"
HEADER = ["metric", "value", "unit", "interpretation", "updated_utc"]
LABELS = ("fp", "descartado_filtro", "descartado_sin_fuente", "requiere_mas_pruebas", "bug_real", "pendiente", "revisado", "reportado")
def summarize(values):
    if not values or values[0][:3] != ["veredicto", "pruebas_ejecutadas", "explotable"]:
        raise ValueError("Unexpected historical QA schema")
    counts = Counter()
    for row in values[1:]:
        if not any(str(x).strip() for x in row):
            continue
        label = str(row[0]).strip().lower() if row else ""
        counts[label if label in LABELS else "other_or_blank"] += 1
        counts["total"] += 1
        if len(row)>1 and "scanner determinista" in str(row[1]).casefold():
            counts["scanner_mentioned"] += 1
    return counts

def rows(counts, stamp):
    entries = [("total", "Rows with historical QA data; not independent validation")]
    entries += [(label, "Historical label only; not confirmed ground truth") for label in LABELS]
    entries += [("other_or_blank", "Unrecognized or absent verdict"), ("scanner_mentioned", "Historical test text mentions deterministic scanner; not an independent audit")]
    return [HEADER]+[[k,str(counts[k]),"rows",d,stamp] for k,d in entries]

def publish(client, expected):
    sheet=next((s["properties"] for s in client.metadata()["sheets"] if s["properties"]["title"]==TITLE),None)
    if sheet is None:
        client.call(":batchUpdate","POST",{"requests":[{"addSheet":{"properties":{"title":TITLE,"gridProperties":{"rowCount":len(expected),"columnCount":5,"frozenRowCount":1}}}}]})
    else:
        grid=sheet["gridProperties"]
        if grid["rowCount"]!=len(expected) or grid["columnCount"]!=5:
            raise ValueError("Unexpected summary dimensions")
    path=client.values(TITLE,1,len(expected))
    got=client.call(path+"?valueRenderOption=UNFORMATTED_VALUE").get("values",[])
    if got and (len(got)!=len(expected) or got[0]!=HEADER or any(len(a)!=5 or a[0]!=b[0] or a[2:4]!=b[2:4] for a,b in zip(got[1:],expected[1:]))):
        raise ValueError("Summary schema conflict")
    client.call(path+"?valueInputOption=RAW","PUT",{"values":expected})
    if client.call(path+"?valueRenderOption=UNFORMATTED_VALUE").get("values",[])!=expected:
        raise ValueError("QA summary read-back failed")

def main():
    import urllib.parse
    os.umask(0o077)
    p=argparse.ArgumentParser()
    p.add_argument("--directory",type=Path,required=True)
    p.add_argument("--key",type=Path,required=True)
    p.add_argument("--sheet-id",required=True)
    a=p.parse_args()
    with (a.directory/"publish.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        c=Sheets(json.loads(a.key.read_text()),a.sheet_id)
        historical=next(s["properties"] for s in c.metadata()["sheets"] if s["properties"]["title"]=="Revisiones")
        path="/values/"+urllib.parse.quote("'Revisiones'!H1:J"+str(historical["gridProperties"]["rowCount"]),safe="")
        counts=summarize(c.call(path+"?valueRenderOption=UNFORMATTED_VALUE").get("values",[]))
        stamp=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        publish(c,rows(counts,stamp))
        print("Historical QA summary OK",json.dumps(counts,sort_keys=True))
if __name__=="__main__":
    main()
