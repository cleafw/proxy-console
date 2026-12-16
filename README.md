# Proxy Console

把「看清状态 → 全局扩展覆写 → 一键修复 → 节点实测切换 → 启动 Antigravity」收敛到一个窗口。基于 PyQt5，零额外第三方依赖，支持在 **规则模式（Rule Mode）** 下稳定保持国内网站直连、Gemini / Google / Antigravity 始终强制走合格代理节点。

## 运行

双击桌面快捷方式 `Proxy Console`、项目内 `run.cmd`，或执行：

```powershell
E:\Environment\Python310\pythonw.exe src\main.py
```

启动后 600ms 自动做一次深度检查（含规则生效校验及 Google + Gemini 地区实测），之后可随时点右上角「刷新」。

## 六个页面

| 页面 | 作用 |
|---|---|
| 总览 | 四路端口一致性、四个核心状态卡、规则/全局模式快捷切换、问题清单、一键修复 |
| 覆写 | 可视化管理 Clash Verge 全局扩展覆写（`Script.js` + `Merge.yaml`），自定义始终走代理的域名列表，保存后免重启即时热重载内核 |
| 节点 | 自动识别当前订阅主策略组，逐节点实测真实延迟与 Google + Gemini 地区解锁状态，多组同步切换（不影响直连组） |
| 启动 | 配置 bypass / 是否禁 QUIC，一键带代理参数拉起 Antigravity；可强制结束残留进程 |
| 设置 | 修改混合端口（四路同步）、开关系统代理（只读保护原有 `ProxyOverride` 绕过设置）、查看/重设/清理 8 个代理环境变量 |
| 诊断 | 逐项 Pass/Fail 报告（含全局覆写、绕过列表冲突与 Gemini 锁区检测），可一键复制 |

## 核心设计要点

- **规则模式下稳定防锁区**：解决 Clash Verge Rev 2.5+ 中 `Merge.yaml` 顶层 `prepend-rules` 不合并进 `rules` 的问题。通过「覆写」页同时维护干净的 `Merge.yaml`、跨订阅自适应策略组的全局 `Script.js`（更新或切换任何订阅都不失效），并调用 Mihomo `PUT /configs?force=true` 即时热重载生效。
- **不破坏系统代理绕过设置**：开关系统代理仅读写 `ProxyEnable` 与 `ProxyServer`，绝不覆盖用户在 Clash Verge / Windows 中设置的 `ProxyOverride` 绕过列表，同时自动检测绕过列表是否误包含了强制代理域名。
- **端口真源以 `config.yaml` 为准**（Clash Verge 2.5.10 起 `verge.yaml: verge_mixed_port` 已失效）。
- **Google + Gemini 双重实测**：不仅检测 `google.com` 返回 200 且不跳 `.hk`，还直接探测 Gemini 接口与网页端是否锁区（精准识别香港等受限节点），实测完毕自动恢复原节点。
- 所有写操作先备份为 `*.bak.GUI-YYYYMMDD-HHMMSS`。
- 只写 HKCU 与用户配置目录，不需要管理员权限，不接管 TUN。

## 文档

- `docs/prd.md` — 需求与验收标准
- `docs/architecture.md` — 技术选型、分层、决策与风险
- `docs/stories.md` — Epic / Story 验收清单

## 目录结构

```
proxy-console/
├─ run.cmd
├─ config.json
├─ assets/icon.ico
├─ docs/
├─ tools/  make_shortcut · shot · live_shot
└─ src/
   ├─ main.py
   ├─ core/  paths · clash_api · override · checks · actions
   └─ ui/    theme · widgets · pages · main_window
```
