"""
Shell Operation - 把复制/移动交给 Windows shell 引擎（SHFileOperationW）。

这样粘贴过程和原生文件管理器完全一致：shell 自己的进度对话框、同名冲突的
“替换 / 跳过 / 只保留最新 / 重命名”对话框、长路径与保留名处理、撤销信息，
以及操作结束后的 SHChangeNotify 刷新都是系统行为，我们只负责传参。

非交互模式（自动化测试、后台任务）会加上 FOF_SILENT | FOF_NOCONFIRMATION |
FOF_NOERRORUI，绝不打断调用方。
"""
import os
import ctypes
import ctypes.wintypes

# --- 操作类型 --- #
FO_MOVE = 0x1
FO_COPY = 0x2

# --- 标志（ShlObj.h 中的 FOF_*，都是 WORD） --- #
# 注意不要加 FOF_MULTIDESTFILES：它一经指定，shell 就把 pTo 理解为
# “与 pFrom 一一对应的目标文件名列表”，而不是目标目录，paste 到目录会变成
# 复制目标目录本身（实测得到 “dst - 副本”）。
FOF_SILENT = 0x0004                  # 不显示进度对话框
FOF_RENAMEONCOLLISION = 0x0008       # 同名时由 shell 自动改名（本地化，“xxx - 副本”）
FOF_NOCONFIRMATION = 0x0010          # 不询问
FOF_ALLOWUNDO = 0x0040               # 可撤销
FOF_NOERRORUI = 0x0200               # 出错不弹窗，只返回错误码
FOF_WANTNUITEWARNING = 0x2000        # 合并到已存在目录时不询问

ERROR_CANCELLED = 1223

# --- SHChangeNotify --- #
SHCNE_UPDATEDIR = 0x00001000
SHCNF_PATHW = 0x5
SHCNF_FLUSHNOWAIT = 0x2000

COINIT_APARTMENTTHREADED = 0x2
S_OK = 0
S_FALSE = 1

IS_WINDOWS = os.name == 'nt'


class ShellOperationError(RuntimeError):
    """shell 操作失败。aborted=True 表示是用户主动取消，不算错误。"""

    def __init__(self, message: str, code: int = 0, aborted: bool = False):
        super().__init__(message)
        self.code = code
        self.aborted = aborted


if IS_WINDOWS:
    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ('hwnd', ctypes.wintypes.HWND),
            ('wFunc', ctypes.wintypes.UINT),
            ('pFrom', ctypes.wintypes.LPCWSTR),
            ('pTo', ctypes.wintypes.LPCWSTR),
            ('fFlags', ctypes.wintypes.USHORT),
            ('fAnyOperationsAborted', ctypes.wintypes.BOOL),
            ('hNameMappings', ctypes.wintypes.LPVOID),
            ('lpszProgressTitle', ctypes.wintypes.LPCWSTR),
        ]

    _shell32 = ctypes.windll.shell32
    _ole32 = ctypes.windll.ole32

    _shell32.SHFileOperationW.argtypes = [ctypes.POINTER(SHFILEOPSTRUCTW)]
    _shell32.SHFileOperationW.restype = ctypes.c_int
    _shell32.SHChangeNotify.argtypes = [
        ctypes.c_long, ctypes.wintypes.UINT,
        ctypes.c_wchar_p, ctypes.c_wchar_p,
    ]
    _shell32.SHChangeNotify.restype = None
    _ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    _ole32.CoInitializeEx.restype = ctypes.c_long
    _ole32.CoUninitialize.argtypes = []
    _ole32.CoUninitialize.restype = None


class ShellOperationService:
    """SHFileOperationW 的薄封装：复制到目录、移动到目录、通知 shell 刷新。"""

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def copy_to(self, sources: list, destination: str, interactive: bool = True) -> dict:
        """把 sources 复制到目录 destination（原生复制过程）。"""
        return self._run(FO_COPY, sources, destination, interactive)

    def move_to(self, sources: list, destination: str, interactive: bool = True) -> dict:
        """把 sources 移动到目录 destination（原生剪切/拖放移动过程）。"""
        return self._run(FO_MOVE, sources, destination, interactive)

    def notify_changed(self, paths: list) -> None:
        """通知 shell 目录内容已变化，让打开的资源管理器窗口刷新。"""
        if not IS_WINDOWS:
            return
        for path in self._clean_paths(paths):
            try:
                _shell32.SHChangeNotify(
                    SHCNE_UPDATEDIR, SHCNF_PATHW | SHCNF_FLUSHNOWAIT, path, None
                )
            except Exception:
                # 刷新失败不影响已经完成的文件操作
                pass

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #
    def _run(self, func: int, sources: list, destination: str, interactive: bool) -> dict:
        self._require_windows()

        sources = self._clean_paths(sources)
        destination = self._clean_destination(destination)
        if not sources:
            raise ValueError('sources is required')
        if not os.path.isdir(destination):
            raise NotADirectoryError(f"Not a directory: {destination}")

        flags = FOF_ALLOWUNDO | FOF_WANTNUITEWARNING
        if not interactive:
            # 静默：不弹窗，同名由 shell 改名，出错只返回错误码
            flags |= FOF_SILENT | FOF_NOCONFIRMATION | FOF_NOERRORUI | FOF_RENAMEONCOLLISION

        operation = 'move' if func == FO_MOVE else 'copy'
        # LPCWSTR 由 ctypes 持有，必须在 SHFileOperationW 返回前保持存活
        p_from = self._make_double_null(sources)
        p_to = self._make_double_null([destination])

        data = SHFILEOPSTRUCTW()
        data.hwnd = None                 # 无拥有者窗口，对话框以桌面为父
        data.wFunc = func
        data.pFrom = p_from
        data.pTo = p_to
        data.fFlags = flags

        com_owner = self._co_initialize()
        try:
            code = _shell32.SHFileOperationW(ctypes.byref(data))
        finally:
            self._co_uninitialize(com_owner)

        if code == ERROR_CANCELLED:
            raise ShellOperationError(
                f'{operation} cancelled by user', code=ERROR_CANCELLED, aborted=True
            )
        if code != 0:
            raise ShellOperationError(
                f'SHFileOperationW({operation}) failed with code {code}', code=code
            )

        return {
            'operation': operation,
            'engine': 'shell',
            'sources': sources,
            'destination': destination,
            # 部分条目被跳过（比如单项取消）时为 True，操作整体仍已完成
            'aborted': bool(data.fAnyOperationsAborted),
        }

    @staticmethod
    def _clean_paths(paths: list) -> list:
        """规范化为绝对路径；shell 不接受尾随反斜杠和通配符。"""
        result = []
        for path in paths or []:
            if not path:
                continue
            normalized = os.path.normpath(str(path))
            if normalized.endswith(':\\'):        # 盘符根目录无法被 shell 复制
                continue
            if normalized not in result:
                result.append(normalized)
        return result

    @staticmethod
    def _clean_destination(destination: str) -> str:
        normalized = os.path.normpath(str(destination))
        return normalized

    @staticmethod
    def _make_double_null(paths: list) -> str:
        """SHFILEOPSTRUCT 的字符串列表：每项以 NUL 结尾，整表再以 NUL 收尾。"""
        return '\0'.join(paths) + '\0\0'

    @staticmethod
    def _co_initialize() -> bool:
        """shell 对话框需要 COM；返回是否由本次调用负责反初始化。

        线程已经以其它模型（如 MTA）初始化过时 CoInitializeEx 会返回
        RPC_E_CHANGED_MODE，此时不属于我们拥有，不能调 CoUninitialize。
        """
        result = _ole32.CoInitializeEx(None, COINIT_APARTMENTTHREADED)
        return result in (S_OK, S_FALSE)

    @staticmethod
    def _co_uninitialize(owned: bool) -> None:
        if owned:
            try:
                _ole32.CoUninitialize()
            except Exception:
                pass

    @staticmethod
    def _require_windows() -> None:
        if not IS_WINDOWS:
            raise ShellOperationError('native shell operations require Windows')
