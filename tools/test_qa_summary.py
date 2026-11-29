import unittest
from qa_summary import summarize, rows, publish, TITLE
from test_sync_inventory import FakeSheets

class QASummaryTests(unittest.TestCase):
    def test_aggregate_only(self):
        c=summarize([["veredicto","pruebas_ejecutadas","explotable"],["fp","Scanner determinista","no"],["unexpected","private note",""],[],["requiere_mas_pruebas"]])
        self.assertEqual(c["total"],3)
        self.assertEqual(c["fp"],1)
        self.assertEqual(c["other_or_blank"],1)
        self.assertEqual(c["scanner_mentioned"],1)
        self.assertNotIn("private note",str(rows(c,"now")))
    def test_publish_keeps_qa(self):
        f=FakeSheets()
        c=summarize([["veredicto","pruebas_ejecutadas","explotable"],["fp"]])
        publish(f,rows(c,"first")); publish(f,rows(c,"second"))
        self.assertEqual(f.tabs["QA"]["data"],[["keep"]*5])
        f.tabs[TITLE]["data"][1][0]="unexpected"
        with self.assertRaises(ValueError):
            publish(f,rows(c,"third"))
    def test_schema_guard(self):
        with self.assertRaises(ValueError):
            summarize([["wrong"]])
