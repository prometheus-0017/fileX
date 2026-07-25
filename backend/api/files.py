"""
Files API - File operations endpoints.
Thin wrapper over file_service.
"""
from flask import Blueprint, request, jsonify
from services.file_service import FileService

files_bp = Blueprint('files', __name__)
file_svc = FileService()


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
