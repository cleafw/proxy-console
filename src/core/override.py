# -*- coding: utf-8 -*-
"""全局扩展覆写配置（Merge.yaml + Script.js + 内核热重载）。

核心目标：
1. 把 Clash Verge 的「全局扩展覆写」纳入 Proxy Console 可视化管理；
2. 解决 Clash Verge Rev 2.5+ 中 Merge.yaml 顶层 `prepend-rules:` 不被合并进 `rules:` 的失效问题；
3. 支持 `AUTO`（自动匹配当前订阅主代理组），跨订阅（FlyBit / 大航海等）不报错、订阅更新不丢失；
4. 保存后同步修补运行时 `clash-verge.yaml` 并调用 Mihomo `PUT /configs?force=true` 即时生效，保留当前节点选择。
"""
import fnmatch
import json
import os
import re
import shutil
import time

from . import clash_api, paths

MANAGED_TAG = "@proxy-console-override:"
RULE_TYPES = {
    "DOMAIN", "DOMAIN-SUFFIX", "DOMAIN-KEYWORD", "DOMAIN-REGEX",
    "GEOSITE", "GEOIP", "IP-CIDR", "IP-CIDR6", "SRC-IP-CIDR",
    "PROCESS-NAME", "PROCESS-PATH", "DST-PORT", "SRC-PORT",
}
FIXED_POLICIES = {"DIRECT", "REJECT", "REJECT-DROP", "PASS"}


def _backup(path):
    if not path or not os.path.isfile(path):
        return ""
    dst = "%s.bak.GUI-%s" % (path, time.strftime("%Y%m%d-%H%M%S"))
    try:
        shutil.copy2(path, dst)
        return dst
    except Exception:
        return ""


def normalize_rule_spec(raw):
    """把用户输入的一行标准化为 `TYPE,PAYLOAD` 或 `TYPE,PAYLOAD,EXPLICIT_POLICY`。

    支持输入：
    - `gemini.google.com` -> `DOMAIN-SUFFIX,gemini.google.com`
    - `*.gemini.google.com` -> `DOMAIN-SUFFIX,gemini.google.com`
    - `DOMAIN-SUFFIX,gemini.google.com` -> `DOMAIN-SUFFIX,gemini.google.com`
    - `- 'DOMAIN-SUFFIX,googleapis.com,GLOBAL'` -> `DOMAIN-SUFFIX,googleapis.com`（若第三段不是固定策略则交由目标策略统一接管，若为 DIRECT/REJECT 则保留）
    """
    text = (raw or "").strip()
    if not text or text.startswith("#") or text.startswith("//"):
        return ""
    if text.startswith("-"):
        text = text[1:].strip()
    text = text.strip("\"'").strip()
    if not text:
        return ""

    parts = [p.strip() for p in text.split(",") if p.strip()]
    if len(parts) == 1:
        domain = parts[0].lstrip("*.").strip()
        if not domain:
            return ""
        return "DOMAIN-SUFFIX," + domain

    rtype = parts[0].upper()
    if rtype not in RULE_TYPES:
        return ""
    payload = parts[1]
    if rtype == "DOMAIN-SUFFIX":
        payload = payload.lstrip("*.")
    if not payload:
        return ""

    if len(parts) >= 3:
        pol = parts[2]
        extra = "," + ",".join(parts[3:]) if len(parts) > 3 else ""
        if pol.upper() in FIXED_POLICIES:
            return "%s,%s,%s%s" % (rtype, payload, pol.upper(), extra)
        # 其余代理分组名统一归入全局目标策略（AUTO 或指定分组），避免跨订阅写死失效
    return "%s,%s" % (rtype, payload)


def parse_rules_text(text):
    """解析多行文本为去重保序的标准化规则列表。"""
    seen = set()
    out = []
    for line in (text or "").splitlines():
        norm = normalize_rule_spec(line)
        if not norm:
            continue
        key = ",".join(norm.split(",")[:2]).lower()
        if key not in seen:
            seen.add(key)
            out.append(norm)
    return out


def _read_existing_merge_rules():
    """首次接管时，读取旧 Merge.yaml 里写过的 prepend-rules，避免丢失用户自定义域名。"""
    if not paths.MERGE_YAML or not os.path.isfile(paths.MERGE_YAML):
        return []
    found = []
    try:
        with open(paths.MERGE_YAML, "r", encoding="utf-8") as f:
            in_block = False
            for line in f:
                if re.match(r"^prepend-rules:\s*$", line.strip()):
                    in_block = True
                    continue
                if in_block:
                    if re.match(r"^\s*-\s+", line):
                        norm = normalize_rule_spec(line)
                        if norm:
                            found.append(norm)
                    elif line.strip() and not line.startswith(" ") and not line.startswith("#"):
                        in_block = False
    except Exception:
        pass
    return found


def _read_script_managed_config():
    if not paths.SCRIPT_JS or not os.path.isfile(paths.SCRIPT_JS):
        return None
    try:
        with open(paths.SCRIPT_JS, "r", encoding="utf-8") as f:
            for line in f:
                idx = line.find(MANAGED_TAG)
                if idx >= 0:
                    raw = line[idx + len(MANAGED_TAG):].strip()
                    return json.loads(raw)
    except Exception:
        return None
    return None


def load_override_settings():
    """加载全局扩展覆写配置（优先级：config.json['override'] > Script.js 元数据 > 默认+旧 Merge 合并）。"""
    cfg = paths.load_config()
    saved = cfg.get("override")
    if not isinstance(saved, dict):
        saved = _read_script_managed_config()

    merged_defaults = list(paths.DEFAULT_FORCE_RULES)
    for extra in _read_existing_merge_rules():
        key = ",".join(extra.split(",")[:2]).lower()
        if all(",".join(r.split(",")[:2]).lower() != key for r in merged_defaults):
            merged_defaults.append(extra)

    if not isinstance(saved, dict):
        return {
            "enabled": True,
            "targetPolicy": "AUTO",
            "forceIpv6Off": True,
            "storeSelected": True,
            "disableSystemHosts": True,
            "rules": merged_defaults,
        }

    raw_rules = saved.get("rules")
    rules = parse_rules_text("\n".join(raw_rules)) if isinstance(raw_rules, list) else merged_defaults
    if not rules:
        rules = merged_defaults
    return {
        "enabled": bool(saved.get("enabled", True)),
        "targetPolicy": str(saved.get("targetPolicy") or "AUTO").strip() or "AUTO",
        "forceIpv6Off": bool(saved.get("forceIpv6Off", True)),
        "storeSelected": bool(saved.get("storeSelected", True)),
        "disableSystemHosts": bool(saved.get("disableSystemHosts", True)),
        "rules": rules,
    }


def save_override_settings(override_cfg):
    cfg = paths.load_config()
    cfg["override"] = override_cfg
    paths.save_config(cfg)


def materialize_rules(rule_specs, target_group):
    """把标准化规则列表展开为最终 Clash 规则行（带具体目标策略组）。"""
    final = []
    for spec in rule_specs:
        parts = spec.split(",")
        if len(parts) >= 3:
            final.append(spec)
        elif len(parts) == 2:
            final.append("%s,%s,%s" % (parts[0], parts[1], target_group))
    return final


def build_merge_yaml(settings):
    """生成合法干净的 Clash Verge 全局 Merge.yaml（移除无效的顶层 prepend-rules）。"""
    lines = [
        "# Profile Enhancement Merge Template for Clash Verge",
        "# Managed by Proxy Console — 全局扩展配置（所有订阅通用，订阅更新不覆盖）",
        "",
        "profile:",
        "  store-selected: %s" % ("true" if settings.get("storeSelected", True) else "false"),
        "",
        "dns:",
        "  use-system-hosts: %s" % ("false" if settings.get("disableSystemHosts", True) else "true"),
    ]
    if settings.get("forceIpv6Off", True):
        lines.append("  ipv6: false")
        lines.append("")
        lines.append("ipv6: false")
    lines.append("")
    return "\n".join(lines)


def build_script_js(settings):
    """生成 Clash Verge 全局扩展脚本 Script.js。

    每次 Clash Verge 启动、切换订阅、更新订阅后都会执行 main(config, profileName)，
    动态识别当前订阅的主代理组并把强制规则注入 config.rules 顶部。
    """
    meta = {
        "enabled": bool(settings.get("enabled", True)),
        "targetPolicy": settings.get("targetPolicy", "AUTO"),
        "forceIpv6Off": bool(settings.get("forceIpv6Off", True)),
        "storeSelected": bool(settings.get("storeSelected", True)),
        "disableSystemHosts": bool(settings.get("disableSystemHosts", True)),
        "rules": list(settings.get("rules") or []),
    }
    meta_json = json.dumps(meta, ensure_ascii=False)
    js_cfg = json.dumps(meta, ensure_ascii=False, indent=2)

    return """// %s %s
// Managed by Proxy Console — 全局扩展覆写脚本（订阅更新 / 切换订阅时自动执行）

const PC_OVERRIDE = %s;

const SKIP_GROUP_HINTS = [
  "直连", "direct", "拦截", "广告", "block", "reject",
  "哔哩", "bilibili", "网易", "音乐", "apple", "苹果",
  "游戏", "game", "国内", "china", "巴哈", "奈飞", "netflix",
  "油管", "youtube", "电报", "telegram", "play"
];

function isSkippedGroup(name) {
  const low = String(name || "").toLowerCase();
  return SKIP_GROUP_HINTS.some((h) => low.includes(h));
}

function resolveTargetGroup(config, policy) {
  const groups = Array.isArray(config["proxy-groups"]) ? config["proxy-groups"] : [];
  const selectNames = groups
    .filter((g) => g && g.type === "select" && g.name)
    .map((g) => String(g.name));

  if (policy && policy !== "AUTO") {
    if (policy === "GLOBAL" || selectNames.includes(policy)) {
      return policy;
    }
  }

  const preferredHints = ["节点选择", "选择节点", "proxy", "代理", "flybit"];
  for (const name of selectNames) {
    const low = name.toLowerCase();
    if (!isSkippedGroup(name) && preferredHints.some((h) => low.includes(h))) {
      return name;
    }
  }
  for (const g of groups) {
    if (!g || g.type !== "select" || !g.name || isSkippedGroup(g.name)) continue;
    const first = Array.isArray(g.proxies) && g.proxies.length > 0 ? String(g.proxies[0]) : "";
    if (first !== "DIRECT" && first !== "REJECT") {
      return String(g.name);
    }
  }
  return selectNames.length > 0 ? selectNames[0] : "GLOBAL";
}

function main(config, profileName) {
  if (!config || typeof config !== "object") return config;

  // 清理旧版 Merge.yaml 遗留的无效顶层字段
  if ("prepend-rules" in config) {
    delete config["prepend-rules"];
  }

  if (PC_OVERRIDE.forceIpv6Off) {
    config.ipv6 = false;
    if (config.dns && typeof config.dns === "object") {
      config.dns.ipv6 = false;
    }
  }
  if (PC_OVERRIDE.storeSelected) {
    config.profile = Object.assign({}, config.profile || {}, { "store-selected": true });
  }
  if (PC_OVERRIDE.disableSystemHosts && config.dns && typeof config.dns === "object") {
    config.dns["use-system-hosts"] = false;
    config.dns["use-hosts"] = false;
  }

  if (!PC_OVERRIDE.enabled || !Array.isArray(PC_OVERRIDE.rules) || PC_OVERRIDE.rules.length === 0) {
    return config;
  }

  const target = resolveTargetGroup(config, PC_OVERRIDE.targetPolicy);
  const prepended = [];
  const managedKeys = new Set();

  for (const spec of PC_OVERRIDE.rules) {
    const parts = String(spec || "").split(",").map((s) => s.trim()).filter(Boolean);
    if (parts.length < 2) continue;
    const key = (parts[0].toUpperCase() + "," + parts[1].toLowerCase());
    if (managedKeys.has(key)) continue;
    managedKeys.add(key);
    if (parts.length >= 3) {
      prepended.push(parts.join(","));
    } else {
      prepended.push(parts[0].toUpperCase() + "," + parts[1] + "," + target);
    }
  }

  const existing = Array.isArray(config.rules) ? config.rules : [];
  const filtered = existing.filter((line) => {
    const parts = String(line || "").split(",").map((s) => s.trim());
    if (parts.length < 2) return true;
    const key = parts[0].toUpperCase() + "," + parts[1].toLowerCase();
    return !managedKeys.has(key);
  });

  config.rules = prepended.concat(filtered);
  return config;
}
""" % (MANAGED_TAG, meta_json, js_cfg)


def patch_runtime_clash_yaml(clash_yaml_path, final_rules, force_ipv6_off=True):
    """直接修补当前运行时 clash-verge.yaml，供 PUT /configs?force=true 立即热重载生效。"""
    if not clash_yaml_path or not os.path.isfile(clash_yaml_path):
        return False, "找不到运行时配置：%s" % clash_yaml_path

    try:
        with open(clash_yaml_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except Exception as exc:
        return False, "读取 clash-verge.yaml 失败：%s" % exc

    managed_keys = set()
    for r in final_rules:
        parts = r.split(",")
        if len(parts) >= 2:
            managed_keys.add((parts[0].strip().upper(), parts[1].strip().lower()))

    # 1) 移除顶层遗留的 prepend-rules: 块，并按需同步 ipv6: false
    cleaned = []
    skip_prepend = False
    for line in lines:
        if skip_prepend:
            if re.match(r"^[A-Za-z0-9_-]+:", line):
                skip_prepend = False
            else:
                continue
        if re.match(r"^prepend-rules:\s*$", line):
            skip_prepend = True
            continue
        if force_ipv6_off and re.match(r"^ipv6:\s*(true|false)", line, re.I):
            cleaned.append("ipv6: false\n")
            continue
        cleaned.append(line)

    # 2) 在顶层 rules: 下插入前置规则，并剔除后面同 type+payload 的旧规则防止冲突或重复堆积
    out = []
    in_rules = False
    inserted = False
    rule_indent = ""
    for line in cleaned:
        if not in_rules and re.match(r"^rules:\s*$", line):
            in_rules = True
            out.append(line)
            continue

        if in_rules:
            if re.match(r"^[A-Za-z0-9_-]+:", line):
                if not inserted:
                    for r in final_rules:
                        out.append("%s- %s\n" % (rule_indent, r))
                    inserted = True
                in_rules = False
                out.append(line)
                continue

            m = re.match(r"^(\s*)-\s*(.+?)\s*$", line)
            if m:
                if not inserted:
                    rule_indent = m.group(1)
                    for r in final_rules:
                        out.append("%s- %s\n" % (rule_indent, r))
                    inserted = True
                raw_rule = m.group(2).strip("\"'")
                parts = [p.strip() for p in raw_rule.split(",")]
                if len(parts) >= 2 and (parts[0].upper(), parts[1].lower()) in managed_keys:
                    continue
            out.append(line)
        else:
            out.append(line)

    if in_rules and not inserted:
        for r in final_rules:
            out.append("- %s\n" % r)
        inserted = True
    elif not inserted and final_rules:
        out.append("rules:\n")
        for r in final_rules:
            out.append("- %s\n" % r)

    bak = _backup(clash_yaml_path)
    try:
        with open(clash_yaml_path, "w", encoding="utf-8", newline="") as f:
            f.writelines(out)
    except Exception as exc:
        return False, "写入 clash-verge.yaml 失败：%s" % exc
    return True, "已更新运行时规则（备份 %s）" % (os.path.basename(bak) if bak else "无")


def _extract_domains_from_rules(rule_specs):
    domains = []
    for spec in rule_specs:
        parts = spec.split(",")
        if len(parts) < 2:
            continue
        if len(parts) >= 3 and parts[2].upper() in FIXED_POLICIES:
            continue
        rtype = parts[0].upper()
        payload = parts[1].lower().strip()
        if rtype in ("DOMAIN", "DOMAIN-SUFFIX") and "." in payload:
            domains.append(payload)
    return domains


def check_bypass_conflicts(proxy_override_str, no_proxy_str, rule_specs):
    """检测系统代理绕过列表（ProxyOverride）或 NO_PROXY 是否误把强制代理域名给绕过了。"""
    domains = _extract_domains_from_rules(rule_specs)
    if not domains:
        return []

    conflicts = []
    win_tokens = [t.strip().lower() for t in (proxy_override_str or "").split(";") if t.strip()]
    env_tokens = [t.strip().lower() for t in (no_proxy_str or "").split(",") if t.strip()]

    for dom in domains:
        test_hosts = [dom, "www." + dom] if not dom.startswith("gemini.") else [dom]
        for tok in win_tokens:
            if tok in ("<local>", "localhost"):
                continue
            for host in test_hosts:
                if fnmatch.fnmatch(host, tok) or host == tok.lstrip("."):
                    conflicts.append("系统绕过项 `%s` 会导致 `%s` 直连绕过代理" % (tok, dom))
                    break
        for tok in env_tokens:
            if tok in ("localhost", "*.local", ".local"):
                continue
            pat = ("*" + tok) if tok.startswith(".") else tok
            for host in test_hosts:
                if fnmatch.fnmatch(host, pat) or host == tok.lstrip("."):
                    conflicts.append("环境变量 NO_PROXY 项 `%s` 会导致 `%s` 直连绕过代理" % (tok, dom))
                    break
    # 去重保序
    seen = set()
    uniq = []
    for c in conflicts:
        if c not in seen:
            seen.add(c)
            uniq.append(c)
    return uniq


def inspect_status(kernel_ok=False, proxies_map=None, kernel_rules=None,
                   proxy_override_str="", no_proxy_str=""):
    """只读检查全局覆写文件状态与内核实时规则命中情况。"""
    settings = load_override_settings()
    merge_has_broken_key = False
    merge_exists = bool(paths.MERGE_YAML and os.path.isfile(paths.MERGE_YAML))
    if merge_exists:
        try:
            with open(paths.MERGE_YAML, "r", encoding="utf-8") as f:
                for line in f:
                    if re.match(r"^prepend-rules:\s*$", line.strip()):
                        merge_has_broken_key = True
                        break
        except Exception:
            pass

    script_managed = _read_script_managed_config() is not None

    routing = {"primary": "GLOBAL", "sync_groups": ["GLOBAL"], "selectors": ["GLOBAL"]}
    target_group = settings["targetPolicy"]
    exit_node = ""
    if kernel_ok and proxies_map is not None:
        routing = clash_api.detect_routing_groups(proxies_map)
        if target_group == "AUTO" or target_group not in proxies_map:
            target_group = routing["primary"]
        exit_node = clash_api.resolve_exit_node(target_group, proxies_map)
    elif target_group == "AUTO":
        target_group = paths.GROUPS[0] if paths.GROUPS else "GLOBAL"

    desired_specs = settings["rules"] if settings["enabled"] else []
    active_matched = 0
    shadowed = []
    if kernel_ok and kernel_rules is not None and desired_specs:
        # Mihomo /rules 返回的 type 形如 DomainSuffix / Domain / DomainKeyword
        type_map = {
            "domainsuffix": "DOMAIN-SUFFIX",
            "domain": "DOMAIN",
            "domainkeyword": "DOMAIN-KEYWORD",
            "domainregex": "DOMAIN-REGEX",
            "geosite": "GEOSITE",
            "geoip": "GEOIP",
            "ipcidr": "IP-CIDR",
            "ipcidr6": "IP-CIDR6",
            "processname": "PROCESS-NAME",
        }
        top_index = {}
        first_direct_google = None
        for idx, item in enumerate(kernel_rules):
            rt = type_map.get(str(item.get("type") or "").replace("-", "").lower(),
                              str(item.get("type") or "").upper())
            pl = str(item.get("payload") or "").lower()
            px = str(item.get("proxy") or "")
            if (rt, pl) not in top_index:
                top_index[(rt, pl)] = (idx, px)
            if first_direct_google is None and px.upper() == "DIRECT" and (
                "google" in pl or "gemini" in pl or "antigravity" in pl
            ):
                first_direct_google = (idx, "%s,%s,%s" % (rt, item.get("payload"), px))

        for spec in desired_specs:
            parts = spec.split(",")
            if len(parts) < 2:
                continue
            key = (parts[0].upper(), parts[1].lower())
            hit = top_index.get(key)
            if hit is not None:
                idx, px = hit
                expected_pol = parts[2].upper() if len(parts) >= 3 else None
                if expected_pol:
                    if px.upper() == expected_pol:
                        active_matched += 1
                elif px.upper() not in ("DIRECT", "REJECT", "REJECT-DROP"):
                    active_matched += 1
                    if first_direct_google and idx > first_direct_google[0]:
                        shadowed.append("%s 排在 `%s` 之后" % (spec, first_direct_google[1]))

    conflicts = check_bypass_conflicts(proxy_override_str, no_proxy_str, desired_specs)

    return {
        "settings": settings,
        "merge_exists": merge_exists,
        "merge_has_broken_key": merge_has_broken_key,
        "script_managed": script_managed,
        "routing": routing,
        "target_group": target_group,
        "exit_node": exit_node,
        "total_rules": len(desired_specs),
        "active_rules": active_matched,
        "all_active": (len(desired_specs) == 0) or (active_matched == len(desired_specs) and not shadowed),
        "shadowed": shadowed,
        "bypass_conflicts": conflicts,
    }


def apply_override(settings=None, reload_kernel=True):
    """写入 config.json + Merge.yaml + Script.js，并热重载当前运行中的 Clash 内核。"""
    if settings is None:
        settings = load_override_settings()
    else:
        settings = dict(settings)
        settings["rules"] = parse_rules_text("\n".join(settings.get("rules") or []))

    logs = []
    ok = True

    # 1) 保存到 config.json
    try:
        save_override_settings(settings)
        logs.append("已保存覆写配置（%d 条规则）" % len(settings["rules"]))
    except Exception as exc:
        ok = False
        logs.append("保存 config.json 失败：%s" % exc)

    # 2) 写 Merge.yaml 與 Script.js
    if paths.PROFILES_DIR and os.path.isdir(paths.PROFILES_DIR):
        try:
            bak_m = _backup(paths.MERGE_YAML)
            with open(paths.MERGE_YAML, "w", encoding="utf-8", newline="\n") as f:
                f.write(build_merge_yaml(settings))
            logs.append("已写入全局 Merge.yaml%s" % ("（已备份）" if bak_m else ""))
        except Exception as exc:
            ok = False
            logs.append("写入 Merge.yaml 失败：%s" % exc)

        try:
            bak_s = _backup(paths.SCRIPT_JS)
            with open(paths.SCRIPT_JS, "w", encoding="utf-8", newline="\n") as f:
                f.write(build_script_js(settings))
            logs.append("已写入全局 Script.js%s" % ("（已备份）" if bak_s else ""))
        except Exception as exc:
            ok = False
            logs.append("写入 Script.js 失败：%s" % exc)
    else:
        ok = False
        logs.append("未找到 Clash Verge profiles 目录：%s" % paths.PROFILES_DIR)

    # 3) 热重载当前内核配置（保留原模式与各分组节点选择）
    if reload_kernel:
        try:
            cur_cfg = clash_api.configs()
            cur_mode = cur_cfg.get("mode") or "rule"
            proxies_map = clash_api.proxies().get("proxies") or {}
            routing = clash_api.detect_routing_groups(proxies_map)

            saved_selections = {}
            for gname, ginfo in proxies_map.items():
                if isinstance(ginfo, dict) and ginfo.get("type") == "Selector" and ginfo.get("now"):
                    saved_selections[gname] = ginfo["now"]

            target_group = settings.get("targetPolicy") or "AUTO"
            if target_group == "AUTO" or target_group not in proxies_map:
                target_group = routing["primary"]

            final_rules = materialize_rules(
                settings["rules"] if settings.get("enabled", True) else [],
                target_group,
            )
            patched, pmsg = patch_runtime_clash_yaml(
                paths.CLASH_YAML,
                final_rules,
                force_ipv6_off=bool(settings.get("forceIpv6Off", True)),
            )
            logs.append(pmsg)
            if patched:
                clash_api.reload_configs(paths.CLASH_YAML)
                # 恢复模式与之前选定的节点
                patch_body = {"mode": cur_mode}
                if settings.get("forceIpv6Off", True):
                    patch_body["ipv6"] = False
                clash_api.patch_configs(patch_body)
                for gname, chosen in saved_selections.items():
                    try:
                        clash_api.select(gname, chosen)
                    except Exception:
                        pass
                logs.append("内核已热重载：%d 条强制规则 → 分组「%s」" % (len(final_rules), target_group))
            else:
                ok = False
        except Exception as exc:
            ok = False
            logs.append("内核热重载失败：%s" % exc)

    return ok, logs
