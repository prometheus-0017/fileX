"""
Icon Service - Extract file/folder/drive icons using Windows Shell32 API.
Pure Python, no Flask/webview dependencies. Testable independently.
"""
import os
import io
import base64
import ctypes
import ctypes.wintypes
from functools import lru_cache
from typing import Optional


# Windows Shell32 constants
SHGFI_ICON = 0x100
SHGFI_LARGEICON = 0x0
SHGFI_SMALLICON = 0x1
SHGFI_SHELLICONSIZE = 0x4
SHGFI_TYPENAME = 0x400
SHGFI_SYSICONINDEX = 0x4000
SHGFI_USEFILEATTRIBUTES = 0x10

# Icon sizes
ICON_SIZES = {
    'small': 16,
    'medium': 32,
    'large': 48,
    'extra_large': 256,
}


class SHFILEINFOW(ctypes.Structure):
    """Windows SHFILEINFOW structure."""
    _fields_ = [
        ("hIcon", ctypes.wintypes.HICON),
        ("iIcon", ctypes.c_int),
        ("dwAttributes", ctypes.wintypes.DWORD),
        ("szDisplayName", ctypes.c_wchar * 260),
        ("szTypeName", ctypes.c_wchar * 80),
    ]


class IconService:
    """Extract file system icons using Windows Shell API."""

    def __init__(self, cache_size: int = 1024):
        """Initialize with LRU cache."""
        self._cache_size = cache_size
        # Use method-level caching
        self._get_icon_cached = lru_cache(maxsize=cache_size)(self._extract_icon)

    def get_file_icon(self, path: str, size: str = 'medium') -> Optional[str]:
        """
        Get file icon as base64 PNG.
        
        Args:
            path: File path
            size: 'small' (16), 'medium' (32), 'large' (48), 'extra_large' (256)
        
        Returns:
            Base64 encoded PNG string, or None if failed
        """
        path = os.path.normpath(path)
        pixel_size = ICON_SIZES.get(size, 32)
        return self._get_icon_cached(path, pixel_size)

    def get_folder_icon(self, size: str = 'medium') -> Optional[str]:
        """Get folder icon as base64 PNG."""
        # Use a dummy path with directory attribute
        return self._get_icon_cached('__folder__', ICON_SIZES.get(size, 32))

    def get_drive_icon(self, path: str, size: str = 'medium') -> Optional[str]:
        """Get drive icon as base64 PNG."""
        path = os.path.normpath(path)
        return self._get_icon_cached(path, ICON_SIZES.get(size, 32))

    def _extract_icon(self, path: str, pixel_size: int) -> Optional[str]:
        """
        Extract icon from Windows Shell and return as base64 PNG.
        
        Uses SHGetFileInfo for standard icons and IExtractIcon for large icons.
        """
        try:
            shell32 = ctypes.windll.shell32
            comctl32 = ctypes.windll.comctl32
            
            # Determine flags based on size
            if pixel_size <= 16:
                flags = SHGFI_ICON | SHGFI_SMALLICON
            elif pixel_size <= 32:
                flags = SHGFI_ICON | SHGFI_SHELLICONSIZE
            else:
                flags = SHGFI_ICON | SHGFI_LARGEICON
            
            # Check if path exists
            if os.path.exists(path):
                file_info = SHFILEINFOW()
                result = shell32.SHGetFileInfoW(
                    path, 0, ctypes.byref(file_info),
                    ctypes.sizeof(file_info), flags
                )
            else:
                # For non-existent paths (like __folder__), use attributes
                if path == '__folder__':
                    attrs = 0x10  # FILE_ATTRIBUTE_DIRECTORY
                else:
                    attrs = 0x80  # FILE_ATTRIBUTE_NORMAL
                
                file_info = SHFILEINFOW()
                result = shell32.SHGetFileInfoW(
                    path, attrs, ctypes.byref(file_info),
                    ctypes.sizeof(file_info), flags | SHGFI_USEFILEATTRIBUTES
                )
            
            if not result or not file_info.hIcon:
                return None
            
            # Convert HICON to PNG
            icon_base64 = self._hicon_to_png(file_info.hIcon, pixel_size)
            
            # Destroy the icon to free resources
            user32 = ctypes.windll.user32
            user32.DestroyIcon(file_info.hIcon)
            
            return icon_base64
            
        except Exception as e:
            print(f"[IconService] Error extracting icon for {path}: {e}")
            return None

    def _hicon_to_png(self, hicon: int, size: int) -> str:
        """Convert HICON to base64 PNG."""
        try:
            user32 = ctypes.windll.user32
            gdi32 = ctypes.windll.gdi32
            
            # Get icon dimensions
            class ICONINFO(ctypes.Structure):
                pass
            
            # Create compatible DC
            hdc_screen = user32.GetDC(0)
            hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
            
            # Create bitmap
            class BITMAPINFOHEADER(ctypes.Structure):
                _fields_ = [
                    ("biSize", ctypes.wintypes.DWORD),
                    ("biWidth", ctypes.c_long),
                    ("biHeight", ctypes.c_long),
                    ("biPlanes", ctypes.wintypes.WORD),
                    ("biBitCount", ctypes.wintypes.WORD),
                    ("biCompression", ctypes.wintypes.DWORD),
                    ("biSizeImage", ctypes.wintypes.DWORD),
                    ("biXPelsPerMeter", ctypes.c_long),
                    ("biYPelsPerMeter", ctypes.c_long),
                    ("biClrUsed", ctypes.wintypes.DWORD),
                    ("biClrImportant", ctypes.wintypes.DWORD),
                ]
            
            bmi = BITMAPINFOHEADER()
            bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.biWidth = size
            bmi.biHeight = -size  # Top-down
            bmi.biPlanes = 1
            bmi.biBitCount = 32
            bmi.biCompression = 0  # BI_RGB
            
            # Create DIB section
            pv_bits = ctypes.c_void_p()
            hbitmap = gdi32.CreateDIBSection(
                hdc_mem, ctypes.byref(bmi), 0,
                ctypes.byref(pv_bits), 0, 0
            )
            
            if not hbitmap:
                gdi32.DeleteDC(hdc_mem)
                user32.ReleaseDC(0, hdc_screen)
                return None
            
            # Select bitmap into DC
            old_bitmap = gdi32.SelectObject(hdc_mem, hbitmap)
            
            # Draw icon
            user32.DrawIconEx(
                hdc_mem, 0, 0, hicon, size, size, 0, 0, 0x0003  # DI_NORMAL
            )
            
            # Read pixel data
            buffer_size = size * size * 4
            buffer = (ctypes.c_byte * buffer_size)()
            ctypes.memmove(buffer, pv_bits, buffer_size)
            
            # Cleanup
            gdi32.SelectObject(hdc_mem, old_bitmap)
            gdi32.DeleteObject(hbitmap)
            gdi32.DeleteDC(hdc_mem)
            user32.ReleaseDC(0, hdc_screen)
            
            # Convert to PNG using PIL
            return self._pixels_to_png(buffer, size)
            
        except Exception as e:
            print(f"[IconService] Error converting HICON to PNG: {e}")
            return None

    def _pixels_to_png(self, buffer, size: int) -> str:
        """Convert pixel buffer to base64 PNG."""
        try:
            from PIL import Image
            
            # Create image from buffer (BGRA format)
            img = Image.frombytes('RGBA', (size, size), bytes(buffer), 'raw', 'BGRA', 0, 1)
            
            # Convert to PNG
            png_buffer = io.BytesIO()
            img.save(png_buffer, format='PNG')
            png_data = png_buffer.getvalue()
            
            return base64.b64encode(png_data).decode('utf-8')
            
        except ImportError:
            # Fallback: return raw BMP data as base64
            # This is less efficient but doesn't require PIL
            return self._pixels_to_bmp_base64(buffer, size)

    def _pixels_to_bmp_base64(self, buffer, size: int) -> str:
        """Fallback: convert pixels to BMP base64 (no PIL required)."""
        # Create minimal BMP file
        header_size = 14 + 40  # BMP header + DIB header
        pixel_data_size = size * size * 4
        file_size = header_size + pixel_data_size
        
        bmp = bytearray()
        # BMP header
        bmp.extend(b'BM')
        bmp.extend(file_size.to_bytes(4, 'little'))
        bmp.extend(b'\x00\x00\x00\x00')
        bmp.extend(header_size.to_bytes(4, 'little'))
        
        # DIB header (BITMAPINFOHEADER)
        bmp.extend(40 .to_bytes(4, 'little'))  # header size
        bmp.extend(size.to_bytes(4, 'little'))  # width
        bmp.extend((-size).to_bytes(4, 'little', signed=True))  # height (top-down)
        bmp.extend((1).to_bytes(2, 'little'))  # planes
        bmp.extend((32).to_bytes(2, 'little'))  # bit count
        bmp.extend(b'\x00' * 24)  # rest of header
        
        # Pixel data
        bmp.extend(bytes(buffer))
        
        return base64.b64encode(bytes(bmp)).decode('utf-8')
