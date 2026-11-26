<div align="center">
  <img src="./assets/logo.svg" alt="Antigravity Monitor Logo" width="80" height="80" />
  <h1>Antigravity Monitor</h1>
  <p>
    <strong>Google Antigravity 2.0 桌面端零 Token 监控插件与悬浮额度胶囊</strong><br />
    双环桌面悬浮胶囊 · 自动跟随切窗显隐 · 实时上下文占用环 · 缓存命中率与每日热力日历
  </p>
  <p>
    <img src="https://img.shields.io/badge/Antigravity-2.0%20MCP%20App%20%26%20Sidecar-6366F1?style=flat-square" alt="Antigravity 2.0" />
    <img src="https://img.shields.io/badge/Platform-Windows%20(Badge)%20%7C%20Cross--Platform%20(MCP)-38BDF8?style=flat-square" alt="Platform" />
    <img src="https://img.shields.io/badge/Dependencies-Zero%20(Python%203.9%2B)-34D399?style=flat-square" alt="Zero Dependencies" />
    <img src="https://img.shields.io/badge/License-MIT-94A3B8?style=flat-square" alt="MIT License" />
  </p>
</div>

---

## 这是什么？

**Antigravity Monitor** 基于开源插件 [Xieduuu/antigravity-quota-monitor](https://github.com/Xieduuu/antigravity-quota-monitor)（`v0.3.1`）构建与扩展，专为 **Google Antigravity 2.0 桌面端** 设计：

1. **不用切页面就能瞄一眼剩余额度**：在桌面左下角常驻一个轻量悬浮胶囊（Sidecar 自启动），一眼看清 **Gemini** 与 **Claude & GPT** 的 `5h` / `周` 额度以及当前对话上下文占用。
2. **不打扰其他软件工作**：支持跟随 `Antigravity.exe` 生命周期——当 Antigravity 最小化或你点击切换到其他窗口时自动隐藏，切回 Antigravity 自动出现。
3. **零额外模型 Token 消耗 & 零第三方依赖**：全部采用 Python 标准库 + 单文件 HTML 实现，面板内所有交互工具均声明 `visibility: ["app"]`，对大模型完全不可见。

---

## 核心功能

### 1. 左下角悬浮迷你额度胶囊（Windows）
由 [`server/floating_badge.py`](./server/floating_badge.py)（纯 `tkinter` + `ctypes`）提供：

- **极简折叠态（`82×44` dp，DPI 自适应）**：
  - 自动读取主工作区区域，默认停靠在左下角任务栏与设置图标上方，不遮挡常用操作区。
  - **双分半环进度**：左侧绿环 `G` 显示 **Gemini** 额度（上半弧 `5h`、下半弧 `周`），右侧蓝环 `C` 显示 **Claude & GPT** 额度（上半弧 `5h`、下半弧 `周`），底部细条实时指示当前会话上下文占比。
- **点击展开详情卡片（`352×372` dp）**：
  - 展示 **Gemini Models** 与 **Claude & GPT** 的 5h/周剩余百分比及重置倒计时。
  - 展示当前活跃会话的 **上下文占用、本轮净增与缓存命中率**。
  - 内置 **刷新**（跳过缓存强制向本机桌面端查询）、**归位**、**退出** 按钮。
- **窗口联动与桌面交互**：
  - **自动显隐**：Antigravity 最小化、被其他窗口切换失焦或位于其他虚拟桌面时自动隐藏，切回 Antigravity 立即恢复（可在右键菜单开关「切换窗口时自动隐藏」）。
  - **交互方式**：左键点击展开/收起、左键拖拽移动、双击强制刷新、右键菜单（刷新 / 展开收起 / 归位左下角 / 切换窗口时自动隐藏 / 切换总在最前 / 退出）。
  - **进程守护**：Windows 命名互斥锁防止多开；配合 `--follow-antigravity` 参数可在主程序退出后自动关闭。
  - **自启动与一键拉起**：通过 [`sidecars/floating-badge/sidecar.json`](./sidecars/floating-badge/sidecar.json) 注册为 Antigravity Sidecar，也可双击 [`launch_quota_badge.vbs`](./launch_quota_badge.vbs) 或执行 [`scripts/start_badge.ps1`](./scripts/start_badge.ps1) 无黑框静默启动。

### 2. MCP Apps 双入口监控面板
由 [`server/mcp_server.py`](./server/mcp_server.py) 与 [`ui/app.html`](./ui/app.html) 提供：

- **右侧辅助栏（`aux_pane` → `额度与上下文`）**：紧凑单列视图，适合边聊边看上下文趋势。
- **左侧导航栏（`global` → `用量与额度`）**：宽屏总览仪表盘，包含：
  - **实时额度池**：直连本机 Language Server 回环接口（`RetrieveUserQuotaSummary`），支持 [`external_quota.json`](#可选外部额度文件external_quotajson) 补充。
  - **当前会话上下文透视**：上下文占用环、本轮净增、三段构成条（系统与工具 / 对话与思考 / 工具输出与历史）、缓存命中率、等效 API 美元估值与缓存节省金额，并支持按官方名称切换历史会话。
  - **全局统计与热力日历**：今日 / 本月 / 累计 Token 与费用估值、按模型分布统计、5 级每日用量热力日历。

### 3. 会话生命周期追踪 Hook
通过 [`hooks.json`](./hooks.json) 与 [`server/hook_tracker.py`](./server/hook_tracker.py) 在 `SessionStart`、`PostInvocation`、`PostToolUse`、`Stop` 时轻量更新 `${PLUGIN_DATA}/active_session.json`，确保面板与悬浮胶囊实时跟随当前对话。

---

## 目录结构

```text
antigravity-monitor/
├── plugin.json                        # Antigravity 插件清单
├── mcp_config.json                    # MCP Server 启动配置（${PLUGIN_ROOT} / ${PLUGIN_DATA}）
├── hooks.json                         # 生命周期钩子配置
├── launch_quota_badge.vbs             # Windows 双击无窗口启动悬浮胶囊
├── LICENSE                            # MIT 开源协议
├── README.md                          # 项目说明文档
├── assets/
│   └── logo.svg                       # 插件图标
├── scripts/
│   ├── deploy_to_plugin.ps1           # 本地开发时同步改动到插件目录
│   ├── install.ps1                    # Windows 一键在线安装/更新脚本（无需 clone）
│   ├── install.sh                     # macOS / Linux 一键在线安装脚本（无需 clone）
│   ├── package.ps1                    # 清理缓存并打包发布 ZIP 到 dist/
│   └── start_badge.ps1                # PowerShell 静默启动悬浮胶囊
├── server/
│   ├── data_engine.py                 # 会话日志解析、上下文统计、日历与额度聚合引擎
│   ├── floating_badge.py              # Windows 左下角悬浮迷你额度胶囊
│   ├── hook_tracker.py                # 生命周期 Hook 接收器
│   ├── live_quota.py                  # 本机 Language Server 额度查询
│   ├── mcp_server.py                  # 纯标准库 MCP Apps Server（支持 --preview）
│   └── updater.py                     # 上游 GitHub Release 原地更新检查模块
├── sidecars/
│   └── floating-badge/
│       └── sidecar.json               # Antigravity Sidecar 自启动配置
└── ui/
    └── app.html                       # 单文件自包含 MCP App 交互前端
```

---

## 快速安装（傻瓜式一键安装，无需 git clone）

### 前置要求
- **Python 3.9+**（Windows 需确保 `python` / `pythonw` 在 `PATH` 中可用且包含标准库 `tkinter`）。
- 无需 `pip install` 或 `npm install`，也无需提前安装 Git。

### Windows 一键安装 / 更新（推荐）

打开 PowerShell，直接复制执行这一行命令即可完成下载、安装并自动拉起悬浮胶囊：

```powershell
irm https://raw.githubusercontent.com/For7candy/antigravity-monitor/main/scripts/install.ps1 | iex
```

安装完成后即可直接使用：
1. **悬浮胶囊**：若 Antigravity 已在运行会自动拉起；之后随 Antigravity Sidecar 自启动（也可双击 `%USERPROFILE%\.gemini\config\plugins\antigravity-quota-monitor\launch_quota_badge.vbs` 手动启动）。
2. **右侧辅助面板**：打开 Antigravity 右上角辅助栏 → 点击 **`+`** → 选择 **额度与上下文**。
3. **全局统计面板**：在左侧插件栏点击 **用量与额度**。

### macOS / Linux 一键安装（MCP 监控面板）

```bash
curl -fsSL https://raw.githubusercontent.com/For7candy/antigravity-monitor/main/scripts/install.sh | bash
```

> 脚本会自动拉取文件到 `~/.gemini/config/plugins/antigravity-quota-monitor/`，并在系统仅提供 `python3` 时自动替换配置命令。悬浮胶囊的 Win32 窗口联动功能仅面向 Windows 桌面端。

---

## 本地开发、调试与打包

如果你已 `git clone` 本仓库用于本地修改或调试：

### 1. 将本地修改同步到插件目录
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\deploy_to_plugin.ps1
```

> 修改悬浮微件后，右键左下角胶囊选择「退出微件」，再运行 `.\scripts\start_badge.ps1` 或双击 [`launch_quota_badge.vbs`](./launch_quota_badge.vbs) 重启即可生效。

### 2. 浏览器本地预览 MCP 面板
```bash
python server/mcp_server.py --preview 8765
```
打开浏览器访问 `http://127.0.0.1:8765` 即可使用本机真实数据调试面板 UI。

### 3. 单独运行悬浮胶囊
```bash
python server/floating_badge.py --follow-antigravity
```
可选参数：
- `--data-dir <path>`：指定持久化数据目录（默认 `~/.gemini/antigravity/plugin_data/antigravity-quota-monitor`）
- `--refresh-sec <seconds>`：自动刷新间隔秒数（默认 `30`，最小 `10`）
- `--follow-antigravity`：主程序退出时自动退出微件

### 4. 一键打包发布压缩包
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\package.ps1
```
将在 `dist/` 目录生成 `antigravity-monitor-v<version>.zip`（自动排除 `.git`、`__pycache__`、`dist` 等非分发文件）。

---

## 可选：外部额度文件（`external_quota.json`）

当本机桌面端未返回部分额度池时，可按以下格式写入 `${PLUGIN_DATA}/external_quota.json` 作为补充来源：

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

## 隐私与说明

- 所有日志读取与额度查询仅在**本地磁盘与本机回环（`127.0.0.1`）**完成，不会向第三方服务器上传会话记录或本地凭证。
- [`server/updater.py`](./server/updater.py) 保留自上游仓库，仅在面板内手动点击检查更新时访问 GitHub Releases；使用本扩展版建议通过 Git 同步或重新运行 `scripts/deploy_to_plugin.ps1` 更新，避免上游覆盖悬浮胶囊与 Sidecar 文件。

---

## 致谢与协议

- 上游基础项目：[Xieduuu/antigravity-quota-monitor](https://github.com/Xieduuu/antigravity-quota-monitor)
- 额度解析参考：[DYY-Studio/antigravity-model-usage](https://github.com/DYY-Studio/antigravity-model-usage)、[steipete/CodexBar](https://github.com/steipete/CodexBar)
- 开源协议：[MIT License](./LICENSE)
