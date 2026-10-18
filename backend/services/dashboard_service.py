"""Dashboard summary query."""
from db import get_connection


def get_dashboard():
    """Return a single-row summary dict for the dashboard."""
    sql = """
        SELECT
            (SELECT COUNT(*) FROM WALLETS)              AS total_wallets,
            (SELECT COUNT(*) FROM AI_AGENTS)            AS total_agents,
            (SELECT COUNT(*) FROM TRANSACTIONS)         AS total_transactions,
            (SELECT NVL(SUM(balance), 0) FROM WALLETS)  AS total_balance,
            (SELECT COUNT(*) FROM TRANSACTIONS
              WHERE status = 'PENDING')                 AS pending_transactions,
            (SELECT COUNT(*) FROM TRANSACTIONS
              WHERE status = 'COMPLETED')               AS completed_transactions,
            (SELECT COUNT(*) FROM TRANSACTIONS
              WHERE status = 'REJECTED')                AS rejected_transactions,
            (SELECT COUNT(*) FROM WALLETS
              WHERE lock_status = 1)                    AS locked_wallets,
            (SELECT COUNT(*) FROM APPROVALS
              WHERE decision = 'PENDING')               AS pending_approvals
        FROM dual
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            cols = [d[0].lower() for d in cur.description]
            row = cur.fetchone()
            return dict(zip(cols, row)) if row else {}
