# -*- coding: utf-8 -*-
"""生成并校验桌面「Proxy Console.lnk」快捷方式，清理旧中文同名快捷方式。"""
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
OLD_LNK = os.path.join(DESKTOP, "网络代理控制台.lnk")
LNK = os.path.join(DESKTOP, "Proxy Console.lnk")

if os.path.exists(OLD_LNK):
    shutil.copy2(OLD_LNK, os.path.join(DATA, "网络代理控制台.lnk.bak"))
    os.remove(OLD_LNK)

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
    link.SetDescription("Proxy Console (Clash & Rule Override GUI)")
    link.SetShowCmd(1)
    link.QueryInterface(pythoncom.IID_IPersistFile).Save(LNK, 0)
finally:
    pythoncom.CoUninitialize()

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
