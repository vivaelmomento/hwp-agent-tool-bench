# Build cells.json for fill_hwpx.py from tasks.json op addresses (maps top-level/nested table addresses to the skill's flattened document-order table index)
import sys,json,zipfile
sys.path.insert(0,'<BENCH>/tools/extras/hwpx-skill/scripts')
import fill_hwpx as F
B='<BENCH>/'
z=zipfile.ZipFile(B+'inputs/C_rfp.hwpx');xml=z.read('Contents/section0.xml').decode('utf8')
root=F.scan_xml(xml);reg=F.Registry(xml)
tables=list(F.descendants(root,'tbl'))
def has_tbl_anc(t):
    p=t.parent
    while p is not None:
        if p.name=='tbl':return True
        p=p.parent
    return False
top=[i for i,t in enumerate(tables) if not has_tbl_anc(t)]
print('flat tables',len(tables),'top',len(top),file=sys.stderr)
dump=json.load(open(B+'inputs/dump/C_rfp.tables.json',encoding='utf8'))['tables']
tasks=json.load(open(B+'tasks/tasks.json',encoding='utf8'))['C']['ops']
def phys(cells,row,col):
    rc=[c for c in cells if c['row']==row]
    for i,c in enumerate(rc):
        if c['col']==col:return i
    raise KeyError((row,col))
def flat_nested(tflat,r,c,idx):
    tbl=tables[tflat];rows=F.direct_children(tbl,'tr');tc=F.direct_children(rows[r],'tc')[c]
    inner=[t for t in tables if t is not tbl and any(a is tc for a in anc(t))]
    inner=[t for t in inner if nearest_tbl(t) is tbl]
    return tables.index(inner[idx])
def anc(t):
    p=t.parent
    while p is not None:
        yield p;p=p.parent
def nearest_tbl(t):
    p=t.parent
    while p is not None:
        if p.name=='tbl':return p
        p=p.parent
cells=[];skipped=[]
for op in tasks:
    if op['op']!='set_cell' and op['op']!='replace_in_cell':continue
    d=dump[op['table']];tflat=top[op['table']];cs=d['cells']
    ncur=None
    if op['nested']:
        n=op['nested'][0]
        # outer cell physical pos
        pc=phys(cs,n['row'],n['col'])
        tflat=flat_nested(tflat,[c for c in cs if c['row']==n['row']] and n['row'],pc,n['index'])
        # find nested dump
        outer=[c for c in cs if c['row']==n['row'] and c['col']==n['col']][0]
        cs=outer['nested'][n['index']]['cells']
    p=phys(cs,op['row'],op['col'])
    cur=[c for c in cs if c['row']==op['row'] and c['col']==op['col']][0]['text']
    if op['op']=='set_cell':
        cells.append({'table':tflat,'row':op['row'],'col':p,'value':op['value'],'_op':op['label']})
    else:
        if op['find'] not in cur: skipped.append((op['label'],'find not in dump text',cur)); continue
        cells.append({'table':tflat,'row':op['row'],'col':p,'value':cur.replace(op['find'],op['replace'],1),'_op':op['label'],'_cur':cur,'_replace':1})
json.dump(cells,open(sys.argv[1],'w',encoding='utf8'),ensure_ascii=False,indent=1)
for c in cells:print(c['table'],c['row'],c['col'],repr(c['value'])[:50],repr(c.get('_cur'))[:60],file=sys.stderr)
print('skipped',skipped,file=sys.stderr)
