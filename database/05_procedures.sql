
CREATE OR REPLACE PROCEDURE PROCESS_DEBIT (
    p_wallet_id IN NUMBER,
    p_amount IN NUMBER,
    p_category IN VARCHAR2,
    p_vendor_name IN VARCHAR2,
    p_description IN VARCHAR2,
    p_transaction_id OUT NUMBER
)
AS
    v_balance NUMBER(14,2);
    v_spent NUMBER(14,2);
    v_limit NUMBER(14,2);
    v_lock NUMBER;
BEGIN
    IF p_amount IS NULL OR p_amount <= 0 THEN
        RAISE_APPLICATION_ERROR(-20010, 'Amount must be positive');
    END IF;

    SELECT lock_status
    INTO v_lock
    FROM WALLETS
    WHERE wallet_id = p_wallet_id
    FOR UPDATE;

    IF v_lock = 1 THEN
        RAISE_APPLICATION_ERROR(-20011, 'Wallet is locked');
    END IF;

    SELECT balance
    INTO v_balance
    FROM WALLETS
    WHERE wallet_id = p_wallet_id;

    IF v_balance < p_amount THEN
        RAISE_APPLICATION_ERROR(-20012, 'Insufficient wallet balance');
    END IF;

    SELECT budget_limit, spent_amount
    INTO v_limit, v_spent
    FROM BUDGET_RULES
    WHERE wallet_id = p_wallet_id
      AND active = 1
      AND period = 'MONTHLY'
    FOR UPDATE;

    IF v_spent + p_amount > v_limit THEN
        RAISE_APPLICATION_ERROR(-20013, 'Monthly budget exceeded');
    END IF;

    UPDATE WALLETS
    SET balance = balance - p_amount
    WHERE wallet_id = p_wallet_id;

    UPDATE BUDGET_RULES
    SET spent_amount = spent_amount + p_amount
    WHERE wallet_id = p_wallet_id
      AND active = 1
      AND period = 'MONTHLY';

    INSERT INTO TRANSACTIONS (
        wallet_id, amount, transaction_type, category,
        vendor_name, description, status, completed_at
    )
    VALUES (
        p_wallet_id, p_amount, 'DEBIT', p_category,
        p_vendor_name, p_description, 'COMPLETED',
        CURRENT_TIMESTAMP
    )
    RETURNING transaction_id INTO p_transaction_id;

EXCEPTION
    WHEN NO_DATA_FOUND THEN
        RAISE_APPLICATION_ERROR(
            -20014,
            'Wallet or active monthly budget rule not found'
        );
END;
/
