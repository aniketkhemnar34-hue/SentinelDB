
-- VIEW 1: Wallet balance and budget overview
CREATE OR REPLACE VIEW V_WALLET_OVERVIEW AS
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
    b.budget_limit - b.spent_amount AS budget_remaining,
    CASE
        WHEN b.budget_limit IS NULL THEN NULL
        ELSE ROUND(b.spent_amount / b.budget_limit * 100, 2)
    END AS budget_used_percent
FROM WALLETS w
LEFT JOIN USERS u ON u.user_id = w.user_id
LEFT JOIN AI_AGENTS a ON a.agent_id = w.agent_id
LEFT JOIN BUDGET_RULES b ON b.wallet_id = w.wallet_id;


-- VIEW 2: Transaction details with agent and wallet
CREATE OR REPLACE VIEW V_TRANSACTION_DETAILS AS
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
    t.created_at,
    w.balance AS current_wallet_balance,
    w.currency
FROM TRANSACTIONS t
JOIN WALLETS w ON w.wallet_id = t.wallet_id
LEFT JOIN AI_AGENTS a ON a.agent_id = t.agent_id;


-- VIEW 3: Pending approvals
CREATE OR REPLACE VIEW V_PENDING_APPROVALS AS
SELECT
    ap.approval_id,
    ap.transaction_id,
    t.wallet_id,
    t.amount,
    t.transaction_type,
    t.description,
    ap.requested_by_user_id,
    requester.full_name AS requested_by,
    ap.decision,
    ap.requested_at,
    ap.comments
FROM APPROVALS ap
JOIN TRANSACTIONS t ON t.transaction_id = ap.transaction_id
LEFT JOIN USERS requester
    ON requester.user_id = ap.requested_by_user_id
WHERE ap.decision = 'PENDING';


-- VIEW 4: Agent spending summary
CREATE OR REPLACE VIEW V_AGENT_SPENDING AS
SELECT
    a.agent_id,
    a.agent_name,
    a.status AS agent_status,
    w.wallet_id,
    w.balance AS wallet_balance,
    w.currency,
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
GROUP BY
    a.agent_id,
    a.agent_name,
    a.status,
    w.wallet_id,
    w.balance,
    w.currency;
