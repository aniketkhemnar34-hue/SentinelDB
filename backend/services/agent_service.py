"""Agent read queries."""
from db import get_connection


def get_all_agents():
    """Return every AI agent row as a list of dicts."""
    sql = """
        SELECT
            a.agent_id,
            a.agent_name,
            a.status,
            w.wallet_id,
            w.balance,
            w.currency
        FROM AI_AGENTS a
        LEFT JOIN WALLETS w ON w.agent_id = a.agent_id
        ORDER BY a.agent_id
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            cols = [d[0].lower() for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]


def get_agent_by_id(agent_id: int):
    """Return one agent dict, or None if not found."""
    sql = """
        SELECT
            a.agent_id,
            a.agent_name,
            a.status,
            w.wallet_id,
            w.balance,
            w.currency,
            w.lock_status,
            NVL(SUM(
                CASE
                    WHEN t.transaction_type = 'DEBIT'
                     AND t.status = 'COMPLETED'
                    THEN t.amount
                    ELSE 0
                END
            ), 0) AS total_completed_debits,
            COUNT(t.transaction_id) AS transaction_count
        FROM AI_AGENTS a
        LEFT JOIN WALLETS w ON w.agent_id = a.agent_id
        LEFT JOIN TRANSACTIONS t ON t.agent_id = a.agent_id
        WHERE a.agent_id = :agent_id
        GROUP BY
            a.agent_id, a.agent_name, a.status,
            w.wallet_id, w.balance, w.currency, w.lock_status
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, agent_id=agent_id)
            cols = [d[0].lower() for d in cur.description]
            row = cur.fetchone()
            return dict(zip(cols, row)) if row else None
