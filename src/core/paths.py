# -*- coding: utf-8 -*-
"""路径与默认值集中管理。

项目自包含：所有机器相关配置都在项目根 `config.json`，
换机器 / 换安装路径只改这一个文件，本文件只做推导。
"""
import json
import os

CORE_DIR = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(os.path.dirname(CORE_DIR))
DATA_DIR = os.path.join(APP_DIR, "data")
LOG_FILE = os.path.join(DATA_DIR, "app.log")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
CONFIG_FILE = os.path.join(APP_DIR, "config.json")
ICON = os.path.join(APP_DIR, "assets", "icon.ico")


def _load_config():
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


CONFIG = _load_config()
CONTROLLER = CONFIG.get("controllerUrl", "http://127.0.0.1:9097")
CLASH_YAML = CONFIG.get("configPath", "")
ANTIGRAVITY_EXE = CONFIG.get("antigravityExe", "")
VERGE_DIR = os.path.dirname(CLASH_YAML) if CLASH_YAML else ""
CONFIG_YAML = os.path.join(VERGE_DIR, "config.yaml") if VERGE_DIR else ""
DEFAULT_PORT = int(CONFIG.get("fallbackPort", 7998))
DEFAULT_BYPASS = CONFIG.get("proxyBypassList", "127.0.0.1;localhost;::1;<local>")
NO_PROXY = CONFIG.get("noProxy", "127.0.0.1,localhost,::1,*.local")
GROUPS = list(CONFIG.get("syncGroups", ["Flybit"]))
VERIFY_URLS = list(CONFIG.get("verifyUrls", [
    "https://generativelanguage.googleapis.com",
    "https://daily-cloudcode-pa.googleapis.com",
    "https://oauth2.googleapis.com",
]))


def ensure_dirs():
    os.makedirs(DATA_DIR, exist_ok=True)


def load_settings():
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_settings(data):
    ensure_dirs()
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)