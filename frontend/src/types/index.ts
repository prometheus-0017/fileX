// FileX Type Definitions

export interface FileItem {
  name: string
  path: string
  isDir: boolean
  size: number
  type: string
  modified: number
  icon?: string
}

export interface DriveInfo {
  letter: string
  mountpoint: string
  fstype: string
  label: string
  total: number
  used: number
  free: number
  percent: number
}

export interface DesktopItem {
  id: string
  path: string
  name: string
  is_dir: boolean
  x: number
  y: number
  grid_x: number  // grid column (0-24)
  grid_y: number  // grid row (0-9)
  icon?: string
}

export interface DesktopLayout {
  folder: string
  name: string
  items: DesktopItem[]
  grid_cols: number
  grid_rows: number
}

export interface DesktopInfo {
  folder: string
  name: string
  item_count: number
}

export interface GridConfig {
  cols: number
  rows: number
}

export const ViewMode = {
  Icon: 'icon',
  Thumb: 'thumb',
  List: 'list',
  Detail: 'detail',
  Tile: 'tile',
} as const

export type ViewMode = typeof ViewMode[keyof typeof ViewMode]

export interface SortOption {
  field: 'name' | 'size' | 'type' | 'modified'
  order: 'asc' | 'desc'
}

export interface PathPart {
  name: string
  path: string
}

/**
 * One navigation history entry: a folder plus the search text that was
 * active for it, so back/forward restores both.
 */
export interface NavEntry {
  path: string
  filter: string
}

export interface DirectoryListing {
  path: string
  parent: string | null
  path_parts: PathPart[]
  items: FileItem[]
}

/** GET /files/content 的返回：文本内容 + 检测出的编码 + 二进制标记 */
export interface FileContent {
  path: string
  content: string
  encoding: string
  size: number
  binary: boolean
}

export interface ContextMenuState {
  visible: boolean
  x: number
  y: number
  target: FileItem | null
  isBackground: boolean
}

/** 系统剪贴板（CF_HDROP）中的文件状态 */
export interface ClipboardState {
  available: boolean
  paths: string[]
  operation: 'copy' | 'move' | 'none'
  effect: number
  count: number
  sequence: number
}

/** 一次粘贴的结果汇总 */
export interface PasteResult {
  operation: 'copy' | 'move'
  destination: string
  engine: 'shell' | 'python'
  pasted: string[]
  skipped: { path: string; reason: string }[]
  errors: { path: string; error: string }[]
  aborted: boolean
}
