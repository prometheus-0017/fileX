<script setup lang="ts">
import { ref, watch } from 'vue'
import type { PathPart } from '../../types'

const props = defineProps<{
  path: string
  pathParts: PathPart[]
  filterText: string
}>()

const emit = defineEmits<{
  navigate: [path: string]
  back: []
  forward: []
  up: []
  desktop: []
  filter: [text: string]
  command: [cmd: string]
}>()

const showPathInput = ref(false)
const pathInput = ref('')
const filterInput = ref(props.filterText)
const commandInput = ref('')
const showCommandInput = ref(false)

watch(() => props.filterText, (val) => { filterInput.value = val })

function togglePathInput() {
  showPathInput.value = !showPathInput.value
  if (showPathInput.value) {
    pathInput.value = props.path
  }
}

function submitPathInput() {
  if (pathInput.value.trim()) {
    emit('navigate', pathInput.value.trim())
    showPathInput.value = false
  }
}

function submitCommand() {
  if (commandInput.value.trim()) {
    emit('command', commandInput.value.trim())
    commandInput.value = ''
    showCommandInput.value = false
  }
}

function copyPath() {
  navigator.clipboard.writeText(props.path)
}

function onFilterInput() {
  emit('filter', filterInput.value)
}
</script>

<template>
  <div class="navbar">
    <div class="nav-buttons">
      <button class="nav-btn" title="Back (Alt+Left)" @click="emit('back')">
        <svg width="16" height="16" viewBox="0 0 16 16"><path d="M11 1L4 8l7 7" stroke="currentColor" stroke-width="1.5" fill="none"/></svg>
      </button>
      <button class="nav-btn" title="Forward (Alt+Right)" @click="emit('forward')">
        <svg width="16" height="16" viewBox="0 0 16 16"><path d="M5 1l7 7-7 7" stroke="currentColor" stroke-width="1.5" fill="none"/></svg>
      </button>
      <button class="nav-btn" title="Up (Alt+Up)" @click="emit('up')">
        <svg width="16" height="16" viewBox="0 0 16 16"><path d="M1 11l7-7 7 7" stroke="currentColor" stroke-width="1.5" fill="none"/></svg>
      </button>
      <button class="nav-btn" title="Desktop" @click="emit('desktop')">
        <svg width="16" height="16" viewBox="0 0 16 16"><rect x="1" y="2" width="14" height="10" rx="1" stroke="currentColor" stroke-width="1.2" fill="none"/><line x1="5" y1="14" x2="11" y2="14" stroke="currentColor" stroke-width="1.2"/></svg>
      </button>
    </div>

    <div class="address-bar" v-if="!showPathInput" @click="togglePathInput" @contextmenu.prevent="copyPath">
      <div class="breadcrumb">
        <span
          v-for="(part, idx) in pathParts"
          :key="part.path"
          class="breadcrumb-item"
          @click.stop="emit('navigate', part.path)"
        >
          <span v-if="idx > 0" class="separator">›</span>
          <span class="part-name">{{ part.name }}</span>
        </span>
      </div>
    </div>
    <input
      v-else
      class="path-input"
      v-model="pathInput"
      @keydown.enter="submitPathInput"
      @keydown.escape="showPathInput = false"
      @blur="showPathInput = false"
      ref="pathInputEl"
      spellcheck="false"
    />

    <div class="search-box">
      <svg class="search-icon" width="14" height="14" viewBox="0 0 16 16">
        <circle cx="6.5" cy="6.5" r="5" stroke="currentColor" stroke-width="1.3" fill="none"/>
        <line x1="10" y1="10" x2="14" y2="14" stroke="currentColor" stroke-width="1.3"/>
      </svg>
      <input
        class="search-input"
        v-model="filterInput"
        @input="onFilterInput"
        placeholder="Search current folder..."
        spellcheck="false"
      />
    </div>

    <div class="command-box" v-if="showCommandInput">
      <input
        class="command-input"
        v-model="commandInput"
        @keydown.enter="submitCommand"
        @keydown.escape="showCommandInput = false"
        placeholder="Type command..."
        spellcheck="false"
      />
    </div>
    <button
      class="cmd-btn"
      title="Run command (Ctrl+T)"
      @click="showCommandInput = !showCommandInput"
    >
      <svg width="16" height="16" viewBox="0 0 16 16"><path d="M2 3l5 5-5 5M8 13h6" stroke="currentColor" stroke-width="1.3" fill="none"/></svg>
    </button>
  </div>
</template>

<style scoped>
.navbar {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  background: #2d2d2d;
  border-bottom: 1px solid #3e3e3e;
  min-height: 38px;
}

.nav-buttons {
  display: flex;
  gap: 2px;
}

.nav-btn {
  background: none;
  border: none;
  color: #aaa;
  cursor: pointer;
  padding: 4px 6px;
  border-radius: 3px;
  display: flex;
  align-items: center;
}
.nav-btn:hover {
  background: #3e3e3e;
  color: #fff;
}

.address-bar {
  flex: 1;
  background: #1e1e1e;
  border: 1px solid #3e3e3e;
  border-radius: 4px;
  padding: 4px 8px;
  cursor: text;
  min-width: 0;
  overflow: hidden;
}
.address-bar:hover {
  border-color: #0078d4;
}

.breadcrumb {
  display: flex;
  align-items: center;
  flex-wrap: nowrap;
  overflow: hidden;
  white-space: nowrap;
}

.breadcrumb-item {
  cursor: pointer;
  padding: 1px 2px;
  border-radius: 2px;
  display: inline-flex;
  align-items: center;
}
.breadcrumb-item:hover {
  background: #3e3e3e;
}

.separator {
  color: #666;
  margin: 0 2px;
}

.part-name {
  color: #ccc;
  font-size: 13px;
}

.path-input {
  flex: 1;
  background: #1e1e1e;
  border: 1px solid #0078d4;
  border-radius: 4px;
  padding: 4px 8px;
  color: #ccc;
  font-size: 13px;
  outline: none;
}

.search-box {
  display: flex;
  align-items: center;
  background: #1e1e1e;
  border: 1px solid #3e3e3e;
  border-radius: 4px;
  padding: 2px 8px;
  width: 200px;
}
.search-box:focus-within {
  border-color: #0078d4;
}

.search-icon {
  color: #666;
  flex-shrink: 0;
}

.search-input {
  background: none;
  border: none;
  color: #ccc;
  font-size: 13px;
  outline: none;
  width: 100%;
  padding: 2px 4px;
}

.command-box {
  display: flex;
  flex: 1;
}

.command-input {
  width: 100%;
  background: #1e1e1e;
  border: 1px solid #0078d4;
  border-radius: 4px;
  padding: 4px 8px;
  color: #ccc;
  font-size: 13px;
  outline: none;
}

.cmd-btn {
  background: none;
  border: none;
  color: #aaa;
  cursor: pointer;
  padding: 4px 6px;
  border-radius: 3px;
  display: flex;
  align-items: center;
}
.cmd-btn:hover {
  background: #3e3e3e;
  color: #fff;
}
</style>
