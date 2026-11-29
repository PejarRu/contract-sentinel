import unittest
from quality_dashboard import publish,TITLE,HEADER,METRICS
from test_sync_inventory import FakeSheets

class DashboardTests(unittest.TestCase):
    def test_publish_refresh_and_preserve_qa(self):
        c=FakeSheets()
        stats={k:0 for k,_,_ in METRICS}
        stats.update(contracts=4,source_present_unvalidated=1)
        self.assertEqual(publish(c,stats,"first"),len(METRICS))
        self.assertEqual(publish(c,stats,"second"),len(METRICS))
        self.assertEqual(c.tabs["QA"]["data"],[["keep"]*5])
        data=c.tabs[TITLE]["data"]
        self.assertEqual(data[0],HEADER)
        self.assertEqual(next(r for r in data if r[0]=="source_coverage")[1],"25.0")
        data[1][0]="human changed"
        with self.assertRaises(ValueError):
            publish(c,stats,"third")
