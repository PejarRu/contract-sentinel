#!/usr/bin/env python3
"""Aggregate data quality only; no contract identifiers or findings leave SQLite."""
import argparse
import collections
import json
import sqlite3
from pathlib import Path

def classify_source(raw):
    if raw is None or (isinstance(raw,str) and not raw.strip()):
        return "missing"
    try:
        value=json.loads(raw)
    except (ValueError,TypeError):
        return "invalid_json"
    if not isinstance(value,dict) or any(not isinstance(v,str) for v in value.values()):
        return "invalid_shape"
    if not any(v.strip() for v in value.values()):
        return "empty"
    return "present_unvalidated"

def collect(path):
    db=sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True,timeout=15)
    try:
        db.execute("BEGIN")
        counts=collections.Counter(classify_source(r[0]) for r in db.execute("SELECT sources_path FROM contracts"))
        total=sum(counts.values())
        stats={
            "contracts":total,
            "source_present_unvalidated":counts["present_unvalidated"],
            "source_missing":counts["missing"]+counts["empty"],
            "source_invalid":counts["invalid_json"]+counts["invalid_shape"],
            "candidates":db.execute("SELECT count(*) FROM candidates").fetchone()[0],
            "runs_completed":db.execute("SELECT count(*) FROM runs WHERE status='completed'").fetchone()[0],
            "runs_failed":db.execute("SELECT count(*) FROM runs WHERE status='failed'").fetchone()[0],
            "runs_other":db.execute("SELECT count(*) FROM runs WHERE status NOT IN ('completed','failed')").fetchone()[0],
            "reviews_recorded":db.execute("SELECT count(*) FROM reviews").fetchone()[0],
        }
        return stats
    finally:
        db.close()

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--db",type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(collect(args.db),sort_keys=True))
