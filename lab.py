"""Offline CHI archive. Each immutable revision lists its parent(s)."""
import csv
import hashlib
import json
import math
import os
import re
import sqlite3
import statistics
import time
import uuid
from pathlib import Path

def digest(b):
    return hashlib.sha256(b).hexdigest()

def pack(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()

def norm(s):
    return re.sub(r'\s+', ' ', s.strip().casefold())

def parse(data):
    try:
        s = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        s = data.decode('gb18030')
    lines = s.splitlines()
    idx = next((i for i,l in enumerate(lines) if re.match(
        r'^\s*(Potential/V|Time/sec|Time/s|Freq/Hz|Frequency/Hz)[,\t ]+', l, re.I)), None)
    if idx is None:
        raise ValueError('未找到 CHI 数据列')
    head = '\n'.join(lines[:idx])
    method = next((m for k,m in [('differential pulse','DPV'),('cyclic voltam','CV'),
        ('impedance','EIS'),('chronoamper','CA'),('square wave','SWV'),
        ('linear sweep','LSV')] if k in head.lower()), 'XY')
    eis = 'hz' in lines[idx].lower()
    if eis:
        method = 'EIS'
    elif 'current/a' not in lines[idx].lower():
        raise ValueError('需要 Current/A 列')
    rows = []
    for n,line in enumerate(lines[idx+1:],idx+2):
        if not line.strip():
            continue
        try:
            v = [float(x) for x in re.split(r'[,\t ]+',line.strip().rstrip(','))]
            if len(v)<(3 if eis else 2) or not all(map(math.isfinite,v)):
                raise ValueError
        except ValueError:
            raise ValueError(f'第 {n} 行数据异常')
        rows.append(v)
    if len(rows)<2:
        raise ValueError('有效点不足')
    def values(key):
        return [float(x) for x in re.findall(r'(?im)^\s*'+key+r'\s*=\s*([-+.\deE]+)',head)]
    inst = re.search(r'Instrument Model:\s*(\S+)',head)
    return dict(method=method, header=head, date=lines[0], model=inst[1] if inst else '',
        ep=values('Ep'), ip=[round(x*1e6,10) for x in values('ip')],
        cols=lines[idx], rows=rows)

def xy(d):
    if d['method']=='EIS':
        sign = 1 if re.search(r'-\s*Z',d['cols'],re.I) else -1
        return ("Z' (Ω)", "−Z″ (Ω)", [(v[1],sign*v[2]) for v in d['rows']])
    x='Time (s)' if d['cols'].strip().lower().startswith('time') else 'Potential (V)'
    return x,'Current (µA)',[(v[0],v[1]*1e6) for v in d['rows']]

def summary(d):
    x,y,p = xy(d)
    lo,hi = [f(p,key=lambda v:v[1]) for f in (min,max)]
    return (f"{d['method']} · {len(p)} 点 · {x} / {y}\n"
        f"原始 Y 最小 {lo[1]:.6g} @ {lo[0]:.6g}，最大 {hi[1]:.6g} @ {hi[0]:.6g}\n"
        f"工作站 Ep (V) {d['ep'] or '未给出'}    ip (µA) {d['ip'] or '未给出'}")

def fit(items):
    groups={}
    for r,d in items:
        c=float(r['conc'])
        if not math.isfinite(c) or c<0 or d['method']!='DPV' or len(d['ip'])!=1:
            raise ValueError('请选择浓度明确且仅有一个工作站 ip 的 DPV')
        groups.setdefault(c,[]).append(d['ip'][0])
    if len(groups)<3:
        raise ValueError('至少需要三个不同的浓度（统一为 mM）')
    x=sorted(groups)
    y=[statistics.mean(groups[i]) for i in x]
    if len(set(y))<2:
        raise ValueError('响应恒定，无法计算 R²')
    k,b=statistics.linear_regression(x,y)
    lines=[f'ip (µA) = {k:.6g} × c (mM) {b:+.6g}    R² = {statistics.correlation(x,y)**2:.6f}',
           '按浓度均值等权拟合，未排除数据','mM | n | 平均 ip (µA) | SD | RSD']
    for i,m in zip(x,y):
        g=groups[i]
        sd=statistics.stdev(g) if len(g)>1 else None
        stat='— | —' if sd is None else f'{sd:.5g} | '+(f'{100*sd/abs(m):.3g}%' if m else '—')
        lines.append(f'{i:g} | {len(g)} | {m:.6g} | {stat}')
    return '\n'.join(lines)

class Lab:
    def __init__(self,root):
        self.root=Path(root)
        self.files=self.root/'raw'
        self.files.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(self.root/'lab.sqlite')
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS rev(h TEXT PRIMARY KEY,id TEXT,body BLOB);
        CREATE TABLE IF NOT EXISTS parent(child TEXT,p TEXT,PRIMARY KEY(child,p));
        CREATE INDEX IF NOT EXISTS prev ON parent(p);
        CREATE TABLE IF NOT EXISTS cfg(k TEXT PRIMARY KEY,v TEXT);
        CREATE TABLE IF NOT EXISTS seen(path TEXT,h TEXT,PRIMARY KEY(path,h));
        """)
    def get(self,k):
        return (self.db.execute('SELECT v FROM cfg WHERE k=?',(k,)).fetchone() or [''])[0]
    def set(self,k,v):
        with self.db:
            self.db.execute('REPLACE INTO cfg VALUES(?,?)',(k,v))
    def records(self,kind="record"):
        return [dict(json.loads(b),rev=h) for h,b in self.db.execute(
            'SELECT h,body FROM rev WHERE NOT EXISTS(SELECT 1 FROM parent WHERE p=h) ORDER BY rowid DESC') if json.loads(b).get('kind','record')==kind]
    def put(self,b):
        h=digest(b)
        r=json.loads(b)
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO rev VALUES(?,?,?)',(h,r['id'],b))
            self.db.executemany('INSERT OR IGNORE INTO parent VALUES(?,?)',[(h,p) for p in r['parents']])
        return h
    def save(self,r,parents=None):
        r=r.copy()
        old=r.pop('rev',None)
        if old and 'import_day' not in r and r.get('kind')!='folder':
            r['import_day']=time.strftime('%Y-%m-%d',time.localtime(r['updated']/1e9))
        r.update(parents=parents if parents is not None else ([old] if old else []),
                 updated=time.time_ns())
        return self.put(pack(r))
    def blob(self,h,data=None):
        if not re.fullmatch('[a-f0-9]{64}',h):
            raise ValueError('无效文件标识')
        p=self.files/h
        if data is not None and not p.exists():
            if digest(data)!=h:
                raise ValueError('下载校验失败')
            tmp=self.files/uuid.uuid4().hex
            tmp.write_bytes(data)
            tmp.replace(p)
        return p
    def read(self,h):
        b=self.blob(h).read_bytes()
        if digest(b)!=h:
            raise ValueError('原始文件校验失败')
        return b
    def curve(self,r):
        if 'txt' not in r:
            raise ValueError('仅 BIN，等待配套 TXT')
        return parse(self.read(r['txt']))
    def ingest(self,path,project,batch='',group=''):
        p=Path(path)
        ext=p.suffix.lower()[1:]
        if ext not in ('txt','bin'):
            raise ValueError('仅支持 CHI TXT / BIN')
        before=p.stat()
        data=p.read_bytes()
        if not data or (before.st_size,before.st_mtime_ns)!=(len(data),p.stat().st_mtime_ns):
            raise ValueError('文件仍在写入')
        h=digest(data)
        src=str(p.resolve())
        if self.db.execute('SELECT 1 FROM seen WHERE path=? AND h=?',(src,h)).fetchone():
            return
        d=parse(data) if ext=='txt' else {}
        folder=digest(str(p.resolve().parent).encode())
        recs=[r for r in self.records() if norm(r['name'])==norm(p.stem) and
              r['folder']==folder and r['project']==project and r['batch']==batch]
        matches=[r for r in recs if ext not in r]
        c=re.search(r'(\d+(?:\.\d+)?)\s*mM',p.stem)
        r=matches[0] if len(matches)==1 and len(recs)==1 else dict(
            id=uuid.uuid4().hex,name=p.stem,folder=folder,project=project,batch=batch,
            group=group,import_day=time.strftime('%Y-%m-%d'),note='',conc='',hint=c[1] if c else '',method='BIN',date='')
        self.blob(h,data)
        r.update({ext:h,ext+'name':p.name})
        if d:
            r.update(method=d['method'],date=d['date'])
        with self.db:
            key=self.save(r)
            self.db.execute('INSERT OR IGNORE INTO seen VALUES(?,?)',(src,h))
        return key

def export_csv(items,path):
    import itertools
    axes=[xy(d) for r,d in items]
    with open(path,'w',encoding='utf-8-sig',newline='') as f:
        out=csv.writer(f)
        out.writerow([t for x,y,p in axes for t in (x,y)])
        out.writerow([t for r,d in items for t in ('',"'"+r['name'])])
        for row in itertools.zip_longest(*(p for x,y,p in axes),fillvalue=('','')):
            out.writerow([v for pair in row for v in pair])

