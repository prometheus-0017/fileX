"""
劫持 Win+E：完全接管 Win 键，仅 Win+E 触发自定义回调。

核心策略：
  Win↓ 必须拦截（不让 Windows 看到），否则 Win↑ 一旦也被拦截，
  Windows 会认为 Win 键始终按住，后续所有字母键都变成 Win+字母 组合键。

  拦截 Win↓ 后的代价：所有 Win 组合键都需要手动转发。
  - Win+E      → 拦截，触发自定义回调
  - 单独 Win   → Win↑ 时手动弹出开始菜单
  - Win+其他键 → 手动模拟 Win+key 转发给系统
"""

import time
import keyboard
import ctypes
from typing import Optional, Callable

#windows 会在win down的时候kept state,所以win应当成对
class WinEHook:
    """Win+E 热键钩子，完全接管 Win 键，非阻塞，可停止。

    用法:
        hook = WinEHook(on_trigger=lambda: print("triggered"))
        hook.start()   # 非阻塞，立即返回
        hook.stop()    # 停止钩子（节能模式）
    """

    def __init__(self, on_trigger: Callable):
        """
        Args:
            on_trigger: Win+E 被按下时的回调函数。
        """
        self._on_trigger = on_trigger
        self._hook_id: Optional[int] = None
        self._running = False
        self._win_down = False              # Win 键是否物理按住
        self._intercepted = False           # 本轮 Win 按住期间是否拦截了 E
        self._forwarded_keys: set = set()   # 当前仍按住的已转发按键名
        self._has_forwarded = False         # 本轮 Win 按住期间是否转发过任何键
        self._win_down_time: float = 0      # Win 键按下时间戳（超时安全）
        self._simulating = False            # 是否正在模拟按键（防递归）

    # ── 核心事件处理 ──────────────────────────────────────────

    def _on_key_event(self, event):
        """键盘事件处理，在 keyboard 内部线程中执行。
        返回 False = 拦截（吞掉事件），True = 放行。
        """
        # 模拟发出的事件直接放行，不干预（防递归）
        if self._simulating:
            return True

        name = event.name
        etype = event.event_type
        if name is None:
            return True

        # ── 安全超时：Win 按住超 5 秒视为异常（锁屏/休眠后状态丢失），强制重置 ──
        if self._win_down and time.monotonic() - self._win_down_time > 5:
            self._win_down = False
            self._intercepted = False
            self._forwarded_keys.clear()
            self._has_forwarded = False

        # ── Win 键 ↓：必须拦截，不能让 Windows 看到 ──
        if name in ('windows', 'left windows', 'right windows'):
            if etype == 'down':
                if self._win_down:
                    return False  # 重复事件（左+右 Win 同时按），忽略
                self._win_down = True
                self._win_down_time = time.monotonic()
                self._intercepted = False
                self._forwarded_keys.clear()
                self._has_forwarded = False
                return False  # ★ 拦截，Windows 不知道 Win 被按下
            elif etype == 'up':
                self._win_down = False
                if not self._intercepted and not self._has_forwarded:
                    # 没有转发/拦截任何键 → 单独 Win 按下 → 弹开始菜单
                    self._open_start_menu()
                else:
                    # 转发过或拦截过 → 模拟 Win↑ 清理 Windows 内部状态
                    # （_forward_key 不发 Win↑，由这里统一发）
                    self._send_win_up()
                self._intercepted = False
                self._forwarded_keys.clear()
                self._has_forwarded = False
                return False  # 始终拦截 Win↑

        # ── 已转发的组合键：抑制重复 down，处理 up ──
        if self._win_down and name in self._forwarded_keys:
            if etype == 'down':
                return False  # 重复事件，已转发过，抑制
            elif etype == 'up':
                self._forwarded_keys.discard(name)
                return False  # 拦截 up（转发序列里已包含 up）

        # ── Win 按住时的普通按键 ──
        if self._win_down and etype == 'down':
            if name == 'e':
                # Win+E → 拦截，触发回调
                if not self._intercepted:
                    try:
                        self._on_trigger()
                    except Exception as e:
                        print(f"[WinEHook] 回调异常: {e}", flush=True)
                    self._intercepted = True
                return False  # 始终拦截 E（含重复）
            else:
                # 其他键 → 转发 Win+key 组合给系统（不含 Win↑，由物理 Win↑ 统一处理）
                self._forward_key(name)
                self._forwarded_keys.add(name)
                self._has_forwarded = True
                return False  # 拦截原始事件（转发是模拟的新事件）

        # ── Win 按住时的普通按键 up（未被转发过的） ──
        if self._win_down and etype == 'up':
            return False  # 拦截，保持干净

        return True

    # ── 辅助方法 ──────────────────────────────────────────────

    def _open_start_menu(self):
        """模拟单独 Win 键按下，弹出开始菜单。"""
        self._simulating = True
        try:
            keyboard.press_and_release('windows')
        except Exception:
            # 备用方案：调用系统命令
            try:
                ctypes.windll.user32.keybd_event(
                    0x5B, 0, 0x0001, 0)  # Win↓ (extended key flag)
                ctypes.windll.user32.keybd_event(
                    0x5B, 0, 0x0003, 0)  # Win↑
            except Exception:
                pass
        self._simulating = False

    def _send_win_up(self):
        """模拟 Win 键释放，清理 Windows 内部按键状态。"""
        self._simulating = True
        try:
            ctypes.windll.user32.keybd_event(
                0x5B, 0, 0x0003, 0)  # KEYEVENTF_KEYUP | EXTENDEDKEY
        except Exception:
            pass
        self._simulating = False

    def _forward_key(self, key_name: str):
        """转发 Win+key 组合键。
        模拟序列：Win↓ → key↓ → key↑（不发 Win↑，保持 Win 按住状态）
        Win↑ 由物理 Win 释放时统一发送。
        """
        self._simulating = True
        try:
            keys = key_name.split('+')
            # Win↓（让 Windows 认为 Win 按住）
            ctypes.windll.user32.keybd_event(0x5B, 0, 0x0001, 0)
            # 按下所有组合键
            for k in keys:
                keyboard.press(k)
            # 释放所有组合键（反序）
            for k in reversed(keys):
                keyboard.release(k)
            # ★ 不发 Win↑，让 Windows 保持 Win 按住
        except Exception:
            pass
        self._simulating = False

    # ── 生命周期 ──────────────────────────────────────────────

    def start(self):
        """非阻塞启动钩子，立即返回。"""
        if self._running:
            return
        self._hook_id = keyboard.hook(self._on_key_event, suppress=True)
        self._running = True
        print("[WinEHook] 已启动，按 Win+E 打开 FileX 窗口。", flush=True)

    def stop(self):
        """停止钩子，释放资源。"""
        if not self._running:
            return
        if self._hook_id is not None:
            keyboard.unhook(self._hook_id)
            self._hook_id = None
        self._running = False
        self._win_down = False
        self._forwarded_keys.clear()
        print("[WinEHook] 已停止。", flush=True)

    @property
    def is_running(self) -> bool:
        return self._running
