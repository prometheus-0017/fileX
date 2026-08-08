"""
Desktop Service - Desktop layout persistence with folder-based management.
Each desktop is associated with a folder path, storing layout data.
Grid: 25 columns x 10 rows. Icons can be freely positioned on any grid cell.
"""
import os
import json
import shutil
from typing import Optional
from pathlib import Path


# Default storage location
DATA_DIR = os.path.join(os.environ.get('APPDATA', os.path.expanduser('~')), 'FileX')
CONFIG_FILE = 'desktops.json'

# Grid dimensions: 25 columns (width) x 10 rows (height)
GRID_COLS = 25
GRID_ROWS = 10


def get_default_desktop_folder() -> str:
    """Get the default Windows Desktop folder for the current user."""
    return os.path.join(os.environ.get('USERPROFILE', os.path.expanduser('~')), 'Desktop')


class DesktopService:
    """Manage desktop layouts with folder-based identification."""

    def __init__(self, data_dir: Optional[str] = None):
        self.data_dir = data_dir or DATA_DIR
        os.makedirs(self.data_dir, exist_ok=True)
        self._config_path = os.path.join(self.data_dir, CONFIG_FILE)
        self._desktops: dict[str, dict] = {}  # folder -> layout
        self._current_folder: Optional[str] = None
        self._load_config()

    def _load_config(self):
        """Load desktop configuration from disk."""
        if os.path.exists(self._config_path):
            try:
                with open(self._config_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                self._desktops = data.get('desktops', {})
                self._current_folder = data.get('current_folder')
            except (json.JSONDecodeError, IOError):
                self._desktops = {}
                self._current_folder = None

    def _save_config(self):
        """Save desktop configuration to disk."""
        data = {
            'desktops': self._desktops,
            'current_folder': self._current_folder,
        }
        with open(self._config_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _normalize_folder(self, folder: str) -> str:
        """Normalize folder path for consistent keys."""
        return os.path.normpath(folder).rstrip(os.sep)

    def get_all_desktops(self) -> list[dict]:
        """
        Get all registered desktops.
        
        Returns:
            [{'folder': str, 'name': str, 'item_count': int}, ...]
        """
        result = []
        for folder, layout in self._desktops.items():
            result.append({
                'folder': folder,
                'name': layout.get('name', os.path.basename(folder) or folder),
                'item_count': len(layout.get('items', [])),
            })
        return result

    def get_current_desktop(self) -> Optional[str]:
        """Get the current desktop folder path."""
        return self._current_folder

    def set_current_desktop(self, folder: str) -> dict:
        """
        Set the current desktop to a folder.
        Creates a new desktop entry if it doesn't exist.
        If folder is empty/None, defaults to Windows Desktop.
        """
        if not folder:
            folder = get_default_desktop_folder()
        folder = self._normalize_folder(folder)
        self._current_folder = folder
        
        # Create desktop entry if it doesn't exist
        if folder not in self._desktops:
            self._desktops[folder] = {
                'folder': folder,
                'name': os.path.basename(folder) or folder,
                'items': [],
            }
        
        self._save_config()
        return {'status': 'ok', 'folder': folder}

    def load_layout(self, folder: str, visible_cols: int = None, cell_w: int = 80, cell_h: int = 90) -> dict:
        """
        Load desktop layout for a folder.
        Reads actual files from the folder and merges with saved layout data.
        Files without saved positions get auto-placed in empty grid cells,
        preferring the visible area first.
        If visible_cols is provided, off-screen items are compacted into the
        visible area, and auto-placed positions are auto-saved.
        
        Args:
            cell_w: Grid cell width in pixels (default 80)
            cell_h: Grid cell height in pixels (default 90)
        
        Returns:
            {
                'folder': str,
                'name': str,
                'items': [
                    {'id': str, 'path': str, 'name': str, 'is_dir': bool,
                     'x': int, 'y': int, 'grid_x': int, 'grid_y': int},
                    ...
                ],
                'grid_cols': int,
                'grid_rows': int
            }
        """
        folder = self._normalize_folder(folder)
        
        # Load saved layout (may have position data)
        saved = self._desktops.get(folder, {})
        saved_items = {item['path']: item for item in saved.get('items', []) if item.get('path')}
        
        # Read actual folder contents
        real_items = []
        if os.path.isdir(folder):
            try:
                for entry_name in os.listdir(folder):
                    entry_path = os.path.join(folder, entry_name)
                    # Normalize path as id
                    norm_path = os.path.normpath(entry_path)
                    is_dir = os.path.isdir(entry_path)
                    # Skip hidden/system files that start with $
                    if entry_name.startswith('$'):
                        continue
                    real_items.append({
                        'id': norm_path,
                        'path': norm_path,
                        'name': entry_name,
                        'is_dir': is_dir,
                    })
            except PermissionError:
                pass
        
        # Build occupied grid cells set
        occupied = set()
        merged_items = []
        
        for item in real_items:
            norm_path = item['path']
            if norm_path in saved_items:
                # Use saved position
                saved_item = saved_items[norm_path]
                gx = saved_item.get('grid_x', 0)
                gy = saved_item.get('grid_y', 0)
                merged_items.append({
                    'id': item['id'],
                    'path': item['path'],
                    'name': item['name'],
                    'is_dir': item['is_dir'],
                    'grid_x': gx,
                    'grid_y': gy,
                    'x': gx * cell_w,
                    'y': gy * cell_h,
                })
                occupied.add((gx, gy))
            else:
                # New file — will auto-place later
                merged_items.append({
                    'id': item['id'],
                    'path': item['path'],
                    'name': item['name'],
                    'is_dir': item['is_dir'],
                    'grid_x': -1,
                    'grid_y': -1,
                    'x': -1,
                    'y': -1,
                })
        
        # Track whether we modified any positions (to auto-save)
        modified = False
        
        # Auto-place items without positions, preferring visible area
        for item in merged_items:
            if item['grid_x'] == -1:
                gx, gy = self._find_empty_cell(occupied, visible_cols)
                item['grid_x'] = gx
                item['grid_y'] = gy
                item['x'] = gx * cell_w
                item['y'] = gy * cell_h
                occupied.add((gx, gy))
                modified = True
        
        # Compact off-screen items into visible empty cells
        if visible_cols is not None and visible_cols < GRID_COLS:
            # Find items beyond the visible area
            offscreen = [it for it in merged_items if it['grid_x'] >= visible_cols]
            if offscreen:
                # Remove off-screen items from occupied set temporarily
                for it in offscreen:
                    occupied.discard((it['grid_x'], it['grid_y']))
                    it['grid_x'] = -1
                    it['grid_y'] = -1
                # Re-place them in visible empty cells
                for it in offscreen:
                    gx, gy = self._find_empty_cell(occupied, visible_cols)
                    it['grid_x'] = gx
                    it['grid_y'] = gy
                    it['x'] = gx * cell_w
                    it['y'] = gy * cell_h
                    occupied.add((gx, gy))
                modified = True
        
        # Auto-save if we modified any positions (so they persist across reloads)
        if modified:
            self._desktops[folder] = {
                'folder': folder,
                'name': saved.get('name', os.path.basename(folder) or folder),
                'items': [{
                    'path': it['path'],
                    'grid_x': it['grid_x'],
                    'grid_y': it['grid_y'],
                    'x': it['x'],
                    'y': it['y'],
                } for it in merged_items],
            }
            self._save_config()
        
        return {
            'folder': folder,
            'name': saved.get('name', os.path.basename(folder) or folder),
            'items': merged_items,
            'grid_cols': GRID_COLS,
            'grid_rows': GRID_ROWS,
        }

    def _find_empty_cell(self, occupied: set, visible_cols: int = None) -> tuple:
        """Find the first empty grid cell, preferring the visible area.
        
        Scans visible area first (row-major: left-to-right, top-to-bottom),
        then falls back to the full grid.
        Used for auto-placement of new items (not collision resolution).
        """
        vis_cols = visible_cols if visible_cols is not None else GRID_COLS
        vis_cols = min(vis_cols, GRID_COLS)
        
        # First pass: visible area (row-major order for natural placement)
        for row in range(GRID_ROWS):
            for col in range(vis_cols):
                if (col, row) not in occupied:
                    return (col, row)
        
        # Second pass: full grid (for overflow beyond visible area)
        if vis_cols < GRID_COLS:
            for col in range(vis_cols, GRID_COLS):
                for row in range(GRID_ROWS):
                    if (col, row) not in occupied:
                        return (col, row)
        
        return (0, 0)  # fallback

    @staticmethod
    def _spiral_find_empty(gx: int, gy: int, occupied: set) -> tuple:
        """Spiral search for the nearest empty cell around (gx, gy).

        Used for collision resolution when a target cell is already occupied.
        This is the SINGLE source of truth for spiral-based collision search,
        shared by drag-snap, sync-snap, and any future grid placement.

        Args:
            gx, gy: Target grid coordinates
            occupied: Set of (col, row) tuples already in use

        Returns:
            (col, row) of the nearest empty cell
        """
        # Clamp target to grid bounds
        gx = max(0, min(GRID_COLS - 1, gx))
        gy = max(0, min(GRID_ROWS - 1, gy))

        if (gx, gy) not in occupied:
            return (gx, gy)

        for radius in range(1, max(GRID_COLS, GRID_ROWS)):
            for dy in range(-radius, radius + 1):
                for dx in range(-radius, radius + 1):
                    if abs(dx) != radius and abs(dy) != radius:
                        continue  # only perimeter
                    nx, ny = gx + dx, gy + dy
                    if 0 <= nx < GRID_COLS and 0 <= ny < GRID_ROWS and (nx, ny) not in occupied:
                        return (nx, ny)

        return (gx, gy)  # fallback (grid completely full)

    def snap_position(self, px: int, py: int, cell_w: int, cell_h: int,
                      occupied: set) -> tuple:
        """Convert pixel coordinates to grid coordinates with collision resolution.

        This is the unified entry point for any pixel→grid conversion.
        Called by: drag-snap API, sync, and potentially load_layout.

        Args:
            px, py: Pixel position
            cell_w, cell_h: Grid cell dimensions in pixels
            occupied: Set of (col, row) tuples already in use

        Returns:
            (grid_x, grid_y) snapped grid coordinates
        """
        gx = round(px / cell_w)
        gy = round(py / cell_h)
        return self._spiral_find_empty(gx, gy, occupied)

    def save_layout(self, folder: str, data: dict) -> dict:
        """
        Save desktop layout for a folder.
        
        Args:
            folder: Folder path identifier
            data: Layout data with 'name' and 'items'
        
        Returns:
            {'status': 'ok', 'folder': str}
        """
        folder = self._normalize_folder(folder)
        
        layout = {
            'folder': folder,
            'name': data.get('name', os.path.basename(folder) or folder),
            'items': data.get('items', []),
        }
        
        self._desktops[folder] = layout
        self._save_config()
        
        return {'status': 'ok', 'folder': folder}

    def delete_desktop(self, folder: str) -> dict:
        """Delete a desktop entry."""
        folder = self._normalize_folder(folder)
        
        if folder in self._desktops:
            del self._desktops[folder]
            
            # Clear current if it was the deleted one
            if self._current_folder == folder:
                self._current_folder = None
            
            self._save_config()
            return {'status': 'ok', 'folder': folder}
        else:
            raise FileNotFoundError(f"Desktop not found: {folder}")

    def rename_desktop(self, folder: str, name: str) -> dict:
        """Rename a desktop."""
        folder = self._normalize_folder(folder)
        
        if folder in self._desktops:
            self._desktops[folder]['name'] = name
            self._save_config()
            return {'status': 'ok', 'folder': folder}
        else:
            raise FileNotFoundError(f"Desktop not found: {folder}")

    def clone_desktop(self, source_folder: str, target_folder: str, name: Optional[str] = None) -> dict:
        """
        Clone a desktop: create a new folder with symlinks to all files
        in the original folder, and copy the layout data.
        
        Args:
            source_folder: The source desktop folder path
            target_folder: The new folder path to create
            name: Optional name for the cloned desktop
        
        Returns:
            {'status': 'ok', 'folder': str, 'name': str}
        """
        source_folder = self._normalize_folder(source_folder)
        target_folder = self._normalize_folder(target_folder)
        
        if not os.path.isdir(source_folder):
            raise FileNotFoundError(f"Source folder not found: {source_folder}")
        
        if os.path.exists(target_folder):
            raise FileExistsError(f"Target folder already exists: {target_folder}")
        
        # Create the target folder
        os.makedirs(target_folder, exist_ok=True)
        
        # Create symlinks for each item in the source folder
        for item_name in os.listdir(source_folder):
            src_path = os.path.join(source_folder, item_name)
            dst_path = os.path.join(target_folder, item_name)
            
            try:
                if os.path.isdir(src_path):
                    os.symlink(src_path, dst_path, target_is_directory=True)
                else:
                    os.symlink(src_path, dst_path)
            except OSError:
                # Fallback: if symlink fails (e.g. no permission), copy the file
                if os.path.isdir(src_path):
                    shutil.copytree(src_path, dst_path, symlinks=True)
                else:
                    shutil.copy2(src_path, dst_path)
        
        # Copy layout data from source
        source_layout = self.load_layout(source_folder)
        clone_name = name or f"{source_layout.get('name', os.path.basename(source_folder))} (Clone)"
        
        # Adjust paths in cloned layout items to point to new folder
        cloned_items = []
        for item in source_layout.get('items', []):
            cloned_item = item.copy()
            # Update path to point to cloned folder
            old_path = cloned_item.get('path', '')
            if old_path.startswith(source_folder):
                cloned_item['path'] = old_path.replace(source_folder, target_folder, 1)
            cloned_items.append(cloned_item)
        
        self._desktops[target_folder] = {
            'folder': target_folder,
            'name': clone_name,
            'items': cloned_items,
        }
        self._save_config()
        
        return {'status': 'ok', 'folder': target_folder, 'name': clone_name}

    def sync_with_windows_desktop(self, folder: str, cell_w: int = 80, cell_h: int = 90) -> dict:
        """
        将本系统桌面布局与 Windows 桌面同步。

        同步规则:
        1. 同时存在于本系统桌面和 Windows 桌面的文件 → 按 Windows 布局排布
        2. 仅存在于本系统桌面（Windows 没有）→ 忽略，保持原位
        3. 仅存在于 Windows 桌面（本系统没有）→ 顺序填补本系统桌面空缺

        位置映射: Windows 像素坐标 → 本系统网格坐标 (CELL cell_w×cell_h)

        Args:
            cell_w: Grid cell width in pixels (default 80)
            cell_h: Grid cell height in pixels (default 90)
        """
        from services.get_desktop_layout import get_win_desktop_layout

        folder = self._normalize_folder(folder)

        # 获取 Windows 桌面布局
        try:
            win_layout = get_win_desktop_layout()
        except Exception as e:
            raise RuntimeError(f"无法获取 Windows 桌面布局: {e}")

        win_icons = win_layout.get('icons', [])
        icon_spacing = win_layout.get('icon_spacing', {})
        icon_origin = win_layout.get('icon_origin', {})
        spacing_w = icon_spacing.get('width', 75)  # Windows 图标单元宽度
        spacing_h = icon_spacing.get('height', 80)  # Windows 图标单元高度
        origin_x = icon_origin.get('x', 0)  # Windows 网格 X 原点
        origin_y = icon_origin.get('y', 0)  # Windows 网格 Y 原点

        # 读取本系统桌面实际文件
        real_items = []
        if os.path.isdir(folder):
            try:
                for entry_name in os.listdir(folder):
                    entry_path = os.path.join(folder, entry_name)
                    if entry_name.startswith('$'):
                        continue
                    real_items.append({
                        'name': entry_name,
                        'path': os.path.normpath(entry_path),
                        'is_dir': os.path.isdir(entry_path),
                    })
            except PermissionError:
                pass

        # 构建本系统文件名 → item 映射（保留原始文件名，含 .lnk）
        sys_name_to_item = {item['name']: item for item in real_items}

        # Windows 文件名 → 像素位置 映射
        win_name_to_pos = {icon['name']: (icon['x'], icon['y']) for icon in win_icons}

        # 分类: 共有文件（按 Win 布局）+ 仅系统文件（保持原位）
        occupied = set()
        positioned_items = []
        matched_win_names = set()  # 已匹配的 Windows 图标名
        matched_sys_names = set()  # 已匹配的系统文件名

        def _snap_to_grid(px: int, py: int) -> tuple:
            """将 Windows 像素坐标用图标间距转换为网格，若目标格已占用则螺旋搜索最近空格"""
            gx = round((px - origin_x) / spacing_w)
            gy = round((py - origin_y) / spacing_h)
            return self._spiral_find_empty(gx, gy, occupied)

        # 1) 第一轮: 原名精确匹配
        for name, sys_item in sys_name_to_item.items():
            if name in win_name_to_pos:
                px, py = win_name_to_pos[name]
                gx, gy = _snap_to_grid(px, py)
                positioned_items.append({
                    'path': sys_item['path'],
                    'name': name,
                    'is_dir': sys_item['is_dir'],
                    'grid_x': gx,
                    'grid_y': gy,
                    'x': gx * cell_w,
                    'y': gy * cell_h,
                })
                occupied.add((gx, gy))
                matched_win_names.add(name)
                matched_sys_names.add(name)

        # 2) 第二轮: 未匹配的系统 .lnk 文件去掉 .lnk 再尝试匹配未匹配的 Windows 图标
        for name, sys_item in sys_name_to_item.items():
            if name in matched_sys_names:
                continue
            if name.lower().endswith('.lnk'):
                stripped = name[:-4]
                if stripped in win_name_to_pos and stripped not in matched_win_names:
                    px, py = win_name_to_pos[stripped]
                    gx, gy = _snap_to_grid(px, py)
                    positioned_items.append({
                        'path': sys_item['path'],
                        'name': name,
                        'is_dir': sys_item['is_dir'],
                        'grid_x': gx,
                        'grid_y': gy,
                        'x': gx * cell_w,
                        'y': gy * cell_h,
                    })
                    occupied.add((gx, gy))
                    matched_win_names.add(stripped)
                    matched_sys_names.add(name)

        # 3) 仅系统文件: 保持已保存位置，若无则暂不分配
        saved = self._desktops.get(folder, {})
        saved_positions = {item['path']: item for item in saved.get('items', []) if item.get('path')}

        for name, sys_item in sys_name_to_item.items():
            if name in matched_sys_names:
                continue
            norm_path = sys_item['path']
            if norm_path in saved_positions:
                sp = saved_positions[norm_path]
                gx = sp.get('grid_x', -1)
                gy = sp.get('grid_y', -1)
                if (gx, gy) not in occupied and gx >= 0 and gy >= 0:
                    positioned_items.append({
                        'path': norm_path,
                        'name': name,
                        'is_dir': sys_item['is_dir'],
                        'grid_x': gx,
                        'grid_y': gy,
                        'x': gx * cell_w,
                        'y': gy * cell_h,
                    })
                    occupied.add((gx, gy))
                    continue
            # 没有保存位置或位置已被占 → 先标记待分配
            positioned_items.append({
                'path': norm_path,
                'name': name,
                'is_dir': sys_item['is_dir'],
                'grid_x': -1,
                'grid_y': -1,
                'x': -1,
                'y': -1,
            })

        # 4) 对未分配位置的系统文件，填补剩余空缺
        for item in positioned_items:
            if item['grid_x'] == -1:
                gx, gy = self._find_empty_cell(occupied)
                item['grid_x'] = gx
                item['grid_y'] = gy
                item['x'] = gx * cell_w
                item['y'] = gy * cell_h
                occupied.add((gx, gy))

        # 构建保存数据
        save_items = [{
            'path': it['path'],
            'grid_x': it['grid_x'],
            'grid_y': it['grid_y'],
            'x': it['x'],
            'y': it['y'],
        } for it in positioned_items]

        self._desktops[folder] = {
            'folder': folder,
            'name': saved.get('name', os.path.basename(folder) or folder),
            'items': save_items,
        }
        self._save_config()

        # 返回新布局（与 load_layout 返回格式一致）
        result_items = [{
            'id': it['path'],
            'path': it['path'],
            'name': it['name'],
            'is_dir': it['is_dir'],
            'grid_x': it['grid_x'],
            'grid_y': it['grid_y'],
            'x': it['x'],
            'y': it['y'],
        } for it in positioned_items]

        return {
            'folder': folder,
            'name': saved.get('name', os.path.basename(folder) or folder),
            'items': result_items,
            'grid_cols': GRID_COLS,
            'grid_rows': GRID_ROWS,
        }
