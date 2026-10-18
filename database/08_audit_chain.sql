
CREATE OR REPLACE PACKAGE AUDIT_CHAIN_PKG AS

    PROCEDURE APPEND_LOG(
        p_actor_user_id  IN NUMBER,
        p_actor_agent_id IN NUMBER,
        p_action         IN VARCHAR2,
        p_entity_type    IN VARCHAR2,
        p_entity_id      IN NUMBER,
        p_details        IN VARCHAR2
    );

    PROCEDURE VERIFY_CHAIN(
        p_valid   OUT NUMBER,
        p_message OUT VARCHAR2
    );

END AUDIT_CHAIN_PKG;
/

CREATE OR REPLACE PACKAGE BODY AUDIT_CHAIN_PKG AS

    FUNCTION HASH_RECORD(
        p_audit_id       IN NUMBER,
        p_actor_user_id  IN NUMBER,
        p_actor_agent_id IN NUMBER,
        p_action         IN VARCHAR2,
        p_entity_type    IN VARCHAR2,
        p_entity_id      IN NUMBER,
        p_details        IN VARCHAR2,
        p_created_at     IN TIMESTAMP,
        p_previous_hash  IN VARCHAR2
    ) RETURN VARCHAR2
    IS
        v_payload VARCHAR2(4000);
        v_hash    VARCHAR2(128);
    BEGIN
        v_payload :=
            NVL(TO_CHAR(p_audit_id), '-') || CHR(31) ||
            NVL(TO_CHAR(p_actor_user_id), '-') || CHR(31) ||
            NVL(TO_CHAR(p_actor_agent_id), '-') || CHR(31) ||
            NVL(p_action, '-') || CHR(31) ||
            NVL(p_entity_type, '-') || CHR(31) ||
            NVL(TO_CHAR(p_entity_id), '-') || CHR(31) ||
            NVL(p_details, '-') || CHR(31) ||
            TO_CHAR(
                p_created_at,
                'YYYY-MM-DD HH24:MI:SS.FF6'
            ) || CHR(31) ||
            p_previous_hash;

        SELECT RAWTOHEX(STANDARD_HASH(v_payload, 'SHA256'))
        INTO v_hash
        FROM dual;

        RETURN v_hash;
    END HASH_RECORD;


    PROCEDURE APPEND_LOG(
        p_actor_user_id  IN NUMBER,
        p_actor_agent_id IN NUMBER,
        p_action         IN VARCHAR2,
        p_entity_type    IN VARCHAR2,
        p_entity_id      IN NUMBER,
        p_details        IN VARCHAR2
    )
    IS
        v_lock_id       NUMBER;
        v_previous_hash VARCHAR2(128);
        v_audit_id      NUMBER;
        v_created_at    TIMESTAMP;
        v_record_hash   VARCHAR2(128);
    BEGIN
        -- Serialize audit writers. The caller must commit or roll back
        -- the transaction so this lock is released.
        SELECT lock_id
        INTO v_lock_id
        FROM AUDIT_CHAIN_LOCK
        WHERE lock_id = 1
        FOR UPDATE;

        BEGIN
            SELECT record_hash
            INTO v_previous_hash
            FROM (
                SELECT record_hash
                FROM AUDIT_LOGS
                ORDER BY audit_id DESC
            )
            WHERE ROWNUM = 1;
        EXCEPTION
            WHEN NO_DATA_FOUND THEN
                v_previous_hash := 'GENESIS';
        END;

        IF v_previous_hash IS NULL THEN
            RAISE_APPLICATION_ERROR(
                -20001,
                'Latest audit record has no hash'
            );
        END IF;

        -- Insert a temporary hash, then calculate the final hash
        -- after Oracle generates the identity and timestamp.
        INSERT INTO AUDIT_LOGS (
            actor_user_id,
            actor_agent_id,
            action,
            entity_type,
            entity_id,
            details,
            previous_hash,
            record_hash
        )
        VALUES (
            p_actor_user_id,
            p_actor_agent_id,
            p_action,
            p_entity_type,
            p_entity_id,
            p_details,
            v_previous_hash,
            'PENDING'
        )
        RETURNING audit_id, created_at
        INTO v_audit_id, v_created_at;

        v_record_hash := HASH_RECORD(
            v_audit_id,
            p_actor_user_id,
            p_actor_agent_id,
            p_action,
            p_entity_type,
            p_entity_id,
            p_details,
            v_created_at,
            v_previous_hash
        );

        UPDATE AUDIT_LOGS
        SET record_hash = v_record_hash
        WHERE audit_id = v_audit_id;

    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            RAISE_APPLICATION_ERROR(
                -20002,
                'Audit chain lock row is missing'
            );
    END APPEND_LOG;


    PROCEDURE VERIFY_CHAIN(
        p_valid   OUT NUMBER,
        p_message OUT VARCHAR2
    )
    IS
        v_previous_hash VARCHAR2(128) := 'GENESIS';
        v_expected_hash VARCHAR2(128);
    BEGIN
        p_valid := 1;
        p_message := 'Audit chain verified successfully';

        FOR r IN (
            SELECT audit_id,
                   actor_user_id,
                   actor_agent_id,
                   action,
                   entity_type,
                   entity_id,
                   details,
                   created_at,
                   previous_hash,
                   record_hash
            FROM AUDIT_LOGS
            ORDER BY audit_id
        )
        LOOP
            IF NVL(r.previous_hash, 'NULL') <> v_previous_hash THEN
                p_valid := 0;
                p_message :=
                    'Previous hash mismatch at audit ID '
                    || r.audit_id;
                RETURN;
            END IF;

            v_expected_hash := HASH_RECORD(
                r.audit_id,
                r.actor_user_id,
                r.actor_agent_id,
                r.action,
                r.entity_type,
                r.entity_id,
                r.details,
                r.created_at,
                v_previous_hash
            );

            IF NVL(r.record_hash, 'NULL') <> v_expected_hash THEN
                p_valid := 0;
                p_message :=
                    'Record hash mismatch at audit ID '
                    || r.audit_id;
                RETURN;
            END IF;

            v_previous_hash := r.record_hash;
        END LOOP;
    END VERIFY_CHAIN;

END AUDIT_CHAIN_PKG;
/
