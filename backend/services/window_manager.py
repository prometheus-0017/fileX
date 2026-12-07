"""
Window Manager - Window management with pre-warming for FileX.
Handles creating, showing, and pooling pywebview windows.
"""
import threading
import time
from typing import Optional, Callable

import webview
import ctypes
import ctypes.wintypes


class WindowManager:
    """Manage pywebview windows with pre-warming."""

    def __init__(self, url: str):
        """
        Args:
            url: URL to load in windows (Vite dev server or built frontend)
        """
        self.url = url
        self._windows: dict[str, webview.Window] = {}
        self._prewarm_window: Optional[webview.Window] = None
        self._prewarm_ready = False
        self._lock = threading.Lock()
        self._window_counter = 0
        self._on_window_close_callbacks: list[Callable] = []

    def _next_window_id(self) -> str:
        self._window_counter += 1
        return f'filex-{self._window_counter}'

    def _get_screen_size(self) -> tuple[int, int]:
        """Get primary screen resolution via Win32 API."""
        user32 = ctypes.windll.user32
        SM_CXSCREEN = 0
        SM_CYSCREEN = 1
        return user32.GetSystemMetrics(SM_CXSCREEN), user32.GetSystemMetrics(SM_CYSCREEN)

    def create_window(self, hidden: bool = False) -> webview.Window:
        """Create a new window, maximized on show."""
        window_id = self._next_window_id()

        window = webview.create_window(
            title='FileX',
            url=self.url,
            width=1200,
            height=800,
            min_size=(600, 400),
            hidden=hidden,
            resizable=True,
            text_select=True,
        )

        # Maximize automatically once the window is shown
        window.events.shown += lambda: window.maximize()

        self._windows[window_id] = window

        # Register close event
        window.events.closed += lambda: self._on_window_closed(window_id)

        return window

    def _on_window_closed(self, window_id: str):
        """Handle window close event."""
        with self._lock:
            if window_id in self._windows:
                del self._windows[window_id]

    def prewarm_next(self):
        """Pre-warm a hidden window for fast opening."""
        with self._lock:
            if self._prewarm_window is not None:
                return  # Already pre-warming
        
        window_id = self._next_window_id()

        # Create hidden window; will maximize when shown
        window = webview.create_window(
            title='FileX (pre-warming)',
            url=self.url,
            width=1200,
            height=800,
            hidden=True,
            resizable=True,
        )

        window.events.shown += lambda: window.maximize()
        
        self._prewarm_window = window
        self._windows[window_id] = window
        
        # Mark as ready after a short delay (allows frontend to initialize)
        def mark_ready():
            time.sleep(2)  # Wait for frontend to load
            with self._lock:
                self._prewarm_ready = True
        
        threading.Thread(target=mark_ready, daemon=True).start()

    def show_prewarm_window(self) -> Optional[webview.Window]:
        """
        Show the pre-warmed window and create a new pre-warmed one.
        Returns the shown window on success, or None if not available.
        """
        with self._lock:
            prewarm = self._prewarm_window
            ready = self._prewarm_ready
            self._prewarm_window = None
            self._prewarm_ready = False
        
        if prewarm and ready:
            # Show the pre-warmed window
            try:
                prewarm.show()
                self._force_foreground(prewarm)
            except Exception:
                pass
            
            # Create a new pre-warmed window for next time
            self.prewarm_next()
            return prewarm
        
        return None

    def _force_foreground(self, window: webview.Window):
        """Force a pywebview window to the foreground with focus."""
        try:
            hwnd = window.hwnd
            if not hwnd:
                return

            user32 = ctypes.windll.user32

            # 获取当前前台窗口
            fg_hwnd = user32.GetForegroundWindow()

            # 附加当前线程到前台线程的输入队列，绕过前台锁定
            current_tid = user32.GetCurrentThreadId()
            fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None)
            user32.AttachThreadInput(current_tid, fg_tid, True)

            # 将窗口带到前台
            user32.SetForegroundWindow(hwnd)
            user32.BringWindowToTop(hwnd)

            # 分离线程
            user32.AttachThreadInput(current_tid, fg_tid, False)

        except Exception:
            pass

    def navigate_in_window(self, window: webview.Window, path: str) -> bool:
        """Navigate *window* to *path* via evaluate_js (no reload).

        Returns True if JS was evaluated successfully.
        """
        # Escape path for JS string literal (backslashes + quotes)
        escaped = path.replace('\\', '\\\\').replace("'", "\\'")
        js = f"window.__filexNavigate && window.__filexNavigate('{escaped}')"
        try:
            window.evaluate_js(js)
            return True
        except Exception as e:
            print(f"[WindowManager] navigate_in_window error: {e}", flush=True)
            return False

    def get_active_count(self) -> int:
        """Get number of active windows."""
        return len(self._windows)
