"""Run with Python 3 on Windows. Switch to Notepad and try typing for 30 seconds.
Only aggregate counts are printed. No keys, titles, text or files are read.
"""
import ctypes as c
import time
from collections import Counter


def changes(samples):
    counts = Counter()
    last = None
    for window, layout, mode in samples:
        counts["samples"] += 1
        if not window or not layout:
            last = None
            counts["missing target"] += 1
            continue
        if mode is None:
            counts["unavailable IME mode"] += 1
        if last:
            old_window, old_layout, old_mode = last
            if window != old_window:
                counts["focus changes"] += 1
            elif layout != old_layout:
                counts["same-window layout changes"] += 1
            elif None not in (old_mode, mode) and old_mode != mode:
                counts["same-layout native mode changes"] += 1
        last = window, layout, mode
    return counts


def sample_windows(seconds):
    from ctypes import wintypes as w

    class GuiThreadInfo(c.Structure):
        _fields_ = [("size", w.DWORD), ("flags", w.DWORD),
                    ("active", w.HWND), ("focus", w.HWND),
                    ("other", w.HWND * 4), ("caret", w.RECT)]

    user = c.WinDLL("user32")
    imm = c.WinDLL("imm32")

    def api(fn, result, *args):
        fn.restype = result
        fn.argtypes = args
        return fn

    info = api(user.GetGUIThreadInfo, w.BOOL, w.DWORD, c.POINTER(GuiThreadInfo))
    thread = api(user.GetWindowThreadProcessId, w.DWORD, w.HWND, c.c_void_p)
    layout_of = api(user.GetKeyboardLayout, w.HANDLE, w.DWORD)
    ime_of = api(imm.ImmGetDefaultIMEWnd, w.HWND, w.HWND)
    send = api(user.SendMessageTimeoutW, c.c_ssize_t, w.HWND, w.UINT, w.WPARAM,
               w.LPARAM, w.UINT, w.UINT, c.POINTER(c.c_size_t))

    def mode_of(hwnd):
        ime = ime_of(hwnd)
        if not ime:
            return None
        # WM_IME_CONTROL, IMC_GETOPENSTATUS and IMC_GETCONVERSIONMODE.
        # Never request a change. Stop on timeout or if the target exits.
        reply = c.c_size_t()
        for command in (5, 1):
            if not send(ime, 0x283, command, 0, 0x22, 30, c.byref(reply)):
                return None
            if command == 5 and not reply.value:
                return False
        return bool(reply.value & 1)

    end = time.monotonic() + seconds
    while time.monotonic() < end:
        gui = GuiThreadInfo()
        gui.size = c.sizeof(gui)
        hwnd = gui.focus if info(0, c.byref(gui)) else None
        tid = thread(hwnd, None) if hwnd else 0
        layout = layout_of(tid) if tid else None
        mode = mode_of(hwnd) if layout and layout & 0x3ff == 4 else None
        yield hwnd, layout, mode
        time.sleep(0.25)


if __name__ == "__main__":
    print("Switch to Notepad. Sampling in 5 seconds for 30 seconds.")
    time.sleep(5)
    result = changes(sample_windows(30))
    for label in ("samples", "missing target", "focus changes",
                  "same-window layout changes", "same-layout native mode changes",
                  "unavailable IME mode"):
        print(label, result[label])
    print("Unavailable includes non-Chinese layouts and unsupported IMEs.")
    print("Short transitions may be missed. Zero changes is inconclusive.")
