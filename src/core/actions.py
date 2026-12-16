# -*- coding: utf-8 -*-
"""修复与启动动作：一律幂等、可逆、写前备份。"""
from concurrent.futures import ThreadPoolExecutor
import ctypes
import os
import re
import shutil
import subprocess
import time
import winreg

from . import checks, clash_api, override, paths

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


def write_config_yaml(port=None, ipv6=None, mode=None, target_path=None):
    """只改目标行，保留其余内容。返回 (changed, message)。"""
    yaml_path = target_path or paths.CONFIG_YAML
    if not yaml_path or not os.path.isfile(yaml_path):
        return False, "找不到配置文件：%s" % yaml_path
    try:
        with open(yaml_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except Exception as exc:
        return False, "读取失败：%s" % exc
    changed = False
    for i, line in enumerate(lines):
        if port is not None and re.match(r"^mixed-port:\s*\d+", line):
            new_line = "mixed-port: %d\n" % int(port)
            if lines[i] != new_line:
                lines[i] = new_line
                changed = True
        elif ipv6 is not None and re.match(r"^ipv6:\s*(true|false)", line, re.I):
            new_line = "ipv6: %s\n" % ("true" if ipv6 else "false")
            if lines[i] != new_line:
                lines[i] = new_line
                changed = True
        elif mode is not None and re.match(r"^mode:\s*\S+", line, re.I):
            new_line = "mode: %s\n" % mode
            if lines[i] != new_line:
                lines[i] = new_line
                changed = True
    if not changed:
        return False, "无需修改"
    bak = backup(yaml_path)
    try:
        with open(yaml_path, "w", encoding="utf-8", newline="") as f:
            f.writelines(lines)
    except Exception as exc:
        return False, "写入失败：%s" % exc
    return True, "已写入 %s（备份 %s）" % (os.path.basename(yaml_path), os.path.basename(bak))


def set_clash_mode(mode):
    """切换 Clash 运行模式（rule / global），同步持久化文件并在规则模式下自动保障强制规则生效。"""
    mode = (mode or "rule").strip().lower()
    if mode not in ("rule", "global", "direct"):
        return False, "不支持的模式：%s" % mode
    logs = []
    ok = True
    try:
        clash_api.patch_configs({"mode": mode})
        logs.append("内核模式 → %s" % mode)
    except Exception as exc:
        return False, "切换内核模式失败：%s" % exc

    for p in (paths.CONFIG_YAML, paths.CLASH_YAML):
        if p and os.path.isfile(p):
            write_config_yaml(mode=mode, target_path=p)

    # 切到规则模式时，若内核里还没有生效的强制代理规则，自动注入并重载
    if mode == "rule":
        try:
            proxies_map = clash_api.proxies().get("proxies") or {}
            krules = clash_api.rules()
            st = override.inspect_status(kernel_ok=True, proxies_map=proxies_map, kernel_rules=krules)
            if st["settings"].get("enabled", True) and (not st["all_active"] or not st["script_managed"]):
                ov_ok, ov_logs = override.apply_override(st["settings"], reload_kernel=True)
                ok = ok and ov_ok
                logs.extend(ov_logs)
                clash_api.patch_configs({"mode": mode})
        except Exception as exc:
            logs.append("规则检查提示：%s" % exc)

    return ok, "；".join(logs)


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
    """只改 ProxyServer 与 ProxyEnable，绝不触碰用户的 ProxyOverride（代理绕过设置）。"""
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
    return True, ("系统代理已开启 → 127.0.0.1:%d（保留原有绕过列表）" % port) if enable else "系统代理已关闭"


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


def clear_env_vars():
    names = (
        "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
        "http_proxy", "https_proxy", "all_proxy", "no_proxy",
    )
    removed = 0
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE)
    except Exception as exc:
        return False, "打开 Environment 失败：%s" % exc
    try:
        for name in names:
            try:
                winreg.DeleteValue(key, name)
                removed += 1
            except FileNotFoundError:
                pass
    finally:
        winreg.CloseKey(key)
    _broadcast_env()
    return True, "已清理 %d 个代理环境变量" % removed


def switch_node(name):
    """多组同步切换节点：同时对齐 GLOBAL、当前订阅主策略组及 AI/Google 子策略组（不动直连/国内组）。"""
    logs = []
    try:
        proxies_map = clash_api.proxies().get("proxies") or {}
        routing = clash_api.detect_routing_groups(proxies_map)
        sync_groups = routing["sync_groups"]
    except Exception:
        proxies_map = {}
        sync_groups = ["GLOBAL"] + list(paths.GROUPS)

    switched = 0
    for group in sync_groups:
        info = proxies_map.get(group) or {}
        members = info.get("all") or []
        if members and name not in members:
            continue
        try:
            clash_api.select(group, name)
            logs.append("%s → %s" % (group, name))
            switched += 1
        except Exception as exc:
            if group == "GLOBAL":
                return False, "切换 GLOBAL 失败：%s" % exc
    if switched == 0:
        return False, "未找到包含节点「%s」的策略组" % name
    return True, "；".join(logs)


def test_nodes_batch(port, names):
    """对候选节点逐个进行真实延迟 + Google/Gemini 地区解锁实测，测完自动恢复原节点选择。"""
    if not names:
        return []

    # 1) 并发用内核 /delay 快速测真实连通延迟（不切全局出口）
    with ThreadPoolExecutor(max_workers=min(8, len(names))) as pool:
        delays = dict(pool.map(lambda n: (n, clash_api.proxy_delay(n, timeout_ms=4000)), names))

    # 2) 记录原策略组选择，准备逐个实测地区与 Gemini 可用性
    proxies_map = clash_api.proxies().get("proxies") or {}
    routing = clash_api.detect_routing_groups(proxies_map)
    sync_groups = routing["sync_groups"]
    saved = {}
    for g in sync_groups:
        now = (proxies_map.get(g) or {}).get("now")
        if now:
            saved[g] = now

    results = []
    try:
        for name in names:
            delay = delays.get(name)
            if delay is None:
                results.append((name, None, {
                    "ok": False, "gemini_restricted": False, "code": 0,
                    "redirect": "", "err": "节点超时", "detail": "节点不可达",
                }))
                continue

            for g in sync_groups:
                members = (proxies_map.get(g) or {}).get("all") or []
                if not members or name in members:
                    try:
                        clash_api.select(g, name)
                    except Exception:
                        pass
            res = checks.region_test(port, timeout=6)
            results.append((name, delay, res))
    finally:
        for g, orig in saved.items():
            try:
                clash_api.select(g, orig)
            except Exception:
                pass

    return results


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


def repair(port, do_port=True, do_ipv6=True, do_sysproxy=True, do_env=True, do_override=True):
    """把四路端口、IPv6 与全局强制代理覆写一键对齐修复。返回 (日志, 是否全部成功)。"""
    logs = []
    ok = True
    if do_override:
        try:
            ov_settings = override.load_override_settings()
            if ov_settings.get("enabled", True):
                ov_ok, ov_logs = override.apply_override(ov_settings, reload_kernel=True)
                ok = ok and ov_ok
                logs.extend(ov_logs)
        except Exception as exc:
            ok = False
            logs.append("全局覆写应用失败：%s" % exc)
    if do_port:
        try:
            clash_api.patch_configs({"mixed-port": int(port)})
            logs.append("内核 mixed-port → %d" % port)
        except Exception as exc:
            ok = False
            logs.append("内核端口修改失败：%s" % exc)
        _, msg = write_config_yaml(port=port)
        logs.append("config.yaml：" + msg)
        if paths.CLASH_YAML and os.path.isfile(paths.CLASH_YAML):
            write_config_yaml(port=port, target_path=paths.CLASH_YAML)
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
