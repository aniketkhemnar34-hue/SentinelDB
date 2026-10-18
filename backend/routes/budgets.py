from flask import Blueprint, jsonify
from services.budget_service import get_all_budgets

budgets_bp = Blueprint("budgets", __name__)


@budgets_bp.get("/api/budgets")
def list_budgets():
    budgets = get_all_budgets()
    return jsonify({"status": "ok", "data": budgets}), 200
