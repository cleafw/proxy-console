# -*- coding: utf-8 -*-
"""只读检查：把分散在各处的状态汇总成 snapshot，并给出 issues。

覆盖：
- 四路端口一致性：内核 /configs、config.yaml、WinINET 系统代理、HKCU 环境变量
- 规则模式与全局扩展覆写：Script.js / Merge.yaml 持久化、内核实时前置规则、绕过列表冲突
- 真实出口节点与 Google + Gemini 地区可用性实测
"""
from concurrent.futures import ThreadPoolExecutor
import csv
import io
import os
import re
import subprocess
import winreg

from . import browser, clash_api, override, paths

CREATE_NO_WINDOW = 0x08000000  # pythonw 下不加它会为每个 tasklist/curl 闪一个黑框
GEMINI_PROBE_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models"
    "?key=AIzaSyInvalidKeyForRegionProbe"
)

# 本机可识别的 AI 客户端进程表（总览统计 / 按需显示「结束进程」）。
# 不含 Cursor 等宿主 IDE，避免误杀当前工作环境。
#
# 匹配约定（刻意收紧，防误检）：
# - 只按 tasklist 映像名「整名相等」计数，禁止子串 / 窗口标题匹配
# - main_images：主进程；仅当主进程 count>0 才视为该客户端在跑、才显示结束按钮
# - images：结束进程时 taskkill 的映像列表（可含 helper）
# - helper_images：附属进程，仅在主进程已确认在跑时才计入统计
#   （例如 language_server.exe  alone 不算 Antigravity；
#    codex-windows-sandbox-service.exe 不是 codex.exe，绝不会命中）
AI_CLIENTS = (
    {
        "id": "antigravity",
        "title": "Antigravity",
        "main_images": ("Antigravity.exe",),
        "helper_images": ("language_server.exe",),
        "images": ("Antigravity.exe", "language_server.exe"),
        "reads_env": True,
        "restart_hint": True,
    },
    {
        "id": "codex",
        "title": "Codex",
        # 仅 Codex CLI/桌面主进程；不含 codex-windows-sandbox-service 等旁路服务
        "main_images": ("codex.exe",),
        "helper_images": (),
        "images": ("codex.exe",),
        "reads_env": True,
        "restart_hint": True,
    },
    {
        "id": "chatgpt",
        "title": "ChatGPT",
        # 仅官方桌面端主进程；不扫窗口标题（浏览器里打开 chatgpt.com 不算）
        "main_images": ("ChatGPT.exe",),
        "helper_images": (),
        "images": ("ChatGPT.exe",),
        "reads_env": False,
        "restart_hint": True,
    },
    {
        "id": "claude",
        "title": "Claude",
        # Windows 进程名大小写不敏感；仅 Claude 桌面端主进程
        "main_images": ("Claude.exe",),
        "helper_images": (),
        "images": ("Claude.exe",),
        "reads_env": True,
        "restart_hint": True,
    },
)

_AI_CLIENT_MAP = {c["id"]: c for c in AI_CLIENTS}


def get_ai_client(client_id):
    return _AI_CLIENT_MAP.get(client_id)


def running_ai_clients(procs):
    """从 snapshot.procs 取出正在运行的客户端条目（须主进程在跑）。"""
    if not procs:
        return []
    clients = procs.get("clients")
    if clients is not None:
        running = []
        for c in clients:
            main_count = int(c.get("main_count") or 0)
            count = int(c.get("count") or 0)
            # 新字段优先；旧快照无 main_count 时退回 count>0
            if "main_count" in c:
                if main_count > 0:
                    running.append(c)
            elif count > 0:
                running.append(c)
        return running
    # 兼容旧结构：仅 Antigravity.exe 算在跑，单独 language_server 不算
    out = []
    ag_n = int(procs.get("antigravity") or 0)
    if ag_n > 0:
        meta = get_ai_client("antigravity") or {}
        ls_n = int(procs.get("language_server") or 0)
        out.append({
            "id": "antigravity",
            "title": meta.get("title") or "Antigravity",
            "count": ag_n + ls_n,
            "main_count": ag_n,
            "by_image": {
                "Antigravity.exe": ag_n,
                "language_server.exe": ls_n,
            },
            "reads_env": True,
            "restart_hint": True,
        })
    return out


def env_port_role(procs):
    """端口表「环境变量」行的作用文案：按实际检测到的读 env 客户端动态生成。"""
    readers = [
        c["title"] for c in running_ai_clients(procs) if c.get("reads_env")
    ]
    if readers:
        role = "命令行 / " + "、".join(readers)
        detail = (
            "%s 等进程读环境变量代理；这里指错会报网络错误。"
            % "、".join(readers)
        )
    else:
        role = "命令行 / AI 客户端"
        detail = (
            "CLI 与读环境变量的 AI 客户端（如 Antigravity language_server、Codex）。"
            "这里指错会报网络错误。"
        )
    return role, detail


def _read_config_yaml():
    info = {"exists": os.path.isfile(paths.CONFIG_YAML), "port": None, "ipv6": None,
            "mode": "", "path": paths.CONFIG_YAML}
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
                elif line.startswith("mode:"):
                    info["mode"] = line.split(":", 1)[1].strip()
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
    out = {"enable": False, "server": "", "port": None, "override": ""}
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
        try:
            proxy_override = winreg.QueryValueEx(key, "ProxyOverride")[0] or ""
        except FileNotFoundError:
            proxy_override = ""
        winreg.CloseKey(key)
        out["enable"] = bool(enable)
        out["server"] = server
        out["override"] = proxy_override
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


def _tasklist_image_counts():
    """解析 tasklist CSV，按映像名整名相等计数（大小写不敏感）。

    只用 Image Name 列，不用 /V 窗口标题，避免浏览器标签等误检。
    """
    counts = {}
    try:
        proc = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True, timeout=10,
            creationflags=CREATE_NO_WINDOW,
        )
        text = proc.stdout.decode("mbcs", errors="ignore")
    except Exception:
        return counts
    if not text.strip():
        return counts
    try:
        rows = csv.reader(io.StringIO(text))
    except Exception:
        return counts
    for row in rows:
        if not row:
            continue
        name = (row[0] or "").strip().lower()
        if not name or name == "image name":
            continue
        counts[name] = counts.get(name, 0) + 1
    return counts


def _client_image_lists(meta):
    """返回 (main_images, helper_images, all_track_images)。"""
    mains = tuple(meta.get("main_images") or ())
    helpers = tuple(meta.get("helper_images") or ())
    if not mains and not helpers:
        # 兼容旧表：整表 images 都当主进程
        mains = tuple(meta.get("images") or ())
    track = []
    for img in mains + helpers + tuple(meta.get("images") or ()):
        if img and img not in track:
            track.append(img)
    return mains, helpers, tuple(track)


def _process_counts():
    """扫描 tasklist，返回各 AI 客户端进程计数。

    结构：
      clients: 全量条目（含 count=0）；仅主进程在跑时 count>0
      total: 正在运行的客户端进程总数（主+已确认的 helper）
      antigravity / language_server: 兼容旧字段
    """
    image_counts = _tasklist_image_counts()
    clients = []
    by_id = {}
    for meta in AI_CLIENTS:
        mains, helpers, track = _client_image_lists(meta)
        by_image = {img: int(image_counts.get(img.lower(), 0)) for img in track}
        main_count = sum(by_image.get(img, 0) for img in mains)
        # 附属进程只在主进程确认在跑时计入，避免 language_server 等泛名误报
        if main_count > 0:
            helper_count = sum(by_image.get(img, 0) for img in helpers)
            for img in helpers:
                by_image[img] = int(image_counts.get(img.lower(), 0))
        else:
            helper_count = 0
            for img in helpers:
                by_image[img] = 0
        entry = {
            "id": meta["id"],
            "title": meta["title"],
            "count": main_count + helper_count if main_count > 0 else 0,
            "main_count": main_count,
            "by_image": by_image,
            "reads_env": bool(meta.get("reads_env")),
            "restart_hint": bool(meta.get("restart_hint")),
        }
        clients.append(entry)
        by_id[meta["id"]] = entry

    ag = by_id.get("antigravity") or {}
    by_image = ag.get("by_image") or {}
    return {
        "clients": clients,
        "total": sum(c["count"] for c in clients),
        "antigravity": int(by_image.get("Antigravity.exe") or 0),
        "language_server": int(by_image.get("language_server.exe") or 0),
    }


def _curl_probe_google(curl, proxy_url, timeout):
    try:
        proc = subprocess.run(
            [curl, "-s", "-m", str(timeout), "-x", proxy_url,
             "-o", "NUL", "-w", "%{http_code}|%{redirect_url}",
             "https://www.google.com"],
            capture_output=True, text=True, timeout=timeout + 4,
            creationflags=CREATE_NO_WINDOW)
        code_text, _, redirect = (proc.stdout or "").strip().partition("|")
        code = int(code_text) if code_text.isdigit() else 0
        hk = ".google.com.hk" in (redirect or "").lower()
        return {"ok": code == 200 and not hk, "code": code, "redirect": redirect, "err": ""}
    except Exception as exc:
        return {"ok": False, "code": 0, "redirect": "", "err": str(exc)}


def _curl_probe_gemini(curl, proxy_url, timeout):
    """探测 Gemini API 与网页是否锁区（不依赖真实密钥）。

    - 支持地区：API 返回 400 且含 API_KEY_INVALID；
    - 锁区地区（如香港/大陆直连）：API 返回 User location is not supported 或 403，
      或 gemini.google.com/app 302 跳转到 /faq。
    """
    try:
        proc = subprocess.run(
            [curl, "-s", "-m", str(timeout), "-x", proxy_url,
             "-w", "\n__HTTP_CODE__:%{http_code}",
             GEMINI_PROBE_URL],
            capture_output=True, text=True, timeout=timeout + 4,
            creationflags=CREATE_NO_WINDOW)
        out = proc.stdout or ""
        body, _, tail = out.rpartition("__HTTP_CODE__:")
        code = int(tail.strip()) if tail.strip().isdigit() else 0
        low = body.lower()
        if "user location is not supported" in low or "failed_precondition" in low:
            return {"ok": False, "restricted": True, "code": code, "detail": "Gemini API 判定地区不支持"}
        if "api_key_invalid" in low or "api key not valid" in low:
            # 再核对网页端 /app 是否跳 /faq
            web = subprocess.run(
                [curl, "-s", "-m", str(timeout), "-x", proxy_url,
                 "-o", "NUL", "-w", "%{http_code}|%{redirect_url}",
                 "https://gemini.google.com/app"],
                capture_output=True, text=True, timeout=timeout + 4,
                creationflags=CREATE_NO_WINDOW)
            wcode_s, _, wredir = (web.stdout or "").strip().partition("|")
            wcode = int(wcode_s) if wcode_s.isdigit() else 0
            if "/faq" in (wredir or "").lower():
                return {"ok": False, "restricted": True, "code": wcode, "detail": "Gemini 网页跳 /faq（锁区）"}
            return {"ok": True, "restricted": False, "code": 200, "detail": "Gemini 可用"}
        if code == 403:
            return {"ok": False, "restricted": True, "code": 403, "detail": "Gemini HTTP 403（地区受限）"}
        return {"ok": False, "restricted": False, "code": code, "detail": "Gemini 探测超时或不可达"}
    except Exception as exc:
        return {"ok": False, "restricted": False, "code": 0, "detail": str(exc)}


def region_test(port, timeout=7):
    """经代理并发实测 Google 与 Gemini 地区可用性。"""
    curl = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "curl.exe")
    if not os.path.isfile(curl):
        return {
            "ok": None, "google_ok": None, "gemini_ok": None, "gemini_restricted": False,
            "code": 0, "redirect": "", "err": "未找到 curl.exe", "detail": "未找到 curl.exe",
        }
    proxy_url = "http://127.0.0.1:%d" % int(port)
    with ThreadPoolExecutor(max_workers=2) as pool:
        fg = pool.submit(_curl_probe_google, curl, proxy_url, timeout)
        fm = pool.submit(_curl_probe_gemini, curl, proxy_url, timeout)
        g_res = fg.result()
        m_res = fm.result()

    both_ok = bool(g_res["ok"] and m_res["ok"])
    if both_ok:
        detail = "Google 200 · Gemini 可用"
    elif m_res["restricted"]:
        detail = m_res["detail"]
    elif g_res["code"] in (301, 302, 303, 307, 308):
        detail = "Google 探测被重定向到受限地区页"
    else:
        detail = g_res["err"] or m_res["detail"] or ("HTTP %s" % g_res["code"])

    return {
        "ok": both_ok,
        "google_ok": g_res["ok"],
        "gemini_ok": m_res["ok"],
        "gemini_restricted": bool(m_res["restricted"]),
        "code": g_res["code"],
        "redirect": g_res["redirect"],
        "err": g_res["err"],
        "detail": detail,
    }


def endpoint_test(port, url, timeout=8):
    curl = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "curl.exe")
    if not os.path.isfile(curl):
        return 0
    try:
        proc = subprocess.run(
            [curl, "-s", "-m", str(timeout), "-x", "http://127.0.0.1:%d" % port,
             "-o", "NUL", "-w", "%{http_code}", url],
            capture_output=True, text=True, timeout=timeout + 4,
            creationflags=CREATE_NO_WINDOW)
        text = (proc.stdout or "").strip()
        return int(text) if text.isdigit() else 0
    except Exception:
        return 0


def snapshot(deep=False):
    """汇总当前状态。deep=True 时额外做节点实测与端点探测（较慢）。"""
    sysproxy = _system_proxy()
    env = _env_vars()
    snap = {
        "kernel": None,
        "config": _read_config_yaml(),
        "verge_port": _read_verge_yaml_port(),
        "sysproxy": sysproxy,
        "env": env,
        "procs": _process_counts(),
        "override": None,
        "region": None,
        "endpoints": {},
        "chrome": None,
        "issues": [],
        "target": paths.DEFAULT_PORT,
    }

    proxies_map = None
    kernel_rules = None
    try:
        cfg = clash_api.configs()
        proxies_map = clash_api.proxies().get("proxies") or {}
        kernel_rules = clash_api.rules()
        mode = cfg.get("mode", "") or "rule"
        routing = clash_api.detect_routing_groups(proxies_map)
        active_group = "GLOBAL" if mode == "global" else routing["primary"]
        effective_node = clash_api.resolve_exit_node(active_group, proxies_map)
        global_node = clash_api.resolve_exit_node("GLOBAL", proxies_map)
        snap["kernel"] = {
            "ok": True,
            "port": int(cfg.get("mixed-port") or 0),
            "mode": mode,
            "ipv6": bool(cfg.get("ipv6")),
            "tun": bool((cfg.get("tun") or {}).get("enable")),
            "group": active_group,
            "node": effective_node,
            "global_node": global_node,
        }
    except Exception as exc:
        snap["kernel"] = {
            "ok": False, "err": str(exc), "port": 0, "mode": "",
            "ipv6": None, "tun": None, "group": "", "node": "", "global_node": "",
        }

    snap["override"] = override.inspect_status(
        kernel_ok=snap["kernel"]["ok"],
        proxies_map=proxies_map,
        kernel_rules=kernel_rules,
        proxy_override_str=sysproxy.get("override", ""),
        no_proxy_str=env.get("NO_PROXY", ""),
    )

    port = snap["kernel"]["port"] or paths.DEFAULT_PORT
    if deep and snap["kernel"]["ok"]:
        snap["region"] = region_test(port)
        for url in paths.VERIFY_URLS:
            snap["endpoints"][url] = endpoint_test(port, url)

    try:
        snap["chrome"] = browser.detect()
    except Exception as exc:  # noqa: BLE001
        snap["chrome"] = {
            "installed": False,
            "running": False,
            "browsers": [],
            "running_names": [],
            "status": "not_installed",
            "message": "Chrome 系检测失败：%s" % exc,
        }

    _evaluate(snap)
    return snap


def _issue(level, layer, msg, fix="", tip=""):
    return {"level": level, "layer": layer, "msg": msg, "fix": fix, "tip": tip}


def _evaluate(snap):
    issues = snap["issues"]
    k = snap["kernel"]
    cfg = snap["config"]
    sysproxy = snap["sysproxy"]
    env = snap["env"]
    ov = snap.get("override") or {}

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

    # 4) 全局扩展覆写与规则模式保障
    ov_settings = ov.get("settings") or {}
    if ov.get("bypass_conflicts"):
        issues.append(_issue("fail", "绕过冲突", ov["bypass_conflicts"][0],
                             "从系统代理绕过设置或 NO_PROXY 中移除该域名"))
    if ov.get("merge_has_broken_key"):
        issues.append(_issue("warn", "全局覆写",
                             "Merge.yaml 存在失效的 prepend-rules 字段（Clash Verge 2.5+ 不合并该字段）",
                             "一键修复或在「覆写」页保存并重载内核"))
    if ov_settings.get("enabled", True):
        if k.get("mode") == "rule" and not ov.get("all_active"):
            issues.append(_issue(
                "fail", "规则模式",
                "强制代理规则未完整生效（%d/%d 条生效），Gemini / Google 可能直连或分流异常"
                % (ov.get("active_rules", 0), ov.get("total_rules", 0)),
                "一键修复或在「覆写」页点击「保存覆写并立即重载内核」",
            ))
        elif not ov.get("script_managed"):
            issues.append(_issue(
                "warn", "全局覆写",
                "全局 Script.js 尚未写入持久化强制规则（订阅更新后前置规则可能丢失）",
                "一键修复或在「覆写」页保存全局覆写",
            ))

    # 5) ipv6 / TUN
    if k["ipv6"]:
        issues.append(_issue("warn", "ipv6", "内核 ipv6=true，Go 进程可能直连泄露本机 IP",
                             "一键修复：关闭 ipv6"))
    if k["tun"]:
        issues.append(_issue("warn", "TUN", "TUN 已开启，会与 UU 远程等 P2P 冲突",
                             "在 Clash Verge 关闭虚拟网卡模式"))

    # 6) 出口节点与地区完整性（影响 Gemini / Antigravity）
    if snap.get("region") is not None:
        region = snap["region"]
        affected = "Gemini / Antigravity"
        redirect = region.get("redirect") or ""
        tip = redirect if redirect else ""
        if region["ok"] is True:
            pass
        elif region.get("gemini_restricted"):
            issues.append(_issue(
                "fail", "地区完整性",
                "%s 不可用：当前出口（%s）被判地区不支持"
                % (affected, k.get("node") or "未知"),
                "在「节点」页实测并切换到美 / 日 / 新 / 台合格节点",
                tip=region.get("detail") or tip,
            ))
        elif region["code"] in (301, 302, 303, 307, 308):
            issues.append(_issue(
                "fail", "地区完整性",
                "%s 不可用：Google 探测被重定向到受限地区页" % affected,
                "在「节点」页切换到实测合格的节点",
                tip=tip,
            ))
        elif region["ok"] is False:
            issues.append(_issue(
                "fail", "地区完整性",
                "%s 探测失败（%s）"
                % (affected, region.get("detail") or region["err"] or "HTTP %s" % region["code"]),
                "检查节点是否可用，或一键修复后重试",
                tip=tip,
            ))

    # 7) 进程：任一需重启才吃新代理参数的 AI 客户端在跑时提示
    restarting = [
        c for c in running_ai_clients(snap.get("procs") or {})
        if c.get("restart_hint")
    ]
    if restarting:
        names = "、".join(
            "%s（%d）" % (c["title"], c["count"]) for c in restarting
        )
        issues.append(_issue(
            "info", "进程",
            "检测到 AI 客户端正在运行：%s；新代理参数 / 出口通常需重启后生效" % names,
            "如需应用新参数，先结束对应进程再启动",
        ))


def diagnose_items(snap):
    """把 snapshot 转成诊断页的逐项清单。"""
    items = []
    k = snap["kernel"]
    ov = snap.get("override") or {}
    items.append((
        "内核 API 与模式",
        k["ok"],
        "端口 %s · 模式 %s · 出口组 %s (%s)" % (
            k.get("port"), k.get("mode"), k.get("group") or "—", k.get("node") or "—"
        ) if k["ok"] else k.get("err", ""),
    ))
    cfg = snap["config"]
    items.append(("config.yaml 端口", bool(cfg.get("port")), str(cfg.get("port")) if cfg.get("port") else "未读到"))

    override_cnt = len([x for x in (snap["sysproxy"].get("override") or "").split(";") if x.strip()])
    items.append((
        "系统代理 WinINET",
        snap["sysproxy"]["enable"],
        "%s（保留 %d 项绕过规则）" % (snap["sysproxy"]["server"] or "未设置", override_cnt),
    ))
    env_port = _env_port(snap["env"].get("HTTP_PROXY"))
    items.append(("环境变量端口", bool(env_port), str(env_port) if env_port else "未设置"))

    if ov:
        persist_ok = bool(ov.get("script_managed")) and not bool(ov.get("merge_has_broken_key"))
        items.append((
            "全局扩展覆写文件",
            persist_ok,
            "Script.js + Merge.yaml 已同步" if persist_ok else "未同步或含旧版失效 prepend-rules",
        ))
        rules_ok = bool(ov.get("all_active"))
        items.append((
            "内核强制代理规则",
            rules_ok,
            "%d/%d 条生效 → 目标组「%s」" % (
                ov.get("active_rules", 0), ov.get("total_rules", 0), ov.get("target_group") or "—"
            ),
        ))
        conflicts = ov.get("bypass_conflicts") or []
        items.append((
            "绕过列表冲突检查",
            len(conflicts) == 0,
            "无冲突（强制代理域名未被误绕过）" if not conflicts else "；".join(conflicts),
        ))

    items.append(("ipv6", not bool(k.get("ipv6")), "已关闭" if not k.get("ipv6") else "开启（有泄露风险）"))
    items.append(("TUN", not bool(k.get("tun")), "已关闭" if not k.get("tun") else "开启"))
    if snap.get("region") is not None:
        r = snap["region"]
        items.append((
            "地区完整性（Gemini / Antigravity）",
            r["ok"] is True,
            r.get("detail") or ("HTTP %s" % r["code"]),
        ))
    chrome = snap.get("chrome") or {}
    chrome_ok = chrome.get("status") in ("running", "installed_not_running")
    items.append((
        "Chrome 系浏览器",
        chrome_ok,
        chrome.get("message") or "未检测",
    ))
    if chrome.get("status") == "not_installed":
        items.append((
            "Chrome 下载",
            False,
            paths.CHROME_DOWNLOAD_URL,
        ))
    return items
