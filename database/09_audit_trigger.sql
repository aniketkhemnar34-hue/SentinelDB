
-- SentinelDB audit-chain setup
-- Hash generation is handled by AUDIT_CHAIN_PKG.APPEND_LOG.
-- Remove the previous trigger implementation if it exists.

BEGIN
    EXECUTE IMMEDIATE 'DROP TRIGGER TRG_AUDIT_HASH';
EXCEPTION
    WHEN OTHERS THEN
        IF SQLCODE != -4080 THEN
            RAISE;
        END IF;
END;
/

PROMPT Legacy audit trigger removed or was not present.
PROMPT Audit inserts must use AUDIT_CHAIN_PKG.APPEND_LOG.
