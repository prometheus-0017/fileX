<script setup lang="ts">
import { ref, watch, nextTick } from 'vue'
import type { PathPart } from '../../types'
import { shellApi } from '../../api'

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
  'new-file': []
}>()

// Address bar edit mode
const isEditing = ref(false)
const inputText = ref('')
const inputRef = ref<HTMLInputElement | null>(null)

// Autocomplete
const suggestions = ref<string[]>([])
const selectedSuggestionIndex = ref(-1)
const showSuggestions = ref(false)
let autocompleteTimeout: ReturnType<typeof setTimeout> | null = null

const filterInput = ref(props.filterText)
watch(() => props.filterText, (val) => { filterInput.value = val })

// Enter address bar edit mode
function enterEditMode() {
  isEditing.value = true
  inputText.value = props.path
  suggestions.value = []
  showSuggestions.value = false
  selectedSuggestionIndex.value = -1
  nextTick(() => {
    inputRef.value?.focus()
    inputRef.value?.select()
  })
}

// Exit edit mode
function exitEditMode() {
  isEditing.value = false
  showSuggestions.value = false
  suggestions.value = []
  selectedSuggestionIndex.value = -1
}

// Handle input changes - trigger autocomplete
function onInput() {
  const query = inputText.value
  
  // Clear previous timeout
  if (autocompleteTimeout) {
    clearTimeout(autocompleteTimeout)
  }
  
  if (!query.trim()) {
    suggestions.value = []
    showSuggestions.value = false
    selectedSuggestionIndex.value = -1
    return
  }
  
  // Debounce autocomplete requests
  autocompleteTimeout = setTimeout(async () => {
    try {
      const result = await shellApi.autocomplete(query, props.path)
      suggestions.value = result.suggestions
      showSuggestions.value = suggestions.value.length > 0
      selectedSuggestionIndex.value = -1
    } catch (e) {
      console.error('Autocomplete error:', e)
      suggestions.value = []
      showSuggestions.value = false
    }
  }, 150)
}

// Handle keyboard navigation
function onKeydown(e: KeyboardEvent) {
  // Handle autocomplete navigation
  if (showSuggestions.value && suggestions.value.length > 0) {
    switch (e.key) {
      case 'ArrowDown':
        e.preventDefault()
        selectedSuggestionIndex.value = Math.min(
          selectedSuggestionIndex.value + 1,
          suggestions.value.length - 1
        )
        return
      case 'ArrowUp':
        e.preventDefault()
        selectedSuggestionIndex.value = Math.max(selectedSuggestionIndex.value - 1, -1)
        return
      case 'Tab':
        e.preventDefault()
        if (selectedSuggestionIndex.value >= 0) {
          applySuggestion(suggestions.value[selectedSuggestionIndex.value])
        } else if (suggestions.value.length > 0) {
          applySuggestion(suggestions.value[0])
        }
        return
    }
  }
  
  // Handle Enter and Escape
  if (e.key === 'Enter') {
    e.preventDefault()
    if (showSuggestions.value && selectedSuggestionIndex.value >= 0) {
      applySuggestion(suggestions.value[selectedSuggestionIndex.value])
    } else {
      submitInput()
    }
  } else if (e.key === 'Escape') {
    e.preventDefault()
    exitEditMode()
  }
}

// Submit input - check if path or command
async function submitInput() {
  const text = inputText.value.trim()
  if (!text) {
    exitEditMode()
    return
  }
  
  // Check if it's a valid directory path
  try {
    const result = await shellApi.checkPath(text)
    if (result.isDir) {
      // It's a valid directory, navigate to it
      emit('navigate', result.normalized)
      exitEditMode()
      return
    }
  } catch (e) {
    // Path check failed, treat as command
  }
  
  // Not a valid directory, execute as command
  emit('command', text)
  exitEditMode()
}

// Apply autocomplete suggestion
function applySuggestion(suggestion: string) {
  const parts = inputText.value.trim().split(/\s+/)
  if (parts.length === 0) {
    inputText.value = suggestion
  } else {
    parts[parts.length - 1] = suggestion
    inputText.value = parts.join(' ')
  }
  showSuggestions.value = false
  selectedSuggestionIndex.value = -1
  inputRef.value?.focus()
}

// Click on suggestion
function clickSuggestion(suggestion: string) {
  applySuggestion(suggestion)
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

    <!-- Address bar with unified input -->
    <div class="address-bar-wrapper">
      <!-- Normal breadcrumb view -->
      <div 
        v-if="!isEditing" 
        class="address-bar" 
        @click="enterEditMode"
        @contextmenu.prevent="copyPath"
      >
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
      
      <!-- Edit mode with autocomplete -->
      <div v-else class="input-wrapper">
        <input
          ref="inputRef"
          class="unified-input"
          v-model="inputText"
          @input="onInput"
          @keydown="onKeydown"
          @blur="exitEditMode"
          placeholder="Enter path or command..."
          spellcheck="false"
        />
        
        <!-- Autocomplete dropdown -->
        <div v-if="showSuggestions && suggestions.length > 0" class="autocomplete-dropdown">
          <div
            v-for="(suggestion, idx) in suggestions"
            :key="idx"
            class="autocomplete-item"
            :class="{ selected: idx === selectedSuggestionIndex }"
            @mousedown.prevent="clickSuggestion(suggestion)"
            @mouseenter="selectedSuggestionIndex = idx"
          >
            {{ suggestion }}
          </div>
        </div>
      </div>
    </div>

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

    <!-- New file button -->
    <button class="nav-btn add-btn" title="New file" @click="emit('new-file')">
      <svg width="16" height="16" viewBox="0 0 16 16">
        <path d="M8 2v12M2 8h12" stroke="currentColor" stroke-width="1.5" fill="none"/>
      </svg>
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

.address-bar-wrapper {
  flex: 1;
  position: relative;
  min-width: 0;
}

.address-bar {
  background: #1e1e1e;
  border: 1px solid #3e3e3e;
  border-radius: 4px;
  padding: 4px 8px;
  cursor: text;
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

.input-wrapper {
  position: relative;
  width: 100%;
}

.unified-input {
  width: 100%;
  background: #1e1e1e;
  border: 1px solid #0078d4;
  border-radius: 4px;
  padding: 4px 8px;
  color: #ccc;
  font-size: 13px;
  outline: none;
}

.autocomplete-dropdown {
  position: absolute;
  top: 100%;
  left: 0;
  right: 0;
  margin-top: 2px;
  background: #252526;
  border: 1px solid #3e3e3e;
  border-radius: 4px;
  max-height: 300px;
  overflow-y: auto;
  z-index: 1000;
  box-shadow: 0 4px 8px rgba(0, 0, 0, 0.3);
}

.autocomplete-item {
  padding: 6px 10px;
  cursor: pointer;
  font-size: 13px;
  color: #ccc;
  font-family: 'Consolas', 'Courier New', monospace;
}

.autocomplete-item:hover,
.autocomplete-item.selected {
  background: #094771;
  color: #fff;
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
</style>
