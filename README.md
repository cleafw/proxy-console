# 网络代理控制台

把「看清状态 → 一键修复 → 启动 Antigravity」收敛到一个窗口。基于 PyQt5，零额外依赖。

## 运行

双击 `run.cmd`，或：

```powershell
E:\Environment\Python310\pythonw.exe src\main.py
```

启动后 600ms 自动做一次深度检查（含节点实测），之后可随时点右上角「刷新」。

## 五个页面

| 页面 | 作用 |
|---|---|
| 总览 | 四路端口一致性、四个状态卡、当前问题清单、一键修复 |
| 启动 | 选 bypass / 是否禁 QUIC，一键带代理参数拉起 Antigravity；可强制结束进程 |
| 节点 | 列出 GLOBAL 组节点，实测前 6 个的 `google.com` 地区，一键切换 |
| 设置 | 改混合端口（四路同步）、开关系统代理、查看/重设 8 个环境变量 |
| 诊断 | 逐项 Pass/Fail 报告，可复制 |

## 设计要点

- **端口真源以 `config.yaml` 为准**（Clash Verge 2.5.10 起 `verge.yaml: verge_mixed_port` 已失效）
- **节点合格性用实测**（代理访问 `google.com` 返回 200 且不跳 `.hk`），不按名字判断
- 所有写操作先备份为 `*.bak.GUI-YYYYMMDD-HHMMSS`
- 长任务走线程池，UI 不阻塞
- 只写 HKCU，不需要管理员，不接管 TUN

## 文档（BMAD）

- `docs/prd.md` — 需求、验收标准
- `docs/architecture.md` — 技术选型、分层、决策与风险
- `docs/stories.md` — 4 个 Epic / 9 个 Story

## 目录

```
app/
├─ run.cmd
├─ assets/icon.ico
├─ docs/
└─ src/
   ├─ main.py
   ├─ core/  paths · clash_api · checks · actions
   └─ ui/    theme · widgets · pages · main_window
```

## 已知限制

- 需要本机已安装 PyQt5（当前 `E:\Environment\Python310` 已装）
- 节点实测最多同时测 6 个，每个 8 秒超时
- 若客户端内存里的端口与 `config.yaml` 不一致，改完后请在 Clash Verge 设置页确认一次
- 日志：`data/app.log`（无控制台启动时的异常记录）