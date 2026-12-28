import os
import time
import threading
import queue
import tkinter as tk
from tkinter import ttk, filedialog as fd, messagebox as msg
from pathlib import Path
from datetime import datetime
from collections import Counter
from lab import Lab, xy, summary, fit, export_csv
import connect

HOME=Path(os.getenv('ECHEMLAB_HOME',Path(__file__).resolve().parent.parent/'EchemLabData'))
NAVY='#152e43'
GREEN='#007d76'
BG='#f1f5f8'
INK='#19364b'
GRAY='#60788c'
WHITE='#ffffff'
FONT='Microsoft YaHei UI'

def label(parent,text,size=10,bg=WHITE,fg=INK,bold=False,**kw):
    return tk.Label(parent,text=text,font=(FONT,size,'bold' if bold else 'normal'),bg=bg,fg=fg,**kw)

def btn(p,text,cmd,primary=False):
    b=tk.Button(p,text=text,command=cmd,font=(FONT,10),relief='flat',cursor='hand2',
        padx=12,pady=6,bd=0,bg=GREEN if primary else '#e6eff3',fg=WHITE if primary else NAVY,
        activebackground='#b9ded9')
    b.pack(side='left',padx=(0,6))
    return b

def row(p,bg=WHITE,**kw):
    a=tk.Frame(p,bg=bg)
    a.pack(fill='x',**kw)
    return a

def textview(p):
    a=tk.Text(p,relief='flat',wrap='word',font=(FONT,10),padx=14,pady=10,fg=INK,undo=True,height=5)
    a.pack(fill='both',expand=True)
    return a

def replace(w,s):
    w.configure(state='normal')
    w.delete('1.0','end')
    w.insert('1.0',s)
    w.configure(state='disabled')

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('EchemLab   /   电化学实验室')
        self.geometry('1270x810')
        self.minsize(1060,690)
        self.configure(bg=BG)
        self.lab=Lab(HOME)
        self.tasks=queue.Queue()
        self.busy=False
        self.files={}
        self.active=None
        self.points=[]
        self.project=tk.StringVar(value=self.lab.get('project') or '我的课题')
        self.batch=tk.StringVar(value=self.lab.get('batch'))
        self.search=tk.StringVar()
        self.statebar=tk.StringVar(value=f'本地数据仓库   {HOME}')
        self.nextsync=time.time()+60
        self.protocol('WM_DELETE_WINDOW',self.exit)
        style=ttk.Style(self)
        style.theme_use('clam')
        style.configure('.',font=(FONT,10))
        style.configure('Treeview',rowheight=36,background=WHITE,fieldbackground=WHITE,
                        foreground=INK,borderwidth=0)
        style.configure('Treeview.Heading',background='#e7eff4',foreground=GRAY,relief='flat',padding=6)
        style.map('Treeview',background=[('selected','#ceede9')],foreground=[('selected','#005c56')])
        style.configure('TNotebook',borderwidth=0,background=BG)
        style.configure('TNotebook.Tab',padding=(13,7),background=BG)
        style.map('TNotebook.Tab',background=[('selected',WHITE)],foreground=[('selected',GREEN)])
        top=row(self,NAVY)
        label(top,'  ∿   EchemLab',18,NAVY,WHITE,True).pack(side='left',padx=14,pady=12)
        label(top,'个人实验室     /     CHI 工作站',10,NAVY,'#abd3dd').pack(side='left')
        self.status=label(top,'',10,NAVY,'#85e2cc')
        self.status.pack(side='right',padx=22)
        bar=row(self,BG,padx=16,pady=12)
        for title,var in [('导入项目',self.project),('批次',self.batch)]:
            label(bar,title,10,BG).pack(side='left',padx=6)
            ttk.Entry(bar,width=15,textvariable=var).pack(side='left',padx=(0,12),ipady=4)
        btn(bar,'＋ 导入文件',self.import_files,True)
        btn(bar,'监控目录',self.watch)
        btn(bar,'同步设置',self.settings)
        btn(bar,'立即同步',self.sync)
        btn(bar,'备份',self.backup)
        btn(bar,'数据目录',lambda:os.startfile(HOME))
        label(self,'',9,BG,GRAY,textvariable=self.statebar,anchor='w').pack(side='bottom',fill='x',padx=18,pady=7)
        side=tk.Frame(self,bg=WHITE,width=336)
        side.pack(side='left',fill='y',padx=(16,10))
        side.pack_propagate(False)
        self.count=label(side,'实验记录',13,WHITE,INK,True)
        self.count.pack(anchor='w',padx=15,pady=12)
        label(side,'搜索名称、项目、方法或备注',9,WHITE,GRAY).pack(anchor='w',padx=15)
        ttk.Entry(side,textvariable=self.search).pack(fill='x',padx=15,pady=8,ipady=5)
        self.search.trace_add('write',lambda *_: self.refresh())
        label(side,'Ctrl 多选叠图  ·  ⇄ 表示并行版本',9,WHITE,GRAY).pack(side='bottom',pady=10)
        self.tree=ttk.Treeview(side,show='headings',columns=('method','name'),selectmode='extended')
        for key,name,w in [('method','方法',65),('name','实验 / 批次',245)]:
            self.tree.heading(key,text=name)
            self.tree.column(key,width=w,stretch=key=='name')
        scroll=ttk.Scrollbar(side,command=self.tree.yview)
        scroll.pack(side='right',fill='y')
        self.tree.config(yscrollcommand=scroll.set)
        self.tree.pack(fill='both',expand=True)
        self.tree.bind('<<TreeviewSelect>>',self.show)
        main=tk.Frame(self,bg=BG)
        main.pack(fill='both',expand=True,padx=(0,16))
        card=row(main)
        self.name=label(card,'',14,WHITE,INK,True,anchor='w')
        self.name.pack(fill='x',padx=15,pady=(12,2))
        self.meta=label(card,'',9,WHITE,GRAY,anchor='w')
        self.meta.pack(fill='x',padx=15,pady=(0,10))
        bar=row(main,BG,pady=9)
        for name,fn in [('发送至 Origin',self.origin),('导出 CSV',self.csv),('标准曲线',self.fit),
                        ('实验报告',self.report),('GPT 分析',self.ai),('取出原件',self.raw)]:
            btn(bar,name,fn,name=='发送至 Origin')
        self.nb=ttk.Notebook(main)
        self.nb.pack(fill='both',expand=True)
        tabs=[]
        for t in ('曲线预览','实验记录','工作站参数','采样数据','分析结果','历史版本'):
            tab=tk.Frame(self.nb,bg=WHITE)
            self.nb.add(tab,text=t)
            tabs.append(tab)
        self.stats=label(tabs[0],'',10,WHITE,GREEN,justify='left',anchor='w')
        self.stats.pack(fill='x',padx=16,pady=8)
        self.canvas=tk.Canvas(tabs[0],bg=WHITE,highlightthickness=0)
        self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Configure>',self.draw)
        self.canvas.bind('<Motion>',self.hover)
        self.fields={}
        for key,t in [('project','项目'),('batch','批次 / 电极'),('conc','已确认浓度 (mM)')]:
            f=row(tabs[1],padx=14,pady=6)
            label(f,t,width=18,anchor='w').pack(side='left')
            self.fields[key]=tk.StringVar()
            ttk.Entry(f,textvariable=self.fields[key]).pack(side='left',ipady=4,fill='x',expand=True)
        self.hint=label(tabs[1],'',9,WHITE,GRAY)
        self.hint.pack(anchor='w',padx=14)
        label(tabs[1],'实验条件、过程、异常与下一步计划',10,WHITE,INK,True).pack(anchor='w',padx=14,pady=6)
        self.note=textview(tabs[1])
        f=row(tabs[1],padx=14,pady=12)
        btn(f,'保存版本  Ctrl+S',self.save,True)
        btn(f,'合并并行版本',lambda:self.save(True))
        self.header,self.table,self.analysis,self.history=[textview(t) for t in tabs[2:]]
        self.bind('<Control-s>',lambda e:self.save())
        self.refresh()
        self.after(500,self.tick)

    def exit(self):
        if self.busy and not msg.askyesno('任务进行中','退出并中断当前后台任务？'):
            return
        if self.dirty() and not msg.askyesno('未保存','放弃当前未保存的修改？'):
            return
        self.lab.db.close()
        self.destroy()

    def dirty(self):
        return self.active and (self.note.get('1.0','end-1c')!=self.active['note'] or
               any(v.get()!=self.active[k] for k,v in self.fields.items()))

    def refresh(self,first=None):
        if self.dirty():
            self.statebar.set('有未保存的修改，请先保存再刷新')
            return
        keep=self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        recs=self.lab.records()
        self.status.config(text=('●  监控中    ' if self.lab.get('watch') else '●  本地就绪    ')+
            ('自动同步' if self.lab.get('auto') else '手动同步'))
        self.byid={r['rev']:r for r in recs}
        counts=Counter(r['id'] for r in recs)
        for h,r in self.byid.items():
            if self.search.get().casefold() in ' '.join(str(r[k]) for k in ('project','batch','name','note','method')).casefold():
                self.tree.insert('','end',iid=h,values=(r['method'],('⇄ ' if counts[r['id']]>1 else '')+r['name']+'  '+r['batch']))
        ids=self.tree.get_children()
        self.count.config(text=f'实验记录    {len(ids)}')
        chosen=[first] if first in ids else [h for h in keep if h in ids] or list(ids[:1])
        self.tree.selection_set(chosen)
        if chosen:
            self.tree.see(chosen[0])
        self.show()

    def show(self,event=None):
        ids=self.tree.selection()
        if self.dirty():
            if ids!=(self.active['rev'],):
                self.tree.selection_set(self.active['rev'])
                self.statebar.set('切换前请按 Ctrl+S 保存修改')
            return
        self.active=r=self.byid[ids[0]] if ids else None
        self.points=[]
        for k,v in self.fields.items():
            v.set(r[k] if r else '')
        self.note.delete('1.0','end')
        self.note.insert('1.0',r['note'] if r else '')
        self.note.edit_reset()
        self.hint.config(text='文件名候选浓度（需核对）  '+((r['hint']+' mM') if r and r['hint'] else '—'))
        for w in (self.header,self.table,self.analysis,self.history):
            replace(w,'')
        self.name.config(text=r['name'] if r else '开始第一组实验')
        self.meta.config(text=f"{r['project']}  /  {r['batch'] or '未分批'}    ·    {r['date']}    ·    {len(ids)} 项选中" if r else '选择导入项目，导入 CHI TXT 和配套 BIN，或开启目录监控。')
        self.stats.config(text='')
        if r:
            import json
            past=[json.loads(b) for b, in self.lab.db.execute('SELECT body FROM rev WHERE id=? ORDER BY rowid DESC',(r['id'],))]
            replace(self.history,'\n\n'.join(str(datetime.fromtimestamp(v['updated']/1e9))+'   '+v['project']+' / '+v['batch']+'   '+v['conc']+' mM\n'+v['note'] for v in past))
            try:
                items=self.items()
                d=items[0][1]
                self.stats.config(text=summary(d))
                replace(self.header,d['header']+'\n\n'+str(r))
                replace(self.table,d['cols']+'\n'+'\n'.join('\t'.join(map(str,a)) for a in d['rows'][:10000]))
                self.points=[(a['name'],xy(b)) for a,b in items]
            except Exception as exc:
                self.stats.config(text=str(exc))
        self.draw()

    def items(self):
        rs=[self.byid[h] for h in self.tree.selection()]
        if not rs:
            raise ValueError('请先选中实验记录')
        items=[(r,self.lab.curve(r)) for r in rs]
        if len({xy(d)[:2] for r,d in items})>1:
            raise ValueError('请选择相同坐标单位的曲线')
        return items

    def draw(self,event=None):
        c=self.canvas
        c.delete('all')
        w,h=c.winfo_width(),c.winfo_height()
        self.dots=[]
        if not self.points:
            c.create_text(w/2,h/2,text='等待可绘制的实验数据',fill=GRAY,font=(FONT,13))
            return
        x,y,_=self.points[0][1]
        allp=[p for n,(_,_,ps) in self.points for p in ps]
        xs,ys=zip(*allp)
        a,b=min(xs),max(xs)
        l,u=min(ys),max(ys)
        margin=(u-l)*.08 or .01
        l,u=l-margin,u+margin
        X=lambda t:90+(w-120)*(t-a)/(b-a or 1)
        Y=lambda t:h-62-(h-116)*(t-l)/(u-l)
        c.create_text(15,24,text=y,anchor='w',fill=INK,font=('Arial',11,'bold'))
        c.create_text(w/2,h-16,text=x,fill=INK,font=('Arial',11,'bold'))
        for i in range(6):
            v=l+(u-l)*i/5
            t=a+(b-a)*i/5
            c.create_line(90,Y(v),w-30,Y(v),fill='#e5edf2')
            c.create_text(82,Y(v),text=f'{v:.4g}',anchor='e',fill=GRAY)
            c.create_text(X(t),h-43,text=f'{t:.4g}',fill=GRAY)
        c.create_rectangle(90,54,w-30,h-62,outline=INK)
        for i,(name,(_,_,p)) in enumerate(self.points):
            color=['#0072B2','#D55E00','#009E73','#B75593','#333333'][i%5]
            line=[(X(t),Y(v)) for t,v in p]
            c.create_line(*line,fill=color,width=2)
            self.dots.extend(zip(line,p,[name]*len(p)))
            if i<3:
                c.create_text(w-32,10+i*15,text=name[:28],anchor='e',fill=color)
    def hover(self,e):
        if self.dots:
            _,(x,y),n=min(self.dots,key=lambda t:(t[0][0]-e.x)**2+(t[0][1]-e.y)**2)
            self.statebar.set(f'{n}    ·    X {x:.7g}     Y {y:.7g}')

    def save(self,merge=False):
        import math
        if not self.active:
            raise ValueError('请选择实验记录')
        r=dict(self.active,**{k:v.get().strip() for k,v in self.fields.items()})
        if r['conc'] and (float(r['conc'])<0 or not math.isfinite(float(r['conc']))):
            raise ValueError('浓度必须为非负数')
        r['note']=self.note.get('1.0','end-1c')
        parents=None
        if merge:
            siblings=[a for a in self.lab.records() if a['id']==r['id']]
            if len(siblings)<2:
                raise ValueError('没有并行版本')
            if not msg.askyesno('合并','用当前填写的内容合并各版本？旧内容仍可在历史中查看。'):
                return
            for ext in ('txt','bin'):
                for s in siblings:
                    if ext in s:
                        if ext in r and s[ext]!=r[ext]:
                            raise ValueError('原件不同，无法合并')
                        r[ext],r[ext+'name']=s[ext],s[ext+'name']
                        if ext=='txt':
                            r['method'],r['date']=s['method'],s['date']
            parents=[s['rev'] for s in siblings]
        self.active=None
        self.refresh(self.lab.save(r,parents))
        self.statebar.set('已保存本地版本')

    def ingest(self,paths):
        errors=[]
        new=[]
        project=self.project.get().strip() or '我的课题'
        batch=self.batch.get()
        self.lab.set('project',project)
        self.lab.set('batch',batch)
        for p in paths:
            try:
                h=self.lab.ingest(p,project,batch)
                if h:
                    new.append(h)
            except Exception as exc:
                errors.append(f'{Path(p).name} · {exc}')
        if new:
            self.refresh(new[-1])
        self.statebar.set(f'归档 {len(new)} 个文件，跳过 {len(paths)-len(new)-len(errors)} 个重复文件，失败 {len(errors)} 个')
        return errors

    def import_files(self):
        paths=fd.askopenfilenames(filetypes=[('CHI 文件','*.txt *.bin')])
        if paths:
            errors=self.ingest(paths)
            if errors:
                msg.showwarning('导入提示','\n'.join(errors[:12]))

    def watch(self):
        if self.lab.get('watch'):
            if msg.askyesno('停止监控',self.lab.get('watch')+'\n停止监控此目录？'):
                self.lab.set('watch','')
        else:
            path=fd.askdirectory(title='选择专用 CHI 输出目录（包含现有文件）')
            if path and msg.askyesno('监控目录',path+'\n将导入本层已有和新增的 TXT / BIN。请确保仅包含实验数据。'):
                self.lab.set('watch',path)
        self.files.clear()
        self.refresh()

    def tick(self):
        self.after(2000,self.tick)
        while not self.tasks.empty():
            callback,result,error=self.tasks.get()
            self.busy=False
            if error:
                self.statebar.set(error)
                if not self.lab.get('auto') or callback!=self.synced:
                    msg.showerror('连接失败',error)
            else:
                callback(result)
        path=self.lab.get('watch')
        if path and not self.dirty():
            ready=[]
            try:
                for p in Path(path).iterdir():
                    if p.suffix.lower() not in ('.bin','.txt') or not p.is_file():
                        continue
                    st=p.stat()
                    stamp=(st.st_size,st.st_mtime_ns)
                    old,count=self.files.get(p,(None,0))
                    count=count+1 if old==stamp else 0
                    self.files[p]=(stamp,count)
                    if count==3 and st.st_size:
                        ready.append(p)
                if ready:
                    err=self.ingest(ready)
                    if err:
                        self.statebar.set('监控异常，修改文件后重试  '+err[0])
            except OSError as e:
                self.statebar.set(str(e))
        if self.lab.get('auto') and not self.busy and time.time()>self.nextsync:
            self.nextsync=time.time()+900
            self.sync()

    def background(self,fn,callback):
        if self.busy:
            raise ValueError('已有后台任务运行中')
        self.busy=True
        self.statebar.set('正在处理…')
        def work():
            try:
                self.tasks.put((callback,fn(),None))
            except Exception as e:
                detail=str(e) if isinstance(e,(KeyError,ModuleNotFoundError,ValueError)) else '请检查网络、凭据与依赖'
                self.tasks.put((callback,None,type(e).__name__+'  '+detail))
        threading.Thread(target=work,daemon=True).start()

    def settings(self):
        w=tk.Toplevel(self)
        w.title('同步与外部工具')
        w.geometry('640x525')
        w.configure(bg=WHITE)
        w.grab_set()
        label(w,'同步范围为全部原件、实验记录及历史版本。',11,WHITE,INK,True).pack(pady=15)
        v={}
        for k,title,default in [('backend','同步方式','关闭'),('folder','同步目录',''),('bucket','OSS Bucket',''),
            ('region','OSS 地域','oss-cn-hangzhou'),('model','GPT 模型','gpt-4.1-mini'),('template','Origin 模板','')]:
            v[k]=tk.StringVar(value=self.lab.get(k) or default)
            f=row(w,padx=20,pady=7)
            label(f,title,width=14,anchor='w').pack(side='left')
            if k=='backend':
                ttk.Combobox(f,textvariable=v[k],values=['关闭','文件夹','阿里云 OSS'],state='readonly').pack(side='left')
            else:
                if k=='folder':
                    btn(f,'浏览',lambda:v['folder'].set(fd.askdirectory(parent=w)))
                if k=='template':
                    btn(f,'浏览',lambda:v['template'].set(fd.askopenfilename(parent=w,filetypes=[('Origin','*.otpu')])))
                ttk.Entry(f,textvariable=v[k]).pack(side='left',fill='x',expand=True,ipady=4)
        auto=tk.BooleanVar(value=bool(self.lab.get('auto')))
        tk.Checkbutton(w,text='运行期间每 15 分钟自动双向同步',variable=auto,bg=WHITE).pack()
        label(w,'密钥从系统环境变量读取，详见 README.md。\n首次请手动同步检查。仅使用自己的私有存储空间。',10,WHITE,GRAY).pack(pady=14)
        def apply():
            for k,a in v.items():
                self.lab.set(k,a.get().strip())
            self.lab.set('auto','1' if auto.get() and v['backend'].get()!='关闭' else '')
            self.nextsync=time.time()+30
            w.destroy()
            self.refresh()
        btn(row(w,padx=24),'保存设置',apply,True)

    def sync(self):
        mode=self.lab.get('backend')
        if mode not in ('文件夹','阿里云 OSS'):
            return self.settings()
        def run():
            lab=Lab(HOME)
            try:
                if mode=='文件夹':
                    if not lab.get('folder') or not Path(lab.get('folder')).is_dir():
                        raise ValueError('请选择已存在的同步目录')
                    remote=connect.Folder(lab.get('folder'))
                else:
                    remote=connect.OSS(lab.get('bucket'),lab.get('region'))
                return connect.sync(lab,remote)
            finally:
                lab.db.close()
        self.background(run,self.synced)

    def synced(self,result):
        self.refresh()
        self.statebar.set(result)

    def backup(self):
        folder=fd.askdirectory(title='选择独立备份位置')
        if folder:
            dst=Path(folder)/datetime.now().strftime('EchemLab-%Y%m%d-%H%M%S-%f')
            connect.sync(self.lab,connect.Folder(dst))
            msg.showinfo('备份完成',str(dst)+'\n恢复时在同步设置中选择此目录，同步至空库。')

    def raw(self):
        r=self.active
        if r and (folder:=fd.askdirectory()):
            for ext in ('txt','bin'):
                if ext in r:
                    with open(Path(folder)/Path(r[ext+'name']).name,'xb') as f:
                        f.write(self.lab.read(r[ext]))
            self.statebar.set('原件已取出至 '+folder)

    def csv(self):
        items=self.items()
        path=fd.asksaveasfilename(defaultextension='.csv',filetypes=[('Origin CSV','*.csv')])
        if path:
            export_csv(items,path)
            self.statebar.set('已导出 '+path)

    def fit(self):
        items=self.items()
        result=fit(items)
        replace(self.analysis,result)
        self.nb.select(4)
        import statistics
        xs=sorted(set(float(r['conc']) for r,d in items))
        ys=[statistics.mean(d['ip'][0] for r,d in items if float(r['conc'])==x) for x in xs]
        k,b=statistics.linear_regression(xs,ys)
        self.points=[('DPV · 浓度均值',('Concentration (mM)','ip (µA)',list(zip(xs,ys)))),
                     ('OLS',('Concentration (mM)','ip (µA)',[(x,k*x+b) for x in xs]))]
        self.stats.config(text=result.splitlines()[0])
        self.draw()

    def report(self):
        if self.dirty():
            raise ValueError('请先保存实验记录')
        items=self.items()
        data='# EchemLab 实验报告\n\n'+datetime.now().isoformat()+'\n\n'
        for r,d in items:
            data+=f"## {r['name']}\n\n{r['project']} / {r['batch']} · {r['conc'] or '未确认'} mM\n\n"
            data+=summary(d)+'\n\n'+r['note']+'\n\n版本 '+r['rev']+'\n\n'+d['header']+'\n\n'
        data+=self.analysis.get('1.0','end-1c')
        path=fd.asksaveasfilename(defaultextension='.md',filetypes=[('Markdown','*.md')])
        if path:
            Path(path).write_text(data,encoding='utf-8')
            self.statebar.set('已导出 '+path)

    def ai(self):
        items=self.items()
        w=tk.Toplevel(self)
        w.title('预览并编辑发送到 OpenAI API 的全部实验摘要')
        w.geometry('740x480')
        label(w,'仅在点击发送后调用 API，可能产生费用。请检查并移除敏感信息。').pack(fill='x')
        t=textview(w)
        t.insert('1.0','请形成实验总结、异常分析和后续建议。\n\n'+'\n\n'.join(
            f"记录 {i+1} · {r['conc'] or '未确认'} mM\n"+summary(d) for i,(r,d) in enumerate(items)))
        def send():
            prompt=t.get('1.0','end-1c')
            model=self.lab.get('model') or 'gpt-4.1-mini'
            revs=self.tree.selection()
            def done(s):
                content='GPT 草稿 · '+model+'\n'+prompt+'\n\n'+s
                out=HOME/('GPT-'+str(time.time_ns())+'.md')
                out.write_text(content+'\n\n'+'\n'.join(revs),encoding='utf-8')
                if revs==self.tree.selection():
                    replace(self.analysis,content)
                    self.nb.select(4)
                self.statebar.set('已保存至 '+str(out))
            self.background(lambda:connect.ask(prompt,model),done)
            w.destroy()
        btn(row(w,pady=10),'确认发送给 GPT',send,True)

    def origin(self):
        items=self.items()
        import importlib.util
        if not importlib.util.find_spec('originpro'):
            if msg.askyesno('未安装 originpro','直接联动需安装 originpro，详见 README。现在导出 Origin 可读的 CSV？'):
                self.csv()
            return
        path=fd.asksaveasfilename(defaultextension='.opju',filetypes=[('Origin','*.opju')])
        if path:
            connect.origin(items,path,self.lab.get('template'))
            self.statebar.set('Origin 工程已保存 '+path)

    def report_callback_exception(self,typ,value,tb):
        msg.showerror('操作提示',str(value))

if __name__=='__main__':
    App().mainloop()

