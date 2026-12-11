-- WATERFLOW AI initial schema.
-- Money is stored as integer kobo. Quantities are integers in each item's base unit.
-- Timestamps are ISO-8601 UTC text. Stock is a ledger: balances are sums of movements, never overwritten.

-- ---------- access control ----------
CREATE TABLE roles (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT ''
);

CREATE TABLE role_permissions (
    role_id    INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    permission TEXT NOT NULL,
    PRIMARY KEY (role_id, permission)
);

CREATE TABLE users (
    id                 INTEGER PRIMARY KEY,
    email              TEXT NOT NULL UNIQUE COLLATE NOCASE,
    full_name          TEXT NOT NULL,
    password_hash      TEXT NOT NULL,
    role_id            INTEGER NOT NULL REFERENCES roles(id),
    department         TEXT,
    is_active          INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    locked_until       TEXT,
    mfa_secret_enc     TEXT,
    mfa_enabled        INTEGER NOT NULL DEFAULT 0 CHECK (mfa_enabled IN (0, 1)),
    last_login_at      TEXT,
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL
);
CREATE INDEX ix_users_role ON users(role_id);

CREATE TABLE session_families (
    id            TEXT PRIMARY KEY,
    user_id       INTEGER NOT NULL REFERENCES users(id),
    mfa           INTEGER NOT NULL DEFAULT 0,
    ip            TEXT,
    user_agent    TEXT,
    created_at    TEXT NOT NULL,
    revoked_at    TEXT,
    revoke_reason TEXT
);
CREATE INDEX ix_session_families_user ON session_families(user_id);

CREATE TABLE refresh_tokens (
    id          INTEGER PRIMARY KEY,
    family_id   TEXT NOT NULL REFERENCES session_families(id),
    token_hash  TEXT NOT NULL UNIQUE,
    expires_at  TEXT NOT NULL,
    used_at     TEXT,
    created_at  TEXT NOT NULL
);
CREATE INDEX ix_refresh_tokens_family ON refresh_tokens(family_id);

CREATE TABLE login_attempts (
    id         INTEGER PRIMARY KEY,
    email      TEXT NOT NULL COLLATE NOCASE,
    user_id    INTEGER REFERENCES users(id),
    ip         TEXT,
    success    INTEGER NOT NULL CHECK (success IN (0, 1)),
    reason     TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_login_attempts_user_time ON login_attempts(user_id, created_at);
CREATE INDEX ix_login_attempts_ip_time ON login_attempts(ip, created_at);

CREATE TABLE audit_logs (
    id          INTEGER PRIMARY KEY,
    actor_id    INTEGER REFERENCES users(id),
    action      TEXT NOT NULL,
    entity      TEXT NOT NULL,
    entity_id   TEXT,
    before_json TEXT,
    after_json  TEXT,
    request_id  TEXT,
    ip          TEXT,
    created_at  TEXT NOT NULL
);
CREATE INDEX ix_audit_entity ON audit_logs(entity, entity_id);
CREATE INDEX ix_audit_actor_time ON audit_logs(actor_id, created_at);
CREATE INDEX ix_audit_time ON audit_logs(created_at);

-- ---------- security intelligence ----------
CREATE TABLE security_events (
    id           INTEGER PRIMARY KEY,
    event_type   TEXT NOT NULL,
    severity     TEXT NOT NULL CHECK (severity IN ('informational','low','medium','high','critical')),
    user_id      INTEGER REFERENCES users(id),
    ip           TEXT,
    resource     TEXT,
    details_json TEXT NOT NULL DEFAULT '{}',
    request_id   TEXT,
    created_at   TEXT NOT NULL
);
CREATE INDEX ix_sec_events_type_time ON security_events(event_type, created_at);
CREATE INDEX ix_sec_events_user_time ON security_events(user_id, created_at);
CREATE INDEX ix_sec_events_ip_time ON security_events(ip, created_at);
CREATE INDEX ix_sec_events_time ON security_events(created_at);

CREATE TABLE security_alerts (
    id                 INTEGER PRIMARY KEY,
    rule               TEXT NOT NULL,
    title              TEXT NOT NULL,
    reason             TEXT NOT NULL,
    recommended_action TEXT NOT NULL,
    risk_score         INTEGER NOT NULL CHECK (risk_score BETWEEN 0 AND 100),
    risk_level         TEXT NOT NULL CHECK (risk_level IN ('informational','low','medium','high','critical')),
    status             TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','investigating','resolved','dismissed')),
    affected_user_id   INTEGER REFERENCES users(id),
    resource           TEXT,
    dedupe_key         TEXT NOT NULL,
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL,
    resolved_at        TEXT,
    resolved_by        INTEGER REFERENCES users(id)
);
CREATE INDEX ix_alerts_status_time ON security_alerts(status, created_at);
CREATE INDEX ix_alerts_level ON security_alerts(risk_level);
CREATE INDEX ix_alerts_dedupe ON security_alerts(dedupe_key, status);

CREATE TABLE security_alert_events (
    alert_id INTEGER NOT NULL REFERENCES security_alerts(id) ON DELETE CASCADE,
    event_id INTEGER NOT NULL REFERENCES security_events(id),
    PRIMARY KEY (alert_id, event_id)
);

CREATE TABLE security_alert_notes (
    id         INTEGER PRIMARY KEY,
    alert_id   INTEGER NOT NULL REFERENCES security_alerts(id) ON DELETE CASCADE,
    author_id  INTEGER NOT NULL REFERENCES users(id),
    note       TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE security_actions (
    id             INTEGER PRIMARY KEY,
    alert_id       INTEGER REFERENCES security_alerts(id),
    action         TEXT NOT NULL CHECK (action IN ('lock_account','unlock_account','revoke_sessions','block_ip','notify_admins')),
    target_user_id INTEGER REFERENCES users(id),
    target_ip      TEXT,
    performed_by   INTEGER REFERENCES users(id),  -- NULL means the automated engine
    details_json   TEXT NOT NULL DEFAULT '{}',
    expires_at     TEXT,
    created_at     TEXT NOT NULL
);
CREATE INDEX ix_sec_actions_alert ON security_actions(alert_id);

CREATE TABLE notifications (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id),
    kind       TEXT NOT NULL,
    severity   TEXT NOT NULL DEFAULT 'informational',
    title      TEXT NOT NULL,
    body       TEXT NOT NULL,
    link       TEXT,
    read_at    TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_notifications_user ON notifications(user_id, read_at, created_at);

-- ---------- document numbering ----------
CREATE TABLE counters (
    name  TEXT PRIMARY KEY,
    value INTEGER NOT NULL
);

-- ---------- raw materials and procurement ----------
CREATE TABLE suppliers (
    id           INTEGER PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE COLLATE NOCASE,
    contact_name TEXT,
    phone        TEXT,
    email        TEXT,
    address      TEXT,
    is_active    INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);

CREATE TABLE materials (
    id              INTEGER PRIMARY KEY,
    sku             TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name            TEXT NOT NULL,
    category        TEXT NOT NULL CHECK (category IN
                    ('packaging_film','treatment_chemical','filter','cleaning_supply','spare_part','fuel','other')),
    unit            TEXT NOT NULL,
    unit_cost_kobo  INTEGER NOT NULL DEFAULT 0 CHECK (unit_cost_kobo >= 0),
    reorder_level   INTEGER NOT NULL DEFAULT 0 CHECK (reorder_level >= 0),
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE material_movements (
    id              INTEGER PRIMARY KEY,
    material_id     INTEGER NOT NULL REFERENCES materials(id),
    movement_type   TEXT NOT NULL CHECK (movement_type IN ('receipt','issue','consumption','adjustment','damage')),
    quantity        INTEGER NOT NULL CHECK (quantity <> 0),
    unit_cost_kobo  INTEGER NOT NULL DEFAULT 0 CHECK (unit_cost_kobo >= 0),
    reference_type  TEXT,
    reference_id    INTEGER,
    reason          TEXT,
    expiry_date     TEXT,
    created_by      INTEGER REFERENCES users(id),
    created_at      TEXT NOT NULL
);
CREATE INDEX ix_material_movements_material ON material_movements(material_id, created_at);
CREATE INDEX ix_material_movements_type_time ON material_movements(movement_type, created_at);

CREATE TABLE purchase_orders (
    id           INTEGER PRIMARY KEY,
    po_number    TEXT NOT NULL UNIQUE,
    supplier_id  INTEGER NOT NULL REFERENCES suppliers(id),
    status       TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','approved','partially_received','received','cancelled')),
    total_kobo   INTEGER NOT NULL CHECK (total_kobo >= 0),
    notes        TEXT,
    created_by   INTEGER REFERENCES users(id),
    approved_by  INTEGER REFERENCES users(id),
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);
CREATE INDEX ix_po_supplier ON purchase_orders(supplier_id);
CREATE INDEX ix_po_status ON purchase_orders(status);

CREATE TABLE purchase_order_lines (
    id                INTEGER PRIMARY KEY,
    po_id             INTEGER NOT NULL REFERENCES purchase_orders(id) ON DELETE CASCADE,
    material_id       INTEGER NOT NULL REFERENCES materials(id),
    quantity          INTEGER NOT NULL CHECK (quantity > 0),
    unit_cost_kobo    INTEGER NOT NULL CHECK (unit_cost_kobo >= 0),
    received_quantity INTEGER NOT NULL DEFAULT 0 CHECK (received_quantity >= 0 AND received_quantity <= quantity),
    UNIQUE (po_id, material_id)
);

CREATE TABLE goods_receipts (
    id          INTEGER PRIMARY KEY,
    grn_number  TEXT NOT NULL UNIQUE,
    po_id       INTEGER NOT NULL REFERENCES purchase_orders(id),
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
    total_kobo  INTEGER NOT NULL CHECK (total_kobo >= 0),
    received_by INTEGER REFERENCES users(id),
    created_at  TEXT NOT NULL
);
CREATE INDEX ix_grn_supplier ON goods_receipts(supplier_id);

CREATE TABLE supplier_payments (
    id              INTEGER PRIMARY KEY,
    supplier_id     INTEGER NOT NULL REFERENCES suppliers(id),
    amount_kobo     INTEGER NOT NULL CHECK (amount_kobo > 0),
    method          TEXT NOT NULL CHECK (method IN ('cash','transfer','pos','cheque')),
    reference       TEXT,
    idempotency_key TEXT NOT NULL UNIQUE,
    created_by      INTEGER REFERENCES users(id),
    created_at      TEXT NOT NULL
);
CREATE INDEX ix_supplier_payments_supplier ON supplier_payments(supplier_id);

-- ---------- products, production and quality ----------
CREATE TABLE warehouses (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL UNIQUE COLLATE NOCASE,
    location   TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE products (
    id                 INTEGER PRIMARY KEY,
    sku                TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name               TEXT NOT NULL,
    sachet_volume_ml   INTEGER NOT NULL CHECK (sachet_volume_ml > 0),
    sachets_per_bag    INTEGER NOT NULL CHECK (sachets_per_bag > 0),
    price_per_bag_kobo INTEGER NOT NULL CHECK (price_per_bag_kobo >= 0),
    is_active          INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL
);

CREATE TABLE production_batches (
    id               INTEGER PRIMARY KEY,
    batch_number     TEXT NOT NULL UNIQUE,
    product_id       INTEGER NOT NULL REFERENCES products(id),
    warehouse_id     INTEGER NOT NULL REFERENCES warehouses(id),
    production_date  TEXT NOT NULL,
    shift            TEXT NOT NULL CHECK (shift IN ('morning','afternoon','night')),
    machine          TEXT,
    supervisor_id    INTEGER REFERENCES users(id),
    planned_bags     INTEGER NOT NULL CHECK (planned_bags > 0),
    sachets_per_bag  INTEGER NOT NULL CHECK (sachets_per_bag > 0),
    status           TEXT NOT NULL DEFAULT 'planned'
                     CHECK (status IN ('planned','in_progress','completed','approved','rejected','cancelled')),
    sachets_produced INTEGER CHECK (sachets_produced >= 0),
    rejected_sachets INTEGER CHECK (rejected_sachets >= 0),
    bags_produced    INTEGER CHECK (bags_produced >= 0),
    loose_sachets    INTEGER CHECK (loose_sachets >= 0),
    material_cost_kobo INTEGER NOT NULL DEFAULT 0,
    started_at       TEXT,
    completed_at     TEXT,
    decided_by       INTEGER REFERENCES users(id),
    decided_at       TEXT,
    rejection_reason TEXT,
    created_by       INTEGER REFERENCES users(id),
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);
CREATE INDEX ix_batches_status ON production_batches(status);
CREATE INDEX ix_batches_date ON production_batches(production_date);

CREATE TABLE quality_tests (
    id                INTEGER PRIMARY KEY,
    batch_id          INTEGER NOT NULL REFERENCES production_batches(id),
    ph_x100           INTEGER NOT NULL CHECK (ph_x100 BETWEEN 0 AND 1400),
    tds_mg_l          INTEGER NOT NULL CHECK (tds_mg_l >= 0),
    turbidity_x100    INTEGER NOT NULL CHECK (turbidity_x100 >= 0),
    residual_chlorine_x100 INTEGER CHECK (residual_chlorine_x100 >= 0),
    coliform_present  INTEGER NOT NULL CHECK (coliform_present IN (0, 1)),
    passed            INTEGER NOT NULL CHECK (passed IN (0, 1)),
    failures          TEXT NOT NULL DEFAULT '[]',
    notes             TEXT,
    tested_by         INTEGER REFERENCES users(id),
    created_at        TEXT NOT NULL
);
CREATE INDEX ix_quality_tests_batch ON quality_tests(batch_id);

CREATE TABLE finished_goods_movements (
    id             INTEGER PRIMARY KEY,
    product_id     INTEGER NOT NULL REFERENCES products(id),
    warehouse_id   INTEGER NOT NULL REFERENCES warehouses(id),
    batch_id       INTEGER REFERENCES production_batches(id),
    movement_type  TEXT NOT NULL CHECK (movement_type IN ('production','sale','return','adjustment','damage')),
    quantity_bags  INTEGER NOT NULL CHECK (quantity_bags <> 0),
    reference_type TEXT,
    reference_id   INTEGER,
    reason         TEXT,
    created_by     INTEGER REFERENCES users(id),
    created_at     TEXT NOT NULL
);
CREATE INDEX ix_fg_product_wh ON finished_goods_movements(product_id, warehouse_id);
CREATE INDEX ix_fg_type_time ON finished_goods_movements(movement_type, created_at);

-- ---------- customers, sales and payments ----------
CREATE TABLE customers (
    id                INTEGER PRIMARY KEY,
    name              TEXT NOT NULL,
    business_name     TEXT,
    phone             TEXT,
    email             TEXT,
    address           TEXT,
    customer_type     TEXT NOT NULL CHECK (customer_type IN ('retail','wholesale','distributor')),
    credit_limit_kobo INTEGER NOT NULL DEFAULT 0 CHECK (credit_limit_kobo >= 0),
    is_active         INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);
CREATE INDEX ix_customers_name ON customers(name);

CREATE TABLE customer_prices (
    customer_id        INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    product_id         INTEGER NOT NULL REFERENCES products(id),
    price_per_bag_kobo INTEGER NOT NULL CHECK (price_per_bag_kobo >= 0),
    PRIMARY KEY (customer_id, product_id)
);

CREATE TABLE sales_orders (
    id            INTEGER PRIMARY KEY,
    order_number  TEXT NOT NULL UNIQUE,
    customer_id   INTEGER REFERENCES customers(id),
    channel       TEXT NOT NULL CHECK (channel IN ('walk_in','retail','wholesale','distributor')),
    warehouse_id  INTEGER NOT NULL REFERENCES warehouses(id),
    status        TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','confirmed','cancelled')),
    subtotal_kobo INTEGER NOT NULL CHECK (subtotal_kobo >= 0),
    discount_kobo INTEGER NOT NULL DEFAULT 0 CHECK (discount_kobo >= 0),
    total_kobo    INTEGER NOT NULL CHECK (total_kobo >= 0),
    notes         TEXT,
    created_by    INTEGER REFERENCES users(id),
    confirmed_by  INTEGER REFERENCES users(id),
    confirmed_at  TEXT,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL,
    CHECK (discount_kobo <= subtotal_kobo),
    CHECK (total_kobo = subtotal_kobo - discount_kobo)
);
CREATE INDEX ix_sales_customer ON sales_orders(customer_id);
CREATE INDEX ix_sales_status_time ON sales_orders(status, confirmed_at);

CREATE TABLE sales_order_lines (
    id              INTEGER PRIMARY KEY,
    order_id        INTEGER NOT NULL REFERENCES sales_orders(id) ON DELETE CASCADE,
    product_id      INTEGER NOT NULL REFERENCES products(id),
    quantity_bags   INTEGER NOT NULL CHECK (quantity_bags > 0),
    unit_price_kobo INTEGER NOT NULL CHECK (unit_price_kobo >= 0),
    line_total_kobo INTEGER NOT NULL CHECK (line_total_kobo >= 0),
    UNIQUE (order_id, product_id)
);

CREATE TABLE invoices (
    id               INTEGER PRIMARY KEY,
    invoice_number   TEXT NOT NULL UNIQUE,
    order_id         INTEGER NOT NULL UNIQUE REFERENCES sales_orders(id),
    customer_id      INTEGER REFERENCES customers(id),
    total_kobo       INTEGER NOT NULL CHECK (total_kobo >= 0),
    amount_paid_kobo INTEGER NOT NULL DEFAULT 0 CHECK (amount_paid_kobo >= 0),
    status           TEXT NOT NULL CHECK (status IN ('unpaid','partially_paid','paid')),
    due_date         TEXT NOT NULL,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL,
    CHECK (amount_paid_kobo <= total_kobo)
);
CREATE INDEX ix_invoices_customer_status ON invoices(customer_id, status);

CREATE TABLE payments (
    id              INTEGER PRIMARY KEY,
    receipt_number  TEXT NOT NULL UNIQUE,
    invoice_id      INTEGER NOT NULL REFERENCES invoices(id),
    customer_id     INTEGER REFERENCES customers(id),
    amount_kobo     INTEGER NOT NULL CHECK (amount_kobo > 0),
    method          TEXT NOT NULL CHECK (method IN ('cash','transfer','pos','cheque')),
    reference       TEXT,
    idempotency_key TEXT NOT NULL UNIQUE,
    received_by     INTEGER REFERENCES users(id),
    created_at      TEXT NOT NULL
);
CREATE INDEX ix_payments_invoice ON payments(invoice_id);
CREATE INDEX ix_payments_customer_time ON payments(customer_id, created_at);
CREATE INDEX ix_payments_time ON payments(created_at);

-- ---------- expenses ----------
CREATE TABLE expense_categories (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE
);

CREATE TABLE expenses (
    id           INTEGER PRIMARY KEY,
    category_id  INTEGER NOT NULL REFERENCES expense_categories(id),
    amount_kobo  INTEGER NOT NULL CHECK (amount_kobo > 0),
    description  TEXT NOT NULL,
    paid_to      TEXT,
    expense_date TEXT NOT NULL,
    created_by   INTEGER REFERENCES users(id),
    created_at   TEXT NOT NULL
);
CREATE INDEX ix_expenses_date ON expenses(expense_date);
CREATE INDEX ix_expenses_category ON expenses(category_id);

-- ---------- seed reference data ----------
INSERT INTO warehouses (name, location, created_at) VALUES ('Main Warehouse', 'Factory', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));
INSERT INTO expense_categories (name) VALUES
    ('Fuel and power'), ('Salaries and wages'), ('Maintenance and repairs'), ('Transport and delivery'),
    ('Water treatment'), ('Rent and utilities'), ('Regulatory and certification'), ('Other');
