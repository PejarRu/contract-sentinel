import csv,hashlib,json,sqlite3,tempfile,unittest
from pathlib import Path
from contextlib import closing
from sheet_index import counts,rows

class IndexTests(unittest.TestCase):
    def test_dedup_and_archive_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);manifest=[]
            for src,items in [('Oracle',[('a','1'),('b','1')]),('Hetzner',[('a','1'),('a','2')])]:
                f=p/(src+'.csv')
                with f.open('w',newline='') as out:
                    w=csv.writer(out);w.writerow(['address','name','symbol','chain_id','discovered_at'])
                    for a,c in items:w.writerow([a,'','',c,'2026-11-28'])
                manifest.append({'file':f.name,'title':src+' date','rows':len(items)+1,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()})
            (p/'manifest.json').write_text(json.dumps(manifest))
            db=p/'live.sqlite'
            with closing(sqlite3.connect(db)) as c, c:
                c.execute('create table candidates(address,chainId)')
                c.executemany('insert into candidates values (?,?)',[('a',1),('b',1),('c',1)])
            result=counts(p,db)
            self.assertEqual(result['combined_unique'],4)
            self.assertEqual(result['overlap'],1)
            self.assertEqual(result['hetzner_only'],1)
            self.assertEqual(len(rows(result,'now')),16)
            (p/'Oracle.csv').write_text('corrupt')
            with self.assertRaises(ValueError):counts(p,db)

    def test_refresh_does_not_restyle_existing_sheets(self):
        from sheet_index import publish,TITLE
        from test_sync_inventory import FakeSheets
        fake=FakeSheets()
        data=rows({k:0 for k in ('oracle_archive','hetzner_archive','overlap','historic_unique','oracle_current','combined_unique','hetzner_only')},'before')
        fake.tabs[TITLE]={'sheetId':1,'gridProperties':{'rowCount':len(data),'columnCount':5},'data':data}
        updated=[r[:] for r in data]
        updated[1][2]='4'
        publish(fake,updated)
        self.assertEqual(fake.tabs[TITLE]['data'],updated)
        self.assertEqual(fake.tabs['QA']['data'],[['keep']*5])
