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


def secret():
    """从运行时配置读 secret:，读不到用 Skill 配置里的回退值。"""
    try:
        with open(paths.CLASH_YAML, "r", encoding="utf-8") as f:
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
        raise ClashError("HTTP %s %s" % (exc.code, exc.reason))
    except Exception as exc:
        raise ClashError(str(exc))


def configs():
    return _request("GET", "/configs")


def proxies():
    return _request("GET", "/proxies")


def proxy(name):
    return _request("GET", "/proxies/" + urllib.parse.quote(name, safe=""))


def patch_configs(payload):
    """PATCH 部分字段，立即生效且不断连。"""
    return _request("PATCH", "/configs", payload)


def select(group, name):
    return _request(
        "PUT",
        "/proxies/" + urllib.parse.quote(group, safe=""),
        {"name": name},
    )


def group_members(group):
    data = proxy(group)
    return list(data.get("all") or []), data.get("now", "")