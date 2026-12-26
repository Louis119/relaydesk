CREATE TABLE policies (
  space text NOT NULL, pack text NOT NULL, version integer NOT NULL,
  config jsonb NOT NULL, pack_hash text NOT NULL,
  experiment text, actor text NOT NULL, issued timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(space, pack, version), UNIQUE(experiment)
);
CREATE TABLE heads (
  space text NOT NULL, pack text NOT NULL, active integer NOT NULL,
  highest integer NOT NULL, epoch integer NOT NULL DEFAULT 1, labels_rev integer NOT NULL DEFAULT 0,
  PRIMARY KEY(space, pack),
  FOREIGN KEY(space, pack, active) REFERENCES policies(space, pack, version)
);
CREATE TABLE releases (
  seq bigserial PRIMARY KEY, space text NOT NULL, pack text NOT NULL, kind text NOT NULL,
  previous integer, target integer NOT NULL, actor text NOT NULL,
  reason text NOT NULL, at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(space,pack,target) REFERENCES policies(space,pack,version)
);
CREATE TABLE jobs (
  id text PRIMARY KEY, space text NOT NULL, pack text NOT NULL, policy integer NOT NULL,
  kind text NOT NULL CHECK (kind IN ('task','replay')),
  source_id text NOT NULL, fingerprint text NOT NULL, payload jsonb NOT NULL,
  phase text NOT NULL CHECK(phase IN ('plan','commit','evaluate')),
  state text NOT NULL CHECK(state IN ('queued','running','review','done','rejected','failed','cancelled')),
  priority smallint NOT NULL CHECK (priority BETWEEN 0 AND 9),
  plan jsonb, approval jsonb, result jsonb, last_error text,
  rev integer NOT NULL DEFAULT 1, generation integer NOT NULL DEFAULT 1,
  attempts integer NOT NULL DEFAULT 0, max_attempts integer NOT NULL DEFAULT 4,
  worker text, lease_token text, lease_until timestamptz,
  created timestamptz NOT NULL DEFAULT now(), updated timestamptz NOT NULL DEFAULT now(),
  due timestamptz NOT NULL DEFAULT now(),
  UNIQUE (space,pack,kind,source_id),
  FOREIGN KEY (space,pack,policy) REFERENCES policies(space,pack,version),
  CHECK ((kind='replay')=(phase='evaluate')),
  CHECK ((state='running')=(lease_token IS NOT NULL)),
  CHECK ((state='running')=(lease_until IS NOT NULL)),
  CHECK (phase!='commit' OR (plan IS NOT NULL AND approval IS NOT NULL))
);
CREATE INDEX jobs_scope ON jobs(space,pack,kind,created DESC);
CREATE INDEX jobs_expired ON jobs(lease_until) WHERE state='running';
CREATE TABLE outbox (
  job text PRIMARY KEY REFERENCES jobs(id), generation integer NOT NULL,
  ready_at timestamptz NOT NULL, sent_at timestamptz, sends integer NOT NULL DEFAULT 0
);
CREATE INDEX outbox_schedule ON outbox(ready_at, sent_at);
CREATE TABLE events (
  seq bigserial PRIMARY KEY, job text NOT NULL REFERENCES jobs(id), kind text NOT NULL,
  actor text NOT NULL, details jsonb NOT NULL, at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX events_by_job ON events(job,seq);
CREATE TABLE gold (
  space text NOT NULL, pack text NOT NULL, case_key text NOT NULL,
  job text NOT NULL REFERENCES jobs(id), body text NOT NULL, target text NOT NULL,
  actor text NOT NULL, at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (space,pack,case_key)
);
-- This is the local destination. It commits in a transaction independent from the worker.
CREATE TABLE deliveries (
  token text PRIMARY KEY, space text NOT NULL, pack text NOT NULL, job text NOT NULL UNIQUE,
  tool text NOT NULL, fingerprint text NOT NULL, content jsonb NOT NULL,
  receipt text NOT NULL UNIQUE, at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX delivery_scope ON deliveries(space,pack,at DESC);
CREATE TABLE nodes (
  name text PRIMARY KEY, role text NOT NULL, seen timestamptz NOT NULL DEFAULT now(),
  info jsonb NOT NULL
);
