# -*- coding: utf-8 -*-
"""
Antigravity 额度与上下文监控 — 左下角悬浮迷你小图标微件。

特性：
1. 纯 Python 标准库（tkinter + ctypes）零依赖实现，复⽤ data_engine.py 零 Token 本地采集引擎。
2. 默认折叠为极简圆形进度环 + 百分比小胶囊，悬浮于屏幕左下角（自动避让 Windows 任务栏）。
3. 左键点击展开详细额度浮窗（Gemini 5h/周、Claude & GPT 5h/周、当前会话上下文与缓存命中率），
   支持手动立即刷新、拖拽移动、一键归位左下角及右键菜单。
4. 支持单实例互斥锁（Windows Mutex），以及 --follow-antigravity 模式随 Antigravity 退出自动结束。
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes
import datetime as dt
import math
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

SERVER_DIR = Path(__file__).resolve().parent
PLUGIN_ROOT = SERVER_DIR.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from data_engine import QuotaMonitorEngine  # noqa: E402


TRANSPARENT_KEY = "#010203"
BG_PILL = "#141720"
BG_CARD = "#161A24"
BG_ROW = "#1E2331"
BORDER_COLOR = "#2D3446"
TEXT_PRIMARY = "#F3F4F6"
TEXT_SECONDARY = "#9CA3AF"
TEXT_MUTED = "#6B7280"
TRACK_COLOR = "#283044"

ACCENT_GREEN = "#34D399"
ACCENT_AMBER = "#FBBF24"
ACCENT_RED = "#F87171"
ACCENT_BLUE = "#60A5FA"
ACCENT_MUTED = "#64748B"

MUTEX_NAME = "Local\\AntigravityQuotaFloatingBadgeMutex"


def enable_windows_dpi_awareness() -> None:
    """开启 Windows DPI 感知，确保高分屏下字体与圆环清晰锐利。"""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def acquire_single_instance_mutex() -> Optional[int]:
    """尝试获取 Windows 命名互斥锁，避免重复拉起多个悬浮窗。"""
    if sys.platform != "win32":
        return 1
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
        if not handle:
            return None
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            kernel32.CloseHandle(handle)
            return None
        return int(handle)
    except Exception:
        return 1


def get_dpi_scale() -> float:
    """获取系统 DPI 缩放倍率（96 DPI 对应 1.0）。"""
    if sys.platform == "win32":
        try:
            dpi = ctypes.windll.user32.GetDpiForSystem()
            if dpi and dpi > 0:
                return max(1.0, float(dpi) / 96.0)
        except Exception:
            pass
    return 1.0


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.wintypes.DWORD),
        ("rcMonitor", ctypes.wintypes.RECT),
        ("rcWork", ctypes.wintypes.RECT),
        ("dwFlags", ctypes.wintypes.DWORD),
    ]


def get_work_area(point: Optional[Tuple[int, int]] = None) -> Tuple[int, int, int, int]:
    """获取指定坐标所在显示器（默认主显示器）的可用工作区 (left, top, right, bottom)。"""
    if sys.platform == "win32":
        user32 = ctypes.windll.user32
        if point is not None:
            try:
                pt = ctypes.wintypes.POINT(int(point[0]), int(point[1]))
                hmon = user32.MonitorFromPoint(pt, 2)  # MONITOR_DEFAULTTONEAREST
                if hmon:
                    mi = _MONITORINFO()
                    mi.cbSize = ctypes.sizeof(_MONITORINFO)
                    if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                        r = mi.rcWork
                        return r.left, r.top, r.right, r.bottom
            except Exception:
                pass
        try:
            rect = ctypes.wintypes.RECT()
            ok = user32.SystemParametersInfoW(48, 0, ctypes.byref(rect), 0)
            if ok:
                return rect.left, rect.top, rect.right, rect.bottom
        except Exception:
            pass
    return 0, 0, 1920, 1040


def format_pct_detail(pct: Optional[float]) -> str:
    """格式化详情百分比（保留一位小数，100% 简写）。"""
    if pct is None:
        return "--"
    if pct >= 99.95:
        return "100%"
    return f"{pct:.1f}%"


def is_antigravity_running() -> bool:
    """检测本机是否存在正在运行的 Antigravity 进程。"""
    if sys.platform != "win32":
        return True
    try:
        res = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq Antigravity.exe", "/NH"],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=3,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return "Antigravity.exe" in (res.stdout or "")
    except Exception:
        return True


def _get_process_basename_win32(pid: int) -> str:
    """读取指定 PID 对应可执行文件的小写文件名（Windows）。"""
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    try:
        size = ctypes.wintypes.DWORD(512)
        buf = ctypes.create_unicode_buffer(512)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return Path(buf.value).name.lower()
        return ""
    finally:
        kernel32.CloseHandle(handle)


def _is_window_cloaked_win32(hwnd: int) -> bool:
    """检测窗口是否被 DWM 隐藏（如位于其他虚拟桌面）。"""
    try:
        dwmapi = ctypes.windll.dwmapi
        cloaked = ctypes.wintypes.DWORD(0)
        hr = dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        return hr == 0 and cloaked.value != 0
    except Exception:
        return False


def _is_antigravity_pid(pid: int, pid_cache: Dict[int, bool]) -> bool:
    """判断指定 PID 是否属于 Antigravity.exe，并缓存结果。"""
    if pid <= 0:
        return False
    is_ag = pid_cache.get(pid)
    if is_ag is None:
        if len(pid_cache) > 512:
            pid_cache.clear()
        is_ag = _get_process_basename_win32(pid) == "antigravity.exe"
        pid_cache[pid] = is_ag
    return is_ag


def is_antigravity_or_self_foreground(pid_cache: Dict[int, bool]) -> Optional[bool]:
    """检查当前前台焦点窗口是否属于 Antigravity 或本微件；瞬态无焦点窗口时返回 None。"""
    if sys.platform != "win32":
        return True
    user32 = ctypes.windll.user32
    fg_hwnd = user32.GetForegroundWindow()
    if not fg_hwnd:
        return None

    self_pid = os.getpid()
    hwnds_to_check = [fg_hwnd]
    try:
        root_owner = user32.GetAncestor(fg_hwnd, 3)  # GA_ROOTOWNER
        if root_owner and root_owner != fg_hwnd:
            hwnds_to_check.append(root_owner)
    except Exception:
        pass

    for hwnd in hwnds_to_check:
        pid = ctypes.wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        pid_val = int(pid.value)
        if pid_val == self_pid or _is_antigravity_pid(pid_val, pid_cache):
            return True
    return False


def get_antigravity_window_state(pid_cache: Dict[int, bool]) -> Tuple[bool, bool]:
    """检查 Antigravity 主窗口是否存在及是否有未最小化窗口，返回 (found_any, any_visible)。"""
    if sys.platform != "win32":
        return False, True

    user32 = ctypes.windll.user32
    found_any = False
    any_visible = False

    enum_proc_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)

    def callback(hwnd: int, _lparam: int) -> bool:
        nonlocal found_any, any_visible
        if not user32.IsWindowVisible(hwnd):
            return True
        if user32.GetWindow(hwnd, 4):  # GW_OWNER: 跳过附属弹窗
            return True
        if user32.GetWindowLongW(hwnd, -20) & 0x00000080:  # WS_EX_TOOLWINDOW
            return True
        if user32.GetWindowTextLengthW(hwnd) <= 0:
            return True

        pid = ctypes.wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not _is_antigravity_pid(int(pid.value), pid_cache):
            return True

        found_any = True
        if not user32.IsIconic(hwnd) and not _is_window_cloaked_win32(hwnd):
            any_visible = True
            return False  # 已确认存在未最小化主窗口，提前结束枚举
        return True

    try:
        user32.EnumWindows(enum_proc_type(callback), 0)
    except Exception:
        return False, True
    return found_any, any_visible


def quota_color(pct: Optional[float]) -> str:
    """根据剩余百分比返回对应状态色。"""
    if pct is None:
        return ACCENT_MUTED
    if pct > 50:
        return ACCENT_GREEN
    if pct > 20:
        return ACCENT_AMBER
    return ACCENT_RED


def format_compact_tokens(num: Optional[float]) -> str:
    """格式化 Token 数量为紧凑易读字符串。"""
    if num is None:
        return "--"
    val = float(num)
    abs_v = abs(val)
    if abs_v >= 1_000_000:
        return f"{val / 1_000_000:.1f}M"
    if abs_v >= 1_000:
        return f"{val / 1_000:.1f}K"
    return str(int(round(val)))


def format_reset_countdown(sec: Optional[int]) -> str:
    """格式化重置倒计时。"""
    if sec is None:
        return "未知"
    if sec <= 0:
        return "即将重置"
    days, rem = divmod(int(sec), 86400)
    hours, rem = divmod(rem, 3600)
    mins = rem // 60
    if days > 0:
        return f"{days}d{hours}h"
    if hours > 0:
        return f"{hours}h{mins:02d}m"
    return f"{max(1, mins)}m"


def draw_rounded_rect(
    canvas: tk.Canvas,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    radius: float,
    **kwargs: Any,
) -> int:
    """在 Canvas 上绘制平滑圆角矩形。"""
    r = max(2.0, min(radius, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    points = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=24, **kwargs)


class FloatingQuotaBadge:
    """左下角悬浮迷你额度图标与可展开详情浮窗。"""

    PILL_W_DP = 82
    PILL_H_DP = 44
    POPOVER_W_DP = 352
    POPOVER_H_DP = 372
    DOCK_MARGIN_X_DP = 12
    # 留出左下角状态栏与「设置」图标高度，使图标停靠在「设置」上方
    DOCK_BOTTOM_CLEARANCE_DP = 84

    def __init__(
        self,
        data_dir: Path,
        refresh_sec: int = 30,
        follow_antigravity: bool = False,
    ) -> None:
        self.engine = QuotaMonitorEngine(data_dir=data_dir)
        self.refresh_sec = max(10, int(refresh_sec))
        self.follow_antigravity = follow_antigravity
        self._saw_antigravity = False
        self._startup_ts = time.monotonic()

        self._snapshot: Optional[Dict[str, Any]] = None
        self._loading = True
        self._error: Optional[str] = None
        self._last_updated_str = "--:--:--"

        self._result_queue: queue.Queue[Tuple[Optional[Dict[str, Any]], Optional[str]]] = queue.Queue()
        self._refresh_lock = threading.Lock()
        self._refresh_in_flight = False
        self._stop_event = threading.Event()

        self._expanded = False
        self._topmost = True
        self._hidden_by_host = False
        self._menu_open = False
        self._pid_is_ag_cache: Dict[int, bool] = {}
        self._drag_origin: Optional[Tuple[int, int, int, int]] = None
        self._dragged = False

        self.root = tk.Tk()
        self._hide_on_unfocus = tk.BooleanVar(master=self.root, value=True)
        self.root.title("Antigravity Quota Badge")
        self.root.overrideredirect(True)
        self.root.configure(bg=TRANSPARENT_KEY)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.96)
        if sys.platform == "win32":
            try:
                self.root.wm_attributes("-transparentcolor", TRANSPARENT_KEY)
            except Exception:
                pass

        self.scale = get_dpi_scale()
        self.pill_w = self.s(self.PILL_W_DP)
        self.pill_h = self.s(self.PILL_H_DP)
        self.popover_w = self.s(self.POPOVER_W_DP)
        self.popover_h = self.s(self.POPOVER_H_DP)

        self._fonts: Dict[Tuple[int, str], tkfont.Font] = {}

        self.canvas = tk.Canvas(
            self.root,
            width=self.pill_w,
            height=self.pill_h,
            bg=TRANSPARENT_KEY,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.canvas.pack(fill="both", expand=True)

        self.popover: Optional[tk.Toplevel] = None
        self.popover_canvas: Optional[tk.Canvas] = None
        self._popover_regions: List[Tuple[Tuple[float, float, float, float], Callable[[], Any]]] = []

        self._build_context_menu()
        self._bind_pill_events()
        self.reset_to_bottom_left()
        self._render_pill()

        # 启动异步首次加载与定时刷新
        self.trigger_refresh(force_quota=False)
        self.root.after(200, self._poll_queue)
        self.root.after(self.refresh_sec * 1000, self._scheduled_refresh)
        self.root.after(150, self._sync_antigravity_visibility)
        if self.follow_antigravity:
            self.root.after(5000, self._check_antigravity_alive)

    def s(self, dp: float) -> int:
        """将逻辑 dp 换算为当前 DPI 下的整数物理像素。"""
        return max(1, int(round(dp * self.scale)))

    def sf(self, dp: float) -> float:
        """将逻辑 dp 换算为当前 DPI 下的浮点物理像素。"""
        return float(dp) * self.scale

    def _font(self, size_dp: int, weight: str = "normal") -> tkfont.Font:
        """获取按 DPI 精确像素缩放的字体对象（避免点号字号在多 DPI 下错位）。"""
        key = (size_dp, weight)
        cached = self._fonts.get(key)
        if cached is not None:
            return cached
        f = tkfont.Font(root=self.root, family="Segoe UI", size=-self.s(size_dp), weight=weight)
        self._fonts[key] = f
        return f

    def _fit_text(self, text: str, font: tkfont.Font, max_px: float) -> str:
        """按实际像素宽度截断文本，确保同排文本不发生遮挡重叠。"""
        if max_px <= 0 or font.measure(text) <= max_px:
            return text
        ellipsis = ".."
        ew = font.measure(ellipsis)
        if max_px <= ew:
            return ""
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if font.measure(text[:mid]) + ew <= max_px:
                lo = mid
            else:
                hi = mid - 1
        return text[:lo] + ellipsis

    def _build_context_menu(self) -> None:
        self.menu = tk.Menu(
            self.root,
            tearoff=0,
            bg=BG_CARD,
            fg=TEXT_PRIMARY,
            activebackground=BG_ROW,
            activeforeground=TEXT_PRIMARY,
            bd=0,
        )
        self.menu.add_command(label="立即刷新额度", command=lambda: self.trigger_refresh(force_quota=True))
        self.menu.add_command(label="展开 / 收起详情", command=self.toggle_popover)
        self.menu.add_command(label="归位左下角（设置上方）", command=self.reset_to_bottom_left)
        self.menu.add_separator()
        self.menu.add_checkbutton(
            label="切换窗口时自动隐藏",
            variable=self._hide_on_unfocus,
            selectcolor=ACCENT_BLUE,
            command=self._sync_antigravity_visibility_once,
        )
        self.menu.add_command(label="切换总在最前", command=self._toggle_topmost)
        self.menu.add_command(label="退出微件", command=self.quit)

    def _bind_pill_events(self) -> None:
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Button-3>", self._on_right_click)
        self.canvas.bind("<Double-Button-1>", lambda _e: self.trigger_refresh(force_quota=True))

    def _on_press(self, event: tk.Event) -> None:
        self._drag_origin = (event.x_root, event.y_root, self.root.winfo_x(), self.root.winfo_y())
        self._dragged = False

    def _on_drag(self, event: tk.Event) -> None:
        if self._drag_origin is None:
            return
        sx, sy, wx, wy = self._drag_origin
        dx = event.x_root - sx
        dy = event.y_root - sy
        if abs(dx) >= 4 or abs(dy) >= 4:
            self._dragged = True
        if self._dragged:
            nx = wx + dx
            ny = wy + dy
            self.root.geometry(f"{self.pill_w}x{self.pill_h}+{nx}+{ny}")
            if self._expanded:
                self._position_popover()

    def _on_release(self, _event: tk.Event) -> None:
        was_dragged = self._dragged
        self._drag_origin = None
        self._dragged = False
        if not was_dragged:
            self.toggle_popover()

    def _on_right_click(self, event: tk.Event) -> None:
        self._menu_open = True
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._menu_open = False
            self.menu.grab_release()

    def _toggle_topmost(self) -> None:
        self._topmost = not self._topmost
        self.root.attributes("-topmost", self._topmost)
        if self.popover is not None:
            self.popover.attributes("-topmost", self._topmost)

    def reset_to_bottom_left(self) -> None:
        """将悬浮图标复位到主工作区左下角「设置」图标上方。"""
        left, top, _right, bottom = get_work_area()
        x = left + self.s(self.DOCK_MARGIN_X_DP)
        y = max(top + self.s(8), bottom - self.pill_h - self.s(self.DOCK_BOTTOM_CLEARANCE_DP))
        self.root.geometry(f"{self.pill_w}x{self.pill_h}+{x}+{y}")
        self.root.update_idletasks()
        if self._expanded:
            self._position_popover()

    def _extract_primary_metrics(self) -> Dict[str, Any]:
        """从 dashboard 快照中提取迷你图标所需的精简指标。"""
        snap = self._snapshot or {}
        buckets = (snap.get("quotas") or {}).get("buckets") or []
        by_id = {b.get("id"): b for b in buckets if isinstance(b, dict)}

        def get_pct(bid: str) -> Optional[float]:
            q = (by_id.get(bid) or {}).get("quota") or {}
            val = q.get("remainingPct")
            return float(val) if isinstance(val, (int, float)) else None

        g5 = get_pct("gemini_5h")
        gw = get_pct("gemini_weekly")
        c5 = get_pct("claude_gpt_5h")
        cw = get_pct("claude_gpt_weekly")

        session = snap.get("session") or {}
        ctx = session.get("context") or {}
        ctx_pct = ctx.get("usedPct")
        ctx_pct_val = float(ctx_pct) if isinstance(ctx_pct, (int, float)) else None

        return {
            "g5": g5,
            "gw": gw,
            "c5": c5,
            "cw": cw,
            "ctx_pct": ctx_pct_val,
            "by_id": by_id,
            "session": session,
        }

    def _draw_split_ring(
        self,
        canvas: tk.Canvas,
        cx: float,
        cy: float,
        r: float,
        stroke_w: float,
        top_pct: Optional[float],
        bot_pct: Optional[float],
        ring_color: str,
        center_label: str,
        center_font: tkfont.Font,
    ) -> None:
        """绘制上下分半环形图：上半弧表示 5h 额度，下半弧表示一周额度。"""
        span = 150.0  # 上下半弧各占 150°，左右各留 30° 开口分隔
        bbox = (cx - r, cy - r, cx + r, cy + r)

        # 上半弧底轨（15° -> 165°）与进度（从左 165° 向右顺时针填充）
        canvas.create_arc(*bbox, start=15, extent=span, style="arc", outline=TRACK_COLOR, width=stroke_w)
        if top_pct is not None and top_pct > 0:
            ext = -max(6.0, span * min(1.0, top_pct / 100.0))
            canvas.create_arc(
                *bbox, start=165, extent=ext, style="arc",
                outline=ring_color, width=stroke_w,
            )
        elif self._loading and self._snapshot is None:
            canvas.create_arc(*bbox, start=165, extent=-55, style="arc", outline=ring_color, width=stroke_w)

        # 下半弧底轨（195° -> 345°）与进度（从左 195° 向右逆时针填充）
        canvas.create_arc(*bbox, start=195, extent=span, style="arc", outline=TRACK_COLOR, width=stroke_w)
        if bot_pct is not None and bot_pct > 0:
            ext = max(6.0, span * min(1.0, bot_pct / 100.0))
            canvas.create_arc(
                *bbox, start=195, extent=ext, style="arc",
                outline=ring_color, width=stroke_w,
            )
        elif self._loading and self._snapshot is None:
            canvas.create_arc(*bbox, start=195, extent=55, style="arc", outline=ring_color, width=stroke_w)

        canvas.create_text(cx, cy, text=center_label, fill=TEXT_PRIMARY, font=center_font)

    def _render_pill(self) -> None:
        """绘制左下角双分半环极简胶囊图标（左绿环 Gemini，右蓝环 Claude & GPT）。"""
        c = self.canvas
        c.delete("all")

        w, h = self.pill_w, self.pill_h
        outline_col = ACCENT_BLUE if self._expanded else BORDER_COLOR
        draw_rounded_rect(
            c, self.sf(1), self.sf(1), w - self.sf(2), h - self.sf(2), self.sf(15),
            fill=BG_PILL, outline=outline_col, width=self.sf(1.2),
        )

        metrics = self._extract_primary_metrics()
        f_ring = self._font(9, "bold")

        rings = [
            (23.0, metrics["g5"], metrics["gw"], ACCENT_GREEN, "G"),
            (59.0, metrics["c5"], metrics["cw"], ACCENT_BLUE, "C"),
        ]

        for ring_cx_dp, p5, pw, ring_col, badge_char in rings:
            self._draw_split_ring(
                c,
                cx=self.sf(ring_cx_dp),
                cy=self.sf(19.0),
                r=self.sf(12.0),
                stroke_w=self.sf(3.0),
                top_pct=p5,
                bot_pct=pw,
                ring_color=ring_col,
                center_label=badge_char,
                center_font=f_ring,
            )

        # 胶囊底部极细上下文占用进度条
        ctx_pct = metrics["ctx_pct"]
        bar_x1, bar_x2, bar_y = self.sf(12.0), w - self.sf(12.0), self.sf(37.0)
        c.create_line(bar_x1, bar_y, bar_x2, bar_y, fill=TRACK_COLOR, width=self.sf(2.2), capstyle="round")
        if ctx_pct is not None and ctx_pct > 0:
            fill_w = max(self.sf(3.0), (bar_x2 - bar_x1) * min(1.0, ctx_pct / 100.0))
            ctx_col = ACCENT_RED if ctx_pct >= 75 else (ACCENT_AMBER if ctx_pct >= 45 else ACCENT_BLUE)
            c.create_line(bar_x1, bar_y, bar_x1 + fill_w, bar_y, fill=ctx_col, width=self.sf(2.2), capstyle="round")

    def toggle_popover(self) -> None:
        """展开或收起额度详情浮窗。"""
        if self._expanded:
            self._close_popover()
        else:
            self._open_popover()
        self._render_pill()

    def _open_popover(self) -> None:
        if self.popover is not None and self.popover.winfo_exists():
            self.popover.deiconify()
            self._expanded = True
            self._position_popover()
            self._render_popover()
            return

        pop = tk.Toplevel(self.root)
        pop.overrideredirect(True)
        pop.configure(bg=TRANSPARENT_KEY)
        pop.attributes("-topmost", self._topmost)
        pop.attributes("-alpha", 0.98)
        if sys.platform == "win32":
            try:
                pop.wm_attributes("-transparentcolor", TRANSPARENT_KEY)
            except Exception:
                pass

        pcanvas = tk.Canvas(
            pop,
            width=self.popover_w,
            height=self.popover_h,
            bg=TRANSPARENT_KEY,
            highlightthickness=0,
            bd=0,
        )
        pcanvas.pack(fill="both", expand=True)
        pcanvas.bind("<Button-1>", self._on_popover_click)

        self.popover = pop
        self.popover_canvas = pcanvas
        self._expanded = True
        self._position_popover()
        self._render_popover()

    def _close_popover(self) -> None:
        self._expanded = False
        if self.popover is not None:
            try:
                self.popover.destroy()
            except Exception:
                pass
            self.popover = None
            self.popover_canvas = None

    def _position_popover(self) -> None:
        if self.popover is None or not self.popover.winfo_exists():
            return
        self.root.update_idletasks()
        px = self.root.winfo_x()
        py = self.root.winfo_y()
        left, top, right, bottom = get_work_area((px + self.pill_w // 2, py + self.pill_h // 2))
        gap = self.s(8)
        edge_pad = self.s(8)

        # 优先在悬浮图标上方展开，若上方空间不足则向下展开
        if py - self.popover_h - gap >= top + edge_pad:
            pop_y = py - self.popover_h - gap
        else:
            pop_y = min(bottom - self.popover_h - edge_pad, py + self.pill_h + gap)
        pop_x = max(left + edge_pad, min(right - self.popover_w - edge_pad, px))
        self.popover.geometry(f"{self.popover_w}x{self.popover_h}+{pop_x}+{pop_y}")

    def _on_popover_click(self, event: tk.Event) -> None:
        for (x1, y1, x2, y2), callback in self._popover_regions:
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                callback()
                return

    def _render_popover(self) -> None:
        if not self._expanded or self.popover_canvas is None:
            return
        c = self.popover_canvas
        c.delete("all")
        self._popover_regions = []

        w, h = self.popover_w, self.popover_h
        draw_rounded_rect(
            c, self.sf(1), self.sf(1), w - self.sf(2), h - self.sf(2), self.sf(14),
            fill=BG_CARD, outline=BORDER_COLOR, width=self.sf(1.2),
        )

        f_title = self._font(13, "bold")
        f_sec = self._font(11, "bold")
        f_body = self._font(11, "normal")
        f_body_bold = self._font(11, "bold")
        f_small = self._font(10, "normal")
        f_btn = self._font(10, "bold")
        f_ring_pop = self._font(11, "bold")

        # 标题栏与操作按钮
        c.create_text(self.sf(14), self.sf(22), text="Antigravity 额度监控", anchor="w", fill=TEXT_PRIMARY, font=f_title)

        ref_rect = (w - self.sf(134), self.sf(10), w - self.sf(74), self.sf(34))
        draw_rounded_rect(c, *ref_rect, self.sf(7), fill=BG_ROW, outline=BORDER_COLOR, width=self.sf(1))
        ref_label = "刷新中" if self._refresh_in_flight else "刷新"
        c.create_text((ref_rect[0] + ref_rect[2]) / 2, self.sf(22), text=ref_label, fill=ACCENT_BLUE, font=f_btn)
        self._popover_regions.append((ref_rect, lambda: self.trigger_refresh(force_quota=True)))

        home_rect = (w - self.sf(68), self.sf(10), w - self.sf(32), self.sf(34))
        draw_rounded_rect(c, *home_rect, self.sf(7), fill=BG_ROW, outline=BORDER_COLOR, width=self.sf(1))
        c.create_text((home_rect[0] + home_rect[2]) / 2, self.sf(22), text="归位", fill=TEXT_SECONDARY, font=f_btn)
        self._popover_regions.append((home_rect, self.reset_to_bottom_left))

        close_rect = (w - self.sf(28), self.sf(10), w - self.sf(8), self.sf(34))
        c.create_text((close_rect[0] + close_rect[2]) / 2, self.sf(22), text="×", fill=TEXT_SECONDARY, font=f_title)
        self._popover_regions.append((close_rect, self.toggle_popover))

        metrics = self._extract_primary_metrics()
        by_id = metrics["by_id"]

        y_dp = 48.0
        groups = [
            ("Gemini Models", "G", ACCENT_GREEN, metrics["g5"], metrics["gw"], [("gemini_5h", "5h 限额"), ("gemini_weekly", "周限额")]),
            ("Claude & GPT", "C", ACCENT_BLUE, metrics["c5"], metrics["cw"], [("claude_gpt_5h", "5h 限额"), ("claude_gpt_weekly", "周限额")]),
        ]

        for group_title, ring_char, ring_col, top_pct, bot_pct, items in groups:
            c.create_text(self.sf(14), self.sf(y_dp), text=group_title, anchor="w", fill=TEXT_SECONDARY, font=f_sec)

            card_y1 = y_dp + 12.0
            card_y2 = card_y1 + 76.0
            draw_rounded_rect(c, self.sf(12), self.sf(card_y1), w - self.sf(12), self.sf(card_y2), self.sf(10), fill=BG_ROW, outline="")

            # 左侧双半环直观图例
            self._draw_split_ring(
                c,
                cx=self.sf(40.0),
                cy=self.sf((card_y1 + card_y2) / 2.0),
                r=self.sf(17.0),
                stroke_w=self.sf(3.8),
                top_pct=top_pct,
                bot_pct=bot_pct,
                ring_color=ring_col,
                center_label=ring_char,
                center_font=f_ring_pop,
            )

            row_y_dp = card_y1 + 22.0
            for bid, label in items:
                q = (by_id.get(bid) or {}).get("quota") or {}
                pct = q.get("remainingPct")
                pct_val = float(pct) if isinstance(pct, (int, float)) else None
                col = quota_color(pct_val)
                reset_str = format_reset_countdown(q.get("resetsInSec"))

                ry = self.sf(row_y_dp)
                c.create_text(self.sf(68), ry, text=label, anchor="w", fill=TEXT_PRIMARY, font=f_body)

                bx1, bx2 = self.sf(116), self.sf(222)
                c.create_line(bx1, ry, bx2, ry, fill=TRACK_COLOR, width=self.sf(5), capstyle="round")
                if pct_val is not None and pct_val > 0:
                    fw = max(self.sf(4), (bx2 - bx1) * min(1.0, pct_val / 100.0))
                    c.create_line(bx1, ry, bx1 + fw, ry, fill=col, width=self.sf(5), capstyle="round")

                c.create_text(self.sf(276), ry, text=format_pct_detail(pct_val), anchor="e", fill=col, font=f_body_bold)
                c.create_text(w - self.sf(22), ry, text=reset_str, anchor="e", fill=TEXT_MUTED, font=f_small)
                row_y_dp += 32.0

            y_dp = card_y2 + 16.0

        # 当前会话上下文区块
        c.create_text(self.sf(14), self.sf(y_dp), text="当前会话上下文", anchor="w", fill=TEXT_SECONDARY, font=f_sec)
        ctx_y1 = y_dp + 12.0
        ctx_y2 = ctx_y1 + 74.0
        draw_rounded_rect(c, self.sf(12), self.sf(ctx_y1), w - self.sf(12), self.sf(ctx_y2), self.sf(10), fill=BG_ROW, outline="")

        session = metrics["session"]
        ctx = session.get("context") or {}
        tokens = session.get("tokens") or {}
        if session:
            used = ctx.get("usedTokens")
            limit = ctx.get("limitTokens")
            used_pct = ctx.get("usedPct")
            hit_pct = tokens.get("cacheHitPct")
            delta = ctx.get("lastTurnDelta")

            ctx_right = f"{format_compact_tokens(used)} / {format_compact_tokens(limit)} ({used_pct or 0:.1f}%)"
            right_x = w - self.sf(22)
            left_x = self.sf(22)
            right_w = f_body_bold.measure(ctx_right)
            max_model_w = max(self.sf(40), right_x - left_x - right_w - self.sf(12))
            raw_model = str(session.get("modelDisplay") or session.get("latestModel") or "当前会话")
            model_name = self._fit_text(raw_model, f_body_bold, max_model_w)

            line1_y = self.sf(ctx_y1 + 19)
            c.create_text(left_x, line1_y, text=model_name, anchor="w", fill=TEXT_PRIMARY, font=f_body_bold)
            c.create_text(right_x, line1_y, text=ctx_right, anchor="e", fill=ACCENT_BLUE, font=f_body_bold)

            sub_parts = []
            if isinstance(hit_pct, (int, float)):
                sub_parts.append(f"缓存命中 {hit_pct:.1f}%")
            if isinstance(delta, (int, float)) and delta != 0:
                sign = "+" if delta > 0 else ""
                sub_parts.append(f"本轮 {sign}{format_compact_tokens(delta)}")
            sub_txt = " · ".join(sub_parts) if sub_parts else "等待会话数据"
            sub_txt = self._fit_text(sub_txt, f_small, w - self.sf(44))
            c.create_text(left_x, self.sf(ctx_y1 + 42), text=sub_txt, anchor="w", fill=TEXT_SECONDARY, font=f_small)

            cbx1, cbx2 = self.sf(22), w - self.sf(22)
            bar_y = self.sf(ctx_y1 + 59)
            c.create_line(cbx1, bar_y, cbx2, bar_y, fill=TRACK_COLOR, width=self.sf(3.5), capstyle="round")
            if isinstance(used_pct, (int, float)) and used_pct > 0:
                cfw = max(self.sf(3), (cbx2 - cbx1) * min(1.0, used_pct / 100.0))
                ccol = ACCENT_RED if used_pct >= 75 else (ACCENT_AMBER if used_pct >= 45 else ACCENT_BLUE)
                c.create_line(cbx1, bar_y, cbx1 + cfw, bar_y, fill=ccol, width=self.sf(3.5), capstyle="round")
        else:
            c.create_text(w / 2, self.sf((ctx_y1 + ctx_y2) / 2), text="暂无活跃会话记录", fill=TEXT_MUTED, font=f_body)

        # 底部状态栏
        status_raw = f"更新于 {self._last_updated_str}" if not self._error else f"读取异常: {self._error}"
        status_txt = self._fit_text(status_raw, f_small, w - self.sf(80))
        c.create_text(self.sf(14), h - self.sf(15), text=status_txt, anchor="w", fill=TEXT_MUTED, font=f_small)

        exit_rect = (w - self.sf(58), h - self.sf(26), w - self.sf(12), h - self.sf(4))
        c.create_text((exit_rect[0] + exit_rect[2]) / 2, h - self.sf(15), text="退出", fill=TEXT_MUTED, font=f_small)
        self._popover_regions.append((exit_rect, self.quit))

    def trigger_refresh(self, *, force_quota: bool = False) -> None:
        """在后台线程拉取最新额度与上下文数据。"""
        with self._refresh_lock:
            if self._refresh_in_flight:
                return
            self._refresh_in_flight = True
        if self._expanded:
            self._render_popover()

        def worker() -> None:
            try:
                snap = self.engine.build_dashboard(force_quota_refresh=force_quota)
                self._result_queue.put((snap, None))
            except Exception as exc:
                self._result_queue.put((None, str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _poll_queue(self) -> None:
        updated = False
        while True:
            try:
                snap, err = self._result_queue.get_nowait()
            except queue.Empty:
                break
            with self._refresh_lock:
                self._refresh_in_flight = False
            self._loading = False
            if err is None and snap is not None:
                self._snapshot = snap
                self._error = None
                self._last_updated_str = dt.datetime.now().strftime("%H:%M:%S")
            else:
                self._error = err or "未知错误"
            updated = True

        if updated:
            self._render_pill()
            if self._expanded:
                self._render_popover()

        if not self._stop_event.is_set():
            self.root.after(200, self._poll_queue)

    def _scheduled_refresh(self) -> None:
        if self._stop_event.is_set():
            return
        self.trigger_refresh(force_quota=False)
        self.root.after(self.refresh_sec * 1000, self._scheduled_refresh)

    def _set_host_minimized(self, minimized: bool) -> None:
        """随 Antigravity 最小化/恢复联动隐藏与恢复显示微件前端。"""
        if minimized == self._hidden_by_host:
            return
        self._hidden_by_host = minimized
        if minimized:
            try:
                self.root.withdraw()
            except Exception:
                pass
            if self.popover is not None and self.popover.winfo_exists():
                try:
                    self.popover.withdraw()
                except Exception:
                    pass
            return

        try:
            self.root.deiconify()
            self.root.attributes("-topmost", self._topmost)
            self.root.update_idletasks()
        except Exception:
            pass
        if self._expanded and self.popover is not None and self.popover.winfo_exists():
            try:
                self._position_popover()
                self.popover.deiconify()
                self.popover.attributes("-topmost", self._topmost)
            except Exception:
                pass

    def _sync_antigravity_visibility_once(self) -> None:
        """立即执行一次 Antigravity 最小化/焦点联动检查。"""
        if self._menu_open or self._drag_origin is not None:
            return
        found_any, any_visible = get_antigravity_window_state(self._pid_is_ag_cache)
        if found_any:
            if not any_visible:
                self._set_host_minimized(True)
            elif self._hide_on_unfocus.get():
                fg_active = is_antigravity_or_self_foreground(self._pid_is_ag_cache)
                if fg_active is not None:
                    self._set_host_minimized(not fg_active)
            else:
                self._set_host_minimized(False)
        elif self._hidden_by_host:
            self._set_host_minimized(False)

    def _sync_antigravity_visibility(self) -> None:
        if self._stop_event.is_set():
            return
        self._sync_antigravity_visibility_once()
        self.root.after(150, self._sync_antigravity_visibility)

    def _check_antigravity_alive(self) -> None:
        if self._stop_event.is_set():
            return
        alive = is_antigravity_running()
        if alive:
            self._saw_antigravity = True
        elif self._saw_antigravity or (time.monotonic() - self._startup_ts > 45):
            self.quit()
            return
        self.root.after(5000, self._check_antigravity_alive)

    def quit(self) -> None:
        self._stop_event.set()
        self._close_popover()
        try:
            self.root.quit()
            self.root.destroy()
        except Exception:
            pass

    def run(self) -> None:
        self.root.mainloop()


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Antigravity 左下角悬浮额度小图标")
    parser.add_argument(
        "--data-dir",
        default=str(Path.home() / ".gemini" / "antigravity" / "plugin_data" / "antigravity-quota-monitor"),
        help="插件持久化数据目录（与主插件共用 state.json / active_session.json）",
    )
    parser.add_argument("--refresh-sec", type=int, default=30, help="自动刷新间隔秒数（最小 10 秒）")
    parser.add_argument(
        "--follow-antigravity",
        action="store_true",
        help="若 Antigravity 主程序退出则自动退出微件",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    enable_windows_dpi_awareness()
    mutex = acquire_single_instance_mutex()
    if mutex is None:
        return 0
    app = FloatingQuotaBadge(
        data_dir=Path(args.data_dir),
        refresh_sec=args.refresh_sec,
        follow_antigravity=bool(args.follow_antigravity),
    )
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
