CREATE TABLE IF NOT EXISTS pending_products (
  id TEXT PRIMARY KEY,
  product_json TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN (
      'pending',
      'rejected',
      'test_blocked',
      'approved_waiting_publish',
      'processing',
      'published',
      'publish_failed'
    )),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  decided_at TEXT,
  decided_by TEXT,
  published_message_id INTEGER
);

CREATE INDEX IF NOT EXISTS idx_pending_products_status_created
ON pending_products(status, created_at);
