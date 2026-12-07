"""
Clipboard Service - Windows system clipboard integration (CF_HDROP).

复制/剪切状态存放在*系统*剪贴板里，而不是某个窗口的内存中，因此 FileX 的每个
窗口以及资源管理器之间都能互相粘贴：

  CF_HDROP              DROPFILES 头 + 双 NUL 结尾的宽字符路径列表
  Preferred DropEffect  DROPEFFECT_COPY / DROPEFFECT_MOVE（缺失即代表复制）

这两个格式就是资源管理器识别/提供的文件剪贴板内容，因此双向都能粘贴。
数据为立即渲染（文件列表很小，成本可忽略），资源管理器同样接受非延迟渲染的
CF_HDROP。所有调用都用一把进程内锁串行化，避免多线程同时开关剪贴板。
"""
import os
import struct
import time
import ctypes
import ctypes.wintypes
import threading
from typing import Optional

# --- Win32 常量 ----------------------------------------------------------- #
CF_HDROP = 15

DROPEFFECT_NONE = 0
DROPEFFECT_COPY = 1
DROPEFFECT_MOVE = 2
DROPEFFECT_LINK = 4

GMEM_MOVEABLE = 0x0002
GMEM_SHARE = 0x0040

DROP_WIDE = 1                # DROPFILES.fWide：路径为 UTF-16
DROPFILES_SIZE = 20          # sizeof(DROPFILES) = DWORD + POINT + 2 * BOOL
DRAG_QUERY_ALL = 0xFFFFFFFF  # DragQueryFileW(-1) -> 条目数量
MAX_PATH = 260

_OPEN_RETRIES = 8            # 剪贴板可能被其它进程锁住，重试而不是直接失败
_OPEN_RETRY_DELAY = 0.03

IS_WINDOWS = os.name == 'nt'

FORMAT_PREFERRED_DROPEFFECT = 'Preferred DropEffect'


class ClipboardUnavailable(RuntimeError):
    """剪贴板无法打开，或当前运行平台不支持 shell 剪贴板。"""


if IS_WINDOWS:
    class DROPFILES(ctypes.Structure):
        _fields_ = [
            ('pFiles', ctypes.wintypes.DWORD),   # 路径数据相对结构体起点的偏移
            ('pt', ctypes.wintypes.POINT),       # 拖放锚点，粘贴时无关紧要
            ('fNC', ctypes.wintypes.BOOL),       # 坐标是否为非客户区坐标
            ('fWide', ctypes.wintypes.BOOL),     # 路径是否为 Unicode
        ]

    _user32 = ctypes.windll.user32
    _kernel32 = ctypes.windll.kernel32
    _shell32 = ctypes.windll.shell32

    # 64 位下必须显式声明原型，否则句柄会被默认的 int 返回值截断。
    _user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    _user32.OpenClipboard.restype = ctypes.wintypes.BOOL
    _user32.CloseClipboard.argtypes = []
    _user32.CloseClipboard.restype = ctypes.wintypes.BOOL
    _user32.EmptyClipboard.argtypes = []
    _user32.EmptyClipboard.restype = ctypes.wintypes.BOOL
    _user32.IsClipboardFormatAvailable.argtypes = [ctypes.c_uint]
    _user32.IsClipboardFormatAvailable.restype = ctypes.wintypes.BOOL
    _user32.GetClipboardData.argtypes = [ctypes.c_uint]
    _user32.GetClipboardData.restype = ctypes.c_void_p
    _user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    _user32.SetClipboardData.restype = ctypes.c_void_p
    _user32.RegisterClipboardFormatW.argtypes = [ctypes.wintypes.LPCWSTR]
    _user32.RegisterClipboardFormatW.restype = ctypes.c_uint
    _user32.GetClipboardSequenceNumber.argtypes = []
    _user32.GetClipboardSequenceNumber.restype = ctypes.wintypes.DWORD

    _kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    _kernel32.GlobalAlloc.restype = ctypes.c_void_p
    _kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    _kernel32.GlobalLock.restype = ctypes.c_void_p
    _kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    _kernel32.GlobalUnlock.restype = ctypes.wintypes.BOOL
    _kernel32.GlobalSize.argtypes = [ctypes.c_void_p]
    _kernel32.GlobalSize.restype = ctypes.c_size_t
    _kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    _kernel32.GlobalFree.restype = ctypes.c_void_p

    _shell32.DragQueryFileW.argtypes = [
        ctypes.c_void_p,                       # HDROP
        ctypes.c_uint,                         # 索引，0xFFFFFFFF 表示数量
        ctypes.POINTER(ctypes.c_wchar),        # 缓冲区
        ctypes.c_uint,                         # 缓冲区字符数
    ]
    _shell32.DragQueryFileW.restype = ctypes.c_uint


class ClipboardService:
    """读写 shell 文件剪贴板（CF_HDROP + Preferred DropEffect）。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._format_cache: dict = {}

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def copy_files(self, paths: list) -> dict:
        """把文件列表以“复制”方式写入系统剪贴板（Ctrl+C）。"""
        return self._write(paths, DROPEFFECT_COPY)

    def cut_files(self, paths: list) -> dict:
        """把文件列表以“剪切”方式写入系统剪贴板（Ctrl+X）。"""
        return self._write(paths, DROPEFFECT_MOVE)

    def clear(self) -> dict:
        """清空剪贴板。"""
        self._require_windows()
        with self._lock, self._open() as _:
            if not _user32.EmptyClipboard():
                raise ClipboardUnavailable(f"EmptyClipboard failed: {self._last_error()}")
        return self.get_state()

    def get_state(self) -> dict:
        """
        读取当前剪贴板状态。

        Returns:
            {
              'available': bool,     # 是否有可粘贴的文件
              'paths': [str],        # 文件全路径（剪切时已过滤不存在的源）
              'operation': 'copy'|'move'|'none',
              'effect': int,         # 原始 DROPEFFECT 位掩码
              'count': int,
              'sequence': int,       # 剪贴板版本号，未变化即说明无需重新拉取
            }
        """
        if not IS_WINDOWS:
            return {
                'available': False, 'paths': [], 'operation': 'none',
                'effect': DROPEFFECT_NONE, 'count': 0, 'sequence': 0,
            }

        sequence = _user32.GetClipboardSequenceNumber()
        with self._lock, self._open() as _:
            paths = self._read_hdrop_locked()
            effect = self._read_dword_locked(self._format(FORMAT_PREFERRED_DROPEFFECT))

        # 剪切后的源会被移走：过滤掉不存在的路径，避免界面残留“幽灵”条目
        if effect is not None and effect & DROPEFFECT_MOVE:
            paths = [p for p in paths if os.path.exists(p)]

        operation = 'none'
        if paths:
            operation = 'move' if (effect or 0) & DROPEFFECT_MOVE else 'copy'

        return {
            'available': bool(paths),
            'paths': paths,
            'operation': operation,
            'effect': effect if effect is not None else DROPEFFECT_NONE,
            'count': len(paths),
            'sequence': sequence,
        }

    # ------------------------------------------------------------------ #
    # Writing
    # ------------------------------------------------------------------ #
    def _write(self, paths: list, effect: int) -> dict:
        self._require_windows()
        paths = self._normalize(paths)
        if not paths:
            raise ValueError('paths is required')

        with self._lock, self._open() as _:
            if not _user32.EmptyClipboard():
                raise ClipboardUnavailable(f"EmptyClipboard failed: {self._last_error()}")
            self._set_hdrop_locked(paths)
            self._set_dword_locked(self._format(FORMAT_PREFERRED_DROPEFFECT), effect)

        return self.get_state()

    def _set_hdrop_locked(self, paths: list) -> None:
        """写入 CF_HDROP（结构体头 + 双 NUL 结尾的 UTF-16 路径列表）。"""
        header = DROPFILES()
        header.pFiles = DROPFILES_SIZE
        header.pt.x = 0
        header.pt.y = 0
        header.fNC = 0
        header.fWide = DROP_WIDE

        body = ''.join(path + '\0' for path in paths) + '\0'
        payload = ctypes.string_at(ctypes.byref(header), DROPFILES_SIZE) + body.encode('utf-16-le')
        self._set_raw_locked(CF_HDROP, payload)

    def _set_dword_locked(self, fmt: int, value: int) -> None:
        # Preferred DropEffect 就是一个本机字节序的 DWORD
        self._set_raw_locked(fmt, struct.pack('=I', value))

    def _set_raw_locked(self, fmt: int, data: bytes) -> None:
        """把裸字节以可共享的全局内存挂到剪贴板的指定格式上。"""
        handle = _kernel32.GlobalAlloc(GMEM_MOVEABLE | GMEM_SHARE, len(data))
        if not handle:
            raise ClipboardUnavailable(f"GlobalAlloc failed: {self._last_error()}")

        pointer = _kernel32.GlobalLock(handle)
        if not pointer:
            _kernel32.GlobalFree(handle)
            raise ClipboardUnavailable(f"GlobalLock failed: {self._last_error()}")
        try:
            ctypes.memmove(pointer, data, len(data))
        finally:
            _kernel32.GlobalUnlock(handle)

        # 成功后内存归属权转移给剪贴板，失败才需要自行释放
        if not _user32.SetClipboardData(fmt, handle):
            _kernel32.GlobalFree(handle)
            raise ClipboardUnavailable(f"SetClipboardData failed: {self._last_error()}")

    # ------------------------------------------------------------------ #
    # Reading
    # ------------------------------------------------------------------ #
    def _read_hdrop_locked(self) -> list:
        if not _user32.IsClipboardFormatAvailable(CF_HDROP):
            return []
        hdrop = _user32.GetClipboardData(CF_HDROP)
        if not hdrop:
            return []

        count = _shell32.DragQueryFileW(hdrop, DRAG_QUERY_ALL, None, 0)
        paths = []
        for index in range(count):
            length = _shell32.DragQueryFileW(hdrop, index, None, 0)
            buffer = ctypes.create_unicode_buffer(max(length + 1, MAX_PATH))
            if _shell32.DragQueryFileW(hdrop, index, buffer, len(buffer)):
                paths.append(os.path.normpath(buffer.value))
        return paths

    def _read_dword_locked(self, fmt: int) -> Optional[int]:
        if not fmt or not _user32.IsClipboardFormatAvailable(fmt):
            return None
        handle = _user32.GetClipboardData(fmt)
        if not handle or _kernel32.GlobalSize(handle) < 4:
            return None
        pointer = _kernel32.GlobalLock(handle)
        if not pointer:
            return None
        try:
            return ctypes.cast(pointer, ctypes.POINTER(ctypes.wintypes.DWORD)).contents.value
        finally:
            _kernel32.GlobalUnlock(handle)

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _format(self, name: str) -> int:
        """注册（并缓存）自定义剪贴板格式 ID。"""
        fmt = self._format_cache.get(name)
        if not fmt:
            fmt = _user32.RegisterClipboardFormatW(name)
            self._format_cache[name] = fmt
        return fmt

    class _ClipboardHandle:
        """with 语句：负责重试打开、结束时关闭剪贴板。"""

        def __init__(self, service: 'ClipboardService'):
            self._service = service

        def __enter__(self) -> 'ClipboardService':
            return self._service

        def __exit__(self, *exc_info) -> None:
            _user32.CloseClipboard()

    def _open(self):
        if not IS_WINDOWS:
            raise ClipboardUnavailable('clipboard requires Windows')

        for attempt in range(_OPEN_RETRIES):
            if _user32.OpenClipboard(None):
                return self._ClipboardHandle(self)
            time.sleep(_OPEN_RETRY_DELAY)

        raise ClipboardUnavailable(f"OpenClipboard failed: {self._last_error()}")

    @staticmethod
    def _normalize(paths: list) -> list:
        result = []
        for path in paths or []:
            if not path:
                continue
            normalized = os.path.normpath(str(path))
            if normalized not in result:
                result.append(normalized)
        return result

    @staticmethod
    def _last_error() -> str:
        try:
            return f'{ctypes.WinError().winerror}'
        except Exception:
            return 'unknown'

    @staticmethod
    def _require_windows() -> None:
        if not IS_WINDOWS:
            raise ClipboardUnavailable('clipboard requires Windows')
