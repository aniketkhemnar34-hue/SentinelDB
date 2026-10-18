from flask import Blueprint, jsonify, request

from errors import APIError, NotFoundError, ConflictError, UnprocessableError, ValidationError
from services.approval_service import (
    get_all_approvals,
    get_approval_by_id,
    submit_for_approval,
    decide_approval,
)

approvals_bp = Blueprint("approvals", __name__)


# ---------------------------------------------------------------------------
# GET /api/approvals[?pending=true]
# ---------------------------------------------------------------------------
@approvals_bp.get("/api/approvals")
def list_approvals():
    pending_only = request.args.get("pending", "").lower() in ("1", "true", "yes")
    approvals = get_all_approvals(pending_only=pending_only)
    return jsonify({"status": "ok", "data": approvals}), 200


# ---------------------------------------------------------------------------
# GET /api/approvals/<id>
# ---------------------------------------------------------------------------
@approvals_bp.get("/api/approvals/<int:approval_id>")
def get_approval(approval_id):
    approval = get_approval_by_id(approval_id)
    if approval is None:
        return jsonify({"status": "error", "message": "Approval not found"}), 404
    return jsonify({"status": "ok", "data": approval}), 200


# ---------------------------------------------------------------------------
# POST /api/approvals  — submit a transaction for human approval
# ---------------------------------------------------------------------------
@approvals_bp.post("/api/approvals")
def post_approval():
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"status": "error", "message": "Request body must be JSON"}), 400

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

    requested_by_user_id = body.get("requested_by_user_id")
    if requested_by_user_id is None:
        field_errors["requested_by_user_id"] = "required"
    elif not isinstance(requested_by_user_id, int) or requested_by_user_id <= 0:
        field_errors["requested_by_user_id"] = "must be a positive integer"

    idempotency_key = body.get("idempotency_key")
    if not idempotency_key:
        field_errors["idempotency_key"] = "required"
    elif not isinstance(idempotency_key, str) or len(idempotency_key) > 255:
        field_errors["idempotency_key"] = "must be a non-empty string (max 255 chars)"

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

    try:
        result = submit_for_approval(
            wallet_id=int(wallet_id),
            amount=float(amount),
            description=str(description).strip(),
            requested_by_user_id=int(requested_by_user_id),
            idempotency_key=str(idempotency_key).strip(),
        )
    except NotFoundError as exc:
        return jsonify({"status": "error", "message": exc.message}), 404
    except ConflictError as exc:
        return jsonify({"status": "error", "message": exc.message}), 409
    except APIError as exc:
        return jsonify({"status": "error", "message": exc.message}), 500
    except Exception:
        return jsonify({"status": "error", "message": "An unexpected error occurred"}), 500

    http_status = 200 if result.get("idempotent") else 201
    return jsonify({"status": "ok", "data": result}), http_status


# ---------------------------------------------------------------------------
# PATCH /api/approvals/<id>  — approve or reject
# ---------------------------------------------------------------------------
@approvals_bp.patch("/api/approvals/<int:approval_id>")
def patch_approval(approval_id):
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"status": "error", "message": "Request body must be JSON"}), 400

    field_errors = {}

    decision = str(body.get("decision", "")).upper()
    if not decision:
        field_errors["decision"] = "required"
    elif decision not in ("APPROVED", "REJECTED"):
        field_errors["decision"] = "must be APPROVED or REJECTED"

    comments = body.get("comments", "")
    if not isinstance(comments, str):
        field_errors["comments"] = "must be a string"

    if field_errors:
        return (
            jsonify({
                "status": "error",
                "message": "Validation failed",
                "errors": field_errors,
            }),
            400,
        )

    try:
        result = decide_approval(
            approval_id=approval_id,
            decision=decision,
            comments=str(comments).strip(),
        )
    except ValidationError as exc:
        return jsonify({"status": "error", "message": exc.message}), 400
    except NotFoundError as exc:
        return jsonify({"status": "error", "message": exc.message}), 404
    except ConflictError as exc:
        return jsonify({"status": "error", "message": exc.message}), 409
    except UnprocessableError as exc:
        return jsonify({"status": "error", "message": exc.message}), 422
    except APIError as exc:
        return jsonify({"status": "error", "message": exc.message}), 500
    except Exception:
        return jsonify({"status": "error", "message": "An unexpected error occurred"}), 500

    return jsonify({"status": "ok", "data": result}), 200
