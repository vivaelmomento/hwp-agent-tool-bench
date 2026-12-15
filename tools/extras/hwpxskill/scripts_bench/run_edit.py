import json,subprocess,sys,time,os
B='<BENCH>/tools/extras/hwpxskill/'
cells=[c for c in json.load(open(B+'work/cells_all.json',encoding='utf8')) if c['table']!=107]
args=[B+'.venv/Scripts/python.exe',B+'scripts/edit_hwpx.py',B+'work/C_rfp.hwpx','-o',sys.argv[1]]+sys.argv[2:]
for c in cells: args+=['--cell',f"{c['table']},{c['row']},{c['col']}={c['value']}"]
t=time.time();r=subprocess.run(args,capture_output=True,env={**os.environ,'PYTHONUTF8':'1'});print(round(time.time()-t,2),'s rc',r.returncode)
print(r.stdout.decode('utf8','replace')[-1500:]);print(r.stderr.decode('utf8','replace')[-1500:])
