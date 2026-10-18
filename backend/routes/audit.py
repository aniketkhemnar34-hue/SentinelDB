from flask import Blueprint, jsonify, request

from services.audit_service import get_audit_logs

audit_bp = Blueprint("audit", __name__)


# ---------------------------------------------------------------------------
# GET /api/audit[?limit=N]
# ---------------------------------------------------------------------------
@audit_bp.get("/api/audit")
def list_audit():
    try:
        limit = int(request.args.get("limit", 100))
    except ValueError:
        return jsonify({"status": "error", "message": "limit must be an integer"}), 400

    logs = get_audit_logs(limit=limit)
    return jsonify({"status": "ok", "data": logs}), 200
