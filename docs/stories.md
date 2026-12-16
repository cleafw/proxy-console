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

**作为** 用户，**我想** 看到哪些节点真的能过 Google，**以便** 不靠猜。

验收：

- Given 点「实测全部」，Then 每个候选节点经代理访问 `google.com`，显示耗时与结论（合格/不合格/超时）
- Given 返回 200 且无跳转，Then 标记「合格」绿色；302 跳 `.hk` 标记「受限」红色
- Given 实测中，Then 按钮禁用并显示进度，UI 不卡

### Story 3.2 切换节点

验收：

- Given 选中一个合格节点，When 点「切换」，Then `PUT /proxies/GLOBAL` 且同步订阅组，状态立即刷新
- Given 切到不合格节点，Then 弹确认「该节点实测不合格，仍要切换？」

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