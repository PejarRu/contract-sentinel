#!/usr/bin/env python3
"""Publish immutable inventory snapshots, never modify review tabs."""
import argparse
import base64
import csv
import hashlib
import fcntl
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

HEADER = ["address", "name", "symbol", "chain_id", "discovered_at"]
SCOPE = "https://www.googleapis.com/auth/spreadsheets"
TOKEN_URL = "https://oauth2.googleapis.com/token"
CHUNK = 500

def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

def private_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(data)
    try:
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)

def request(url, method="GET", body=None, token=None, form=False):
    headers = {}
    if token:
        headers["Authorization"] = "Bearer " + token
    if body is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
        body = urllib.parse.urlencode(body).encode() if form else json.dumps(body, ensure_ascii=False).encode()
    for n in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=headers, method=method), timeout=45) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or n == 4:
                raise RuntimeError(f"HTTP {e.code} on Google API ({method})") from None
        except (urllib.error.URLError, TimeoutError):
            if n == 4:
                raise RuntimeError("Google API network timeout") from None
        time.sleep(min(30, 2 ** n))
    raise RuntimeError("request failed")

def validate_key(key):
    if not isinstance(key, dict) or key.get("type") != "service_account" or not str(key.get("client_email", "")).endswith(".gserviceaccount.com") or not str(key.get("private_key", "")).startswith("-----BEGIN PRIVATE KEY-----"):
        raise ValueError("Expected a Google service-account JSON key, not an API key or OAuth client")

def access_token(key):
    validate_key(key)
    now = int(time.time())
    head = b64(json.dumps({"alg":"RS256","typ":"JWT"}, separators=(",", ":")).encode())
    claims = b64(json.dumps({"iss":key["client_email"],"scope":SCOPE,"aud":TOKEN_URL,"iat":now,"exp":now+3500}, separators=(",", ":")).encode())
    unsigned = (head + "." + claims).encode()
    with tempfile.NamedTemporaryFile() as f:
        f.write(key["private_key"].encode()); f.flush()
        sig = subprocess.run(["openssl","dgst","-sha256","-sign",f.name], input=unsigned, capture_output=True, check=True).stdout
    response = request(TOKEN_URL, "POST", {"grant_type":"urn:ietf:params:oauth:grant-type:jwt-bearer","assertion":unsigned.decode()+"."+b64(sig)}, form=True)
    return response["access_token"], now + int(response.get("expires_in", 3600))

class Sheets:
    def __init__(self, key, sheet_id):
        self.key, self.base, self.token, self.expiry = key, "https://sheets.googleapis.com/v4/spreadsheets/"+urllib.parse.quote(sheet_id, safe=""), None, 0
    def call(self, path="", method="GET", body=None):
        if time.time() > self.expiry-60:
            self.token, self.expiry = access_token(self.key)
        return request(self.base+path, method, body, self.token)
    def metadata(self):
        return self.call("?fields=spreadsheetId,sheets(properties(sheetId,title,gridProperties))")
    def values(self, title, start, end):
        a1 = f"'{title}'!A{start}:E{end}"
        return "/values/"+urllib.parse.quote(a1, safe="")

def safe_cell(x):
    s = "" if x is None else str(x)
    # Prevent spreadsheet formula execution if someone opens the CSV directly.
    if s.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + s
    return s

def snapshot(db_path, source, directory):
    db = sqlite3.connect(Path(db_path).resolve().as_uri()+"?mode=ro", uri=True)
    try:
        db.execute("BEGIN")
        rows = db.execute("SELECT address,name,symbol,chainId,discovered_at FROM candidates ORDER BY discovered_at,address").fetchall()
    finally:
        db.close()
    if not rows:
        raise ValueError(f"No inventory rows in {source}")
    start, end = rows[0][4][:10], rows[-1][4][:10]
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=directory, delete=False) as f:
        tmp = Path(f.name)
        writer = csv.writer(f)
        writer.writerow(HEADER)
        writer.writerows([safe_cell(v) for v in row] for row in rows)
    digest = hashlib.sha256(tmp.read_bytes()).hexdigest()
    title = f"{source} {start} a {end} {digest[:8]}"
    path = directory / (title+".csv")
    os.replace(tmp, path)
    os.chmod(path, 0o600)
    return {"file":path.name,"title":title,"rows":len(rows)+1,"sha256":digest}

def publish(client, directory, manifest):
    # Existing tabs are never resized or overwritten. A restart may resume only
    # the same immutable snapshot, and must match any already populated cells.
    for entry in manifest:
        path = directory / entry["file"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            raise ValueError("Snapshot checksum mismatch")
        with path.open(encoding="utf-8", newline="") as f:
            rows = list(csv.reader(f))
        if len(rows) != entry["rows"] or rows[0] != HEADER or any(len(r)!=len(HEADER) for r in rows):
            raise ValueError("Invalid snapshot shape")
        title = entry["title"]
        meta = client.metadata()
        props = next((s["properties"] for s in meta.get("sheets",[]) if s["properties"]["title"] == title), None)
        if props is None:
            client.call(":batchUpdate","POST",{"requests":[{"addSheet":{"properties":{"title":title,"gridProperties":{"rowCount":len(rows),"columnCount":len(HEADER),"frozenRowCount":1}}}}]})
        else:
            grid = props["gridProperties"]
            if grid["rowCount"] != len(rows) or grid["columnCount"] != len(HEADER):
                raise ValueError(f"Existing snapshot has a different size: {title}")
        for i in range(0,len(rows),CHUNK):
            expected = rows[i:i+CHUNK]
            path = client.values(title,i+1,i+len(expected))
            got = client.call(path).get("values",[])
            normalized = [(list(r)+[""]*len(HEADER))[:len(HEADER)] for r in got]
            normalized += [[""]*len(HEADER) for _ in range(len(expected)-len(normalized))]
            if normalized != expected:
                if any(v != "" and v != expected[j][k] for j,r in enumerate(normalized) for k,v in enumerate(r)):
                    raise ValueError(f"Existing user data differs in {title}, starting at row {i+1}")
                client.call(path+"?valueInputOption=RAW","PUT",{"values":expected})
            print(f"{title}: {i+len(expected)}/{len(rows)}",flush=True)
            time.sleep(1.25)

def main():
    os.umask(0o077)
    p = argparse.ArgumentParser()
    p.add_argument("action",choices=["export","install-key","check","publish"])
    p.add_argument("--directory",type=Path,required=True)
    p.add_argument("--key",type=Path)
    p.add_argument("--sheet-id")
    p.add_argument("--oracle",type=Path)
    p.add_argument("--hetzner",type=Path)
    a=p.parse_args()
    manifest_path=a.directory/"manifest.json"
    if a.action=="export":
        if not a.oracle or not a.hetzner: p.error("both database paths required")
        manifest=[snapshot(a.oracle,"Oracle",a.directory),snapshot(a.hetzner,"Hetzner",a.directory)]
        private_write(manifest_path,json.dumps(manifest,indent=2).encode())
        for e in manifest: print(e["title"],e["rows"]-1,"rows",e["sha256"])
        return
    if not a.key or not a.sheet_id: p.error("--key and --sheet-id required")
    if a.action=="install-key":
        raw=sys.stdin.buffer.read(65537)
        if len(raw)>65536: raise ValueError("Key JSON too large")
        key=json.loads(raw)
        client=Sheets(key,a.sheet_id)
        client.metadata()
        private_write(a.key,raw)
        print("Service account authenticated; key stored with mode 0600.")
        return
    client=Sheets(json.loads(a.key.read_text()),a.sheet_id)
    if a.action=="check":
        print("Authentication OK; tabs:",len(client.metadata().get("sheets",[])))
    else:
        with (a.directory/"publish.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            publish(client,a.directory,json.loads(manifest_path.read_text()))
        print("Snapshot upload completed.")
if __name__=="__main__":
    try:
        main()
    except (ValueError,RuntimeError,KeyError,sqlite3.Error,subprocess.CalledProcessError,OSError) as e:
        print("Maintenance failed:",type(e).__name__,str(e) if isinstance(e,(ValueError,RuntimeError)) else "check configuration",file=sys.stderr)
        sys.exit(1)
