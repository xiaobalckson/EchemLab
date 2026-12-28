"""Windows Shell file drops. No Tcl calls from the native window procedure."""
import ctypes as ct
from ctypes import wintypes as wt
import os
from pathlib import Path
import queue

WM_DROPFILES=0x0233

def collect(paths, excluded=()):
    """Return regular local CHI files once, without traversing directory links."""
    found={}
    skipped=0
    failures=[]
    blocked=[Path(p).resolve() for p in excluded]
    stack=list(reversed(paths))
    visited=set()
    while stack:
        p=Path(stack.pop())
        try:
            if (str(p).startswith('\\\\') or p.is_symlink() or
                    getattr(p,'is_junction',lambda:False)() or p.name in ('.git','.venv','.echem-runtime')):
                skipped+=1
                continue
            p=p.resolve(strict=True)
            if p in visited or any(p.is_relative_to(root) for root in blocked):
                skipped+=1
                continue
            visited.add(p)
            if p.is_dir():
                if p==Path(p.anchor):
                    failures.append('请拖入实验目录，不能直接导入整个磁盘')
                    continue
                stack.extend(sorted(p.iterdir(),reverse=True))
            elif p.is_file() and p.suffix.lower() in ('.txt','.bin'):
                found[p]=None
            else:
                skipped+=1
        except (OSError,RuntimeError,ValueError) as err:
            failures.append(f'{p.name} · {err}')
    return list(found),skipped,failures

class WindowDrop:
    def __init__(self,root,handle):
        self.root=root
        self.handle=handle
        self.pending=queue.SimpleQueue()
        self.timer=None
        self.hwnd=None
        if os.name!='nt':
            return
        self.user=ct.WinDLL('user32',use_last_error=True)
        self.shell=ct.WinDLL('shell32',use_last_error=True)
        self.com=ct.WinDLL('comctl32',use_last_error=True)
        ptr=ct.c_size_t
        args=(wt.HWND,wt.UINT,wt.WPARAM,wt.LPARAM)
        cb=ct.WINFUNCTYPE(ct.c_ssize_t,*args,ptr,ptr)
        self.callback=cb(self.dispatch)
        self.com.SetWindowSubclass.argtypes=(wt.HWND,cb,ptr,ptr)
        self.com.SetWindowSubclass.restype=wt.BOOL
        self.com.RemoveWindowSubclass.argtypes=(wt.HWND,cb,ptr)
        self.com.DefSubclassProc.argtypes=args
        self.com.DefSubclassProc.restype=ct.c_ssize_t
        self.user.GetAncestor.argtypes=(wt.HWND,wt.UINT)
        self.user.GetAncestor.restype=wt.HWND
        self.user.ClientToScreen.argtypes=(wt.HWND,ct.POINTER(wt.POINT))
        self.shell.DragAcceptFiles.argtypes=(wt.HWND,wt.BOOL)
        self.shell.DragAcceptFiles.restype=None
        self.shell.DragQueryFileW.argtypes=(wt.HANDLE,wt.UINT,wt.LPWSTR,wt.UINT)
        self.shell.DragQueryFileW.restype=wt.UINT
        self.shell.DragQueryPoint.argtypes=(wt.HANDLE,ct.POINTER(wt.POINT))
        self.shell.DragFinish.argtypes=(wt.HANDLE,)
        self.shell.DragFinish.restype=None
        root.update_idletasks()
        hwnd=self.user.GetAncestor(root.winfo_id(),2)
        if not hwnd or not self.com.SetWindowSubclass(hwnd,self.callback,1,0):
            raise OSError('窗口未能启用系统拖放')
        self.hwnd=hwnd
        self.shell.DragAcceptFiles(hwnd,True)
        self.timer=root.after(120,self.poll)

    def dispatch(self,hwnd,msg,wparam,lparam,ident,ref):
        if msg!=WM_DROPFILES:
            return self.com.DefSubclassProc(hwnd,msg,wparam,lparam)
        try:
            query=self.shell.DragQueryFileW
            paths=[]
            for i in range(query(wparam,0xffffffff,None,0)):
                buf=ct.create_unicode_buffer(query(wparam,i,None,0)+1)
                if query(wparam,i,buf,len(buf)):
                    paths.append(buf.value)
            pt=wt.POINT()
            if self.shell.DragQueryPoint(wparam,ct.byref(pt)):
                self.user.ClientToScreen(hwnd,ct.byref(pt))
            self.pending.put((paths,pt.x,pt.y))
        finally:
            self.shell.DragFinish(wparam)
        return 0

    def poll(self):
        self.timer=None
        try:
            if not self.pending.empty() and not self.root.grab_current():
                self.handle(*self.pending.get())
        finally:
            if self.hwnd:
                self.timer=self.root.after(120,self.poll)

    def close(self):
        if self.hwnd:
            self.shell.DragAcceptFiles(self.hwnd,False)
            self.com.RemoveWindowSubclass(self.hwnd,self.callback,1)
            self.hwnd=None
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer=None

