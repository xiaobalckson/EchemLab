import unittest
import tempfile
from pathlib import Path
from lab import Lab, parse, xy, fit, export_csv
from connect import sync, Folder

def sample(i=1):
    return f"""Jan. 01, 2025
Differential Pulse Voltammetry
Instrument Model: CHI660E
Ep = -0.2V
ip = -{i}e-6A
Potential/V, Current/A
-0.1, -2e-6
-0.2, -4e-6
-0.3, -3e-6
""".encode()

class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p=Path(tmp.name)
        self.a,self.b=Lab(self.p/'a'),Lab(self.p/'b')
        for lab in (self.a,self.b):
            self.addCleanup(lab.db.close)
        self.cloud=Folder(self.p/'cloud')
        self.txt=self.p/'测试 1mM.txt'
        self.txt.write_bytes(sample())
        self.a.ingest(self.txt,'测试')
    def test_pair(self):
        f=self.p/'测试 1mm.bin'
        f.write_bytes(b'binary')
        self.a.ingest(f,'测试')
        r,=self.a.records()
        self.assertEqual(self.a.read(r['bin']),b'binary')
        self.assertEqual(self.a.read(r['txt']),sample())
        self.assertFalse(self.a.ingest(f,'测试'))
        self.assertEqual(r['conc'],'')
        self.assertEqual(r['hint'],'1')
    def test_conflict(self):
        sync(self.a,self.cloud)
        sync(self.b,self.cloud)
        for lab,n in [(self.a,'A'),(self.b,'B')]:
            lab.save(dict(lab.records()[0],note=n))
            sync(lab,self.cloud)
        sync(self.a,self.cloud)
        self.assertEqual({r['note'] for r in self.a.records()},{'A','B'})
        self.a.save(dict(self.a.records()[0],note='AB'),[r['rev'] for r in self.a.records()])
        sync(self.a,self.cloud)
        sync(self.b,self.cloud)
        r,=self.b.records()
        self.assertEqual(r['note'],'AB')
        self.assertEqual(self.b.read(r['txt']),sample())
    def test_validation(self):
        with self.assertRaises(ValueError):
            parse(sample()+b'bad row')
        d=parse(sample())
        self.assertEqual(xy(d)[2][1][1],-4)
        self.assertEqual(d['ip'],[-1])
    def test_archive_integrity(self):
        sync(self.a,self.cloud)
        next(self.cloud.root.glob('f-*')).write_bytes(b'corrupt')
        with self.assertRaises(ValueError):
            sync(self.b,self.cloud)
        self.assertEqual(self.b.records(),[])
    def test_fit(self):
        items=[(dict(conc=str(i),name=str(i)),parse(sample(i))) for i in [1,2,3,3]]
        self.assertIn('R² = 1.000000',fit(items))
        with self.assertRaises(ValueError):
            fit(items[:2])
        out=self.p/'export.csv'
        export_csv(items,out)
        self.assertIn('µA',out.read_text(encoding='utf-8-sig'))
    def test_eis(self):
        d=parse(b"AC Impedance\nFreq/Hz, Z'/ohm, Z''/ohm\n1,2,-3\n2,3,-4")
        self.assertEqual(xy(d)[2],[(2,3),(3,4)])

if __name__=='__main__':
    unittest.main()
