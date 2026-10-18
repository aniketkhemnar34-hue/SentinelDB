"""Audit log read queries.

Audit rows are written by transaction_service and approval_service.
This service only provides read access — nothing here modifies AUDIT_LOGS.
"""
from db import get_connection


def get_audit_logs(limit: int = 200):
    """
    Return the most recent audit log entries (newest first).
    Limit capped to 500 regardless of what the caller passes.
    """
    safe_limit = min(max(1, limit), 500)
    sql = """
        SELECT
            al.actor_agent_id,
            ag.agent_name   AS actor_agent_name,
            al.action,
            al.entity_type,
            al.entity_id,
            al.details
        FROM AUDIT_LOGS al
        LEFT JOIN AI_AGENTS ag ON ag.agent_id = al.actor_agent_id
        ORDER BY al.entity_id DESC
        FETCH FIRST :lim ROWS ONLY
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, lim=safe_limit)
            cols = [d[0].lower() for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]
