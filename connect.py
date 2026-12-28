"""Optional adapters. All network access is opt-in."""
import json
import os
import re
import urllib.request
from pathlib import Path
from lab import Lab, digest, xy

class Folder:
    def __init__(self,path):
        self.root=Path(path)/'echemlab-v1'
        self.root.mkdir(exist_ok=True,parents=True)
    def keys(self):
        return {p.name for p in self.root.iterdir()}
    def get(self,k):
        return (self.root/k).read_bytes()
    def put(self,k,b):
        import uuid
        temp=self.root/uuid.uuid4().hex
        temp.write_bytes(b)
        temp.replace(self.root/k)

class OSS:
    prefix='echemlab/v1/'
    def __init__(self,name,region):
        if not re.fullmatch('[a-z0-9][a-z0-9-]{1,61}[a-z0-9]',name) or not re.fullmatch('oss-[a-z0-9-]+',region):
            raise ValueError('请填写 Bucket 及地域，如 oss-cn-hangzhou')
        import oss2
        self.sdk=oss2
        self.bucket=oss2.Bucket(oss2.AuthV4(os.environ['OSS_ACCESS_KEY_ID'],
            os.environ['OSS_ACCESS_KEY_SECRET']),f'https://{region}.aliyuncs.com',name,region=region[4:])
    def keys(self):
        return {o.key[len(self.prefix):] for o in self.sdk.ObjectIteratorV2(
            self.bucket,prefix=self.prefix,max_keys=1000)}
    def put(self,k,b):
        self.bucket.put_object(self.prefix+k,b)
    def get(self,k):
        return self.bucket.get_object(self.prefix+k).read()

def sync(lab,remote):
    keys=remote.keys()
    known=dict(lab.db.execute('SELECT h,body FROM rev'))
    up=down=0
    for k in sorted(keys):
        if not re.fullmatch(r'r-[a-f0-9]{64}',k) or k[2:] in known:
            continue
        b=remote.get(k)
        if digest(b)!=k[2:]:
            raise ValueError('远程记录校验失败')
        r=json.loads(b)
        for ext in ('txt','bin'):
            if ext in r and not lab.blob(r[ext]).exists():
                lab.blob(r[ext],remote.get('f-'+r[ext]))
        lab.put(b)
        down+=1
    for h,b in known.items():
        if 'r-'+h in keys:
            continue
        r=json.loads(b)
        for ext in ('txt','bin'):
            if ext in r and 'f-'+r[ext] not in keys:
                remote.put('f-'+r[ext],lab.read(r[ext]))
                keys.add('f-'+r[ext])
        remote.put('r-'+h,b)
        up+=1
    return f'同步完成 · 上传 {up} 个版本，下载 {down} 个版本'

def ask(prompt,model):
    body=json.dumps(dict(model=model,store=False,instructions=(
        '你是电化学研究助手。仅使用用户提供的实测数据，区分工作站峰值和原始极值。'
        '分开陈述观测、推测和待验证项。不要虚构机理、文献或统计量。'),input=prompt)).encode()
    request=urllib.request.Request('https://api.openai.com/v1/responses',body,
        {'Content-Type':'application/json','Authorization':'Bearer '+os.environ['OPENAI_API_KEY']})
    with urllib.request.urlopen(request,timeout=100) as response:
        result=json.load(response)
    text='\n'.join(c['text'] for o in result['output'] for c in o.get('content',[]) if c['type']=='output_text')
    if not text:
        raise ValueError('模型未返回文本')
    return text

def origin(items,path,template):
    import originpro as op
    if Path(path).exists():
        raise ValueError('请使用新的工程名，避免覆盖')
    if not op.oext:
        raise ValueError('需由外部 Python 启动独立 Origin')
    op.set_show(True)
    w=op.new_sheet('w',lname='EchemLab')
    w.cols=2*len(items)
    g=op.new_graph(template=template or 'line')
    layer=g[0]
    for i,(r,d) in enumerate(items):
        x,y,points=xy(d)
        for j,axis in enumerate((x,y)):
            name,unit=axis.rsplit(' (',1)
            w.from_list(2*i+j,[p[j] for p in points],lname=name,units=unit[:-1],
                        comments=r['name'],axis='XY'[j])
        curve=layer.add_plot(w,2*i+1,2*i,type='l')
        if not template:
            curve.color=['#0072B2','#D55E00','#009E73','#CC79A7','#222222'][i%5]
            curve.set_float('width',1.5)
    layer.rescale()
    layer.axis('x').title=x
    layer.axis('y').title=y
    layer.labtalk('legend -r;')
    if not op.save(str(path)):
        raise RuntimeError('请在 Origin 窗口手动另存工程')

