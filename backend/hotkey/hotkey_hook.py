"""
劫持 Win+E：拦截 E 键，打印 Hello。
"""

import keyboard
import ctypes

user32 = ctypes.WinDLL('user32')
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short

VK_LWIN = 0x5B
VK_RWIN = 0x5C


def on_key_event(event):
    if event.name == 'e' and event.event_type == 'down':
        lwin = user32.GetAsyncKeyState(VK_LWIN) & 0x8000
        rwin = user32.GetAsyncKeyState(VK_RWIN) & 0x8000
        if lwin or rwin:
            print("Hello! 你按下了 Win+E", flush=True)
            return False  # 拦截 E 键，阻止资源管理器
    return True


print("按 Win+E 测试。其他按键不受影响。Ctrl+C 退出。", flush=True)
keyboard.hook(on_key_event, suppress=True)
keyboard.wait()
