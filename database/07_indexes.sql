
-- Wallet lookups
CREATE INDEX IDX_WALLETS_ORG
    ON WALLETS(organization_id);

CREATE INDEX IDX_WALLETS_AGENT
    ON WALLETS(agent_id);

CREATE INDEX IDX_WALLETS_USER
    ON WALLETS(user_id);

-- Agent and user lookups
CREATE INDEX IDX_AGENTS_ORG
    ON AI_AGENTS(organization_id);

CREATE INDEX IDX_USERS_ROLE
    ON USERS(role_id);

-- Budget rule lookups
CREATE INDEX IDX_BUDGET_WALLET_STATUS
    ON BUDGET_RULES(wallet_id, is_active, period_type);

-- Transaction history and status filtering
CREATE INDEX IDX_TX_WALLET_DATE
    ON TRANSACTIONS(wallet_id, created_at);

CREATE INDEX IDX_TX_AGENT
    ON TRANSACTIONS(agent_id);

CREATE INDEX IDX_TX_STATUS
    ON TRANSACTIONS(status);

-- Approval workflow
CREATE INDEX IDX_APPROVALS_DECISION
    ON APPROVALS(decision);

-- Audit history
CREATE INDEX IDX_AUDIT_CREATED
    ON AUDIT_LOGS(created_at);

CREATE INDEX IDX_AUDIT_ENTITY
    ON AUDIT_LOGS(entity_type, entity_id);
