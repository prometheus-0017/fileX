// 按键定位（type-ahead）共享逻辑
import { onUnmounted } from 'vue'

/** 两次按键间隔超过该时间即清空缓冲，对齐资源管理器的输入窗口 */
const TYPE_AHEAD_TIMEOUT = 800

/**
 * 按键定位：在短时间内连续输入的字母累积成前缀，命中以该前缀开头的
 * 第一个条目并回调选中。文件列表与桌面共用这套缓冲 / 超时 / 匹配逻辑，
 * 各自只提供条目来源和选中方式。
 *
 * @param getItems 返回当前可定位的条目列表（显示顺序）
 * @param getName  取条目用于匹配的显示名
 * @param onSelect 命中条目后的选中回调，附带其在列表中的下标
 */
export function useTypeAhead<T>(
  getItems: () => T[],
  getName: (item: T) => string,
  onSelect: (item: T, index: number) => void,
) {
  let buffer = ''
  let timer: ReturnType<typeof setTimeout> | null = null

  function reset() {
    buffer = ''
    if (timer) {
      clearTimeout(timer)
      timer = null
    }
  }

  /**
   * 处理一次按键。命中可打印字符时消费该事件并返回 true（无论是否匹配到
   * 条目，都视为进入 type-ahead 输入窗口，交由调用方跳过后续分支）；
   * 修饰键组合或功能键返回 false，交回调用方继续处理。
   */
  function handleKey(e: KeyboardEvent): boolean {
    if (e.ctrlKey || e.altKey || e.metaKey || e.key.length !== 1) return false

    if (timer) clearTimeout(timer)
    buffer += e.key.toLowerCase()
    timer = setTimeout(reset, TYPE_AHEAD_TIMEOUT)

    const items = getItems()
    const index = items.findIndex(i => getName(i).toLowerCase().startsWith(buffer))
    if (index >= 0) onSelect(items[index], index)
    return true
  }

  onUnmounted(reset)

  return { handleKey, reset }
}
