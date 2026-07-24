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
        Execute a command in the specified working directory.
        
        The command is launched as a detached process.
        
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
            # Use shell=True to support shell syntax (pipes, redirects, etc.)
            process = subprocess.Popen(
                cmd,
                cwd=cwd,
                shell=True,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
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
