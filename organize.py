"""Logical folders share immutable originals. Date folders are derived, never edited."""
import re
import uuid
from datetime import datetime
from pathlib import Path

MONTHS='jan feb mar apr may jun jul aug sep oct nov dec'.split()

def day(r):
    s=r.get('date','').strip().lower()
    try:
        m=re.match(r'([a-z]{3})[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})',s)
        if m:
            return datetime(int(m[3]),MONTHS.index(m[1])+1,int(m[2])).date().isoformat()
        m=re.match(r'(\d{4})[-/年.](\d{1,2})[-/月.](\d{1,2})',s)
        if m:
            return datetime(*map(int,m.groups())).date().isoformat()
    except ValueError:
        pass
    return r.get('import_day') or datetime.fromtimestamp(r['updated']/1e9).date().isoformat()

def valid(name):
    name=name.strip()
    if (not name or len(name)>90 or name.endswith('.') or re.search(r'[<>:"/\\|?*\x00-\x1f]',name)
        or re.match(r'^(con|prn|aux|nul|com\d|lpt\d)(\.|$)',name,re.I)):
        raise ValueError('请使用 1–90 字的有效 Windows 文件夹名')
    return name

def folders(lab):
    groups={}
    for v in lab.records(kind='folder'):
        groups.setdefault(v['id'],[]).append(v)
    keep={i for i,v in groups.items() if any(not r.get('removed') for r in v)}
    if len(keep)!=len(groups):
        keep.update(r.get('group') for r in lab.records())
        keep.update(r['above'] for vs in groups.values() for r in vs if not r.get('removed'))
    return {i:dict(max(v,key=lambda r:(not r.get('removed'),r['updated'],r['rev'])),
                   heads=[r['rev'] for r in v]) for i,v in groups.items() if i in keep}

def chain(fs,fid):
    out=[]
    while fid in fs and fid not in out:
        out.append(fid)
        fid=fs[fid]['above']
    return out[::-1]

def edit(lab,name,parent='',fid=None):
    name=valid(name)
    fs=folders(lab)
    if parent and parent not in fs:
        raise ValueError('目标文件夹不存在')
    if fid and fid in chain(fs,parent):
        raise ValueError('不能移入自身或子目录')
    if any(f['above']==parent and f['name'].casefold()==name.casefold() and i!=fid for i,f in fs.items()):
        raise ValueError('此处已有同名文件夹')
    key=fid or uuid.uuid4().hex
    lab.save(dict(kind='folder',id=key,name=name,above=parent),fs[fid]['heads'] if fid else [])
    return key

def move(lab,records,target):
    if target and target not in folders(lab):
        raise ValueError('请选择有效的目标文件夹')
    for r in records:
        if target!=r.get('group',''):
            lab.save(dict(r,group=target))

def export_tree(lab,records,dest,manual):
    fs=folders(lab)
    base=Path(dest)/datetime.now().strftime('EchemLab-%Y%m%d-%H%M%S-%f')
    base.mkdir()
    for r in records:
        segments=([valid(fs[i]['name']) for i in chain(fs,r.get('group'))] or ['未分类']) if manual else day(r).split('-')
        folder=base.joinpath(*segments)
        folder.mkdir(parents=True,exist_ok=True)
        for ext in ('txt','bin'):
            if ext not in r:
                continue
            name=Path(r[ext+'name']).name
            if not name.lower().endswith('.'+ext) or ':' in name:
                raise ValueError('无效的原件名')
            path=folder/name
            if path.exists():
                path=folder/(path.stem+'_'+r['rev'][:12]+'.'+ext)
            data=lab.read(r[ext])
            with path.open('xb') as f:
                f.write(data)
    return base

