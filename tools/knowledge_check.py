#!/usr/bin/env python3
"""Validate the local, reviewed QA knowledge catalog. No external inputs or model calls."""
import hashlib
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parent.parent/"benchmarks"
FIELDS={"id","category","statement","state","evidence","scope"}
STATES={"validated_for_reporting","reporting_policy","evaluation_policy","operational_policy"}
CATEGORIES={"data_quality","qa","benchmark","maintenance"}
POLICY_EVIDENCE={"existing reporting policy","dataset methodology","test_backup_health.py","test_sheet_index.py"}

def load_version(path, expected_version):
    doc=json.loads(path.read_text())
    if set(doc)!={"version","entries"} or doc["version"]!=expected_version or not isinstance(doc["entries"],list):
        raise ValueError("invalid catalog structure")
    fixtures={c["id"] for filename in ("data_quality_v1.json","data_quality_regression_v2.json") for c in json.loads((path.parent/filename).read_text())["cases"]}
    ids=set()
    for item in doc["entries"]:
        if set(item)!=FIELDS or not all(isinstance(v,str) and v.strip() for v in item.values()):
            raise ValueError("invalid entry")
        if not re.fullmatch(r"K[0-9]{3}",item["id"]) or item["id"] in ids:
            raise ValueError("duplicate or malformed ID")
        ids.add(item["id"])
        if item["scope"]!="general" or item["state"] not in STATES or item["category"] not in CATEGORIES:
            raise ValueError("unsupported scope, state or category")
        if len(item["statement"])>500:
            raise ValueError("oversize statement")
        match=re.fullmatch(r"synthetic (q|h)([0-9]{2})-\1([0-9]{2})",item["evidence"])
        if match:
            prefix,start,end=match.groups()
            if int(start)>int(end) or not all(f"{prefix}{n:02d}" in fixtures for n in range(int(start),int(end)+1)):
                raise ValueError("missing fixture evidence")
        elif item["evidence"] not in POLICY_EVIDENCE:
            raise ValueError("unknown evidence reference")
    return doc

def validate(root=ROOT):
    previous=load_version(root/"knowledge_v1.json",1)
    current=load_version(root/"knowledge_v2.json",2)
    if current["entries"][:len(previous["entries"])]!=previous["entries"]:
        raise ValueError("historical knowledge edited")
    return {"version":2,"entries":len(current["entries"]),"preserved":len(previous["entries"]),
            "sha256":hashlib.sha256((root/"knowledge_v2.json").read_bytes()).hexdigest(),
            "scope":"reporting and operational QA only"}

if __name__=="__main__":
    print(json.dumps(validate(),sort_keys=True))
