
INSERT INTO ORGANIZATIONS (organization_name)
VALUES ('Sentinel Demo');

INSERT INTO ROLES (role_name, permissions)
VALUES ('ADMIN_APPROVER', 'VIEW,APPROVE,MANAGE');

INSERT INTO ROLES (role_name, permissions)
VALUES ('AGENT_STANDARD', 'VIEW,REQUEST_DEBIT');

INSERT INTO USERS (
    organization_id, role_id, full_name, email, password_hash
)
SELECT o.organization_id, r.role_id,
       'Demo Administrator', 'admin@sentineldb.demo',
       'DEMO_HASH_REPLACE_BEFORE_AUTH'
FROM ORGANIZATIONS o
CROSS JOIN ROLES r
WHERE o.organization_name = 'Sentinel Demo'
  AND r.role_name = 'ADMIN_APPROVER';

INSERT INTO AI_AGENTS (
    organization_id, agent_name, agent_key
)
SELECT organization_id, 'Demo Purchasing Agent', 'DEMO-AGENT-001'
FROM ORGANIZATIONS
WHERE organization_name = 'Sentinel Demo';

INSERT INTO WALLETS (agent_id, balance)
SELECT agent_id, 10000
FROM AI_AGENTS
WHERE agent_key = 'DEMO-AGENT-001';

INSERT INTO BUDGET_RULES (
    wallet_id, budget_limit, spent_amount, period
)
SELECT wallet_id, 5000, 500, 'MONTHLY'
FROM WALLETS
WHERE agent_id = (
    SELECT agent_id
    FROM AI_AGENTS
    WHERE agent_key = 'DEMO-AGENT-001'
);

COMMIT;
