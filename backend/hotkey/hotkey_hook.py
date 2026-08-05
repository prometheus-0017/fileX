"""
劫持 Win+E：拦截 E 键，触发回调（打开预热窗口）。
非阻塞启动，可随时停止以支持节能模式。
"""

import keyboard
from typing import Optional, Callable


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
            on_trigger: Win+E 被按下时的回调函数。
        """
        self._on_trigger = on_trigger
        self._hook_id: Optional[int] = None
        self._running = False
        self._win_down = 0           # Win 键按下计数（左+右）
        self._suppressed_during_win = False  # 当前 Win 按住期间是否有键被拦截

    def _on_key_event(self, event):
        """键盘事件处理，在 keyboard 内部线程中执行。"""
        name = event.name
        etype = event.event_type

        # 跟踪 Win 键状态
        if name in ('windows', 'left windows', 'right windows'):
            if etype == 'down':
                self._win_down += 1
            elif etype == 'up':
                self._win_down = max(0, self._win_down - 1)
                if self._suppressed_during_win:
                    # 拦截过键 → 也拦截 Win 的 keyup，防止开始菜单弹出
                    self._suppressed_during_win = False
                    return False
            return True

        # Win 按住时拦截 E 键
        if name == 'e' and etype == 'down' and self._win_down > 0:
            try:
                self._on_trigger()
            except Exception as e:
                print(f"[WinEHook] 回调异常: {e}", flush=True)
            self._suppressed_during_win = True
            return False  # 拦截 E，阻止资源管理器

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
