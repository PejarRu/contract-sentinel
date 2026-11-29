import unittest
from unittest.mock import patch
import sync_inventory as s

class FakeSheets:
    def __init__(self):
        self.tabs={"QA":{"sheetId":99,"gridProperties":{"rowCount":1,"columnCount":5},"data":[["keep"]*5]}}
    def metadata(self):
        return {"sheets":[{"properties":{"title":k,"sheetId":v["sheetId"],"gridProperties":v["gridProperties"]}} for k,v in self.tabs.items()]}
    def values(self,title,start,end):
        return f"{title}|{start}|{end}"
    def call(self,path,method="GET",body=None):
        if path==":batchUpdate":
            req=body["requests"][0]
            if "addSheet" in req:
                p=req["addSheet"]["properties"]; self.tabs[p["title"]]={"sheetId":1,"gridProperties":p["gridProperties"],"data":[]}
            else:
                self.tabs[s.TITLE]["gridProperties"].update(req["updateSheetProperties"]["properties"]["gridProperties"])
            return {}
        title,a,b=path.split("?")[0].split("|"); a,b=int(a),int(b)
        data=self.tabs[title]["data"]
        if method=="PUT":
            while len(data)<b: data.append([""]*5)
            data[a-1:b]=[r[:] for r in body["values"]]
            return {}
        return {"values":[r[:] for r in data[a-1:b]]}

def row(n):
    return [f"fixture-{n}","Example","","1","2026-11-29 00:00:00"]

class SyncTests(unittest.TestCase):
    @patch("sync_inventory.time.sleep")
    def test_limit_resume_idempotency_and_QA(self,_):
        client=FakeSheets()
        base={s.identity(row(0))}
        rows=[row(n) for n in range(5)]
        self.assertEqual(s.sync(client,base,rows,2)["added"],2)
        self.assertEqual(s.sync(client,base,rows,2)["added"],2)
        self.assertEqual(s.sync(client,base,rows,2)["added"],0)
        self.assertEqual(client.tabs[s.TITLE]["data"],[s.HEADER]+rows[1:])
        self.assertEqual(client.tabs["QA"]["data"],[["keep"]*5])
    @patch("sync_inventory.time.sleep")
    def test_duplicate_conflict(self,_):
        c=FakeSheets(); s.sync(c,set(),[row(1)])
        c.tabs[s.TITLE]["data"].append(row(1))
        with self.assertRaises(ValueError):
            s.sync(c,set(),[row(2)])
    @patch("sync_inventory.time.sleep")
    def test_growth(self,_):
        c=FakeSheets(); rows=[row(n) for n in range(1001)]
        self.assertEqual(s.sync(c,set(),rows)["added"],1001)
        self.assertEqual(c.tabs[s.TITLE]["gridProperties"]["rowCount"],2000)
        self.assertEqual(s.sync(c,set(),rows)["added"],0)
