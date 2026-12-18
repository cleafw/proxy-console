# -*- coding: utf-8 -*-
"""路径与默认值集中管理。

项目自包含：所有机器相关配置都在项目根 `config.json`，
换机器 / 换安装路径只改这一个文件，本文件只做推导。
"""
import json
import os
import shutil
import time

APP_NAME = "AI 代理工坊"
APP_NAME_EN = "AI Proxy Studio"
APP_TAGLINE = "Universal AI Proxy"

CORE_DIR = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(os.path.dirname(CORE_DIR))
DATA_DIR = os.path.join(APP_DIR, "data")
LOG_FILE = os.path.join(DATA_DIR, "app.log")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
CONFIG_FILE = os.path.join(APP_DIR, "config.json")
ICON = os.path.join(APP_DIR, "assets", "icon.ico")

DEFAULT_FORCE_RULES = [
    "DOMAIN-SUFFIX,gemini.google.com",
    "DOMAIN-SUFFIX,aistudio.google.com",
    "DOMAIN-SUFFIX,makersuite.google.com",
    "DOMAIN-SUFFIX,generativelanguage.googleapis.com",
    "DOMAIN-SUFFIX,alkalimakersuite-pa.clients6.google.com",
    "DOMAIN-SUFFIX,proactivebackend-pa.googleapis.com",
    "DOMAIN-SUFFIX,ai.google.dev",
    "DOMAIN-SUFFIX,deepmind.com",
    "DOMAIN-SUFFIX,deepmind.google",
    "DOMAIN-SUFFIX,googleapis.com",
    "DOMAIN-SUFFIX,antigravity.google",
    "DOMAIN-SUFFIX,antigravity-unleash.goog",
    "DOMAIN-SUFFIX,google.com",
    "DOMAIN-SUFFIX,gstatic.com",
    "DOMAIN-SUFFIX,googleusercontent.com",
    "DOMAIN-SUFFIX,goog",
]


def load_config():
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(cfg):
    if os.path.isfile(CONFIG_FILE):
        bak = "%s.bak.GUI-%s" % (CONFIG_FILE, time.strftime("%Y%m%d-%H%M%S"))
        try:
            shutil.copy2(CONFIG_FILE, bak)
        except Exception:
            pass
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.write("\n")


CONFIG = load_config()
CONTROLLER = CONFIG.get("controllerUrl", "http://127.0.0.1:9097")
CLASH_YAML = CONFIG.get("configPath", "")
ANTIGRAVITY_EXE = CONFIG.get("antigravityExe", "")
VERGE_DIR = os.path.dirname(CLASH_YAML) if CLASH_YAML else ""
CONFIG_YAML = os.path.join(VERGE_DIR, "config.yaml") if VERGE_DIR else ""
PROFILES_YAML = os.path.join(VERGE_DIR, "profiles.yaml") if VERGE_DIR else ""
PROFILES_DIR = os.path.join(VERGE_DIR, "profiles") if VERGE_DIR else ""
MERGE_YAML = os.path.join(PROFILES_DIR, "Merge.yaml") if PROFILES_DIR else ""
SCRIPT_JS = os.path.join(PROFILES_DIR, "Script.js") if PROFILES_DIR else ""

DEFAULT_PORT = int(CONFIG.get("fallbackPort", 7998))
DEFAULT_BYPASS = CONFIG.get("proxyBypassList", "127.0.0.1;localhost;::1;<local>")
NO_PROXY = CONFIG.get("noProxy", "127.0.0.1,localhost,::1,*.local")
GROUPS = list(CONFIG.get("syncGroups", ["Flybit"]))
VERIFY_URLS = list(CONFIG.get("verifyUrls", [
    "https://generativelanguage.googleapis.com",
    "https://daily-cloudcode-pa.googleapis.com",
    "https://oauth2.googleapis.com",
]))
# 未安装 Chrome 系时的下载占位（可在 config.json 覆盖 chromeDownloadUrl）
CHROME_DOWNLOAD_URL = CONFIG.get(
    "chromeDownloadUrl",
    "https://github.com/Hibbiki/chromium-win64/releases",
)
DEFAULT_THEME = "dark"


def ensure_dirs():
    os.makedirs(DATA_DIR, exist_ok=True)


def load_settings():
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_settings(data, merge=True):
    """写入 GUI 偏好。默认与现有 settings 合并，避免只存 port 时冲掉 theme。"""
    ensure_dirs()
    current = load_settings() if merge else {}
    if not isinstance(current, dict):
        current = {}
    if isinstance(data, dict):
        current.update(data)
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(current, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return current


def get_theme_mode():
    mode = str(load_settings().get("theme") or DEFAULT_THEME).lower()
    return "light" if mode == "light" else "dark"
