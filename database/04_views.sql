
CREATE OR REPLACE VIEW V_PENDING_APPROVALS AS
SELECT a.approval_id,
       a.transaction_id,
       t.wallet_id,
       t.amount,
       t.category,
       t.vendor_name,
       a.decision,
       a.created_at
FROM APPROVALS a
JOIN TRANSACTIONS t
    ON t.transaction_id = a.transaction_id
WHERE a.decision = 'PENDING';

CREATE OR REPLACE VIEW V_AGENT_SPENDING AS
SELECT ag.agent_id,
       ag.agent_name,
       w.wallet_id,
       w.balance,
       NVL(SUM(
           CASE
               WHEN t.status = 'COMPLETED'
                AND t.transaction_type = 'DEBIT'
               THEN t.amount
               ELSE 0
           END
       ), 0) AS total_spending
FROM AI_AGENTS ag
JOIN WALLETS w ON w.agent_id = ag.agent_id
LEFT JOIN TRANSACTIONS t ON t.wallet_id = w.wallet_id
GROUP BY ag.agent_id, ag.agent_name, w.wallet_id, w.balance;
