# -*- coding: utf-8 -*-
"""本机 Chrome 系浏览器：安装路径检测与进程是否在运行。"""
import os
import subprocess

# 常见安装路径（按优先级）
_INSTALL_CANDIDATES = [
    (r"%ProgramFiles%\Google\Chrome\Application\chrome.exe", "Chrome"),
    (r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe", "Chrome"),
    (r"%LocalAppData%\Google\Chrome\Application\chrome.exe", "Chrome"),
    (r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe", "Edge"),
    (r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe", "Edge"),
    (r"%LocalAppData%\Microsoft\Edge\Application\msedge.exe", "Edge"),
    (r"%ProgramFiles%\Chromium\Application\chrome.exe", "Chromium"),
    (r"%LocalAppData%\Chromium\Application\chrome.exe", "Chromium"),
]

_PROCESS_NAMES = ("chrome.exe", "msedge.exe", "chromium.exe", "chrome_proxy.exe")


def _expand(path):
    return os.path.expandvars(path)


def find_installed():
    """返回已安装的 [(name, path), ...]，去重。"""
    found = []
    seen = set()
    for raw, name in _INSTALL_CANDIDATES:
        path = _expand(raw)
        if not path or not os.path.isfile(path):
            continue
        key = os.path.normcase(path)
        if key in seen:
            continue
        seen.add(key)
        found.append({"name": name, "path": path})
    return found


def _running_process_names():
    """用 tasklist 查 Chrome 系进程名集合。"""
    names = set()
    try:
        out = subprocess.check_output(
            ["tasklist", "/FO", "CSV", "/NH"],
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=8,
        )
        text = out.decode("gbk", errors="ignore").lower()
    except Exception:
        return names
    for proc in _PROCESS_NAMES:
        if proc.lower() in text:
            names.add(proc.lower())
    return names


def detect():
    """
    返回:
      installed: bool
      running: bool
      browsers: [{name, path}, ...]
      running_names: [str, ...]
      status: "running" | "installed_not_running" | "not_installed"
      message: 中文短说明
    """
    browsers = find_installed()
    running_names = sorted(_running_process_names())
    installed = bool(browsers)
    running = bool(running_names)

    if running:
        status = "running"
        labels = ", ".join(sorted({b["name"] for b in browsers})) or "Chrome 系"
        message = "已检测到 Chrome 系浏览器在运行（%s）" % (
            ", ".join(n.replace(".exe", "") for n in running_names) or labels
        )
    elif installed:
        status = "installed_not_running"
        labels = ", ".join(b["name"] for b in browsers)
        message = "已安装 %s，但尚未启动。请先打开浏览器后再测网络/地区完整性。" % labels
    else:
        status = "not_installed"
        message = "未检测到 Chrome / Edge / Chromium 安装。可从 GitHub 下载 Chromium 构建。"

    return {
        "installed": installed,
        "running": running,
        "browsers": browsers,
        "running_names": running_names,
        "status": status,
        "message": message,
    }
