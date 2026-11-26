<div align="center">
  <img src="./assets/logo.svg" alt="Antigravity Monitor Logo" width="84" height="84" />
  <h1>Antigravity Monitor</h1>
  <p>
    面向 <strong>Google Antigravity 2.0 桌面端</strong> 的零 Token 消耗本地监控插件与悬浮微件<br />
    左下角悬浮迷你额度胶囊 · 实时上下文占用环 · 精确缓存命中率 · 每日用量热力日历
  </p>
  <p>
    <img src="https://img.shields.io/badge/Antigravity-2.0%20MCP%20App%20%26%20Sidecar-6366F1?style=flat-square" alt="Antigravity 2.0 MCP App & Sidecar" />
    <img src="https://img.shields.io/badge/Python-3.9%2B-38BDF8?style=flat-square" alt="Python 3.9+" />
    <img src="https://img.shields.io/badge/Dependencies-Zero-34D399?style=flat-square" alt="Zero Dependencies" />
    <img src="https://img.shields.io/badge/License-MIT-94A3B8?style=flat-square" alt="MIT License" />
  </p>
</div>

---

## 项目简介

在日常使用 **Google Antigravity 2.0 桌面端** 时，通常需要频繁关注两项指标：
1. **Gemini 5h / 周额度与 Claude & GPT 额度还剩多少？**
2. **当前对话上下文占用多少、缓存命中率是否健康？**

本项目基于开源插件 [Xieduuu/antigravity-quota-monitor](https://github.com/Xieduuu/antigravity-quota-monitor)（`v0.3.1`）扩展而来，在完整保留原生 **MCP Apps（SEP-1865）监控面板** 与 **生命周期 Hooks** 的基础上，新增了 **Windows 桌面左下角悬浮迷你额度胶囊** 与 **Antigravity Sidecar 自启动支持**，实现打开 Antigravity 即可直观查看实时余量与上下文进度。

- **零额外模型 Token 消耗**：所有面板刷新与数据采集均在本地完成，`app_*` 工具均声明为 `visibility: ["app"]`，对大模型完全不可见。
- **零第三方依赖**：纯 Python 标准库（`http.client`、`sqlite3`、`tkinter`、`ctypes`）+ 单文件自包含前端 `ui/app.html`，无需 `pip install` 或 `npm install`。

---

## 核心特性

### 1. 左下角悬浮迷你额度胶囊（Windows Sidecar / 独立微件）
由于 Antigravity 2.0 桌面端暂未向插件开放状态栏自定义图标 API，本项目通过纯 Python 标准库（`tkinter` + `ctypes`）提供轻量桌面微件 [`server/floating_badge.py`](./server/floating_badge.py)：

- **折叠胶囊态（`82×44` dp，DPI 感知）**：
  - 自动读取显示器可用工作区（`MonitorFromPoint` / `SystemParametersInfoW`），默认停靠在左下角任务栏与设置图标上方，避免遮挡常用入口。
  - 实时显示 **Gemini（左绿环 `G`）与 Claude & GPT（右蓝环 `C`）双分半环进度**（上半弧为 5h 额度、下半弧为周额度），以及底部细条指示当前会话上下文占用率。
- **点击展开详情浮窗（`352×372` dp）**：
  - 左键单击胶囊向上展开详细卡片，查看 **Gemini Models（5h / 周）**、**Claude & GPT（5h / 周）**、重置倒计时，以及 **当前会话上下文占用 / 缓存命中率 / 本轮净增**。
  - 内置「刷新」（跳过缓存强制同步本机额度）、「归位」（复位至默认停靠位）、「退出」操作。
- **桌面交互与生命周期联动**：
  - 支持左键拖拽移动、双击快速刷新、右键菜单（刷新 / 展开收起 / 归位左下角 / 切换窗口时自动隐藏 / 切换总在最前 / 退出）。
  - 内置 Windows 命名互斥锁（`Local\AntigravityQuotaFloatingBadgeMutex`）防止重复多开。
  - 支持 `--follow-antigravity` 模式：当 Antigravity 最小化或切换焦点至其他窗口时自动隐藏（可通过右键菜单关闭），切回 Antigravity 时自动恢复，并在主程序退出后自动关闭。
- **Sidecar 自动拉起 + 一键静默启动**：
  - 已在 [`sidecars/floating-badge/sidecar.json`](./sidecars/floating-badge/sidecar.json) 注册 Sidecar，Antigravity 启动时会自动发现并拉起。
  - 也可随时双击根目录 [`launch_quota_badge.vbs`](./launch_quota_badge.vbs) 或运行 [`scripts/start_badge.ps1`](./scripts/start_badge.ps1) 无窗口静默启动。

### 2. MCP Apps 双入口监控面板
- **右侧辅助栏（`aux_pane` → `额度与上下文`）**：紧凑单列视图，适合边对话边观察上下文增长。
- **左侧导航栏（`global` → `用量与额度`）**：宽屏双列总览，集中查看：
  - **两大额度池**：`Gemini Models`（5h / 周）与 `Claude & GPT models`（5h / 周），直连本机 Language Server 的 `RetrieveUserQuotaSummary` 接口，并支持 `external_quota.json` 兜底。
  - **当前会话上下文**：上下文占用环、本轮净增、构成条（系统与工具 / 对话与思考 / 工具输出与历史）、缓存命中率、等效 API 美元估值与 Cache 节省金额，支持按官方对话名称切换会话。
  - **全局统计与热力日历**：今日 / 本月 / 累计 Token 用量、按模型分布与 5 级每日用量热力日历。

### 3. 会话生命周期追踪 Hook
- 通过 [`hooks.json`](./hooks.json) 与 [`server/hook_tracker.py`](./server/hook_tracker.py) 在 `SessionStart`、`PostInvocation`、`PostToolUse`、`Stop` 事件时更新 `${PLUGIN_DATA}/active_session.json`，让悬浮胶囊与面板自动跟随当前活跃会话。

---

## 目录结构

```text
antigravity-monitor/
├── plugin.json                        # Antigravity 插件清单
├── mcp_config.json                    # MCP Server 启动配置（${PLUGIN_ROOT} / ${PLUGIN_DATA}）
├── hooks.json                         # 生命周期钩子配置
├── launch_quota_badge.vbs             # Windows 双击静默启动悬浮胶囊
├── LICENSE                            # MIT 开源协议
├── README.md                          # 项目说明文档
├── assets/
│   └── logo.svg                       # 插件矢量图标
├── scripts/
│   ├── deploy_to_plugin.ps1           # Windows 一键部署同步到 Antigravity 插件目录
│   ├── package.ps1                    # 清理缓存并打包发布 ZIP 到 dist/
│   └── start_badge.ps1                # PowerShell 静默启动悬浮胶囊
├── server/
│   ├── data_engine.py                 # transcript.jsonl 解析、上下文统计、日历与额度聚合
│   ├── floating_badge.py              # Windows 左下角悬浮迷你额度胶囊
│   ├── hook_tracker.py                # 生命周期 Hook 接收器
│   ├── live_quota.py                  # 本机 Language Server 额度查询
│   ├── mcp_server.py                  # 纯 Python 标准库 MCP Apps Server（支持 --preview）
│   └── updater.py                     # 手动触发的 GitHub Release 检查与更新模块
├── sidecars/
│   └── floating-badge/
│       └── sidecar.json               # Antigravity Sidecar 自启动声明
└── ui/
    └── app.html                       # 单文件自包含自适应交互面板
```

---

## 快速安装与使用

**前置要求**：
- 已安装 **Python 3.9+**（Windows 需确保 `python` / `pythonw` 在 `PATH` 中可用，且包含标准库 `tkinter`）。
- 无需安装任何第三方 Python 或 Node.js 依赖包。

### Windows 一键部署（推荐）

在仓库根目录打开 PowerShell 运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\deploy_to_plugin.ps1
```

脚本会将插件文件同步至 `%USERPROFILE%\.gemini\config\plugins\antigravity-quota-monitor\`。部署后：
1. **查看悬浮小图标**：重启 Antigravity 后由 Sidecar 自动拉起，或直接双击 [`launch_quota_badge.vbs`](./launch_quota_badge.vbs) / 运行 `.\scripts\start_badge.ps1` 立即启动。
2. **打开右侧监控面板**：展开右上角辅助栏 → 点击 **`+`** → 选择 **额度与上下文**。
3. **打开全局统计页**：在左侧导航插件菜单点击 **用量与额度**。

### 手动安装（通用）

将以下文件与目录复制到 `~/.gemini/config/plugins/antigravity-quota-monitor/`：
- `plugin.json`、`mcp_config.json`、`hooks.json`、`assets/`、`server/`、`ui/`
- （Windows 如需 Sidecar 悬浮胶囊）额外复制 `sidecars/`、`launch_quota_badge.vbs`、`scripts/`

> **提示**：macOS / Linux 若仅提供 `python3`，请将 `mcp_config.json` 与 `hooks.json` 中的 `python` 改为 `python3`；`floating_badge.py` 的窗口联动与互斥锁主要针对 Windows 桌面环境设计。

---

## 本地调试与打包

### 1. 本地浏览器预览 MCP 面板 UI

```bash
python server/mcp_server.py --preview 8765
```

启动后在浏览器访问 `http://127.0.0.1:8765` 即可使用本机真实数据预览面板界面与交互。

### 2. 单独调试悬浮胶囊

```bash
python server/floating_badge.py --follow-antigravity
```

常用参数：
- `--data-dir <path>`：指定持久化数据目录（默认 `~/.gemini/antigravity/plugin_data/antigravity-quota-monitor`）
- `--refresh-sec <seconds>`：自动刷新间隔秒数（默认 `30`，最小 `10`）
- `--follow-antigravity`：跟随 `Antigravity.exe` 窗口显隐并在主程序退出后自动退出

### 3. 打包发布压缩包

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\package.ps1
```

运行后会在 `dist/` 目录生成 `antigravity-monitor-v<version>.zip`（自动排除 `__pycache__`、`.git` 等非分发文件）。

---

## 可选：外部额度文件（`external_quota.json`）

当本机桌面端暂未返回部分额度池时，可按如下格式写入 `${PLUGIN_DATA}/external_quota.json` 作为补充来源：

```json
{
  "updatedAt": "2026-11-22T06:30:00Z",
  "buckets": {
    "gemini_5h": { "remainingPct": 88, "resetsAt": "2026-11-22T10:48:00Z" },
    "gemini_weekly": { "remainingPct": 90, "resetsAt": "2026-11-28T09:30:00Z" },
    "claude_gpt_5h": { "remainingPct": 100 },
    "claude_gpt_weekly": { "remainingPct": 92, "resetsAt": "2026-11-28T06:30:00Z" }
  }
}
```

---

## 隐私与注意事项

- **本地优先**：日志扫描与额度查询仅在本地磁盘与回环地址（`127.0.0.1`）完成，不向任何第三方服务器上传对话或凭证数据。
- **更新模块说明**：`server/updater.py` 为上游插件的原地更新模块，仅在面板内手动点击检查更新时请求 GitHub Releases；若使用本项目的悬浮胶囊与 Sidecar 扩展，建议通过 Git 拉取或重新运行 `scripts/deploy_to_plugin.ps1` 更新，避免上游覆盖扩展文件。

---

## 致谢

- 上游基础项目：[Xieduuu/antigravity-quota-monitor](https://github.com/Xieduuu/antigravity-quota-monitor)
- 额度接口解析参考：[DYY-Studio/antigravity-model-usage](https://github.com/DYY-Studio/antigravity-model-usage) 与 [steipete/CodexBar](https://github.com/steipete/CodexBar)

## License

本项目基于 [MIT License](./LICENSE) 开源。
