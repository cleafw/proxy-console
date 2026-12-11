# -*- coding: utf-8 -*-
"""把桌面「Antigravity 免TUN代理.lnk」指向 GUI，保留原图标。"""
import os
import shutil

import pythoncom
from win32com.shell import shell

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
PYW = r"E:\Environment\Python310\pythonw.exe"
if not os.path.isfile(PYW):
    PYW = r"E:\Environment\Python310\python.exe"
MAIN = os.path.join(APP, "src", "main.py")
ICON = os.path.join(APP, "assets", "icon.ico")
LNK = os.path.join(os.path.expanduser("~"), "Desktop", "网络代理控制台.lnk")

if os.path.exists(LNK):
    shutil.copy2(LNK, LNK + ".bak.ps1-launcher")

pythoncom.CoInitialize()
try:
    link = pythoncom.CoCreateInstance(
        shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLinkW)
    link.SetPath(PYW)
    link.SetArguments('"%s"' % MAIN)
    link.SetWorkingDirectory(APP)
    link.SetIconLocation(ICON, 0)
    link.SetDescription("网络代理控制台（GUI）")
    link.SetShowCmd(1)
    link.QueryInterface(pythoncom.IID_IPersistFile).Save(LNK, 0)
finally:
    pythoncom.CoUninitialize()

pythoncom.CoInitialize()
try:
    check = pythoncom.CoCreateInstance(
        shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLinkW)
    check.QueryInterface(pythoncom.IID_IPersistFile).Load(LNK)
    print("Target  :", check.GetPath(shell.SLGP_SHORTPATH)[0])
    print("Args    :", check.GetArguments())
    print("WorkDir :", check.GetWorkingDirectory())
    print("Icon    :", check.GetIconLocation())
finally:
    pythoncom.CoUninitialize()