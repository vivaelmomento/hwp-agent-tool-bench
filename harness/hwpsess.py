"""Hancom Hwp 2024 automation session for the tool bench.

Safety rules:
- Hwp(new=True, visible=False); only the Hwp.exe PID started here is ever killed.
- Open checks run WITHOUT SetMessageBoxMode so that warning/recovery dialogs
  actually appear; a watchdog thread records their text and dismisses them.
- Every step has a timeout; on timeout only our own PID is killed.
"""
from __future__ import annotations

import ctypes
import gc
import json
import subprocess
import threading
import time
from pathlib import Path

import win32con
import win32gui
import win32process

# Window rectangles must be in physical pixels for dialog capture.
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

MSGBOX_AUTO = 0x2FFF1
OPEN_TIMEOUT_S = 90
STEP_TIMEOUT_S = 240
WATCH_INTERVAL_S = 0.25


def hwp_pids() -> set[int]:
    out = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq Hwp.exe", "/FO", "CSV", "/NH"],
        capture_output=True, text=True, encoding="cp949", errors="replace",
    ).stdout
    pids = set()
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) >= 2 and parts[0].lower().startswith("hwp.exe"):
            try:
                pids.add(int(parts[1]))
            except ValueError:
                pass
    return pids


def kill_pid(pid: int) -> None:
    subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)


def _window_texts(hwnd: int) -> list[str]:
    texts: list[str] = []

    def cb(child, _):
        t = win32gui.GetWindowText(child)
        if t and t.strip():
            texts.append(t.strip())
        return True

    try:
        win32gui.EnumChildWindows(hwnd, cb, None)
    except Exception:
        pass
    return texts


class DialogWatch(threading.Thread):
    """Records and dismisses dialogs owned by one Hwp.exe PID."""

    def __init__(self, pid: int, main_hwnds: set[int], shot_dir: Path | None = None):
        super().__init__(daemon=True)
        self.shot_dir = shot_dir
        self.pid = pid
        self.main_hwnds = main_hwnds
        self.seen: list[dict] = []
        self._stop = threading.Event()
        self._handled: dict[int, float] = {}

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        while not self._stop.is_set():
            try:
                self._scan()
            except Exception as exc:  # the watcher must never die silently
                self.seen.append({"watch_error": repr(exc)})
            time.sleep(WATCH_INTERVAL_S)

    def _screenshot(self, hwnd: int) -> str | None:
        """Hangul's message boxes are WPF windows without readable child text,
        so keep a picture of the dialog as evidence."""
        if not self.shot_dir:
            return None
        try:
            import win32ui
            from PIL import Image

            time.sleep(0.4)  # let the dialog finish painting
            l, t, r, b = win32gui.GetWindowRect(hwnd)
            w, h = r - l, b - t
            if w < 20 or h < 20:
                return None
            # PrintWindow copies the window's own content, so nothing else on
            # the user's screen ends up in the picture.
            hdc = win32gui.GetWindowDC(hwnd)
            src = win32ui.CreateDCFromHandle(hdc)
            mem = src.CreateCompatibleDC()
            bmp = win32ui.CreateBitmap()
            bmp.CreateCompatibleBitmap(src, w, h)
            mem.SelectObject(bmp)
            ctypes.windll.user32.PrintWindow(hwnd, mem.GetSafeHdc(), 2)
            info = bmp.GetInfo()
            img = Image.frombuffer("RGB", (info["bmWidth"], info["bmHeight"]),
                                   bmp.GetBitmapBits(True), "raw", "BGRX", 0, 1)
            self.shot_dir.mkdir(parents=True, exist_ok=True)
            path = self.shot_dir / f"dialog_{int(time.time() * 1000)}.png"
            img.save(path)
            win32gui.DeleteObject(bmp.GetHandle())
            mem.DeleteDC()
            src.DeleteDC()
            win32gui.ReleaseDC(hwnd, hdc)
            return str(path)
        except Exception as exc:
            return f"screenshot failed: {exc!r}"

    def _scan(self) -> None:
        found: list[int] = []

        def cb(hwnd, _):
            if not win32gui.IsWindowVisible(hwnd):
                return True
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid == self.pid and hwnd not in self.main_hwnds:
                found.append(hwnd)
            return True

        win32gui.EnumWindows(cb, None)
        now = time.time()
        for hwnd in found:
            last = self._handled.get(hwnd)
            if last and now - last < 1.5:
                continue
            cls = win32gui.GetClassName(hwnd)
            title = win32gui.GetWindowText(hwnd)
            texts = _window_texts(hwnd)
            if not last:
                entry = {"class": cls, "title": title, "texts": texts}
                shot = self._screenshot(hwnd)
                if shot:
                    entry["screenshot"] = shot
                self.seen.append(entry)
            self._handled[hwnd] = now
            # Dismiss with the default button; fall back to WM_CLOSE.
            win32gui.PostMessage(hwnd, win32con.WM_KEYDOWN, win32con.VK_RETURN, 0)
            win32gui.PostMessage(hwnd, win32con.WM_KEYUP, win32con.VK_RETURN, 0)
            if last:
                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)


class Session:
    def __init__(self):
        last: Exception | None = None
        for attempt in range(4):
            try:
                self._start()
                return
            except Exception as exc:  # stale COM server from a session that just exited
                last = exc
                pid = getattr(self, "pid", None)
                if pid and pid in hwp_pids():
                    kill_pid(pid)
                time.sleep(2.0 + attempt)
        raise RuntimeError(f"cannot start Hwp: {last!r}")

    def _start(self) -> None:
        from pyhwpx import Hwp

        self.pid = None
        before = hwp_pids()
        self.hwp = Hwp(new=True, visible=False)
        deadline = time.time() + 20
        mine: set[int] = set()
        while time.time() < deadline and not mine:
            mine = hwp_pids() - before
            time.sleep(0.2)
        if len(mine) != 1:
            # Somebody else (the user) started Hangul in the same moment, so the PID
            # difference is ambiguous. Never kill by PID here: close our instance over
            # COM, otherwise a windowless "-Automation -Embedding" Hwp.exe is left behind
            # (seen on 2026-12-14). This branch was added after the runs and is untested.
            try:
                self.hwp.quit()
            except Exception:
                pass
            self.hwp = None
            gc.collect()
            raise RuntimeError(f"cannot identify own Hwp.exe pid: {mine}")
        self.pid = mine.pop()
        self.hwp.SetMessageBoxMode(MSGBOX_AUTO)  # also proves the COM link is alive
        self.main_hwnds = self._visible_windows()
        self.watch: DialogWatch | None = None

    def _visible_windows(self) -> set[int]:
        res: set[int] = set()

        def cb(hwnd, _):
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid == self.pid and win32gui.IsWindowVisible(hwnd):
                res.add(hwnd)
            return True

        win32gui.EnumWindows(cb, None)
        return res

    # -- guarded execution -------------------------------------------------
    def guarded(self, fn, timeout: float = STEP_TIMEOUT_S):
        """Runs fn on this thread; a timer kills our PID if it overruns."""
        fired = {"v": False}

        def boom():
            fired["v"] = True
            kill_pid(self.pid)

        timer = threading.Timer(timeout, boom)
        timer.start()
        try:
            return fn()
        finally:
            timer.cancel()
            if fired["v"]:
                raise TimeoutError(f"step exceeded {timeout}s; killed pid {self.pid}")

    # -- operations --------------------------------------------------------
    def open_checked(self, path: str | Path, shot_dir: Path | None = None) -> dict:
        """Opens a file with dialogs enabled and reports what appeared."""
        path = str(Path(path).resolve())
        self.hwp.SetMessageBoxMode(0)  # show dialogs as a user would see them
        watch = DialogWatch(self.pid, self.main_hwnds, shot_dir)
        watch.start()
        t0 = time.time()
        ok, err = None, None
        try:
            ok = self.guarded(lambda: self.hwp.open(path), OPEN_TIMEOUT_S)
        except Exception as exc:
            err = repr(exc)
        dt = time.time() - t0
        time.sleep(0.6)  # let late dialogs surface
        watch.stop()
        watch.join(2)
        res = {"opened": bool(ok), "open_s": round(dt, 2), "dialogs": watch.seen, "error": err}
        if ok:
            try:
                res["pages"] = int(self.hwp.PageCount)
            except Exception as exc:
                res["pages_error"] = repr(exc)
        try:
            self.hwp.SetMessageBoxMode(MSGBOX_AUTO)
        except Exception:
            pass
        return res

    def text(self) -> str:
        return self.guarded(lambda: self.hwp.get_text_file("UNICODE", "") or "")

    def save_pdf(self, out: str | Path) -> float:
        out = str(Path(out).resolve())
        t0 = time.time()
        self.guarded(lambda: self.hwp.save_as(out, format="PDF"))
        return round(time.time() - t0, 2)

    def save_as(self, out: str | Path, fmt: str = "HWP") -> None:
        out = str(Path(out).resolve())
        self.guarded(lambda: self.hwp.save_as(out, format=fmt))

    def close_doc(self) -> None:
        try:
            self.guarded(lambda: self.hwp.clear(1), 30)
        except Exception:
            pass

    def quit(self) -> None:
        try:
            self.hwp.SetMessageBoxMode(MSGBOX_AUTO)
            self.guarded(lambda: self.hwp.quit(), 20)
        except Exception:
            pass
        # A new COM instance requested while the old process is still exiting
        # attaches to the dying server ("개체가 서버에 연결되지 않았습니다"),
        # so wait until our PID is really gone.
        deadline = time.time() + 8
        while time.time() < deadline and self.pid in hwp_pids():
            time.sleep(0.25)
        if self.pid in hwp_pids():
            kill_pid(self.pid)
            time.sleep(0.5)
        # pyhwpx's Hwp.__del__ calls CoUninitialize(). If the old object is
        # collected after a new session exists, the new session's COM proxy is
        # cut off, so drop it now, before anything else is created.
        self.hwp = None
        gc.collect()
        time.sleep(0.5)


def dump_json(obj, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
