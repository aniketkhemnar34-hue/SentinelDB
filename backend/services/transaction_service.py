"""Transaction read and write queries.

Rules enforced here (never in routes):
  - Bind variables only — no string concatenation in SQL.
  - SELECT ... FOR UPDATE before any mutation so concurrent requests
    cannot double-spend the same wallet.
  - Single DB connection / single transaction per POST; commit on success,
    rollback on any failure.
  - Business errors surface as typed APIError subclasses; raw DB errors
    are caught and re-raised as generic APIError so no internals leak.
"""
import oracledb

from db import get_connection
from errors import APIError, NotFoundError, ConflictError, UnprocessableError


# ---------------------------------------------------------------------------
# Read helpers
# ---------------------------------------------------------------------------

def get_all_transactions():
    """Return all transactions, newest first."""
    sql = """
        SELECT
            t.transaction_id,
            t.wallet_id,
            t.agent_id,
            a.agent_name,
            t.budget_rule_id,
            t.transaction_type,
            t.amount,
            t.status,
            t.description,
            t.idempotency_key,
            t.created_at,
            w.currency
        FROM TRANSACTIONS t
        JOIN WALLETS w ON w.wallet_id = t.wallet_id
        LEFT JOIN AI_AGENTS a ON a.agent_id = t.agent_id
        ORDER BY t.created_at DESC
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            cols = [d[0].lower() for d in cur.description]
            rows = cur.fetchall()
            result = []
            for row in rows:
                d = dict(zip(cols, row))
                if d.get("created_at"):
                    d["created_at"] = d["created_at"].isoformat()
                result.append(d)
            return result


def get_transaction_by_id(transaction_id: int):
    """Return one transaction dict, or None if not found."""
    sql = """
        SELECT
            t.transaction_id,
            t.wallet_id,
            t.agent_id,
            a.agent_name,
            t.budget_rule_id,
            t.transaction_type,
            t.amount,
            t.status,
            t.description,
            t.idempotency_key,
            t.created_at,
            w.balance AS current_wallet_balance,
            w.currency
        FROM TRANSACTIONS t
        JOIN WALLETS w ON w.wallet_id = t.wallet_id
        LEFT JOIN AI_AGENTS a ON a.agent_id = t.agent_id
        WHERE t.transaction_id = :transaction_id
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, transaction_id=transaction_id)
            cols = [d[0].lower() for d in cur.description]
            row = cur.fetchone()
            if not row:
                return None
            d = dict(zip(cols, row))
            if d.get("created_at"):
                d["created_at"] = d["created_at"].isoformat()
            return d


# ---------------------------------------------------------------------------
# Write path — POST /api/transactions
# ---------------------------------------------------------------------------

def create_transaction(
    wallet_id: int,
    amount: float,
    description: str,
    idempotency_key: str,
    transaction_type: str = "DEBIT",
) -> dict:
    """
    Create a DEBIT transaction inside a single Oracle transaction.

    Returns a dict:
        { transaction_id, status, idempotent }

    idempotent=True  → key already existed; existing record returned (HTTP 200).
    idempotent=False → new transaction committed (HTTP 201).

    Raises:
        NotFoundError     (404) if wallet_id does not exist.
        ConflictError     (409) if the wallet is locked.
        UnprocessableError(422) if balance or budget is insufficient.
        APIError          (500) on unexpected DB failure.
    """
    with get_connection() as conn:
        conn.autocommit = False
        try:
            with conn.cursor() as cur:

                # ── 1. Idempotency check (read-only, no lock needed) ─────────
                cur.execute(
                    """SELECT transaction_id, status
                         FROM TRANSACTIONS
                        WHERE idempotency_key = :ikey""",
                    ikey=idempotency_key,
                )
                existing = cur.fetchone()
                if existing:
                    return {
                        "transaction_id": int(existing[0]),
                        "status": existing[1],
                        "idempotent": True,
                    }

                # ── 2. Lock the wallet row (prevents concurrent double-spend) ─
                cur.execute(
                    """SELECT balance, lock_status, agent_id
                         FROM WALLETS
                        WHERE wallet_id = :wid
                          FOR UPDATE""",
                    wid=wallet_id,
                )
                wallet_row = cur.fetchone()

                if wallet_row is None:
                    raise NotFoundError("Wallet not found")

                balance, lock_status, agent_id = wallet_row

                # ── 3. Wallet locked? ────────────────────────────────────────
                if lock_status == 1:
                    raise ConflictError("Wallet is locked")

                # ── 4. Sufficient balance? ───────────────────────────────────
                if balance < amount:
                    raise UnprocessableError("Insufficient wallet balance")

                # ── 5. Budget check (lock the budget row too) ────────────────
                budget_rule_id = None
                cur.execute(
                    """SELECT budget_rule_id, budget_limit, spent_amount
                         FROM BUDGET_RULES
                        WHERE wallet_id = :wid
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
                        raise UnprocessableError("Monthly budget limit exceeded")

                # ── 6. Insert transaction record ─────────────────────────────
                txid_var = cur.var(oracledb.NUMBER)
                cur.execute(
                    """INSERT INTO TRANSACTIONS
                               (wallet_id, agent_id, budget_rule_id,
                                transaction_type, amount, status,
                                description, idempotency_key)
                        VALUES (:wid, :aid, :brid,
                                :ttype, :amt, 'COMPLETED',
                                :desc, :ikey)
                        RETURNING transaction_id INTO :txid""",
                    wid=wallet_id,
                    aid=agent_id,
                    brid=budget_rule_id,
                    ttype=transaction_type,
                    amt=amount,
                    desc=description,
                    ikey=idempotency_key,
                    txid=txid_var,
                )
                raw = txid_var.getvalue()
                transaction_id = int(raw[0] if isinstance(raw, (list, tuple)) else raw)

                # ── 7. Debit the wallet ──────────────────────────────────────
                cur.execute(
                    """UPDATE WALLETS
                          SET balance = balance - :amt
                        WHERE wallet_id = :wid""",
                    amt=amount,
                    wid=wallet_id,
                )

                # ── 8. Update budget spent amount (if a budget was matched) ──
                if budget_rule_id is not None:
                    cur.execute(
                        """UPDATE BUDGET_RULES
                              SET spent_amount = spent_amount + :amt
                            WHERE budget_rule_id = :brid""",
                        amt=amount,
                        brid=budget_rule_id,
                    )

                # ── 9. Audit log ─────────────────────────────────────────────
                audit_detail = f"Debit amount: {amount:.2f}"
                cur.execute(
                    """INSERT INTO AUDIT_LOGS
                               (actor_agent_id, action,
                                entity_type, entity_id, details)
                        VALUES (:aid, 'DEBIT_COMPLETED',
                                'TRANSACTION', :eid, :det)""",
                    aid=agent_id,
                    eid=transaction_id,
                    det=audit_detail,
                )

            # ── 10. All steps passed — commit ────────────────────────────────
            conn.commit()
            return {
                "transaction_id": transaction_id,
                "status": "COMPLETED",
                "idempotent": False,
            }

        except (NotFoundError, ConflictError, UnprocessableError):
            # Business rule violations — rollback and re-raise to route
            conn.rollback()
            raise

        except oracledb.IntegrityError as exc:
            conn.rollback()
            # Race condition: two simultaneous requests with identical key
            # both passed the idempotency read; the second hits the UNIQUE
            # constraint — fetch and return the winning record.
            err_msg = str(exc).upper()
            if "UNIQUE" in err_msg or "ORA-00001" in err_msg:
                with conn.cursor() as retry_cur:
                    retry_cur.execute(
                        """SELECT transaction_id, status
                             FROM TRANSACTIONS
                            WHERE idempotency_key = :ikey""",
                        ikey=idempotency_key,
                    )
                    existing = retry_cur.fetchone()
                    if existing:
                        return {
                            "transaction_id": int(existing[0]),
                            "status": existing[1],
                            "idempotent": True,
                        }
            # Any other integrity error — safe generic message
            raise APIError("Transaction could not be processed due to a data conflict")

        except oracledb.DatabaseError:
            conn.rollback()
            # Log internally here in production; never surface DB internals
            raise APIError("A database error occurred; transaction was not processed")

        except Exception:
            conn.rollback()
            raise APIError("An unexpected error occurred; transaction was not processed")
