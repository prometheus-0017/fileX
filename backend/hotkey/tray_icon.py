"""
FileX Windows 系统托盘图标（原生 ctypes 直调 Shell_NotifyIcon）

用户诉求：双击托盘图标即打开 FileX 窗口；Win+E 热钩子已停用，托盘是唯一入口。

为什么不用 pystray：其 win32 后端（pystray._win32.Icon._on_notify）
只识别 WM_LBUTTONUP，会把单击当作触发；且一次双击会连发两次
LBUTTONUP → 默认项被调用两次，不符合"仅双击"的语义。

线程模型：
  - 托盘窗口和消息循环运行在守护线程上
  - 窗口过程用 Python 实现，WNDPROC 实例保存在 self 上防止 GC
  - 通过 PostMessage(WM_CLOSE) 通知消息循环退出
  - explorer 重启（TaskbarCreated 广播）会自动重新添加图标
"""
from __future__ import annotations

import ctypes
import os
import sys
import tempfile
import threading
from ctypes import wintypes
from typing import Callable, Optional

from PIL import Image, ImageDraw


# ── Win32 常量 ─────────────────────────────────────────────
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_USER = 0x0400
WM_TRAYICON = WM_USER + 1

WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203

NIM_ADD = 0x00000000
NIM_DELETE = 0x00000002

NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004

LR_LOADFROMFILE = 0x00000010
IMAGE_ICON = 1

TRAY_UID = 0x4658  # 'FX'


# ── 结构体 ────────────────────────────────────────────────
class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ('cbSize', wintypes.UINT),
        ('style', wintypes.UINT),
        ('lpfnWndProc', ctypes.c_void_p),
        ('cbClsExtra', ctypes.c_int),
        ('cbWndExtra', ctypes.c_int),
        ('hInstance', wintypes.HINSTANCE),
        ('hIcon', wintypes.HICON),
        ('hCursor', wintypes.HANDLE),
        ('hbrBackground', wintypes.HBRUSH),
        ('lpszMenuName', wintypes.LPCWSTR),
        ('lpszClassName', wintypes.LPCWSTR),
        ('hIconSm', wintypes.HICON),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    """Windows 7+ 完整布局；uVersion 保持 0，
    这样回调消息的 lParam 低 16 位直接是鼠标消息 ID。"""
    _fields_ = [
        ('cbSize', wintypes.DWORD),
        ('hWnd', wintypes.HWND),
        ('uID', wintypes.UINT),
        ('uFlags', wintypes.UINT),
        ('uCallbackMessage', wintypes.UINT),
        ('hIcon', wintypes.HICON),
        ('szTip', wintypes.WCHAR * 128),
        ('dwState', wintypes.DWORD),
        ('dwStateMask', wintypes.DWORD),
        ('szInfo', wintypes.WCHAR * 256),
        ('uVersion', wintypes.UINT),
        ('szInfoTitle', wintypes.WCHAR * 64),
        ('dwInfoFlags', wintypes.DWORD),
        ('guidItem', ctypes.c_byte * 16),
        ('hBalloonIcon', wintypes.HICON),
    ]


# ── Win32 函数签名 ─────────────────────────────────────────
_user32 = ctypes.windll.user32
_shell32 = ctypes.windll.shell32
_kernel32 = ctypes.windll.kernel32

_user32.RegisterClassExW.restype = wintypes.ATOM
_user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
_user32.UnregisterClassW.restype = wintypes.BOOL
_user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
_user32.CreateWindowExW.restype = wintypes.HWND
_user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]
_user32.DefWindowProcW.restype = ctypes.c_long
_user32.DefWindowProcW.argtypes = [
    wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
]
_user32.LoadImageW.restype = wintypes.HANDLE
_user32.LoadImageW.argtypes = [
    wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
    ctypes.c_int, ctypes.c_int, wintypes.UINT,
]
_user32.DestroyIcon.restype = wintypes.BOOL
_user32.DestroyIcon.argtypes = [wintypes.HICON]
_user32.GetMessageW.restype = ctypes.c_int
_user32.GetMessageW.argtypes = [
    ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT,
]
_user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
_user32.DispatchMessageW.restype = ctypes.c_long
_user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
_user32.PostQuitMessage.argtypes = [ctypes.c_int]
_user32.PostMessageW.restype = wintypes.BOOL
_user32.PostMessageW.argtypes = [
    wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
]
_user32.DestroyWindow.restype = wintypes.BOOL
_user32.DestroyWindow.argtypes = [wintypes.HWND]
_user32.RegisterWindowMessageW.restype = wintypes.UINT
_user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]

_shell32.Shell_NotifyIconW.restype = wintypes.BOOL
_shell32.Shell_NotifyIconW.argtypes = [
    wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW),
]

_WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_long, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
)

# explorer 重启时广播 TaskbarCreated，需要重新 AddIcon
_WM_TASKBARCREATED = _user32.RegisterWindowMessageW("TaskbarCreated")


# ── 图标绘制 ──────────────────────────────────────────────
def _build_default_icon_image(size: int = 64) -> Image.Image:
    """生成一个简易 FileX 图标（不依赖任何外部资源）。"""
    img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(
        (1, 1, size - 2, size - 2),
        radius=max(4, size // 5),
        fill=(56, 132, 255, 255),
        outline=(30, 90, 200, 255),
    )
    bar_w = max(4, size // 8)
    top_pad = max(6, size // 5)
    left_pad = max(8, size // 4)
    d.rectangle((left_pad, top_pad, left_pad + bar_w, size - top_pad),
                fill=(255, 255, 255, 255))
    d.rectangle((left_pad, top_pad, size - left_pad, top_pad + bar_w),
                fill=(255, 255, 255, 255))
    mid_y = size // 2 - bar_w // 2
    d.rectangle((left_pad, mid_y, size - left_pad - bar_w // 2, mid_y + bar_w),
                fill=(255, 255, 255, 255))
    return img


def _load_hicon_from_image(img: Image.Image) -> Optional[wintypes.HICON]:
    """把 PIL.Image 写成临时 ICO 并用 LoadImageW 转成 HICON。"""
    fd, tmp_path = tempfile.mkstemp(suffix='.ico')
    os.close(fd)
    try:
        img.copy().save(
            tmp_path, format='ICO',
            sizes=[(s, s) for s in (16, 24, 32, 48, 64)],
        )
        hinst = _kernel32.GetModuleHandleW(None)
        hicon = _user32.LoadImageW(
            hinst, tmp_path, IMAGE_ICON, 32, 32, LR_LOADFROMFILE,
        )
        return wintypes.HICON(hicon) if hicon else None
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


# ── 主类 ──────────────────────────────────────────────────
class TrayIcon:
    """Windows 系统托盘图标；双击触发 on_trigger。

    用法：
        tray = TrayIcon(on_trigger=window_mgr.show_prewarm_window)
        tray.start()   # 非阻塞
        tray.stop()    # 停止并从托盘移除
    """

    _cls_counter = 0
    _cls_lock = threading.Lock()

    def __init__(
        self,
        on_trigger: Callable,
        tooltip: str = 'FileX（双击打开新窗口）',
        image: Optional[Image.Image] = None,
    ):
        self._on_trigger = on_trigger
        self._tooltip = tooltip
        self._image = image or _build_default_icon_image()

        self._thread: Optional[threading.Thread] = None
        self._ready = threading.Event()
        self._hwnd: Optional[wintypes.HWND] = None
        self._hicon: Optional[wintypes.HICON] = None
        self._wndproc_ref: Optional[_WNDPROC] = None  # 防 GC
        self._cls_name: Optional[str] = None
        self._hinst = _kernel32.GetModuleHandleW(None)
        self._running = False

    # ── 生命周期 ──────────────────────────────────────────
    def start(self):
        """非阻塞启动：守护线程里注册窗口 + 添加图标 + 跑消息循环。"""
        if self._running:
            return
        if not sys.platform.startswith('win'):
            print('[TrayIcon] 仅支持 Windows，已跳过。', flush=True)
            return
        self._running = True
        self._ready.clear()
        self._thread = threading.Thread(
            target=self._run,
            name='FileX-TrayIcon',
            daemon=True,
        )
        self._thread.start()
        # 等窗口 + 图标就绪（最多 3s，超时也继续不阻塞主流程）
        self._ready.wait(timeout=3.0)

    def stop(self):
        """请求线程退出消息循环并释放资源。"""
        if not self._running:
            return
        hwnd = self._hwnd
        if hwnd:
            _user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        self._running = False
        print('[TrayIcon] 已停止托盘图标。', flush=True)

    # ── 线程主体 ──────────────────────────────────────────
    def _run(self):
        # 1) HICON
        try:
            self._hicon = _load_hicon_from_image(self._image)
        except Exception as e:
            print(f'[TrayIcon] 生成图标失败: {e}', flush=True)
            self._hicon = None
        if not self._hicon:
            self._running = False
            self._ready.set()
            return

        # 2) 注册窗口类
        self._wndproc_ref = _WNDPROC(self._wnd_proc)
        with TrayIcon._cls_lock:
            TrayIcon._cls_counter += 1
            cls_name = f'FileXTrayWindow_{TrayIcon._cls_counter}_{id(self)}'
        self._cls_name = cls_name

        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = ctypes.cast(self._wndproc_ref, ctypes.c_void_p)
        wc.hInstance = self._hinst
        wc.lpszClassName = cls_name
        if not _user32.RegisterClassExW(ctypes.byref(wc)):
            print(f'[TrayIcon] 注册窗口类失败: {ctypes.WinError()}', flush=True)
            self._cleanup()
            self._ready.set()
            return

        # 3) 创建隐藏消息窗口（不显示，仅接收托盘回调）
        hwnd = _user32.CreateWindowExW(
            0, cls_name, 'FileX Tray', 0,
            0, 0, 0, 0,
            None, None, self._hinst, None,
        )
        if not hwnd:
            print(f'[TrayIcon] 创建托盘窗口失败: {ctypes.WinError()}', flush=True)
            self._cleanup()
            self._ready.set()
            return
        self._hwnd = wintypes.HWND(hwnd)

        # 4) 添加托盘图标
        self._add_icon()
        print('[TrayIcon] 已启动托盘图标，双击可打开 FileX 窗口。', flush=True)
        self._ready.set()

        # 5) 消息循环
        msg = wintypes.MSG()
        try:
            while True:
                r = _user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if r == 0 or r == -1:  # WM_QUIT 或错误
                    break
                _user32.TranslateMessage(ctypes.byref(msg))
                _user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            self._cleanup()

    # ── 窗口过程 ──────────────────────────────────────────
    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        if msg == WM_TRAYICON:
            # 未启用 NOTIFYICON_VERSION_4 → lParam 低 16 位是鼠标消息 ID
            mouse_msg = lparam & 0xFFFF
            if mouse_msg == WM_LBUTTONDBLCLK:
                try:
                    self._on_trigger()
                except Exception as e:
                    print(f'[TrayIcon] 回调异常: {e}', flush=True)
            # 单击 / 右键暂不处理（保持"仅双击"语义）
            return 0
        if _WM_TASKBARCREATED and msg == _WM_TASKBARCREATED:
            # explorer 重启 → 重新添加图标
            self._hwnd = wintypes.HWND(hwnd)
            self._add_icon()
            return 0
        if msg == WM_CLOSE:
            self._remove_icon()
            _user32.DestroyWindow(hwnd)
            return 0
        if msg == WM_DESTROY:
            _user32.PostQuitMessage(0)
            return 0
        return _user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    # ── 图标操作 ──────────────────────────────────────────
    def _make_nid(self) -> NOTIFYICONDATAW:
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = TRAY_UID
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = self._hicon
        nid.szTip = self._tooltip
        return nid

    def _add_icon(self):
        nid = self._make_nid()
        if not _shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)):
            print('[TrayIcon] Shell_NotifyIcon(NIM_ADD) 失败', flush=True)

    def _remove_icon(self):
        if self._hwnd and self._hicon:
            nid = self._make_nid()
            _shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))

    def _cleanup(self):
        try:
            self._remove_icon()
        except Exception:
            pass
        if self._hwnd:
            try:
                _user32.DestroyWindow(self._hwnd)
            except Exception:
                pass
            self._hwnd = None
        if self._cls_name:
            try:
                _user32.UnregisterClassW(self._cls_name, self._hinst)
            except Exception:
                pass
            self._cls_name = None
        if self._hicon:
            try:
                _user32.DestroyIcon(self._hicon)
            except Exception:
                pass
            self._hicon = None
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running
