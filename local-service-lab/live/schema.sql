CREATE TABLE IF NOT EXISTS leads (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  lead_type TEXT NOT NULL CHECK (lead_type IN ('homeowner', 'property_manager', 'flipper')),
  route TEXT NOT NULL CHECK (route IN ('residential', 'turnover-desk', 'investor-projects')),
  name TEXT NOT NULL,
  phone TEXT NOT NULL,
  email TEXT NOT NULL DEFAULT '',
  zip TEXT NOT NULL,
  surface TEXT NOT NULL,
  company TEXT NOT NULL DEFAULT '',
  units TEXT NOT NULL DEFAULT '',
  ready_date TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '',
  utm_source TEXT NOT NULL DEFAULT '',
  utm_medium TEXT NOT NULL DEFAULT '',
  utm_campaign TEXT NOT NULL DEFAULT ''
);
