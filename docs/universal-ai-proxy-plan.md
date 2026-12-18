# 规划｜通用 AI 代理修改工具（MVP）

- 日期：2026-12-18
- 基线项目：`D:\Leaf\AI_Work\Project\MyProject\proxy-console`
- 状态：已按本规划落地 MVP

---

## 1. 项目定位与改名

| 项 | 内容 |
|---|---|
| 原名称 | Proxy Console（偏 Antigravity / Gemini 单场景） |
| 新名称 | **AI 代理工坊**（英文副标：AI Proxy Studio） |
| 一句话 | 面向多 AI 代理的本机 Clash 网络探测、分流规则修改与一键回滚工具，配合 Claude / Codex / ChatGPT / Antigravity 日常使用 |

**为何选本仓库**：桌面快捷方式与上一轮对话均指向本项目；已具备 Clash Verge 覆写、节点实测、地区锁区探测与热重载，与「网络测试 → 修改代理」最匹配。磁盘上无独立名为 integrity 的源码仓；用户口中的 **Integrity** 对应本工具既有的 Antigravity / Gemini / Google **地区完整性**探测与强制代理能力。

## 2. 可行性结论

| 能力 | 结论 |
|---|---|
| 加 Codex / ChatGPT / Claude 探测 | ✅ 复用 `checks` + curl 经 mixed-port 实测即可 |
| 按服务分流 / 强制代理 | ✅ 复用 `override.apply_override`（Script.js + Merge.yaml + 热重载） |
| 与 Claude 配合 | ✅ 提供 Claude 域名规则与连通性探测；不接管 Claude 进程本身 |
| 架构限制 | 仍依赖本机 Clash Verge；不自建代理、不改 TUN；写操作边界仍是 HKCU + Verge 用户目录 |

**最小改造**：新增「目标服务」配置层 +「目标」页；探测与规则按服务拆分，合并后仍走现有覆写管线。现有 Integrity（Gemini）能力不回退。

## 3. 信息架构与界面

侧栏导航（7 页）：

1. **总览** — 端口一致性、问题清单、一键修复（保留）
2. **目标** — 🆕 Integrity / Codex / ChatGPT / Claude 四卡：测网络、看结果、应用/移除规则
3. **覆写** — 全局规则编辑器（可查看合并后的全量规则）
4. **节点** — 测合格并切换（Integrity/Gemini 合格标准为主，保留）
5. **启动** — Antigravity 带代理启动（保留）
6. **设置** — 端口 / 系统代理 / 环境变量
7. **诊断** — 逐项报告（含多目标探测摘要）

每目标卡：启用态 · 探测结果（HTTP / 出口地区 / 详情）·「测试」·「应用规则」·「移除此目标规则」。

## 4. 功能清单（MVP）

- 连通性与出口 IP/地区探测（经 Clash mixed-port）
- 按服务的强制代理域名预设与合并应用
- 一键应用已启用目标 / 按目标移除规则 / 写前备份可回滚
- 运行日志（启动页日志 + 动作回写）
- **不**接管 Clash 订阅购买、不替代 Clash Verge UI、不写系统级 TUN

## 5. 与 Clash / 系统代理的边界

| 本工具做 | 本工具不做 |
|---|---|
| 读/写 Verge `Script.js` / `Merge.yaml` / `config.yaml` | 管理订阅节点源 |
| 调 Mihomo API 测延迟、切节点、热重载 | 修改 `ProxyOverride` 绕过列表内容 |
| 开关系统代理的 Enable/Server（端口对齐） | 管理员权限 / 服务安装 |
| 为 Antigravity 注入启动代理参数 | 伪造或绕过各厂商账号风控 |

## 6. 实施步骤与验收

1. 写本规划文档 → 2. `targets` 服务目录 + 探测 → 3. 「目标」页 + 改名 → 4. 串应用/回滚 → 5. `py_compile` + 启动冒烟

验收：

- [ ] 窗口标题与侧栏品牌为「AI 代理工坊」
- [ ] 「目标」页可见四张服务卡
- [ ] Integrity 测试仍能报 Gemini/Google 地区结果
- [ ] 对 Codex/ChatGPT/Claude 点「应用规则」后覆写规则含对应域名，且可移除
- [ ] 现有总览 / 覆写 / 节点 / 启动路径可用
