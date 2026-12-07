<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useFileStore, useNavStore, useSystemStore, useDesktopStore } from './stores'
import NavBar from './components/navbar/NavBar.vue'
import SideBar from './components/sidebar/SideBar.vue'
import FileList from './components/filelist/FileList.vue'
import DesktopView from './components/desktop/DesktopView.vue'
import ContextMenu from './components/contextmenu/ContextMenu.vue'
import { fileApi, shellApi } from './api'
import type { FileItem } from './types'

const fileStore = useFileStore()
const navStore = useNavStore()
const systemStore = useSystemStore()
const desktopStore = useDesktopStore()

const showDesktop = ref(true)
const sidebarCollapsed = ref(false)
const contextMenu = ref({ visible: false, x: 0, y: 0, target: null as any, isBackground: true })

// 文本框弹窗：新建和“右键编辑”共用同一个，只多一个写入目标
const MAX_INLINE_EDIT_BYTES = 1024 * 1024
const showFileModal = ref(false)
const fileModalContent = ref('')
const fileModalMode = ref<'new' | 'edit'>('new')
/** 编辑模式下的目标文件，encoding 用后端读回来的，保存时原样写回 */
const fileModalTarget = ref<{ path: string; encoding: string } | null>(null)

/** 粘贴目标：当前看的是桌面就粘到桌面文件夹，否则是当前列表目录。 */
const pasteDestination = computed(() =>
  showDesktop.value ? (desktopStore.currentFolder || '') : fileStore.currentPath
)

function handleWindowFocus() {
  // 可能刚在资源管理器里按了 Ctrl+C/Ctrl+X，回焦时同步剪贴板状态
  fileStore.refreshClipboard()
}

onMounted(async () => {
  window.addEventListener('focus', handleWindowFocus)
  fileStore.refreshClipboard()
  await systemStore.loadDrives()
  // Navigate to a path from the ?path= query param if present and valid, otherwise default
  const DEFAULT_PATH = 'C:\\'
  let homePath = DEFAULT_PATH
  const paramPath = new URLSearchParams(window.location.search).get('path')
  if (paramPath) {
    try {
      const check = await shellApi.checkPath(paramPath)
      if (check.isDir) {
        homePath = check.normalized
        showDesktop.value = false
      } else {
        console.warn(`[path] "${paramPath}" is not a valid directory, falling back to default`)
      }
    } catch (e) {
      console.warn(`[path] failed to validate "${paramPath}", falling back to default`, e)
    }
  }
  fileStore.navigateTo(homePath, '')
  navStore.push(homePath)
})

function handleNavigate(path: string) {
  showDesktop.value = false
  // Entering another folder starts unfiltered: the previous folder's search
  // text belongs to that history entry, not to the new one.
  fileStore.navigateTo(path, '')
  navStore.push(path)
}

function handleBack() {
  const entry = navStore.goBack()
  if (entry) fileStore.navigateTo(entry.path, entry.filter)
}

function handleForward() {
  const entry = navStore.goForward()
  if (entry) fileStore.navigateTo(entry.path, entry.filter)
}

function handleUp() {
  if (fileStore.parentPath) {
    handleNavigate(fileStore.parentPath)
  }
}

/** 双击/回车的打开语义与资源管理器一致：文件夹进入，文件交给系统默认程序。 */
function handleOpen(item: FileItem) {
  if (item.isDir) {
    handleNavigate(item.path)
  } else {
    fileStore.openFile(item.path)
  }
}

/** Search text is part of the history entry for the folder being shown. */
function handleFilter(text: string) {
  navStore.updateCurrentFilter(text)
  fileStore.setFilter(text)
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
  // 菜单里的 Paste 是否可用取决于系统剪贴板，异步拉一次，不拖慢弹出
  fileStore.refreshClipboard()
}

function handleCloseContextMenu() {
  contextMenu.value.visible = false
}

/** ContextMenu 上报的动作：导航进入目标文件夹，重命名只有列表视图支持。 */
function handleContextAction(action: string, target: FileItem | null) {
  if (!target) return
  if (action === 'navigate') {
    handleNavigate(target.path)
  } else if (action === 'rename' && !showDesktop.value) {
    fileStore.pendingRenamePath = target.path
  } else if (action === 'edit') {
    handleEditFile(target)
  }
}

onUnmounted(() => {
  window.removeEventListener('focus', handleWindowFocus)
})

async function handleCommand(cmd: string) {
  try {
    await shellApi.exec(cmd, fileStore.currentPath)
  } catch (e) {
    console.error('Command execution error:', e)
  }
}

function handleNewFile() {
  fileModalMode.value = 'new'
  fileModalTarget.value = null
  fileModalContent.value = ''
  showFileModal.value = true
}

/**
 * 右键“编辑”：<1MB 的文件读回文本，复用新建文件那个输入框。
 * 超限、二进制、读失败都只弹 notice，不顺手调起默认程序——
 * 那相当于替用户执行一个 exe。
 */
async function handleEditFile(target: FileItem) {
  if (typeof target.size === 'number' && target.size >= MAX_INLINE_EDIT_BYTES) {
    fileStore.setNotice('文件超过 1MB，不适合内联编辑，请用“打开”')
    return
  }
  try {
    const file = await fileApi.readFile(target.path)
    if (file.binary) {
      fileStore.setNotice(`${target.name} 是二进制文件，不能用文本编辑`)
      return
    }
    fileModalMode.value = 'edit'
    fileModalTarget.value = { path: file.path, encoding: file.encoding }
    fileModalContent.value = file.content
    showFileModal.value = true
  } catch (e) {
    fileStore.setNotice(`编辑失败：${(e as Error).message}`)
  }
}

async function handleSaveNewFile() {
  try {
    await fileStore.createFile('New File.txt', fileModalContent.value)
    showFileModal.value = false
    showDesktop.value = false
  } catch (e) {
    console.error('Create file error:', e)
  }
}

/** 保存：编辑模式写回原文件，新建模式走原来的创建流程。 */
async function handleSaveModal() {
  const target = fileModalTarget.value
  if (fileModalMode.value !== 'edit' || !target) {
    await handleSaveNewFile()
    return
  }
  try {
    await fileApi.writeFile(target.path, fileModalContent.value, target.encoding)
    showFileModal.value = false
    fileModalTarget.value = null
    // 刷新一下，让大小/修改时间跟上；桌面和列表两套视图都要顾到
    if (showDesktop.value) await desktopStore.refreshDesktop()
    else await fileStore.refresh()
  } catch (e) {
    fileStore.setNotice(`保存失败：${(e as Error).message}`)
  }
}

function handleCancelModal() {
  showFileModal.value = false
  fileModalTarget.value = null
}

/** 弹窗标题只显示文件名，完整路径太长。 */
function baseName(path?: string): string {
  if (!path) return ''
  return path.split(/[\\/]/).pop() || path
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
      @filter="handleFilter"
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
          @open="handleOpen"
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
      :destination="pasteDestination"
      @close="handleCloseContextMenu"
      @action="handleContextAction"
    />

    <!-- 粘贴进行中 / 取消、跳过、失败提示 -->
    <transition name="toast-fade">
      <div v-if="fileStore.pasting || fileStore.notice" class="toast">
        {{ fileStore.pasting ? '正在粘贴…' : fileStore.notice }}
      </div>
    </transition>

    <!-- 文本框弹窗：新建 / 编辑共用 -->
    <div v-if="showFileModal" class="modal-overlay" @click.self="handleCancelModal">
      <div class="modal-content">
        <div class="modal-header">
          <span>{{ fileModalMode === 'edit' ? `Edit - ${baseName(fileModalTarget?.path)}` : 'New File' }}</span>
          <button class="modal-close" @click="handleCancelModal">×</button>
        </div>
        <textarea
          class="modal-textarea"
          v-model="fileModalContent"
          placeholder="Enter file content..."
          autofocus
        ></textarea>
        <div class="modal-footer">
          <button class="modal-btn cancel" @click="handleCancelModal">Cancel</button>
          <button class="modal-btn save" @click="handleSaveModal">Save</button>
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

.toast {
  position: fixed;
  left: 50%;
  bottom: 28px;
  transform: translateX(-50%);
  max-width: 60vw;
  padding: 8px 16px;
  border-radius: 6px;
  background: #2d2d2d;
  border: 1px solid #454545;
  color: #ddd;
  font-size: 13px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.4);
  z-index: 9000;
}
.toast-fade-enter-active,
.toast-fade-leave-active { transition: opacity 0.15s ease; }
.toast-fade-enter-from,
.toast-fade-leave-to { opacity: 0; }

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
