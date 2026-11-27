-- Voz: perfis clonados (VoiceStudio) e preferência de voz por usuário.

CREATE TABLE voice_profiles (
    name       TEXT PRIMARY KEY CHECK (length(name) BETWEEN 1 AND 32),
    profile_id TEXT NOT NULL CHECK (length(profile_id) BETWEEN 1 AND 200),
    created_at TEXT NOT NULL
);

CREATE TABLE voice_settings (
    user_id      TEXT PRIMARY KEY,
    tts_engine   TEXT NOT NULL DEFAULT 'browser' CHECK (tts_engine IN ('browser', 'voicestudio')),
    profile_name TEXT REFERENCES voice_profiles (name) ON DELETE SET NULL,
    updated_at   TEXT NOT NULL
);
