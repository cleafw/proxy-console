# -*- coding: utf-8 -*-
"""修复与启动动作：一律幂等、可逆、写前备份。"""
import ctypes
import os
import re
import shutil
import subprocess
import time
import winreg

from . import clash_api, paths

INTERNET_SETTINGS = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
CREATE_NO_WINDOW = 0x08000000


def backup(path):
    if not path or not os.path.isfile(path):
        return ""
    dst = "%s.bak.GUI-%s" % (path, time.strftime("%Y%m%d-%H%M%S"))
    try:
        shutil.copy2(path, dst)
        return dst
    except Exception:
        return ""


def write_config_yaml(port=None, ipv6=None):
    """只改目标行，保留其余内容。返回 (changed, message)。"""
    if not os.path.isfile(paths.CONFIG_YAML):
        return False, "找不到 config.yaml：%s" % paths.CONFIG_YAML
    try:
        with open(paths.CONFIG_YAML, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except Exception as exc:
        return False, "读取失败：%s" % exc
    changed = False
    for i, line in enumerate(lines):
        if port is not None and re.match(r"^mixed-port:\s*\d+", line):
            lines[i] = "mixed-port: %d\n" % port
            changed = True
        elif ipv6 is not None and re.match(r"^ipv6:\s*(true|false)", line, re.I):
            lines[i] = "ipv6: %s\n" % ("true" if ipv6 else "false")
            changed = True
    if not changed:
        return False, "无需修改"
    bak = backup(paths.CONFIG_YAML)
    try:
        with open(paths.CONFIG_YAML, "w", encoding="utf-8", newline="") as f:
            f.writelines(lines)
    except Exception as exc:
        return False, "写入失败：%s" % exc
    return True, "已写入 config.yaml（备份 %s）" % os.path.basename(bak)


def _wininet_refresh():
    try:
        wininet = ctypes.windll.wininet
        wininet.InternetSetOptionW.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong]
        wininet.InternetSetOptionW(None, 39, None, 0)  # INTERNET_OPTION_SETTINGS_CHANGED
        wininet.InternetSetOptionW(None, 37, None, 0)  # INTERNET_OPTION_REFRESH
    except Exception:
        pass


def _broadcast_env():
    try:
        user32 = ctypes.windll.user32
        user32.SendMessageTimeoutW.argtypes = [
            ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_wchar_p,
            ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_size_t)]
        result = ctypes.c_size_t()
        user32.SendMessageTimeoutW(ctypes.c_void_p(0xFFFF), 0x001A, 0,
                                   "Environment", 0x0002, 5000, ctypes.byref(result))
    except Exception:
        pass


def set_system_proxy(enable, port):
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, INTERNET_SETTINGS, 0,
                             winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE)
    except Exception as exc:
        return False, "打开注册表失败：%s" % exc
    try:
        if enable:
            winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, "127.0.0.1:%d" % port)
            winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 1)
        else:
            winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 0)
    finally:
        winreg.CloseKey(key)
    _wininet_refresh()
    return True, ("系统代理已开启 → 127.0.0.1:%d" % port) if enable else "系统代理已关闭"


def set_env_vars(port):
    values = {
        "HTTP_PROXY": "http://127.0.0.1:%d" % port,
        "HTTPS_PROXY": "http://127.0.0.1:%d" % port,
        "ALL_PROXY": "socks5://127.0.0.1:%d" % port,
        "NO_PROXY": paths.NO_PROXY,
    }
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE)
    except Exception as exc:
        return False, "打开 Environment 失败：%s" % exc
    try:
        for name, value in values.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
            winreg.SetValueEx(key, name.lower(), 0, winreg.REG_SZ, value)
    finally:
        winreg.CloseKey(key)
    _broadcast_env()
    return True, "已写入 8 个代理变量并广播刷新"


def switch_node(name):
    logs = []
    try:
        clash_api.select("GLOBAL", name)
        logs.append("GLOBAL → %s" % name)
    except Exception as exc:
        return False, "切换 GLOBAL 失败：%s" % exc
    for group in paths.GROUPS:
        try:
            clash_api.select(group, name)
            logs.append("%s → %s" % (group, name))
        except Exception:
            pass
    return True, "；".join(logs)


def launch_antigravity(port, bypass=None, extra_args=None):
    exe = paths.ANTIGRAVITY_EXE
    if not os.path.isfile(exe):
        return False, "找不到 Antigravity：%s" % exe
    proxy = "http://127.0.0.1:%d" % port
    env = dict(os.environ)
    env.update({
        "HTTP_PROXY": proxy, "HTTPS_PROXY": proxy,
        "ALL_PROXY": "socks5://127.0.0.1:%d" % port,
        "NO_PROXY": paths.NO_PROXY,
        "http_proxy": proxy, "https_proxy": proxy,
        "all_proxy": "socks5://127.0.0.1:%d" % port,
        "no_proxy": paths.NO_PROXY,
    })
    args = [exe, "--proxy-server=" + proxy,
            "--proxy-bypass-list=" + (bypass or paths.DEFAULT_BYPASS)]
    args.extend(extra_args or ["--disable-quic"])
    try:
        subprocess.Popen(args, env=env, cwd=os.path.dirname(exe), close_fds=True)
    except Exception as exc:
        return False, "启动失败：%s" % exc
    return True, "已启动 Antigravity（代理 %s）" % proxy


def kill_antigravity():
    killed = 0
    for image in ("Antigravity.exe", "language_server.exe"):
        try:
            proc = subprocess.run(["taskkill", "/F", "/IM", image],
                                  capture_output=True, timeout=15,
                                  creationflags=CREATE_NO_WINDOW)
            if proc.returncode == 0:
                killed += 1
        except Exception:
            pass
    return killed > 0, "已结束相关进程（%d 类）" % killed


def repair(port, do_port=True, do_ipv6=True, do_sysproxy=True, do_env=True):
    """把四路状态对齐到目标端口。返回 (日志, 是否全部成功)。"""
    logs = []
    ok = True
    if do_port:
        try:
            clash_api.patch_configs({"mixed-port": int(port)})
            logs.append("内核 mixed-port → %d" % port)
        except Exception as exc:
            ok = False
            logs.append("内核端口修改失败：%s" % exc)
        _, msg = write_config_yaml(port=port)
        logs.append("config.yaml：" + msg)
    if do_ipv6:
        try:
            clash_api.patch_configs({"ipv6": False})
            logs.append("内核 ipv6 → false")
        except Exception as exc:
            ok = False
            logs.append("ipv6 修改失败：%s" % exc)
        _, msg = write_config_yaml(ipv6=False)
        logs.append("config.yaml ipv6：" + msg)
    if do_sysproxy:
        success, msg = set_system_proxy(True, port)
        ok = ok and success
        logs.append(msg)
    if do_env:
        success, msg = set_env_vars(port)
        ok = ok and success
        logs.append(msg)
    return logs, ok