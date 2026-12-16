# -*- coding: utf-8 -*-
"""mihomo REST API 封装（只用标准库 urllib）。"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

from . import paths


class ClashError(Exception):
    pass


# 不应作为主代理出口或被同步改写为代理节点的策略组关键字
_SKIP_PRIMARY_HINTS = (
    "直连", "direct", "拦截", "广告", "block", "reject",
    "哔哩", "bilibili", "网易", "音乐", "apple", "苹果",
    "游戏", "game", "国内", "china", "巴哈", "奈飞", "netflix",
    "油管", "youtube", "电报", "telegram", "play",
)

# 规则模式下承载 AI / Google 流量的子策略组关键字（切换节点时一并同步）
_AI_GOOGLE_HINTS = ("ai", "gemini", "google", "谷歌", "openai", "claude", "antigravity")


def secret():
    """从运行时配置读 secret:，读不到用 config.json 里的回退值。"""
    for candidate in (paths.CLASH_YAML, paths.CONFIG_YAML):
        if not candidate:
            continue
        try:
            with open(candidate, "r", encoding="utf-8") as f:
                for line in f:
                    m = re.match(r"^secret:\s*(.+?)\s*$", line)
                    if m:
                        return m.group(1).strip().strip("\"'")
        except Exception:
            pass
    return paths.CONFIG.get("secretFallback", "set-your-secret")


def _request(method, path, body=None, timeout=6):
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(paths.CONTROLLER + path, data=data, method=method)
    req.add_header("Authorization", "Bearer " + secret())
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return json.loads(raw.decode("utf-8")) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="ignore").strip()
        except Exception:
            pass
        msg = "HTTP %s %s" % (exc.code, exc.reason)
        if detail:
            msg += " (%s)" % detail[:160]
        raise ClashError(msg)
    except Exception as exc:
        raise ClashError(str(exc))


def configs():
    return _request("GET", "/configs")


def proxies():
    return _request("GET", "/proxies")


def proxy(name):
    return _request("GET", "/proxies/" + urllib.parse.quote(name, safe=""))


def rules():
    data = _request("GET", "/rules", timeout=8)
    return list(data.get("rules") or [])


def patch_configs(payload):
    """PATCH 部分字段，立即生效且不断连。"""
    return _request("PATCH", "/configs", payload)


def reload_configs(config_path):
    """PUT /configs?force=true 让内核热重载完整配置文件（含 rules / proxy-groups）。

    注：Clash Verge 服务模式下内核 SAFE_PATHS 可能不含用户 Roaming 目录，传 path 会报 400；
    直接读取文件内容通过 payload 字段下发，可兼容服务模式与普通模式。
    """
    with open(config_path, "r", encoding="utf-8") as f:
        raw_yaml = f.read()
    return _request("PUT", "/configs?force=true", {"path": "", "payload": raw_yaml}, timeout=12)


def select(group, name):
    return _request(
        "PUT",
        "/proxies/" + urllib.parse.quote(group, safe=""),
        {"name": name},
    )


def proxy_delay(name, url="https://www.gstatic.com/generate_204", timeout_ms=4000):
    """不切全局出口，直接让内核测指定节点的真实连通延迟（毫秒）。失败返回 None。"""
    q_name = urllib.parse.quote(name, safe="")
    q_url = urllib.parse.quote(url, safe="")
    path = "/proxies/%s/delay?url=%s&timeout=%d" % (q_name, q_url, int(timeout_ms))
    try:
        res = _request("GET", path, timeout=max(5, int(timeout_ms / 1000) + 2))
        delay = res.get("delay")
        return int(delay) if isinstance(delay, (int, float)) and delay > 0 else None
    except Exception:
        return None


def group_members(group="GLOBAL"):
    data = proxy(group)
    return list(data.get("all") or []), data.get("now", "")


def _is_skipped_group(name):
    low = (name or "").lower()
    return any(h in low for h in _SKIP_PRIMARY_HINTS)


def _is_ai_google_group(name):
    low = (name or "").lower()
    if "play" in low or "🇨🇳" in low:
        return False
    for h in _AI_GOOGLE_HINTS:
        if h == "ai":
            # 匹配独立词 AI（如 "💻 AI"、"AI 节点"），避免误伤包含 ai 字母的普通单词
            if re.search(r"(?:^|[^a-z0-9])ai(?:$|[^a-z0-9])", low):
                return True
        elif h in low:
            return True
    return False


def detect_routing_groups(proxies_map=None):
    """自动识别当前订阅下的主选择组、需同步的 AI/Google 选择组，以及所有可选组。

    返回 dict:
      - primary: 当前订阅的主代理选择组名（如 'Flybit'、'🚀 节点选择'），找不到时回退 'GLOBAL'
      - sync_groups: 切换节点时应同步设置的选择组列表（去重且保序，含 GLOBAL、primary、AI/Google 组）
      - selectors: 所有 Selector 类型组名列表
    """
    if proxies_map is None:
        proxies_map = (proxies().get("proxies") or {})

    global_info = proxies_map.get("GLOBAL") or {}
    ordered_names = list(global_info.get("all") or [])
    for k in proxies_map:
        if k not in ordered_names:
            ordered_names.append(k)

    selectors = []
    for name in ordered_names:
        info = proxies_map.get(name) or {}
        if info.get("type") == "Selector" and name != "GLOBAL":
            selectors.append(name)

    primary = ""
    # 1) 优先匹配常见主策略组命名或 config.json 里的 syncGroups
    preferred_exact = set(paths.GROUPS)
    preferred_hints = ("节点选择", "选择节点", "proxy", "代理")
    for name in selectors:
        if name in preferred_exact and not _is_skipped_group(name):
            primary = name
            break
    if not primary:
        for name in selectors:
            low = name.lower()
            if not _is_skipped_group(name) and any(h in low for h in preferred_hints):
                primary = name
                break
    # 2) 否则取第一个非直连/非专用的 Selector 组
    if not primary:
        for name in selectors:
            info = proxies_map.get(name) or {}
            members = list(info.get("all") or [])
            first_member = members[0] if members else ""
            if not _is_skipped_group(name) and first_member not in ("DIRECT", "REJECT"):
                primary = name
                break
    if not primary:
        primary = selectors[0] if selectors else "GLOBAL"

    sync = ["GLOBAL"]
    if primary and primary not in sync:
        sync.append(primary)
    for g in paths.GROUPS:
        if g in selectors and g not in sync and not _is_skipped_group(g):
            sync.append(g)
    for name in selectors:
        if _is_ai_google_group(name) and name not in sync:
            sync.append(name)

    return {
        "primary": primary,
        "sync_groups": sync,
        "selectors": selectors + (["GLOBAL"] if "GLOBAL" in proxies_map else []),
    }


def resolve_exit_node(group_name, proxies_map=None, max_depth=6):
    """沿着策略组链（如 Flybit -> 自动选择 -> 具体节点）解析真实出口节点名。"""
    if proxies_map is None:
        proxies_map = (proxies().get("proxies") or {})
    cur = group_name
    visited = set()
    for _ in range(max_depth):
        if not cur or cur in visited:
            break
        visited.add(cur)
        info = proxies_map.get(cur)
        if not info:
            return cur
        now = info.get("now")
        if not now:
            return cur
        cur = now
    return cur
