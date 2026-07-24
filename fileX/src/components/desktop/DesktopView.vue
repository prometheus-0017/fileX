<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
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
const dragOffset = ref({ x: 0, y: 0 })
const selectedItemId = ref<string | null>(null)
const iconMap = ref<Record<string, string>>({})

// Default desktop items (shown when no layout is loaded)
const defaultItems: DesktopItem[] = [
  { id: 'this-pc', path: 'C:\\', x: 40, y: 40, icon: '💻' },
  { id: 'documents', path: 'C:\\Users\\user\\Documents', x: 40, y: 140, icon: '📄' },
  { id: 'downloads', path: 'C:\\Users\\user\\Downloads', x: 40, y: 240, icon: '📥' },
  { id: 'recycle', path: 'C:\\', x: 40, y: 340, icon: '🗑️' },
]

const items = computed(() => {
  if (desktopStore.currentLayout && desktopStore.currentLayout.items.length > 0) {
    return desktopStore.currentLayout.items
  }
  return defaultItems
})

const currentDesktopName = computed(() => {
  if (desktopStore.currentLayout) {
    return desktopStore.currentLayout.name
  }
  return '未设置桌面'
})

onMounted(async () => {
  // Load all desktops and current desktop
  await desktopStore.loadDesktops()
  await desktopStore.loadCurrentDesktop()
  // Load real icons for desktop items
  await loadDesktopIcons()
})

async function loadDesktopIcons() {
  const allItems = items.value
  if (allItems.length === 0) return
  try {
    const paths = allItems
      .filter(i => i.path)
      .map(i => ({ path: i.path, type: 'file' }))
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
  // Look up by path since the batch API returns icons keyed by path
  const icon = iconMap.value[item.path]
  return icon ? `data:image/png;base64,${icon}` : null
}

function handleDblClick(item: DesktopItem) {
  emit('navigate', item.path)
}

function handleItemContextmenu(e: MouseEvent, item: DesktopItem) {
  e.preventDefault()
  e.stopPropagation()
  selectedItemId.value = item.id
  emit('contextmenu', e, item)
}

function handleItemClick(item: DesktopItem) {
  selectedItemId.value = item.id
}

// Drag and drop
function handleMouseDown(e: MouseEvent, item: DesktopItem) {
  if (e.button !== 0) return
  
  draggingItem.value = item.id
  const rect = (e.target as HTMLElement).getBoundingClientRect()
  dragOffset.value = {
    x: e.clientX - rect.left,
    y: e.clientY - rect.top,
  }
  
  document.addEventListener('mousemove', handleMouseMove)
  document.addEventListener('mouseup', handleMouseUp)
}

function handleMouseMove(e: MouseEvent) {
  if (!draggingItem.value || !containerRef.value) return
  
  const containerRect = containerRef.value.getBoundingClientRect()
  const x = Math.max(0, e.clientX - containerRect.left - dragOffset.value.x)
  const y = Math.max(0, e.clientY - containerRect.top - dragOffset.value.y)
  
  desktopStore.updateItemPosition(draggingItem.value, x, y)
}

function handleMouseUp() {
  if (draggingItem.value) {
    // Save layout after drag
    desktopStore.saveLayout()
  }
  draggingItem.value = null
  document.removeEventListener('mousemove', handleMouseMove)
  document.removeEventListener('mouseup', handleMouseUp)
}

function handleBackgroundContextmenu(e: MouseEvent) {
  if ((e.target as HTMLElement).classList.contains('desktop-container')) {
    emit('contextmenu', e, null)
  }
}

function getLabel(item: DesktopItem): string {
  const path = item.path
  const parts = path.replace(/\\/g, '/').split('/')
  return parts[parts.length - 1] || parts[parts.length - 2] || path
}
</script>

<template>
  <div
    ref="containerRef"
    class="desktop-container"
    @contextmenu="handleBackgroundContextmenu"
  >
    <div
      v-for="item in items"
      :key="item.id"
      class="desktop-item"
      :class="{ selected: selectedItemId === item.id, dragging: draggingItem === item.id }"
      :style="{ left: item.x + 'px', top: item.y + 'px' }"
      @click="handleItemClick(item)"
      @dblclick="handleDblClick(item)"
      @contextmenu="handleItemContextmenu($event, item)"
      @mousedown="handleMouseDown($event, item)"
    >
      <div class="desktop-icon-wrapper">
        <img v-if="getItemIconSrc(item)" class="desktop-icon-img" :src="getItemIconSrc(item)!" :alt="getLabel(item)" />
        <div v-else class="desktop-icon">{{ item.icon || '📁' }}</div>
      </div>
      <div class="desktop-label">{{ getLabel(item) }}</div>
    </div>

    <div class="desktop-info">
      <div class="desktop-name">{{ currentDesktopName }}</div>
      <div class="desktop-folder" v-if="desktopStore.currentFolder">
        {{ desktopStore.currentFolder }}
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
  padding: 8px 4px;
  border-radius: 4px;
  cursor: pointer;
  text-align: center;
  transition: background 0.1s;
}
.desktop-item:hover {
  background: rgba(255, 255, 255, 0.1);
}
.desktop-item.selected {
  background: rgba(0, 120, 212, 0.3);
  outline: 1px solid rgba(0, 120, 212, 0.6);
}
.desktop-item.dragging {
  opacity: 0.7;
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
}

.desktop-info {
  position: absolute;
  bottom: 16px;
  right: 16px;
  text-align: right;
  pointer-events: none;
}

.desktop-name {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.6);
  font-weight: 500;
}

.desktop-folder {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.3);
  margin-top: 2px;
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
