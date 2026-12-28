"""EchemLab desktop typography and flat, scale-aware ttk controls."""
import os
import tkinter as tk
from tkinter import font, ttk
from math import hypot

ACC='#4058d7'
INK='#18243d'
MUTE='#586981'
BG='#f2f5fa'
WHITE='#ffffff'
SIDE='#f8faff'
FONT='Noto Sans SC'
MEDIUM='Noto Sans SC Medium'
LATIN='Segoe UI Variable Text'
SCALE=1

def enable_dpi():
    # The window is created by pythonw, not the launcher. Set DPI before Tk().
    if os.name=='nt':
        import ctypes as ct
        user=ct.windll.user32
        try:
            user.SetProcessDpiAwarenessContext(ct.c_void_p(-2))
            user.SetThreadDpiAwarenessContext(ct.c_void_p(-2))
        except AttributeError:
            user.SetProcessDPIAware()

def px(n):
    return max(1,round(n*SCALE))

def face(size=10,medium=False):
    return (MEDIUM if medium else FONT,-px({9:12.5,10:14,11:15,12:17,13:18}.get(size,size*1.33)))

def init(root):
    global SCALE,FONT,MEDIUM,LATIN
    SCALE=max(1,round(root.winfo_fpixels('1i')/96*8)/8)
    installed=set(font.families(root))
    FONT=next((f for f in ('Noto Sans SC','Source Han Sans SC','Microsoft YaHei UI','微软雅黑') if f in installed),'TkDefaultFont')
    MEDIUM='Noto Sans SC Medium' if 'Noto Sans SC Medium' in installed else FONT
    if LATIN not in installed:
        LATIN='Segoe UI'
    root.option_add('*Font',face())
    for name in ('TkDefaultFont','TkTextFont','TkMenuFont','TkHeadingFont'):
        font.nametofont(name,root=root).configure(family=FONT,size=-px(14),weight='normal')
    root.tiles={}
    style=ttk.Style(root)
    style.theme_use('default')
    style.configure('.',font=face(),background=WHITE,foreground=INK,borderwidth=0,relief='flat')
    style.layout('Treeview',[('Treeview.treearea',{'sticky':'nswe'})])
    style.layout('Treeview.Heading',[
        ('Treeheading.cell',{'sticky':'nswe'}),
        ('Treeheading.padding',{'sticky':'nswe','children':[('Treeheading.text',{'sticky':'we'})]})])
    style.configure('Treeview',rowheight=px(37),fieldbackground=WHITE,background=WHITE,foreground=INK)
    style.configure('Nav.Treeview',rowheight=px(39),indent=px(17),background=SIDE,fieldbackground=SIDE)
    style.configure('Treeview.Heading',background='#f4f7fc',foreground=MUTE,
                    font=face(9,True),padding=(px(8),px(8)))
    style.map('Treeview',background=[('selected','#e8eeff')],foreground=[('selected','#2f48bc')])
    style.map('Treeview.Heading',background=[('active','#eaf0fb')])
    style.configure('TNotebook',background=WHITE,tabmargins=0,tabposition='nw')
    style.layout('TNotebook',[('Notebook.client',{'sticky':'nswe'})])
    # Three-slice underline: the tab has no native raised border or focus rectangle.
    strips=[]
    for color in ['#e8ecf4',ACC,'#96a7dc']:
        im=tk.PhotoImage(master=root,width=4,height=8)
        im.put(WHITE,to=(0,0,4,8))
        im.put(color,to=(0,8-(px(2) if color==ACC else 1),4,8))
        strips.append(im)
    root.strips=strips
    style.element_create('Line.tab','image',strips[0],('selected',strips[1]),('active',strips[2]),
                         border=(0,0,0,6),sticky='nswe')
    style.layout('TNotebook.Tab',[('Line.tab',{'sticky':'nswe','children':[
        ('Notebook.padding',{'sticky':'nswe','children':[('Notebook.label',{'sticky':''})]})]})])
    style.configure('TNotebook.Tab',padding=(px(15),px(7)),foreground=MUTE,font=face(10))
    style.map('TNotebook.Tab',foreground=[('selected',ACC),('active',INK)],expand=[('selected',(0,0,0,0))])
    style.layout('Vertical.TScrollbar',[('Vertical.Scrollbar.trough',{'sticky':'ns','children':[
        ('Vertical.Scrollbar.thumb',{'sticky':'nswe'})]})])
    style.configure('Vertical.TScrollbar',width=px(6),arrowsize=px(6),background='#ced7e6',
                    troughcolor='#f7f9fd',gripcount=0,borderwidth=0,relief='flat')
    style.map('Vertical.TScrollbar',background=[('active','#a7b5d1')])
    style.configure('TEntry',padding=(px(9),px(5)),fieldbackground='#f1f4fa',foreground=INK,
                    selectbackground=ACC,selectforeground=WHITE,insertcolor=ACC)
    fields=[]
    for fill,border in [('#f1f4fa','#f1f4fa'),('#f5f8ff','#99aee9')]:
        im=tk.PhotoImage(master=root,width=8,height=8)
        im.put(border,to=(0,0,8,8))
        im.put(fill,to=(1,1,7,7))
        fields.append(im)
    root.fields_skin=fields
    style.element_create('Soft.field','image',fields[0],('focus',fields[1]),border=2,sticky='nswe')
    style.layout('TEntry',[('Soft.field',{'sticky':'nswe','children':[
        ('Entry.padding',{'sticky':'nswe','children':[('Entry.textarea',{'sticky':'nswe'})]})]})])
    style.map('TEntry',fieldbackground=[('focus','#f5f8ff')])
    style.configure('TCombobox',padding=px(5),arrowsize=px(12))

def scrollbar(parent,tree):
    bar=ttk.Scrollbar(parent,command=tree.yview)
    # Reserve a narrow gutter only when scrolling is possible.
    def on_scroll(lo,hi):
        bar.set(lo,hi)
        if float(lo)<=0 and float(hi)>=1:
            bar.pack_forget()
        elif not bar.winfo_manager():
            bar.pack(before=tree,side='right',fill='y')
    tree.config(yscrollcommand=on_scroll)
    return bar

def label(parent,text,size=10,bg=WHITE,fg=INK,bold=False,**kw):
    return tk.Label(parent,text=text,font=face(size,bold),bg=bg,fg=fg,bd=0,**kw)

def row(p,bg=WHITE,**kw):
    a=tk.Frame(p,bg=bg,height=kw.pop('height',0))
    a.pack(fill='x',**kw)
    return a

def rounded(root,w,h,fill,bg):
    """Rasterize only the anti-aliased corners. Cache by theme and dimensions."""
    key=(w,h,fill,bg)
    if key in root.tiles:
        return root.tiles[key]
    im=tk.PhotoImage(master=root,width=w,height=h)
    im.put(fill,to=(0,0,w,h))
    r=min(px(8),h//2,w//2)
    fg,back=([int(c[i:i+2],16) for i in (1,3,5)] for c in (fill,bg))
    grid=[]
    for y in range(r):
        line=[]
        for x in range(r):
            a=max(0,min(1,r+.5-hypot(r-x-.5,r-y-.5)))
            line.append('#%02x%02x%02x'%tuple(round(f*a+b*(1-a)) for f,b in zip(fg,back)))
        grid.append(line)
    for x,dx in [(0,1),(w-r,-1)]:
        for y,dy in [(0,1),(h-r,-1)]:
            im.put(' '.join('{'+' '.join(line[::dx])+'}' for line in grid[::dy]),to=(x,y))
    root.tiles[key]=im
    return im

def btn(p,text,cmd,primary=False,right=False):
    root=p.winfo_toplevel()
    if not hasattr(root,'tiles'):
        root.tiles={}
    ft=font.Font(root=root,font=face(10,primary))
    w=ft.measure(text)+px(24)
    h=max(px(34),ft.metrics('linespace')+px(9))
    bg=p.cget('bg')
    b=tk.Canvas(p,width=w,height=h,bd=0,highlightthickness=0,bg=bg,cursor='hand2',takefocus=1)
    idle=ACC if primary else '#eff3fa' if bg==WHITE else '#e8edf7'
    hover='#3144ba' if primary else '#dce6fc'
    tiles=[rounded(root,w,h,c,bg) for c in (idle,hover)]
    b.create_image(0,0,image=tiles[0],anchor='nw',tags='surface')
    b.create_text(w//2,h//2,text=text,font=ft,fill=WHITE if primary else '#364966')
    b.ft=ft
    for event,i in [('Enter',1),('Leave',0),('FocusIn',1),('FocusOut',0)]:
        b.bind('<'+event+'>',lambda e,n=i:b.itemconfigure('surface',image=tiles[n]))
    b.bind('<ButtonRelease-1>',lambda e:cmd() if 0<=e.x<w and 0<=e.y<h else None)
    b.bind('<Return>',lambda e:cmd())
    b.bind('<space>',lambda e:cmd())
    b.pack(side='right' if right else 'left',padx=px(3))
    return b

