CREATE TABLE IF NOT EXISTS sources (
    source_id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT,
    license TEXT,
    fetched_at TEXT NOT NULL,
    verified_on TEXT,
    confidence TEXT NOT NULL,
    trust_level TEXT NOT NULL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS snapshots (
    snapshot_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    raw_hash TEXT NOT NULL,
    parser TEXT NOT NULL,
    parser_version TEXT,
    captured_at TEXT NOT NULL,
    byte_count INTEGER,
    status TEXT NOT NULL,
    FOREIGN KEY (source_id) REFERENCES sources(source_id)
);

CREATE TABLE IF NOT EXISTS datums (
    datum_id TEXT PRIMARY KEY,
    snapshot_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    subject TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    unit TEXT,
    valid_from TEXT,
    valid_to TEXT,
    observed_at TEXT,
    quality REAL NOT NULL,
    provenance TEXT NOT NULL,
    FOREIGN KEY (snapshot_id) REFERENCES snapshots(snapshot_id)
);

CREATE TABLE IF NOT EXISTS model_catalog (
    model_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    display_name TEXT NOT NULL,
    context_window INTEGER,
    tool_support INTEGER NOT NULL,
    input_price_usd REAL,
    output_price_usd REAL,
    free_tier INTEGER NOT NULL,
    feedback_possible INTEGER NOT NULL,
    privacy_notes TEXT,
    source_url TEXT NOT NULL,
    verified_on TEXT NOT NULL,
    confidence TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quota_limits (
    limit_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    model TEXT,
    rpm INTEGER,
    rpd INTEGER,
    tpm INTEGER,
    tpd INTEGER,
    window TEXT,
    reset_rule TEXT,
    reset_timezone TEXT,
    concurrency INTEGER,
    expires_at TEXT,
    source_url TEXT NOT NULL,
    verified_on TEXT NOT NULL,
    confidence TEXT NOT NULL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS benchmarks (
    benchmark_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    task_type TEXT NOT NULL,
    model_id TEXT NOT NULL,
    score REAL,
    cost_usd REAL,
    latency_ms REAL,
    source_url TEXT NOT NULL,
    verified_on TEXT NOT NULL,
    confidence TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quota_state (
    scope_key TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    minute_start REAL NOT NULL,
    minute_requests INTEGER NOT NULL CHECK (minute_requests >= 0),
    day_key TEXT NOT NULL,
    daily_requests INTEGER NOT NULL CHECK (daily_requests >= 0),
    request_tokens REAL NOT NULL CHECK (request_tokens >= 0),
    token_tokens REAL NOT NULL CHECK (token_tokens >= 0),
    last_refill REAL NOT NULL,
    prompt_tokens INTEGER NOT NULL CHECK (prompt_tokens >= 0),
    completion_tokens INTEGER NOT NULL CHECK (completion_tokens >= 0),
    blocked_until REAL NOT NULL DEFAULT 0,
    expires_at REAL,
    header_remaining_requests INTEGER,
    header_reset_at REAL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS quota_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    occurred_at REAL NOT NULL,
    tokens INTEGER NOT NULL CHECK (tokens >= 0),
    request_count INTEGER NOT NULL CHECK (request_count >= 0)
);

CREATE INDEX IF NOT EXISTS idx_quota_events_scope_time ON quota_events(provider, model, occurred_at);

CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    collector TEXT NOT NULL,
    status TEXT NOT NULL,
    items_seen INTEGER NOT NULL,
    items_written INTEGER NOT NULL,
    error TEXT
);

CREATE INDEX IF NOT EXISTS idx_datums_kind_subject ON datums(kind, subject);
CREATE INDEX IF NOT EXISTS idx_datums_validity ON datums(valid_from, valid_to);
CREATE INDEX IF NOT EXISTS idx_quota_provider_model ON quota_limits(provider, model);
CREATE INDEX IF NOT EXISTS idx_model_provider ON model_catalog(provider);
