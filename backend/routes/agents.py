from flask import Blueprint, jsonify
from services.agent_service import get_all_agents, get_agent_by_id

agents_bp = Blueprint("agents", __name__)


@agents_bp.get("/api/agents")
def list_agents():
    agents = get_all_agents()
    return jsonify({"status": "ok", "data": agents}), 200


@agents_bp.get("/api/agents/<int:agent_id>")
def get_agent(agent_id):
    agent = get_agent_by_id(agent_id)
    if agent is None:
        return jsonify({"status": "error", "message": "Agent not found"}), 404
    return jsonify({"status": "ok", "data": agent}), 200
