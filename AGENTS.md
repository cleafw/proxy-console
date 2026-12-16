# Proxy Console · 项目约定

## 这是什么

Proxy Console（桌面端 Clash 代理链路诊断、全局扩展覆写与规则模式保障 GUI，基于 PyQt5）。配套的命令行 Skill 在
`D:\Leaf\AI_Work\Skill\可执行技能\云与基础设施\Antigravity 免TUN强制代理\`：
命令行脚本负责批量/自动化，本项目负责日常可视化管理。两者共享同一套系统配置。

## 入口

- 桌面「Proxy Console」快捷方式 → `pythonw.exe src\main.py`
- 或双击 `run.cmd`

## 配置

- 所有机器相关路径及全局扩展覆写配置在根 `config.json`（其中 `override` 字段持久化强制代理规则与全局覆写开关）。
- GUI 自身偏好（如上次端口）存 `data/settings.json`。
- 运行日志：`data/app.log`（`pythonw` 无控制台时用于排查）。

## 修改约定

- 改 UI 前后可用 `tools/shot.py`（离屏）或 `tools/live_shot.py`（真窗）检查渲染布局。
- 改完必须编译：`E:\Environment\Python310\python.exe -m py_compile src/main.py src/core/*.py src/ui/*.py`。
- 涉及写操作（端口 / 全局覆写 `Merge.yaml` & `Script.js` & `clash-verge.yaml` / 系统代理 / 环境变量），确认有 `.bak.GUI-*` 备份，且修改系统代理时不得覆盖用户的 `ProxyOverride`。
- 不接管 TUN、不请求管理员权限、不修改系统服务。
- 文档与行为不一致时以代码为准，并同步文档。

## 文档

- `README.md` — 使用说明与目录
- `docs/prd.md` / `docs/architecture.md` / `docs/stories.md` — BMAD 三件套

## 已知边界

- 依赖 PyQt5（本机 `E:\Environment\Python310` 已装，零额外依赖）。
- 端口真源是 Clash Verge 的 `config.yaml`；2.5.10 起 `verge.yaml: verge_mixed_port` 已失效。
- Clash Verge 2.5+ 的 `Merge.yaml` 不合并顶层 `prepend-rules:`，前置规则持久化真源为全局 `profiles/Script.js`，即时生效通过修补运行时 `clash-verge.yaml` + `PUT /configs?force=true` 热重载完成。
- 节点合格性用双重实测（`google.com` 200 不跳 `.hk` + Gemini 接口/网页不锁区），不按名字判断。
