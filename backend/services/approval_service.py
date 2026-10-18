"""Approval workflow — DB logic only, no HTTP concerns.

Flow
────
  POST /api/approvals          → submit_for_approval()
      Creates a PENDING transaction (no balance change) + APPROVAL record.

  PATCH /api/approvals/<id>    → decide_approval()
      Locks approval + wallet + budget in a single Oracle transaction.
      APPROVED → deducts balance, marks transaction COMPLETED, logs audit.
      REJECTED → marks transaction REJECTED, logs audit.

Rules
─────
  * Bind variables only — no SQL string concatenation.
  * SELECT … FOR UPDATE before every mutation to prevent race conditions.
  * Single commit/rollback boundary per state change.
  * Typed APIError subclasses bubble up; raw DB errors are wrapped.
"""
import oracledb

from db import get_connection
from errors import APIError, NotFoundError, ConflictError, UnprocessableError


# ─────────────────────────────────────────────────────────────────────────────
# Read helpers
# ─────────────────────────────────────────────────────────────────────────────

def _to_iso(val):
    return val.isoformat() if val else None


def get_all_approvals(pending_only: bool = False):
    """Return all approval records, optionally filtered to PENDING only."""
    sql = """
        SELECT
            ap.approval_id,
            ap.transaction_id,
            t.wallet_id,
            t.amount,
            t.transaction_type,
            t.description,
            ap.requested_by_user_id,
            u.full_name   AS requested_by,
            ap.decision,
            ap.requested_at,
            ap.comments
        FROM APPROVALS ap
        JOIN TRANSACTIONS t  ON t.transaction_id      = ap.transaction_id
        LEFT JOIN USERS u    ON u.user_id             = ap.requested_by_user_id
        WHERE (:pending_only = 0 OR ap.decision = 'PENDING')
        ORDER BY ap.requested_at DESC
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, pending_only=1 if pending_only else 0)
            cols = [d[0].lower() for d in cur.description]
            rows = []
            for row in cur.fetchall():
                d = dict(zip(cols, row))
                d["requested_at"] = _to_iso(d.get("requested_at"))
                rows.append(d)
            return rows


def get_approval_by_id(approval_id: int):
    """Return one approval dict, or None if not found."""
    sql = """
        SELECT
            ap.approval_id,
            ap.transaction_id,
            t.wallet_id,
            t.amount,
            t.transaction_type,
            t.description,
            ap.requested_by_user_id,
            u.full_name   AS requested_by,
            ap.decision,
            ap.requested_at,
            ap.comments
        FROM APPROVALS ap
        JOIN TRANSACTIONS t  ON t.transaction_id = ap.transaction_id
        LEFT JOIN USERS u    ON u.user_id        = ap.requested_by_user_id
        WHERE ap.approval_id = :approval_id
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, approval_id=approval_id)
            cols = [d[0].lower() for d in cur.description]
            row = cur.fetchone()
            if not row:
                return None
            d = dict(zip(cols, row))
            d["requested_at"] = _to_iso(d.get("requested_at"))
            return d


# ─────────────────────────────────────────────────────────────────────────────
# Submit a transaction for approval (no balance change yet)
# ─────────────────────────────────────────────────────────────────────────────

def submit_for_approval(
    wallet_id: int,
    amount: float,
    description: str,
    requested_by_user_id: int,
    idempotency_key: str,
) -> dict:
    """
    Create a PENDING transaction + APPROVAL record.
    No wallet balance is touched at this stage.

    Returns { approval_id, transaction_id, status }.
    Raises NotFoundError / ConflictError / APIError.
    """
    with get_connection() as conn:
        conn.autocommit = False
        try:
            with conn.cursor() as cur:

                # ── Idempotency check (read-only) ────────────────────────────
                cur.execute(
                    """SELECT ap.approval_id, ap.transaction_id, ap.decision
                         FROM APPROVALS ap
                         JOIN TRANSACTIONS t
                           ON t.transaction_id = ap.transaction_id
                        WHERE t.idempotency_key = :ikey""",
                    ikey=idempotency_key,
                )
                existing = cur.fetchone()
                if existing:
                    return {
                        "approval_id": int(existing[0]),
                        "transaction_id": int(existing[1]),
                        "status": existing[2],
                        "idempotent": True,
                    }

                # ── Verify wallet exists (non-locking read) ──────────────────
                cur.execute(
                    """SELECT lock_status, agent_id
                         FROM WALLETS
                        WHERE wallet_id = :wid""",
                    wid=wallet_id,
                )
                wallet_row = cur.fetchone()
                if wallet_row is None:
                    raise NotFoundError("Wallet not found")
                lock_status, agent_id = wallet_row
                if lock_status == 1:
                    raise ConflictError("Wallet is locked; cannot submit for approval")

                # ── Insert PENDING transaction (no balance change) ────────────
                txid_var = cur.var(oracledb.NUMBER)
                cur.execute(
                    """INSERT INTO TRANSACTIONS
                               (wallet_id, agent_id, budget_rule_id,
                                transaction_type, amount, status,
                                description, idempotency_key)
                        VALUES (:wid, :aid, NULL,
                                'DEBIT', :amt, 'PENDING',
                                :desc, :ikey)
                        RETURNING transaction_id INTO :txid""",
                    wid=wallet_id,
                    aid=agent_id,
                    amt=amount,
                    desc=description,
                    ikey=idempotency_key,
                    txid=txid_var,
                )
                raw = txid_var.getvalue()
                transaction_id = int(raw[0] if isinstance(raw, (list, tuple)) else raw)

                # ── Insert APPROVAL record ────────────────────────────────────
                apid_var = cur.var(oracledb.NUMBER)
                cur.execute(
                    """INSERT INTO APPROVALS
                               (transaction_id, requested_by_user_id,
                                decision, requested_at, comments)
                        VALUES (:txid, :uid,
                                'PENDING', SYSDATE, NULL)
                        RETURNING approval_id INTO :apid""",
                    txid=transaction_id,
                    uid=requested_by_user_id,
                    apid=apid_var,
                )
                raw_ap = apid_var.getvalue()
                approval_id = int(raw_ap[0] if isinstance(raw_ap, (list, tuple)) else raw_ap)

                # ── Audit: approval requested ─────────────────────────────────
                cur.execute(
                    """INSERT INTO AUDIT_LOGS
                               (actor_agent_id, action,
                                entity_type, entity_id, details)
                        VALUES (:aid, 'APPROVAL_REQUESTED',
                                'APPROVAL', :eid, :det)""",
                    aid=agent_id,
                    eid=approval_id,
                    det=f"Approval requested for amount: {amount:.2f}",
                )

            conn.commit()
            return {
                "approval_id": approval_id,
                "transaction_id": transaction_id,
                "status": "PENDING",
                "idempotent": False,
            }

        except (NotFoundError, ConflictError):
            conn.rollback()
            raise
        except oracledb.DatabaseError:
            conn.rollback()
            raise APIError("A database error occurred while submitting the approval request")
        except Exception:
            conn.rollback()
            raise APIError("An unexpected error occurred")


# ─────────────────────────────────────────────────────────────────────────────
# Approve or reject a pending approval
# ─────────────────────────────────────────────────────────────────────────────

def decide_approval(
    approval_id: int,
    decision: str,
    comments: str = "",
) -> dict:
    """
    Approve or reject a PENDING approval.

    APPROVED path (inside one Oracle transaction, all with FOR UPDATE):
      1. Lock APPROVALS row — verify still PENDING.
      2. Lock WALLETS row   — re-check lock_status and balance.
      3. Lock BUDGET_RULES  — re-check budget limit.
      4. UPDATE TRANSACTIONS  → COMPLETED.
      5. UPDATE WALLETS       → balance -= amount.
      6. UPDATE BUDGET_RULES  → spent_amount += amount (if applicable).
      7. UPDATE APPROVALS     → decision, comments.
      8. INSERT AUDIT_LOGS.
      9. COMMIT.

    REJECTED path (much simpler — no balance touch):
      1. Lock APPROVALS row — verify still PENDING.
      2. UPDATE TRANSACTIONS  → REJECTED.
      3. UPDATE APPROVALS     → decision, comments.
      4. INSERT AUDIT_LOGS.
      5. COMMIT.

    Returns { approval_id, transaction_id, decision }.
    Raises ConflictError if already decided, NotFoundError if missing.
    """
    if decision not in ("APPROVED", "REJECTED"):
        from errors import ValidationError
        raise ValidationError("decision must be APPROVED or REJECTED")

    with get_connection() as conn:
        conn.autocommit = False
        try:
            with conn.cursor() as cur:

                # ── 1. Lock approval row ─────────────────────────────────────
                cur.execute(
                    """SELECT ap.approval_id,
                              ap.transaction_id,
                              ap.decision,
                              t.wallet_id,
                              t.amount,
                              t.agent_id
                         FROM APPROVALS ap
                         JOIN TRANSACTIONS t
                           ON t.transaction_id = ap.transaction_id
                        WHERE ap.approval_id = :apid
                          FOR UPDATE OF ap.decision""",
                    apid=approval_id,
                )
                ap_row = cur.fetchone()
                if ap_row is None:
                    raise NotFoundError("Approval not found")

                _, transaction_id, current_decision, wallet_id, amount, agent_id = ap_row

                # Idempotent replay if already decided
                if current_decision == decision:
                    return {
                        "approval_id": approval_id,
                        "transaction_id": transaction_id,
                        "decision": decision,
                        "idempotent": True,
                    }
                if current_decision != "PENDING":
                    raise ConflictError(
                        f"Approval has already been {current_decision.lower()}"
                    )

                # ── REJECTED path ─────────────────────────────────────────────
                if decision == "REJECTED":
                    cur.execute(
                        """UPDATE TRANSACTIONS
                              SET status = 'REJECTED'
                            WHERE transaction_id = :txid""",
                        txid=transaction_id,
                    )
                    cur.execute(
                        """UPDATE APPROVALS
                              SET decision = 'REJECTED',
                                  comments = :cmt
                            WHERE approval_id = :apid""",
                        cmt=comments or None,
                        apid=approval_id,
                    )
                    cur.execute(
                        """INSERT INTO AUDIT_LOGS
                                   (actor_agent_id, action,
                                    entity_type, entity_id, details)
                            VALUES (:aid, 'APPROVAL_REJECTED',
                                    'APPROVAL', :eid, :det)""",
                        aid=agent_id,
                        eid=approval_id,
                        det=f"Rejected. Comments: {comments or 'none'}",
                    )
                    conn.commit()
                    return {
                        "approval_id": approval_id,
                        "transaction_id": transaction_id,
                        "decision": "REJECTED",
                        "idempotent": False,
                    }

                # ── APPROVED path — re-check wallet and budget with locks ──────

                # 2. Lock wallet
                cur.execute(
                    """SELECT balance, lock_status
                         FROM WALLETS
                        WHERE wallet_id = :wid
                          FOR UPDATE""",
                    wid=wallet_id,
                )
                w_row = cur.fetchone()
                if w_row is None:
                    raise NotFoundError("Wallet no longer exists")
                balance, lock_status = w_row
                if lock_status == 1:
                    raise ConflictError("Wallet was locked after approval was submitted")
                if balance < amount:
                    raise UnprocessableError(
                        "Wallet no longer has sufficient balance for this approval"
                    )

                # 3. Lock budget (if present)
                budget_rule_id = None
                cur.execute(
                    """SELECT budget_rule_id, budget_limit, spent_amount
                         FROM BUDGET_RULES
                        WHERE wallet_id  = :wid
                          AND is_active  = 1
                          AND period_type = 'MONTHLY'
                        ORDER BY budget_rule_id
                        FETCH FIRST 1 ROW ONLY
                          FOR UPDATE""",
                    wid=wallet_id,
                )
                budget_row = cur.fetchone()
                if budget_row:
                    budget_rule_id, budget_limit, spent_amount = budget_row
                    if spent_amount + amount > budget_limit:
                        raise UnprocessableError(
                            "Monthly budget limit would be exceeded by this approval"
                        )

                # 4. Mark transaction COMPLETED, attach budget
                cur.execute(
                    """UPDATE TRANSACTIONS
                          SET status         = 'COMPLETED',
                              budget_rule_id = :brid
                        WHERE transaction_id = :txid""",
                    brid=budget_rule_id,
                    txid=transaction_id,
                )

                # 5. Debit wallet
                cur.execute(
                    """UPDATE WALLETS
                          SET balance = balance - :amt
                        WHERE wallet_id = :wid""",
                    amt=amount,
                    wid=wallet_id,
                )

                # 6. Update budget spent amount
                if budget_rule_id is not None:
                    cur.execute(
                        """UPDATE BUDGET_RULES
                              SET spent_amount = spent_amount + :amt
                            WHERE budget_rule_id = :brid""",
                        amt=amount,
                        brid=budget_rule_id,
                    )

                # 7. Mark approval APPROVED
                cur.execute(
                    """UPDATE APPROVALS
                          SET decision = 'APPROVED',
                              comments = :cmt
                        WHERE approval_id = :apid""",
                    cmt=comments or None,
                    apid=approval_id,
                )

                # 8. Audit log
                cur.execute(
                    """INSERT INTO AUDIT_LOGS
                               (actor_agent_id, action,
                                entity_type, entity_id, details)
                        VALUES (:aid, 'APPROVAL_GRANTED',
                                'APPROVAL', :eid, :det)""",
                    aid=agent_id,
                    eid=approval_id,
                    det=f"Approved. Amount debited: {amount:.2f}. Comments: {comments or 'none'}",
                )

            # 9. Commit everything
            conn.commit()
            return {
                "approval_id": approval_id,
                "transaction_id": transaction_id,
                "decision": "APPROVED",
                "idempotent": False,
            }

        except (NotFoundError, ConflictError, UnprocessableError):
            conn.rollback()
            raise
        except oracledb.DatabaseError:
            conn.rollback()
            raise APIError("A database error occurred while processing the approval decision")
        except Exception:
            conn.rollback()
            raise APIError("An unexpected error occurred while processing the approval")
