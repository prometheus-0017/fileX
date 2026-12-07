// FileX API - Backend API wrappers
import type { DirectoryListing, DriveInfo, DesktopLayout, ClipboardState, PasteResult, FileContent } from '../types'

const API_BASE = 'http://127.0.0.1:6392/api'

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${url}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: res.statusText }))
    throw new Error(err.error || res.statusText)
  }
  return res.json()
}

// ---- File API ----
export const fileApi = {
  listDirectory(params: {
    path: string
    sort_by?: string
    sort_order?: string
    folders_first?: boolean
    filter?: string
  }): Promise<DirectoryListing> {
    const qs = new URLSearchParams()
    qs.set('path', params.path)
    if (params.sort_by) qs.set('sort_by', params.sort_by)
    if (params.sort_order) qs.set('sort_order', params.sort_order)
    if (params.folders_first !== undefined) qs.set('folders_first', String(params.folders_first))
    if (params.filter) qs.set('filter', params.filter)
    return request<DirectoryListing>(`/files?${qs}`)
  },

  getFileInfo(path: string) {
    return request(`/files/info?path=${encodeURIComponent(path)}`)
  },

  copy(sources: string[], destination: string) {
    return request('/files/copy', {
      method: 'POST',
      body: JSON.stringify({ sources, destination }),
    })
  },

  move(sources: string[], destination: string) {
    return request('/files/move', {
      method: 'POST',
      body: JSON.stringify({ sources, destination }),
    })
  },

  delete(paths: string[]) {
    return request('/files/delete', {
      method: 'POST',
      body: JSON.stringify({ paths }),
    })
  },

  rename(path: string, newName: string): Promise<{ old_path: string; new_path: string }> {
    return request<{ old_path: string; new_path: string }>('/files/rename', {
      method: 'POST',
      body: JSON.stringify({ path, newName }),
    })
  },

  mkdir(parent: string, name: string = 'New Folder') {
    return request<{ path: string; name: string }>('/files/mkdir', {
      method: 'POST',
      body: JSON.stringify({ parent, name }),
    })
  },

  mkfile(parent: string, name: string = 'New File.txt', content: string = '') {
    return request<{ path: string; name: string }>('/files/mkfile', {
      method: 'POST',
      body: JSON.stringify({ parent, name, content }),
    })
  },

  /** 读取文本内容；超过 1MB 后端返回 413，调用方据此回退到系统默认程序。 */
  readFile(path: string): Promise<FileContent> {
    return request<FileContent>(`/files/content?path=${encodeURIComponent(path)}`)
  },

  /** 保存编辑结果，覆盖原文件，encoding 用 readFile 报告的那个。 */
  writeFile(path: string, content: string, encoding: string = 'utf-8') {
    return request<{ path: string; size: number }>('/files/content', {
      method: 'PUT',
      body: JSON.stringify({ path, content, encoding }),
    })
  },
}

// ---- Clipboard API ----
// 复制/剪切状态存在系统剪贴板（CF_HDROP + Preferred DropEffect）里，
// 所以 FileX 与资源管理器双向都能粘贴。
export type PasteMode = 'native' | 'silent' | 'python'

export const clipboardApi = {
  getState(): Promise<ClipboardState> {
    return request<ClipboardState>('/files/clipboard')
  },

  copy(paths: string[]): Promise<ClipboardState> {
    return request<ClipboardState>('/files/clipboard/copy', {
      method: 'POST',
      body: JSON.stringify({ paths }),
    })
  },

  cut(paths: string[]): Promise<ClipboardState> {
    return request<ClipboardState>('/files/clipboard/cut', {
      method: 'POST',
      body: JSON.stringify({ paths }),
    })
  },

  paste(params: {
    destination: string
    mode?: PasteMode
    paths?: string[]
    operation?: 'copy' | 'move'
  }): Promise<{ result: PasteResult; clipboard: ClipboardState | null }> {
    return request<{ result: PasteResult; clipboard: ClipboardState | null }>('/files/clipboard/paste', {
      method: 'POST',
      body: JSON.stringify(params),
    })
  },

  clear(): Promise<ClipboardState> {
    return request<ClipboardState>('/files/clipboard', { method: 'DELETE' })
  },
}

// ---- System API ----
export const systemApi = {
  getDrives(): Promise<DriveInfo[]> {
    return request<DriveInfo[]>('/drives')
  },

  getIcon(path: string, size: string = 'medium', type: string = 'file'): Promise<{ icon: string }> {
    const qs = new URLSearchParams({ path, size, type })
    return request<{ icon: string }>(`/icon?${qs}`)
  },

  getIconsBatch(paths: { path: string; type: string }[], size: string = 'small'): Promise<{ icons: Record<string, string | null> }> {
    return request<{ icons: Record<string, string | null> }>('/icons/batch', {
      method: 'POST',
      body: JSON.stringify({ paths, size }),
    })
  },
}

// ---- Shell API ----
export const shellApi = {
  exec(cmd: string, cwd: string) {
    return request('/shell/exec', {
      method: 'POST',
      body: JSON.stringify({ cmd, cwd }),
    })
  },

  properties(path: string) {
    return request('/shell/properties', {
      method: 'POST',
      body: JSON.stringify({ path }),
    })
  },

  open(path: string) {
    return request('/shell/open', {
      method: 'POST',
      body: JSON.stringify({ path }),
    })
  },

  autocomplete(query: string, cwd: string): Promise<{ suggestions: string[] }> {
    return request<{ suggestions: string[] }>('/shell/autocomplete', {
      method: 'POST',
      body: JSON.stringify({ query, cwd }),
    })
  },

  checkPath(path: string): Promise<{ isDir: boolean; normalized: string }> {
    return request<{ isDir: boolean; normalized: string }>('/shell/check-path', {
      method: 'POST',
      body: JSON.stringify({ path }),
    })
  },
}

// ---- Desktop API ----
export const desktopApi = {
  listDesktops(): Promise<import('../types').DesktopInfo[]> {
    return request<import('../types').DesktopInfo[]>('/desktops')
  },

  getCurrentDesktop(): Promise<{ folder: string | null }> {
    return request<{ folder: string | null }>('/desktop/current')
  },

  setCurrentDesktop(folder: string) {
    return request('/desktop/current', {
      method: 'PUT',
      body: JSON.stringify({ folder }),
    })
  },

  getLayout(folder: string, cellW?: number, cellH?: number): Promise<import('../types').DesktopLayout> {
    const qs = new URLSearchParams()
    if (cellW) qs.set('cell_w', String(cellW))
    if (cellH) qs.set('cell_h', String(cellH))
    const query = qs.toString()
    return request<import('../types').DesktopLayout>(`/desktop/${encodeURIComponent(folder)}${query ? '?' + query : ''}`)
  },

  saveLayout(folder: string, data: import('../types').DesktopLayout) {
    return request(`/desktop/${encodeURIComponent(folder)}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    })
  },

  deleteDesktop(folder: string) {
    return request(`/desktop/${encodeURIComponent(folder)}`, {
      method: 'DELETE',
    })
  },

  renameDesktop(folder: string, name: string) {
    return request(`/desktop/${encodeURIComponent(folder)}/rename`, {
      method: 'PUT',
      body: JSON.stringify({ name }),
    })
  },

  getDefaultFolder(): Promise<{ folder: string }> {
    return request<{ folder: string }>('/desktop/default-folder')
  },

  getGridConfig(): Promise<import('../types').GridConfig> {
    return request<import('../types').GridConfig>('/desktop/grid')
  },

  cloneDesktop(source: string, target: string, name?: string): Promise<{ status: string; folder: string; name: string }> {
    return request<{ status: string; folder: string; name: string }>('/desktop/clone', {
      method: 'POST',
      body: JSON.stringify({ source, target, name }),
    })
  },

  syncDesktop(folder?: string, cellW?: number, cellH?: number): Promise<import('../types').DesktopLayout> {
    const body: any = { folder: folder || '' }
    if (cellW) body.cell_w = cellW
    if (cellH) body.cell_h = cellH
    return request<import('../types').DesktopLayout>('/desktop/sync', {
      method: 'POST',
      body: JSON.stringify(body),
    })
  },

  snapPosition(params: {
    folder: string
    x: number
    y: number
    cell_w: number
    cell_h: number
    exclude_id?: string
  }): Promise<{ grid_x: number; grid_y: number }> {
    return request<{ grid_x: number; grid_y: number }>('/desktop/snap', {
      method: 'POST',
      body: JSON.stringify(params),
    })
  },
}
