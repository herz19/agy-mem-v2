-- agy-mem SQLite WAL + FTS5 Schema (Antigravity-native, zero external daemon)

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL UNIQUE,
    project TEXT NOT NULL,
    workspace_path TEXT,
    model_name TEXT,
    user_prompt TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    origin_source TEXT NOT NULL DEFAULT 'agy-mem',
    origin_id TEXT,
    started_at TEXT NOT NULL,
    started_at_epoch INTEGER NOT NULL,
    completed_at TEXT,
    completed_at_epoch INTEGER
);

CREATE INDEX IF NOT EXISTS idx_sessions_project_started
    ON sessions (project, started_at_epoch DESC);

CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT,
    project TEXT NOT NULL,
    obs_type TEXT NOT NULL DEFAULT 'discovery',
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    narrative TEXT NOT NULL DEFAULT '',
    facts_json TEXT NOT NULL DEFAULT '[]',
    files_json TEXT NOT NULL DEFAULT '[]',
    concepts_json TEXT NOT NULL DEFAULT '[]',
    content_hash TEXT NOT NULL,
    origin_source TEXT NOT NULL DEFAULT 'agy-mem',
    origin_id TEXT,
    created_at TEXT NOT NULL,
    created_at_epoch INTEGER NOT NULL,
    UNIQUE(project, content_hash)
);

CREATE INDEX IF NOT EXISTS idx_observations_project_epoch
    ON observations (project, created_at_epoch DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_observations_type
    ON observations (obs_type);
CREATE UNIQUE INDEX IF NOT EXISTS idx_observations_origin
    ON observations (origin_source, origin_id)
    WHERE origin_id IS NOT NULL;

CREATE VIRTUAL TABLE IF NOT EXISTS observations_fts USING fts5(
    title,
    summary,
    narrative,
    facts_json,
    files_json,
    concepts_json,
    project,
    content='observations',
    content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS trg_observations_ai AFTER INSERT ON observations BEGIN
    INSERT INTO observations_fts(
        rowid, title, summary, narrative, facts_json, files_json, concepts_json, project
    ) VALUES (
        new.id, new.title, new.summary, new.narrative, new.facts_json, new.files_json, new.concepts_json, new.project
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_observations_ad AFTER DELETE ON observations BEGIN
    INSERT INTO observations_fts(
        observations_fts, rowid, title, summary, narrative, facts_json, files_json, concepts_json, project
    ) VALUES (
        'delete', old.id, old.title, old.summary, old.narrative, old.facts_json, old.files_json, old.concepts_json, old.project
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_observations_au AFTER UPDATE ON observations BEGIN
    INSERT INTO observations_fts(
        observations_fts, rowid, title, summary, narrative, facts_json, files_json, concepts_json, project
    ) VALUES (
        'delete', old.id, old.title, old.summary, old.narrative, old.facts_json, old.files_json, old.concepts_json, old.project
    );
    INSERT INTO observations_fts(
        rowid, title, summary, narrative, facts_json, files_json, concepts_json, project
    ) VALUES (
        new.id, new.title, new.summary, new.narrative, new.facts_json, new.files_json, new.concepts_json, new.project
    );
END;

CREATE TABLE IF NOT EXISTS session_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    project TEXT NOT NULL,
    request TEXT NOT NULL DEFAULT '',
    completed TEXT NOT NULL DEFAULT '',
    learned TEXT NOT NULL DEFAULT '',
    next_steps TEXT NOT NULL DEFAULT '',
    files_edited_json TEXT NOT NULL DEFAULT '[]',
    content_hash TEXT NOT NULL,
    origin_source TEXT NOT NULL DEFAULT 'agy-mem',
    origin_id TEXT,
    created_at TEXT NOT NULL,
    created_at_epoch INTEGER NOT NULL,
    UNIQUE(project, content_hash)
);

CREATE INDEX IF NOT EXISTS idx_summaries_project_epoch
    ON session_summaries (project, created_at_epoch DESC, id DESC);
CREATE UNIQUE INDEX IF NOT EXISTS idx_summaries_origin
    ON session_summaries (origin_source, origin_id)
    WHERE origin_id IS NOT NULL;

CREATE VIRTUAL TABLE IF NOT EXISTS session_summaries_fts USING fts5(
    request,
    completed,
    learned,
    next_steps,
    files_edited_json,
    project,
    content='session_summaries',
    content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS trg_summaries_ai AFTER INSERT ON session_summaries BEGIN
    INSERT INTO session_summaries_fts(
        rowid, request, completed, learned, next_steps, files_edited_json, project
    ) VALUES (
        new.id, new.request, new.completed, new.learned, new.next_steps, new.files_edited_json, new.project
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_summaries_ad AFTER DELETE ON session_summaries BEGIN
    INSERT INTO session_summaries_fts(
        session_summaries_fts, rowid, request, completed, learned, next_steps, files_edited_json, project
    ) VALUES (
        'delete', old.id, old.request, old.completed, old.learned, old.next_steps, old.files_edited_json, old.project
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_summaries_au AFTER UPDATE ON session_summaries BEGIN
    INSERT INTO session_summaries_fts(
        session_summaries_fts, rowid, request, completed, learned, next_steps, files_edited_json, project
    ) VALUES (
        'delete', old.id, old.request, old.completed, old.learned, old.next_steps, old.files_edited_json, old.project
    );
    INSERT INTO session_summaries_fts(
        rowid, request, completed, learned, next_steps, files_edited_json, project
    ) VALUES (
        new.id, new.request, new.completed, new.learned, new.next_steps, new.files_edited_json, new.project
    );
END;

CREATE TABLE IF NOT EXISTS work_state (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT NOT NULL,
    list_name TEXT NOT NULL,
    fields_json TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    origin_source TEXT NOT NULL DEFAULT 'agy-mem',
    origin_id TEXT,
    updated_at TEXT NOT NULL,
    updated_at_epoch INTEGER NOT NULL,
    UNIQUE(project, list_name, content_hash)
);

CREATE INDEX IF NOT EXISTS idx_work_state_project_list
    ON work_state (project, list_name, updated_at_epoch DESC);

CREATE TABLE IF NOT EXISTS tool_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    project TEXT NOT NULL,
    step_idx INTEGER,
    tool_name TEXT NOT NULL,
    target_path TEXT,
    summary TEXT NOT NULL DEFAULT '',
    error_text TEXT,
    exit_code INTEGER,
    output_summary TEXT NOT NULL DEFAULT '',
    created_at_epoch INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tool_events_conv
    ON tool_events (conversation_id, created_at_epoch DESC);

CREATE TABLE IF NOT EXISTS transcript_cursors (
    conversation_id TEXT NOT NULL,
    transcript_path TEXT NOT NULL,
    byte_offset INTEGER NOT NULL DEFAULT 0,
    last_step_index INTEGER NOT NULL DEFAULT -1,
    updated_at_epoch INTEGER NOT NULL,
    PRIMARY KEY (conversation_id, transcript_path)
);

CREATE TABLE IF NOT EXISTS conversation_turns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    project TEXT NOT NULL,
    step_index INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    norm_content TEXT NOT NULL DEFAULT '',
    media_json TEXT NOT NULL DEFAULT '[]',
    content_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    created_at_epoch INTEGER NOT NULL,
    UNIQUE(conversation_id, step_index, role)
);

CREATE INDEX IF NOT EXISTS idx_turns_conv_step
    ON conversation_turns (conversation_id, step_index ASC, id ASC);
CREATE INDEX IF NOT EXISTS idx_turns_project_epoch
    ON conversation_turns (project, created_at_epoch DESC, id DESC);

CREATE VIRTUAL TABLE IF NOT EXISTS conversation_turns_fts USING fts5(
    content,
    norm_content,
    project,
    role,
    conversation_id,
    content='conversation_turns',
    content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS trg_turns_ai AFTER INSERT ON conversation_turns BEGIN
    INSERT INTO conversation_turns_fts(
        rowid, content, norm_content, project, role, conversation_id
    ) VALUES (
        new.id, new.content, new.norm_content, new.project, new.role, new.conversation_id
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_turns_ad AFTER DELETE ON conversation_turns BEGIN
    INSERT INTO conversation_turns_fts(
        conversation_turns_fts, rowid, content, norm_content, project, role, conversation_id
    ) VALUES (
        'delete', old.id, old.content, old.norm_content, old.project, old.role, old.conversation_id
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_turns_au AFTER UPDATE ON conversation_turns BEGIN
    INSERT INTO conversation_turns_fts(
        conversation_turns_fts, rowid, content, norm_content, project, role, conversation_id
    ) VALUES (
        'delete', old.id, old.content, old.norm_content, old.project, old.role, old.conversation_id
    );
    INSERT INTO conversation_turns_fts(
        rowid, content, norm_content, project, role, conversation_id
    ) VALUES (
        new.id, new.content, new.norm_content, new.project, new.role, new.conversation_id
    );
END;

CREATE TABLE IF NOT EXISTS code_changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    project TEXT NOT NULL,
    step_index INTEGER NOT NULL DEFAULT -1,
    tool_name TEXT NOT NULL DEFAULT 'edit_file',
    file_path TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT '',
    change_kind TEXT NOT NULL DEFAULT 'edit',
    before_snippet TEXT NOT NULL DEFAULT '',
    after_snippet TEXT NOT NULL DEFAULT '',
    diff_summary TEXT NOT NULL DEFAULT '',
    symbols_json TEXT NOT NULL DEFAULT '[]',
    content_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    created_at_epoch INTEGER NOT NULL,
    UNIQUE(conversation_id, step_index, file_path, content_hash)
);

CREATE INDEX IF NOT EXISTS idx_code_changes_conv
    ON code_changes (conversation_id, step_index ASC, id ASC);
CREATE INDEX IF NOT EXISTS idx_code_changes_file
    ON code_changes (file_path, created_at_epoch DESC);

CREATE VIRTUAL TABLE IF NOT EXISTS code_changes_fts USING fts5(
    file_path,
    language,
    diff_summary,
    before_snippet,
    after_snippet,
    symbols_json,
    project,
    content='code_changes',
    content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS trg_code_changes_ai AFTER INSERT ON code_changes BEGIN
    INSERT INTO code_changes_fts(
        rowid, file_path, language, diff_summary, before_snippet, after_snippet, symbols_json, project
    ) VALUES (
        new.id, new.file_path, new.language, new.diff_summary, new.before_snippet, new.after_snippet, new.symbols_json, new.project
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_code_changes_ad AFTER DELETE ON code_changes BEGIN
    INSERT INTO code_changes_fts(
        code_changes_fts, rowid, file_path, language, diff_summary, before_snippet, after_snippet, symbols_json, project
    ) VALUES (
        'delete', old.id, old.file_path, old.language, old.diff_summary, old.before_snippet, old.after_snippet, old.symbols_json, old.project
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_code_changes_au AFTER UPDATE ON code_changes BEGIN
    INSERT INTO code_changes_fts(
        code_changes_fts, rowid, file_path, language, diff_summary, before_snippet, after_snippet, symbols_json, project
    ) VALUES (
        'delete', old.id, old.file_path, old.language, old.diff_summary, old.before_snippet, old.after_snippet, old.symbols_json, old.project
    );
    INSERT INTO code_changes_fts(
        rowid, file_path, language, diff_summary, before_snippet, after_snippet, symbols_json, project
    ) VALUES (
        new.id, new.file_path, new.language, new.diff_summary, new.before_snippet, new.after_snippet, new.symbols_json, new.project
    );
END;

CREATE TABLE IF NOT EXISTS conversation_assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    project TEXT NOT NULL,
    asset_kind TEXT NOT NULL DEFAULT 'artifact_doc',
    orig_name TEXT NOT NULL,
    orig_path TEXT NOT NULL DEFAULT '',
    rel_blob_path TEXT NOT NULL DEFAULT '',
    sha256 TEXT NOT NULL DEFAULT '',
    mime_type TEXT NOT NULL DEFAULT 'application/octet-stream',
    size_bytes INTEGER NOT NULL DEFAULT 0,
    preview_text TEXT NOT NULL DEFAULT '',
    step_index INTEGER NOT NULL DEFAULT -1,
    created_at TEXT NOT NULL,
    created_at_epoch INTEGER NOT NULL,
    UNIQUE(conversation_id, sha256, orig_name)
);

CREATE INDEX IF NOT EXISTS idx_assets_conv
    ON conversation_assets (conversation_id, created_at_epoch DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_assets_sha
    ON conversation_assets (sha256);

CREATE VIRTUAL TABLE IF NOT EXISTS conversation_assets_fts USING fts5(
    orig_name,
    orig_path,
    asset_kind,
    mime_type,
    preview_text,
    project,
    content='conversation_assets',
    content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS trg_assets_ai AFTER INSERT ON conversation_assets BEGIN
    INSERT INTO conversation_assets_fts(
        rowid, orig_name, orig_path, asset_kind, mime_type, preview_text, project
    ) VALUES (
        new.id, new.orig_name, new.orig_path, new.asset_kind, new.mime_type, new.preview_text, new.project
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_assets_ad AFTER DELETE ON conversation_assets BEGIN
    INSERT INTO conversation_assets_fts(
        conversation_assets_fts, rowid, orig_name, orig_path, asset_kind, mime_type, preview_text, project
    ) VALUES (
        'delete', old.id, old.orig_name, old.orig_path, old.asset_kind, old.mime_type, old.preview_text, old.project
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_assets_au AFTER UPDATE ON conversation_assets BEGIN
    INSERT INTO conversation_assets_fts(
        conversation_assets_fts, rowid, orig_name, orig_path, asset_kind, mime_type, preview_text, project
    ) VALUES (
        'delete', old.id, old.orig_name, old.orig_path, old.asset_kind, old.mime_type, old.preview_text, old.project
    );
    INSERT INTO conversation_assets_fts(
        rowid, orig_name, orig_path, asset_kind, mime_type, preview_text, project
    ) VALUES (
        new.id, new.orig_name, new.orig_path, new.asset_kind, new.mime_type, new.preview_text, new.project
    );
END;

CREATE TABLE IF NOT EXISTS session_observer_state (
    conversation_id TEXT PRIMARY KEY,
    muted INTEGER NOT NULL DEFAULT 0,
    linked_conv_ids_json TEXT NOT NULL DEFAULT '[]',
    last_checkpoint_md TEXT NOT NULL DEFAULT '',
    updated_at_epoch INTEGER NOT NULL
);
