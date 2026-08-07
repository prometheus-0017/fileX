import ctypes
import struct
import json
import sys

import win32gui
import win32process
import win32api

# ── Windows API 常量 ──────────────────────────────────────────────
PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
MEM_COMMIT = 0x1000
MEM_RELEASE = 0x8000
PAGE_READWRITE = 0x04
LVM_GETITEMCOUNT = 0x1004
LVM_GETITEMPOSITION = 0x1010
LVM_GETITEMTEXTW = 0x1073
LVM_GETITEMSPACING = 0x1023  # 获取图标间距 (LOWORD=宽度, HIWORD=高度)
LVIF_TEXT = 0x0001
MAX_ITEM_TEXT = 512

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# SendMessageW 原型
SendMessageW = user32.SendMessageW
SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
SendMessageW.restype = ctypes.c_longlong


# ── LVITEMW 结构体 (64 位) ────────────────────────────────────────
class LVITEMW(ctypes.Structure):
    _fields_ = [
        ("mask", ctypes.c_uint),
        ("iItem", ctypes.c_int),
        ("iSubItem", ctypes.c_int),
        ("state", ctypes.c_uint),
        ("stateMask", ctypes.c_uint),
        ("pszText", ctypes.c_uint64),
        ("cchTextMax", ctypes.c_int),
        ("iImage", ctypes.c_int),
        ("lParam", ctypes.c_uint64),
        ("iIndent", ctypes.c_int),
        ("iGroupId", ctypes.c_int),
        ("cColumns", ctypes.c_uint),
        ("puColumns", ctypes.c_uint64),
        ("piColFmt", ctypes.c_uint64),
        ("iGroup", ctypes.c_int),
    ]


# ── 定位桌面 ListView ────────────────────────────────────────────
def find_all_listviews():
    """查找所有可能的桌面 SysListView32 并返回图标数最多的那个"""
    candidates = []

    def _check_defview(parent_hwnd):
        sv = win32gui.FindWindowEx(parent_hwnd, None, "SHELLDLL_DefView", None)
        if sv:
            def _find_lv(h, _):
                if win32gui.GetClassName(h) == "SysListView32":
                    candidates.append(h)
                    return False
                return True
            win32gui.EnumChildWindows(sv, _find_lv, None)

    # 1) Progman
    progman = win32gui.FindWindow("Progman", None)
    if progman:
        _check_defview(progman)

    # 2) 所有 WorkerW
    hwnd = win32gui.FindWindowEx(None, None, "WorkerW", None)
    while hwnd:
        _check_defview(hwnd)
        hwnd = win32gui.FindWindowEx(None, hwnd, "WorkerW", None)

    if not candidates:
        raise RuntimeError("找不到桌面 SysListView32 控件")

    # 选择图标数最多的 ListView
    best = None
    best_count = -1
    for lv in candidates:
        c = SendMessageW(lv, LVM_GETITEMCOUNT, 0, 0)
        if c > best_count:
            best_count = c
            best = lv
    return best


# ── 远程内存操作 ──────────────────────────────────────────────────
def open_process(pid):
    h = kernel32.OpenProcess(PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE, False, pid)
    if not h:
        raise OSError(f"无法打开进程 {pid}")
    return h


def alloc_remote(h_process, size):
    addr = kernel32.VirtualAllocEx(h_process, None, size, MEM_COMMIT, PAGE_READWRITE)
    if not addr:
        raise OSError("VirtualAllocEx 失败")
    return addr


def free_remote(h_process, addr):
    kernel32.VirtualFreeEx(h_process, addr, 0, MEM_RELEASE)


def write_remote(h_process, addr, buf, size):
    written = ctypes.c_size_t()
    kernel32.WriteProcessMemory(h_process, addr, buf, size, ctypes.byref(written))


def read_remote(h_process, addr, size):
    buf = ctypes.create_string_buffer(size)
    kernel32.ReadProcessMemory(h_process, addr, buf, size, None)
    return buf


# ── 获取桌面图标 ──────────────────────────────────────────────────
def get_desktop_icons(lv_hwnd):
    """获取 Windows 桌面所有图标的名称和像素位置。

    Returns:
        list[dict]: [{'name': str, 'x': int, 'y': int}, ...]
    """
    _, pid = win32process.GetWindowThreadProcessId(lv_hwnd)
    count = SendMessageW(lv_hwnd, LVM_GETITEMCOUNT, 0, 0)
    if count <= 0:
        return []

    h_process = open_process(pid)
    try:
        lvitem_size = ctypes.sizeof(LVITEMW)
        text_buf_size = MAX_ITEM_TEXT * 2

        remote_buf = alloc_remote(h_process, lvitem_size + text_buf_size + 8)
        remote_lvitem = remote_buf
        remote_text = remote_buf + lvitem_size
        remote_pt = remote_buf + lvitem_size + text_buf_size

        icons = []
        for i in range(count):
            # ── 获取位置 ──
            SendMessageW(lv_hwnd, LVM_GETITEMPOSITION, i, remote_pt)
            pt_buf = read_remote(h_process, remote_pt, 8)
            x, y = struct.unpack("ll", pt_buf.raw)

            # ── 获取名称 ──
            write_remote(h_process, remote_text, b"\x00" * text_buf_size, text_buf_size)

            lvitem = LVITEMW()
            lvitem.mask = LVIF_TEXT
            lvitem.iItem = i
            lvitem.iSubItem = 0
            lvitem.pszText = remote_text
            lvitem.cchTextMax = MAX_ITEM_TEXT

            write_remote(h_process, remote_lvitem, ctypes.byref(lvitem), lvitem_size)

            text_len = SendMessageW(lv_hwnd, LVM_GETITEMTEXTW, i, remote_lvitem)

            text_buf = read_remote(h_process, remote_text, text_buf_size)
            name = text_buf.raw[:text_len * 2].decode("utf-16-le", errors="replace")

            icons.append({"name": name, "x": x, "y": y})

        free_remote(h_process, remote_buf)
    finally:
        kernel32.CloseHandle(h_process)

    return icons


def get_icon_spacing(lv_hwnd, icons: list) -> tuple:
    """从图标位置推算图标间距和网格原点。

    Returns:
        (spacing_w, spacing_h, origin_x, origin_y): 图标间距和网格原点
    """
    if len(icons) < 2:
        return (75, 80, 0, 0)  # 默认值

    def calc_spacing_and_origin(coords):
        """从坐标列表推算网格间距和原点"""
        if len(coords) < 2:
            return None, min(coords) if coords else 0
        # 网格原点是该方向的最小坐标
        origin = min(coords)
        # 计算相对于原点的坐标
        relative = sorted(set(c - origin for c in coords))
        if len(relative) < 2:
            return None, origin
        # 计算相邻坐标的差值
        diffs = [relative[i] - relative[i - 1] for i in range(1, len(relative)) if relative[i] - relative[i - 1] > 0]
        if not diffs:
            return None, origin
        # 统计每个差值出现的次数，取众数
        from collections import Counter
        counts = Counter(diffs)
        # 返回出现次数最多的差值和原点
        return counts.most_common(1)[0][0], origin

    # 收集所有 X 和 Y 坐标（去重）
    x_coords = [i['x'] for i in icons]
    y_coords = [i['y'] for i in icons]

    spacing_w, origin_x = calc_spacing_and_origin(x_coords)
    spacing_h, origin_y = calc_spacing_and_origin(y_coords)

    return (spacing_w or 75, spacing_h or 80, origin_x, origin_y)


# ── 公开接口 ──────────────────────────────────────────────────────
def get_win_desktop_layout() -> dict:
    """获取 Windows 桌面布局，供 FileX 系统同步使用。

    Returns:
        {
            'screen': {'width': int, 'height': int},
            'icon_spacing': {'width': int, 'height': int},
            'icons': [{'name': str, 'x': int, 'y': int}, ...]
        }

    Raises:
        RuntimeError: 当无法找到桌面 ListView 时
    """
    screen_w = win32api.GetSystemMetrics(0)
    screen_h = win32api.GetSystemMetrics(1)
    lv_hwnd = find_all_listviews()
    icons = get_desktop_icons(lv_hwnd)
    spacing_w, spacing_h, origin_x, origin_y = get_icon_spacing(lv_hwnd, icons)
    return {
        'screen': {'width': screen_w, 'height': screen_h},
        'icon_spacing': {'width': spacing_w, 'height': spacing_h},
        'icon_origin': {'x': origin_x, 'y': origin_y},
        'icons': icons,
    }


# ── 主程序 (独立运行时) ──────────────────────────────────────────
def main():
    print("=" * 60)
    print("  Windows 桌面布局查询工具")
    print("=" * 60)

    layout = get_win_desktop_layout()
    icons = layout['icons']
    screen = layout['screen']

    print(f"\n屏幕分辨率: {screen['width']} x {screen['height']}")
    print(f"共检测到 {len(icons)} 个桌面图标:\n")
    print(f"{'序号':<6}{'图标名称':<40}{'位置 (X, Y)'}")
    print("-" * 60)
    for idx, icon in enumerate(icons, 1):
        print(f"{idx:<6}{icon['name']:<40}({icon['x']}, {icon['y']})")

    json_path = "desktop_layout.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(layout, f, ensure_ascii=False, indent=2)
    print(f"\n布局数据已保存到: {json_path}")


if __name__ == "__main__":
    main()
