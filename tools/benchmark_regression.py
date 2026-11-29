#!/usr/bin/env python3
"""Run development and separately curated regression cases; never access live targets."""
import collections
import hashlib
import json
from pathlib import Path
from data_quality import classify_source
ROOT=Path(__file__).parent.parent/"benchmarks"
def evaluate(path):
    raw=path.read_bytes()
    cases=json.loads(raw)["cases"]
    confusion=collections.defaultdict(collections.Counter)
    seen=set()
    for case in cases:
        assert case["scope"]=="data_quality" and case["provenance"]=="synthetic"
        key=json.dumps(case["input"],sort_keys=True)
        assert key not in seen
        seen.add(key)
        confusion[case["expected"]][classify_source(case["input"])]+=1
    return {"dataset":path.name,"sha256":hashlib.sha256(raw).hexdigest(),"cases":len(cases),"correct":sum(confusion[label][label] for label in confusion),"confusion":dict(confusion)},seen
def run():
    dev, d=evaluate(ROOT/"data_quality_v1.json")
    regression, r=evaluate(ROOT/"data_quality_regression_v2.json")
    assert not d.intersection(r),"Cross-corpus duplicate"
    return {"scope":"data quality only; not security accuracy","development":dev,"regression":regression}
if __name__=="__main__":
    print(json.dumps(run(),indent=2,sort_keys=True))
