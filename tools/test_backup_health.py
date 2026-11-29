import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from backup_health import ARCHIVES,verify,transition,store

class BackupTests(unittest.TestCase):
    def test_integrity_and_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for folder,files in ARCHIVES.items():
                base=p/folder;base.mkdir()
                lines=[]
                for name in files:
                    path=base/name
                    if name=="oracle.sqlite":
                        with closing(sqlite3.connect(path)) as db,db:
                            db.execute("create table sample(x)")
                    else:
                        path.write_bytes(b"synthetic backup")
                    lines.append(hashlib.sha256(path.read_bytes()).hexdigest()+"  "+name)
                (base/"SHA256SUMS").write_text("\n".join(lines)+"\n")
            baseline=verify(p)
            self.assertTrue(all(v=="ok" for v in baseline.values()))
            (p/"hetzner-20261128/repository.bundle").write_bytes(b"corrupted")
            fail=verify(p)
            self.assertEqual(fail["hetzner-20261128/repository.bundle"],"checksum_mismatch")
            self.assertEqual(transition(None,baseline),"baseline")
            self.assertEqual(transition(baseline,fail),"changed_failure")
            self.assertEqual(transition(fail,fail),"unchanged")
            self.assertEqual(transition(fail,baseline),"recovery")
            (p/"hetzner-20261128/SHA256SUMS").write_text("0"*64+"  ../bad\n")
            self.assertEqual(verify(p)["hetzner-20261128"],"manifest_error")
    def test_atomic_state(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"state.json"
            store(p,{"healthy":True})
            store(p,{"healthy":False})
            self.assertEqual(p.read_text(),'{\n  "healthy": false\n}\n')
