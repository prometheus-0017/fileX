// FileX Stores - Pinia state management
import { defineStore } from 'pinia'
import { ref, computed, watch } from 'vue'
import type { FileItem, DriveInfo, SortOption, ViewMode, PathPart, DesktopLayout, DesktopItem, DesktopInfo } from '../types'
import { fileApi, systemApi, desktopApi } from '../api'

// ---- File Store ----
export const useFileStore = defineStore('file', () => {
  const currentPath = ref('')
  const items = ref<FileItem[]>([])
  const selectedPaths = ref<Set<string>>(new Set())
  const viewMode = ref<ViewMode>('detail' as ViewMode)
  const sortOption = ref<SortOption>({ field: 'name', order: 'asc' })
  const foldersFirst = ref(true)
  const filterText = ref('')
  const loading = ref(false)
  const clipboard = ref<{ paths: string[]; operation: 'copy' | 'cut' }>({ paths: [], operation: 'copy' })
  const pendingRenamePath = ref<string | null>(null)

  // Reload icons when view mode changes (different icon size needed)
  watch(viewMode, () => {
    if (items.value.length > 0) {
      loadIcons()
    }
  })

  const selectedItems = computed(() =>
    items.value.filter(item => selectedPaths.value.has(item.path))
  )

  const parentPath = ref<string | null>(null)
  const pathParts = ref<PathPart[]>([])

  async function navigateTo(path: string) {
    loading.value = true
    try {
      const result = await fileApi.listDirectory({
        path,
        sort_by: sortOption.value.field,
        sort_order: sortOption.value.order,
        folders_first: foldersFirst.value,
        filter: filterText.value || undefined,
      })
      currentPath.value = result.path
      parentPath.value = result.parent
      pathParts.value = result.path_parts
      items.value = result.items
      selectedPaths.value = new Set()
      // Load icons after items are set
      loadIcons()
    } catch (e) {
      console.error('Navigate error:', e)
    } finally {
      loading.value = false
    }
  }

  async function loadIcons() {
    if (items.value.length === 0) return
    const size = (viewMode.value === 'icon' || viewMode.value === 'tile') ? 'medium' : 'small'
    try {
      // Try batch API first
      const paths = items.value.map(item => ({
        path: item.path,
        type: item.isDir ? 'folder' : 'file',
      }))
      const result = await systemApi.getIconsBatch(paths, size)
      const iconMap = result.icons
      for (const item of items.value) {
        const icon = iconMap[item.path]
        if (icon) {
          item.icon = icon
        }
      }
    } catch {
      // Fallback: load icons one by one via single-icon API
      await Promise.allSettled(
        items.value.map(async (item) => {
          try {
            const iconType = item.isDir ? 'folder' : 'file'
            const res = await systemApi.getIcon(item.path, size, iconType)
            if (res.icon) {
              item.icon = res.icon
            }
          } catch {
            // skip individual failures
          }
        })
      )
    }
    // Trigger reactivity
    items.value = [...items.value]
  }

  async function refresh() {
    if (currentPath.value) {
      await navigateTo(currentPath.value)
    }
  }

  function toggleSelect(path: string, multi: boolean = false) {
    if (multi) {
      const newSet = new Set(selectedPaths.value)
      if (newSet.has(path)) {
        newSet.delete(path)
      } else {
        newSet.add(path)
      }
      selectedPaths.value = newSet
    } else {
      selectedPaths.value = new Set([path])
    }
  }

  function selectAll() {
    selectedPaths.value = new Set(items.value.map(i => i.path))
  }

  function clearSelection() {
    selectedPaths.value = new Set()
  }

  function setSort(field: SortOption['field']) {
    if (sortOption.value.field === field) {
      sortOption.value.order = sortOption.value.order === 'asc' ? 'desc' : 'asc'
    } else {
      sortOption.value.field = field
      sortOption.value.order = 'asc'
    }
    refresh()
  }

  function setFoldersFirst(val: boolean) {
    foldersFirst.value = val
    refresh()
  }

  function setFilter(text: string) {
    filterText.value = text
    refresh()
  }

  async function deleteSelected() {
    const paths = Array.from(selectedPaths.value)
    if (paths.length === 0) return
    await fileApi.delete(paths)
    refresh()
  }

  async function copySelected() {
    clipboard.value = {
      paths: Array.from(selectedPaths.value),
      operation: 'copy',
    }
  }

  async function cutSelected() {
    clipboard.value = {
      paths: Array.from(selectedPaths.value),
      operation: 'cut',
    }
  }

  async function pasteToCurrentDir() {
    if (clipboard.value.paths.length === 0) return
    if (clipboard.value.operation === 'copy') {
      await fileApi.copy(clipboard.value.paths, currentPath.value)
    } else {
      await fileApi.move(clipboard.value.paths, currentPath.value)
      clipboard.value = { paths: [], operation: 'copy' }
    }
    refresh()
  }

  async function renameItem(path: string, newName: string) {
    await fileApi.rename(path, newName)
    refresh()
  }

  async function createFolder(name?: string) {
    const result = await fileApi.mkdir(currentPath.value, name || 'New Folder')
    refresh()
    return result
  }

  async function createFile(name?: string, content?: string) {
    const result = await fileApi.mkfile(currentPath.value, name || 'New File.txt', content || '')
    refresh()
    // Set pending rename after refresh
    setTimeout(() => {
      pendingRenamePath.value = result.path
    }, 100)
    return result
  }

  return {
    currentPath, items, selectedPaths, selectedItems, viewMode,
    sortOption, foldersFirst, filterText, loading, clipboard,
    parentPath, pathParts, pendingRenamePath,
    navigateTo, refresh, loadIcons, toggleSelect, selectAll, clearSelection,
    setSort, setFoldersFirst, setFilter,
    deleteSelected, copySelected, cutSelected, pasteToCurrentDir,
    renameItem, createFolder, createFile,
  }
})

// ---- Navigation Store ----
export const useNavStore = defineStore('nav', () => {
  const history = ref<string[]>([])
  const historyIndex = ref(-1)

  const canGoBack = computed(() => historyIndex.value > 0)
  const canGoForward = computed(() => historyIndex.value < history.value.length - 1)

  function push(path: string) {
    // Trim forward history
    history.value = history.value.slice(0, historyIndex.value + 1)
    history.value.push(path)
    historyIndex.value = history.value.length - 1
  }

  function goBack(): string | null {
    if (!canGoBack.value) return null
    historyIndex.value--
    return history.value[historyIndex.value]
  }

  function goForward(): string | null {
    if (!canGoForward.value) return null
    historyIndex.value++
    return history.value[historyIndex.value]
  }

  return { history, historyIndex, canGoBack, canGoForward, push, goBack, goForward }
})

// ---- System Store ----
export const useSystemStore = defineStore('system', () => {
  const drives = ref<DriveInfo[]>([])

  async function loadDrives() {
    try {
      drives.value = await systemApi.getDrives()
    } catch (e) {
      console.error('Load drives error:', e)
    }
  }

  return { drives, loadDrives }
})

// ---- Desktop Store ----
export const useDesktopStore = defineStore('desktop', () => {
  const desktops = ref<DesktopInfo[]>([])
  const currentLayout = ref<DesktopLayout | null>(null)
  const currentFolder = ref<string | null>(null)
  const gridConfig = ref<{ cols: number; rows: number }>({ cols: 25, rows: 10 })
  const zoomLevel = ref(1.0)
  const cellW = ref(80)
  const cellH = ref(90)

  // Load zoom level from localStorage on init
  try {
    const saved = localStorage.getItem('desktopZoom')
    if (saved) zoomLevel.value = parseFloat(saved) || 1.0
  } catch { /* ignore */ }

  function setZoom(level: number) {
    zoomLevel.value = Math.max(0.5, Math.min(2.0, level))
    try { localStorage.setItem('desktopZoom', String(zoomLevel.value)) } catch { /* ignore */ }
  }

  async function loadDesktops() {
    try {
      desktops.value = await desktopApi.listDesktops()
    } catch (e) {
      console.error('Load desktops error:', e)
    }
  }

  async function loadGridConfig() {
    try {
      gridConfig.value = await desktopApi.getGridConfig()
    } catch (e) {
      console.error('Load grid config error:', e)
    }
  }

  async function loadCurrentDesktop() {
    try {
      await loadGridConfig()
      const result = await desktopApi.getCurrentDesktop()
      let folder = result.folder
      if (!folder) {
        // No desktop set, default to Windows Desktop
        const defaultResult = await desktopApi.getDefaultFolder()
        folder = defaultResult.folder
        await desktopApi.setCurrentDesktop(folder)
      }
      currentFolder.value = folder
      currentLayout.value = await desktopApi.getLayout(folder, cellW.value, cellH.value)
    } catch (e) {
      console.error('Load current desktop error:', e)
    }
  }

  async function setCurrentDesktop(folder: string) {
    try {
      await desktopApi.setCurrentDesktop(folder)
      currentFolder.value = folder
      currentLayout.value = await desktopApi.getLayout(folder)
      await loadDesktops()
    } catch (e) {
      console.error('Set current desktop error:', e)
    }
  }

  async function saveLayout() {
    if (!currentLayout.value || !currentFolder.value) return
    try {
      await desktopApi.saveLayout(currentFolder.value, currentLayout.value)
    } catch (e) {
      console.error('Save layout error:', e)
    }
  }

  async function deleteDesktop(folder: string) {
    try {
      await desktopApi.deleteDesktop(folder)
      await loadDesktops()
      if (currentFolder.value === folder) {
        currentFolder.value = null
        currentLayout.value = null
      }
    } catch (e) {
      console.error('Delete desktop error:', e)
    }
  }

  async function renameDesktop(folder: string, name: string) {
    try {
      await desktopApi.renameDesktop(folder, name)
      await loadDesktops()
      if (currentLayout.value && currentFolder.value === folder) {
        currentLayout.value.name = name
      }
    } catch (e) {
      console.error('Rename desktop error:', e)
    }
  }

  async function cloneDesktop(name?: string): Promise<{ folder: string; name: string } | null> {
    if (!currentFolder.value) return null
    try {
      // Generate a target folder path: same parent as source, with suffix
      const src = currentFolder.value
      const parent = src.replace(/[\\/][^\\/]+$/, '')
      const srcName = src.split(/[\\/]/).pop() || 'Desktop'
      const targetName = `${srcName}_clone_${Date.now().toString(36)}`
      const target = `${parent}\\${targetName}`
      const result = await desktopApi.cloneDesktop(src, target, name)
      await loadDesktops()
      // Switch to the cloned desktop
      await setCurrentDesktop(result.folder)
      return { folder: result.folder, name: result.name }
    } catch (e) {
      console.error('Clone desktop error:', e)
      return null
    }
  }

  /**
   * Update item position by grid coordinates.
   * Snaps to grid cell and updates pixel position accordingly.
   */
  function updateItemPosition(id: string, gridX: number, gridY: number) {
    if (!currentLayout.value) return
    // Clamp to grid bounds
    const gx = Math.max(0, Math.min(gridConfig.value.cols - 1, gridX))
    const gy = Math.max(0, Math.min(gridConfig.value.rows - 1, gridY))
    const item = currentLayout.value.items.find(i => i.id === id)
    if (item) {
      item.grid_x = gx
      item.grid_y = gy
    }
  }

  /**
   * Update item pixel position (called during drag).
   * Also updates grid coordinates by snapping.
   */
  function updateItemPixelPosition(id: string, px: number, py: number, cellW: number, cellH: number) {
    if (!currentLayout.value) return
    const item = currentLayout.value.items.find(i => i.id === id)
    if (item) {
      item.x = px
      item.y = py
      // Snap to nearest grid cell
      item.grid_x = Math.max(0, Math.min(gridConfig.value.cols - 1, Math.round(px / cellW)))
      item.grid_y = Math.max(0, Math.min(gridConfig.value.rows - 1, Math.round(py / cellH)))
    }
  }

  function addItem(item: DesktopItem) {
    if (!currentLayout.value) return
    // Auto-assign grid position if not set
    if (item.grid_x === undefined) item.grid_x = 0
    if (item.grid_y === undefined) item.grid_y = 0
    currentLayout.value.items.push(item)
  }

  async function refreshDesktop() {
    if (!currentFolder.value) return
    await loadGridConfig()
    currentLayout.value = await desktopApi.getLayout(currentFolder.value, cellW.value, cellH.value)
  }

  async function syncDesktop() {
    if (!currentFolder.value) return
    try {
      const result = await desktopApi.syncDesktop(currentFolder.value, cellW.value, cellH.value)
      currentLayout.value = result
    } catch (e) {
      console.error('Sync desktop error:', e)
      throw e
    }
  }

  async function renameItem(path: string, newName: string) {
    await fileApi.rename(path, newName)
    // Update path in saved layout so backend can match it on future loads
    if (currentLayout.value) {
      const item = currentLayout.value.items.find(i => i.path === path)
      if (item) {
        const dir = item.path.replace(/[\\/][^\\/]*$/, '')
        const newPath = dir + '\\' + newName
        item.name = newName
        item.path = newPath
        item.id = newPath
        await saveLayout()
      }
    }
    await refreshDesktop()
  }

  async function deleteItem(path: string) {
    await fileApi.delete([path])
    await refreshDesktop()
  }

  async function createFile(name?: string, content?: string) {
    if (!currentFolder.value) return
    const result = await fileApi.mkfile(currentFolder.value, name || 'New File.txt', content || '')
    await refreshDesktop()
    return result
  }

  async function createFolder(name?: string) {
    if (!currentFolder.value) return
    const result = await fileApi.mkdir(currentFolder.value, name || 'New Folder')
    await refreshDesktop()
    return result
  }

  function removeItem(id: string) {
    if (!currentLayout.value) return
    currentLayout.value.items = currentLayout.value.items.filter(i => i.id !== id)
  }

  return {
    desktops, currentLayout, currentFolder, gridConfig, zoomLevel, cellW, cellH,
    loadDesktops, loadCurrentDesktop, setCurrentDesktop, saveLayout,
    deleteDesktop, renameDesktop, cloneDesktop, loadGridConfig,
    updateItemPosition, updateItemPixelPosition, addItem, removeItem,
    refreshDesktop, syncDesktop, renameItem, deleteItem, createFile, createFolder,
    setZoom,
  }
})
