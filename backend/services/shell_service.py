"""
Shell Service - Command execution and Windows native dialogs.
Pure Python, no Flask/webview dependencies. Testable independently.
"""
import os
import subprocess
import ctypes
import ctypes.wintypes
from typing import Optional


class ShellService:
    """System shell interactions - command execution, native dialogs."""

    def execute_command(self, cmd: str, cwd: str) -> dict:
        """
        Execute a command in a new terminal window.
        
        Args:
            cmd: Command string to execute
            cwd: Working directory
        
        Returns:
            {'pid': int, 'cmd': str, 'cwd': str}
        """
        cwd = os.path.normpath(cwd)
        
        if not os.path.isdir(cwd):
            raise NotADirectoryError(f"Working directory not found: {cwd}")
        
        try:
            # Open a new cmd.exe window and execute the command
            process = subprocess.Popen(
                ['cmd.exe', '/k', cmd],
                cwd=cwd,
                creationflags=subprocess.CREATE_NEW_CONSOLE
            )
            
            return {
                'pid': process.pid,
                'cmd': cmd,
                'cwd': cwd,
            }
            
        except Exception as e:
            raise RuntimeError(f"Failed to execute command: {e}")

    def show_properties(self, path: str) -> dict:
        """
        Show Windows native file/folder properties dialog.
        
        Uses ShellExecuteEx with "properties" verb.
        
        Args:
            path: File or folder path
        
        Returns:
            {'status': 'ok', 'path': str}
        """
        path = os.path.normpath(path)
        
        if not os.path.exists(path):
            raise FileNotFoundError(f"Path not found: {path}")
        
        try:
            # ShellExecuteEx structure
            class SHELLEXECUTEINFOW(ctypes.Structure):
                _fields_ = [
                    ("cbSize", ctypes.wintypes.DWORD),
                    ("fMask", ctypes.wintypes.DWORD),
                    ("hwnd", ctypes.wintypes.HWND),
                    ("lpVerb", ctypes.wintypes.LPCWSTR),
                    ("lpFile", ctypes.wintypes.LPCWSTR),
                    ("lpParameters", ctypes.wintypes.LPCWSTR),
                    ("lpDirectory", ctypes.wintypes.LPCWSTR),
                    ("nShow", ctypes.c_int),
                    ("hInstApp", ctypes.wintypes.HINSTANCE),
                    ("lpIDList", ctypes.wintypes.LPVOID),
                    ("lpClass", ctypes.wintypes.LPCWSTR),
                    ("hkeyClass", ctypes.wintypes.HKEY),
                    ("dwHotKey", ctypes.wintypes.DWORD),
                    ("hIcon", ctypes.wintypes.HANDLE),
                    ("hProcess", ctypes.wintypes.HANDLE),
                ]
            
            # SEE_MASK_INVOKEIDLIST = 0x0000000C
            # SEE_MASK_NOPROCESSQUERY = 0x00000100
            sei = SHELLEXECUTEINFOW()
            sei.cbSize = ctypes.sizeof(SHELLEXECUTEINFOW)
            sei.fMask = 0x0000000C  # SEE_MASK_INVOKEIDLIST
            sei.hwnd = 0
            sei.lpVerb = "properties"
            sei.lpFile = path
            sei.lpParameters = None
            sei.lpDirectory = None
            sei.nShow = 5  # SW_SHOW
            
            shell32 = ctypes.windll.shell32
            result = shell32.ShellExecuteExW(ctypes.byref(sei))
            
            if result:
                return {'status': 'ok', 'path': path}
            else:
                raise RuntimeError("ShellExecuteEx failed to show properties dialog")
                
        except Exception as e:
            raise RuntimeError(f"Failed to show properties: {e}")

    def open_file(self, path: str) -> dict:
        """
        Open a file with its default application.
        
        Args:
            path: File or folder path
        
        Returns:
            {'status': 'ok', 'path': str}
        """
        path = os.path.normpath(path)
        
        if not os.path.exists(path):
            raise FileNotFoundError(f"Path not found: {path}")
        
        try:
            os.startfile(path)
            return {'status': 'ok', 'path': path}
        except Exception as e:
            raise RuntimeError(f"Failed to open file: {e}")

    def get_autocomplete_suggestions(self, query: str, cwd: str) -> dict:
        """
        Get autocomplete suggestions for command input.
        
        Args:
            query: Partial command string
            cwd: Current working directory
        
        Returns:
            {'suggestions': list[str]}
        """
        import re
        
        cwd = os.path.normpath(cwd)
        if not os.path.isdir(cwd):
            return {'suggestions': []}
        
        # Split query into parts
        parts = re.split(r'\s+', query.strip())
        if len(parts) == 0:
            return {'suggestions': []}
        
        current_word = parts[-1] if parts else ''
        is_first_word = len(parts) == 1
        
        suggestions = []
        
        # For first word, suggest PATH executables
        if is_first_word:
            path_env = os.environ.get('PATH', '')
            path_dirs = path_env.split(os.pathsep)
            
            # Collect all executables from PATH directories
            executables = set()
            for path_dir in path_dirs:
                if not os.path.isdir(path_dir):
                    continue
                try:
                    for item in os.listdir(path_dir):
                        item_path = os.path.join(path_dir, item)
                        if os.path.isfile(item_path):
                            # Check if it's executable
                            name_lower = item.lower()
                            if name_lower.endswith(('.exe', '.cmd', '.bat', '.com')):
                                executables.add(item)
                except (OSError, PermissionError):
                    continue
            
            # Filter by current word
            if current_word:
                current_lower = current_word.lower()
                suggestions.extend([
                    exe for exe in sorted(executables)
                    if exe.lower().startswith(current_lower)
                ])
            else:
                suggestions.extend(sorted(executables))
        
        # For all positions, suggest files in current directory
        try:
            for item in os.listdir(cwd):
                item_lower = item.lower()
                if current_word:
                    if item_lower.startswith(current_word.lower()):
                        suggestions.append(item)
                else:
                    suggestions.append(item)
        except (OSError, PermissionError):
            pass
        
        # Remove duplicates and sort
        suggestions = sorted(set(suggestions), key=str.lower)
        
        return {'suggestions': suggestions[:50]}  # Limit to 50 suggestions
