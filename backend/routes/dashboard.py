from flask import Blueprint, jsonify
from services.dashboard_service import get_dashboard

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.get("/api/dashboard")
def dashboard():
    summary = get_dashboard()
    return jsonify({"status": "ok", "data": summary}), 200
