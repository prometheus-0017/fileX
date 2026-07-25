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
  grid_x: number  // grid column (0-9)
  grid_y: number  // grid row (0-20)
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

export interface DirectoryListing {
  path: string
  parent: string | null
  path_parts: PathPart[]
  items: FileItem[]
}

export interface ContextMenuState {
  visible: boolean
  x: number
  y: number
  target: FileItem | null
  isBackground: boolean
}
