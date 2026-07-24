"""
Desktop Service - Desktop layout persistence with folder-based management.
Each desktop is associated with a folder path, storing layout data.
"""
import os
import json
from typing import Optional
from pathlib import Path


# Default storage location
DATA_DIR = os.path.join(os.environ.get('APPDATA', os.path.expanduser('~')), 'FileX')
CONFIG_FILE = 'desktops.json'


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
        """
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
        
        Returns:
            {
                'folder': str,
                'name': str,
                'items': [
                    {'id': str, 'path': str, 'x': int, 'y': int, 'icon': str|None},
                    ...
                ]
            }
        """
        folder = self._normalize_folder(folder)
        
        if folder in self._desktops:
            return self._desktops[folder].copy()
        
        # Return default empty layout
        return {
            'folder': folder,
            'name': os.path.basename(folder) or folder,
            'items': [],
        }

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
