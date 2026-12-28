import ctypes as ct
from ctypes import wintypes as wt
import os
from pathlib import Path
import struct
import tempfile
import time
import unittest
from unittest.mock import patch

import app
import connect
import filedrop
import organize
from lab import Lab
from test_lab import sample

def simulate_drop(hwnd,paths):
    """Send a real HDROP packet to our own test window, exactly once."""
    packet=struct.pack('<IiiII',20,30,30,0,1)+('\0'.join(map(str,paths))+'\0\0').encode('utf-16-le')
    kernel=ct.windll.kernel32
    kernel.GlobalAlloc.restype=wt.HANDLE
    kernel.GlobalLock.argtypes=(wt.HANDLE,)
    kernel.GlobalLock.restype=ct.c_void_p
    kernel.GlobalUnlock.argtypes=(wt.HANDLE,)
    mem=kernel.GlobalAlloc(2,len(packet))
    ct.memmove(kernel.GlobalLock(mem),packet,len(packet))
    kernel.GlobalUnlock(mem)
    send=ct.windll.user32.SendMessageW
    send.argtypes=(wt.HWND,wt.UINT,wt.WPARAM,wt.LPARAM)
    send(hwnd,filedrop.WM_DROPFILES,mem,0)

class DropTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.source=self.base/'导入 1'/'批次'
        self.source.mkdir(parents=True)
        self.txt=self.source/'草铵膦 1mM.TXT'
        self.txt.write_bytes(sample())
        self.bin=self.txt.with_suffix('.bin')
        self.bin.write_bytes(b'original binary')
        (self.source/'other.pdf').write_bytes(b'ignore')

    def test_filter(self):
        paths,skipped,errors=filedrop.collect([self.source.parent,self.txt,self.base/'missing'])
        self.assertEqual(set(paths),{self.bin,self.txt})
        self.assertEqual(skipped,2)
        self.assertEqual(len(errors),1)
        self.assertFalse(filedrop.collect([self.base],[self.source.parent])[0])

    @unittest.skipUnless(os.name=='nt','requires Windows')
    def test_native_and_sync(self):
        with patch.object(app,'HOME',self.base/'A'):
            a=app.App()
            self.addCleanup(a.exit)
            a.update()
            self.assertTrue(a.dropper and a.dropper.hwnd)
            folder=organize.edit(a.lab,'电极一')
            a.go(folder)
            a.update()
            a.lab.set('auto','1')
            a.nextsync=time.time()+900
            simulate_drop(a.dropper.hwnd,[self.bin,self.txt])
            a.after_cancel(a.dropper.timer)
            a.dropper.poll()
            a.update()
            self.assertLessEqual(a.nextsync,time.time()+15)
            r,=a.lab.records()
            self.assertEqual(r['group'],folder)
            self.assertEqual(a.lab.read(r['bin']),self.bin.read_bytes())
            self.assertEqual(a.lab.read(r['txt']),self.txt.read_bytes())
            self.assertEqual(len(a.dots),3)
            with patch.object(app.msg,'askokcancel',return_value=True):
                a.external_drop([self.source.parent],0,0)
            self.assertEqual(len(a.lab.records()),1)
            b=Lab(self.base/'B')
            self.addCleanup(b.db.close)
            remote=connect.Folder(self.base/'cloud')
            connect.sync(a.lab,remote)
            connect.sync(b,remote)
            self.assertEqual(a.lab.records(),b.records())
            self.assertEqual(b.read(r['txt']),sample())
            self.assertEqual(b.read(r['bin']),self.bin.read_bytes())
            b.save(dict(b.records()[0],note='复核'))
            connect.sync(b,remote)
            connect.sync(a.lab,remote)
            self.assertEqual(a.lab.records()[0]['note'],'复核')
            self.assertIn('上传 0 个版本，下载 0 个版本',connect.sync(a.lab,remote))
            with patch.object(app.msg,'askokcancel',return_value=False):
                (self.source/'取消.txt').write_bytes(sample(2))
                a.external_drop([self.source],0,0)
            self.assertEqual(len(a.lab.records()),1)
