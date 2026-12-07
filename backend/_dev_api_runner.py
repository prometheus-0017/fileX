"""Dev-only helper: run just the Flask API (no pywebview) for browser debugging.

Usage: python _dev_api_runner.py [port]
Stubs `webview` / `keyboard` so app.py can be imported without native deps.
"""
import sys
import types

# Stub native-only modules that app.py imports at top level but create_app() doesn't need.
for _name in ("webview", "keyboard"):
    if _name not in sys.modules:
        try:
            __import__(_name)
        except Exception:
            sys.modules[_name] = types.ModuleType(_name)

from app import create_app  # noqa: E402

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5099
    app = create_app()
    print(f"[dev-api] serving on http://127.0.0.1:{port}", flush=True)
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)
