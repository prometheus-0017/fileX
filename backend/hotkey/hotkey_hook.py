"""
劫持 Win+E：拦截 E 键，触发回调（打开预热窗口）。
非阻塞启动，可随时停止以支持节能模式。
"""

import keyboard
import ctypes
from typing import Optional, Callable

user32 = ctypes.WinDLL('user32')
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short

VK_LWIN = 0x5B
VK_RWIN = 0x5C


class WinEHook:
    """Win+E 热键钩子，非阻塞，可停止。

    用法:
        hook = WinEHook(on_trigger=lambda: print("triggered"))
        hook.start()   # 非阻塞，立即返回
        hook.stop()    # 停止钩子（节能模式）
    """

    def __init__(self, on_trigger: Callable):
        """
        Args:
            on_trigger: Win+E 被按下时的回调函数，在主线程中执行。
        """
        self._on_trigger = on_trigger
        self._hook_id: Optional[int] = None
        self._running = False

    def _on_key_event(self, event):
        """键盘事件处理，在 keyboard 内部线程中执行。"""
        if event.name == 'e' and event.event_type == 'down':
            lwin = user32.GetAsyncKeyState(VK_LWIN) & 0x8000
            rwin = user32.GetAsyncKeyState(VK_RWIN) & 0x8000
            if lwin or rwin:
                # 调用回调（打开预热窗口），在 keyboard 线程中执行
                try:
                    self._on_trigger()
                    print("[WinEHook] 捕获键盘事件:", event)
                except Exception as e:
                    print(f"[WinEHook] 回调异常: {e}", flush=True)
                return False  # 拦截 E 键，阻止资源管理器
        return True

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
        print("[WinEHook] 已停止。", flush=True)

    @property
    def is_running(self) -> bool:
        return self._running
