"""
状态机追踪器：模拟 WinEHook 的事件处理逻辑，
暴露内部状态 + Windows 侧按键状态的每一步变化。
用于验证所有场景的正确性。
"""

from dataclasses import dataclass, field


@dataclass
class WinState:
    """模拟 Windows 侧的按键状态（Windows 认为的按键状态）"""
    win_held: bool = False          # Windows 是否认为 Win 键按住
    other_keys: dict = field(default_factory=dict)  # {key_name: is_down}

    def describe(self) -> str:
        parts = []
        if self.win_held:
            parts.append("Win↓")
        for k, v in self.other_keys.items():
            if v:
                parts.append(f"{k}↓")
        return " + ".join(parts) if parts else "(空)"


@dataclass
class HookState:
    """WinEHook 内部状态"""
    win_down: bool = False
    intercepted: bool = False
    forwarded_keys: set = field(default_factory=set)
    has_forwarded: bool = False
    simulating: bool = False

    def describe(self) -> str:
        parts = [f"win={self.win_down}", f"intercepted={self.intercepted}", f"has_fwd={self.has_forwarded}"]
        if self.forwarded_keys:
            parts.append(f"fwd_keys={self.forwarded_keys}")
        if self.simulating:
            parts.append("SIMULATING")
        return " | ".join(parts)


class HookSimulator:
    """模拟 WinEHook 的状态机，不实际调用 keyboard/ctypes"""

    def __init__(self):
        self.hook = HookState()
        self.win = WinState()
        self.win_down_time = 0.0
        self.current_time = 0.0
        self.log: list[str] = []
        self.callback_fired = False

    def _forward_key_events_to_windows(self, key_name: str):
        """模拟 _forward_key 发给 Windows 的事件序列（不含 Win↑）"""
        self.win.win_held = True
        self.win.other_keys[key_name] = True
        # key up
        self.win.other_keys[key_name] = False
        # ★ 不发 Win↑，Windows 保持 Win 按住

    def _send_win_up_to_windows(self):
        """模拟 _send_win_up 发给 Windows 的事件"""
        self.win.win_held = False

    def _open_start_menu_to_windows(self):
        """模拟 _open_start_menu 发给 Windows 的事件序列"""
        self.win.win_held = True
        self.win.win_held = False

    def process(self, event_name: str, event_type: str) -> str:
        """处理一个事件，返回这一行的 trace 字符串"""
        h = self.hook
        before_hook = h.describe()
        before_win = self.win.describe()

        action = ""
        return_val = True

        # ── 复制 _on_key_event 的逻辑 ──
        if h.simulating:
            action = "放行(模拟中)"
            return_val = True
            # 模拟事件也会影响 Windows 状态
            if event_name in ('windows', 'left windows', 'right windows'):
                if event_type == 'down':
                    self.win.win_held = True
                elif event_type == 'up':
                    self.win.win_held = False
            else:
                if event_type == 'down':
                    self.win.other_keys[event_name] = True
                elif event_type == 'up':
                    self.win.other_keys[event_name] = False
        else:
            name = event_name
            etype = event_type

            # 超时
            if h.win_down and self.current_time - self.win_down_time > 5:
                h.win_down = False
                h.intercepted = False
                h.forwarded_keys.clear()
                h.has_forwarded = False

            if name in ('windows', 'left windows', 'right windows'):
                if etype == 'down':
                    if h.win_down:
                        action = "忽略(Win重复)"
                        return_val = False
                    else:
                        h.win_down = True
                        self.win_down_time = self.current_time
                        h.intercepted = False
                        h.forwarded_keys.clear()
                        h.has_forwarded = False
                        action = "★拦截Win↓"
                        return_val = False
                elif etype == 'up':
                    h.win_down = False
                    if not h.intercepted and not h.has_forwarded:
                        self._open_start_menu_to_windows()
                        action = "拦截Win↑→弹开始菜单"
                    else:
                        self._send_win_up_to_windows()
                        action = "拦截Win↑→send_win_up"
                    h.intercepted = False
                    h.forwarded_keys.clear()
                    h.has_forwarded = False
                    return_val = False

            elif h.win_down and name in h.forwarded_keys:
                if etype == 'down':
                    action = f"抑制({name}重复)"
                    return_val = False
                elif etype == 'up':
                    h.forwarded_keys.discard(name)
                    action = f"拦截({name}↑,fwd移除)"
                    return_val = False

            elif h.win_down and etype == 'down':
                if name == 'e':
                    if not h.intercepted:
                        self.callback_fired = True
                        h.intercepted = True
                        action = "★拦截E→触发回调"
                    else:
                        action = "抑制E重复"
                    return_val = False
                else:
                    self._forward_key_events_to_windows(name)
                    h.forwarded_keys.add(name)
                    h.has_forwarded = True
                    action = f"转发Win+{name}(无Win↑)"
                    return_val = False

            elif h.win_down and etype == 'up':
                action = f"拦截({name}↑)"
                return_val = False

            else:
                action = "放行"
                return_val = True
                # 放行事件影响 Windows 状态
                if name in ('windows', 'left windows', 'right windows'):
                    if etype == 'down':
                        self.win.win_held = True
                    elif etype == 'up':
                        self.win.win_held = False
                else:
                    if etype == 'down':
                        self.win.other_keys[name] = True
                    elif etype == 'up':
                        self.win.other_keys[event_name] = False

        self.current_time += 0.1

        after_hook = h.describe()
        after_win = self.win.describe()

        # 检查 Windows 状态是否合理
        warnings = []
        if not h.win_down and self.win.win_held and not h.simulating:
            warnings.append("[BUG] Windows认为Win按住，但钩子已释放！")

        line = (
            f"{event_name:12s} {etype:4s} → {action:24s} | "
            f"hook: {after_hook:50s} | "
            f"Win侧: {after_win}"
        )
        if warnings:
            line += " | " + " ".join(warnings)

        self.log.append(line)
        return line

    def print_trace(self, title: str):
        print(f"\n{'='*120}")
        print(f"  场景: {title}")
        print(f"{'='*120}")
        header = f"{'事件':12s} {'类型':4s}   {'动作':24s} | {'钩子状态':50s} | Windows侧状态"
        print(header)
        print("-" * 120)
        for line in self.log:
            print(line)
        print(f"\n  最终 Windows 状态: {self.win.describe()}")
        if self.callback_fired:
            print(f"  [OK] 回调已触发")
        # 最终健康检查
        if not self.hook.win_down and self.win.win_held:
            print(f"  [BUG] 严重缺陷: Windows 认为 Win 键仍按住，但钩子已释放！")
        elif self.hook.win_down and not self.win.win_held:
            print(f"  [WARN] 不一致: 钩子认为 Win 按住，但 Windows 不知道")
        else:
            print(f"  [OK] 状态一致")


def run_scenario(title: str, events: list[tuple[str, str]]):
    """运行一个场景并打印 trace"""
    sim = HookSimulator()
    for name, etype in events:
        sim.process(name, etype)
    sim.print_trace(title)
    return sim


if __name__ == '__main__':
    # ── 场景 1: 单独 Win ──
    run_scenario("单独 Win 按下", [
        ('windows', 'down'),
        ('windows', 'up'),
    ])

    # ── 场景 2: Win+E ──
    run_scenario("Win+E", [
        ('windows', 'down'),
        ('e', 'down'),
        ('e', 'up'),
        ('windows', 'up'),
    ])

    # ── 场景 3: Win+D ──
    run_scenario("Win+D (转发)", [
        ('windows', 'down'),
        ('d', 'down'),
        ('d', 'up'),
        ('windows', 'up'),
    ])

    # ── 场景 4: Win+L 锁屏 ──
    run_scenario("Win+L (锁屏)", [
        ('windows', 'down'),
        ('l', 'down'),
        ('l', 'up'),
        ('windows', 'up'),
    ])

    # ── 场景 5: Win+E 长按（重复） ──
    run_scenario("Win+E 长按（E重复）", [
        ('windows', 'down'),
        ('e', 'down'),
        ('e', 'down'),  # repeat
        ('e', 'down'),  # repeat
        ('e', 'up'),
        ('windows', 'up'),
    ])

    # ── 场景 6: Win+Alt+Tab（Alt先释放） ──
    run_scenario("Win+Alt+Tab (Alt先释放)", [
        ('windows', 'down'),
        ('alt', 'down'),
        ('tab', 'down'),
        ('tab', 'up'),
        ('alt', 'up'),       # Alt 释放时 tab 还在 → forwarded_keys 还有 tab
        ('windows', 'up'),   # ← 这里会怎样？
    ])

    # ── 场景 7: Win+D 后单独按字母 ──
    run_scenario("Win+D 后单独按 F", [
        ('windows', 'down'),
        ('d', 'down'),
        ('d', 'up'),
        ('windows', 'up'),
        ('f', 'down'),
        ('f', 'up'),
    ])

    # ── 场景 8: Win 键重复 ──
    run_scenario("Win 键长按（Win重复）", [
        ('windows', 'down'),
        ('windows', 'down'),  # repeat
        ('windows', 'down'),  # repeat
        ('windows', 'up'),
    ])

    # ── 场景 9: Win+D 长按（D重复） ──
    run_scenario("Win+D 长按（D重复）", [
        ('windows', 'down'),
        ('d', 'down'),
        ('d', 'down'),  # repeat
        ('d', 'down'),  # repeat
        ('d', 'up'),
        ('windows', 'up'),
    ])

    # ── 场景 10: Win 按住 → 按多个不同键 ──
    run_scenario("Win+A 释放 → Win+B (同一次Win按住)", [
        ('windows', 'down'),
        ('a', 'down'),
        ('a', 'up'),
        ('b', 'down'),
        ('b', 'up'),
        ('windows', 'up'),
    ])

    print(f"\n{'='*120}")
    print("  分析完成，检查所有 [BUG] 标记")
    print(f"{'='*120}")
