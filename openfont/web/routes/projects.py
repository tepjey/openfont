"""Project CRUD, selection, export, and import routes."""
import io

from flask import Blueprint, jsonify, request, send_file

from ..helpers import err


def create_projects_bp(pm) -> Blueprint:
    bp = Blueprint("projects", __name__)

    @bp.get("/api/projects")
    def list_projects():
        return jsonify(projects=pm.list_projects(), active=pm.active_slug)

    @bp.post("/api/projects")
    def create_project():
        body = request.get_json(silent=True) or {}
        return jsonify(pm.create(str(body.get("name", "")))), 201

    @bp.patch("/api/projects/<slug>")
    def rename_project(slug):
        body = request.get_json(silent=True) or {}
        try:
            return jsonify(pm.rename(slug, str(body.get("name", ""))))
        except ValueError as e:
            return err(str(e))

    @bp.post("/api/projects/<slug>/duplicate")
    def duplicate_project(slug):
        body = request.get_json(silent=True) or {}
        return jsonify(pm.duplicate(slug, body.get("name"))), 201

    @bp.delete("/api/projects/<slug>")
    def delete_project(slug):
        pm.delete(slug)
        return jsonify(ok=True, active=pm.active_slug)

    @bp.post("/api/projects/<slug>/select")
    def select_project(slug):
        return jsonify(pm.select(slug))

    @bp.get("/api/projects/<slug>/export")
    def export_project(slug):
        filename, payload = pm.export_zip(slug)
        return send_file(io.BytesIO(payload), mimetype="application/zip",
                         as_attachment=True, download_name=filename)

    @bp.post("/api/projects/import")
    def import_project():
        f = request.files.get("file")
        if not f:
            return err("No archive uploaded.")
        try:
            return jsonify(pm.import_zip(f.read(), request.form.get("name"))), 201
        except ValueError as e:
            return err(str(e))

    return bp
