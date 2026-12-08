<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { StellarWindow, createWindowForResult } from 'stellarwindowmanager'
import { useFileStore, useNavStore, useSystemStore, useDesktopStore } from './stores'
import NavBar from './components/navbar/NavBar.vue'
import SideBar from './components/sidebar/SideBar.vue'
import FileList from './components/filelist/FileList.vue'
import DesktopView from './components/desktop/DesktopView.vue'
import ContextMenu from './components/contextmenu/ContextMenu.vue'
import EditorWindow from './components/editor/EditorWindow.vue'
import { shellApi } from './api'
import type { FileItem } from './types'

const fileStore = useFileStore()
const navStore = useNavStore()
const systemStore = useSystemStore()
const desktopStore = useDesktopStore()

const showDesktop = ref(true)
const sidebarCollapsed = ref(false)
const contextMenu = ref({ visible: false, x: 0, y: 0, target: null as any, isBackground: true })

// 文本编辑窗口：新建和“右键编辑”共用同一个，外壳来自 stellarwindowmanager
const MAX_INLINE_EDIT_BYTES = 1024 * 1024
const EDITOR_SIZE = { width: 720, height: 460 }

/** EditorWindow 保存成功后回传的路径，Promise 拿到 null 就是用户取消 */
interface EditorResult {
  path: string
}

/**
 * 弹一个编辑窗口并等它关掉：外面只递 path（新建时递落点目录），
 * 读内容、写盘、encoding 都是窗口自己的事。
 */
function openEditorWindow(options: {
  title: string
  path?: string
  directory?: string
}): Promise<EditorResult | null> {
  const { width, height } = EDITOR_SIZE
  return createWindowForResult({
    title: options.title,
    component: EditorWindow,
    args: { path: options.path, directory: options.directory },
    width,
    height,
    x: Math.max(16, Math.round((window.innerWidth - width) / 2)),
    y: Math.max(16, Math.round((window.innerHeight - height) / 2.5)),
  }) as Promise<EditorResult | null>
}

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

/** 新建：窗口自己把文件写进当前目录，这里只负责刷视图、把它送进重命名。 */
async function handleNewFile() {
  const result = await openEditorWindow({ title: 'New File', directory: fileStore.currentPath })
  if (!result) return
  showDesktop.value = false
  await fileStore.refresh()
  // 列表刷完了条目就在里面，直接接上重命名
  fileStore.pendingRenamePath = result.path
}

/**
 * 右键“编辑”：只把 path 交给窗口，读内容、写回都在窗口里做。
 * 已知超过 1MB 的先挡住，不开窗；桌面项没有 size，那部分由窗口里的读取失败兜底。
 * 二进制、读失败都只提示，不顺手调起默认程序——
 * 那相当于替用户执行一个 exe。
 */
async function handleEditFile(target: FileItem) {
  if (typeof target.size === 'number' && target.size >= MAX_INLINE_EDIT_BYTES) {
    fileStore.setNotice('文件超过 1MB，不适合内联编辑，请用“打开”')
    return
  }
  const result = await openEditorWindow({ title: `Edit - ${baseName(target.path)}`, path: target.path })
  if (!result) return
  // 刷新一下，让大小/修改时间跟上；桌面和列表两套视图都要顾到
  if (showDesktop.value) await desktopStore.refreshDesktop()
  else await fileStore.refresh()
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

    <!-- 文本编辑窗口：外壳（标题栏/拖动/缩放/层级）由 stellarwindowmanager 接管 -->
    <StellarWindow />
  </div>
</template>

<style scoped>
.app-container {
  position: relative;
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
</style>
