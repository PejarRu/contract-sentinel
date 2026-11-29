import json
from pathlib import Path
import shutil
import tempfile
import unittest
from knowledge_check import ROOT,validate

class KnowledgeTests(unittest.TestCase):
    def test_real_catalog(self):
        self.assertEqual(validate()["entries"],8)
    def test_reject_modified_history_and_bad_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for name in ("knowledge_v1.json","knowledge_v2.json","data_quality_v1.json","data_quality_regression_v2.json"):
                shutil.copyfile(ROOT/name,p/name)
            path=p/"knowledge_v2.json"; original=json.loads(path.read_text())
            edited=json.loads(path.read_text());edited["entries"][0]["statement"]="Changed history"
            path.write_text(json.dumps(edited))
            with self.assertRaises(ValueError):validate(p)
            original["entries"][-1]["evidence"]="synthetic q01-q99"
            path.write_text(json.dumps(original))
            with self.assertRaises(ValueError):validate(p)
