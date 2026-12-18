# -*- coding: utf-8 -*-
"""多 AI 目标服务：探测预设、规则合并、应用与回滚。

地区完整性 = 既有 Antigravity / Gemini / Google 探测与强制代理路径（内部 id 仍为 integrity）。
Codex / ChatGPT / Claude = 同构的域名强制代理 + 连通性探测。
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import subprocess
import time

from . import override, paths

CREATE_NO_WINDOW = 0x08000000

# 服务目录：界面顺序即此顺序
SERVICES = [
    {
        "id": "integrity",
        "title": "地区完整性",
        "column": "地区完整性",
        "subtitle": "Gemini · Antigravity · Google",
        "desc": "Google / Gemini 地区探测与强制代理（服务 Gemini、Antigravity）",
        "color_hint": "integrity",
        "probe_kind": "integrity",
        "probe_urls": [
            "https://www.google.com",
            "https://generativelanguage.googleapis.com",
            "https://gemini.google.com/app",
        ],
        "rules": list(paths.DEFAULT_FORCE_RULES),
    },
    {
        "id": "codex",
        "title": "Codex",
        "column": "Codex",
        "subtitle": "OpenAI Codex · api.openai.com（含 Cloud）",
        "desc": "Codex / OpenAI API 连通性与强制代理分流（与 Codex Cloud 共用 api.openai.com）",
        "color_hint": "codex",
        "probe_kind": "http_auth_gate",
        "probe_urls": [
            "https://api.openai.com/v1/models",
            "https://chatgpt.com",
        ],
        "rules": [
            "DOMAIN-SUFFIX,api.openai.com",
            "DOMAIN-SUFFIX,openai.com",
            "DOMAIN-SUFFIX,chatgpt.com",
            "DOMAIN-SUFFIX,oaiusercontent.com",
            "DOMAIN-SUFFIX,oaistatic.com",
            "DOMAIN-SUFFIX,auth0.openai.com",
        ],
    },
    {
        "id": "chatgpt",
        "title": "ChatGPT",
        "column": "ChatGPT",
        "subtitle": "ChatGPT Web · Apps",
        "desc": "ChatGPT 网页与相关 CDN 强制走合格出口",
        "color_hint": "chatgpt",
        "probe_kind": "http_ok",
        "probe_urls": [
            "https://chatgpt.com",
            "https://chat.openai.com",
            "https://cdn.oaistatic.com",
        ],
        "rules": [
            "DOMAIN-SUFFIX,chatgpt.com",
            "DOMAIN-SUFFIX,chat.openai.com",
            "DOMAIN-SUFFIX,openai.com",
            "DOMAIN-SUFFIX,oaistatic.com",
            "DOMAIN-SUFFIX,oaiusercontent.com",
            "DOMAIN-SUFFIX,ab.chatgpt.com",
        ],
    },
    {
        "id": "claude",
        "title": "Claude",
        "column": "Claude",
        "subtitle": "Anthropic · Claude Code",
        "desc": "配合 Claude / Claude Code 使用的网络探测与分流",
        "color_hint": "claude",
        "probe_kind": "http_auth_gate",
        "probe_urls": [
            "https://api.anthropic.com/v1/messages",
            "https://claude.ai",
            "https://console.anthropic.com",
        ],
        "rules": [
            "DOMAIN-SUFFIX,anthropic.com",
            "DOMAIN-SUFFIX,claude.ai",
            "DOMAIN-SUFFIX,api.anthropic.com",
            "DOMAIN-SUFFIX,console.anthropic.com",
        ],
    },
]

_SERVICE_MAP = {s["id"]: s for s in SERVICES}

# 节点表探测列顺序（与 SERVICES 对齐）
NODE_PROBE_COLUMNS = [(s["id"], s.get("column") or s["title"]) for s in SERVICES]


def get_service(service_id):
    return _SERVICE_MAP.get(service_id)


def required_probe_ids_for_switch():
    """测合格并切换：地区完整性始终要求；其它仅计目标页已启用项。"""
    state = load_services_state()
    ids = ["integrity"]
    for svc in SERVICES:
        sid = svc["id"]
        if sid == "integrity":
            continue
        if (state.get(sid) or {}).get("enabled"):
            ids.append(sid)
    return ids


def probe_exit_services(port, timeout=6, service_ids=None):
    """当前出口下并发探测多个目标，返回统一结果（供节点实测使用）。"""
    ids = list(service_ids) if service_ids else [s["id"] for s in SERVICES]
    services = {}
    workers = min(4, max(1, len(ids)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {sid: pool.submit(probe_service, port, sid, timeout) for sid in ids}
        for sid, fut in futs.items():
            try:
                services[sid] = fut.result()
            except Exception as exc:  # noqa: BLE001
                services[sid] = {"id": sid, "ok": False, "detail": str(exc), "urls": {}}

    integ = services.get("integrity") or {}
    region = integ.get("region") or {}
    required = required_probe_ids_for_switch()
    ok = all(bool((services.get(sid) or {}).get("ok")) for sid in required)
    return {
        "ok": ok,
        "services": services,
        "required": required,
        "google_ok": region.get("google_ok"),
        "gemini_ok": region.get("gemini_ok"),
        "gemini_restricted": bool(region.get("gemini_restricted")),
        "code": region.get("code") or 0,
        "redirect": region.get("redirect") or "",
        "err": region.get("err") or "",
        "detail": integ.get("detail") or region.get("detail") or "",
    }


def default_services_state():
    return {
        "integrity": {"enabled": True},
        "codex": {"enabled": False},
        "chatgpt": {"enabled": False},
        "claude": {"enabled": False},
    }


def load_services_state():
    cfg = paths.load_config()
    saved = cfg.get("services")
    state = default_services_state()
    if isinstance(saved, dict):
        for sid, meta in saved.items():
            if sid in state and isinstance(meta, dict):
                state[sid]["enabled"] = bool(meta.get("enabled", state[sid]["enabled"]))
    return state


def save_services_state(state):
    cfg = paths.load_config()
    out = {}
    for sid in _SERVICE_MAP:
        meta = (state or {}).get(sid) or {}
        out[sid] = {"enabled": bool(meta.get("enabled", False))}
    cfg["services"] = out
    paths.save_config(cfg)
    return out


def _rule_key(rule):
    return ",".join((rule or "").split(",")[:2]).lower()


def service_rule_keys(service_id):
    svc = get_service(service_id)
    if not svc:
        return set()
    return {_rule_key(r) for r in svc.get("rules") or []}


def merge_rules_for_enabled(state=None, base_rules=None):
    """合并已启用目标的预设规则；保留 base 中不属于任何预设的自定义规则。"""
    state = state or load_services_state()
    if base_rules is None:
        base_rules = (override.load_override_settings().get("rules") or [])

    preset_keys = set()
    merged = []
    for svc in SERVICES:
        sid = svc["id"]
        if not (state.get(sid) or {}).get("enabled"):
            continue
        for rule in svc.get("rules") or []:
            key = _rule_key(rule)
            if key not in preset_keys:
                preset_keys.add(key)
                merged.append(rule)

    # 所有预设键（含未启用目标）——从 base 里剥离，避免「移除目标」后残留
    all_preset_keys = set()
    for svc in SERVICES:
        all_preset_keys |= {_rule_key(r) for r in svc.get("rules") or []}

    for rule in override.parse_rules_text("\n".join(base_rules)):
        key = _rule_key(rule)
        if key in all_preset_keys:
            continue  # 预设由 enabled 集合决定
        if key not in {_rule_key(r) for r in merged}:
            merged.append(rule)
    return merged


def apply_enabled_targets(state=None, reload_kernel=True):
    """按启用目标重写强制代理规则并热重载。"""
    state = state or load_services_state()
    save_services_state(state)
    settings = override.load_override_settings()
    settings["enabled"] = True
    settings["rules"] = merge_rules_for_enabled(state, settings.get("rules") or [])
    ok, logs = override.apply_override(settings, reload_kernel=reload_kernel)
    enabled = [s["title"] for s in SERVICES if (state.get(s["id"]) or {}).get("enabled")]
    logs.insert(0, "已启用目标：%s" % ("、".join(enabled) if enabled else "（无）"))
    return ok, logs


def enable_and_apply(service_id, reload_kernel=True):
    state = load_services_state()
    if service_id not in state:
        return False, ["未知目标：%s" % service_id]
    state[service_id]["enabled"] = True
    return apply_enabled_targets(state, reload_kernel=reload_kernel)


def disable_and_apply(service_id, reload_kernel=True):
    """关闭某目标并从强制规则中移除其预设域名，再热重载。"""
    state = load_services_state()
    if service_id not in state:
        return False, ["未知目标：%s" % service_id]
    state[service_id]["enabled"] = False
    return apply_enabled_targets(state, reload_kernel=reload_kernel)


def rollback_last_override():
    """回滚最近一次 GUI 备份的 config.json，并重新应用覆写热重载。"""
    import shutil

    logs = []
    cfg_path = paths.CONFIG_FILE
    folder = os.path.dirname(cfg_path)
    base = os.path.basename(cfg_path)
    prefix = base + ".bak.GUI-"
    cands = []
    if folder and os.path.isdir(folder):
        for name in os.listdir(folder):
            if name.startswith(prefix):
                full = os.path.join(folder, name)
                cands.append((os.path.getmtime(full), full))
    if not cands:
        return False, ["未找到可回滚的 config.json.bak.GUI-* 备份"]

    cands.sort(reverse=True)
    src = cands[0][1]
    try:
        if os.path.isfile(cfg_path):
            bak = "%s.bak.GUI-%s" % (cfg_path, time.strftime("%Y%m%d-%H%M%S"))
            shutil.copy2(cfg_path, bak)
            logs.append("回滚前已备份当前 config.json")
        shutil.copy2(src, cfg_path)
        logs.append("已回滚 config.json ← %s" % os.path.basename(src))
        # 重新加载模块级 CONFIG 缓存
        paths.CONFIG = paths.load_config()
    except Exception as exc:
        return False, logs + ["回滚 config.json 失败：%s" % exc]

    try:
        settings = override.load_override_settings()
        ok, apply_logs = override.apply_override(settings, reload_kernel=True)
        logs.extend(apply_logs)
        return ok, logs
    except Exception as exc:
        return False, logs + ["应用回滚配置失败：%s" % exc]


def _curl():
    return os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "curl.exe")


def _curl_http(proxy_url, url, timeout=8, include_body=False):
    curl = _curl()
    if not os.path.isfile(curl):
        return {"ok": False, "code": 0, "body": "", "err": "未找到 curl.exe"}
    try:
        cmd = [curl, "-s", "-m", str(timeout), "-x", proxy_url, "-w", "\n__HTTP_CODE__:%{http_code}"]
        if not include_body:
            cmd.extend(["-o", "NUL"])
            # -o NUL 时 body 空，改用不丢弃以便读错误页时可选；此处仅要 code
            cmd = [curl, "-s", "-m", str(timeout), "-x", proxy_url,
                   "-o", "NUL", "-w", "%{http_code}", url]
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout + 4,
                creationflags=CREATE_NO_WINDOW)
            text = (proc.stdout or "").strip()
            code = int(text) if text.isdigit() else 0
            return {"ok": 200 <= code < 500, "code": code, "body": "", "err": ""}
        cmd.append(url)
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout + 4,
            creationflags=CREATE_NO_WINDOW)
        out = proc.stdout or ""
        body, _, tail = out.rpartition("__HTTP_CODE__:")
        code = int(tail.strip()) if tail.strip().isdigit() else 0
        return {"ok": 200 <= code < 500, "code": code, "body": body, "err": ""}
    except Exception as exc:
        return {"ok": False, "code": 0, "body": "", "err": str(exc)}


def probe_exit_ip(port, timeout=6):
    """经代理查询出口 IP / 国家（不记录任何密钥）。"""
    proxy_url = "http://127.0.0.1:%d" % int(port)
    res = _curl_http(proxy_url, "https://ipinfo.io/json", timeout=timeout, include_body=True)
    if res["code"] != 200 or not res.get("body"):
        res = _curl_http(proxy_url, "https://api.ip.sb/geoip", timeout=timeout, include_body=True)
    info = {"ip": "", "country": "", "region": "", "city": "", "org": "", "raw_ok": False, "err": res.get("err") or ""}
    try:
        data = json.loads(res.get("body") or "")
        info["ip"] = str(data.get("ip") or data.get("query") or "")
        info["country"] = str(data.get("country") or data.get("country_code") or "")
        info["region"] = str(data.get("region") or data.get("regionName") or "")
        info["city"] = str(data.get("city") or "")
        info["org"] = str(data.get("org") or data.get("isp") or "")
        info["raw_ok"] = bool(info["ip"])
    except Exception as exc:
        info["err"] = info["err"] or str(exc)
    return info


def _judge_auth_gate(code):
    """API 无密钥时 401/403/405 仍表示链路可达；网页端 3xx 也算可达。"""
    return code in (200, 301, 302, 303, 307, 308, 401, 403, 404, 405)


def probe_service(port, service_id, timeout=8):
    """探测单个目标服务。Integrity 委托 checks.region_test。"""
    svc = get_service(service_id)
    if not svc:
        return {"id": service_id, "ok": False, "detail": "未知目标", "urls": {}}

    proxy_url = "http://127.0.0.1:%d" % int(port)
    result = {
        "id": service_id,
        "title": svc["title"],
        "ok": False,
        "detail": "",
        "urls": {},
        "exit": None,
    }

    if svc["probe_kind"] == "integrity":
        from . import checks
        region = checks.region_test(port, timeout=timeout)
        result["ok"] = bool(region.get("ok"))
        result["detail"] = region.get("detail") or ""
        result["region"] = region
        result["urls"] = {
            "google": {"ok": region.get("google_ok"), "code": region.get("code")},
            "gemini": {"ok": region.get("gemini_ok"), "restricted": region.get("gemini_restricted")},
        }
        return result

    url_results = {}
    ok_flags = []
    for url in svc.get("probe_urls") or []:
        r = _curl_http(proxy_url, url, timeout=timeout, include_body=False)
        code = r.get("code") or 0
        if svc["probe_kind"] == "http_auth_gate":
            good = _judge_auth_gate(code)
        else:
            # 网页：2xx/3xx 视为可达（含地区跳转，细则看 exit IP）
            good = 200 <= code < 400
        url_results[url] = {"ok": good, "code": code, "err": r.get("err") or ""}
        ok_flags.append(good)

    result["urls"] = url_results
    # 至少一个探测点可达即标记可用；全部失败才算不通
    result["ok"] = bool(ok_flags) and any(ok_flags)
    if result["ok"]:
        result["detail"] = "全部探测点可达"
    else:
        fails = [u for u, v in url_results.items() if not v.get("ok")]
        if fails:
            first = fails[0]
            result["detail"] = "%s → HTTP %s" % (first, url_results[first].get("code"))
        else:
            result["detail"] = "探测失败"
    return result


def probe_all(port, timeout=8, with_exit_ip=True):
    """并发探测全部目标 + 可选出口 IP。"""
    out = {"port": int(port), "services": {}, "exit": None, "ts": time.strftime("%Y-%m-%d %H:%M:%S")}

    def _one(sid):
        return sid, probe_service(port, sid, timeout=timeout)

    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = [pool.submit(_one, s["id"]) for s in SERVICES]
        if with_exit_ip:
            f_exit = pool.submit(probe_exit_ip, port, timeout)
        else:
            f_exit = None
        for fut in futs:
            sid, res = fut.result()
            out["services"][sid] = res
        if f_exit is not None:
            out["exit"] = f_exit.result()
    return out


def coverage_report(current_rules=None):
    """当前强制规则覆盖了哪些目标预设。"""
    rules = current_rules
    if rules is None:
        rules = (override.load_override_settings().get("rules") or [])
    present = {_rule_key(r) for r in rules}
    report = {}
    for svc in SERVICES:
        keys = {_rule_key(r) for r in svc.get("rules") or []}
        hit = len(keys & present)
        report[svc["id"]] = {
            "title": svc["title"],
            "matched": hit,
            "total": len(keys),
            "complete": hit == len(keys) and len(keys) > 0,
        }
    return report
