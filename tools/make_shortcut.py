# -*- coding: utf-8 -*-
"""生成并校验桌面「AI 代理工坊.lnk」快捷方式，兼容旧「Proxy Console.lnk」，清理更旧名称。"""
import ctypes
import os
import shutil

import pythoncom
from win32com.shell import shell

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
DATA = os.path.join(APP, "data")
os.makedirs(DATA, exist_ok=True)

PYW = r"E:\Environment\Python310\pythonw.exe"
if not os.path.isfile(PYW):
    PYW = r"E:\Environment\Python310\python.exe"
MAIN = os.path.join(APP, "src", "main.py")
ICON = os.path.join(APP, "assets", "icon.ico")
DESKTOP = os.path.join(os.path.expanduser("~"), "Desktop")
OLD_NAMES = ("网络代理控制台.lnk", "Antigravity 免TUN代理.lnk")
LNK = os.path.join(DESKTOP, "AI 代理工坊.lnk")
LEGACY_LNK = os.path.join(DESKTOP, "Proxy Console.lnk")


def _notify_shell(deleted_paths=(), created_path=""):
    try:
        shell32 = ctypes.windll.shell32
        SHCNE_CREATE = 0x00000002
        SHCNE_DELETE = 0x00000004
        SHCNE_UPDATEITEM = 0x00002000
        SHCNE_UPDATEDIR = 0x00001000
        SHCNE_ASSOCCHANGED = 0x08000000
        SHCNF_PATHW = 0x0005
        SHCNF_IDLIST = 0x0000
        SHCNF_FLUSH = 0x1000
        for p in deleted_paths:
            shell32.SHChangeNotify(SHCNE_DELETE, SHCNF_PATHW | SHCNF_FLUSH, ctypes.c_wchar_p(p), None)
        if created_path:
            shell32.SHChangeNotify(SHCNE_CREATE, SHCNF_PATHW | SHCNF_FLUSH, ctypes.c_wchar_p(created_path), None)
            shell32.SHChangeNotify(SHCNE_UPDATEITEM, SHCNF_PATHW | SHCNF_FLUSH, ctypes.c_wchar_p(created_path), None)
        shell32.SHChangeNotify(SHCNE_UPDATEDIR, SHCNF_PATHW | SHCNF_FLUSH, ctypes.c_wchar_p(DESKTOP), None)
        shell32.SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST | SHCNF_FLUSH, None, None)
    except Exception:
        pass


removed = []
for old_name in OLD_NAMES:
    old_path = os.path.join(DESKTOP, old_name)
    if os.path.exists(old_path):
        shutil.copy2(old_path, os.path.join(DATA, old_name + ".bak"))
        if not os.path.exists(LNK):
            os.replace(old_path, LNK)
        else:
            os.remove(old_path)
        removed.append(old_path)

if os.path.exists(LNK):
    shutil.copy2(LNK, os.path.join(DATA, "Proxy Console.lnk.bak"))

pythoncom.CoInitialize()
try:
    link = pythoncom.CoCreateInstance(
        shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLinkW)
    link.SetPath(PYW)
    link.SetArguments('"%s"' % MAIN)
    link.SetWorkingDirectory(APP)
    link.SetIconLocation(ICON, 0)
    link.SetDescription("AI 代理工坊 · 通用 AI 代理网络测试与修改")
    link.SetShowCmd(1)
    link.QueryInterface(pythoncom.IID_IPersistFile).Save(LNK, 0)
    # 同步刷新旧名快捷方式，避免桌面残留指向旧体验
    if os.path.exists(LEGACY_LNK) or True:
        link.QueryInterface(pythoncom.IID_IPersistFile).Save(LEGACY_LNK, 0)
finally:
    pythoncom.CoUninitialize()

_notify_shell(removed, LNK)

pythoncom.CoInitialize()
try:
    check = pythoncom.CoCreateInstance(
        shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLinkW)
    check.QueryInterface(pythoncom.IID_IPersistFile).Load(LNK)
    print("Shortcut:", LNK)
    print("Target  :", check.GetPath(0)[0])
    print("Args    :", check.GetArguments())
    print("WorkDir :", check.GetWorkingDirectory())
    print("Icon    :", check.GetIconLocation())
finally:
    pythoncom.CoUninitialize()
