"""待办浮窗。任务唯一来源为 --data 指定的Excel；JSON只保存窗口偏好和未提交编辑。"""
from pathlib import Path
import argparse,copy,json,os,sys,tkinter as tk
from tkinter import ttk,messagebox
from datetime import datetime
from store import Store,new_record,HEADERS,ConflictError,ValidationError,StoreError

APP=Path(__file__).resolve().parent
STATES=['进行','搁置','完成','取消'];CATEGORIES=['科研','教学','行政','其他']
def atomic_json(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,path)
def read_json(path):
    try:return json.loads(path.read_text(encoding='utf-8'))
    except (OSError,ValueError):return {}

class TodoApp:
    def __init__(self,root,data):
        self.root=root;self.path=Path(data).resolve();self.store=Store(self.path)
        self.config_path=self.path.with_suffix('.window.json');self.draft_path=self.path.with_suffix('.draft.json')
        self.cfg=read_json(self.config_path);self.records=[];self.revision=None;self.last_error='';self.editor=None
        self.state=self.cfg.get('state','进行');self.category=self.cfg.get('category','科研')
        if self.state not in STATES:self.state='进行'
        if self.category not in CATEGORIES:self.category='科研'
        root.title('待办清单')
        root.geometry(self.cfg.get('geometry','1050x700+120+100'));root.minsize(780,540)
        self.pin=tk.BooleanVar(value=bool(self.cfg.get('topmost',False)))
        self.theme=tk.StringVar(value=self.cfg.get('theme','浅色'))
        root.attributes('-topmost',self.pin.get());root.option_add('*Font',('Microsoft YaHei UI',10))
        self.style=ttk.Style(root);self.style.theme_use('clam')
        top=ttk.Frame(root,padding=(16,12));top.pack(fill='x')
        ttk.Label(top,text='待办清单',font=('Microsoft YaHei UI',17,'bold')).pack(side='left')
        ttk.Button(top,text='设置',command=self.settings).pack(side='right')
        ttk.Button(top,text='新增任务',command=lambda:self.edit()).pack(side='right',padx=8)
        ttk.Checkbutton(top,text='置顶',variable=self.pin,command=self.save_preferences).pack(side='right',padx=8)
        self.status_tabs=ttk.Frame(root,padding=(16,0));self.status_tabs.pack(fill='x')
        self.status_buttons={s:ttk.Button(self.status_tabs,command=lambda s=s:self.filter(s=s)) for s in STATES}
        for b in self.status_buttons.values():b.pack(side='left',fill='x',expand=True,padx=(0,6),ipady=7)
        self.category_tabs=ttk.Frame(root,padding=(16,10));self.category_tabs.pack(fill='x')
        self.category_buttons={s:ttk.Button(self.category_tabs,command=lambda s=s:self.filter(c=s)) for s in CATEGORIES}
        for b in self.category_buttons.values():b.pack(side='left',fill='x',expand=True,padx=(0,6),ipady=3)
        pane=ttk.Panedwindow(root,orient='vertical')
        listing=ttk.Frame(pane);listing.rowconfigure(0,weight=1);listing.columnconfigure(0,weight=1)
        self.tree=ttk.Treeview(listing,columns=('name','current','start','end'),show='headings',selectmode='browse',height=8)
        for k,t,w in [('name','名字',220),('current','当前任务',360),('start','开始时间',150),('end','结束时间',150)]:
            self.tree.heading(k,text=t);self.tree.column(k,width=w,minwidth=80,stretch=True)
        self.tree.grid(row=0,column=0,sticky='nsew');ys=ttk.Scrollbar(listing,orient='vertical',command=self.tree.yview);ys.grid(row=0,column=1,sticky='ns');self.tree.configure(yscrollcommand=ys.set)
        self.empty=ttk.Label(listing,text='此分类暂无任务。点击“新增任务”填写。',anchor='center');self.empty.place(relx=.5,rely=.5,anchor='center')
        self.tree.bind('<<TreeviewSelect>>',lambda e:self.show_detail());self.tree.bind('<Double-1>',lambda e:self.edit_selected());self.tree.bind('<Button-3>',self.context)
        pane.add(listing,weight=3)
        detail=ttk.Frame(pane,padding=(0,12));pane.add(detail,weight=2)
        self.detail_title=ttk.Label(detail,text='任务详情',font=('Microsoft YaHei UI',12,'bold'),wraplength=900);self.detail_title.pack(anchor='w')
        self.detail=tk.Text(detail,wrap='word',height=5,relief='flat',padx=10,pady=10);self.detail.pack(fill='both',expand=True,pady=(6,0));self.detail.configure(state='disabled')
        actions=ttk.Frame(root,padding=(16,0,16,8))
        ttk.Label(actions,text='移至').pack(side='left')
        for s in STATES:ttk.Button(actions,text=s,command=lambda s=s:self.quick('状态',s)).pack(side='left',padx=(6,0))
        ttk.Button(actions,text='编辑详情',command=self.edit_selected).pack(side='right')
        cat=ttk.Menubutton(actions,text='调整分类');cm=tk.Menu(cat,tearoff=False)
        for c in CATEGORIES:cm.add_command(label=c,command=lambda c=c:self.quick('分类',c))
        cat.configure(menu=cm);cat.pack(side='right',padx=8)
        self.info=tk.StringVar(value='正在读取Excel…');ttk.Label(root,textvariable=self.info,padding=(16,8),anchor='w',wraplength=950).pack(side='bottom',fill='x')
        actions.pack(side='bottom',fill='x')
        pane.pack(fill='both',expand=True,padx=16,pady=(0,8))
        def initialize_divider():
            # File loading can delay first mapping; wait for real client geometry.
            if pane.winfo_ismapped() and pane.winfo_height()>150:
                pane.sashpos(0,int(pane.winfo_height()*.48))
            else:root.after(100,initialize_divider)
        root.after(100,initialize_divider)
        root.protocol('WM_DELETE_WINDOW',self.close);self.apply_theme();self.poll()
        if self.draft_path.exists():root.after(300,self.restore_draft)

    def save_preferences(self):
        self.root.attributes('-topmost',self.pin.get())
        self.cfg={'geometry':self.root.geometry(),'topmost':self.pin.get(),'theme':self.theme.get(),'state':self.state,'category':self.category}
        try:atomic_json(self.config_path,self.cfg)
        except OSError as e:self.info.set('窗口偏好保存失败：'+str(e))

    def apply_theme(self):
        dark=self.theme.get()=='深色';bg='#202B3A' if dark else '#F4F6FA';fg='#EDF2F8' if dark else '#23324A';surface='#2B384A' if dark else '#FFFFFF'
        self.root.configure(bg=bg);self.style.configure('.',background=bg,foreground=fg,font=('Microsoft YaHei UI',10))
        self.style.configure('TButton',padding=7);self.style.configure('Selected.TButton',background='#315D91',foreground='#FFFFFF')
        self.style.map('Selected.TButton',background=[('active','#3D70AB')])
        self.style.configure('Treeview',background=surface,fieldbackground=surface,foreground=fg,rowheight=38)
        self.style.configure('Treeview.Heading',background=bg,foreground=fg,padding=8)
        self.style.map('Treeview',background=[('selected','#315D91')],foreground=[('selected','#FFFFFF')])
        self.detail.configure(bg=surface,fg=fg,insertbackground=fg);self.render()

    def filter(self,s=None,c=None):
        if s:self.state=s
        if c:self.category=c
        self.render();self.save_preferences()

    def render(self):
        for s,b in self.status_buttons.items():
            b.configure(text=f'{s}  {sum(r["状态"]==s for r in self.records)}',style='Selected.TButton' if s==self.state else 'TButton')
        for c,b in self.category_buttons.items():
            b.configure(text=f'{c}  {sum(r["状态"]==self.state and r["分类"]==c for r in self.records)}',style='Selected.TButton' if c==self.category else 'TButton')
        selected=self.tree.selection();selected=selected[0] if selected else None
        self.tree.delete(*self.tree.get_children())
        visible=[r for r in self.records if r['状态']==self.state and r['分类']==self.category]
        for r in visible:self.tree.insert('',tk.END,iid=r['ID'],values=tuple(r[k].replace('\n','  ') for k in ['名字','当前任务','开始时间','结束时间']))
        if selected and self.tree.exists(selected):self.tree.selection_set(selected)
        if visible:self.empty.place_forget()
        else:self.empty.place(relx=.5,rely=.5,anchor='center')
        self.show_detail()

    def selected(self):
        ids=self.tree.selection();return next((r for r in self.records if ids and r['ID']==ids[0]),None)

    def show_detail(self):
        r=self.selected();self.detail_title.configure(text=r['名字'] if r else '任务详情')
        text='选择一项任务查看当前任务、起止时间与注意事项。' if not r else f'{r["状态"]} / {r["分类"]}\n开始：{r["开始时间"] or "未填写"}    结束：{r["结束时间"] or "未填写"}\n\n当前任务\n{r["当前任务"] or "未填写"}\n\n注意事项\n{r["注意事项"] or "未填写"}'
        self.detail.configure(state='normal');self.detail.delete('1.0','end');self.detail.insert('1.0',text);self.detail.configure(state='disabled')

    def poll(self):
        try:
            rows,rev=self.store.load()
            if rev!=self.revision:self.records=rows;self.revision=rev;self.render()
            self.last_error='';self.info.set(f'已同步 Excel · 共 {len(rows)} 项 · {datetime.now():%H:%M:%S} · 每 2 秒读取外部修改')
        except Exception as e:
            self.last_error=str(e);self.info.set('Excel读取失败，保留上次显示：'+str(e))
        self.root.after(2000,self.poll)

    def commit(self,rows,revision):
        newrev=self.store.save(rows,revision);self.records,self.revision=self.store.load();self.render()
        self.info.set('已写入 Excel · '+datetime.now().strftime('%H:%M:%S'));return newrev

    def quick(self,key,value):
        r=self.selected()
        if not r:return
        desired=dict(r);desired[key]=value
        rows=[desired if x['ID']==r['ID'] else dict(x) for x in self.records]
        try:
            self.commit(rows,self.revision);self.filter(s=desired['状态'],c=desired['分类']);self.tree.selection_set(desired['ID'])
        except Exception as e:
            self.keep_draft(desired,self.revision,False);messagebox.showerror('未保存',str(e)+'\n本次修改已保留为草稿。',parent=self.root);self.edit(desired,False,self.revision)

    def context(self,event):
        iid=self.tree.identify_row(event.y)
        if iid:self.tree.selection_set(iid)
        m=tk.Menu(self.root,tearoff=False);m.add_command(label='编辑详情',command=self.edit_selected)
        sm=tk.Menu(m,tearoff=False)
        for s in STATES:sm.add_command(label=s,command=lambda s=s:self.quick('状态',s))
        m.add_cascade(label='调整状态',menu=sm);cm=tk.Menu(m,tearoff=False)
        for c in CATEGORIES:cm.add_command(label=c,command=lambda c=c:self.quick('分类',c))
        m.add_cascade(label='调整分类',menu=cm);m.add_separator();m.add_command(label='切换主题',command=self.toggle_theme);m.add_command(label='删除任务…',command=self.delete)
        try:m.tk_popup(event.x_root,event.y_root)
        finally:m.grab_release()

    def toggle_theme(self):
        self.theme.set('浅色' if self.theme.get()=='深色' else '深色');self.apply_theme();self.save_preferences()

    def delete(self):
        r=self.selected()
        if not r:return
        if not messagebox.askyesno('删除任务',f'删除“{r["名字"]}”？保存前会保留Excel备份。',parent=self.root):return
        try:self.commit([x for x in self.records if x['ID']!=r['ID']],self.revision)
        except Exception as e:messagebox.showerror('未删除',str(e),parent=self.root)

    def edit_selected(self):
        r=self.selected()
        if r:self.edit(r)

    def keep_draft(self,record,revision,is_new):
        atomic_json(self.draft_path,{'record':record,'revision':revision,'is_new':is_new})

    def restore_draft(self):
        d=read_json(self.draft_path)
        if d and messagebox.askyesno('未提交草稿','发现上次未提交的编辑，是否继续？',parent=self.root):self.edit(d['record'],d.get('is_new',False),d.get('revision'))

    def edit(self,record=None,is_new=None,revision=None):
        if self.editor and self.editor.winfo_exists():self.editor.lift();return
        is_new=(record is None) if is_new is None else is_new
        if self.revision is None:messagebox.showerror('无法编辑','请先修复Excel读取错误。',parent=self.root);return
        record=copy.deepcopy(record or new_record(状态=self.state,分类=self.category))
        base_revision=self.revision if revision is None else revision
        dialog=tk.Toplevel(self.root);self.editor=dialog;dialog.title('新增任务' if is_new else '编辑任务');dialog.geometry('680x650');dialog.minsize(570,590);dialog.transient(self.root)
        body=ttk.Frame(dialog,padding=18);body.pack(fill='both',expand=True);body.columnconfigure(1,weight=1)
        fields={}
        for row,key in enumerate(HEADERS[1:]):
            ttk.Label(body,text=key).grid(row=row,column=0,sticky='nw',padx=(0,12),pady=7)
            if key in ('当前任务','注意事项'):
                widget=tk.Text(body,height=5,wrap='word',font=('Microsoft YaHei UI',11));widget.insert('1.0',record.get(key,''));widget.grid(row=row,column=1,sticky='nsew',pady=7);body.rowconfigure(row,weight=1)
            elif key in ('状态','分类'):
                widget=ttk.Combobox(body,values=STATES if key=='状态' else CATEGORIES,state='readonly');widget.set(record[key]);widget.grid(row=row,column=1,sticky='ew',pady=7)
            else:
                widget=ttk.Entry(body);widget.insert(0,record.get(key,''));widget.grid(row=row,column=1,sticky='ew',pady=7)
            fields[key]=widget
        ttk.Label(body,text='时间可留空，或填写 YYYY-MM-DD / YYYY-MM-DD HH:MM。').grid(row=7,column=0,columnspan=2,sticky='w',pady=6)
        feedback=tk.StringVar(value='');ttk.Label(body,textvariable=feedback,wraplength=600,foreground='#B23A32').grid(row=8,column=0,columnspan=2,sticky='w',pady=5)
        def values():return {'ID':record['ID'],**{k:(w.get('1.0','end-1c') if isinstance(w,tk.Text) else w.get()) for k,w in fields.items()}}
        def draft():
            try:self.keep_draft(values(),base_revision,is_new)
            except OSError as e:feedback.set('草稿保存失败：'+str(e))
        def save():
            desired=values();draft()
            try:
                latest,rev=self.store.load()
                if rev!=base_revision:raise ConflictError('Excel已有外部修改。请先读取最新版本，再决定保存；输入已保留。')
                if not is_new and not any(x['ID']==desired['ID'] for x in latest):raise ConflictError('该任务已从Excel删除。请关闭此编辑，按新增任务处理。')
                rows=latest+[desired] if is_new else [desired if x['ID']==desired['ID'] else x for x in latest]
                self.commit(rows,base_revision);self.filter(s=desired['状态'],c=desired['分类']);self.tree.selection_set(desired['ID']);self.show_detail()
                self.draft_path.unlink(missing_ok=True);dialog.destroy();self.editor=None
            except Exception as e:feedback.set('未保存：'+str(e));dialog.bell()
        def reload_base():
            nonlocal base_revision
            try:
                latest,rev=self.store.load()
                if not is_new:
                    current=next((x for x in latest if x['ID']==record['ID']),None)
                    if current is None:raise ConflictError('原任务已被删除，当前输入保留为草稿；请按新增任务处理。')
                    if not messagebox.askyesno('核对最新内容','Excel当前任务内容：\n'+ '\n'.join(f'{k}：{current[k]}' for k in HEADERS[1:])+'\n\n保留当前编辑框内容，并基于此最新版本保存？',parent=dialog):return
                base_revision=rev;self.records=latest;self.revision=rev;self.render();draft();feedback.set('已读取最新版本，编辑框内容保留；核对后点击保存。')
            except Exception as e:feedback.set(str(e))
        buttons=ttk.Frame(body);buttons.grid(row=9,column=0,columnspan=2,sticky='ew',pady=(8,0))
        ttk.Button(buttons,text='保存到 Excel',command=save).pack(side='right');ttk.Button(buttons,text='读取最新版本（保留输入）',command=reload_base).pack(side='left')
        def close_editor():draft();dialog.destroy();self.editor=None
        dialog.bind('<<SaveDraft>>',lambda e:draft())
        dialog.protocol('WM_DELETE_WINDOW',close_editor)
        def auto_draft():
            if dialog.winfo_exists():draft();dialog.after(1500,auto_draft)
        dialog.after(1500,auto_draft);fields['名字'].focus_set()

    def settings(self):
        w=tk.Toplevel(self.root);w.title('设置');w.geometry('570x410');w.minsize(570,390);w.transient(self.root)
        f=ttk.Frame(w,padding=20);f.pack(fill='both',expand=True)
        ttk.Label(f,text='唯一任务数据源',font=('Microsoft YaHei UI',11,'bold')).pack(anchor='w')
        ttk.Label(f,text=str(self.path),wraplength=520).pack(anchor='w',pady=(5,15))
        ttk.Button(f,text='打开 Excel',command=lambda:os.startfile(self.path)).pack(fill='x',pady=4)
        ttk.Button(f,text='新增任务',command=lambda:(w.destroy(),self.edit())).pack(fill='x',pady=4)
        ttk.Button(f,text='编辑选中任务',command=lambda:(w.destroy(),self.edit_selected())).pack(fill='x',pady=4)
        ttk.Button(f,text='切换浅色 / 深色主题',command=self.toggle_theme).pack(fill='x',pady=4)
        ttk.Label(f,text='外部增删改保存后自动刷新。ID须唯一且保持不变。\nExcel打开时请先保存并关闭，再从浮窗写入。',wraplength=520).pack(anchor='w',pady=12)

    def close(self):
        if self.editor and self.editor.winfo_exists():
            if not messagebox.askyesno('退出','编辑框内容将保留为未提交草稿。退出待办清单？',parent=self.root):return
            self.editor.event_generate('<<SaveDraft>>')
        self.save_preferences();self.root.destroy()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--data',default=str(APP/'tasks.xlsx'));args=parser.parse_args()
    root=tk.Tk();app=TodoApp(root,args.data);root.mainloop()
if __name__=='__main__':
    try:main()
    except Exception:
        import traceback
        (APP/'error.log').write_text(traceback.format_exc(),encoding='utf-8');raise
