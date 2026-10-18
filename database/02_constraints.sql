
ALTER TABLE USERS ADD CONSTRAINT fk_users_org
    FOREIGN KEY (organization_id)
    REFERENCES ORGANIZATIONS(organization_id);

ALTER TABLE USERS ADD CONSTRAINT fk_users_role
    FOREIGN KEY (role_id)
    REFERENCES ROLES(role_id);

ALTER TABLE AI_AGENTS ADD CONSTRAINT fk_agents_org
    FOREIGN KEY (organization_id)
    REFERENCES ORGANIZATIONS(organization_id);

ALTER TABLE WALLETS ADD CONSTRAINT fk_wallet_agent
    FOREIGN KEY (agent_id)
    REFERENCES AI_AGENTS(agent_id);

ALTER TABLE BUDGET_RULES ADD CONSTRAINT fk_budget_wallet
    FOREIGN KEY (wallet_id)
    REFERENCES WALLETS(wallet_id);

ALTER TABLE TRANSACTIONS ADD CONSTRAINT fk_tx_wallet
    FOREIGN KEY (wallet_id)
    REFERENCES WALLETS(wallet_id);

ALTER TABLE APPROVALS ADD CONSTRAINT fk_approval_tx
    FOREIGN KEY (transaction_id)
    REFERENCES TRANSACTIONS(transaction_id);

ALTER TABLE APPROVALS ADD CONSTRAINT fk_approval_requester
    FOREIGN KEY (requested_by)
    REFERENCES USERS(user_id);

ALTER TABLE APPROVALS ADD CONSTRAINT fk_approval_reviewer
    FOREIGN KEY (reviewed_by)
    REFERENCES USERS(user_id);

ALTER TABLE AUDIT_LOGS ADD CONSTRAINT fk_audit_user
    FOREIGN KEY (actor_user_id)
    REFERENCES USERS(user_id);

ALTER TABLE AUDIT_LOGS ADD CONSTRAINT fk_audit_agent
    FOREIGN KEY (actor_agent_id)
    REFERENCES AI_AGENTS(agent_id);

ALTER TABLE WALLETS ADD CONSTRAINT ck_wallet_balance
    CHECK (balance >= 0);

ALTER TABLE WALLETS ADD CONSTRAINT ck_wallet_lock
    CHECK (lock_status IN (0, 1));

ALTER TABLE BUDGET_RULES ADD CONSTRAINT ck_budget_amounts
    CHECK (budget_limit >= 0 AND spent_amount >= 0);

ALTER TABLE BUDGET_RULES ADD CONSTRAINT ck_budget_active
    CHECK (active IN (0, 1));

ALTER TABLE TRANSACTIONS ADD CONSTRAINT ck_tx_amount
    CHECK (amount > 0);

ALTER TABLE TRANSACTIONS ADD CONSTRAINT ck_tx_type
    CHECK (transaction_type IN ('DEBIT', 'CREDIT'));

ALTER TABLE TRANSACTIONS ADD CONSTRAINT ck_tx_status
    CHECK (status IN (
        'PENDING', 'COMPLETED', 'REJECTED', 'PENDING_APPROVAL'
    ));

ALTER TABLE APPROVALS ADD CONSTRAINT ck_approval_decision
    CHECK (decision IN ('PENDING', 'APPROVED', 'REJECTED'));

ALTER TABLE USERS ADD CONSTRAINT ck_user_status
    CHECK (status IN ('ACTIVE', 'INACTIVE'));

ALTER TABLE AI_AGENTS ADD CONSTRAINT ck_agent_status
    CHECK (status IN ('ACTIVE', 'INACTIVE'));

ALTER TABLE TRANSACTIONS ADD CONSTRAINT uq_tx_idempotency
    UNIQUE (idempotency_key);
