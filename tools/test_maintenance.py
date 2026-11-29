import tempfile
import unittest
from pathlib import Path
from benchmark_regression import run
from storage_report import inspect

class MaintenanceTests(unittest.TestCase):
    def test_regression(self):
        report=run()
        self.assertEqual(report["development"]["cases"],20)
        self.assertEqual(report["regression"]["cases"],15)
        self.assertEqual(report["regression"]["correct"],15)
    def test_storage_no_changes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            a=root/"archive";a.mkdir()
            b=root/"releases";b.mkdir()
            data=b"x"*1024*1024
            (a/"a.tar").write_bytes(data)
            (b/"b.tar").write_bytes(data)
            (b/"link").symlink_to(a/"a.tar")
            result=inspect(root)
            self.assertEqual(result["duplicate_archive_groups"],1)
            self.assertEqual(result["duplicate_logical_bytes"],len(data))
            self.assertEqual((a/"a.tar").read_bytes(),data)
            self.assertEqual((b/"b.tar").read_bytes(),data)
