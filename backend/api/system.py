"""
System API - System information endpoints (drives, icons).
"""
from flask import Blueprint, request, jsonify
from services.file_service import FileService
from services.icon_service import IconService

system_bp = Blueprint('system', __name__)
file_svc = FileService()
icon_svc = IconService()


@system_bp.route('/drives', methods=['GET'])
def get_drives():
    """Get list of system drives."""
    try:
        drives = file_svc.get_drives()
        return jsonify(drives)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@system_bp.route('/icon', methods=['GET'])
def get_icon():
    """Get file/folder/drive icon as base64 PNG."""
    path = request.args.get('path', '')
    size = request.args.get('size', 'medium')
    icon_type = request.args.get('type', 'file')  # file, folder, drive
    
    if not path and icon_type != 'folder':
        return jsonify({'error': 'path is required'}), 400
    
    try:
        if icon_type == 'folder':
            icon_data = icon_svc.get_folder_icon(size)
        elif icon_type == 'drive':
            icon_data = icon_svc.get_drive_icon(path, size)
        else:
            icon_data = icon_svc.get_file_icon(path, size)
        
        if icon_data:
            return jsonify({'icon': icon_data, 'format': 'png'})
        else:
            return jsonify({'error': 'Failed to extract icon'}), 500
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@system_bp.route('/icons/batch', methods=['POST'])
def get_icons_batch():
    """Get icons for multiple files in one request.
    
    Body: { paths: [{path, type}], size: 'small'|'medium'|'large' }
    Returns: { icons: { path: base64_png_or_null } }
    """
    data = request.get_json()
    items = data.get('paths', [])
    size = data.get('size', 'small')
    
    if not items:
        return jsonify({'icons': {}})
    
    result = {}
    for item in items:
        path = item.get('path', '')
        icon_type = item.get('type', 'file')
        if not path:
            continue
        try:
            if icon_type == 'folder':
                icon_data = icon_svc.get_folder_icon(size)
            elif icon_type == 'drive':
                icon_data = icon_svc.get_drive_icon(path, size)
            else:
                icon_data = icon_svc.get_file_icon(path, size)
            result[path] = icon_data
        except Exception:
            result[path] = None
    
    return jsonify({'icons': result})
