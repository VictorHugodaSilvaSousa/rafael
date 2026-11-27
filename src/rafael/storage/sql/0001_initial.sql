-- Fundação: credencial de login, sessões, aprovações e auditoria.
-- Timestamps: texto ISO-8601 UTC com formato fixo (comparável lexicograficamente).

CREATE TABLE auth_credentials (
    id          TEXT PRIMARY KEY CHECK (id = 'login'),
    secret_hash TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE sessions (
    id           TEXT PRIMARY KEY,
    user_id      TEXT NOT NULL,
    token_hash   TEXT NOT NULL UNIQUE,
    csrf_hash    TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    expires_at   TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    revoked_at   TEXT
);

CREATE TABLE approval_requests (
    id                     TEXT PRIMARY KEY,
    session_id             TEXT NOT NULL,
    user_id                TEXT NOT NULL,
    tool_name              TEXT NOT NULL,
    tool_version           INTEGER NOT NULL,
    arguments_json         TEXT NOT NULL,
    summary                TEXT NOT NULL,
    effect_class           TEXT NOT NULL CHECK (effect_class IN
                               ('read_only', 'local_write', 'external_side_effect', 'destructive')),
    payload_hash           TEXT NOT NULL,
    model_claimed_approval INTEGER NOT NULL DEFAULT 0,
    tainted                INTEGER NOT NULL DEFAULT 0,
    status                 TEXT NOT NULL CHECK (status IN
                               ('pending', 'approved', 'rejected', 'expired', 'consumed')),
    created_at             TEXT NOT NULL,
    expires_at             TEXT NOT NULL,
    decided_by             TEXT,
    decided_at             TEXT,
    grant_hash             TEXT,
    consumed_at            TEXT,
    execution_status       TEXT,
    execution_summary      TEXT
);
CREATE INDEX idx_approvals_session_status ON approval_requests (session_id, status);

CREATE TABLE audit_log (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    ts             TEXT NOT NULL,
    event_type     TEXT NOT NULL,
    correlation_id TEXT,
    session_id     TEXT,
    user_id        TEXT,
    tool_call_id   TEXT,
    tool_name      TEXT,
    effect_class   TEXT,
    payload_hash   TEXT,
    decision       TEXT,
    status         TEXT NOT NULL,
    error_code     TEXT,
    duration_ms    REAL,
    approval_id    TEXT,
    details_json   TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX idx_audit_session ON audit_log (session_id, id);

-- A auditoria é append-only: registros não podem ser alterados.
CREATE TRIGGER audit_log_no_update BEFORE UPDATE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only');
END;
