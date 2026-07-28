-- =====================================================================
-- Source Registry — the control plane for data connectors.
--
-- Every source a connector pulls from gets a row here: its type, how to
-- reach it, how fresh its data is, and its health. This is what makes the
-- pipeline governable ("which sources are stale / failing / paid?").
--
-- Kept separate from the parcel database (data/sql/) on purpose: this is
-- operational metadata about pipelines, not property data. Load it into the
-- same Postgres instance under its own schema when the registry is built.
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS registry;

CREATE TABLE IF NOT EXISTS registry.sources (
    source_id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name                VARCHAR(255) NOT NULL UNIQUE,
    source_type         VARCHAR(50)  NOT NULL
        CHECK (source_type IN ('api','bulk_file','web_scrape','manual_upload','ftp')),
    status              VARCHAR(50)  NOT NULL DEFAULT 'pending_review'
        CHECK (status IN ('active','paused','error','deprecated','pending_review')),
    description         TEXT,
    -- Connection details (base_url, auth type, rate limits, timeouts) as JSON
    -- so different source types can carry different fields.
    connection_details  JSONB        NOT NULL,
    -- What this source covers: counties, states, estimated record count.
    data_coverage       JSONB,
    maturity_level      VARCHAR(50)  NOT NULL DEFAULT 'manual'
        CHECK (maturity_level IN ('manual','automated','verified','certified')),
    refresh_schedule    VARCHAR(50)  DEFAULT 'weekly'
        CHECK (refresh_schedule IN ('realtime','hourly','daily','weekly','monthly','on_demand')),
    -- Rolling health, updated by the connector runner.
    last_successful_run TIMESTAMPTZ,
    last_error          TEXT,
    error_count_24h     INTEGER      DEFAULT 0,
    success_rate_24h    NUMERIC(5,2) DEFAULT 100.00,
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    deleted_at          TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS registry.connectors (
    connector_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id             UUID NOT NULL REFERENCES registry.sources(source_id) ON DELETE CASCADE,
    connector_type        VARCHAR(50) NOT NULL
        CHECK (connector_type IN ('python_script','docker_container','cloud_function','airflow_dag')),
    entry_point           VARCHAR(500),      -- e.g. "connectors/fema_flood.py"
    environment_variables JSONB,
    schedule              VARCHAR(100),      -- cron expression
    timeout_minutes       INTEGER DEFAULT 30,
    retry_policy          JSONB,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (source_id, connector_type)
);

CREATE TABLE IF NOT EXISTS registry.source_health (
    metric_id        BIGSERIAL PRIMARY KEY,
    source_id        UUID NOT NULL REFERENCES registry.sources(source_id) ON DELETE CASCADE,
    recorded_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    status           VARCHAR(50) NOT NULL,
    latency_ms       INTEGER,
    records_imported INTEGER,
    error_count      INTEGER,
    details          JSONB
);

CREATE INDEX IF NOT EXISTS idx_sources_status   ON registry.sources (status);
CREATE INDEX IF NOT EXISTS idx_sources_coverage ON registry.sources USING GIN (data_coverage);
CREATE INDEX IF NOT EXISTS idx_connectors_source ON registry.connectors (source_id);
CREATE INDEX IF NOT EXISTS idx_health_source_time ON registry.source_health (source_id, recorded_at DESC);
