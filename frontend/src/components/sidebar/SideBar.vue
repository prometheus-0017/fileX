<script setup lang="ts">
import type { DriveInfo } from '../../types'

defineProps<{
  drives: DriveInfo[]
  collapsed?: boolean
}>()

const emit = defineEmits<{
  navigate: [path: string]
  'toggle-collapse': []
}>()

const quickAccess = [
  { name: 'Desktop', path: 'C:\\Users\\user\\Desktop', icon: '🖥' },
  { name: 'Downloads', path: 'C:\\Users\\user\\Downloads', icon: '📥' },
  { name: 'Documents', path: 'C:\\Users\\user\\Documents', icon: '📄' },
  { name: 'Pictures', path: 'C:\\Users\\user\\Pictures', icon: '🖼' },
  { name: 'Music', path: 'C:\\Users\\user\\Music', icon: '🎵' },
  { name: 'Videos', path: 'C:\\Users\\user\\Videos', icon: '🎬' },
]

function formatSize(bytes: number): string {
  if (bytes === 0) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  const i = Math.floor(Math.log(bytes) / Math.log(1024))
  return (bytes / Math.pow(1024, i)).toFixed(1) + ' ' + units[i]
}
</script>

<template>
  <div class="sidebar" :class="{ collapsed }">
    <div class="sidebar-toggle" @click="emit('toggle-collapse')" :title="collapsed ? '展开侧栏' : '收起侧栏'">
      <span class="toggle-icon">{{ collapsed ? '▶' : '◀' }}</span>
    </div>

    <div class="sidebar-section">
      <div class="section-title" v-if="!collapsed">Quick Access</div>
      <div
        v-for="item in quickAccess"
        :key="item.path"
        class="sidebar-item"
        @click="emit('navigate', item.path)"
        :title="collapsed ? item.name : ''"
      >
        <span class="item-icon">{{ item.icon }}</span>
        <span class="item-name" v-if="!collapsed">{{ item.name }}</span>
      </div>
    </div>

    <div class="sidebar-section">
      <div class="section-title" v-if="!collapsed">This PC</div>
      <div
        v-for="drive in drives"
        :key="drive.letter"
        class="sidebar-item drive-item"
        @click="emit('navigate', drive.mountpoint)"
        :title="collapsed ? (drive.label || drive.letter) : ''"
      >
        <span class="item-icon">💾</span>
        <div class="drive-info" v-if="!collapsed">
          <span class="item-name">{{ drive.label || drive.letter }}</span>
          <div class="drive-bar">
            <div
              class="drive-bar-fill"
              :style="{ width: drive.percent + '%' }"
            ></div>
          </div>
          <span class="drive-space">{{ formatSize(drive.free) }} free of {{ formatSize(drive.total) }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.sidebar {
  width: 220px;
  background: #252526;
  border-right: 1px solid #3e3e3e;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 8px 0;
  flex-shrink: 0;
  position: relative;
  transition: width 0.2s ease;
}
.sidebar.collapsed {
  width: 48px;
}

.sidebar-toggle {
  position: absolute;
  top: 6px;
  right: 0;
  width: 20px;
  height: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: #888;
  font-size: 10px;
  border-radius: 3px;
  z-index: 5;
  transition: background 0.15s, color 0.15s;
}
.sidebar-toggle:hover {
  background: #3e3e3e;
  color: #ccc;
}

.sidebar-section {
  margin-bottom: 12px;
}

.section-title {
  padding: 4px 16px;
  font-size: 11px;
  font-weight: 600;
  color: #888;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.sidebar-item {
  display: flex;
  align-items: center;
  padding: 6px 16px;
  cursor: pointer;
  gap: 8px;
  transition: background 0.1s;
}
.sidebar.collapsed .sidebar-item {
  padding: 6px 0;
  justify-content: center;
}
.sidebar-item:hover {
  background: #2a2d2e;
}
.sidebar-item:active {
  background: #37373d;
}

.item-icon {
  font-size: 16px;
  width: 20px;
  text-align: center;
  flex-shrink: 0;
}

.item-name {
  font-size: 13px;
  color: #ccc;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.drive-item {
  align-items: flex-start;
}

.drive-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  flex: 1;
}

.drive-bar {
  height: 4px;
  background: #3e3e3e;
  border-radius: 2px;
  overflow: hidden;
  margin-top: 2px;
}

.drive-bar-fill {
  height: 100%;
  background: #0078d4;
  border-radius: 2px;
  transition: width 0.3s;
}

.drive-space {
  font-size: 11px;
  color: #888;
}
</style>
