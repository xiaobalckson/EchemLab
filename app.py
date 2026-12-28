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
from explorer import Explorer, label, row, btn, ACC as GREEN, INK, MUTE as GRAY, BG, WHITE, FONT

def textview(p):
    a=tk.Text(p,relief='flat',wrap='word',font=(FONT,10),padx=14,pady=10,fg=INK,undo=True,height=5)
    a.pack(fill='both',expand=True)
    return a

def replace(w,s):
    w.configure(state='normal')
    w.delete('1.0','end')
    w.insert('1.0',s)
    w.configure(state='disabled')

class App(Explorer,tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('EchemLab   /   电化学实验室')
        self.geometry(f'{min(1440,self.winfo_screenwidth()-32)}x{min(925,self.winfo_screenheight()-85)}')
        self.minsize(1020,650)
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
        tabs=self.layout()
        self.fields={}
        form=row(tabs[1],padx=8,pady=(8,0))
        for key,t in [('project','项目'),('batch','批次 / 电极'),('conc','已确认浓度 (mM)')]:
            f=tk.Frame(form,bg=WHITE)
            f.pack(side='left',expand=True,fill='x',padx=4)
            label(f,t,9,WHITE,GRAY,anchor='w').pack(fill='x')
            self.fields[key]=tk.StringVar()
            ttk.Entry(f,width=10,textvariable=self.fields[key]).pack(fill='x')
        f=row(tabs[1],side='bottom',padx=8,pady=4)
        btn(f,'保存版本  Ctrl+S',self.save,True)
        btn(f,'合并并行版本',lambda:self.save(True))
        self.hint=label(f,'',9,WHITE,GRAY)
        self.hint.pack(side='right',padx=4)
        label(tabs[1],'实验备注',9,WHITE,GRAY).pack(anchor='w',padx=12,pady=(4,0))
        self.note=textview(tabs[1])
        self.note.config(bg='#f6f8ff',pady=3)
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
        self.status.config(text=self.project.get()[:14]+'    ·    '+('●  监控中    ' if self.lab.get('watch') else '●  本地就绪    ')+
            ('自动同步' if self.lab.get('auto') else '手动同步'))
        self.populate(recs)
        ids=self.tree.get_children()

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
        folder=self.labels.get(r.get('group'),'未分类') if r else ''
        self.meta.config(text=f"{folder}    /    {r['project']}  /  {r['batch'] or '未分批'}    ·    {r['date']}    ·    {len(ids)} 项选中" if r else '导入 CHI 工作站的 TXT 与配套 BIN，或开启目录监控。')
        self.stats.config(text='',wraplength=850)
        if r:
            import json
            past=[json.loads(b) for b, in self.lab.db.execute('SELECT body FROM rev WHERE id=? ORDER BY rowid DESC',(r['id'],))]
            replace(self.history,'\n\n'.join(str(datetime.fromtimestamp(v['updated']/1e9))+'   '+v['project']+' / '+v['batch']+'   '+v['conc']+' mM\n'+v['note'] for v in past))
            try:
                items=self.items()
                d=items[0][1]
                self.stats.config(text='    ·    '.join(summary(d).splitlines()[1:]),wraplength=max(550,self.winfo_width()-330))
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
            c.create_image(w/2,h/2-38,image=self.logo)
            c.create_text(w/2,h/2+10,text='此处将显示实验曲线' if not self.active else '暂无可绘制数据',fill=INK,font=(FONT,13,'bold'))
            c.create_text(w/2,h/2+43,text='可按住 Ctrl 选择多组实验进行对比',fill=GRAY,font=(FONT,10))
            return
        x,y,_=self.points[0][1]
        allp=[p for n,(_,_,ps) in self.points for p in ps]
        xs,ys=zip(*allp)
        a,b=min(xs),max(xs)
        l,u=min(ys),max(ys)
        margin=(u-l)*.08 or .01
        l,u=l-margin,u+margin
        X=lambda t:90+(w-120)*(t-a)/(b-a or 1)
        top=34 if h<230 else 54
        bottom=42 if h<230 else 62
        Y=lambda t:h-bottom-(h-top-bottom)*(t-l)/(u-l)
        c.create_text(15,top-16,text=y,anchor='w',fill=INK,font=('Arial',11,'bold'))
        c.create_text(w/2,h-11,text=x,fill=INK,font=('Arial',11,'bold'))
        for i in range(6):
            v=l+(u-l)*i/5
            t=a+(b-a)*i/5
            c.create_line(90,Y(v),w-30,Y(v),fill='#e5edf2')
            if h<185 and i not in (0,3,5):
                c.create_text(X(t),h-bottom+12,text=f'{t:.4g}',fill=GRAY)
                continue
            c.create_text(82,Y(v),text=f'{v:.4g}',anchor='e',fill=GRAY)
            c.create_text(X(t),h-bottom+12,text=f'{t:.4g}',fill=GRAY)
        c.create_line(90,top,90,h-bottom,w-30,h-bottom,fill='#93a2b8')
        for i,(name,(_,_,p)) in enumerate(self.points):
            color=['#414fde','#D55E00','#009E73','#B75593','#333333'][i%5]
            line=[(X(t),Y(v)) for t,v in p]
            c.create_line(*line,fill=color,width=2)
            self.dots.extend(zip(line,p,[name]*len(p)))
            if i<(2 if h<230 else 3):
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
        key=self.lab.save(r,parents)
        self.active=None
        self.refresh(key)
        self.statebar.set('已保存本地版本')

    def ingest(self,paths,monitored=False):
        errors=[]
        new=[]
        project=self.project.get().strip() or '我的课题'
        batch=self.batch.get()
        self.lab.set('project',project)
        self.lab.set('batch',batch)
        for p in paths:
            try:
                h=self.lab.ingest(p,project,batch,self.location if self.location in self.fs and not monitored else '')
                if h:
                    new.append(h)
            except Exception as exc:
                errors.append(f'{Path(p).name} · {exc}')
        if new:
            if not monitored and self.location not in self.fs:
                self.location='all'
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
                    err=self.ingest(ready,True)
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
    app=App()
    if os.environ.get('ECHEMLAB_SMOKE'):
        app.update()
        Path(os.environ['ECHEMLAB_SMOKE']).write_text('ready '+str(len(app.byid)),encoding='utf8')
        app.exit()
    else:
        app.mainloop()

