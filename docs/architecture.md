# 架构｜Proxy Console

- 版本：1.1
- 日期：2026-12-16
- 角色：BMAD · Architect

---

## 1. 技术选型

| 方案 | 结论 | 理由 |
|---|---|---|
| **PyQt5** | ✅ 采用 | 本机已安装；原生窗口；QSS 可做现代深色 UI；与现有 Python 运维脚本同栈 |
| Electron + HTML | ❌ | 需 npm 安装约 200MB，启动慢，对单机小工具过重 |
| tkinter | ❌ | 表现力不足，做不出卡片、状态灯、圆角 |
| 本地 Web + 浏览器 | ❌ | 多一个标签页与地址栏，体验割裂 |
| pywebview | ❌ | 未安装，需额外依赖，违背 NFR-1 |

## 2. 分层

```
┌──────────────── UI 层（PyQt5）────────────────┐
│ MainWindow · Pages · Widgets · Theme(QSS)     │
└───────────────────┬──────────────────────────┘
                    │ 信号槽（结果回传，不阻塞）
┌───────────────────▼──────────────────────────┐
│ 应用层 actions.py（一键修复 / 启动 / 测合格并切换）  │
└───────────────────┬──────────────────────────┘
┌───────────────────▼──────────────────────────┐
│ 领域层 checks.py（端口一致性 / ipv6 / 代理…） │
└───────────────────┬──────────────────────────┘
┌───────────────────▼──────────────────────────┐
│ 基础设施 clash_api.py · winreg · subprocess   │
└──────────────────────────────────────────────┘
```

## 3. 关键设计决策

| ID | 决策 | 依据 |
|---|---|---|
| D1 | **端口真源以 `config.yaml` 为准**，`verge.yaml: verge_mixed_port` 仅参考 | 2026-12-10 实测：2.5.10 只读 `config.yaml`，`verge_mixed_port` 失效，导致 7897/7998 错配 |
| D2 | 节点合格性用**实测**（`google.com` 200 不跳 `.hk` + Gemini 不锁区），不按名字；「测合格并切换」仅用地区名影响探测优先级 | 节点会漂移；名字匹配既误报又覆盖用户手选；全量双重实测过慢，故 delay 过滤 + 限量探测 |
| D3 | 四路端口一致性检查：内核 `/configs`、`config.yaml`、WinINET、HKCU 环境变量 | UI 灰色开关的本质是「系统代理端口 ≠ 内核端口」，少看一路就会误判 |
| D4 | 修复动作一律「先检查、再写、写前备份」，幂等 | 用户会连点；GUI 不能越修越坏 |
| D5 | 不自建代理、不接管 TUN | 与 Clash Verge / UU 远程职责冲突 |
| D6 | 长任务走 `QThreadPool + QRunnable`，结果用 Qt 信号回主线程 | 实测单次最长 8s，阻塞会假死 |
| D7 | 默认 `pythonw` 启动（无控制台），异常写 `app.log` | 双击体验 |
| D8 | 全局前置规则用 `Script.js` 持久化 + `clash-verge.yaml` 热重载（`PUT /configs?force=true`），清理 `Merge.yaml` 失效的 `prepend-rules` | Clash Verge 2.5+ 不合并 `Merge.yaml` 顶层 `prepend-rules`；`Script.js` 可跨订阅动态匹配主策略组 |
| D9 | 系统代理修改绝不覆盖 `ProxyOverride`，并检测强制代理域名是否被 `ProxyOverride` / `NO_PROXY` 误绕过 | 保护用户的国内直连绕过列表，同时防止强制代理域名因系统级绕过不进 Clash |

## 4. 数据流（以「一键修复」为例）

1. 用户点按钮 → `MainWindow._run_repair()`
2. 提交 `RepairTask(QRunnable)` 到线程池
3. 线程内：`checks.snapshot()` → 计算差异 → `actions.fix_*()` 逐项执行 → 再次 `snapshot()`
4. `TaskSignals.finished(dict)` 回主线程 → 刷新状态灯与日志
5. UI 线程只做渲染

## 5. 目录结构

```
app/
├─ run.cmd                   # 双击启动（pythonw）
├─ README.md
├─ docs/
│  ├─ prd.md
│  ├─ architecture.md
│  └─ stories.md
├─ assets/
│  └─ icon.ico
└─ src/
   ├─ main.py                # 入口：QApplication + 高 DPI
   ├─ core/
   │  ├─ paths.py            # 所有路径集中，换机只改这里
   │  ├─ clash_api.py        # mihomo REST（urllib）
   │  ├─ checks.py           # 只读检查，产出 snapshot
   │  └─ actions.py          # 修复/启动动作
   └─ ui/
      ├─ theme.py            # 配色 + QSS
      ├─ widgets.py          # Card / StatusDot / LogView / Toast
      ├─ pages.py            # 五个页面
      └─ main_window.py      # 侧栏 + 堆栈 + 线程调度
```

## 6. 风险与对策

| 风险 | 对策 |
|---|---|
| 写注册表后 Explorer 不刷新 | 写完调 `SendMessageTimeoutW(HWND_BROADCAST, WM_SETTINGCHANGE, "Environment")` |
| 客户端内存值覆盖 `config.yaml` | 同时 PATCH 内核 + 写文件；界面提示到设置页确认 |
| 无 curl | 节点实测用 `urllib` 走代理，不依赖外部 exe |
| 中文路径 / 编码 | 所有文件读写显式 `encoding='utf-8'`；`.py` 全部 UTF-8 |
| 高 DPI 模糊 | 启动前 `AA_EnableHighDpiScaling` + `AA_UseHighDpiPixmaps` |
| 误改用户配置 | 备份 `.bak.GUI-YYYYMMDD-HHMMSS`，设置页可打开备份目录 |

## 7. 安全边界

只读写 HKCU、Clash 配置目录、Antigravity 安装目录；不请求管理员、不改服务、不装驱动、不上传任何数据。