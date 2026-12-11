# proxy-console · 项目约定

## 这是什么

网络代理控制台的 GUI（PyQt5）。配套的命令行 Skill 在
`D:\Leaf\AI_Work\Skill\可执行技能\云与基础设施\Antigravity 免TUN强制代理\`：
命令行脚本负责批量/自动化，本项目负责日常可视化操作。两者共享同一套系统配置。

## 入口

- 桌面「Antigravity 免TUN代理」快捷方式 → `pythonw.exe src\main.py`
- 或双击 `run.cmd`

## 配置

- 所有机器相关路径在根 `config.json`；与 Skill 的 `scripts/config.json` 内容一致，
  换机器时两处同步修改。
- GUI 自身偏好（如上次端口）存 `data/settings.json`。
- 运行日志：`data/app.log`（`pythonw` 无控制台时用于排查）。

## 修改约定

- 改 UI 前先用 `tools/shot.py`（离屏）或 `tools/live_shot.py`（真窗）看现状。
- 改完必须编译：`python -m py_compile src/main.py src/core/*.py src/ui/*.py`。
- 涉及写操作（端口 / 系统代理 / 环境变量 / 启动），确认有 `.bak.GUI-*` 备份。
- 不接管 TUN、不请求管理员权限、不修改系统服务。
- 文档与行为不一致时以代码为准，并同步文档。

## 文档

- `README.md` — 使用说明与目录
- `docs/prd.md` / `docs/architecture.md` / `docs/stories.md` — BMAD 三件套

## 已知边界

- 依赖 PyQt5（本机 `E:\Environment\Python310` 已装，零额外依赖）。
- 端口真源是 Clash Verge 的 `config.yaml`；2.5.10 起 `verge.yaml: verge_mixed_port` 已失效。
- 节点合格性用实测（`google.com` 200 且不跳 `.hk`），不按名字判断。