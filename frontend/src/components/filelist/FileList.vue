<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch, nextTick } from 'vue'
import { useFileStore } from '../../stores'
import { shellApi } from '../../api'
import { useTypeAhead } from '../../composables/useTypeAhead'
import type { FileItem, SortOption, ViewMode } from '../../types'

const props = defineProps<{
  items: FileItem[]
  selectedPaths: Set<string>
  viewMode: ViewMode
  sortOption: SortOption
  foldersFirst: boolean
  loading: boolean
}>()

const emit = defineEmits<{
  open: [item: FileItem]
  sort: [field: SortOption['field']]
  'toggle-folders-first': [val: boolean]
  contextmenu: [event: MouseEvent, target: FileItem | null]
  up: []
}>()

const fileStore = useFileStore()
const containerRef = ref<HTMLElement>()
// Shift 连选的锚点：最后一次单击/Ctrl 单击选中的条目，对齐资源管理器行为
const anchorPath = ref<string | null>(null)
const renamingItem = ref<string | null>(null)
const renameValue = ref('')
const renameInputRef = ref<HTMLInputElement | null>(null)
function setRenameInputRef(el: any) {
  renameInputRef.value = el as HTMLInputElement | null
}

// 按键定位：与桌面共用同一套 type-ahead 逻辑
const typeAhead = useTypeAhead<FileItem>(
  () => props.items,
  (item) => item.name,
  (item, idx) => {
    fileStore.toggleSelect(item.path, false)
    anchorPath.value = item.path
    scrollItemIntoView(idx)
  },
)

// 切换目录后锚点失效，重置掉
watch(() => fileStore.currentPath, () => {
  anchorPath.value = null
})

// Watch for pendingRenamePath from store
watch(() => fileStore.pendingRenamePath, (newPath) => {
  if (newPath) {
    const item = props.items.find(i => i.path === newPath)
    if (item) {
      renamingItem.value = newPath
      renameValue.value = item.name
      fileStore.pendingRenamePath = null
      nextTick(() => {
        renameInputRef.value?.focus()
        renameInputRef.value?.select()
      })
    }
  }
})

// Format file size
function formatSize(bytes: number): string {
  if (bytes === 0) return ''
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  const i = Math.floor(Math.log(bytes) / Math.log(1024))
  return (bytes / Math.pow(1024, i)).toFixed(i > 0 ? 1 : 0) + ' ' + units[i]
}

// Format date
function formatDate(timestamp: number): string {
  const d = new Date(timestamp * 1000)
  return d.toLocaleDateString() + ' ' + d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

// Get sort arrow
function sortArrow(field: SortOption['field']): string {
  if (props.sortOption.field !== field) return ''
  return props.sortOption.order === 'asc' ? ' ▲' : ' ▼'
}

// Selection
function isSelected(path: string): boolean {
  return props.selectedPaths.has(path)
}

// 被剪切的条目和资源管理器一样显示半透明，粘贴完成后自动恢复
function isCut(path: string): boolean {
  return fileStore.isCutPath(path)
}

function handleClick(item: FileItem, e: MouseEvent) {
  if (e.shiftKey) {
    // Shift：从锚点扩展选区到当前条目（锚点不变）
    const anchor = anchorPath.value ?? lastSelectedPath() ?? item.path
    fileStore.selectRange(anchor, item.path)
  } else {
    fileStore.toggleSelect(item.path, e.ctrlKey || e.metaKey)
    anchorPath.value = item.path
  }
}

/** 当前选中项中显示顺序最后的一个，作为 Shift 连选的默认锚点 */
function lastSelectedPath(): string | null {
  for (let i = props.items.length - 1; i >= 0; i--) {
    if (props.selectedPaths.has(props.items[i].path)) return props.items[i].path
  }
  return null
}

/** 点击空白区域：取消所有选中（资源管理器行为） */
function handleBackgroundClick(e: MouseEvent) {
  if ((e.target as HTMLElement).closest('.detail-row, .icon-item, .list-item, .tile-item')) return
  fileStore.clearSelection()
  anchorPath.value = null
}

function handleDblClick(item: FileItem) {
  emit('open', item)
}

function handleItemContextmenu(e: MouseEvent, item: FileItem) {
  e.preventDefault()
  e.stopPropagation()
  if (!isSelected(item.path)) {
    fileStore.toggleSelect(item.path, false)
    anchorPath.value = item.path
  }
  emit('contextmenu', e, item)
}

// Keyboard shortcuts
function handleKeydown(e: KeyboardEvent) {
  // Don't intercept keys when focus is inside an input (e.g. rename input)
  const target = e.target as HTMLElement
  if (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA') return

  // Ctrl+A: Select all
  if (e.ctrlKey && e.key === 'a') {
    e.preventDefault()
    fileStore.selectAll()
    return
  }

  // 方向键 / Home / End：移动或扩展选区，和资源管理器一致
  if (['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) {
    handleArrowNav(e)
    return
  }

  // Delete: Delete selected
  if (e.key === 'Delete') {
    e.preventDefault()
    fileStore.deleteSelected()
    return
  }
  
  // F2: Rename
  if (e.key === 'F2') {
    e.preventDefault()
    const selected = Array.from(props.selectedPaths)
    if (selected.length === 1) {
      renamingItem.value = selected[0]
      const item = props.items.find(i => i.path === selected[0])
      if (item) renameValue.value = item.name
      nextTick(() => {
        renameInputRef.value?.focus()
        renameInputRef.value?.select()
      })
    }
    return
  }
  
  // Alt+Enter: Properties
  if (e.altKey && e.key === 'Enter') {
    e.preventDefault()
    const selected = Array.from(props.selectedPaths)
    if (selected.length === 1) {
      shellApi.properties(selected[0])
    }
    return
  }
  
  // Ctrl+Shift+N: New folder
  if (e.ctrlKey && e.shiftKey && e.key === 'N') {
    e.preventDefault()
    fileStore.createFolder()
    return
  }
  
  // Backspace: Go up (parent directory)
  if (e.key === 'Backspace') {
    e.preventDefault()
    emit('up')
    return
  }
  
  // F5: Refresh
  if (e.key === 'F5') {
    e.preventDefault()
    fileStore.refresh()
    return
  }
  
  // Ctrl+C: Copy
  if (e.ctrlKey && e.key === 'c') {
    e.preventDefault()
    fileStore.copySelected()
    return
  }
  
  // Ctrl+X: Cut
  if (e.ctrlKey && e.key === 'x') {
    e.preventDefault()
    fileStore.cutSelected()
    return
  }
  
  // Ctrl+V: Paste
  if (e.ctrlKey && e.key === 'v') {
    e.preventDefault()
    fileStore.pasteToCurrentDir()
    return
  }
  
  // Enter: Submit rename or open selected
  if (e.key === 'Enter') {
    e.preventDefault()
    if (renamingItem.value) {
      submitRename()
    } else {
      // Open selected item
      const selected = Array.from(props.selectedPaths)
      if (selected.length === 1) {
        const item = props.items.find(i => i.path === selected[0])
        if (item) emit('open', item)
      }
    }
    return
  }
  
  // Escape: Cancel rename
  if (e.key === 'Escape' && renamingItem.value) {
    cancelRename()
    return
  }

  // Type-ahead search: type letters to jump to matching file
  typeAhead.handleKey(e)
}

// 图标/平铺视图是多列网格，需要算出列数才能正确响应上下方向键
function gridCols(): number {
  if (props.viewMode === 'detail' || props.viewMode === 'list') return 1
  const container = containerRef.value
  if (!container) return 1
  const els = Array.from(container.querySelectorAll<HTMLElement>('.icon-item, .tile-item'))
  if (els.length < 2) return 1
  const top = els[0].offsetTop
  for (let i = 1; i < els.length; i++) {
    if (els[i].offsetTop !== top) return i
  }
  return els.length
}

function handleArrowNav(e: KeyboardEvent) {
  e.preventDefault()
  const n = props.items.length
  if (n === 0) return

  const cols = gridCols()
  let delta = 0
  if (e.key === 'ArrowLeft') delta = -1
  else if (e.key === 'ArrowRight') delta = 1
  else if (e.key === 'ArrowUp') delta = -cols
  else if (e.key === 'ArrowDown') delta = cols

  const selected = props.items
    .map((it, i) => (props.selectedPaths.has(it.path) ? i : -1))
    .filter(i => i >= 0)

  let target: number
  if (e.key === 'Home' || e.key === 'End') {
    target = e.key === 'Home' ? 0 : n - 1
  } else if (selected.length === 0) {
    // 无选中时：向下/右从第一项开始，向上/左从最后一项开始
    target = delta < 0 ? n - 1 : 0
  } else {
    // 从选区边缘移动：向下/右从最后一项起，向上/左从第一项起
    const base = delta < 0 ? selected[0] : selected[selected.length - 1]
    target = Math.max(0, Math.min(n - 1, base + delta))
  }

  const item = props.items[target]
  if (e.shiftKey) {
    const anchor = anchorPath.value ?? lastSelectedPath() ?? item.path
    fileStore.selectRange(anchor, item.path)
  } else {
    fileStore.toggleSelect(item.path, false)
    anchorPath.value = item.path
  }
  scrollItemIntoView(target)
}

// View mode icons
const viewModes: { mode: ViewMode; icon: string; label: string }[] = [
  { mode: 'detail' as ViewMode, icon: '☰', label: 'Details' },
  { mode: 'icon' as ViewMode, icon: '▦', label: 'Icons' },
  { mode: 'list' as ViewMode, icon: '≡', label: 'List' },
  { mode: 'tile' as ViewMode, icon: '⊞', label: 'Tiles' },
]

function setViewMode(mode: ViewMode) {
  fileStore.viewMode = mode
}

// Icon helpers - use real icons from backend, fallback to emoji
function iconSrc(item: FileItem): string | null {
  return item.icon ? `data:image/png;base64,${item.icon}` : null
}

function fallbackEmoji(item: FileItem): string {
  return item.isDir ? '📁' : '📄'
}

function scrollItemIntoView(idx: number) {
  const container = containerRef.value
  if (!container || idx < 0) return
  const rows = container.querySelectorAll('.detail-row, .icon-item, .list-item, .tile-item')
  rows[idx]?.scrollIntoView({ block: 'nearest' })
}

/** Give keyboard focus back to the list and bring `path` into view. */
async function focusItem(path: string) {
  await nextTick()
  containerRef.value?.focus()
  scrollItemIntoView(props.items.findIndex(i => i.path === path))
}

function cancelRename() {
  const path = renamingItem.value
  renamingItem.value = null
  renameValue.value = ''
  if (path) focusItem(path)
}

async function submitRename() {
  const path = renamingItem.value
  const newName = renameValue.value.trim()
  renamingItem.value = null
  renameValue.value = ''
  if (!path) return
  const item = props.items.find(i => i.path === path)
  // Empty or unchanged name: no rename needed, only restore focus
  if (!newName || (item && item.name === newName)) {
    focusItem(path)
    return
  }
  try {
    const result = await fileStore.renameItem(path, newName)
    // Store keeps the renamed item selected — follow it with focus
    await focusItem(result.new_path)
  } catch (e) {
    console.error('Rename error:', e)
    await focusItem(path)
  }
}
</script>

<template>
  <div
    ref="containerRef"
    class="file-list-container"
    tabindex="0"
    @keydown="handleKeydown"
  >
    <!-- Toolbar -->
    <div class="toolbar">
      <div class="view-modes">
        <button
          v-for="vm in viewModes"
          :key="vm.mode"
          class="view-btn"
          :class="{ active: viewMode === vm.mode }"
          :title="vm.label"
          @click="setViewMode(vm.mode)"
        >{{ vm.icon }}</button>
      </div>
      <label class="folders-toggle">
        <input
          type="checkbox"
          :checked="foldersFirst"
          @change="emit('toggle-folders-first', ($event.target as HTMLInputElement).checked)"
        />
        <span>Folders first</span>
      </label>
      <span class="item-count">{{ items.length }} items</span>
    </div>

    <!-- Loading -->
    <div v-if="loading" class="loading">Loading...</div>

    <!-- Detail View -->
    <div v-else-if="viewMode === 'detail'" class="detail-view" @click.self="handleBackgroundClick">
      <div class="detail-header">
        <div class="col-name" @click="emit('sort', 'name')">Name{{ sortArrow('name') }}</div>
        <div class="col-date" @click="emit('sort', 'modified')">Date modified{{ sortArrow('modified') }}</div>
        <div class="col-type" @click="emit('sort', 'type')">Type{{ sortArrow('type') }}</div>
        <div class="col-size" @click="emit('sort', 'size')">Size{{ sortArrow('size') }}</div>
      </div>
      <div
        v-for="item in items"
        :key="item.path"
        class="detail-row"
        :class="{ selected: isSelected(item.path), cut: isCut(item.path) }"
        @click="handleClick(item, $event)"
        @dblclick="handleDblClick(item)"
        @contextmenu="handleItemContextmenu($event, item)"
      >
        <div class="col-name">
          <img v-if="iconSrc(item)" class="file-icon-img" :src="iconSrc(item)!" :alt="item.name" />
          <span v-else class="file-icon">{{ fallbackEmoji(item) }}</span>
          <span v-if="renamingItem === item.path" class="rename-input-wrapper">
            <input
              :ref="setRenameInputRef"
              class="rename-input"
              v-model="renameValue"
              @keydown.enter.stop="submitRename"
              @keydown.escape.stop="cancelRename"
              @click.stop
              @dblclick.stop
            />
          </span>
          <span v-else>{{ item.name }}</span>
        </div>
        <div class="col-date">{{ formatDate(item.modified) }}</div>
        <div class="col-type">{{ item.type }}</div>
        <div class="col-size">{{ item.isDir ? '' : formatSize(item.size) }}</div>
      </div>
    </div>

    <!-- Icon View -->
    <div v-else-if="viewMode === 'icon'" class="icon-view" @click.self="handleBackgroundClick">
      <div
        v-for="item in items"
        :key="item.path"
        class="icon-item"
        :class="{ selected: isSelected(item.path), cut: isCut(item.path) }"
        @click="handleClick(item, $event)"
        @dblclick="handleDblClick(item)"
        @contextmenu="handleItemContextmenu($event, item)"
      >
        <div class="icon-wrapper">
          <img v-if="iconSrc(item)" class="icon-img-large" :src="iconSrc(item)!" :alt="item.name" />
          <div v-else class="icon-large">{{ fallbackEmoji(item) }}</div>
        </div>
        <span class="icon-label">{{ item.name }}</span>
      </div>
    </div>

    <!-- List View -->
    <div v-else-if="viewMode === 'list'" class="list-view" @click.self="handleBackgroundClick">
      <div
        v-for="item in items"
        :key="item.path"
        class="list-item"
        :class="{ selected: isSelected(item.path), cut: isCut(item.path) }"
        @click="handleClick(item, $event)"
        @dblclick="handleDblClick(item)"
        @contextmenu="handleItemContextmenu($event, item)"
      >
        <img v-if="iconSrc(item)" class="file-icon-img" :src="iconSrc(item)!" :alt="item.name" />
        <span v-else class="file-icon">{{ fallbackEmoji(item) }}</span>
        <span>{{ item.name }}</span>
      </div>
    </div>

    <!-- Tile View -->
    <div v-else-if="viewMode === 'tile'" class="tile-view" @click.self="handleBackgroundClick">
      <div
        v-for="item in items"
        :key="item.path"
        class="tile-item"
        :class="{ selected: isSelected(item.path), cut: isCut(item.path) }"
        @click="handleClick(item, $event)"
        @dblclick="handleDblClick(item)"
        @contextmenu="handleItemContextmenu($event, item)"
      >
        <div class="tile-icon-wrapper">
          <img v-if="iconSrc(item)" class="tile-icon-img" :src="iconSrc(item)!" :alt="item.name" />
          <div v-else class="tile-icon">{{ fallbackEmoji(item) }}</div>
        </div>
        <div class="tile-info">
          <div class="tile-name">{{ item.name }}</div>
          <div class="tile-meta">{{ item.isDir ? '' : formatSize(item.size) }}</div>
        </div>
      </div>
    </div>

    <!-- Empty state -->
    <div v-if="!loading && items.length === 0" class="empty-state" @click.self="handleBackgroundClick">
      This folder is empty
    </div>
  </div>
</template>

<style scoped>
.file-list-container {
  height: 100%;
  display: flex;
  flex-direction: column;
  outline: none;
  user-select: none;
}

.toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 4px 12px;
  background: #2d2d2d;
  border-bottom: 1px solid #3e3e3e;
  font-size: 12px;
  color: #888;
}

.view-modes {
  display: flex;
  gap: 2px;
}

.view-btn {
  background: none;
  border: 1px solid #3e3e3e;
  color: #888;
  cursor: pointer;
  padding: 2px 6px;
  font-size: 14px;
  border-radius: 2px;
}
.view-btn:hover { background: #3e3e3e; color: #ccc; }
.view-btn.active { background: #0078d4; color: #fff; border-color: #0078d4; }

.folders-toggle {
  display: flex;
  align-items: center;
  gap: 4px;
  cursor: pointer;
  color: #888;
  font-size: 12px;
}
.folders-toggle input { cursor: pointer; }

.item-count { margin-left: auto; }

.loading {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #888;
}

/* Detail View */
.detail-view {
  flex: 1;
  overflow-y: auto;
}

.detail-header {
  display: flex;
  position: sticky;
  top: 0;
  background: #2d2d2d;
  border-bottom: 1px solid #3e3e3e;
  font-size: 12px;
  color: #888;
  font-weight: 600;
  z-index: 1;
}

.detail-header > div {
  cursor: pointer;
  padding: 6px 8px;
}
.detail-header > div:hover { color: #ccc; }

.detail-row {
  display: flex;
  align-items: center;
  padding: 3px 8px;
  font-size: 13px;
  cursor: default;
  border-bottom: 1px solid transparent;
}
.detail-row:hover { background: #2a2d2e; }
.detail-row.selected { background: #094771; color: #fff; }

/* 剪切待粘贴：半透明幽灵态 */
.detail-row.cut,
.icon-item.cut,
.list-item.cut,
.tile-item.cut { opacity: 0.45; }

.col-name { flex: 3; display: flex; align-items: center; gap: 6px; min-width: 0; overflow: hidden; }
.col-date { flex: 2; color: #999; font-size: 12px; }
.col-type { flex: 1.5; color: #999; font-size: 12px; }
.col-size { flex: 1; color: #999; font-size: 12px; text-align: right; }

.file-icon { font-size: 16px; flex-shrink: 0; }
.file-icon-img {
  width: 16px;
  height: 16px;
  flex-shrink: 0;
  object-fit: contain;
}

.rename-input {
  background: #1e1e1e;
  border: 1px solid #0078d4;
  color: #ccc;
  padding: 1px 4px;
  font-size: 13px;
  outline: none;
  width: 200px;
}

/* Icon View */
.icon-view {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 12px;
  align-content: flex-start;
}

.icon-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  width: 90px;
  padding: 8px 4px;
  border-radius: 4px;
  cursor: default;
  text-align: center;
}
.icon-item:hover { background: #2a2d2e; }
.icon-item.selected { background: #094771; }

.icon-large { font-size: 48px; margin-bottom: 4px; }
.icon-wrapper {
  width: 48px;
  height: 48px;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 4px;
}
.icon-img-large {
  width: 48px;
  height: 48px;
  object-fit: contain;
}
.icon-label {
  font-size: 12px;
  color: #ccc;
  word-break: break-word;
  line-height: 1.3;
  max-height: 2.6em;
  overflow: hidden;
}

/* List View */
.list-view {
  flex: 1;
  overflow-y: auto;
  padding: 4px 0;
}

.list-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 2px 12px;
  font-size: 13px;
  cursor: default;
}
.list-item:hover { background: #2a2d2e; }
.list-item.selected { background: #094771; color: #fff; }

/* Tile View */
.tile-view {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  padding: 12px;
  align-content: flex-start;
}

.tile-item {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 260px;
  padding: 8px;
  border-radius: 4px;
  cursor: default;
}
.tile-item:hover { background: #2a2d2e; }
.tile-item.selected { background: #094771; }

.tile-icon { font-size: 32px; flex-shrink: 0; }
.tile-icon-wrapper {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.tile-icon-img {
  width: 32px;
  height: 32px;
  object-fit: contain;
}
.tile-info { min-width: 0; }
.tile-name { font-size: 13px; color: #ccc; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tile-meta { font-size: 11px; color: #888; }

.empty-state {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #666;
  font-size: 14px;
}
</style>
