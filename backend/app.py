"""
FileX - Windows File Manager
Main entry point: Flask app factory + pywebview startup
"""
import os
import sys
import threading
import time
import webview

from flask import Flask
from flask_cors import CORS

# Add backend to path
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from api.files import files_bp
from api.system import system_bp
from api.shell import shell_bp
from services.window_manager import WindowManager
from hotkey.tray_icon import TrayIcon


def create_app() -> Flask:
    """Flask application factory."""
    app = Flask(__name__)
    app.config['SECRET_KEY'] = 'filex-dev-key'
    
    # Enable CORS for development
    CORS(app)
    
    # Register blueprints
    app.register_blueprint(files_bp, url_prefix='/api')
    app.register_blueprint(system_bp, url_prefix='/api')
    app.register_blueprint(shell_bp, url_prefix='/api')
    
    # Desktop API (inline for simplicity)
    from services.desktop_service import DesktopService, get_default_desktop_folder, GRID_COLS, GRID_ROWS
    desktop_svc = DesktopService()
    
    @app.route('/api/desktops', methods=['GET'])
    def list_desktops():
        from flask import jsonify
        desktops = desktop_svc.get_all_desktops()
        return jsonify(desktops)
    
    @app.route('/api/desktop/current', methods=['GET'])
    def get_current_desktop():
        from flask import jsonify
        folder = desktop_svc.get_current_desktop()
        return jsonify({'folder': folder})
    
    @app.route('/api/desktop/current', methods=['PUT'])
    def set_current_desktop():
        from flask import request, jsonify
        data = request.get_json()
        folder = data.get('folder')
        if not folder:
            return jsonify({'error': 'folder is required'}), 400
        result = desktop_svc.set_current_desktop(folder)
        return jsonify(result)

    # --- Specific routes MUST be registered before the <path:folder> catch-all ---
    @app.route('/api/desktop/default-folder', methods=['GET'])
    def get_default_desktop_folder_api():
        from flask import jsonify
        return jsonify({'folder': get_default_desktop_folder()})

    @app.route('/api/desktop/grid', methods=['GET'])
    def get_grid_config():
        from flask import jsonify
        return jsonify({'cols': GRID_COLS, 'rows': GRID_ROWS})

    @app.route('/api/desktop/clone', methods=['POST'])
    def clone_desktop():
        from flask import request, jsonify
        data = request.get_json()
        source = data.get('source', '')
        target = data.get('target', '')
        name = data.get('name', None)
        if not source or not target:
            return jsonify({'error': 'source and target are required'}), 400
        try:
            result = desktop_svc.clone_desktop(source, target, name)
            return jsonify(result)
        except FileNotFoundError as e:
            return jsonify({'error': str(e)}), 404
        except FileExistsError as e:
            return jsonify({'error': str(e)}), 409
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @app.route('/api/desktop/sync', methods=['POST'])
    def sync_desktop():
        """同步当前桌面布局与 Windows 桌面。"""
        from flask import request, jsonify
        data = request.get_json() or {}
        folder = data.get('folder', '')
        cell_w = int(data.get('cell_w', 80))
        cell_h = int(data.get('cell_h', 90))
        if not folder:
            folder = desktop_svc.get_current_desktop()
        if not folder:
            return jsonify({'error': 'no current desktop set'}), 400
        try:
            result = desktop_svc.sync_with_windows_desktop(folder, cell_w=cell_w, cell_h=cell_h)
            return jsonify(result)
        except RuntimeError as e:
            return jsonify({'error': str(e)}), 500
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    @app.route('/api/desktop/snap', methods=['POST'])
    def snap_position():
        """Convert pixel coordinates to grid coordinates with collision resolution.
        
        Body: { folder: str, x: int, y: int, cell_w: int, cell_h: int, exclude_id?: str }
        Returns: { grid_x: int, grid_y: int }
        """
        from flask import request, jsonify
        data = request.get_json() or {}
        folder = data.get('folder', '')
        px = int(data.get('x', 0))
        py = int(data.get('y', 0))
        cell_w = int(data.get('cell_w', 80))
        cell_h = int(data.get('cell_h', 90))
        exclude_id = data.get('exclude_id')

        if not folder:
            folder = desktop_svc.get_current_desktop()
        if not folder:
            return jsonify({'error': 'no folder provided'}), 400

        # Build occupied set from current layout, excluding the dragged item
        layout = desktop_svc._desktops.get(desktop_svc._normalize_folder(folder), {})
        occupied = set()
        for item in layout.get('items', []):
            item_id = item.get('path', '')
            if item_id != exclude_id:
                gx = item.get('grid_x', -1)
                gy = item.get('grid_y', -1)
                if gx >= 0 and gy >= 0:
                    occupied.add((gx, gy))

        grid_x, grid_y = desktop_svc.snap_position(px, py, cell_w, cell_h, occupied)
        return jsonify({'grid_x': grid_x, 'grid_y': grid_y})

    # --- End specific routes ---
    
    @app.route('/api/desktop/<path:folder>', methods=['GET'])
    def get_desktop(folder):
        from flask import request, jsonify
        cell_w = int(request.args.get('cell_w', 80))
        cell_h = int(request.args.get('cell_h', 90))
        layout = desktop_svc.load_layout(folder, cell_w=cell_w, cell_h=cell_h)
        return jsonify(layout)
    
    @app.route('/api/desktop/<path:folder>', methods=['PUT'])
    def save_desktop(folder):
        from flask import request, jsonify
        data = request.get_json()
        result = desktop_svc.save_layout(folder, data)
        return jsonify(result)
    
    @app.route('/api/desktop/<path:folder>', methods=['DELETE'])
    def delete_desktop(folder):
        from flask import jsonify
        try:
            result = desktop_svc.delete_desktop(folder)
            return jsonify(result)
        except FileNotFoundError as e:
            return jsonify({'error': str(e)}), 404
    
    @app.route('/api/desktop/<path:folder>/rename', methods=['PUT'])
    def rename_desktop(folder):
        from flask import request, jsonify
        data = request.get_json()
        name = data.get('name')
        if not name:
            return jsonify({'error': 'name is required'}), 400
        try:
            result = desktop_svc.rename_desktop(folder, name)
            return jsonify(result)
        except FileNotFoundError as e:
            return jsonify({'error': str(e)}), 404
    
    return app


def get_dev_url() -> str:
    """Get the Vite dev server URL for development."""
    return 'http://localhost:15173'


def get_prod_url(app: Flask) -> str:
    """Build frontend and serve from Flask for production."""
    # In production, build the frontend and serve static files
    frontend_dist = os.path.join(os.path.dirname(BACKEND_DIR), 'fileX', 'dist')
    if os.path.exists(frontend_dist):
        app.static_folder = frontend_dist
        return 'file://' + os.path.join(frontend_dist, 'index.html')
    return get_dev_url()


def main():
    """Main entry point."""
    app = create_app()
    
    # Determine mode
    is_dev = os.environ.get('FILEX_DEV', '0') == '1'
    
    if is_dev or True:
        # Development: run Flask in background thread, use Vite dev server
        flask_thread = threading.Thread(
            target=lambda: app.run(host='127.0.0.1', port=6392, debug=False, use_reloader=False),
            daemon=True
        )
        flask_thread.start()
        url = get_dev_url()
        print(f"[FileX] Dev mode: Flask on :6392, Frontend on {url}")
    else:
        # Production: Flask serves built frontend
        url = get_prod_url(app)
        flask_thread = threading.Thread(
            target=lambda: app.run(host='127.0.0.1', port=6392, debug=False, use_reloader=False),
            daemon=True
        )
        flask_thread.start()
    
    # Initialize window manager
    window_mgr = WindowManager(url)
    
    # Create first visible window
    window_mgr.create_window()
    
    # Pre-warm next window for fast opening
    window_mgr.prewarm_next()
    
    # Win+E 热钩子已停用：不再接管 Win 键，Win+E 交回系统资源管理器。
    # 打开 FileX 的唯一入口改为下面的托盘图标双击。

    # 触发路径：托盘图标双击 → show_prewarm_window
    tray = TrayIcon(on_trigger=window_mgr.show_prewarm_window)
    tray.start()

    # Start pywebview event loop on MAIN thread (blocking)
    try:
        webview.start(debug=is_dev)
    finally:
        tray.stop()
        print("[FileX] 已退出。", flush=True)


if __name__ == '__main__':
    main()
