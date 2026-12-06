"""Shared Flask route helpers."""
import re

from flask import jsonify, request

STEM = re.compile(r"^[0-9A-F]{4}_v[0-2]$")


def err(msg: str, code: int = 400):
    """Return a JSON error response with the given HTTP status code."""
    return jsonify(error=msg), code


def cur_store(pm):
    """Resolve the active or query-selected project Store."""
    return pm.store(request.args.get("project") or None)
