"""
Desktop Service - Desktop layout persistence with folder-based management.
Each desktop is associated with a folder path, storing layout data.
Grid: 10 columns x 21 rows. Icons can be freely positioned on any grid cell.
"""
import os
import json
import shutil
from typing import Optional
from pathlib import Path


# Default storage location
DATA_DIR = os.path.join(os.environ.get('APPDATA', os.path.expanduser('~')), 'FileX')
CONFIG_FILE = 'desktops.json'

# Grid dimensions: 21 columns (width) x 10 rows (height)
GRID_COLS = 21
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

    def load_layout(self, folder: str) -> dict:
        """
        Load desktop layout for a folder.
        Reads actual files from the folder and merges with saved layout data.
        Files without saved positions get auto-placed in empty grid cells.
        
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
                    'x': gx * 80,
                    'y': gy * 90,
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
        
        # Auto-place items without positions
        for item in merged_items:
            if item['grid_x'] == -1:
                gx, gy = self._find_empty_cell(occupied)
                item['grid_x'] = gx
                item['grid_y'] = gy
                item['x'] = gx * 80
                item['y'] = gy * 90
                occupied.add((gx, gy))
        
        return {
            'folder': folder,
            'name': saved.get('name', os.path.basename(folder) or folder),
            'items': merged_items,
            'grid_cols': GRID_COLS,
            'grid_rows': GRID_ROWS,
        }

    def _find_empty_cell(self, occupied: set) -> tuple:
        """Find the first empty grid cell (column-major order: top-to-bottom, left-to-right)."""
        for col in range(GRID_COLS):
            for row in range(GRID_ROWS):
                if (col, row) not in occupied:
                    return (col, row)
        return (0, 0)  # fallback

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
