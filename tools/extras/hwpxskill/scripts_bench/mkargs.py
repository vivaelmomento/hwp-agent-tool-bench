# Translate tasks.json C ops (top-level/nested table addresses, logical row/col) to edit_hwpx.py --cell args (flat document-order table index, colAddr = logical col)
import sys,json,zipfile
from lxml import etree
B='<BENCH>/'
NS={'hp':'http://www.hancom.co.kr/hwpml/2011/paragraph'}
root=etree.fromstring(zipfile.ZipFile(B+'inputs/C_rfp.hwpx').read('Contents/section0.xml'))
tables=root.xpath('.//hp:tbl',namespaces=NS)
top=[i for i,t in enumerate(tables) if not t.xpath('ancestor::hp:tbl',namespaces=NS)]
dump=json.load(open(B+'inputs/dump/C_rfp.tables.json',encoding='utf8'))['tables']
ops=json.load(open(B+'tasks/tasks.json',encoding='utf8'))['C']['ops']
def tc_at(tbl,r,c):
    for tc in tbl.xpath('./hp:tr/hp:tc',namespaces=NS):
        a=tc.find('hp:cellAddr',NS)
        if int(a.get('rowAddr'))==r and int(a.get('colAddr'))==c:return tc
out=[]
for op in ops:
    if op['op'] not in('set_cell','replace_in_cell'):continue
    flat=top[op['table']];cs=dump[op['table']]['cells']
    if op['nested']:
        n=op['nested'][0];tc=tc_at(tables[flat],n['row'],n['col'])
        inner=[t for t in tc.xpath('.//hp:tbl',namespaces=NS) if t.xpath('ancestor::hp:tbl[1]',namespaces=NS)[0] is tables[flat]]
        flat=tables.index(inner[n['index']])
        cs=[c for c in cs if c['row']==n['row'] and c['col']==n['col']][0]['nested'][n['index']]['cells']
    cur=[c for c in cs if c['row']==op['row'] and c['col']==op['col']][0]['text']
    if op['op']=='set_cell':val=op['value']
    else: val=cur.replace(op['find'],op['replace'],1)
    out.append({'table':flat,'row':op['row'],'col':op['col'],'value':val,'label':op['label'],'kind':op['op']})
json.dump(out,open(sys.argv[1],'w',encoding='utf8'),ensure_ascii=False,indent=1)
print(len(out),file=sys.stderr)
