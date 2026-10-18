
CREATE OR REPLACE PROCEDURE PROCESS_DEBIT (
    p_wallet_id IN NUMBER,
    p_amount IN NUMBER,
    p_description IN VARCHAR2,
    p_transaction_id OUT NUMBER,
    p_status OUT VARCHAR2,
    p_message OUT VARCHAR2
)
AS
    v_balance WALLETS.balance%TYPE;
    v_lock_status WALLETS.lock_status%TYPE;
    v_organization_id WALLETS.organization_id%TYPE;
    v_agent_id WALLETS.agent_id%TYPE;
    v_budget_rule_id BUDGET_RULES.budget_rule_id%TYPE;
    v_budget_limit BUDGET_RULES.budget_limit%TYPE;
    v_spent_amount BUDGET_RULES.spent_amount%TYPE;
    v_found NUMBER := 0;
BEGIN
    p_transaction_id := NULL;
    p_status := 'REJECTED';
    p_message := NULL;

    IF p_amount IS NULL OR p_amount <= 0 THEN
        p_message := 'Amount must be greater than zero';
        RETURN;
    END IF;

    SAVEPOINT debit_start;

    -- Lock the wallet so simultaneous debits cannot overspend it.
    SELECT balance, lock_status, organization_id, agent_id
    INTO v_balance, v_lock_status, v_organization_id, v_agent_id
    FROM WALLETS
    WHERE wallet_id = p_wallet_id
    FOR UPDATE;

    IF v_lock_status = 1 THEN
        p_message := 'Wallet is locked';
        RETURN;
    END IF;

    IF v_balance < p_amount THEN
        p_message := 'Insufficient wallet balance';
        RETURN;
    END IF;

    -- Lock and check one active monthly budget, if present.
    BEGIN
        SELECT budget_rule_id, budget_limit, spent_amount
        INTO v_budget_rule_id, v_budget_limit, v_spent_amount
        FROM BUDGET_RULES
        WHERE wallet_id = p_wallet_id
          AND is_active = 1
          AND period_type = 'MONTHLY'
        ORDER BY budget_rule_id
        FETCH FIRST 1 ROW ONLY
        FOR UPDATE;

        v_found := 1;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            v_found := 0;
    END;

    IF v_found = 1 AND v_spent_amount + p_amount > v_budget_limit THEN
        p_message := 'Monthly budget limit exceeded';
        RETURN;
    END IF;

    -- Insert a completed transaction.
    INSERT INTO TRANSACTIONS (
        wallet_id, agent_id, budget_rule_id,
        transaction_type, amount, status, description
    )
    VALUES (
        p_wallet_id, v_agent_id,
        CASE WHEN v_found = 1 THEN v_budget_rule_id ELSE NULL END,
        'DEBIT', p_amount, 'COMPLETED', p_description
    )
    RETURNING transaction_id INTO p_transaction_id;

    -- Update wallet balance.
    UPDATE WALLETS
    SET balance = balance - p_amount
    WHERE wallet_id = p_wallet_id;

    -- Update the budget if one was found.
    IF v_found = 1 THEN
        UPDATE BUDGET_RULES
        SET spent_amount = spent_amount + p_amount
        WHERE budget_rule_id = v_budget_rule_id;
    END IF;

    -- Write an audit entry.
    INSERT INTO AUDIT_LOGS (
        actor_agent_id, action, entity_type, entity_id, details
    )
    VALUES (
        v_agent_id,
        'DEBIT_COMPLETED',
        'TRANSACTION',
        p_transaction_id,
        'Debit amount: ' || TO_CHAR(p_amount, 'FM9999999990.00')
    );

    p_status := 'COMPLETED';
    p_message := 'Debit completed successfully';

EXCEPTION
    WHEN NO_DATA_FOUND THEN
        ROLLBACK TO debit_start;
        p_transaction_id := NULL;
        p_status := 'REJECTED';
        p_message := 'Wallet not found';
    WHEN OTHERS THEN
        ROLLBACK TO debit_start;
        p_transaction_id := NULL;
        p_status := 'ERROR';
        p_message := 'Database error: ' || SQLERRM;
END;
/
