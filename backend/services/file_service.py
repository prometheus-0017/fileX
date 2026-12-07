"""
File Service - Core file system operations.
Pure Python, no Flask/webview dependencies. Testable independently.
粘贴（paste）例外：默认把复制/移动交给 Windows shell 引擎，以获得与资源
管理器一致的进度、同名冲突处理与变更通知；不可用时自动回退到纯 Python 实现。
"""
import os
import shutil
import codecs
import stat
import time
import fnmatch
from pathlib import Path, PureWindowsPath
from typing import Optional

import psutil
import send2trash

from services.shell_operation import ShellOperationError, ShellOperationService

# 前端内联编辑器复用“新建文件”的文本框，超过这个大小就交给系统默认程序
MAX_INLINE_EDIT_BYTES = 1024 * 1024


class FileService:
    """Core file system operations."""

    def __init__(self):
        self.shell_svc = ShellOperationService()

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
        """Copy files/folders to destination (silent, auto-rename on conflict)."""
        dst = os.path.normpath(dst)
        copied = []
        errors = []

        for src in src_list:
            src = os.path.normpath(src)
            try:
                copied.append(self._copy_one(src, dst))
            except Exception as e:
                errors.append({'path': src, 'error': str(e)})

        return {'copied': copied, 'errors': errors}

    def move(self, src_list: list, dst: str) -> dict:
        """Move files/folders to destination (silent, auto-rename on conflict)."""
        dst = os.path.normpath(dst)
        moved = []
        errors = []

        for src in src_list:
            src = os.path.normpath(src)
            try:
                moved.append(self._move_one(src, dst))
            except Exception as e:
                errors.append({'path': src, 'error': str(e)})

        return {'moved': moved, 'errors': errors}

    # ------------------------------------------------------------------ #
    # Clipboard paste
    # ------------------------------------------------------------------ #
    def paste(self, sources: list, operation: str, dst: str, mode: str = 'native') -> dict:
        """
        粘贴一批文件路径到目录 dst，语义与资源管理器粘贴一致。

        Args:
            sources: 剪贴板 CF_HDROP 里的路径
            operation: 'copy'（复制）或 'move'（剪切）
            dst: 目标目录
            mode: 'native' → shell 引擎 + 系统进度/冲突对话框（用户操作默认）；
                  'silent' → shell 引擎但不弹窗，同名自动改名；
                  'python' → 不依赖 Windows，用于跨平台测试与回退

        Returns:
            {
              'operation', 'destination', 'engine',
              'pasted': [已处理的源路径], 'skipped': [{'path','reason'}],
              'errors': [{'path','error'}], 'aborted': bool
            }
        """
        dst = os.path.normpath(dst)
        if not os.path.exists(dst):
            raise FileNotFoundError(f"Path not found: {dst}")
        if not os.path.isdir(dst):
            raise NotADirectoryError(f"Not a directory: {dst}")
        if operation not in ('copy', 'move'):
            raise ValueError(f"Unknown paste operation: {operation}")
        if mode not in ('native', 'silent', 'python'):
            raise ValueError(f"Unknown paste mode: {mode}")

        accepted, skipped, missing = self._filter_paste_sources(sources, dst, operation)

        result = {
            'operation': operation,
            'destination': dst,
            'engine': 'python',
            'pasted': [],
            'skipped': skipped,
            'errors': [{'path': path, 'error': 'Path not found'} for path in missing],
            'aborted': False,
        }
        if not accepted:
            return result

        if mode in ('native', 'silent'):
            try:
                engine_result = self._paste_with_shell(
                    accepted, dst, operation, interactive=(mode == 'native')
                )
            except ShellOperationError as e:
                if e.aborted:
                    result['aborted'] = True
                    return result
                if mode == 'silent':
                    # 调用方显式选了 shell 引擎，失败就如实抛出
                    raise
                # 'native' 下 shell 不可用（非 Windows 等）：退回纯 Python
            else:
                result.update({
                    'engine': engine_result['engine'],
                    'pasted': engine_result['sources'],
                    'aborted': engine_result['aborted'],
                })
                self._notify_pasted(accepted, dst)
                return result

        # 纯 Python 实现：逐个处理，单个失败不影响其余
        move_one = self._copy_one if operation == 'copy' else self._move_one
        for src in accepted:
            try:
                move_one(src, dst)
                result['pasted'].append(src)
            except Exception as e:
                result['errors'].append({'path': src, 'error': str(e)})

        self._notify_pasted(accepted, dst)
        return result

    def _paste_with_shell(self, sources: list, dst: str, operation: str,
                          interactive: bool) -> dict:
        """调用 shell 引擎执行复制/移动。"""
        if operation == 'copy':
            return self.shell_svc.copy_to(sources, dst, interactive=interactive)
        return self.shell_svc.move_to(sources, dst, interactive=interactive)

    def _filter_paste_sources(self, sources: list, dst: str,
                              operation: str) -> tuple:
        """
        剔除不能粘贴的条目，与资源管理器的拒绝条件对齐：
          - 源已不存在（剪切后又被删掉、或剪切粘贴已完成）
          - 剪切到它自己所在的目录（“不能移动到自己”）
          - 把目录复制/移动到它自己的子目录里

        Returns:
            (accepted, skipped, missing)
        """
        accepted = []
        skipped = []
        missing = []

        for src in sources or []:
            src = os.path.normpath(str(src))
            if not os.path.exists(src):
                missing.append(src)
                continue
            if self._is_ancestor(src, dst):
                skipped.append({'path': src, 'reason': 'cannot paste a folder into itself'})
                continue
            if operation == 'move' and os.path.dirname(src) == dst:
                skipped.append({'path': src, 'reason': 'already in this folder'})
                continue
            accepted.append(src)

        return accepted, skipped, missing

    def _notify_pasted(self, sources: list, dst: str) -> None:
        """让已经打开的资源管理器窗口同步刷新受影响的目录。"""
        directories = {dst}
        for src in sources:
            parent = os.path.dirname(src)
            if parent:
                directories.add(parent)
        self.shell_svc.notify_changed(list(directories))

    def _copy_one(self, src: str, dst_dir: str) -> str:
        """复制单个条目到目录，目标重名时自动改名。返回落盘路径。"""
        if self._is_ancestor(src, dst_dir):
            raise ValueError('Cannot copy a folder into itself')
        target = self._unique_destination(dst_dir, os.path.basename(src), os.path.isdir(src))
        if os.path.isdir(src):
            shutil.copytree(src, target, symlinks=True)
        else:
            shutil.copy2(src, target)
        return target

    def _move_one(self, src: str, dst_dir: str) -> str:
        """移动单个条目到目录，目标重名时自动改名。返回落盘路径。"""
        if self._is_ancestor(src, dst_dir):
            raise ValueError('Cannot move a folder into itself')
        target = self._unique_destination(dst_dir, os.path.basename(src), os.path.isdir(src))
        shutil.move(src, target)
        return target

    def _unique_destination(self, directory: str, name: str, is_dir: bool) -> str:
        """重名时递增 'name (1).ext'，与新建文件夹/文件的取名规则保持一致。"""
        candidate = os.path.join(directory, name)
        if not os.path.exists(candidate):
            return candidate

        base, ext = (name, '') if is_dir else os.path.splitext(name)
        counter = 1
        while True:
            candidate = os.path.join(directory, f'{base} ({counter}){ext}')
            if not os.path.exists(candidate):
                return candidate
            counter += 1

    @staticmethod
    def _is_ancestor(candidate: str, path: str) -> bool:
        """candidate 是否为 path 自身或它的祖先目录。"""
        if not os.path.isdir(candidate):
            return False
        candidate = os.path.normpath(candidate).rstrip('\\') + '\\'
        path = os.path.normpath(path).rstrip('\\') + '\\'
        return path.lower().startswith(candidate.lower())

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
        path = self._unique_destination(parent, name, is_dir=True)
        os.makedirs(path)
        return {'path': path, 'name': os.path.basename(path)}

    def create_file(self, parent: str, name: str, content: str = '') -> dict:
        """Create a new file with optional content."""
        parent = os.path.normpath(parent)
        path = self._unique_destination(parent, name, is_dir=False)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
        return {'path': path, 'name': os.path.basename(path)}

    # ------------------------------------------------------------------ #
    # Text editing (右键“编辑”：读出来进文本框，保存时写回原文件)
    # ------------------------------------------------------------------ #
    def read_text(self, path: str, max_bytes: int = MAX_INLINE_EDIT_BYTES) -> dict:
        """
        读取文本文件内容供前端编辑。

        太大（>max_bytes）直接拒绝，让调用方回退到系统默认程序；二进制不报错，
        只带 binary 标记，由前端决定怎么处理。
        """
        path = os.path.normpath(path)
        if not os.path.exists(path):
            raise FileNotFoundError(f"Path not found: {path}")
        if os.path.isdir(path):
            raise IsADirectoryError(f"Not a file: {path}")

        size = os.path.getsize(path)
        if size > max_bytes:
            raise ValueError(f"File too large for inline editing: {size} bytes (limit {max_bytes})")

        with open(path, 'rb') as f:
            data = f.read()
        content, encoding = self._decode_text(data)
        return {
            'path': path,
            'content': content,
            'encoding': encoding,
            'size': size,
            'binary': b'\x00' in data[:8192],
        }

    def write_text(self, path: str, content: str, encoding: str = 'utf-8') -> dict:
        """覆盖写入已存在的文本文件，编码沿用 read_text 报告的那个。"""
        path = os.path.normpath(path)
        if not os.path.exists(path):
            raise FileNotFoundError(f"Path not found: {path}")
        if os.path.isdir(path):
            raise IsADirectoryError(f"Not a file: {path}")

        # newline='' 不做 \n -> \r\n 转换，读回来是什么样就写回什么样
        with open(path, 'w', encoding=encoding, errors='replace', newline='') as f:
            f.write(content)
        return {'path': path, 'size': os.path.getsize(path)}

    @staticmethod
    def _decode_text(data: bytes) -> tuple:
        """按 UTF-8/GBK 依次试解码，全失败就强解 UTF-8，保证编辑器能显示。

        编码名要能原样写回去：BOM 文件用 utf-8-sig，其余一律 utf-8，
        不然保存会给本来没有 BOM 的文件加上一个。
        """
        encoding = 'utf-8-sig' if data.startswith(codecs.BOM_UTF8) else 'utf-8'
        for candidate in (encoding, 'gbk'):
            try:
                return data.decode(candidate), candidate
            except UnicodeDecodeError:
                continue
        return data.decode('utf-8', errors='replace'), 'utf-8'
