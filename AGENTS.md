# AI 代理工坊 · 项目约定

## 这是什么

AI 代理工坊（AI Proxy Studio，目录仍为 `proxy-console`）：桌面端 Clash 代理链路诊断、多 AI 目标强制分流与规则模式保障 GUI（PyQt5）。

配套命令行 Skill：
`D:\Leaf\AI_Work\Skill\可执行技能\云与基础设施\Antigravity 免TUN强制代理\`

## 入口

- 桌面快捷方式 → `pythonw.exe src\main.py`
- 或双击 `run.cmd`

## 配置

- 机器路径、`services`（Integrity/Codex/ChatGPT/Claude 启用态）、`override` 在根 `config.json`
- GUI 偏好：`data/settings.json`
- 日志：`data/app.log`

## 修改约定

- 改 UI 可用 `tools/shot.py` / `tools/live_shot.py`
- 改完编译：`E:\Environment\Python310\python.exe -m py_compile src/main.py src/core/*.py src/ui/*.py`
- 写操作须有 `.bak.GUI-*`；不覆盖 `ProxyOverride`；不接管 TUN、不求管理员
- 多目标规则逻辑在 `src/core/targets.py`；探测与 Integrity 地区判定仍可走 `checks.region_test`
- 文档与行为不一致时以代码为准

## 文档

- `README.md`
- `docs/universal-ai-proxy-plan.md`
- `docs/prd.md` / `architecture.md` / `stories.md`
