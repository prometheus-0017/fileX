"""
Shell API - Command execution and native dialogs.
"""
from flask import Blueprint, request, jsonify
from services.shell_service import ShellService

shell_bp = Blueprint('shell', __name__)
shell_svc = ShellService()


@shell_bp.route('/shell/exec', methods=['POST'])
def exec_command():
    """Execute a command in the specified working directory."""
    data = request.get_json()
    cmd = data.get('cmd', '')
    cwd = data.get('cwd', '')
    
    if not cmd:
        return jsonify({'error': 'cmd is required'}), 400
    
    if not cwd:
        return jsonify({'error': 'cwd is required'}), 400
    
    try:
        result = shell_svc.execute_command(cmd, cwd)
        return jsonify(result)
    except NotADirectoryError as e:
        return jsonify({'error': str(e)}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@shell_bp.route('/shell/properties', methods=['POST'])
def show_properties():
    """Show Windows native file properties dialog (Alt+Enter)."""
    data = request.get_json()
    path = data.get('path', '')
    
    if not path:
        return jsonify({'error': 'path is required'}), 400
    
    try:
        result = shell_svc.show_properties(path)
        return jsonify(result)
    except FileNotFoundError as e:
        return jsonify({'error': str(e)}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@shell_bp.route('/shell/open', methods=['POST'])
def open_file():
    """Open a file with its default application."""
    data = request.get_json()
    path = data.get('path', '')
    
    if not path:
        return jsonify({'error': 'path is required'}), 400
    
    try:
        result = shell_svc.open_file(path)
        return jsonify(result)
    except FileNotFoundError as e:
        return jsonify({'error': str(e)}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@shell_bp.route('/shell/autocomplete', methods=['POST'])
def autocomplete():
    """Get autocomplete suggestions for command input."""
    data = request.get_json()
    query = data.get('query', '')
    cwd = data.get('cwd', '')
    
    if not cwd:
        return jsonify({'error': 'cwd is required'}), 400
    
    try:
        result = shell_svc.get_autocomplete_suggestions(query, cwd)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@shell_bp.route('/shell/check-path', methods=['POST'])
def check_path():
    """Check if a path is a valid directory."""
    import os
    data = request.get_json()
    path = data.get('path', '')
    
    if not path:
        return jsonify({'isDir': False})
    
    try:
        normalized = os.path.normpath(path)
        is_dir = os.path.isdir(normalized)
        return jsonify({'isDir': is_dir, 'normalized': normalized})
    except Exception:
        return jsonify({'isDir': False})
