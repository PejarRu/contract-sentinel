import csv
import tempfile
import unittest
from pathlib import Path
import sqlite3
from unittest.mock import patch
import archive_inventory as a

class FakeSheets:
    def __init__(self):
        self.sheets = {}
        self.writes = 0
    def metadata(self):
        return {"sheets":[{"properties":{"title":t,"gridProperties":{"rowCount":len(v),"columnCount":5}}} for t,v in self.sheets.items()]}
    def values(self,title,start,end):
        return f"{title}|{start}|{end}"
    def call(self,path,method="GET",body=None):
        if path == ":batchUpdate":
            props=body["requests"][0]["addSheet"]["properties"]
            self.sheets[props["title"]]=[[""]*5 for _ in range(props["gridProperties"]["rowCount"])]
            return {}
        if "|" in path:
            t,s,e=path.split("?",1)[0].split("|")
            s,e=int(s),int(e)
            if method=="PUT":
                self.sheets[t][s-1:e]=body["values"]
                self.writes+=1
                return {}
            return {"values":self.sheets[t][s-1:e]}
        raise AssertionError(path)

class ArchiveTests(unittest.TestCase):
    def test_stable_export_and_formula_safety(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)
            db=sqlite3.connect(p/"fixture.db")
            db.execute("create table candidates(address,name,symbol,chainId,discovered_at)")
            db.execute("insert into candidates values(?,?,?,?,?)",("fixture","=formula","TEST",1,"2026-01-01 00:00:00"))
            db.commit();db.close()
            first=a.snapshot(p/"fixture.db","Fixture",p)
            self.assertEqual(first,a.snapshot(p/"fixture.db","Fixture",p))
            with (p/first["file"]).open() as f:
                rows=list(csv.reader(f))
            self.assertEqual(rows[1][1],"'=formula")
            self.assertEqual(first["rows"],2)
    @patch("archive_inventory.time.sleep")
    def test_publish_resume_and_refuse_conflicting_data(self, _sleep):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)
            db=sqlite3.connect(p/"fixture.db")
            db.execute("create table candidates(address,name,symbol,chainId,discovered_at)")
            db.execute("insert into candidates values(?,?,?,?,?)",("fixture","Fixture","TEST",1,"2026-01-01 00:00:00"))
            db.commit();db.close()
            entry=a.snapshot(p/"fixture.db","Fixture",p)
            sheets=FakeSheets()
            sheets.sheets["Revisiones"]=[["original"]*5]
            a.publish(sheets,p,[entry])
            self.assertEqual(sheets.writes,1)
            a.publish(sheets,p,[entry])
            self.assertEqual(sheets.writes,1)
            self.assertEqual(sheets.sheets["Revisiones"],[["original"]*5])
            sheets.sheets[entry["title"]][1][1]="manual edit"
            with self.assertRaises(ValueError):
                a.publish(sheets,p,[entry])
    def test_invalid_key_rejected(self):
        with self.assertRaises(ValueError):
            a.validate_key({"type":"authorized_user"})

if __name__ == "__main__":
    unittest.main()
