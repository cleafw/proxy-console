# AI 代理工坊（AI Proxy Studio）

通用 AI 代理网络测试与修改工具。在 Clash Verge 规则模式下保持国内直连，按目标为 **Integrity**（Antigravity / Gemini / Google）、**Codex**、**ChatGPT**、**Claude** 强制走合格代理，并提供连通性 / 出口地区探测、一键应用与回滚。

原名 Proxy Console；目录名 `proxy-console` 保持不变，避免打断现有快捷方式与脚本。

## 运行

双击桌面 `Proxy Console` / 更新后的 `AI 代理工坊` 快捷方式、项目内 `run.cmd`，或：

```powershell
E:\Environment\Python310\pythonw.exe src\main.py
```

启动约 600ms 后自动深度检查（含 Integrity 地区实测）。侧栏「目标」页可测 Codex / ChatGPT / Claude。

## 七个页面

| 页面 | 作用 |
|---|---|
| 总览 | 四路端口一致性、状态卡、规则/全局切换、问题清单、一键修复 |
| 目标 | Integrity / Codex / ChatGPT / Claude：测试网络、应用或移除强制代理规则、回滚 |
| 覆写 | 可视化管理全局扩展覆写；可按「目标」已启用项填充规则 |
| 节点 | 测合格并切换（Google + Gemini 双重实测） |
| 启动 | 带代理参数拉起 Antigravity |
| 设置 | 亮/暗主题、混合端口、系统代理（保护 ProxyOverride）、环境变量、Chrome 检测 |
| 诊断 | 逐项 Pass/Fail 报告（含 Chrome 系），可复制 |

## 外观主题

- 顶栏「亮色 / 暗色」或「设置 → 外观主题」切换
- 偏好写入 `data/settings.json` 的 `theme`（`light` / `dark`），下次启动恢复
- 视觉对齐 VCT/Evidlane：青绿可操作、同层同色（日志/表格不比卡片更黑）

## Chrome 系检测

启动刷新时检测本机 Chrome / Edge / Chromium 是否安装、是否在运行：

- 已运行：总览不额外打扰
- 已安装未启动：总览提示先打开浏览器
- 未安装：总览 / 设置给出可点击下载链接

下载地址默认 `https://github.com/Hibbiki/chromium-win64/releases`，可在根目录 `config.json` 的 `chromeDownloadUrl` 修改。

## 规划与文档

- `docs/universal-ai-proxy-plan.md` — 通用化规划与验收
- `docs/prd.md` / `docs/architecture.md` / `docs/stories.md` — 原 BMAD 三件套（仍有效的链路/覆写设计）

## 目录结构

```
proxy-console/
├─ run.cmd
├─ config.json          # 机器路径 + services + override
├─ assets/icon.ico
├─ docs/
├─ tools/
└─ src/
   ├─ main.py
   ├─ core/  paths · clash_api · override · checks · actions · targets
   └─ ui/    theme · widgets · pages · main_window
```

## 验收手测

1. 启动窗口标题为「AI 代理工坊」
2. 打开「目标」→ 四张服务卡可见
3. 点 Integrity「测试网络」→ 有 Google/Gemini 结论
4. 勾选 Codex 或 Claude →「应用规则」→「覆写」页规则含对应域名
5. 「移除此目标规则」后对应域名消失；总览/节点/启动仍可用
