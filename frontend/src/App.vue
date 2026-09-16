<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useFileStore, useNavStore, useSystemStore } from './stores'
import NavBar from './components/navbar/NavBar.vue'
import SideBar from './components/sidebar/SideBar.vue'
import FileList from './components/filelist/FileList.vue'
import DesktopView from './components/desktop/DesktopView.vue'
import ContextMenu from './components/contextmenu/ContextMenu.vue'
import { shellApi } from './api'

const fileStore = useFileStore()
const navStore = useNavStore()
const systemStore = useSystemStore()

const showDesktop = ref(true)
const sidebarCollapsed = ref(false)
const contextMenu = ref({ visible: false, x: 0, y: 0, target: null as any, isBackground: true })
const showNewFileModal = ref(false)
const newFileContent = ref('')

onMounted(async () => {
  await systemStore.loadDrives()
  // Navigate to a default path
  const homePath = 'C:\\'
  fileStore.navigateTo(homePath)
  navStore.push(homePath)
})

function handleNavigate(path: string) {
  showDesktop.value = false
  fileStore.navigateTo(path)
  navStore.push(path)
}

function handleBack() {
  const path = navStore.goBack()
  if (path) fileStore.navigateTo(path)
}

function handleForward() {
  const path = navStore.goForward()
  if (path) fileStore.navigateTo(path)
}

function handleUp() {
  if (fileStore.parentPath) {
    handleNavigate(fileStore.parentPath)
  }
}

function handleShowDesktop() {
  showDesktop.value = true
}

function handleContextMenu(e: MouseEvent, target: any = null) {
  e.preventDefault()
  contextMenu.value = {
    visible: true,
    x: e.clientX,
    y: e.clientY,
    target,
    isBackground: !target,
  }
}

function handleCloseContextMenu() {
  contextMenu.value.visible = false
}

async function handleCommand(cmd: string) {
  try {
    await shellApi.exec(cmd, fileStore.currentPath)
  } catch (e) {
    console.error('Command execution error:', e)
  }
}

function handleNewFile() {
  showNewFileModal.value = true
  newFileContent.value = ''
}

async function handleSaveNewFile() {
  try {
    await fileStore.createFile('New File.txt', newFileContent.value)
    showNewFileModal.value = false
    showDesktop.value = false
  } catch (e) {
    console.error('Create file error:', e)
  }
}

function handleCancelNewFile() {
  showNewFileModal.value = false
}
</script>

<template>
  <div class="app-container" @click="handleCloseContextMenu">
    <NavBar
      :path="fileStore.currentPath"
      :path-parts="fileStore.pathParts"
      :filter-text="fileStore.filterText"
      @navigate="handleNavigate"
      @back="handleBack"
      @forward="handleForward"
      @up="handleUp"
      @desktop="handleShowDesktop"
      @filter="fileStore.setFilter"
      @command="handleCommand"
      @new-file="handleNewFile"
    />
    
    <div class="main-content">
      <SideBar
        :drives="systemStore.drives"
        :collapsed="sidebarCollapsed"
        @navigate="handleNavigate"
        @toggle-collapse="sidebarCollapsed = !sidebarCollapsed"
      />
      
      <div class="content-area" @contextmenu="handleContextMenu($event, null)">
        <DesktopView
          v-if="showDesktop"
          @navigate="handleNavigate"
          @contextmenu="handleContextMenu"
        />
        <FileList
          v-else
          :items="fileStore.items"
          :selected-paths="fileStore.selectedPaths"
          :view-mode="fileStore.viewMode"
          :sort-option="fileStore.sortOption"
          :folders-first="fileStore.foldersFirst"
          :loading="fileStore.loading"
          @select="fileStore.toggleSelect"
          @select-all="fileStore.selectAll"
          @open="(item) => item.isDir ? handleNavigate(item.path) : {}"
          @sort="fileStore.setSort"
          @toggle-folders-first="fileStore.setFoldersFirst"
          @contextmenu="handleContextMenu"
          @up="handleUp"
        />
      </div>
    </div>
    
    <ContextMenu
      v-if="contextMenu.visible"
      :x="contextMenu.x"
      :y="contextMenu.y"
      :target="contextMenu.target"
      :is-background="contextMenu.isBackground"
      @close="handleCloseContextMenu"
      @action="(action, target) => {}"
    />

    <!-- New file modal -->
    <div v-if="showNewFileModal" class="modal-overlay" @click.self="handleCancelNewFile">
      <div class="modal-content">
        <div class="modal-header">
          <span>New File</span>
          <button class="modal-close" @click="handleCancelNewFile">×</button>
        </div>
        <textarea
          class="modal-textarea"
          v-model="newFileContent"
          placeholder="Enter file content..."
          autofocus
        ></textarea>
        <div class="modal-footer">
          <button class="modal-btn cancel" @click="handleCancelNewFile">Cancel</button>
          <button class="modal-btn save" @click="handleSaveNewFile">Save</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.app-container {
  display: flex;
  flex-direction: column;
  height: 100vh;
  background: #1e1e1e;
  color: #cccccc;
  font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
  overflow: hidden;
}

.main-content {
  display: flex;
  flex: 1;
  overflow: hidden;
}

.content-area {
  flex: 1;
  overflow: auto;
  background: #252526;
}

.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 2000;
}

.modal-content {
  background: #2d2d2d;
  border: 1px solid #3e3e3e;
  border-radius: 8px;
  width: 600px;
  max-width: 90vw;
  max-height: 80vh;
  display: flex;
  flex-direction: column;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4);
}

.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  border-bottom: 1px solid #3e3e3e;
  font-size: 14px;
  font-weight: 600;
  color: #ccc;
}

.modal-close {
  background: none;
  border: none;
  color: #888;
  font-size: 20px;
  cursor: pointer;
  padding: 0;
  width: 24px;
  height: 24px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
}
.modal-close:hover {
  background: #3e3e3e;
  color: #fff;
}

.modal-textarea {
  flex: 1;
  min-height: 300px;
  background: #1e1e1e;
  border: none;
  color: #ccc;
  font-family: 'Consolas', 'Courier New', monospace;
  font-size: 13px;
  padding: 12px;
  resize: none;
  outline: none;
}

.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 12px 16px;
  border-top: 1px solid #3e3e3e;
}

.modal-btn {
  padding: 6px 16px;
  border: none;
  border-radius: 4px;
  font-size: 13px;
  cursor: pointer;
}
.modal-btn.cancel {
  background: #3e3e3e;
  color: #ccc;
}
.modal-btn.cancel:hover {
  background: #4e4e4e;
}
.modal-btn.save {
  background: #0078d4;
  color: #fff;
}
.modal-btn.save:hover {
  background: #106ebe;
}
</style>
