# Stories｜Proxy Console

- 版本：1.1
- 日期：2026-12-16
- 角色：BMAD · Scrum Master

> 每个 Story 的验收标准用 Given / When / Then 表述，可直接转成手工测试步骤。

---

## Epic 1｜状态可见

### Story 1.1 状态总览

**作为** 本机用户，**我想** 打开窗口就看到代理链路的关键状态，**以便** 不用翻日志判断哪里坏了。

验收：

- Given 内核在运行，When 打开总览页，Then 显示：内核端口/模式/TUN/ipv6、系统代理（真实注册表值）、出口节点、Antigravity 进程数
- Given 有任一项异常，Then 对应卡片显示橙色或红色，并在顶部汇总成一条「N 项异常」
- Given 全部正常，Then 顶部显示绿色「链路就绪」

### Story 1.2 诊断报告

**作为** 用户，**我想** 一键得到逐项结论，**以便** 贴给别人或留档。

验收：

- Given 点「运行诊断」，Then 逐项输出 Pass/Warn/Fail + 证据（端口号、HTTP 码、节点名）
- Given 点「复制报告」，Then 剪贴板得到纯文本，含时间戳
- Given 有 Fail，Then 每项后面给出「怎么修」一句话

---

## Epic 2｜一键修复

### Story 2.1 端口错配修复

**作为** 用户，**我想** 点一下就把四路端口对齐，**以便** 不再出现「系统代理开关变灰」。

验收：

- Given 内核 7897、系统代理 7998，When 打开 GUI，Then 红条提示「端口错配：内核 7897 / 系统代理 7998」
- Given 点「一键修复」，Then 内核 PATCH 到 7998、`config.yaml` 写入 7998、系统代理指向 7998、环境变量重设为 7998
- Given 修复完成，Then 四路端口一致，红条消失，且生成 `config.yaml.bak.GUI-*`

### Story 2.2 关闭 ipv6

验收：

- Given 内核 `ipv6=true`，When 点修复，Then 内核 `ipv6=false` 且 `config.yaml` 写入 `ipv6: false`
- Given 已为 false，Then 动作幂等，不重复写文件

### Story 2.3 环境变量重设

验收：

- Given HKCU 变量缺失或端口不符，When 点修复，Then 写入 8 个大小写变量并广播 `WM_SETTINGCHANGE`
- Given 变量已正确，Then 跳过并记一条「无需修改」

### Story 2.4 系统代理开关

验收：

- Given 系统代理关闭，When 打开开关，Then 注册表 `ProxyEnable=1`、`ProxyServer=127.0.0.1:<当前端口>`
- Given 端口与内核不一致，Then 开关旁提示「端口不一致，先修复」

---

## Epic 3｜节点

### Story 3.1 节点实测

**作为** 用户，**我想** 看到哪些节点真的能过 Google + Gemini，**以便** 不靠猜。

验收：

- Given 点「实测可见项」，Then 表格前 6 个节点经代理探测，显示延迟与结论（合格/锁区/超时），测完恢复原出口
- Given 返回 200 且无跳 `.hk` 且 Gemini 可用，Then 标记「合格」绿色；跳 `.hk` 或 Gemini 锁区标记警告色
- Given 实测中，Then 按钮禁用并显示进度，UI 不卡

### Story 3.2 切换节点

验收：

- Given 选中一个节点，When 点「切换到选中」或双击，Then 多组同步切换（GLOBAL + 主策略组 + AI/Google 组），状态立即刷新

### Story 3.3 测合格并切换

**作为** 用户，**我想** 一键找到合格出口并切过去，**以便** Antigravity / Gemini 不再因锁区报错。

验收：

- Given 点「测合格并切换」，Then 先并发测延迟，再对优先地区（美/日/新/台）最多 12 个可达节点做 Google + Gemini 实测；找到 ≥1 个合格后自动切到延迟最低的
- Given 搜索框有过滤词，Then 只测当前过滤结果
- Given 已找到 3 个合格，Then 提前结束探测并切换
- Given 全部不合格或超时，Then 恢复原出口，并提示可改搜索词重试
- Given 总览 Fail 层为「节点」或「Gemini 锁区」，When 点横幅「测合格并切换」，Then 跳到节点页并自动开测
- Given 切换成功且 Antigravity 仍在运行，Then 日志提示建议退出后再开

---

## Epic 4｜启动

### Story 4.1 带参数启动 Antigravity

验收：

- Given 端口已知，When 点「启动 Antigravity」，Then 进程启动，命令行含 `--proxy-server=http://127.0.0.1:<port>`、`--disable-quic`、bypass 列表
- Given 已有实例在运行，Then 提示「检测到 N 个进程，建议先退出」并提供「结束进程」按钮（需二次确认）

### Story 4.2 端口设置

验收：

- Given 在设置页改端口为 7998，When 保存，Then 内核 PATCH、`config.yaml` 写入、系统代理与环境变量同步更新
- Given 端口在当前 Windows 保留段 7898–7997，Then 警告「可能绑定失败，建议 7998」

---

## Definition of Done

- 代码可运行，`run.cmd` 双击出窗口
- 三个真实故障场景（端口错配 / ipv6 回弹 / 节点受限）都能在界面上复现并修复
- 所有写操作有备份
- 文档与实际行为一致