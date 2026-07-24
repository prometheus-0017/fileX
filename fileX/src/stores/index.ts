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

  async function createFile(name?: string) {
    const result = await fileApi.mkfile(currentPath.value, name || 'New File.txt')
    refresh()
    return result
  }

  return {
    currentPath, items, selectedPaths, selectedItems, viewMode,
    sortOption, foldersFirst, filterText, loading, clipboard,
    parentPath, pathParts,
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

  async function loadDesktops() {
    try {
      desktops.value = await desktopApi.listDesktops()
    } catch (e) {
      console.error('Load desktops error:', e)
    }
  }

  async function loadCurrentDesktop() {
    try {
      const result = await desktopApi.getCurrentDesktop()
      currentFolder.value = result.folder
      if (result.folder) {
        currentLayout.value = await desktopApi.getLayout(result.folder)
      } else {
        currentLayout.value = null
      }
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
    await desktopApi.saveLayout(currentFolder.value, currentLayout.value)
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

  function updateItemPosition(id: string, x: number, y: number) {
    if (!currentLayout.value) return
    const item = currentLayout.value.items.find(i => i.id === id)
    if (item) {
      item.x = x
      item.y = y
    }
  }

  function addItem(item: DesktopItem) {
    if (!currentLayout.value) return
    currentLayout.value.items.push(item)
  }

  function removeItem(id: string) {
    if (!currentLayout.value) return
    currentLayout.value.items = currentLayout.value.items.filter(i => i.id !== id)
  }

  return {
    desktops, currentLayout, currentFolder,
    loadDesktops, loadCurrentDesktop, setCurrentDesktop, saveLayout,
    deleteDesktop, renameDesktop,
    updateItemPosition, addItem, removeItem,
  }
})
