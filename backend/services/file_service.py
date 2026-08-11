"""
File Service - Core file system operations.
Pure Python, no Flask/webview dependencies. Testable independently.
"""
import os
import shutil
import stat
import time
import fnmatch
from pathlib import Path, PureWindowsPath
from typing import Optional

import psutil
import send2trash


class FileService:
    """Core file system operations."""

    # ------------------------------------------------------------------ #
    # Directory listing
    # ------------------------------------------------------------------ #
    def list_directory(
        self,
        path: str,
        sort_by: str = 'name',
        sort_order: str = 'asc',
        folders_first: bool = True,
        filter_text: Optional[str] = None,
    ) -> dict:
        """
        List files in directory with sorting, filtering and folder aggregation.
        
        Returns:
            {
                'path': str,           # current directory path
                'parent': str|None,    # parent directory path
                'path_parts': [...],   # path segments for breadcrumb
                'items': [...]         # list of file items
            }
        """
        path = os.path.normpath(path)
        
        if not os.path.exists(path):
            raise FileNotFoundError(f"Path not found: {path}")
        
        if not os.path.isdir(path):
            raise NotADirectoryError(f"Not a directory: {path}")
        
        items = []
        try:
            entries = os.listdir(path)
        except PermissionError:
            raise PermissionError(f"Access denied: {path}")
        
        for name in entries:
            full_path = os.path.join(path, name)
            try:
                stat_result = os.stat(full_path)
                is_dir = stat.S_ISDIR(stat_result.st_mode)
                
                # Apply filter (substring match)
                if filter_text and filter_text.lower() not in name.lower():
                    continue
                
                # Get file type description
                file_type = self._get_file_type_description(name, is_dir)
                
                items.append({
                    'name': name,
                    'path': full_path,
                    'isDir': is_dir,
                    'size': stat_result.st_size if not is_dir else 0,
                    'type': file_type,
                    'modified': stat_result.st_mtime,
                })
            except (PermissionError, OSError):
                # Skip inaccessible files
                continue
        
        # Sort items
        items = self._sort_items(items, sort_by, sort_order, folders_first)
        
        return {
            'path': path,
            'parent': os.path.dirname(path) if os.path.dirname(path) != path else None,
            'path_parts': self.get_path_parts(path),
            'items': items,
        }

    def _sort_items(
        self,
        items: list,
        sort_by: str,
        sort_order: str,
        folders_first: bool,
    ) -> list:
        """Sort file items by specified field."""
        reverse = (sort_order == 'desc')
        
        # Determine sort key
        if sort_by == 'name':
            key_func = lambda x: x['name'].lower()
        elif sort_by == 'size':
            key_func = lambda x: x['size']
        elif sort_by == 'type':
            key_func = lambda x: x['type']
        elif sort_by == 'modified':
            key_func = lambda x: x['modified']
        else:
            key_func = lambda x: x['name'].lower()
        
        if folders_first:
            # Sort: folders first (sorted), then files (sorted)
            folders = [i for i in items if i['isDir']]
            files = [i for i in items if not i['isDir']]
            folders.sort(key=key_func, reverse=reverse)
            files.sort(key=key_func, reverse=reverse)
            return folders + files
        else:
            items.sort(key=key_func, reverse=reverse)
            return items

    def _get_file_type_description(self, name: str, is_dir: bool) -> str:
        """Get human-readable file type description."""
        if is_dir:
            return "File folder"
        
        ext = os.path.splitext(name)[1].lower()
        type_map = {
            '.txt': 'Text Document',
            '.pdf': 'PDF Document',
            '.doc': 'Word Document',
            '.docx': 'Word Document',
            '.xls': 'Excel Worksheet',
            '.xlsx': 'Excel Worksheet',
            '.ppt': 'PowerPoint Presentation',
            '.pptx': 'PowerPoint Presentation',
            '.jpg': 'JPEG Image',
            '.jpeg': 'JPEG Image',
            '.png': 'PNG Image',
            '.gif': 'GIF Image',
            '.bmp': 'Bitmap Image',
            '.svg': 'SVG Image',
            '.mp3': 'MP3 Audio',
            '.wav': 'WAV Audio',
            '.mp4': 'MP4 Video',
            '.avi': 'AVI Video',
            '.mkv': 'MKV Video',
            '.zip': 'Compressed Archive',
            '.rar': 'RAR Archive',
            '.7z': '7-Zip Archive',
            '.py': 'Python File',
            '.js': 'JavaScript File',
            '.ts': 'TypeScript File',
            '.html': 'HTML Document',
            '.css': 'CSS File',
            '.json': 'JSON File',
            '.xml': 'XML File',
            '.exe': 'Application',
            '.msi': 'Windows Installer',
            '.bat': 'Windows Batch File',
            '.ps1': 'PowerShell Script',
            '.lnk': 'Windows Shortcut',
        }
        return type_map.get(ext, f'{ext.upper().lstrip(".")} File' if ext else 'File')

    # ------------------------------------------------------------------ #
    # Path utilities
    # ------------------------------------------------------------------ #
    def get_parent_path(self, path: str) -> Optional[str]:
        """Get parent directory path."""
        path = os.path.normpath(path)
        parent = os.path.dirname(path)
        return parent if parent != path else None

    def get_path_parts(self, path: str) -> list:
        """Split path into segments for breadcrumb navigation."""
        path = os.path.normpath(path)
        parts = []
        
        # Handle drive root (e.g., "C:\")
        if len(path) >= 3 and path[1] == ':' and path[2] == '\\':
            parts.append({'name': path[:2], 'path': path[:3]})
            remaining = path[3:]
        else:
            remaining = path
        
        if remaining:
            for part in remaining.split('\\'):
                if part:
                    full = os.path.join(parts[-1]['path'] if parts else '', part)
                    parts.append({'name': part, 'path': full})
        
        return parts

    def get_file_info(self, path: str) -> dict:
        """Get detailed info about a single file."""
        path = os.path.normpath(path)
        
        if not os.path.exists(path):
            raise FileNotFoundError(f"Path not found: {path}")
        
        stat_result = os.stat(path)
        is_dir = os.path.isdir(path)
        
        return {
            'name': os.path.basename(path),
            'path': path,
            'isDir': is_dir,
            'size': stat_result.st_size if not is_dir else 0,
            'type': self._get_file_type_description(os.path.basename(path), is_dir),
            'modified': stat_result.st_mtime,
            'created': stat_result.st_ctime,
            'accessed': stat_result.st_atime,
        }

    # ------------------------------------------------------------------ #
    # Drive operations
    # ------------------------------------------------------------------ #
    def get_drives(self) -> list:
        """Get list of system drives."""
        drives = []
        for partition in psutil.disk_partitions(all=True):
            try:
                usage = psutil.disk_usage(partition.mountpoint)
                drives.append({
                    'letter': partition.device.rstrip('\\').rstrip('/'),
                    'mountpoint': partition.mountpoint,
                    'fstype': partition.fstype,
                    'label': self._get_volume_label(partition.device),
                    'total': usage.total,
                    'used': usage.used,
                    'free': usage.free,
                    'percent': usage.percent,
                })
            except (PermissionError, OSError):
                continue
        return drives

    def _get_volume_label(self, drive: str) -> str:
        """Get volume label for a drive."""
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            buffer_size = 261
            buffer = ctypes.create_unicode_buffer(buffer_size)
            serial_number = ctypes.c_ulong()
            max_component_len = ctypes.c_ulong()
            fs_flags = ctypes.c_ulong()
            
            result = kernel32.GetVolumeInformationW(
                drive, buffer, buffer_size,
                ctypes.byref(serial_number),
                ctypes.byref(max_component_len),
                ctypes.byref(fs_flags),
                None, 0
            )
            if result:
                return buffer.value or drive
        except Exception:
            pass
        return drive

    # ------------------------------------------------------------------ #
    # File operations
    # ------------------------------------------------------------------ #
    def copy(self, src_list: list, dst: str) -> dict:
        """Copy files/folders to destination."""
        dst = os.path.normpath(dst)
        copied = []
        errors = []
        
        for src in src_list:
            src = os.path.normpath(src)
            try:
                name = os.path.basename(src)
                dst_path = os.path.join(dst, name)
                
                if os.path.isdir(src):
                    if os.path.exists(dst_path):
                        shutil.rmtree(dst_path)
                    shutil.copytree(src, dst_path)
                else:
                    shutil.copy2(src, dst_path)
                
                copied.append(src)
            except Exception as e:
                errors.append({'path': src, 'error': str(e)})
        
        return {'copied': copied, 'errors': errors}

    def move(self, src_list: list, dst: str) -> dict:
        """Move files/folders to destination."""
        dst = os.path.normpath(dst)
        moved = []
        errors = []
        
        for src in src_list:
            src = os.path.normpath(src)
            try:
                name = os.path.basename(src)
                dst_path = os.path.join(dst, name)
                shutil.move(src, dst_path)
                moved.append(src)
            except Exception as e:
                errors.append({'path': src, 'error': str(e)})
        
        return {'moved': moved, 'errors': errors}

    def delete(self, paths: list) -> dict:
        """Delete files/folders (send to recycle bin)."""
        deleted = []
        errors = []
        
        for path in paths:
            path = os.path.normpath(path)
            try:
                send2trash.send2trash(path)
                deleted.append(path)
            except Exception as e:
                errors.append({'path': path, 'error': str(e)})
        
        return {'deleted': deleted, 'errors': errors}

    def rename(self, old_path: str, new_name: str) -> dict:
        """Rename a file/folder."""
        old_path = os.path.normpath(old_path)
        parent = os.path.dirname(old_path)
        new_path = os.path.join(parent, new_name)
        
        if os.path.exists(new_path):
            raise FileExistsError(f"Already exists: {new_name}")
        
        os.rename(old_path, new_path)
        return {'old_path': old_path, 'new_path': new_path}

    def create_folder(self, parent: str, name: str) -> dict:
        """Create a new folder."""
        parent = os.path.normpath(parent)
        path = os.path.join(parent, name)
        
        if os.path.exists(path):
            # Generate unique name
            counter = 1
            base_name = name
            while os.path.exists(path):
                name = f"{base_name} ({counter})"
                path = os.path.join(parent, name)
                counter += 1
        
        os.makedirs(path)
        return {'path': path, 'name': name}

    def create_file(self, parent: str, name: str, content: str = '') -> dict:
        """Create a new file with optional content."""
        parent = os.path.normpath(parent)
        path = os.path.join(parent, name)
        
        if os.path.exists(path):
            counter = 1
            base_name, ext = os.path.splitext(name)
            while os.path.exists(path):
                name = f"{base_name} ({counter}){ext}"
                path = os.path.join(parent, name)
                counter += 1
        
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
        return {'path': path, 'name': name}
