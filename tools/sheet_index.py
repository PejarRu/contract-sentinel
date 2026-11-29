#!/usr/bin/env python3
"""Index and aggregate inventory provenance, never modify historical data."""
import argparse
import csv
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from contextlib import closing
from archive_inventory import Sheets

TITLE = "Inicio - Sentinel"
HEADER = ["seccion", "elemento", "valor", "uso", "actualizado_utc"]

def counts(directory, db_path):
    manifest = json.loads((directory/"manifest.json").read_text())
    inventories = {}
    for item in manifest:
        path=directory/item["file"]
        if hashlib.sha256(path.read_bytes()).hexdigest()!=item["sha256"]:
            raise ValueError("Archive checksum mismatch")
        with path.open(encoding="utf-8",newline="") as f:
            data=list(csv.reader(f))
        if len(data)!=item["rows"] or data[0]!=["address","name","symbol","chain_id","discovered_at"]:
            raise ValueError("Archive schema mismatch")
        source=item["title"].split()[0]
        if source in inventories: raise ValueError("Duplicate archive source")
        inventories[source]={(r[3],r[0].lower()) for r in data[1:]}
    if set(inventories)!={"Oracle","Hetzner"}:
        raise ValueError("Unexpected archive sources")
    o,h=inventories["Oracle"],inventories["Hetzner"]
    with closing(sqlite3.connect(Path(db_path).resolve().as_uri()+"?mode=ro",uri=True,timeout=10)) as c:
        live={(str(chain),addr.lower()) for chain,addr in c.execute("SELECT chainId,address FROM candidates")}
    return {"oracle_archive":len(o),"hetzner_archive":len(h),"overlap":len(o&h),"historic_unique":len(o|h),"oracle_current":len(live),"combined_unique":len(o|h|live),"hetzner_only":len(h-live)}

def rows(c, stamp):
    inventory=[
      ("Oracle historico",c["oracle_archive"],"Registros unicos del CSV original de Oracle"),
      ("Hetzner historico",c["hetzner_archive"],"Registros unicos del CSV original de Hetzner"),
      ("Solapamiento historico",c["overlap"],"Identidades compartidas entre ambos archivos"),
      ("Historico unico",c["historic_unique"],"Union de los dos CSV por cadena y direccion"),
      ("Oracle actual",c["oracle_current"],"Inventario actual de SQLite; no equivale a auditorias"),
      ("Total unico consolidado",c["combined_unique"],"Union de archivos y Oracle actual, sin duplicados"),
      ("Solo historico Hetzner",c["hetzner_only"],"Identidades de Hetzner ausentes en Oracle actual; se conservan")
    ]
    out=[HEADER]+[["Inventario",k,str(v),d,stamp] for k,v,d in inventory]
    tabs=[
      ("Dashboard v2 - Sentinel","Automatica","Indicadores operativos y cobertura de fuentes; no certifica seguridad"),
      ("QA v2 - Resumen historico","Automatica","Resumen de etiquetas originales; no verdad independiente"),
      ("Oracle incremental desde 2026-11-28","Automatica","Nuevos registros posteriores al archivo original"),
      ("Oracle 2026-09-25 a 2026-11-28 261e1fb8","Historico","Archivo original inmutable"),
      ("Hetzner 2026-10-02 a 2026-11-28 a7724a32","Historico","Archivo original inmutable"),
      ("Contrato encontrados","Historico","Hoja original conservada"),
      ("Revisiones","Humana / historica","Etiquetas originales conservadas"),
      ("QA","Humana / historica","Hoja original conservada")
    ]
    return out+[["Pestanas",k,v,d,stamp] for k,v,d in tabs]

def publish(client, expected):
    allprops=[s["properties"] for s in client.metadata()["sheets"]]
    sheet=next((p for p in allprops if p["title"]==TITLE),None)
    created = sheet is None
    if created:
        client.call(":batchUpdate","POST",{"requests":[{"addSheet":{"properties":{"title":TITLE,"gridProperties":{"rowCount":len(expected),"columnCount":5,"frozenRowCount":1}}}}]})
        allprops=[s["properties"] for s in client.metadata()["sheets"]]
        sheet=next(p for p in allprops if p["title"]==TITLE)
    grid=sheet["gridProperties"]
    if grid["rowCount"]!=len(expected) or grid["columnCount"]!=5:
        raise ValueError("Unexpected index dimensions")
    path=client.values(TITLE,1,len(expected))
    got=client.call(path+"?valueRenderOption=UNFORMATTED_VALUE").get("values",[])
    if got and (len(got)!=len(expected) or got[0]!=HEADER or any(len(a)!=5 or a[:2]!=b[:2] or a[3]!=b[3] for a,b in zip(got[1:],expected[1:]))):
        raise ValueError("Index schema conflict")
    client.call(path+"?valueInputOption=RAW","PUT",{"values":expected})
    if client.call(path+"?valueRenderOption=UNFORMATTED_VALUE").get("values",[])!=expected:
        raise ValueError("Index read-back mismatch")
    # Existing presentation belongs to the human; do not reset formatting hourly.
    if not created:
        return
    requests=[]
    for p in allprops:
        if p["title"] != TITLE:
            continue
        sid=p["sheetId"]
        requests.append({"repeatCell":{"range":{"sheetId":sid,"startRowIndex":0,"endRowIndex":1,"startColumnIndex":0,"endColumnIndex":5},"cell":{"userEnteredFormat":{"backgroundColor":{"red":0.09,"green":0.18,"blue":0.29},"textFormat":{"bold":True,"foregroundColor":{"red":1,"green":1,"blue":1}}}},"fields":"userEnteredFormat(backgroundColor,textFormat)"}})
        for i,width in enumerate([170,245,130,510,210] if p["title"]==TITLE else [235,100,85,540,210]):
            requests.append({"updateDimensionProperties":{"range":{"sheetId":sid,"dimension":"COLUMNS","startIndex":i,"endIndex":i+1},"properties":{"pixelSize":width},"fields":"pixelSize"}})
    client.call(":batchUpdate","POST",{"requests":requests})

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser()
    p.add_argument("--directory",type=Path,required=True)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--key",type=Path,required=True)
    p.add_argument("--sheet-id",required=True)
    a=p.parse_args()
    with (a.directory/"publish.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        c=counts(a.directory,a.db)
        stamp=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        publish(Sheets(json.loads(a.key.read_text()),a.sheet_id),rows(c,stamp))
        print("Inventory index OK",json.dumps(c,sort_keys=True))

if __name__=="__main__":
    main()
