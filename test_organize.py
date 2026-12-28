import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import organize as org
from lab import Lab
from connect import Folder,sync
from test_lab import sample

class FolderTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base=Path(t.name)
        self.src=self.base/'测试.txt'
        self.src.write_bytes(sample())
        self.lab=Lab(self.base/'db')
        self.addCleanup(self.lab.db.close)
        self.lab.ingest(self.src,'A')
        self.parent=org.edit(self.lab,'课题 A')
        self.sub=org.edit(self.lab,'实验一',self.parent)

    def test_dates(self):
        self.assertEqual(org.day(dict(date='Dec. 23, 2026   22:11:33')),'2026-12-23')
        self.assertEqual(org.day(dict(date='2024年2月29日')),'2024-02-29')
        self.assertEqual(org.day(dict(date='2026/02/31',import_day='2026-03-02')),'2026-03-02')

    def test_names(self):
        for name in ['../A','  ','con','a:','课题 a']:
            with self.assertRaises(ValueError):
                org.edit(self.lab,name)
        with self.assertRaises(ValueError):
            org.edit(self.lab,'invalid',self.sub,self.parent)

    def test_export(self):
        org.move(self.lab,self.lab.records(),self.sub)
        org.edit(self.lab,'新课题','',self.parent)
        for manual,path in [(True,'新课题/实验一/测试.txt'),(False,'2025/01/01/测试.txt')]:
            dest=org.export_tree(self.lab,self.lab.records(),self.base,manual)
            self.assertEqual((dest/path).read_bytes(),sample())
        self.assertEqual(self.src.read_bytes(),sample())
        self.assertEqual(len(list(self.lab.files.iterdir())),1)

    def test_sync(self):
        mirror=Folder(self.base/'remote')
        other=Lab(self.base/'second')
        self.addCleanup(other.db.close)
        org.move(self.lab,self.lab.records(),self.sub)
        sync(self.lab,mirror)
        sync(other,mirror)
        self.assertEqual(other.records()[0]['group'],self.sub)
        self.assertEqual(org.chain(org.folders(other),self.sub),[self.parent,self.sub])
        org.edit(other,'第二台','',self.parent)
        sync(other,mirror)
        sync(self.lab,mirror)
        self.assertEqual(org.folders(self.lab)[self.parent]['name'],'第二台')

    def test_window(self):
        import app
        with patch.object(app,'HOME',self.lab.root):
            win=app.App()
            self.addCleanup(win.exit)
            win.update()
            self.assertTrue(win.nav.exists('2025-01-01'))
            self.assertEqual(len(win.dots),3)
            win.relocate(win.tree.selection(),self.sub)
            win.update()
            self.assertEqual(win.active['group'],self.sub)
            win.go('2025-01')
            win.update()
            self.assertEqual(len(win.tree.get_children()),1)
            win.go('inbox')
            win.update()
            self.assertIsNone(win.active)
            win.go(self.sub)
            win.update()
            self.assertEqual(len(win.tree.get_children()),1)
            win.search.set('不存在')
            win.update()
            self.assertFalse(win.tree.selection())

