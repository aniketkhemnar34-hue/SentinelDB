CREATE OR REPLACE PROCEDURE DECIDE_APPROVAL (
    p_approval_id IN NUMBER,
    p_reviewer_user_id IN NUMBER,
    p_decision IN VARCHAR2,
    p_comments IN VARCHAR2,
    p_status OUT VARCHAR2,
    p_message OUT VARCHAR2
)
AS
    v_tx_id NUMBER;
    v_wallet_id NUMBER;
    v_amount NUMBER(12,2);
    v_tx_type VARCHAR2(10);
    v_tx_status VARCHAR2(20);
    v_decision VARCHAR2(20);
    v_balance NUMBER(12,2);
    v_lock_status NUMBER(1);
    v_agent_id NUMBER;
    v_budget_id NUMBER;
    v_budget_limit NUMBER(12,2);
    v_spent NUMBER(12,2);
    v_budget_found NUMBER := 0;
    v_reviewer_count NUMBER;
BEGIN
    p_status := 'ERROR';
    p_message := NULL;

    IF UPPER(p_decision) NOT IN ('APPROVED', 'REJECTED') THEN
        p_status := 'REJECTED';
        p_message := 'Decision must be APPROVED or REJECTED';
        RETURN;
    END IF;

    SAVEPOINT approval_start;

    -- Verify that the reviewer is an active administrator.
    SELECT COUNT(*)
    INTO v_reviewer_count
    FROM USERS u
    JOIN ROLES r ON r.role_id = u.role_id
    WHERE u.user_id = p_reviewer_user_id
      AND u.is_active = 1
      AND r.role_name = 'ADMIN_APPROVER';

    IF v_reviewer_count = 0 THEN
        p_status := 'REJECTED';
        p_message := 'Reviewer is not an active authorized administrator';
        RETURN;
    END IF;

    -- Lock the approval request.
    SELECT transaction_id, decision
    INTO v_tx_id, v_decision
    FROM APPROVALS
    WHERE approval_id = p_approval_id
    FOR UPDATE;

    IF v_decision <> 'PENDING' THEN
        p_status := 'REJECTED';
        p_message := 'This approval has already been decided';
        RETURN;
    END IF;

    -- Lock the associated transaction.
    SELECT wallet_id, amount, transaction_type, status, agent_id
    INTO v_wallet_id, v_amount, v_tx_type, v_tx_status, v_agent_id
    FROM TRANSACTIONS
    WHERE transaction_id = v_tx_id
    FOR UPDATE;

    IF v_tx_status <> 'PENDING_APPROVAL' THEN
        p_status := 'REJECTED';
        p_message := 'Transaction is not awaiting approval';
        RETURN;
    END IF;

    -- An explicit rejection does not change the wallet balance.
    IF UPPER(p_decision) = 'REJECTED' THEN
        UPDATE APPROVALS
        SET decision = 'REJECTED',
            approved_by_user_id = p_reviewer_user_id,
            comments = p_comments,
            decided_at = CURRENT_TIMESTAMP
        WHERE approval_id = p_approval_id;

        UPDATE TRANSACTIONS
        SET status = 'REJECTED'
        WHERE transaction_id = v_tx_id;

        INSERT INTO AUDIT_LOGS (
            actor_user_id, action, entity_type, entity_id, details
        )
        VALUES (
            p_reviewer_user_id, 'APPROVAL_REJECTED',
            'TRANSACTION', v_tx_id, p_comments
        );

        p_status := 'REJECTED';
        p_message := 'Transaction request rejected';
        RETURN;
    END IF;

    -- This procedure approves debit requests only.
    IF v_tx_type <> 'DEBIT' THEN
        p_status := 'REJECTED';
        p_message := 'This procedure supports debit approvals only';
        RETURN;
    END IF;

    -- Lock and validate the wallet.
    SELECT balance, lock_status
    INTO v_balance, v_lock_status
    FROM WALLETS
    WHERE wallet_id = v_wallet_id
    FOR UPDATE;

    IF v_lock_status = 1 THEN
        p_status := 'REJECTED';
        p_message := 'Wallet is locked';
        RETURN;
    END IF;

    IF v_balance < v_amount THEN
        p_status := 'REJECTED';
        p_message := 'Insufficient wallet balance';
        RETURN;
    END IF;

    -- Lock and validate one active monthly budget, if present.
    BEGIN
        SELECT budget_rule_id, budget_limit, spent_amount
        INTO v_budget_id, v_budget_limit, v_spent
        FROM BUDGET_RULES
        WHERE wallet_id = v_wallet_id
          AND is_active = 1
          AND period_type = 'MONTHLY'
          AND ROWNUM = 1
        FOR UPDATE;

        v_budget_found := 1;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            v_budget_found := 0;
    END;

    IF v_budget_found = 1 AND v_spent + v_amount > v_budget_limit THEN
        p_status := 'REJECTED';
        p_message := 'Monthly budget limit exceeded';
        RETURN;
    END IF;

    -- Apply all successful financial changes.
    UPDATE WALLETS
    SET balance = balance - v_amount
    WHERE wallet_id = v_wallet_id;

    IF v_budget_found = 1 THEN
        UPDATE BUDGET_RULES
        SET spent_amount = spent_amount + v_amount
        WHERE budget_rule_id = v_budget_id;
    END IF;

    UPDATE TRANSACTIONS
    SET status = 'COMPLETED',
        budget_rule_id =
            CASE WHEN v_budget_found = 1
                 THEN v_budget_id ELSE budget_rule_id END
    WHERE transaction_id = v_tx_id;

    UPDATE APPROVALS
    SET decision = 'APPROVED',
        approved_by_user_id = p_reviewer_user_id,
        comments = p_comments,
        decided_at = CURRENT_TIMESTAMP
    WHERE approval_id = p_approval_id;

    INSERT INTO AUDIT_LOGS (
        actor_user_id, actor_agent_id, action,
        entity_type, entity_id, details
    )
    VALUES (
        p_reviewer_user_id, v_agent_id, 'APPROVAL_GRANTED',
        'TRANSACTION', v_tx_id,
        'Approved debit amount: ' || TO_CHAR(v_amount)
    );

    p_status := 'APPROVED';
    p_message := 'Approval granted and debit completed';

EXCEPTION
    WHEN NO_DATA_FOUND THEN
        ROLLBACK TO approval_start;
        p_status := 'ERROR';
        p_message := 'Approval, transaction, wallet, or reviewer record not found';
    WHEN OTHERS THEN
        ROLLBACK TO approval_start;
        p_status := 'ERROR';
        p_message := 'Database error: ' || SQLERRM;
END;
/