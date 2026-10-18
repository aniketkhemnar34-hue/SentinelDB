"""Wallet read queries — all DB logic lives here, not in routes."""
from db import get_connection


def get_all_wallets():
    """Return every wallet row as a list of dicts."""
    sql = """
        SELECT
            w.wallet_id,
            w.organization_id,
            w.user_id,
            w.agent_id,
            NVL(u.full_name, a.agent_name) AS wallet_owner,
            w.balance,
            w.currency,
            w.lock_status
        FROM WALLETS w
        LEFT JOIN USERS u ON u.user_id = w.user_id
        LEFT JOIN AI_AGENTS a ON a.agent_id = w.agent_id
        ORDER BY w.wallet_id
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            cols = [d[0].lower() for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]


def get_wallet_by_id(wallet_id: int):
    """Return one wallet dict, or None if not found."""
    sql = """
        SELECT
            w.wallet_id,
            w.organization_id,
            w.user_id,
            w.agent_id,
            NVL(u.full_name, a.agent_name) AS wallet_owner,
            w.balance,
            w.currency,
            w.lock_status,
            b.budget_rule_id,
            b.rule_name,
            b.budget_limit,
            b.spent_amount,
            b.budget_limit - b.spent_amount AS budget_remaining
        FROM WALLETS w
        LEFT JOIN USERS u ON u.user_id = w.user_id
        LEFT JOIN AI_AGENTS a ON a.agent_id = w.agent_id
        LEFT JOIN BUDGET_RULES b ON b.wallet_id = w.wallet_id
        WHERE w.wallet_id = :wallet_id
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, wallet_id=wallet_id)
            cols = [d[0].lower() for d in cur.description]
            row = cur.fetchone()
            return dict(zip(cols, row)) if row else None
