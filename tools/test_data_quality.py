import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from data_quality import classify_source, collect

class QualityTests(unittest.TestCase):
    def test_curated_cases(self):
        data=json.loads((Path(__file__).parent.parent/"benchmarks"/"data_quality_v1.json").read_text())
        ids=set(); inputs=set()
        for c in data["cases"]:
            with self.subTest(c=c["id"]):
                self.assertNotIn(c["id"],ids); ids.add(c["id"])
                key=json.dumps(c["input"],sort_keys=True)
                self.assertNotIn(key,inputs);inputs.add(key)
                self.assertEqual(c["provenance"],"synthetic")
                self.assertEqual(classify_source(c["input"]),c["expected"])
    def test_aggregate_and_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fixture.sqlite"
            db=sqlite3.connect(p)
            db.executescript("create table contracts(sources_path);create table candidates(address);create table runs(status);create table reviews(address);")
            db.executemany("insert into contracts values (?)",[(None,),("{}",),("broken",),('{"A.sol":"contract A {}"}',)])
            db.executemany("insert into runs values (?)",[("completed",),("failed",),("running",)])
            db.commit();db.close()
            before=p.read_bytes()
            r=collect(p)
            self.assertEqual(r["contracts"],4)
            self.assertEqual(r["source_missing"],2)
            self.assertEqual(r["source_invalid"],1)
            self.assertEqual(r["source_present_unvalidated"],1)
            self.assertEqual(r["runs_other"],1)
            self.assertEqual(p.read_bytes(),before)
