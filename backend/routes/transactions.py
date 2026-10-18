from flask import Blueprint, jsonify, request

from errors import APIError, NotFoundError, ConflictError, UnprocessableError
from services.transaction_service import (
    get_all_transactions,
    get_transaction_by_id,
    create_transaction,
)

transactions_bp = Blueprint("transactions", __name__)

_ALLOWED_TYPES = {"DEBIT"}          # CREDIT requires a different flow (Step 3+)


# ---------------------------------------------------------------------------
# GET /api/transactions
# ---------------------------------------------------------------------------
@transactions_bp.get("/api/transactions")
def list_transactions():
    transactions = get_all_transactions()
    return jsonify({"status": "ok", "data": transactions}), 200


# ---------------------------------------------------------------------------
# GET /api/transactions/<id>
# ---------------------------------------------------------------------------
@transactions_bp.get("/api/transactions/<int:transaction_id>")
def get_transaction(transaction_id):
    transaction = get_transaction_by_id(transaction_id)
    if transaction is None:
        return jsonify({"status": "error", "message": "Transaction not found"}), 404
    return jsonify({"status": "ok", "data": transaction}), 200


# ---------------------------------------------------------------------------
# POST /api/transactions
# ---------------------------------------------------------------------------
@transactions_bp.post("/api/transactions")
def post_transaction():
    body = request.get_json(silent=True)
    if not body:
        return (
            jsonify({"status": "error", "message": "Request body must be JSON"}),
            400,
        )

    # ── Field validation ────────────────────────────────────────────────────
    field_errors = {}

    wallet_id = body.get("wallet_id")
    if wallet_id is None:
        field_errors["wallet_id"] = "required"
    elif not isinstance(wallet_id, int) or wallet_id <= 0:
        field_errors["wallet_id"] = "must be a positive integer"

    amount = body.get("amount")
    if amount is None:
        field_errors["amount"] = "required"
    elif not isinstance(amount, (int, float)) or amount <= 0:
        field_errors["amount"] = "must be a positive number"

    idempotency_key = body.get("idempotency_key")
    if not idempotency_key:
        field_errors["idempotency_key"] = "required"
    elif not isinstance(idempotency_key, str) or len(idempotency_key) > 255:
        field_errors["idempotency_key"] = "must be a non-empty string (max 255 chars)"

    transaction_type = str(body.get("transaction_type", "DEBIT")).upper()
    if transaction_type not in _ALLOWED_TYPES:
        field_errors["transaction_type"] = f"must be one of: {', '.join(_ALLOWED_TYPES)}"

    description = body.get("description", "")
    if not isinstance(description, str):
        field_errors["description"] = "must be a string"

    if field_errors:
        return (
            jsonify({
                "status": "error",
                "message": "Validation failed",
                "errors": field_errors,
            }),
            400,
        )

    # ── Business logic (service layer) ──────────────────────────────────────
    try:
        result = create_transaction(
            wallet_id=int(wallet_id),
            amount=float(amount),
            description=str(description).strip(),
            idempotency_key=str(idempotency_key).strip(),
            transaction_type=transaction_type,
        )
    except NotFoundError as exc:
        return jsonify({"status": "error", "message": exc.message}), 404
    except ConflictError as exc:
        return jsonify({"status": "error", "message": exc.message}), 409
    except UnprocessableError as exc:
        return jsonify({"status": "error", "message": exc.message}), 422
    except APIError as exc:
        return jsonify({"status": "error", "message": exc.message}), 500
    except Exception:
        # Last-resort catch — never expose internals
        return (
            jsonify({
                "status": "error",
                "message": "An unexpected error occurred",
            }),
            500,
        )

    # 200 = idempotent replay, 201 = newly created
    http_status = 200 if result["idempotent"] else 201
    return jsonify({"status": "ok", "data": result}), http_status
