"""Flask application factory and CLI entrypoint for OpenFont."""
import argparse
import os
import threading
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, request, send_file

from ..config import LOCAL_HOSTS, Settings, load_dotenv
from ..projects import ProjectManager
from .helpers import err
from .routes.explore import create_explore_bp
from .routes.lab import create_lab_bp
from .routes.notes import create_notes_bp
from .routes.projects import create_projects_bp

ROOT_DIR = Path(__file__).resolve().parents[2]
CSP = ("default-src 'self'; img-src 'self' blob: data:; font-src 'self' blob: data:; "
       "style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; "
       "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


def create_app(data_dir: Path, allowed_hosts: frozenset[str] = LOCAL_HOSTS, max_upload_mb: int = 40) -> Flask:
    """Build and configure the OpenFont Flask application."""
    app = Flask(__name__, static_folder=str(ROOT_DIR / "static"), static_url_path="/static")
    app.config["MAX_CONTENT_LENGTH"] = max_upload_mb * 1024 * 1024
    pm = ProjectManager(data_dir)
    any_host = "*" in allowed_hosts

    @app.errorhandler(KeyError)
    def missing_project(e):
        return err(str(e).strip("'"), 404)

    @app.before_request
    def local_only():
        if any_host:
            return None
        if urlsplit(f"//{request.host}").hostname not in allowed_hosts:
            return err("Forbidden", 403)
        origin = request.headers.get("Origin")
        if origin and urlsplit(origin).hostname not in allowed_hosts:
            return err("Forbidden", 403)

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("Content-Security-Policy", CSP)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        return resp

    @app.errorhandler(413)
    def too_large(_e):
        return err(f"That file is over {max_upload_mb} MB. Resize it and try again.", 413)

    @app.get("/")
    def index():
        return send_file(ROOT_DIR / "static" / "index.html")

    app.register_blueprint(create_projects_bp(pm))
    app.register_blueprint(create_lab_bp(pm))
    app.register_blueprint(create_explore_bp(pm, ROOT_DIR, data_dir))
    app.register_blueprint(create_notes_bp(pm))

    return app


def main(argv=None):
    """CLI entrypoint for launching the OpenFont local server."""
    load_dotenv(ROOT_DIR / ".env")
    s = Settings.from_env(ROOT_DIR)
    p = argparse.ArgumentParser(prog="openfont", description="OpenFont: handwriting & AI font studio.")
    p.add_argument("--host", default=s.host, help=f"interface to listen on (default {s.host})")
    p.add_argument("--port", type=int, default=s.port, help=f"port (default {s.port})")
    p.add_argument("--data-dir", type=Path, default=s.data_dir, help="where projects are stored")
    p.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    p.add_argument("--dev", action="store_true", help="Flask debug server with auto-reload")
    a = p.parse_args(argv)

    app = create_app(a.data_dir, s.allowed_hosts, s.max_upload_mb)
    shown = "127.0.0.1" if a.host in ("0.0.0.0", "::") else a.host
    url = f"http://{shown}:{a.port}"
    reloader_child = os.environ.get("WERKZEUG_RUN_MAIN") == "true"
    if not reloader_child:
        print(f"OpenFont is running at {url}  (press Ctrl+C to stop)")
        if a.host not in LOCAL_HOSTS:
            print(f"Note: listening on {a.host}, so other devices on your network can reach it "
                  f"if ALLOWED_HOSTS permits. Only do this on networks you trust.")
        if s.open_browser and not a.no_browser:
            threading.Timer(1.0, webbrowser.open, [url]).start()
    if a.dev:
        app.run(host=a.host, port=a.port, debug=True)
    else:
        from waitress import serve
        serve(app, host=a.host, port=a.port, threads=8, _quiet=True)
