// FileX API - Backend API wrappers
import type { DirectoryListing, DriveInfo, DesktopLayout } from '../types'

const API_BASE = 'http://127.0.0.1:5000/api'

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

  rename(path: string, newName: string) {
    return request('/files/rename', {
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
