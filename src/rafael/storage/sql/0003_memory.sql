-- Memória pessoal opcional e histórico de conversas.

CREATE TABLE memory_settings (
    user_id        TEXT PRIMARY KEY,
    enabled        INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0, 1)),
    retention_days INTEGER NOT NULL DEFAULT 365 CHECK (retention_days BETWEEN 1 AND 3650),
    allow_remote   INTEGER NOT NULL DEFAULT 0 CHECK (allow_remote IN (0, 1)),
    updated_at     TEXT NOT NULL
);

CREATE TABLE memories (
    id         TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL,
    category   TEXT NOT NULL CHECK (category IN ('preference', 'fact', 'person', 'routine', 'other')),
    content    TEXT NOT NULL CHECK (length(content) BETWEEN 1 AND 500),
    content_fp TEXT NOT NULL,
    source     TEXT NOT NULL CHECK (source IN ('user', 'assistant')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX idx_memories_user_fp ON memories (user_id, content_fp);
CREATE INDEX idx_memories_user_updated ON memories (user_id, updated_at);

-- Histórico de alterações: guarda ação, categoria e impressão digital, NUNCA o conteúdo,
-- para que apagar uma memória a apague de fato.
CREATE TABLE memory_history (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    TEXT NOT NULL,
    memory_id  TEXT,
    action     TEXT NOT NULL CHECK (action IN
                   ('created', 'updated', 'deleted', 'deleted_all', 'expired', 'exported',
                    'settings_changed')),
    actor      TEXT NOT NULL,
    category   TEXT,
    content_fp TEXT,
    ts         TEXT NOT NULL
);
CREATE INDEX idx_memory_history_user ON memory_history (user_id, id);

CREATE TABLE chat_messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    TEXT NOT NULL,
    session_id TEXT NOT NULL,
    role       TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content    TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_chat_messages_session ON chat_messages (user_id, session_id, id);
CREATE INDEX idx_chat_messages_created ON chat_messages (created_at);
