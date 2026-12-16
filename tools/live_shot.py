# -*- coding: utf-8 -*-
"""开发工具：启动真实窗口并截图（验证字体与配色）。不参与运行时。"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
PYW = r"E:\Environment\Python310\pythonw.exe"
PAGE = sys.argv[1] if len(sys.argv) > 1 else ""
OUT = os.path.join(APP, "data", "live_%s.png" % (PAGE or "overview"))

import win32gui  # noqa: E402
from PIL import ImageGrab  # noqa: E402

args = [PYW, os.path.join(APP, "src", "main.py")]
if PAGE:
    args += ["--page", PAGE]
proc = subprocess.Popen(args, cwd=APP)
hwnd = None
for _ in range(48):
    time.sleep(0.25)
    hwnd = win32gui.FindWindow(None, "Proxy Console")
    if hwnd:
        break

if not hwnd:
    proc.terminate()
    print("window not found")
    sys.exit(1)

time.sleep(2.5)
try:
    win32gui.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002)  # HWND_TOPMOST, NOMOVE|NOSIZE
    win32gui.SetForegroundWindow(hwnd)
except Exception:
    pass
time.sleep(0.8)
rect = win32gui.GetWindowRect(hwnd)
ImageGrab.grab(bbox=rect).save(OUT)
print("saved:", OUT, rect)
proc.terminate()
try:
    proc.wait(timeout=5)
except Exception:
    proc.kill()