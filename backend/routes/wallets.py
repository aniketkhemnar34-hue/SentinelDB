from flask import Blueprint, jsonify
from services.wallet_service import get_all_wallets, get_wallet_by_id

wallets_bp = Blueprint("wallets", __name__)


@wallets_bp.get("/api/wallets")
def list_wallets():
    wallets = get_all_wallets()
    return jsonify({"status": "ok", "data": wallets}), 200


@wallets_bp.get("/api/wallets/<int:wallet_id>")
def get_wallet(wallet_id):
    wallet = get_wallet_by_id(wallet_id)
    if wallet is None:
        return jsonify({"status": "error", "message": "Wallet not found"}), 404
    return jsonify({"status": "ok", "data": wallet}), 200
