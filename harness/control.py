"""Positive controls for the open check.
1. Watcher self-test: a dialog we open on purpose must be seen and dismissed.
2. Deliberately broken files: what does Hangul report through automation?"""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from hwpsess import Session, DialogWatch

s = Session()
try:
    s.hwp.SetMessageBoxMode(0)
    w = DialogWatch(s.pid, s.main_hwnds); w.start()
    t0 = time.time()
    try:
        r = s.guarded(lambda: s.hwp.HAction.Run("AboutBox"), 15)
        print("AboutBox returned", r, round(time.time() - t0, 1), "s")
    except Exception as exc:
        print("AboutBox error", repr(exc))
    time.sleep(0.5); w.stop(); w.join(2)
    print("watcher saw:", [(d.get("class"), d.get("title"), d.get("texts", [])[:3]) for d in w.seen])
finally:
    s.close_doc(); s.quit()

for f in sys.argv[1:]:
    s = Session()
    try:
        info = s.open_checked(Path(f), Path("outputs/_control/shots").resolve())
        print(Path(f).name, {k: info.get(k) for k in ("opened", "pages", "open_s", "error")})
        for d in info["dialogs"]:
            print("   dialog:", d)
        if info.get("opened"):
            print("   chars:", len(s.text()))
    finally:
        s.close_doc(); s.quit()
