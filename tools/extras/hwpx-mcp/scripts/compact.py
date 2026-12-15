import json,sys
o=json.load(open(sys.argv[1],encoding='utf8'))
for s in o:
    if s['name']!='get_table': continue
    d=json.loads(s['txt']); print('TABLE',s['args']['table_index'],d['rows'],d['cols'])
    for r,row in enumerate(d['data']):
        print(' r',r,[ (c['style'].get('colAddr'),c['style'].get('rowAddr'),c['style'].get('colSpan'),c['style'].get('rowSpan'),c['text'][:30]) for c in row])
