import os
import tkinter as tk
from tkinter import ttk, simpledialog, filedialog, messagebox
from pathlib import Path
from collections import Counter
import organize as org

ACC='#414fde'
INK='#192440'
MUTE='#667491'
BG='#f3f5fb'
WHITE='#ffffff'
FONT='Microsoft YaHei UI'
HERE=Path(__file__).parent

def label(parent,text,size=10,bg=WHITE,fg=INK,bold=False,**kw):
    return tk.Label(parent,text=text,font=(FONT,size,'bold' if bold else 'normal'),bg=bg,fg=fg,**kw)

def row(p,bg=WHITE,**kw):
    a=tk.Frame(p,bg=bg,height=kw.pop("height",0))
    a.pack(fill='x',**kw)
    return a

def btn(p,text,cmd,primary=False,right=False):
    import tkinter.font as font
    ft=font.Font(family=FONT,size=10)
    w=ft.measure(text)+24
    h=ft.metrics('linespace')+16
    b=tk.Canvas(p,width=w,height=h,bd=0,highlightthickness=0,bg=p.cget('bg'),cursor='hand2',takefocus=1)
    idle=ACC if primary else '#edf0fa'
    hover='#2c39be' if primary else '#dce3ff'
    b.create_polygon(0,9,0,0,9,0,w-9,0,w,0,w,9,w,h-9,w,h,w-9,h,9,h,0,h,0,h-9,
                     smooth=True,fill=idle,tags='surface')
    b.create_text(w/2,h/2,text=text,font=ft,fill=WHITE if primary else '#354469')
    b.ft=ft
    b.bind('<Enter>',lambda e:b.itemconfigure('surface',fill=hover))
    b.bind('<Leave>',lambda e:b.itemconfigure('surface',fill=idle))
    b.bind('<ButtonRelease-1>',lambda e:cmd() if 0<=e.x<w and 0<=e.y<h else None)
    b.bind('<Return>',lambda e:cmd())
    b.bind('<FocusIn>',lambda e:b.itemconfigure('surface',outline=ACC))
    b.bind('<FocusOut>',lambda e:b.itemconfigure('surface',outline=''))
    b.pack(side='right' if right else 'left',padx=3)
    return b

def folder_icon(color):
    im=tk.PhotoImage(width=20,height=18)
    im.put(color,to=(1,3,9,7))
    im.put(color,to=(1,5,19,16))
    im.put('#ffffff',to=(2,7,18,8))
    return im

class Explorer:
    def layout(self):
        self.title('EchemLab    ·    实验数据管理')
        self.iconbitmap(str(HERE/'EchemLab.ico'))
        self.logo=tk.PhotoImage(file=HERE/'logo48.png')
        self.location='all'
        self.sortkey='date'
        self.reverse=True
        self.clipped=[]
        self.trail=[]
        self.drag=None
        self.icons=[folder_icon(hexcode) for hexcode in ('#8d9bf0','#f3b64e','#52b5ab')]
        style=ttk.Style(self)
        style.theme_use('clam')
        style.configure('.',font=(FONT,10))
        style.configure('Treeview',rowheight=34,fieldbackground=WHITE,background=WHITE,
                        foreground=INK,borderwidth=0,relief='flat')
        style.configure('Nav.Treeview',rowheight=35,indent=16,background='#f7f8fd',fieldbackground='#f7f8fd')
        style.configure('Treeview.Heading',background='#f7f9fe',foreground=MUTE,relief='flat',padding=(8,7))
        style.map('Treeview',background=[('selected','#e5eaff')],foreground=[('selected','#2939c6')])
        style.map('Treeview.Heading',background=[('active','#ebeffc')])
        style.configure('TNotebook',borderwidth=0,background=WHITE)
        style.configure('TNotebook.Tab',padding=(12,7),background=WHITE,foreground=MUTE,borderwidth=0)
        style.map('TNotebook.Tab',background=[('selected','#e9edff')],foreground=[('selected',ACC)])
        style.configure('TEntry',padding=5,bordercolor='#dce2f1',lightcolor=WHITE,darkcolor=WHITE)
        style.configure('Vertical.TScrollbar',width=10,arrowsize=10,background='#dbe1f2',troughcolor=WHITE,borderwidth=0)
        top=row(self)
        label(top,'',image=self.logo).pack(side='left',padx=(17,7),pady=8)
        tk.Label(top,text='EchemLab',font=('Segoe UI',18,'bold'),bg=WHITE,fg=INK).pack(side='left')
        label(top,'   /   实验数据库',11,WHITE,MUTE).pack(side='left')
        self.status=label(top,'',9,WHITE,'#098273')
        self.status.pack(side='right',padx=20)
        btn(top,'同步设置',self.settings,right=True)
        btn(top,'立即同步',self.sync,right=True)
        row(self,'#e2e6f1',height=1)
        footer=row(self,BG,side='bottom',padx=17,pady=4)
        label(footer,'v0.2    ·    本地优先',9,BG,MUTE).pack(side='right')
        label(footer,'',9,BG,MUTE,textvariable=self.statebar,anchor='w').pack(fill='x')
        side=tk.Frame(self,bg='#f7f8fd',width=220)
        side.pack(side='left',fill='y')
        side.pack_propagate(False)
        for title,action in [('  ⚙   导入项目与批次',self.import_settings),('  ↗   打开数据目录',lambda:os.startfile(self.lab.root)),
            ('  ↓   导出文件夹结构',self.export_structure),('  ◷   创建独立备份',self.backup)]:
            tk.Button(side,text=title,command=action,anchor='w',bg='#f7f8fd',fg='#495778',activebackground='#e7edff',
                      font=(FONT,10),bd=0,padx=14,pady=7,cursor='hand2').pack(fill='x',side='bottom')
        row(side,'#e5eaf4',height=1,side='bottom',padx=16,pady=10)
        line=row(side,'#f7f8fd',padx=12,pady=12)
        label(line,'  资料库',10,'#f7f8fd',MUTE,True).pack(side='left')
        btn(line,'＋ 新建',self.new_folder,right=True)
        self.nav=ttk.Treeview(side,show='tree',style='Nav.Treeview',selectmode='browse')
        self.nav.column('#0',width=175,minwidth=100)
        navscroll=ttk.Scrollbar(side,command=self.nav.yview)
        navscroll.pack(side='right',fill='y')
        self.nav.config(yscrollcommand=navscroll.set)
        self.nav.pack(fill='both',expand=True,padx=(6,0))
        self.nav.bind('<<TreeviewSelect>>',self.nav_select)
        self.nav.bind('<Button-3>',self.nav_menu)
        self.nav.bind('<F2>',lambda e:self.rename_folder())
        self.nav.bind('<Control-v>',lambda e:self.move_here())
        self.nav.bind('<Delete>',lambda e:self.remove_folder())
        main=tk.Frame(self,bg=BG)
        main.pack(fill='both',expand=True,padx=16)
        line=row(main,BG,pady=11)
        btn(line,'←',self.back)
        btn(line,'↑',self.up)
        self.pathlabel=label(line,'全部实验',13,BG,INK,True,anchor='w')
        btn(line,'＋ 导入数据',self.import_files,True,right=True)
        btn(line,'目录监控',self.watch,right=True)
        self.pathlabel.pack(side='left',fill='x',expand=True,padx=9)
        pane=tk.PanedWindow(main,orient='vertical',bg=BG,sashwidth=10,bd=0,showhandle=False,
                            sashrelief='flat',opaqueresize=True)
        pane.pack(fill='both',expand=True)
        upper=tk.Frame(pane,bg=WHITE)
        pane.add(upper,minsize=125,height=min(240,int(self.winfo_screenheight()*.20)),stretch='never')
        bar=row(upper,padx=11,pady=9)
        self.count=label(bar,'',10,WHITE,MUTE,True)
        self.count.pack(side='left',padx=(3,12))
        btn(bar,'新建文件夹',self.new_folder)
        btn(bar,'移动到…',self.pick_folder)
        btn(bar,'取出原件',self.raw)
        entry=ttk.Entry(bar,textvariable=self.search,width=21)
        entry.pack(side='right',padx=6)
        label(bar,'搜索',9,WHITE,MUTE).pack(side='right')
        self.bind('<Control-f>',lambda e:entry.focus_set())
        self.search.trace_add('write',lambda *_:self.refresh())
        cols=['name','method','date','project','batch','files']
        self.tree=ttk.Treeview(upper,show='headings',columns=cols,selectmode='extended')
        self.titles=dict(zip(cols,['实验名称','方法','实验日期','项目','批次 / 电极','原件']))
        for k,w in zip(cols,[260,76,128,120,110,96]):
            self.tree.heading(k,text=self.titles[k],anchor='w',command=lambda k=k:self.sort(k))
            self.tree.column(k,width=w,minwidth=60,stretch=True,anchor='w')
        scroll=ttk.Scrollbar(upper,command=self.tree.yview)
        scroll.pack(side='right',fill='y')
        self.tree.config(yscrollcommand=scroll.set)
        self.tree.pack(fill='both',expand=True,padx=(10,0))
        self.tree.tag_configure('alt',background='#fafbff')
        self.tree.bind('<<TreeviewSelect>>',self.show)
        self.tree.bind('<Button-3>',self.item_menu)
        self.tree.bind('<Control-a>',self.select_all)
        self.tree.bind('<Control-x>',self.cut)
        self.tree.bind('<ButtonPress-1>',self.drag_start,add=True)
        self.tree.bind('<B1-Motion>',self.drag_motion)
        self.tree.bind('<ButtonRelease-1>',self.drop)
        self.bind('<Control-Shift-N>',lambda e:self.new_folder())
        self.bind('<Alt-Up>',lambda e:self.up())
        self.bind('<Alt-Left>',lambda e:self.back())
        card=tk.Frame(pane,bg=WHITE)
        pane.add(card,minsize=280,stretch='always')
        head=row(card,padx=12,pady=(10,2))
        for title,fn in [('发送至 Origin',self.origin),('GPT 分析',self.ai),('实验报告',self.report),
                         ('导出 CSV',self.csv),('标准曲线',self.fit)]:
            btn(head,title,fn,title=='发送至 Origin',True)
        self.name=label(head,'',12,WHITE,INK,True,anchor='w')
        self.name.pack(fill='x',expand=True)
        self.meta=label(card,'',9,WHITE,MUTE,anchor='w')
        self.meta.pack(fill='x',padx=14,pady=(1,9))
        self.nb=ttk.Notebook(card)
        self.nb.pack(fill='both',expand=True,padx=12,pady=(0,8))
        tabs=[]
        for title in ('曲线预览','实验记录','工作站参数','采样数据','分析结果','历史版本'):
            tab=tk.Frame(self.nb,bg=WHITE)
            self.nb.add(tab,text=title)
            tabs.append(tab)
        self.stats=label(tabs[0],'',9,'#f6f8ff','#454f79',justify='left',anchor='w',padx=12,pady=5)
        self.stats.pack(fill='x',pady=(7,0))
        self.canvas=tk.Canvas(tabs[0],bg=WHITE,highlightthickness=0,height=100)
        self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Configure>',self.draw)
        self.canvas.bind('<Motion>',self.hover)
        return tabs

    def import_settings(self):
        p=simpledialog.askstring('导入设置','项目名称',initialvalue=self.project.get(),parent=self)
        if not p or not p.strip():
            return
        b=simpledialog.askstring('导入设置','批次或电极编号（可空）',initialvalue=self.batch.get(),parent=self)
        if b is not None:
            self.project.set(p.strip())
            self.batch.set(b.strip())
            self.lab.set('project',p.strip())
            self.lab.set('batch',b.strip())
            self.refresh()

    def navigation(self,records):
        t=self.nav
        expanded={i for i in getattr(self,'labels',{}) if t.exists(i) and t.item(i,'open')}
        t.delete(*t.get_children())
        self.labels={}
        self.fs=org.folders(self.lab)
        self.parents={}
        def add(i,title,above='',icon=0):
            t.insert(above,'end',iid=i,text='  '+title,image=self.icons[icon],open=i in expanded or i=='manual')
            self.labels[i]=title
            self.parents[i]=above
        add('all','全部实验')
        add('inbox','未分类',icon=2)
        add('time','按时间整理')
        for d in sorted({org.day(r) for r in records},reverse=True):
            parent='time'
            for key,title in [(d[:4],d[:4]+' 年'),(d[:7],d[5:7]+' 月'),(d,d[-2:]+' 日')]:
                if not t.exists(key):
                    add(key,title,parent)
                parent=key
        add('manual','我的文件夹',icon=1)
        for i in sorted(self.fs,key=lambda k:([self.fs[f]['name'].casefold() for f in org.chain(self.fs,k)],k)):
            for f in org.chain(self.fs,i):
                if not t.exists(f):
                    v=self.fs[f]
                    parent=v['above'] if t.exists(v['above']) and v['above'] else 'manual'
                    add(f,v['name']+(' ⇄' if len(v['heads'])>1 else ''),parent,1)
        if not t.exists(self.location):
            self.location='all'
        t.selection_set(self.location)
        t.see(self.location)
        self.pathlabel.config(text=self.breadcrumb(self.location))

    def breadcrumb(self,i):
        parts=[]
        while i:
            parts.append(self.labels[i])
            i=self.parents[i]
        return '  /  '.join(parts[::-1])

    def nav_select(self,e):
        ids=self.nav.selection()
        if ids and ids[0]!=self.location:
            self.go(ids[0])

    def go(self,i,remember=True):
        if self.dirty():
            self.nav.selection_set(self.location)
            self.statebar.set('请先按 Ctrl+S 保存记录')
            return
        if remember:
            self.trail.append(self.location)
        self.location=i
        if self.search.get():
            self.search.set('')
        else:
            self.refresh()
        if self.nav.exists(i):
            self.nav.item(i,open=True)

    def up(self):
        self.go(self.parents.get(self.location) or 'all')

    def back(self):
        if self.trail:
            self.go(self.trail.pop(),False)

    def new_folder(self):
        if self.dirty():
            raise ValueError('请先保存当前记录')
        parent=self.location if self.location in self.fs else ''
        name=simpledialog.askstring('新建文件夹','位置  '+self.breadcrumb(parent or 'manual'),parent=self)
        if name is not None:
            self.go(org.edit(self.lab,name,parent))

    def remove_folder(self):
        i=self.location
        if i not in self.fs:
            return
        if self.nav.get_children(i) or any(r.get('group')==i for r in self.lab.records()):
            raise ValueError('仅支持移除空文件夹，请先移出实验及子文件夹')
        if messagebox.askyesno('移除空文件夹',self.breadcrumb(i)):
            f=self.fs[i]
            self.lab.save(dict(kind='folder',id=i,name=f['name'],above=f['above'],removed=True),f['heads'])
            self.up()

    def rename_folder(self):
        if self.location not in self.fs:
            raise ValueError('时间目录为自动生成，请在“我的文件夹”中改名')
        f=self.fs[self.location]
        name=simpledialog.askstring('重命名','新名称',initialvalue=f['name'],parent=self)
        if name is not None:
            org.edit(self.lab,name,f['above'],self.location)
            self.refresh()

    def nav_menu(self,e):
        i=self.nav.identify_row(e.y)
        if not i or self.dirty():
            return
        self.go(i)
        m=tk.Menu(self,tearoff=False)
        m.add_command(label='新建文件夹    Ctrl+Shift+N',command=self.new_folder)
        if i in self.fs:
            m.add_command(label='重命名    F2',command=self.rename_folder)
            m.add_command(label='移动此文件夹…',command=lambda:self.pick_folder(True))
            m.add_command(label='移除空文件夹',command=self.remove_folder)
        if self.clipped and (i in self.fs or i in ('manual','inbox')):
            m.add_command(label='粘贴实验    Ctrl+V',command=self.move_here)
        m.tk_popup(e.x_root,e.y_root)

    def item_menu(self,e):
        i=self.tree.identify_row(e.y)
        if i and i not in self.tree.selection():
            self.tree.selection_set(i)
        m=tk.Menu(self,tearoff=False)
        if i:
            m.add_command(label='移动到…',command=self.pick_folder)
            m.add_command(label='剪切    Ctrl+X',command=self.cut)
            m.add_command(label='移回未分类',command=lambda:self.relocate(self.tree.selection(),''))
            m.add_separator()
            m.add_command(label='发送至 Origin',command=self.origin)
            m.add_command(label='导出 CSV',command=self.csv)
        m.add_command(label='新建文件夹',command=self.new_folder)
        m.tk_popup(e.x_root,e.y_root)

    def select_all(self,e):
        self.tree.selection_set(self.tree.get_children())
        return 'break'

    def cut(self,e=None):
        self.clipped=self.tree.selection()
        self.statebar.set(f'已剪切 {len(self.clipped)} 项，在目标目录按 Ctrl+V')
        return 'break'

    def move_here(self):
        if self.location in self.fs or self.location in ('manual','inbox'):
            self.relocate(self.clipped,self.location if self.location in self.fs else '')
            self.clipped=[]

    def pick_folder(self,folder=False):
        ids=self.tree.selection()
        if not folder and not ids:
            raise ValueError('请先选择实验')
        src=self.location
        dialog=tk.Toplevel(self)
        dialog.title('移动到')
        dialog.geometry('440x420')
        dialog.transient(self)
        dialog.grab_set()
        tree=ttk.Treeview(dialog,show='tree',selectmode='browse')
        tree.pack(fill='both',expand=True,padx=12,pady=12)
        tree.insert('','end',iid='root',text='我的文件夹' if folder else '未分类',open=True)
        for i in self.labels:
            if i in self.fs and not (folder and src in org.chain(self.fs,i)):
                parent=self.parents[i]
                tree.insert(parent if tree.exists(parent) else 'root','end',iid=i,text=self.labels[i],
                            image=self.icons[1],open=True)
        def apply():
            if not tree.selection():
                return
            target=tree.selection()[0]
            target='' if target=='root' else target
            if folder:
                org.edit(self.lab,self.fs[src]['name'],target,src)
                self.refresh()
            else:
                self.relocate(ids,target)
            dialog.destroy()
        btn(row(dialog,padx=12,pady=8),'确认移动',apply,True)

    def relocate(self,ids,dest):
        if self.dirty():
            raise ValueError('请先保存备注')
        if not ids or not all(h in self.byid for h in ids):
            raise ValueError('记录已更新，请重新选择')
        org.move(self.lab,[self.byid[h] for h in ids],dest)
        self.go(dest or 'inbox')
        self.statebar.set(f'已移动 {len(ids)} 项 · 原始文件保持不变')

    def drag_start(self,e):
        i=self.tree.identify_row(e.y)
        self.drag=None
        if i and not e.state & 5:
            self.drag=self.tree.selection() if i in self.tree.selection() else (i,)
            if len(self.drag)>1:
                return 'break'

    def drag_motion(self,e):
        if self.drag:
            self.tree.config(cursor='hand2')
            return 'break'

    def drop(self,e):
        self.tree.config(cursor='')
        ids,self.drag=self.drag,None
        if ids and self.winfo_containing(e.x_root,e.y_root)==self.nav:
            target=self.nav.identify_row(e.y_root-self.nav.winfo_rooty())
            if target in self.fs or target in ('manual','inbox'):
                self.relocate(ids,target if target in self.fs else '')
            else:
                self.statebar.set('请拖到“我的文件夹”下的目录，时间目录由系统管理')

    def export_structure(self):
        answer=messagebox.askyesnocancel('导出全部原件','是：按年 / 月 / 日导出\n否：按我的文件夹导出\n不改动原件，另建副本。')
        if answer is not None and (path:=filedialog.askdirectory()):
            dest=org.export_tree(self.lab,self.lab.records(),path,not answer)
            os.startfile(dest)

    def sort(self,k):
        self.reverse=not self.reverse if self.sortkey==k else False
        self.sortkey=k
        self.refresh()

    def visible(self,r):
        key=self.location
        group=r.get('group','')
        if key=='inbox':
            return group not in self.fs
        if key=='manual':
            return group in self.fs
        if key in self.fs:
            return group==key
        return key in ('all','time') or org.day(r).startswith(key)

    def populate(self,recs):
        self.navigation(recs)
        self.byid={r['rev']:r for r in recs}
        counts=Counter(r['id'] for r in recs)
        for k,title in self.titles.items():
            self.tree.heading(k,text=title+('  ↓' if self.reverse else '  ↑') if k==self.sortkey else title)
        rows=[]
        for h,r in self.byid.items():
            if not self.visible(r):
                continue
            if self.search.get().casefold() not in ' '.join(str(r[k]) for k in ('name','method','project','note','batch')).casefold():
                continue
            filetypes=' + '.join(e.upper() for e in ['txt','bin'] if e in r)
            values=(('⇄ ' if counts[r['id']]>1 else '')+r['name'],r['method'],org.day(r),
                    r['project'],r['batch'] or '—',filetypes)
            rows.append((h,values))
        idx=list(self.titles).index(self.sortkey)
        rows.sort(key=lambda v:v[1][idx].casefold(),reverse=self.reverse)
        for n,(h,values) in enumerate(rows):
            self.tree.insert('','end',iid=h,values=values,tags=('alt',) if n%2 else ())
        self.count.config(text=f'{len(rows)} 项')


