-- Keep the last acknowledged stream ID so a busy queue is not flooded by resends.
ALTER TABLE outbox ADD COLUMN message_id text;
ALTER TABLE outbox ADD COLUMN checked_at timestamptz;
CREATE INDEX outbox_unsent ON outbox(ready_at) WHERE sent_at IS NULL;
