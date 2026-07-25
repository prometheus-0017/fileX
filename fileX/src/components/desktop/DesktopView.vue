<script setup lang="ts">
import { ref, onMounted, computed, watch } from 'vue'
import { useDesktopStore } from '../../stores'
import { systemApi } from '../../api'
import type { DesktopItem } from '../../types'

const emit = defineEmits<{
  navigate: [path: string]
  contextmenu: [event: MouseEvent, target: any]
}>()

const desktopStore = useDesktopStore()
const containerRef = ref<HTMLElement>()
const draggingItem = ref<string | null>(null)
const didDrag = ref(false)
const dragOffset = ref({ x: 0, y: 0 })
const selectedItemId = ref<string | null>(null)
const iconMap = ref<Record<string, string>>({})
const showCloneDialog = ref(false)
const cloneName = ref('')
const isCloning = ref(false)

// Cell size in px — icon block is 80×90 px
const CELL_W = 80
const CELL_H = 90

// Items come directly from the backend (real folder contents)
const items = computed(() => {
  if (desktopStore.currentLayout) {
    return desktopStore.currentLayout.items
  }
  return []
})

const currentDesktopName = computed(() => {
  if (desktopStore.currentLayout) {
    return desktopStore.currentLayout.name
  }
  return '未设置桌面'
})

onMounted(async () => {
  await desktopStore.loadDesktops()
  await desktopStore.loadCurrentDesktop()
  await loadDesktopIcons()
})

watch(() => desktopStore.currentFolder, async () => {
  await loadDesktopIcons()
})

async function loadDesktopIcons() {
  const allItems = items.value
  if (allItems.length === 0) return
  try {
    const paths = allItems
      .filter(i => i.path)
      .map(i => ({ path: i.path, type: i.is_dir ? 'folder' : 'file' }))
    if (paths.length === 0) return
    const result = await systemApi.getIconsBatch(paths, 'medium')
    const newIcons: Record<string, string> = {}
    for (const [k, v] of Object.entries(result.icons)) {
      if (v != null) newIcons[k] = v as string
    }
    iconMap.value = { ...iconMap.value, ...newIcons }
  } catch (e) {
    console.error('Load desktop icons error:', e)
  }
}

function getItemIconSrc(item: DesktopItem): string | null {
  const icon = iconMap.value[item.path]
  return icon ? `data:image/png;base64,${icon}` : null
}

function handleDblClick(item: DesktopItem) {
  if (didDrag.value) return // ignore dblclick after drag
  emit('navigate', item.path)
}

function handleItemContextmenu(e: MouseEvent, item: DesktopItem) {
  e.preventDefault()
  e.stopPropagation()
  selectedItemId.value = item.id
  emit('contextmenu', e, item)
}

function handleItemClick(e: MouseEvent, item: DesktopItem) {
  if (didDrag.value) {
    // Suppress click that fires after a drag
    e.stopPropagation()
    return
  }
  selectedItemId.value = item.id
}

/**
 * Build a Set of occupied grid cells from all items except the dragged one.
 */
function getOccupiedCells(excludeId: string): Set<string> {
  const occupied = new Set<string>()
  for (const it of items.value) {
    if (it.id !== excludeId) {
      occupied.add(`${it.grid_x},${it.grid_y}`)
    }
  }
  return occupied
}

/**
 * Find the nearest empty cell to (gx, gy) using spiral search.
 */
function findNearestEmpty(gx: number, gy: number, occupied: Set<string>): [number, number] {
  const cols = desktopStore.gridConfig.cols
  const rows = desktopStore.gridConfig.rows
  if (!occupied.has(`${gx},${gy}`) && gx >= 0 && gx < cols && gy >= 0 && gy < rows) {
    return [gx, gy]
  }
  // Spiral outward
  for (let radius = 1; radius < Math.max(cols, rows); radius++) {
    for (let dy = -radius; dy <= radius; dy++) {
      for (let dx = -radius; dx <= radius; dx++) {
        if (Math.abs(dx) !== radius && Math.abs(dy) !== radius) continue // only perimeter
        const nx = gx + dx
        const ny = gy + dy
        if (nx >= 0 && nx < cols && ny >= 0 && ny < rows && !occupied.has(`${nx},${ny}`)) {
          return [nx, ny]
        }
      }
    }
  }
  return [gx, gy] // fallback
}

// ---- Drag and drop ----
function handleMouseDown(e: MouseEvent, item: DesktopItem) {
  if (e.button !== 0) return
  e.preventDefault()
  draggingItem.value = item.id
  didDrag.value = false
  const rect = (e.currentTarget as HTMLElement).getBoundingClientRect()
  dragOffset.value = {
    x: e.clientX - rect.left,
    y: e.clientY - rect.top,
  }
  document.addEventListener('mousemove', handleMouseMove)
  document.addEventListener('mouseup', handleMouseUp)
}

function handleMouseMove(e: MouseEvent) {
  if (!draggingItem.value || !containerRef.value) return
  didDrag.value = true
  const containerRect = containerRef.value.getBoundingClientRect()
  const rawX = e.clientX - containerRect.left - dragOffset.value.x
  const rawY = e.clientY - containerRect.top - dragOffset.value.y
  const maxX = containerRect.width - CELL_W
  const maxY = containerRect.height - CELL_H
  const px = Math.max(0, Math.min(maxX, rawX))
  const py = Math.max(0, Math.min(maxY, rawY))
  // Update pixel position for visual feedback (grid coords are tentative)
  const item = desktopStore.currentLayout?.items.find(i => i.id === draggingItem.value)
  if (item) {
    item.x = px
    item.y = py
  }
}

function handleMouseUp() {
  document.removeEventListener('mousemove', handleMouseMove)
  document.removeEventListener('mouseup', handleMouseUp)

  if (!draggingItem.value || !containerRef.value) {
    draggingItem.value = null
    return
  }

  const item = desktopStore.currentLayout?.items.find(i => i.id === draggingItem.value)
  if (item) {
    // Calculate target grid cell from final pixel position
    const targetGx = Math.round(item.x / CELL_W)
    const targetGy = Math.round(item.y / CELL_H)
    const cols = desktopStore.gridConfig.cols
    const rows = desktopStore.gridConfig.rows
    const gx = Math.max(0, Math.min(cols - 1, targetGx))
    const gy = Math.max(0, Math.min(rows - 1, targetGy))

    // Collision detection: if target cell is occupied, find nearest empty
    const occupied = getOccupiedCells(item.id)
    const [finalGx, finalGy] = findNearestEmpty(gx, gy, occupied)

    item.grid_x = finalGx
    item.grid_y = finalGy
    item.x = finalGx * CELL_W
    item.y = finalGy * CELL_H

    if (didDrag.value) {
      desktopStore.saveLayout()
    }
  }

  draggingItem.value = null
  // didDrag stays true until the next mousedown to suppress the pending click
}

function handleBackgroundContextmenu(e: MouseEvent) {
  if ((e.target as HTMLElement).classList.contains('desktop-container')) {
    emit('contextmenu', e, null)
  }
}

// Clone desktop
async function handleClone() {
  isCloning.value = true
  try {
    const name = cloneName.value.trim() || undefined
    const result = await desktopStore.cloneDesktop(name)
    if (result) {
      showCloneDialog.value = false
      cloneName.value = ''
      await loadDesktopIcons()
    }
  } finally {
    isCloning.value = false
  }
}

function openCloneDialog() {
  cloneName.value = ''
  showCloneDialog.value = true
}
</script>

<template>
  <div
    ref="containerRef"
    class="desktop-container"
    @contextmenu="handleBackgroundContextmenu"
  >
    <!-- Grid overlay (visual guide, hidden in production) -->
    <!--
    <div class="grid-overlay">
      <div v-for="r in GRID_ROWS" :key="'r'+r" class="grid-row">
        <div v-for="c in GRID_COLS" :key="'c'+c" class="grid-cell" />
      </div>
    </div>
    -->

    <div
      v-for="item in items"
      :key="item.id"
      class="desktop-item"
      :class="{ selected: selectedItemId === item.id, dragging: draggingItem === item.id }"
      :style="{ left: item.x + 'px', top: item.y + 'px' }"
      @click="handleItemClick($event, item)"
      @dblclick="handleDblClick(item)"
      @contextmenu="handleItemContextmenu($event, item)"
      @mousedown="handleMouseDown($event, item)"
    >
      <div class="desktop-icon-wrapper">
        <img v-if="getItemIconSrc(item)" class="desktop-icon-img" :src="getItemIconSrc(item)!" :alt="item.name" />
        <div v-else class="desktop-icon">{{ item.icon || '📁' }}</div>
      </div>
      <div class="desktop-label">{{ item.name }}</div>
    </div>

    <!-- Bottom bar: desktop name + clone button -->
    <div class="desktop-bottombar">
      <div class="desktop-info">
        <div class="desktop-name">{{ currentDesktopName }}</div>
        <div class="desktop-folder" v-if="desktopStore.currentFolder">
          {{ desktopStore.currentFolder }}
        </div>
      </div>
      <button class="clone-btn" @click="openCloneDialog" title="克隆当前桌面">
        ⧉ 克隆桌面
      </button>
    </div>

    <!-- Clone dialog -->
    <div v-if="showCloneDialog" class="clone-dialog-overlay" @click.self="showCloneDialog = false">
      <div class="clone-dialog">
        <h3>克隆桌面</h3>
        <p class="clone-desc">
          将当前桌面文件夹复制为新文件夹，所有内容创建为符号链接，同时复制布局数据。
        </p>
        <label>新桌面名称（可选）</label>
        <input
          v-model="cloneName"
          type="text"
          placeholder="留空则自动生成"
          class="clone-input"
          @keyup.enter="handleClone"
        />
        <div class="clone-actions">
          <button class="clone-cancel" @click="showCloneDialog = false">取消</button>
          <button class="clone-confirm" :disabled="isCloning" @click="handleClone">
            {{ isCloning ? '克隆中…' : '确认克隆' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.desktop-container {
  width: 100%;
  height: 100%;
  position: relative;
  background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
  overflow: hidden;
  user-select: none;
}

.desktop-item {
  position: absolute;
  display: flex;
  flex-direction: column;
  align-items: center;
  width: 80px;
  height: 90px;
  padding: 8px 4px;
  border-radius: 6px;
  cursor: pointer;
  text-align: center;
  transition: background 0.1s, transform 0.08s;
  box-sizing: border-box;
}
.desktop-item:hover {
  background: rgba(255, 255, 255, 0.12);
}
.desktop-item.selected {
  background: rgba(0, 120, 212, 0.32);
  outline: 1.5px solid rgba(0, 120, 212, 0.7);
}
.desktop-item.dragging {
  opacity: 0.65;
  transform: scale(1.05);
  z-index: 10;
}

.desktop-icon {
  font-size: 48px;
  filter: drop-shadow(0 2px 4px rgba(0, 0, 0, 0.3));
}
.desktop-icon-wrapper {
  width: 48px;
  height: 48px;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 4px;
  filter: drop-shadow(0 2px 4px rgba(0, 0, 0, 0.3));
  flex-shrink: 0;
}
.desktop-icon-img {
  width: 48px;
  height: 48px;
  object-fit: contain;
}

.desktop-label {
  font-size: 12px;
  color: #fff;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.8);
  word-break: break-word;
  line-height: 1.3;
  max-height: 2.6em;
  overflow: hidden;
  flex-shrink: 0;
}

/* Bottom bar */
.desktop-bottombar {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  height: 56px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 20px;
  background: rgba(0, 0, 0, 0.28);
  backdrop-filter: blur(8px);
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  pointer-events: auto;
  z-index: 20;
}

.desktop-info {
  pointer-events: none;
}
.desktop-name {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.75);
  font-weight: 500;
}
.desktop-folder {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.35);
  margin-top: 2px;
  max-width: 260px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.clone-btn {
  background: rgba(255, 255, 255, 0.1);
  border: 1px solid rgba(255, 255, 255, 0.2);
  color: rgba(255, 255, 255, 0.8);
  font-size: 13px;
  padding: 6px 14px;
  border-radius: 6px;
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s;
  white-space: nowrap;
}
.clone-btn:hover {
  background: rgba(255, 255, 255, 0.18);
  border-color: rgba(255, 255, 255, 0.35);
  color: #fff;
}

/* Clone dialog */
.clone-dialog-overlay {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.55);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 100;
}
.clone-dialog {
  background: #1e293b;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 12px;
  padding: 28px 32px;
  width: 380px;
  box-shadow: 0 16px 48px rgba(0, 0, 0, 0.6);
}
.clone-dialog h3 {
  margin: 0 0 8px;
  font-size: 17px;
  color: #f1f5f9;
  font-weight: 600;
}
.clone-desc {
  font-size: 13px;
  color: rgba(255, 255, 255, 0.5);
  line-height: 1.6;
  margin: 0 0 18px;
}
.clone-dialog label {
  display: block;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.55);
  margin-bottom: 6px;
}
.clone-input {
  width: 100%;
  background: rgba(255, 255, 255, 0.07);
  border: 1px solid rgba(255, 255, 255, 0.15);
  border-radius: 6px;
  color: #f1f5f9;
  font-size: 14px;
  padding: 8px 12px;
  outline: none;
  box-sizing: border-box;
  transition: border-color 0.15s;
}
.clone-input:focus {
  border-color: rgba(59, 130, 246, 0.7);
}
.clone-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 22px;
}
.clone-cancel {
  background: transparent;
  border: 1px solid rgba(255, 255, 255, 0.18);
  color: rgba(255, 255, 255, 0.65);
  border-radius: 6px;
  padding: 7px 16px;
  font-size: 13px;
  cursor: pointer;
  transition: background 0.15s;
}
.clone-cancel:hover {
  background: rgba(255, 255, 255, 0.08);
}
.clone-confirm {
  background: #3b82f6;
  border: none;
  color: #fff;
  border-radius: 6px;
  padding: 7px 18px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: background 0.15s;
}
.clone-confirm:hover:not(:disabled) {
  background: #2563eb;
}
.clone-confirm:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
</style>
