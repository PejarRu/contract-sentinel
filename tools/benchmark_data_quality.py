#!/usr/bin/env python3
"""Score a frozen synthetic source-quality fixture corpus."""
import collections
import hashlib
import json
from pathlib import Path
from data_quality import classify_source

p=Path(__file__).parent.parent/"benchmarks"/"data_quality_v1.json"
raw=p.read_bytes()
cases=json.loads(raw)["cases"]
confusion=collections.defaultdict(collections.Counter)
for c in cases:
    confusion[c["expected"]][classify_source(c["input"])]+=1
print(json.dumps({"dataset_sha256":hashlib.sha256(raw).hexdigest(),"cases":len(cases),"correct":sum(classify_source(c["input"])==c["expected"] for c in cases),"confusion":confusion},indent=2))
