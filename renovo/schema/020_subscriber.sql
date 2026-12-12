-- Permian mineral platform -- subscriber layer (first pass)
--
-- Accounts, credits, downloads and runsheet notes for the subscriber app at
-- /app. There is no sign-in yet: one demo account stands in for the user, so
-- metering, the download log and notes work end to end and a real login can
-- replace app_account lookup later without touching the rest.
--
-- Safe to re-run.

\set ON_ERROR_STOP on
BEGIN;

CREATE TABLE IF NOT EXISTS app_account (
    id          bigserial PRIMARY KEY,
    email       text UNIQUE NOT NULL,
    name        text NOT NULL,
    initials    text NOT NULL,
    plan        text NOT NULL DEFAULT 'demo',
    credits     integer NOT NULL DEFAULT 0 CHECK (credits >= 0),
    created     timestamptz NOT NULL DEFAULT now()
);

-- every document a subscriber took, and what it cost; one row per instrument
CREATE TABLE IF NOT EXISTS app_download (
    id            bigserial PRIMARY KEY,
    account_id    bigint NOT NULL REFERENCES app_account(id) ON DELETE CASCADE,
    instrument_id bigint NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
    batch         uuid   NOT NULL,
    credits       integer NOT NULL,
    match_label   text,
    downloaded    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS app_download_acct_idx ON app_download (account_id, downloaded DESC);
CREATE INDEX IF NOT EXISTS app_download_inst_idx ON app_download (account_id, instrument_id);

CREATE TABLE IF NOT EXISTS app_credit_ledger (
    id          bigserial PRIMARY KEY,
    account_id  bigint NOT NULL REFERENCES app_account(id) ON DELETE CASCADE,
    delta       integer NOT NULL,
    reason      text NOT NULL,
    at          timestamptz NOT NULL DEFAULT now()
);

-- a subscriber's note on one instrument, shown in the runsheet's last column
CREATE TABLE IF NOT EXISTS app_note (
    account_id    bigint NOT NULL REFERENCES app_account(id) ON DELETE CASCADE,
    instrument_id bigint NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
    note          text   NOT NULL,
    updated       timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, instrument_id)
);

-- the demo account: 50 credits to start
INSERT INTO app_account (email, name, initials, plan, credits)
VALUES ('demo@local', 'Demo subscriber', 'DS', 'demo', 50)
ON CONFLICT (email) DO NOTHING;
INSERT INTO app_credit_ledger (account_id, delta, reason)
SELECT id, 50, 'demo account opened' FROM app_account a
WHERE  email = 'demo@local'
  AND  NOT EXISTS (SELECT 1 FROM app_credit_ledger l WHERE l.account_id = a.id);

COMMIT;
