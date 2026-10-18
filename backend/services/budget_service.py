"""Budget read queries."""
from db import get_connection


def get_all_budgets():
    """Return all budget rules with wallet context."""
    sql = """
        SELECT
            b.budget_rule_id,
            b.wallet_id,
            b.rule_name,
            b.budget_limit,
            b.spent_amount,
            b.budget_limit - b.spent_amount AS budget_remaining,
            ROUND(b.spent_amount / NULLIF(b.budget_limit, 0) * 100, 2)
                AS budget_used_percent,
            b.period_type,
            b.is_active,
            w.currency
        FROM BUDGET_RULES b
        JOIN WALLETS w ON w.wallet_id = b.wallet_id
        ORDER BY b.budget_rule_id
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            cols = [d[0].lower() for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]
