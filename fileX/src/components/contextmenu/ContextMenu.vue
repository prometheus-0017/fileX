<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { useFileStore } from '../../stores'
import { shellApi } from '../../api'
import type { FileItem, ViewMode } from '../../types'

const props = defineProps<{
  x: number
  y: number
  target: FileItem | null
  isBackground: boolean
}>()

const emit = defineEmits<{
  close: []
  action: [action: string, target: FileItem | null]
}>()

const fileStore = useFileStore()
const menuRef = ref<HTMLElement>()

// Adjust position to stay within viewport
const menuStyle = computed(() => {
  let left = props.x
  let top = props.y
  
  // Will be adjusted after mount if needed
  return {
    position: 'fixed' as const,
    left: `${left}px`,
    top: `${top}px`,
    zIndex: 10000,
  }
})

// Menu items based on context
const menuItems = computed(() => {
  if (props.isBackground) {
    return [
      { label: 'View', submenu: true, items: [
        { label: 'Details', action: 'view-detail' },
        { label: 'Icons', action: 'view-icon' },
        { label: 'List', action: 'view-list' },
        { label: 'Tiles', action: 'view-tile' },
      ]},
      { label: 'Sort by', submenu: true, items: [
        { label: 'Name', action: 'sort-name' },
        { label: 'Date modified', action: 'sort-modified' },
        { label: 'Type', action: 'sort-type' },
        { label: 'Size', action: 'sort-size' },
      ]},
      { type: 'separator' as const },
      { label: 'Paste', shortcut: 'Ctrl+V', action: 'paste', disabled: fileStore.clipboard.paths.length === 0 },
      { type: 'separator' as const },
      { label: 'New folder', shortcut: 'Ctrl+Shift+N', action: 'new-folder' },
      { label: 'New file', action: 'new-file' },
      { type: 'separator' as const },
      { label: 'Refresh', shortcut: 'F5', action: 'refresh' },
    ]
  }
  
  // File context menu
  const items: any[] = [
    { label: 'Open', action: 'open', bold: true },
    { type: 'separator' as const },
    { label: 'Cut', shortcut: 'Ctrl+X', action: 'cut' },
    { label: 'Copy', shortcut: 'Ctrl+C', action: 'copy' },
    { label: 'Paste', shortcut: 'Ctrl+V', action: 'paste', disabled: fileStore.clipboard.paths.length === 0 },
    { type: 'separator' as const },
    { label: 'Rename', shortcut: 'F2', action: 'rename' },
    { label: 'Delete', shortcut: 'Del', action: 'delete' },
    { type: 'separator' as const },
    { label: 'Properties', shortcut: 'Alt+Enter', action: 'properties' },
  ]
  
  return items
})

const activeSubmenu = ref<string | null>(null)

function handleAction(action: string) {
  switch (action) {
    case 'open':
      if (props.target) {
        if (props.target.isDir) {
          emit('action', 'navigate', props.target)
        } else {
          shellApi.open(props.target.path)
        }
      }
      break
    case 'cut':
      fileStore.cutSelected()
      break
    case 'copy':
      fileStore.copySelected()
      break
    case 'paste':
      fileStore.pasteToCurrentDir()
      break
    case 'rename':
      // Handled by FileList F2
      emit('action', 'rename', props.target)
      break
    case 'delete':
      fileStore.deleteSelected()
      break
    case 'properties':
      if (props.target) shellApi.properties(props.target.path)
      break
    case 'new-folder':
      fileStore.createFolder()
      break
    case 'new-file':
      fileStore.createFile()
      break
    case 'refresh':
      fileStore.refresh()
      break
    case 'view-detail':
      fileStore.viewMode = 'detail' as ViewMode
      break
    case 'view-icon':
      fileStore.viewMode = 'icon' as ViewMode
      break
    case 'view-list':
      fileStore.viewMode = 'list' as ViewMode
      break
    case 'view-tile':
      fileStore.viewMode = 'tile' as ViewMode
      break
    case 'sort-name':
      fileStore.setSort('name')
      break
    case 'sort-modified':
      fileStore.setSort('modified')
      break
    case 'sort-type':
      fileStore.setSort('type')
      break
    case 'sort-size':
      fileStore.setSort('size')
      break
    default:
      emit('action', action, props.target)
  }
  emit('close')
}

function toggleSubmenu(label: string) {
  activeSubmenu.value = activeSubmenu.value === label ? null : label
}
</script>

<template>
  <div
    ref="menuRef"
    class="context-menu"
    :style="menuStyle"
    @click.stop
    @contextmenu.stop.prevent
  >
    <template v-for="(item, idx) in menuItems" :key="idx">
      <div v-if="item.type === 'separator'" class="menu-separator"></div>
      <div
        v-else-if="item.submenu"
        class="menu-item has-submenu"
        @click.stop="toggleSubmenu(item.label)"
        @mouseenter="activeSubmenu = item.label"
      >
        <span class="menu-label">{{ item.label }}</span>
        <span class="menu-arrow">▶</span>
        <div v-if="activeSubmenu === item.label" class="submenu">
          <div
            v-for="(sub, sidx) in item.items"
            :key="sidx"
            class="menu-item"
            @click.stop="handleAction(sub.action)"
          >
            <span class="menu-label">{{ sub.label }}</span>
          </div>
        </div>
      </div>
      <div
        v-else
        class="menu-item"
        :class="{ disabled: item.disabled, bold: item.bold }"
        @click.stop="!item.disabled && handleAction(item.action)"
      >
        <span class="menu-label">{{ item.label }}</span>
        <span v-if="item.shortcut" class="menu-shortcut">{{ item.shortcut }}</span>
      </div>
    </template>
  </div>
</template>

<style scoped>
.context-menu {
  background: #2d2d2d;
  border: 1px solid #454545;
  border-radius: 6px;
  padding: 4px 0;
  min-width: 200px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.4);
  font-size: 13px;
}

.menu-item {
  display: flex;
  align-items: center;
  padding: 6px 16px;
  cursor: pointer;
  position: relative;
  color: #ccc;
}
.menu-item:hover {
  background: #094771;
}
.menu-item.disabled {
  color: #666;
  cursor: default;
}
.menu-item.disabled:hover {
  background: none;
}
.menu-item.bold .menu-label {
  font-weight: 600;
}

.menu-label {
  flex: 1;
}

.menu-shortcut {
  color: #888;
  font-size: 12px;
  margin-left: 24px;
}

.menu-arrow {
  color: #888;
  font-size: 10px;
  margin-left: 8px;
}

.menu-separator {
  height: 1px;
  background: #454545;
  margin: 4px 8px;
}

.has-submenu {
  position: relative;
}

.submenu {
  position: absolute;
  left: 100%;
  top: 0;
  background: #2d2d2d;
  border: 1px solid #454545;
  border-radius: 6px;
  padding: 4px 0;
  min-width: 160px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.4);
}
</style>
