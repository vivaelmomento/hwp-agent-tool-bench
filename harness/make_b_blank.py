"""Creates inputs/B_blank.hwp from inputs/B_answer.hwp by emptying the value
cells listed in tasks.json (Hangul find/replace, longest value first)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from hwpsess import Session, MSGBOX_AUTO

ROOT = Path(__file__).resolve().parent.parent
spec = json.loads((ROOT / "tasks" / "tasks.json").read_text(encoding="utf-8"))["B"]
values = sorted({op["value"] for op in spec["ops"] if op["op"] == "set_cell"}, key=len, reverse=True)
s = Session()
try:
    print(s.open_checked(ROOT / "inputs" / "B_answer.hwp"))
    s.hwp.SetMessageBoxMode(MSGBOX_AUTO)
    for v in values:
        print(repr(v[:30]), s.guarded(lambda: s.hwp.find_replace_all(v, "", SeveralWords=0), 30))
    print("mark", s.guarded(lambda: s.hwp.find_replace_all("소프트웨어개발 ( O )", "소프트웨어개발 (    )", SeveralWords=0), 30))
    s.save_as(ROOT / "inputs" / "B_blank.hwp", "HWP")
finally:
    s.close_doc(); s.quit()
