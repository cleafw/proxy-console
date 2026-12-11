# -*- coding: utf-8 -*-
"""只读检查：把分散在四处的状态汇总成 snapshot，并给出 issues。

四路端口：内核 /configs、config.yaml、WinINET 系统代理、HKCU 环境变量。
任何一路不一致都可能导致「系统代理开关变灰」或「应用连不上」。
"""
import os
import re
import subprocess
import winreg

from . import clash_api, paths

CREATE_NO_WINDOW = 0x08000000  # pythonw 下不加它会为每个 tasklist/curl 闪一个黑框


def _read_config_yaml():
    info = {"exists": os.path.isfile(paths.CONFIG_YAML), "port": None, "ipv6": None,
            "path": paths.CONFIG_YAML}
    if not info["exists"]:
        return info
    try:
        with open(paths.CONFIG_YAML, "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("mixed-port:"):
                    try:
                        info["port"] = int(line.split(":", 1)[1].strip())
                    except ValueError:
                        pass
                elif line.startswith("ipv6:"):
                    info["ipv6"] = line.split(":", 1)[1].strip().lower() == "true"
    except Exception:
        pass
    return info


def _read_verge_yaml_port():
    """仅作参考：2.5.10 起不再生效。"""
    path = os.path.join(paths.VERGE_DIR, "verge.yaml") if paths.VERGE_DIR else ""
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                m = re.match(r"^verge_mixed_port:\s*(\d+)", line)
                if m:
                    return int(m.group(1))
    except Exception:
        pass
    return None


def _system_proxy():
    out = {"enable": False, "server": "", "port": None}
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Internet Settings")
        try:
            enable = winreg.QueryValueEx(key, "ProxyEnable")[0]
        except FileNotFoundError:
            enable = 0
        try:
            server = winreg.QueryValueEx(key, "ProxyServer")[0] or ""
        except FileNotFoundError:
            server = ""
        winreg.CloseKey(key)
        out["enable"] = bool(enable)
        out["server"] = server
        m = re.match(r"^(?:http=)?127\.0\.0\.1:(\d+)$", server)
        if m:
            out["port"] = int(m.group(1))
    except Exception:
        pass
    return out


def _env_vars():
    out = {}
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment")
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"):
            try:
                out[name] = winreg.QueryValueEx(key, name)[0] or ""
            except FileNotFoundError:
                out[name] = ""
        winreg.CloseKey(key)
    except Exception:
        pass
    return out


def _env_port(value):
    m = re.search(r":(\d+)\s*$", value or "")
    return int(m.group(1)) if m else None


def _process_counts():
    counts = {"antigravity": 0, "language_server": 0}
    try:
        proc = subprocess.run(["tasklist", "/FO", "CSV", "/NH"],
                              capture_output=True, timeout=10,
                              creationflags=CREATE_NO_WINDOW)
        text = proc.stdout.decode("mbcs", errors="ignore").lower()
        counts["antigravity"] = text.count("antigravity.exe")
        counts["language_server"] = text.count("language_server.exe")
    except Exception:
        pass
    return counts


def region_test(port, timeout=10):
    """经代理访问 google.com：200 且不跳 .hk 视为合格。"""
    curl = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "curl.exe")
    if not os.path.isfile(curl):
        return {"ok": None, "code": 0, "redirect": "", "err": "未找到 curl.exe"}
    try:
        proc = subprocess.run(
            [curl, "-s", "-m", str(timeout), "-x", "http://127.0.0.1:%d" % port,
             "-o", "NUL", "-w", "%{http_code}|%{redirect_url}",
             "https://www.google.com"],
            capture_output=True, text=True, timeout=timeout + 5,
            creationflags=CREATE_NO_WINDOW)
        code_text, _, redirect = (proc.stdout or "").strip().partition("|")
        code = int(code_text) if code_text.isdigit() else 0
        return {"ok": code == 200, "code": code, "redirect": redirect, "err": ""}
    except Exception as exc:
        return {"ok": False, "code": 0, "redirect": "", "err": str(exc)}


def endpoint_test(port, url, timeout=10):
    curl = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "curl.exe")
    if not os.path.isfile(curl):
        return 0
    try:
        proc = subprocess.run(
            [curl, "-s", "-m", str(timeout), "-x", "http://127.0.0.1:%d" % port,
             "-o", "NUL", "-w", "%{http_code}", url],
            capture_output=True, text=True, timeout=timeout + 5,
            creationflags=CREATE_NO_WINDOW)
        text = (proc.stdout or "").strip()
        return int(text) if text.isdigit() else 0
    except Exception:
        return 0


def snapshot(deep=False):
    """汇总当前状态。deep=True 时额外做节点实测与端点探测（较慢）。"""
    snap = {
        "kernel": None,
        "config": _read_config_yaml(),
        "verge_port": _read_verge_yaml_port(),
        "sysproxy": _system_proxy(),
        "env": _env_vars(),
        "procs": _process_counts(),
        "region": None,
        "endpoints": {},
        "issues": [],
        "target": paths.DEFAULT_PORT,
    }
    try:
        cfg = clash_api.configs()
        now = clash_api.proxy("GLOBAL").get("now", "")
        snap["kernel"] = {
            "ok": True,
            "port": int(cfg.get("mixed-port") or 0),
            "mode": cfg.get("mode", ""),
            "ipv6": bool(cfg.get("ipv6")),
            "tun": bool((cfg.get("tun") or {}).get("enable")),
            "node": now,
        }
    except Exception as exc:
        snap["kernel"] = {"ok": False, "err": str(exc), "port": 0, "mode": "",
                          "ipv6": None, "tun": None, "node": ""}

    port = snap["kernel"]["port"] or paths.DEFAULT_PORT
    if deep and snap["kernel"]["ok"]:
        snap["region"] = region_test(port)
        for url in paths.VERIFY_URLS:
            snap["endpoints"][url] = endpoint_test(port, url)

    _evaluate(snap)
    return snap


def _issue(level, layer, msg, fix=""):
    return {"level": level, "layer": layer, "msg": msg, "fix": fix}


def _evaluate(snap):
    issues = snap["issues"]
    k = snap["kernel"]
    cfg = snap["config"]
    sysproxy = snap["sysproxy"]
    env = snap["env"]

    if not k["ok"]:
        issues.append(_issue("fail", "内核", "内核 API 不可达：%s" % k.get("err", ""),
                             "确认 Clash Verge 正在运行；必要时重启客户端"))
        return

    if k["port"] == 0:
        issues.append(_issue("fail", "内核", "内核未报告 mixed-port",
                             "在设置页重新应用端口"))

    # 1) 内核 vs config.yaml
    if cfg.get("port") and k["port"] != cfg["port"]:
        issues.append(_issue("fail", "端口", "内核 %d ≠ config.yaml %d" % (k["port"], cfg["port"]),
                             "一键修复：把内核与 config.yaml 对齐"))

    # 2) 内核 vs 系统代理
    if sysproxy["port"] and k["port"] != sysproxy["port"]:
        issues.append(_issue("fail", "端口", "内核 %d ≠ 系统代理 %d（这就是开关变灰的原因）"
                             % (k["port"], sysproxy["port"]),
                             "一键修复：同步系统代理端口"))
    elif not sysproxy["enable"]:
        issues.append(_issue("warn", "系统代理", "系统代理已关闭", "在设置页打开系统代理"))

    # 3) 内核 vs 环境变量
    env_port = _env_port(env.get("HTTP_PROXY"))
    if env_port and k["port"] != env_port:
        issues.append(_issue("fail", "端口", "内核 %d ≠ 环境变量 %d" % (k["port"], env_port),
                             "一键修复：重设 8 个环境变量"))
    elif not env_port:
        issues.append(_issue("warn", "环境变量", "HTTP_PROXY 未设置或格式异常",
                             "一键修复：写入代理环境变量"))

    # 4) ipv6 / TUN
    if k["ipv6"]:
        issues.append(_issue("warn", "ipv6", "内核 ipv6=true，Go 进程可能直连泄露本机 IP",
                             "一键修复：关闭 ipv6"))
    if k["tun"]:
        issues.append(_issue("warn", "TUN", "TUN 已开启，会与 UU 远程等 P2P 冲突",
                             "在 Clash Verge 关闭虚拟网卡模式"))

    # 5) 出口节点
    if snap.get("region") is not None:
        region = snap["region"]
        if region["ok"] is True:
            pass
        elif region["code"] in (301, 302, 303, 307, 308):
            issues.append(_issue("fail", "节点", "出口被判受限地区（跳转 %s）" % region["redirect"],
                                 "在节点页切换到实测合格的节点"))
        elif region["ok"] is False:
            issues.append(_issue("fail", "节点", "经代理访问 google.com 失败（%s）"
                                 % (region["err"] or "HTTP %s" % region["code"]),
                                 "检查节点是否可用，或一键修复端口后重试"))

    # 6) 进程
    if snap["procs"]["antigravity"] > 0 and snap["procs"]["language_server"] > 0:
        issues.append(_issue("info", "进程",
                             "Antigravity 正在运行（%d 个进程），新配置只在重启后生效"
                             % snap["procs"]["antigravity"],
                             "如需应用新配置，先退出再启动"))


def diagnose_items(snap):
    """把 snapshot 转成诊断页的逐项清单。"""
    items = []
    k = snap["kernel"]
    items.append(("内核 API", k["ok"], "端口 %s · %s" % (k.get("port"), k.get("mode")) if k["ok"] else k.get("err", "")))
    cfg = snap["config"]
    items.append(("config.yaml 端口", bool(cfg.get("port")), str(cfg.get("port")) if cfg.get("port") else "未读到"))
    items.append(("系统代理", snap["sysproxy"]["enable"], snap["sysproxy"]["server"] or "未设置"))
    env_port = _env_port(snap["env"].get("HTTP_PROXY"))
    items.append(("环境变量端口", bool(env_port), str(env_port) if env_port else "未设置"))
    items.append(("ipv6", not bool(k.get("ipv6")), "已关闭" if not k.get("ipv6") else "开启（有泄露风险）"))
    items.append(("TUN", not bool(k.get("tun")), "已关闭" if not k.get("tun") else "开启"))
    if snap.get("region") is not None:
        r = snap["region"]
        items.append(("出口地区", r["ok"] is True, "HTTP %s %s" % (r["code"], r["redirect"] or "")))
    return items