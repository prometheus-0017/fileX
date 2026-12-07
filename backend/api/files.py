"""
Files API - File operations endpoints.
Thin wrapper over file_service.
"""
from flask import Blueprint, request, jsonify
from services.file_service import FileService
from services.clipboard_service import ClipboardService, ClipboardUnavailable

files_bp = Blueprint('files', __name__)
file_svc = FileService()
clipboard_svc = ClipboardService()


@files_bp.route('/files', methods=['GET'])
def list_files():
    """List directory contents with sorting, filtering and folder aggregation."""
    path = request.args.get('path', '')
    sort_by = request.args.get('sort_by', 'name')
    sort_order = request.args.get('sort_order', 'asc')
    folders_first = request.args.get('folders_first', 'true').lower() == 'true'
    filter_text = request.args.get('filter', None)
    
    if not path:
        return jsonify({'error': 'path is required'}), 400
    
    try:
        result = file_svc.list_directory(path, sort_by, sort_order, folders_first, filter_text)
        return jsonify(result)
    except FileNotFoundError as e:
        return jsonify({'error': str(e)}), 404
    except PermissionError as e:
        return jsonify({'error': str(e)}), 403
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@files_bp.route('/files/info', methods=['GET'])
def file_info():
    """Get file info."""
    path = request.args.get('path', '')
    
    if not path:
        return jsonify({'error': 'path is required'}), 400
    
    try:
        result = file_svc.get_file_info(path)
        return jsonify(result)
    except FileNotFoundError as e:
        return jsonify({'error': str(e)}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@files_bp.route('/files/copy', methods=['POST'])
def copy_files():
    """Copy files to destination."""
    data = request.get_json()
    src_list = data.get('sources', [])
    dst = data.get('destination', '')
    
    if not src_list or not dst:
        return jsonify({'error': 'sources and destination are required'}), 400
    
    try:
        result = file_svc.copy(src_list, dst)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@files_bp.route('/files/move', methods=['POST'])
def move_files():
    """Move files to destination."""
    data = request.get_json()
    src_list = data.get('sources', [])
    dst = data.get('destination', '')
    
    if not src_list or not dst:
        return jsonify({'error': 'sources and destination are required'}), 400
    
    try:
        result = file_svc.move(src_list, dst)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@files_bp.route('/files/delete', methods=['POST'])
def delete_files():
    """Delete files (send to recycle bin)."""
    data = request.get_json()
    paths = data.get('paths', [])
    
    if not paths:
        return jsonify({'error': 'paths is required'}), 400
    
    try:
        result = file_svc.delete(paths)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@files_bp.route('/files/rename', methods=['POST'])
def rename_file():
    """Rename a file or folder."""
    data = request.get_json()
    old_path = data.get('path', '')
    new_name = data.get('newName', '')
    
    if not old_path or not new_name:
        return jsonify({'error': 'path and newName are required'}), 400
    
    try:
        result = file_svc.rename(old_path, new_name)
        return jsonify(result)
    except FileExistsError as e:
        return jsonify({'error': str(e)}), 409
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@files_bp.route('/files/mkdir', methods=['POST'])
def make_directory():
    """Create a new folder."""
    data = request.get_json()
    parent = data.get('parent', '')
    name = data.get('name', 'New Folder')
    
    if not parent:
        return jsonify({'error': 'parent is required'}), 400
    
    try:
        result = file_svc.create_folder(parent, name)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@files_bp.route('/files/mkfile', methods=['POST'])
def make_file():
    """Create a new file."""
    data = request.get_json()
    parent = data.get('parent', '')
    name = data.get('name', 'New File.txt')
    content = data.get('content', '')
    
    if not parent:
        return jsonify({'error': 'parent is required'}), 400
    
    try:
        result = file_svc.create_file(parent, name, content)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@files_bp.route('/files/content', methods=['GET'])
def read_file_content():
    """
    读取文本文件内容（右键“编辑”用）。

    超过 1MB 返回 413，前端据此回退到系统默认程序。
    """
    path = request.args.get('path', '')

    if not path:
        return jsonify({'error': 'path is required'}), 400

    try:
        return jsonify(file_svc.read_text(path))
    except FileNotFoundError as e:
        return jsonify({'error': str(e)}), 404
    except IsADirectoryError as e:
        return jsonify({'error': str(e)}), 400
    except PermissionError as e:
        return jsonify({'error': str(e)}), 403
    except ValueError as e:
        return jsonify({'error': str(e)}), 413
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@files_bp.route('/files/content', methods=['PUT'])
def write_file_content():
    """把编辑器里的内容写回原文件。Body: { path, content, encoding? }。"""
    data = request.get_json() or {}
    path = data.get('path', '')
    content = data.get('content', '')
    encoding = data.get('encoding', 'utf-8')

    if not path:
        return jsonify({'error': 'path is required'}), 400

    try:
        return jsonify(file_svc.write_text(path, content, encoding))
    except FileNotFoundError as e:
        return jsonify({'error': str(e)}), 404
    except IsADirectoryError as e:
        return jsonify({'error': str(e)}), 400
    except PermissionError as e:
        return jsonify({'error': str(e)}), 403
    except ValueError as e:
        return jsonify({'error': str(e)}), 413
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ---------------------------------------------------------------------- #
# Clipboard (system CF_HDROP, interoperable with Explorer)
# ---------------------------------------------------------------------- #
@files_bp.route('/files/clipboard', methods=['GET'])
def get_clipboard():
    """读取系统剪贴板里的文件列表；剪贴板被占用时返回 503。"""
    try:
        return jsonify(clipboard_svc.get_state())
    except ClipboardUnavailable as e:
        return jsonify({'error': str(e)}), 503


@files_bp.route('/files/clipboard/copy', methods=['POST'])
def clipboard_copy():
    """把选中的文件以“复制”方式写入系统剪贴板（Ctrl+C）。"""
    return _clipboard_write(clipboard_svc.copy_files)


@files_bp.route('/files/clipboard/cut', methods=['POST'])
def clipboard_cut():
    """把选中的文件以“剪切”方式写入系统剪贴板（Ctrl+X）。"""
    return _clipboard_write(clipboard_svc.cut_files)


def _clipboard_write(write):
    data = request.get_json() or {}
    paths = data.get('paths', [])
    if not paths:
        return jsonify({'error': 'paths is required'}), 400
    try:
        return jsonify(write(paths))
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except ClipboardUnavailable as e:
        return jsonify({'error': str(e)}), 503


@files_bp.route('/files/clipboard', methods=['DELETE'])
def clipboard_clear():
    """清空系统剪贴板。"""
    try:
        return jsonify(clipboard_svc.clear())
    except ClipboardUnavailable as e:
        return jsonify({'error': str(e)}), 503


@files_bp.route('/files/clipboard/paste', methods=['POST'])
def clipboard_paste():
    """
    把系统剪贴板里的文件粘贴到 destination。

    Body: { destination: str, mode?: 'native'|'silent'|'python',
            paths?: [str], operation?: 'copy'|'move' }
    paths/operation 缺省时从剪贴板读取（正常 UI 流程），显式传参便于测试。
    Returns: { result: {...}, clipboard: 粘贴后的剪贴板状态 }
    """
    data = request.get_json() or {}
    destination = data.get('destination', '')
    mode = data.get('mode', 'native')
    paths = data.get('paths')
    operation = data.get('operation')

    if not destination:
        return jsonify({'error': 'destination is required'}), 400

    try:
        if not paths:
            state = clipboard_svc.get_state()
            paths = state['paths']
            # 剪贴板里剪切还是复制由 Preferred DropEffect 决定
            operation = operation or state['operation']
        if not paths or operation == 'none':
            return jsonify({'error': 'clipboard has no files'}), 400

        result = file_svc.paste(paths, operation, destination, mode=mode)
    except (FileNotFoundError, NotADirectoryError) as e:
        return jsonify({'error': str(e)}), 404
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except ClipboardUnavailable as e:
        return jsonify({'error': str(e)}), 503
    except Exception as e:
        return jsonify({'error': str(e)}), 500

    try:
        state = clipboard_svc.get_state()
    except ClipboardUnavailable:
        state = None

    return jsonify({'result': result, 'clipboard': state})
